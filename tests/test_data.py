import sqlite3

from next_basket.paths import ROOT


def test_merchandise_and_coincident_invoices():
    db = sqlite3.connect(":memory:")
    db.execute(
        "CREATE TABLE source_lines (sheet, invoice, sku, quantity, purchased_at, price, customer, description)"
    )
    rows = [
        ("1", "A", 1, "09:00", 3, 1),
        ("1", "A", 1, "09:00", 3, 1),
        ("1", "POST", 1, "09:01", 7, 1),
        ("2", "A", 1, "09:01", 2, 1),
        ("2", "PADS", 2, "09:01", 3, 1),
        ("3", "DOT", 1, "09:02", 2, 1),
        ("C4", "B", 1, "09:03", 4, 1),
        ("5", "C", 0, "09:04", 5, 1),
        ("6", "D1", 1, "09:05", 0, 1),
        ("7", "X", 1, "09:05", 1, None),
    ]
    db.executemany("INSERT INTO source_lines VALUES(0,?,?,?,?,?,?,'demo')", rows)
    db.executescript((ROOT / "sql" / "purchase_events.sql").read_text())
    assert db.execute("SELECT customer,event_at,sku FROM event_items ORDER BY sku").fetchall() == [
        (1, "09:01", "A"),
        (1, "09:01", "PADS"),
    ]
    db.close()
