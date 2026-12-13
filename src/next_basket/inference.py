"""Serving works from the frozen pre-cutoff snapshot. Outcomes live in a separate file."""

from functools import lru_cache
from threading import Lock

from .evaluation import rank
from .features import FEATURES
from .paths import K
from .release import predictor

_bundle_lock = Lock()
_cached = lru_cache(maxsize=1)(predictor)


def load_bundle():
    # Concurrent cold requests must not deserialize multiple copies of the model.
    with _bundle_lock:
        return _cached()


def describe(snap, code):
    return {"code": code, "name": str(snap.descriptions.get(code, code)).strip().title()}


def recommend(bundle, user, policy="selected"):
    snap, model, spec = bundle["snapshot"], bundle["model"], bundle["spec"]
    if user not in snap.histories:
        raise KeyError(user)
    history = snap.histories[user]
    method = {
        "selected": spec["selected"],
        "learned": spec["best_model"],
        "baseline": spec["best_rule"],
    }[policy]
    scores = {}
    impacts = {}
    if user not in snap.customers:
        method = "popular_fallback"
        picks = snap.popularity[:K]
    else:
        index = snap.customers.index(user)
        if method in snap.rules:
            picks = snap.rules[method][index]
        else:
            frame = snap.frame(index)
            probabilities = model.predict_proba(frame.to_numpy())[:, 1]
            scores = dict(zip(frame.index, probabilities))
            picks = rank(frame.index, probabilities)
            # A local sensitivity check. Replace each candidate's item history together.
            inputs = frame.loc[picks].copy()
            for key, value in {
                "times_bought": 0,
                "purchase_share": 0,
                "in_last": 0,
                "days_since_item": -1,
                "mean_item_gap": -1,
                "decayed_count": 0,
                "overdue_ratio": -1,
            }.items():
                inputs[key] = value
            masked = model.predict_proba(inputs[FEATURES].to_numpy())[:, 1]
            impacts = {s: float(scores[s] - m) for s, m in zip(picks, masked)}
    products = []
    for s in picks:
        dates = [d for d, b in history if s in b]
        products.append(
            {
                **describe(snap, s),
                "score": float(scores[s]) if s in scores else None,
                "appearances": len(dates),
                "last_seen": str(dates[-1].date()) if dates else None,
                "history_effect": impacts.get(s),
            }
        )
    return {
        "customer_id": user,
        "cutoff": str(snap.cutoff.date()),
        "method": method,
        "events": len(history),
        "items": products,
    }
