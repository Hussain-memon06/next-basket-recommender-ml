"""Development diagnostics only. Never used for model selection or final scoring."""

import joblib
import pandas as pd

from .evaluation import coverage
from .features import ordered_union
from .paths import CFG, REPORTS
from .windows import DEV, VALID, cache_path


def audit_retrieval(window):
    """Compare same-budget retrieval strategies and trace each lost target item."""
    snap = window.snap
    rows = []
    universe = set(snap.popularity)
    for user, short in zip(snap.customers, snap.codes):
        if user not in window.targets:
            continue
        target = set(window.targets[user][1])
        history = set().union(*(basket for _, basket in snap.histories[user]))
        n = min(CFG["personal_slots"], len(history), snap.width)
        personal = short[:n]
        if not set(personal) <= history or len(set(short)) != snap.width:
            raise ValueError("Unexpected candidate construction")
        without_related = ordered_union(personal, snap.popularity, limit=snap.width)
        lost = target - set(short)
        rows.append(
            dict(
                personal=len(target.intersection(personal)) / len(target),
                popularity_only=len(target.intersection(snap.popularity[: snap.width]))
                / len(target),
                no_related=len(target.intersection(without_related)) / len(target),
                actual=len(target.intersection(short)) / len(target),
                zero_hits=int(lost == target),
                missed_repeat=len(lost & history),
                missed_known_new=len((lost & universe) - history),
                missed_unseen=len(lost - universe),
            )
        )
    df = pd.DataFrame(rows)
    result = df[["personal", "popularity_only", "no_related", "actual"]].mean().to_dict()
    result.update(
        df[["zero_hits", "missed_repeat", "missed_known_new", "missed_unseen"]].sum().to_dict()
    )
    if (
        sum(result[k] for k in result if k.startswith("missed_"))
        != coverage(window)["missed_items"]
    ):
        raise ValueError("Retrieval loss categories do not reconcile")
    return result


def development():
    rows = []
    for t in DEV:
        w = joblib.load(cache_path(t))
        rows.append(
            dict(
                cutoff=str(t.date()),
                phase="validation" if t in VALID else "initial",
                **coverage(w),
                **audit_retrieval(w),
            )
        )
    report = pd.DataFrame(rows)
    report.to_csv(REPORTS / "development.csv", index=False)
    print(
        report[["cutoff", "eligible", "returners", "actual", "no_related", "zero_hits"]].to_string(
            index=False
        )
    )


if __name__ == "__main__":
    development()
