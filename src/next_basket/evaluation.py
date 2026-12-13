"""Basket denominators always come from the full observed next event."""

import numpy as np
import pandas as pd
from sklearn.metrics import (
    auc,
    average_precision_score,
    precision_recall_curve,
    precision_recall_fscore_support,
    roc_auc_score,
)

from .paths import CFG, SEED, K

DISCOUNTS = 1 / np.log2(np.arange(2, K + 2))


def metrics(ranking, truth):
    actual = set(truth)
    if not actual or len(ranking) > K or len(set(ranking)) != len(ranking):
        raise ValueError("Expected a nonempty target and at most five unique predictions")
    relevant = np.array([s in actual for s in ranking], dtype=float)
    hits = relevant.sum()
    ideal = DISCOUNTS[: min(len(actual), K)].sum()
    return dict(
        precision=hits / K,
        recall=hits / len(actual),
        hit_rate=float(hits > 0),
        ndcg=float(relevant @ DISCOUNTS[: len(ranking)] / ideal),
    )


def rank(codes, scores):
    # Lexicographic product order resolves equal model scores.
    return [s for s, _ in sorted(zip(codes, scores), key=lambda pair: (-pair[1], pair[0]))[:K]]


def score(w, rankings):
    snap = w.snap
    if len(rankings) != len(snap.customers):
        raise ValueError("Every eligible customer must have a recommendation list")
    exposed = set()
    rows = []
    for user, recs in zip(snap.customers, rankings):
        exposed.update(recs)
        if user in w.targets:
            truth = w.targets[user][1]
            rows.append(dict(user=user, **metrics(recs, truth)))
    frame = pd.DataFrame(rows).set_index("user")
    n = len(rankings)
    totals = frame.mean().to_dict()
    totals.update(
        catalogue_coverage=len(exposed) / len(snap.popularity),
        served=sum(bool(r) for r in rankings) / n,
        five_served=sum(len(r) == K for r in rankings) / n,
        realized_hit_rate=frame.hit_rate.sum() / n,
        evaluated=len(frame),
        eligible=n,
        return_rate=len(frame) / n,
    )
    return totals, frame


def coverage(w):
    snap = w.snap
    observed, missed, new = 0, 0, 0
    fractions, ceiling, repeat, availability = [], [], [], []
    catalogue = set(snap.popularity)
    for u, short in zip(snap.customers, snap.codes):
        if u not in w.targets:
            continue
        truth = set(w.targets[u][1])
        seen = set().union(*(x[1] for x in snap.histories[u]))
        n = len(truth)
        captured = len(truth.intersection(short))
        observed += n
        missed += n - captured
        new += len(truth - catalogue)
        fractions.append(captured / n)
        ceiling.append(min(K, captured) / K)
        repeat.append(len(seen & truth) / n)
        availability.append(min(n, K) / K)
    return dict(
        eligible=len(snap.customers),
        returners=len(w.targets),
        return_rate=w.mask.mean(),
        target_items=observed,
        missed_items=missed,
        unseen_in_store=new,
        candidate_recall=np.mean(fractions),
        micro_recall=1 - missed / observed,
        personal_recall_ceiling=np.mean(repeat),
        precision_ceiling=np.mean(ceiling),
        unrestricted_ceiling=np.mean(availability),
        candidate_rows=len(w.y),
        positive_rows=int(w.y.sum()),
        prevalence=w.y.mean(),
    )


def classify(y, probs, threshold):
    p, r, f, _ = precision_recall_fscore_support(
        y, probs >= threshold, average="binary", zero_division=0
    )
    out = dict(
        threshold=float(threshold),
        class_precision=p,
        class_recall=r,
        f1=f,
        average_precision=None,
        pr_auc=None,
        roc_auc=None,
    )
    if len(np.unique(y)) == 2:
        precision, recall, _ = precision_recall_curve(y, probs)
        out.update(
            average_precision=average_precision_score(y, probs),
            pr_auc=auc(recall, precision),
            roc_auc=roc_auc_score(y, probs),
        )
    return out


def f1_threshold(y, probs):
    p, r, thresholds = precision_recall_curve(y, probs)
    f1 = 2 * p * r / np.maximum(p + r, 1e-15)
    return float(thresholds[np.argmax(f1[:-1])])


def paired_difference(per_period):
    # One column per period. Keep all appearances of a customer in each resample.
    values = pd.concat(per_period, axis=1).to_numpy(dtype=float)
    rng = np.random.default_rng(SEED)
    diffs = []
    for _ in range(CFG["bootstrap_samples"]):
        sample = values[rng.integers(0, len(values), size=len(values))]
        diffs.append(np.nanmean(sample, axis=0).mean())
    lo, hi = np.quantile(diffs, [0.025, 0.975])
    return dict(
        customers=len(values),
        difference=np.nanmean(values, axis=0).mean(),
        lower=lo,
        upper=hi,
        resamples=len(diffs),
    )
