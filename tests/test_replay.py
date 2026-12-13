"""Optional checks against a complete trusted, locally generated experiment."""

import pytest
from fastapi.testclient import TestClient

from api.main import app
from next_basket.paths import ART, REPORTS, read_json
from next_basket.release import observed, trusted_object


@pytest.mark.skipif(not (ART / "predictor.joblib").is_file(), reason="No local historical run")
def test_saved_replay_and_live_rankings(monkeypatch):
    monkeypatch.delenv("BASKET_TOKEN_FILE", raising=False)
    monkeypatch.setenv("BASKET_TOKEN", "t" * 32)
    saved = trusted_object("predictions")
    truth = observed()
    report = read_json(REPORTS / "test.json")
    with TestClient(app, headers={"Authorization": "Bearer " + "t" * 32}) as client:
        assert client.get("/health").json()["model"] == report["chosen"]
        users = client.get("/customers").json()["customers"]
        assert len(users) == report["coverage"]["eligible"]
        assert client.get("/models/metrics").json()["test"] == report
        for returned in [True, False]:
            i = next(i for i, u in enumerate(users) if (u in truth) == returned)
            user = users[i]
            history = client.get(f"/customers/{user}/history").json()
            assert (
                len(history) >= 2
                and max(row["time"][:10] for row in history) < report["test_start"]
            )
            for policy in ["baseline", "learned", "selected"]:
                body = {"customer_id": user, "policy": policy}
                response = client.post("/recommendations", json=body).json()
                assert [item["code"] for item in response["items"]] == saved[response["method"]][i]
                actual = client.get(f"/evaluation/{user}?policy={policy}").json()
                assert actual["returned"] == returned
                if returned:
                    assert actual["items"] == list(truth[user][1])
                else:
                    assert actual["metrics"] is None
