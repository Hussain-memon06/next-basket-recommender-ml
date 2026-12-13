"""Verify the frozen replay independently, then produce aggregate portfolio evidence."""

import hashlib
import sqlite3

import joblib
import matplotlib
import numpy as np
import pandas as pd

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import PercentFormatter

from .explore import BLUE, GOLD, INK, TEAL, save, style
from .inference import recommend
from .paths import ART, CFG, DB, REPORTS, ROOT, SEED, digest, read_json, write_json
from .selection import LOCK, signature
from .windows import SPAN, TEST

LABELS = {
    "popular": "Popularity",
    "last_basket": "Last basket",
    "frequency": "Frequency",
    "decay": "Weighted frequency",
    "logit": "Logistic regression",
    "logit_regularized": "Logistic (stronger penalty)",
    "forest_shallow": "Shallow forest",
    "forest_deep": "Deep forest",
    "boost_small": "Small booster",
    "boost_large": "Large booster",
}


def event_digest(db):
    """Same byte stream as sql/postgres_audit.sql. No customer-level exports."""
    digestor = hashlib.sha256()
    query = "SELECT customer,event_at,sku FROM event_items ORDER BY customer,event_at,sku"
    for i, (user, time, sku) in enumerate(db.execute(query)):
        if i:
            digestor.update(b"\n")
        digestor.update(f"{user}|{time}|{sku}".encode("utf-8"))
    return digestor.hexdigest()


def sql_truth(db):
    sql = (ROOT / "sql" / "check_holdout.sql").read_text(encoding="utf8")
    rows = db.execute(sql, (str(TEST), str(TEST + SPAN)))
    users, targets = set(), {}
    for u, time, code in rows:
        users.add(u)
        if time:
            targets.setdefault(u, (pd.Timestamp(time), []))[1].append(code)
    return sorted(users), {u: (time, tuple(codes)) for u, (time, codes) in targets.items()}


def verify(test):
    plan = read_json(LOCK)
    forecast = read_json(REPORTS / "forecast.json")
    if (
        signature() != plan["files"]
        or test["selection_sha256"] != digest(LOCK)
        or forecast["selection_sha256"] != digest(LOCK)
    ):
        raise ValueError("The saved inputs do not match the frozen experiment")
    for f, expected in [("outcomes", test), ("predictor", forecast), ("predictions", forecast)]:
        if digest(ART / f"{f}.joblib") != expected[f + "_sha256"]:
            raise ValueError("Replay integrity failed for " + f)
    with sqlite3.connect(DB.as_uri() + "?mode=ro", uri=True) as db:
        customers, targets = sql_truth(db)
        events_sha256 = event_digest(db)
    bundle = joblib.load(ART / "predictor.joblib")
    forecasts = joblib.load(ART / "predictions.joblib")
    snap = bundle["snapshot"]
    if customers != snap.customers or targets != joblib.load(ART / "outcomes.joblib")["targets"]:
        raise ValueError("Independent SQL evaluation found mismatched customers, dates or SKUs")
    if any(d >= TEST for history in snap.histories.values() for d, _ in history):
        raise ValueError("History reaches into the forecast period")
    rows = []
    examples = {}
    for j, user in enumerate(customers):
        if user not in targets:
            continue
        actual = set(targets[user][1])
        history = snap.histories[user]
        seen = set().union(*(basket for _, basket in history))
        row = {name: len(set(picks[j]) & actual) for name, picks in forecasts.items()}
        row["target"] = len(actual)
        row["retrieved"] = len(actual.intersection(snap.codes[j]))
        row["repeat"] = len(actual & seen)
        row["visits"] = len(history)
        rows.append(row)
        chosen = row[test["chosen"]]
        kind = (
            "reorder_hit"
            if chosen >= 3
            else "miss"
            if chosen == 0 and row["retrieved"] > 0
            else "retrieval_miss"
            if row["retrieved"] == 0
            else None
        )
        if kind and kind not in examples:
            # First eligible example of this type by source ID. Publish counts only.
            online = recommend(bundle, user)
            if [p["code"] for p in online["items"]] != forecasts[test["chosen"]][j]:
                raise ValueError("Service and offline rankings differ")
            examples[kind] = {
                **row,
                "picks_prior_counts": [p["appearances"] for p in online["items"]],
                "picks_hit": [p["code"] in actual for p in online["items"]],
            }
    df = pd.DataFrame(rows)
    for name in forecasts:
        np.testing.assert_allclose(df[name].mean() / 5, test["ranking"][name]["precision"])
        np.testing.assert_allclose((df[name] / df.target).mean(), test["ranking"][name]["recall"])
    coverage = test["coverage"]
    if (
        df.target.sum() != coverage["target_items"]
        or df.retrieved.sum() != coverage["positive_rows"]
    ):
        raise ValueError("Independent target totals differ")
    best, rule = test["learned"], test["baseline"]
    scores = df[best].to_numpy() / 5
    rng = np.random.default_rng(SEED)
    means = [
        rng.choice(scores, len(df), replace=True).mean() for _ in range(CFG["bootstrap_samples"])
    ]
    summary = {
        "event_keys_sha256": events_sha256,
        "sql_eligible": len(customers),
        "sql_targets": len(df),
        "nonreturners": len(customers) - len(df),
        "sql_target_products": int(df.target.sum()),
        "none_retrieved": int((df.retrieved == 0).sum()),
        "learned_precision_interval": np.quantile(means, [0.025, 0.975]).tolist(),
        "paired_wins": int((df[best] > df[rule]).sum()),
        "paired_losses": int((df[best] < df[rule]).sum()),
        "paired_ties": int((df[best] == df[rule]).sum()),
        "matches": {name: int(df[name].sum()) for name in forecasts},
        "illustrations": examples,
    }
    write_json(REPORTS / "verification.json", summary)
    print("SQL, saved forecasts and sample online predictions agree.", summary)


