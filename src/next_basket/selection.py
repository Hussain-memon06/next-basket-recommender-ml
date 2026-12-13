"""Rolling validation, model selection and immutable final scoring specification."""

import logging
import os
import platform
from importlib import metadata
from time import perf_counter

import joblib
import numpy as np
import pandas as pd
from threadpoolctl import threadpool_limits

from .evaluation import classify, coverage, f1_threshold, paired_difference, score
from .features import FEATURES, GROUPS, RULES
from .models import estimator, predict
from .paths import ART, CFG, CONFIG, REPORTS, ROOT, K, read_json, write_json
from .windows import VALID, cache_path, prepare_dev, train_arrays, training_dates

LOCK = REPORTS / "selection.json"
NAMES = [*RULES, *CFG["models"]]


def signature():
    paths = [CONFIG, ROOT / "uv.lock", REPORTS / "audit.json", ROOT / "docs" / "methodology.md"]
    paths += [
        ROOT / "src" / "next_basket" / f"{m}.py"
        for m in ("data", "features", "windows", "evaluation", "models", "selection", "paths")
    ]
    paths += [ROOT / "sql" / f"{m}.sql" for m in ("purchase_events", "reconciliation")]
    import hashlib

    return {
        p.name: hashlib.sha256(p.read_text(encoding="utf-8").strip().encode()).hexdigest()
        for p in paths
    }


def save_local(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".partial")
    joblib.dump(obj, tmp)
    os.replace(tmp, path)


def fit_metrics(model, X, y, width=100):
    # Diagnostic only: how well does the fitted model rank its training queries?
    probs = model.predict_proba(X)[:, 1].reshape(-1, width)
    order = np.argsort(-probs, axis=1, kind="stable")[:, :K]
    return float(np.take_along_axis(y.reshape(-1, width), order, axis=1).sum() / len(order) / K)


def validate():
    prepare_dev()
    stamp = signature()
    if LOCK.exists():
        if read_json(LOCK)["files"] != stamp:
            raise RuntimeError(
                "Experiment inputs changed. Use a separate run directory for new research."
            )
        logging.info("Using the frozen selection")
        return
    stats, cov, details = [], [], {}
    oof = {m: [] for m in CFG["models"]}
    for t in VALID:
        w = joblib.load(cache_path(t))
        cov.append(dict(cutoff=str(t.date()), **coverage(w)))
        X, y = train_arrays(t)
        details[t] = {}
        for name in NAMES:
            start = perf_counter()
            extras = {}
            if name in RULES:
                recs = w.snap.rules[name]
            else:
                model = estimator(name)
                model.fit(X, y)
                recs, probs = predict(model, w.snap)
                oof[name].append((w.y, probs[w.mask].ravel()))
                extras = classify(w.y, probs[w.mask].ravel(), 0.5)
                extras["train_p5"] = fit_metrics(model, X, y, w.snap.width)
                save_local(ART / "validation" / str(t.date()) / f"{name}.joblib", model)
            summary, individual = score(w, recs)
            details[t][name] = individual.precision
            stats.append(
                dict(
                    cutoff=str(t.date()),
                    model=name,
                    train_through=str(max(training_dates(t)).date()),
                    train_candidates=len(y),
                    **summary,
                    **extras,
                    seconds=round(perf_counter() - start, 2),
                )
            )
            logging.info(
                "%s %-18s P@5 %.4f / %.1fs",
                t.date(),
                name,
                summary["precision"],
                perf_counter() - start,
            )
            pd.DataFrame(stats).to_csv(REPORTS / "validation.csv", index=False)
        pd.DataFrame(cov).to_csv(REPORTS / "coverage.csv", index=False)
    means = pd.DataFrame(stats).groupby("model", sort=False).precision.mean().to_dict()
    best = max(CFG["models"], key=means.get)
    rule = max(RULES, key=means.get)
    thresholds = {}
    for name, pairs in oof.items():
        thresholds[name] = f1_threshold(*(np.concatenate(v) for v in zip(*pairs)))
    interval = paired_difference([details[t][best] - details[t][rule] for t in VALID])
    decision = dict(
        primary="precision@5",
        best_model=best,
        best_rule=rule,
        selected=max(NAMES, key=means.get),
        means=means,
        thresholds=thresholds,
        validation_difference=interval,
        features=FEATURES,
        config=CFG,
        files=stamp,
        environment={p: metadata.version(p) for p in ("pandas", "numpy", "scikit-learn", "scipy")},
        python=platform.python_version(),
    )
    write_json(LOCK, decision)
    logging.info("Frozen: %s and %s", best, rule)


def ablate():
    lock = read_json(LOCK)
    if lock["files"] != signature():
        raise RuntimeError("Inputs changed since selection")
    best = lock["best_model"]
    results = []
    for t in VALID:
        w = joblib.load(cache_path(t))
        X, y = train_arrays(t)
        for group in ["preference", "popularity", "context"]:
            keep = [i for i, name in enumerate(FEATURES) if name not in GROUPS[group]]
            m = estimator(best).fit(X[:, keep], y)
            pred, _ = predict(m, w.snap, keep)
            metrics, _ = score(w, pred)
            results.append(dict(cutoff=str(t.date()), removed=group, **metrics))
            logging.info("%s minus %s: %.4f", t.date(), group, metrics["precision"])
    pd.DataFrame(results).to_csv(REPORTS / "ablation.csv", index=False)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    with (
        threadpool_limits(limits=1, user_api="blas"),
        threadpool_limits(limits=1, user_api="openmp"),
    ):
        validate()
        ablate()
