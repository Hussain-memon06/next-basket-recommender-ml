from collections import Counter

import numpy as np
import pandas as pd
import pytest

from next_basket.data import verify_overlap
from next_basket.evaluation import classify, coverage, metrics, paired_difference, score
from next_basket.features import select_target, snapshot
from next_basket.windows import SPAN, TEST, VALID, label, training_dates

T = pd.Timestamp("2011-04-01")


def toy():
    rows = [
        (1, "2011-01-01", "a"),
        (1, "2011-02-01", "b"),
        (1, "2011-02-01", "c"),
        (2, "2011-01-01", "e"),
        (2, "2011-02-01", "b"),
        (3, "2011-02-01", "a"),
        (1, "2011-04-01", "a"),
        (1, "2011-04-01", "new"),
        (1, "2011-04-22", "b"),
        (2, "2011-06-01", "a"),
    ]
    frame = pd.DataFrame(rows, columns=["customer", "event_at", "sku"])
    frame["event_at"] = pd.to_datetime(frame.event_at)
    frame["description"] = frame.sku
    return frame


def test_overlap_includes_multiplicities():
    assert verify_overlap([Counter("aab"), Counter("aab")]) == 3
    with pytest.raises(ValueError):
        verify_overlap([Counter("aab"), Counter("ab")])


def test_first_event_and_boundaries():
    assert select_target(toy(), T, T + SPAN) == {1: (T, ("a", "new"))}


def test_no_return_and_out_of_catalogue():
    w = label(snapshot(toy(), T), toy())
    assert w.snap.customers == [1, 2]
    assert w.mask.tolist() == [True, False]
    assert len(w.y) == w.snap.width and w.y.sum() == 1
    assert coverage(w)["candidate_recall"] == 0.5
    assert coverage(w)["unseen_in_store"] == 1
    m, _ = score(w, [["a"], ["e"]])
    assert m["precision"] == 0.2 and m["recall"] == 0.5
    assert m["return_rate"] == m["realized_hit_rate"] == 0.5


def test_future_cannot_change_retrieval_features_or_rules():
    a = toy()
    b = a.copy()
    b.loc[b.event_at >= T, ["sku", "description"]] = "adversarial"
    before, after = snapshot(a, T), snapshot(b, T)
    assert before.codes == after.codes and before.rules == after.rules
    assert before.descriptions == after.descriptions and before.popularity == after.popularity
    np.testing.assert_array_equal(before.X, after.X)
    assert before.frame(0).loc["a", "times_bought"] == 1


def test_all_windows_fully_mature():
    for t in VALID + [TEST]:
        assert all(d + SPAN <= t for d in training_dates(t))
        assert max(training_dates(t)) + SPAN == t


def test_metrics_short_lists_binary_discounts():
    m = metrics(["x", "b"], {"b", "c"})
    assert m["precision"] == 0.2 and m["recall"] == 0.5 and m["hit_rate"] == 1
    assert m["ndcg"] == pytest.approx(1 / (1 + np.log2(3)))
    assert metrics([], {"a"})["precision"] == 0
    with pytest.raises(ValueError):
        metrics(["a", "a"], {"a"})
    assert classify(np.array([0, 1]), np.array([0.1, 0.8]), 0.5)["f1"] == 1


def test_paired_clusters():
    diff = paired_difference([pd.Series([0.2, 0.2], index=[1, 2])] * 2)
    assert diff["customers"] == 2 and diff["lower"] == pytest.approx(0.2)


def test_all_missed_basket_is_retained():
    from next_basket.retrieval import audit_retrieval

    items = toy()
    items.loc[items.event_at == T, "sku"] = "never_seen"
    w = label(snapshot(items, T), items)
    assert w.y.sum() == 0 and len(w.y) > 0
    assert coverage(w)["missed_items"] == 1
    assert audit_retrieval(w)["zero_hits"] == 1
    assert score(w, w.snap.rules["popular"])[0]["precision"] == 0


def test_holdout_sql_independently_reconstructs_first_basket():
    import sqlite3

    from next_basket.report import sql_truth

    db = sqlite3.connect(":memory:")
    db.execute("CREATE TABLE event_items(customer,event_at,sku)")
    rows = [
        (1, "2011-01-01", "a"),
        (1, "2011-09-01", "x"),
        (2, "2011-03-01", "x"),
        (2, "2011-04-01", "y"),
        (3, "2011-04-01", "a"),
        (3, "2011-04-01", "b"),
        (1, "2011-10-01 00:00:00", "b"),
        (1, "2011-10-01 00:00:00", "a"),
        (1, "2011-10-15", "z"),
        (2, "2011-12-01 00:00:00", "x"),
        (3, "2011-10-01 10:00:00", "c"),
    ]
    db.executemany("INSERT INTO event_items VALUES(?,?,?)", rows)
    assert sql_truth(db) == ([1, 2], {1: (TEST, ("a", "b"))})
    db.close()


def test_order_and_threshold_ties():
    from next_basket.evaluation import f1_threshold, rank

    assert rank(["z", "b", "a"], [0.2, 0.9, 0.9]) == ["a", "b", "z"]
    assert f1_threshold(np.array([0, 1, 1]), np.array([0.2, 0.8, 0.5])) == 0.5
    assert classify(np.array([1, 1]), np.array([0.2, 0.1]), 0.3)["roc_auc"] is None


def test_selection_gate_fails_before_holdout(monkeypatch):
    from next_basket import holdout

    monkeypatch.setattr(holdout, "read_json", lambda _: {"files": {"a": "b"}})
    monkeypatch.setattr(holdout, "signature", lambda: {"a": "c"})
    monkeypatch.setattr(holdout, "read_items", lambda _: pytest.fail("Test period opened"))
    with pytest.raises(RuntimeError, match="signature"):
        holdout.evaluate()
