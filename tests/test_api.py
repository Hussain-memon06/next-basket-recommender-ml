import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from api import main
from next_basket.features import snapshot
from next_basket.models import estimator, predict


class PurchaseScore:
    def predict_proba(self, X):
        # Test fixture scores only purchases from the customer's prior events.
        p = 0.1 + 0.2 * X[:, 6]
        return np.column_stack([1 - p, p])


@pytest.fixture
def bundle():
    frame = pd.DataFrame(
        [
            (1, "2011-01-01", "a"),
            (1, "2011-02-01", "a"),
            (1, "2011-02-01", "b"),
            (2, "2011-01-02", "e"),
            (2, "2011-02-01", "d"),
            (3, "2011-01-01", "c"),
            (1, "2011-10-02", "future"),
        ],
        columns=["customer", "event_at", "sku"],
    )
    frame["event_at"] = pd.to_datetime(frame.event_at)
    frame["description"] = frame.sku
    return {
        "model": PurchaseScore(),
        "snapshot": snapshot(frame, "2011-10-01"),
        "manifest": "abc",
        "spec": {"selected": "logit", "best_model": "logit", "best_rule": "frequency"},
    }


@pytest.fixture
def client(monkeypatch, bundle):
    monkeypatch.setenv("BASKET_TOKEN", "t" * 32)
    monkeypatch.delenv("BASKET_TOKEN_FILE", raising=False)
    monkeypatch.setattr(main, "load_bundle", lambda: bundle)
    with TestClient(main.app, headers={"Authorization": "Bearer " + "t" * 32}) as client:
        yield client


def test_online_replay_has_no_outcomes_dependency(client, monkeypatch, bundle):
    def forbidden():
        raise AssertionError("Future data leaked into recommendation")

    monkeypatch.setattr(main, "outcomes", forbidden)
    assert client.get("/health").json()["model"] == "logit"
    assert client.get("/customers").json()["customers"] == [1, 2]
    assert client.get("/customers?include_fallback=true").json()["customers"] == [1, 2, 3]
    assert "future" not in client.get("/customers/1/history").text
    picks = client.post("/recommendations", json={"customer_id": 1}).json()["items"]
    offline, _ = predict(bundle["model"], bundle["snapshot"])
    assert [p["code"] for p in picks] == offline[0]
    assert picks[0]["history_effect"] == pytest.approx(0.4)
    assert picks[0]["appearances"] == 2
    fallback = client.post("/recommendations", json={"customer_id": 3}).json()
    assert fallback["method"] == "popular_fallback"
    assert all(p["score"] is None for p in fallback["items"])


def test_outcome_separate(client, monkeypatch):
    monkeypatch.setattr(
        main, "outcomes", lambda: {1: (pd.Timestamp("2011-10-02"), ("a", "future"))}
    )
    result = client.get("/evaluation/1?policy=baseline").json()
    assert result["metrics"]["recall"] == 0.5
    assert result["metrics"]["precision"] == 0.2
    assert client.get("/evaluation/2").json()["metrics"] is None
    assert client.get("/evaluation/3").status_code == 404


def test_invalid_requests(client, monkeypatch):
    for body in [
        {"customer_id": "1"},
        {"customer_id": 0},
        {"customer_id": True},
        {"customer_id": 1, "policy": "random"},
        {"customer_id": 1, "target": "a"},
    ]:
        assert client.post("/recommendations", json=body).status_code == 422
    assert client.post("/recommendations", json={"customer_id": 999}).status_code == 404

    def missing():
        raise FileNotFoundError()

    monkeypatch.setattr(main, "load_bundle", missing)
    assert client.get("/health").status_code == 503


@pytest.mark.parametrize("name", ["logit", "forest_shallow", "boost_small"])
def test_fit_all_families(bundle, name):
    snap = bundle["snapshot"]
    y = np.arange(len(snap.X)) % 2
    model = estimator(name).fit(snap.X, y)
    recs, probs = predict(model, snap)
    assert probs.shape == (2, 5)
    assert all(len(set(row)) == 5 for row in recs)
    assert np.isfinite(probs).all()
