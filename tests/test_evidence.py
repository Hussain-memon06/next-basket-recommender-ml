"""Validate the shareable reference results without private inputs or models."""

from hashlib import sha256

import pandas as pd
import pytest

from next_basket.paths import ROOT, read_json

EVIDENCE = ROOT / "reports" / "verified"


def test_selection_manifest_bytes_match_forecast_and_evaluation():
    """Git line-ending conversion must not invalidate the frozen selection."""
    digest = sha256((EVIDENCE / "selection.json").read_bytes()).hexdigest()
    for filename in ("forecast.json", "test.json"):
        assert read_json(EVIDENCE / filename)["selection_sha256"] == digest


def test_reference_selection_and_temporal_protocol():
    plan = read_json(EVIDENCE / "selection.json")
    results = pd.read_csv(EVIDENCE / "validation.csv")
    assert len(results) == 40 and not results.duplicated(["model", "cutoff"]).any()
    assert (
        pd.to_datetime(results.train_through) + pd.DateOffset(months=2)
        <= pd.to_datetime(results.cutoff)
    ).all()
    assert (
        (results.groupby("cutoff")[["eligible", "evaluated", "train_candidates"]].nunique() == 1)
        .all()
        .all()
    )
    assert (results.groupby("model").size() == 4).all()
    means = results.groupby("model").precision.mean().to_dict()
    assert means == pytest.approx(plan["means"])
    assert max(means, key=means.get) == plan["selected"]
    ablations = pd.read_csv(EVIDENCE / "ablation.csv")
    assert len(ablations) == 12 and not ablations.duplicated(["cutoff", "removed"]).any()


def test_reference_holdout_accounting():
    test = read_json(EVIDENCE / "test.json")
    forecast = read_json(EVIDENCE / "forecast.json")
    check = read_json(EVIDENCE / "verification.json")
    cov = test["coverage"]
    assert forecast["selection_sha256"] == test["selection_sha256"]
    assert check["sql_eligible"] == cov["eligible"] == forecast["eligible"]
    assert check["sql_targets"] == cov["returners"]
    assert check["sql_target_products"] == cov["positive_rows"] + cov["missed_items"]
    assert cov["candidate_rows"] == 100 * cov["returners"]
    assert check["nonreturners"] == cov["eligible"] - cov["returners"]
    assert check["paired_wins"] + check["paired_losses"] + check["paired_ties"] == cov["returners"]
    for name, m in test["ranking"].items():
        assert m["precision"] == pytest.approx(check["matches"][name] / (5 * cov["returners"]))
        assert m["realized_hit_rate"] == pytest.approx(m["hit_rate"] * cov["return_rate"])
        items = test["groups"][name]["items"]
        for a, b in [("repeat", "new"), ("head", "tail")]:
            assert items[a]["items"] + items[b]["items"] == cov["target_items"]
            assert items[a]["matches"] + items[b]["matches"] == check["matches"][name]
    diff = (
        test["ranking"][test["learned"]]["precision"]
        - test["ranking"][test["baseline"]]["precision"]
    )
    assert diff == pytest.approx(test["difference"]["difference"])
