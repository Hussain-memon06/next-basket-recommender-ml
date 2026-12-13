"""Candidate scoring policies. Training uses all eligible candidate rows for returners."""

import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from .evaluation import rank
from .paths import CFG, SEED


def estimator(name):
    params = CFG["models"][name].copy()
    kind = params.pop("kind")
    if kind == "logit":
        if "alpha" in LogisticRegression().get_params():
            params["alpha"] = 1 / params.pop("C")
        return make_pipeline(
            StandardScaler(), LogisticRegression(max_iter=400, random_state=SEED, **params)
        )
    if kind == "forest":
        return RandomForestClassifier(n_jobs=1, random_state=SEED, **params)
    if kind == "boost":
        return HistGradientBoostingClassifier(early_stopping=False, random_state=SEED, **params)
    raise ValueError(kind)


def predict(model, snap, columns=None):
    X = snap.X if columns is None else snap.X[:, columns]
    probs = model.predict_proba(X)[:, 1].reshape(len(snap.customers), snap.width)
    if not np.isfinite(probs).all():
        raise ValueError("Invalid candidate scores")
    rankings = [rank(codes, values) for codes, values in zip(snap.codes, probs)]
    return rankings, probs
