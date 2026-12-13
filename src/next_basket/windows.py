"""Construct independent two-month decision snapshots and conditional labels."""

import logging
import os
from dataclasses import dataclass

import joblib
import numpy as np
import pandas as pd

from .data import read_items
from .features import Snapshot, select_target, snapshot
from .paths import ART, CFG, CONFIG, REPORTS, ROOT, digest

TEST = pd.Timestamp(CFG["test"])
VALID = list(map(pd.Timestamp, CFG["validation"]))
SPAN = pd.DateOffset(months=CFG["horizon_months"])
DEV = list(pd.date_range(CFG["first"], TEST, freq="2MS", inclusive="left"))


@dataclass
class Window:
    snap: Snapshot
    targets: dict
    mask: np.ndarray
    y: np.ndarray

    @property
    def end(self):
        return self.snap.cutoff + SPAN

    @property
    def train_X(self):
        return self.snap.X[np.repeat(self.mask, self.snap.width)]


def label(snap, items):
    targets = select_target(items, snap.cutoff, snap.cutoff + SPAN)
    matched = {u: targets[u] for u in snap.customers if u in targets}
    mask = np.array([u in matched for u in snap.customers], dtype=bool)
    y = []
    for user, codes in zip(snap.customers, snap.codes):
        if user in matched:
            actual = set(matched[user][1])
            y.extend(s in actual for s in codes)
    return Window(snap, matched, mask, np.asarray(y, dtype=np.int8))


def cache_root():
    inputs = [CONFIG, REPORTS / "audit.json", ROOT / "sql" / "purchase_events.sql"]
    inputs += [
        ROOT / "src" / "next_basket" / f"{module}.py" for module in ("data", "features", "windows")
    ]
    key = "-".join(digest(p)[:8] for p in inputs)
    return ART / "development" / key


def cache_path(t):
    return cache_root() / f"{t.date()}.joblib"


def prepare_dev():
    rows = read_items(TEST)
    cache_root().mkdir(parents=True, exist_ok=True)
    for t in DEV:
        if t + SPAN > TEST:
            raise ValueError("Development reaches into holdout")
        path = cache_path(t)
        if path.exists():
            continue
        w = label(snapshot(rows, t), rows)
        logging.info(
            "%s: %d eligible, %d returned, %d of %d positive",
            t.date(),
            len(w.snap.customers),
            len(w.targets),
            w.y.sum(),
            len(w.y),
        )
        tmp = path.with_suffix(".tmp")
        joblib.dump(w, tmp)
        os.replace(tmp, path)


def training_dates(cutoff):
    dates = [t for t in DEV if t + SPAN <= cutoff]
    if not dates or cutoff > TEST:
        raise ValueError("Invalid training cutoff")
    return dates


def train_arrays(cutoff):
    arrays, labels = [], []
    for t in training_dates(cutoff):
        w = joblib.load(cache_path(t))
        if w.end > cutoff or w.snap.cutoff != t:
            raise ValueError("Label window extends beyond training cutoff")
        arrays.append(w.train_X)
        labels.append(w.y)
    return np.vstack(arrays), np.concatenate(labels)
