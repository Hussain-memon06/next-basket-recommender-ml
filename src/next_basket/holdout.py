"""One locked evaluation. Predictions are saved before opening the outcome window."""

import logging

import joblib
import numpy as np
import pandas as pd
from threadpoolctl import threadpool_limits

from .data import read_items
from .evaluation import classify, coverage, metrics, paired_difference, score
from .features import FEATURES, snapshot
from .models import estimator, predict
from .paths import ART, REPORTS, SEED, digest, read_json, write_json
from .selection import LOCK, save_local, signature
from .windows import SPAN, TEST, VALID, cache_path, label, train_arrays


def diagnostics(w, recs):
    rows = []
    head = set(w.snap.popularity[:100])
    for i, u in enumerate(w.snap.customers):
        hist = w.snap.histories[u]
        visits = len(hist)
        group = "2-4" if visits <= 4 else "5-9" if visits <= 9 else "10+"
        row = dict(group=group, returned=u in w.targets)
        if row["returned"]:
            actual = set(w.targets[u][1])
            seen = set().union(*(b for _, b in hist))
            hits = actual.intersection(recs[i])
            row.update(metrics(recs[i], actual))
            for name, part in {
                "repeat": actual & seen,
                "new": actual - seen,
                "head": actual & head,
                "tail": actual - head,
            }.items():
                row[name] = len(part)
                row[name + "_hits"] = len(part & hits)
        rows.append(row)
    df = pd.DataFrame(rows)
    segments = (
        df.groupby("group")
        .agg(
            eligible=("returned", "size"),
            returners=("returned", "sum"),
            return_rate=("returned", "mean"),
            precision=("precision", "mean"),
            recall=("recall", "mean"),
            hit_rate=("hit_rate", "mean"),
        )
        .to_dict("index")
    )
    by_item = {}
    for part in ("repeat", "new", "head", "tail"):
        n = int(df[part].sum())
        hits = int(df[part + "_hits"].sum())
        by_item[part] = {"matches": hits, "items": n, "micro_recall": hits / n if n else None}
    return {"history": segments, "items": by_item}


def importance(name):
    """Permutation on the last validation fold, before final scoring."""
    t = VALID[-1]
    w = joblib.load(cache_path(t))
    path = ART / "validation" / str(t.date()) / f"{name}.joblib"
    model = joblib.load(path)
    X = w.train_X
    base = model.predict_proba(X)[:, 1]
    rng = np.random.default_rng(SEED)

    def loss(p):
        p = np.clip(p, 1e-10, 1 - 1e-10)
        return -np.mean(w.y * np.log(p) + (1 - w.y) * np.log1p(-p))

    ref = loss(base)
    result = []
    for j, feature in enumerate(FEATURES):
        old = X[:, j].copy()
        diffs = []
        for _ in range(3):
            X[:, j] = rng.permutation(old)
            diffs.append(loss(model.predict_proba(X)[:, 1]) - ref)
        X[:, j] = old
        result.append(dict(feature=feature, mean_loss_increase=np.mean(diffs), sd=np.std(diffs)))
    pd.DataFrame(result).sort_values("mean_loss_increase", ascending=False).to_csv(
        REPORTS / "importance.csv", index=False
    )


def evaluate():
    spec = read_json(LOCK)
    if signature() != spec["files"]:
        raise RuntimeError("Frozen experiment signature mismatch")
    if not (REPORTS / "ablation.csv").exists():
        raise RuntimeError("Finish validation ablations first")
    ablations = pd.read_csv(REPORTS / "ablation.csv")
    expected = {(str(t.date()), g) for t in VALID for g in ("preference", "popularity", "context")}
    if (
        len(ablations) != len(expected)
        or set(zip(ablations.cutoff, ablations.removed)) != expected
        or ablations.precision.isna().any()
    ):
        raise RuntimeError("Incomplete validation ablations")
    if (REPORTS / "test.json").exists():
        logging.info("Existing final evaluation preserved")
        return
    name, rule = spec["best_model"], spec["best_rule"]
    logging.info("Validating selection and estimating feature importance for %s", name)
    importance(name)
    X, y = train_arrays(TEST)
    fitted = estimator(name).fit(X, y)
    del X
    snap = snapshot(read_items(TEST), TEST)
    rankings, probs = predict(fitted, snap)
    all_recs = {**snap.rules, name: rankings}
    bundle = {"snapshot": snap, "model": fitted, "spec": spec, "manifest": digest(LOCK)}
    save_local(ART / "predictor.joblib", bundle)
    save_local(ART / "predictions.joblib", all_recs)
    restored = joblib.load(ART / "predictor.joblib")
    saved_recs, saved_probs = predict(restored["model"], restored["snapshot"])
    np.testing.assert_allclose(probs, saved_probs, rtol=1e-6, atol=1e-7)
    if rankings != saved_recs:
        raise RuntimeError("Model round-trip changed rankings")
    write_json(
        REPORTS / "forecast.json",
        {
            "selection_sha256": digest(LOCK),
            "predictions_sha256": digest(ART / "predictions.joblib"),
            "predictor_sha256": digest(ART / "predictor.joblib"),
            "cutoff": str(TEST.date()),
            "eligible": len(snap.customers),
            "catalogue": len(snap.popularity),
            "train_candidates": int(len(y)),
            "train_positives": int(y.sum()),
        },
    )
    logging.info("Frozen recommendations verified. Opening holdout outcomes.")
    w = label(snap, read_items(TEST + SPAN))
    save_local(ART / "outcomes.joblib", {"manifest": digest(LOCK), "targets": w.targets})
    results, by_customer, groups = {}, {}, {}
    for approach, lists in all_recs.items():
        results[approach], by_customer[approach] = score(w, lists)
        groups[approach] = diagnostics(w, lists)
    classification = classify(w.y, probs[w.mask].ravel(), spec["thresholds"][name])
    interval = paired_difference([by_customer[name].precision - by_customer[rule].precision])
    outcome = {
        "selection_sha256": digest(LOCK),
        "outcomes_sha256": digest(ART / "outcomes.joblib"),
        "test_start": str(TEST.date()),
        "end_exclusive": str((TEST + SPAN).date()),
        "chosen": spec["selected"],
        "learned": name,
        "baseline": rule,
        "ranking": results,
        "classification": classification,
        "coverage": coverage(w),
        "difference": interval,
        "groups": groups,
    }
    write_json(REPORTS / "test.json", outcome)
    logging.info("Final report: %s", results[spec["selected"]])


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    with (
        threadpool_limits(limits=1, user_api="blas"),
        threadpool_limits(limits=1, user_api="openmp"),
    ):
        evaluate()
