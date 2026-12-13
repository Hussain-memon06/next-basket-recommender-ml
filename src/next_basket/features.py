"""Time-bounded retrieval and per-candidate inputs, independent of labels."""

from collections import defaultdict
from dataclasses import dataclass
from itertools import chain
from math import cos, pi, sin

import numpy as np
import pandas as pd
from scipy.sparse import csr_matrix

from .paths import CFG, K

RULES = ("popular", "last_basket", "frequency", "decay")
GROUPS = {
    "customer": ["visits", "days_idle", "tenure", "mean_size", "size_sd", "visit_interval"],
    "preference": [
        "times_bought",
        "purchase_share",
        "in_last",
        "days_since_item",
        "mean_item_gap",
        "decayed_count",
        "overdue_ratio",
    ],
    "popularity": [
        "times_sold",
        "store_share",
        "days_since_sale",
        "item_age",
        "recent_share",
        "momentum",
    ],
    "context": ["affinity", "month_sin", "month_cos", "prior_season_share"],
}
FEATURES = list(chain.from_iterable(GROUPS.values()))


@dataclass
class Snapshot:
    cutoff: pd.Timestamp
    customers: list
    codes: list
    X: np.ndarray
    rules: dict
    popularity: list
    histories: dict
    descriptions: dict

    @property
    def width(self):
        return len(self.codes[0]) if self.codes else 0

    def frame(self, index):
        start = index * self.width
        return pd.DataFrame(
            self.X[start : start + self.width], columns=FEATURES, index=self.codes[index]
        )


def events(items):
    return items.groupby(["customer", "event_at"], sort=True)["sku"].agg(
        lambda v: tuple(sorted(set(v)))
    )


def select_target(items, cutoff, end):
    """Filter half-open window before taking exactly one whole event per returner."""
    window = items.loc[(items.event_at >= cutoff) & (items.event_at < end)]
    target = {}
    for (customer, stamp), basket in events(window).items():
        if customer not in target:
            target[customer] = (stamp, basket)
    return target


def ordered_union(*groups, limit):
    result = {}
    for sku in chain.from_iterable(groups):
        result[sku] = None
        if len(result) == limit:
            break
    return list(result)


def item_similarity(rows, vocabulary):
    """Cosine of binary event columns. Store only the sparse nonzero pairs."""
    row_ids = rows.groupby(["customer", "event_at"]).ngroup().to_numpy()
    cols = rows.sku.map(vocabulary).to_numpy()
    values = np.ones(len(rows), dtype=np.float32)
    matrix = csr_matrix((values, (row_ids, cols)), shape=(int(row_ids.max()) + 1, len(vocabulary)))
    totals = np.asarray(matrix.sum(axis=0)).ravel()
    norm = matrix.multiply(1 / np.sqrt(totals)).tocsr()
    sim = (norm.T @ norm).tocsr()
    sim.setdiag(0)
    sim.eliminate_zeros()
    return sim


def snapshot(items, cutoff):
    cutoff = pd.Timestamp(cutoff)
    past = items.loc[items.event_at < cutoff].sort_values(["event_at", "customer", "sku"])
    if past.empty:
        raise ValueError("No history at cutoff")
    if past.duplicated(["customer", "event_at", "sku"]).any():
        raise ValueError("Duplicate event items")
    profiles = defaultdict(list)
    for (customer, stamp), basket in events(past).items():
        profiles[customer].append((stamp, basket))
    eligible = sorted(c for c, hist in profiles.items() if len(hist) >= CFG["min_events"])
    counts = past.groupby("sku").event_at.agg(["size", "min", "max"])
    popular = sorted(counts.index, key=lambda s: (-counts.at[s, "size"], s))
    lookup = {code: j for j, code in enumerate(popular)}
    descriptions = past.drop_duplicates("sku", keep="last").set_index("sku").description.to_dict()
    similarity = item_similarity(past, lookup)
    recent = past.loc[past.event_at >= cutoff - pd.Timedelta(days=60)]
    seasonal = past.loc[past.event_at.dt.month.isin([cutoff.month, cutoff.month % 12 + 1])]
    total_events = sum(len(h) for h in profiles.values())

    def shares(subset):
        n = len(subset.drop_duplicates(["customer", "event_at"]))
        return (subset.sku.value_counts() / max(n, 1)).to_dict()

    recent_share, season_share = shares(recent), shares(seasonal)

    def days(t):
        return (cutoff - t).total_seconds() / 86400

    global_features = {}
    for item, n, first, last in counts.itertuples():
        avg = n / total_events
        current = recent_share.get(item, 0)
        global_features[item] = (n, avg, days(last), days(first), current, current - avg)
    width = min(CFG["candidate_limit"], len(popular))
    X = np.empty((len(eligible) * width, len(FEATURES)), dtype=np.float32)
    rules = {name: [] for name in RULES}
    codes = []
    angle = 2 * pi * (cutoff.month - 1) / 12
    pop_array = np.asarray(popular, dtype=object)
    for j, user in enumerate(eligible):
        hist = profiles[user]
        visits = len(hist)
        sizes = [len(b) for _, b in hist]
        tenure, idle = days(hist[0][0]), days(hist[-1][0])
        user_stats = (
            visits,
            idle,
            tenure,
            np.mean(sizes),
            np.std(sizes),
            (tenure - idle) / (visits - 1),
        )
        ages = defaultdict(list)
        for stamp, basket in hist:
            age = days(stamp)
            for item in basket:
                ages[item].append(age)
        decay = {s: sum(2 ** (-d / CFG["half_life_days"]) for d in a) for s, a in ages.items()}
        favorites = sorted(ages, key=lambda s: (-len(ages[s]), ages[s][-1], s))
        weighted = sorted(ages, key=lambda s: (-decay[s], s))
        last = set(hist[-1][1])
        recent_items = [s for s in favorites if s in last]
        for name, ranking in zip(RULES, [popular, recent_items, favorites, weighted]):
            rules[name].append(ordered_union(ranking, popular, limit=K))
        # Related products are retrieved from the previous event only.
        relatedness = np.asarray(similarity[[lookup[s] for s in sorted(last)]].mean(axis=0)).ravel()
        relatedness[[lookup[s] for s in ages]] = 0
        # Stable sorting breaks equal similarities by popularity then product code.
        neighbors = np.argsort(-relatedness, kind="stable")[: CFG["related_slots"]]
        related = pop_array[neighbors[relatedness[neighbors] > 0]]
        short = ordered_union(weighted[: CFG["personal_slots"]], related, popular, limit=width)
        codes.append(short)
        for col, s in enumerate(short):
            a = ages.get(s, ())
            n = len(a)
            gap = (a[0] - a[-1]) / (n - 1) if n >= 2 else -1
            preference = (
                n,
                n / visits,
                int(s in last),
                a[-1] if n else -1,
                gap,
                decay.get(s, 0),
                min(a[-1] / gap, 20) if gap > 0 else -1,
            )
            context = (relatedness[lookup[s]], sin(angle), cos(angle), season_share.get(s, 0))
            X[j * width + col] = user_stats + preference + global_features[s] + context
    return Snapshot(cutoff, eligible, codes, X, rules, popular, dict(profiles), descriptions)