def comparison(test):
    style()
    val = pd.read_csv(REPORTS / "validation.csv")
    fold = val.pivot(index="cutoff", columns="model", values="precision")
    if fold.shape != (4, 10) or fold.isna().any().any():
        raise ValueError("Incomplete validation evidence")
    summary = val.groupby("model", sort=False)[
        ["precision", "recall", "ndcg", "hit_rate", "train_p5", "average_precision"]
    ].mean()
    summary.sort_values("precision", ascending=False).to_csv(REPORTS / "means.csv")
    best, rule = test["learned"], test["baseline"]
    fig, (a, b) = plt.subplots(
        1, 2, figsize=(11.5, 4.6), layout="constrained", width_ratios=[1, 1.15]
    )
    for m, c in zip([best, rule, "popular"], [TEAL, BLUE, GOLD]):
        a.plot(np.arange(len(fold)), fold[m], marker="o", label=LABELS[m], color=c, lw=2.5)
    a.set_xticks(range(4), ["Feb", "Apr", "Jun", "Aug"])
    a.set_ylim(0, max(fold.max()) + 0.035)
    a.set_xlabel("Start of two-month validation period, 2011")
    a.set_title("Validation   /   Precision@5")
    a.yaxis.set_major_formatter(PercentFormatter(1))
    a.grid(axis="y", color="#E3EAEF")
    a.legend(frameon=False, loc="lower center", fontsize=9, ncol=2)
    ranking = pd.DataFrame(test["ranking"]).T.sort_values("precision")
    bars = b.barh(
        [LABELS[m] for m in ranking.index],
        ranking.precision,
        color=[TEAL if m == best else BLUE if m == rule else "#9CAFC3" for m in ranking.index],
        height=0.60,
    )
    b.bar_label(bars, labels=[f"{v:.2%}" for v in ranking.precision], padding=5)
    b.set_xlim(0, ranking.precision.max() * 1.28)
    b.set_title("October–November test   /   Precision@5")
    b.xaxis.set_major_formatter(PercentFormatter(1))
    b.grid(axis="x", color="#E3EAEF")
    save(fig, "model_comparison.png")

    ablation = pd.read_csv(REPORTS / "ablation.csv").groupby("removed").precision.mean()
    importance = pd.read_csv(REPORTS / "importance.csv").head(7).iloc[::-1]
    fig, (a, b) = plt.subplots(1, 2, figsize=(12.5, 4.6), layout="constrained")
    labels = ["Full model", "No context", "No store popularity", "No personal item history"]
    vals = [summary.loc[best, "precision"], *ablation[["context", "popularity", "preference"]]]
    bars = a.barh(labels[::-1], vals[::-1], color=[BLUE] * 3 + [TEAL], height=0.6)
    a.bar_label(bars, labels=[f"{v:.2%}" for v in vals[::-1]], padding=6)
    a.set_title("Mean validation Precision@5")
    a.set_xlim(0, 1.26 * max(vals))
    a.xaxis.set_major_formatter(PercentFormatter(1))
    a.set_xlabel("Refits on identical candidate sets")
    b.barh(
        importance.feature.str.replace("_", " "),
        1000 * importance.mean_loss_increase,
        xerr=1000 * importance.sd,
        color=TEAL,
        ecolor=INK,
        capsize=2,
        height=0.6,
    )
    b.set_title("August validation   /   Permutation importance")
    b.set_xlabel("Increase in log loss × 1,000   ·   mean ± SD over 3 shuffles")
    for ax in (a, b):
        ax.grid(axis="x", color="#E3EAEF")
    save(fig, "explanation.png")


if __name__ == "__main__":
    test = read_json(REPORTS / "test.json")
    verify(test)
    comparison(test)
