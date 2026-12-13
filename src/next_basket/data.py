"""Audit both worksheets before atomically replacing the derived local database."""

import logging
import os
import sqlite3
import tempfile
from collections import Counter
from datetime import datetime
from pathlib import Path

import openpyxl
import pandas as pd

from .paths import DB, REPORTS, ROOT, digest, write_json

BOOK = ROOT / "data" / "online_retail_II.xlsx"
SHEETS = ["Year 2009-2010", "Year 2010-2011"]
HEADER = (
    "Invoice",
    "StockCode",
    "Description",
    "Quantity",
    "InvoiceDate",
    "Price",
    "Customer ID",
    "Country",
)
EXPECTED = {
    "source_lines": 1067371,
    "overlap": 22523,
    "consolidated": 1044848,
    "base": 791115,
    "year1_lines": 407695,
    "year1_invoices": 19215,
    "eligible_sql": 3311,
    "paid_lines": 788206,
    "invoice_items": 766098,
    "paid_invoices": 36594,
    "events": 36415,
    "event_items": 765997,
    "customers": 5852,
    "products": 4621,
    "eligible_events": 3285,
}


def verify_overlap(overlap):
    if not overlap[0] or overlap[0] != overlap[1]:
        raise ValueError("Overlap mismatch across eight fields or row multiplicities")
    return sum(overlap[0].values())


def load_source(db, path):
    book = openpyxl.load_workbook(path, read_only=True, data_only=True)
    if book.sheetnames != SHEETS:
        raise ValueError("Unexpected worksheet names")
    db.execute("""CREATE TABLE source_lines (
        sheet INTEGER, source_row INTEGER, invoice TEXT NOT NULL, sku TEXT NOT NULL,
        description TEXT, quantity INTEGER NOT NULL, purchased_at TEXT NOT NULL,
        price REAL NOT NULL, customer INTEGER, country TEXT)""")
    overlap = [Counter(), Counter()]

    def rows(index, sheet):
        values = sheet.values
        if next(values) != HEADER:
            raise ValueError(f"Unexpected schema on {sheet.title}")
        for row_number, row in enumerate(values, 2):
            invoice, sku, desc, qty, date, price, customer, country = row
            if datetime(2010, 12, 1) <= date < datetime(2010, 12, 10):
                overlap[index][row] += 1
            if customer is not None and int(customer) != customer:
                raise ValueError(f"Non-integral customer at {sheet.title} row {row_number}")
            yield (
                index,
                row_number,
                invoice,
                sku,
                desc,
                qty,
                date.isoformat(" "),
                price,
                customer,
                country,
            )

    try:
        for index, sheet in enumerate(book):
            logging.info("Reading %s", sheet.title)
            db.executemany(
                "INSERT INTO source_lines VALUES (?,?,?,?,?,?,?,?,?,?)", rows(index, sheet)
            )
    finally:
        book.close()
    return verify_overlap(overlap)


def audit(db, overlap):
    def scalar(sql):
        return db.execute(sql).fetchone()[0]

    checks = (ROOT / "sql" / "reconciliation.sql").read_text(encoding="utf-8")
    counts = {name: value for name, value in db.execute(checks)}
    counts["overlap"] = overlap
    counts["excluded_codes"] = dict(
        db.execute("SELECT sku,COUNT(*) FROM base WHERE NOT merchandise GROUP BY sku ORDER BY sku")
    )
    counts["raw_by_sheet"] = [
        list(row)
        for row in db.execute(
            "SELECT sheet, COUNT(*), SUM(customer IS NULL), MIN(purchased_at), MAX(purchased_at) FROM source_lines GROUP BY sheet"
        )
    ]
    counts["zero_price"] = scalar("SELECT COUNT(*) FROM base WHERE merchandise AND price=0")
    counts["timestamp_spans"] = dict(
        db.execute("SELECT span_minutes,COUNT(*) FROM invoices GROUP BY span_minutes")
    )
    counts["time_ties"] = scalar("""SELECT SUM(n) FROM (SELECT COUNT(DISTINCT invoice) n
        FROM paid GROUP BY customer,event_at HAVING COUNT(DISTINCT invoice)>1)""")
    if scalar("SELECT COUNT(*) FROM invoices WHERE owners<>1 OR span_minutes>2"):
        raise ValueError("Review ownership or long invoice time span")
    if scalar("SELECT COUNT(*) FROM event_items WHERE trim(sku)='' OR description IS NULL"):
        raise ValueError("Review missing item identity")
    for key, expected in EXPECTED.items():
        if counts[key] != expected:
            raise ValueError(f"Investigate {key}: expected {expected}, observed {counts[key]}")
    return counts


def prepare():
    DB.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=DB.parent, suffix=".sqlite", delete=False) as f:
        temp = Path(f.name)
    try:
        db = sqlite3.connect(temp)
        try:
            overlap = load_source(db, BOOK)
            db.executescript((ROOT / "sql" / "purchase_events.sql").read_text(encoding="utf-8"))
            counts = audit(db, overlap)
            counts["workbook_sha256"] = digest(BOOK)
            db.commit()
        finally:
            db.close()
        os.replace(temp, DB)
        write_json(REPORTS / "audit.json", counts)
        logging.info("Data checks passed: %s", counts)
    finally:
        temp.unlink(missing_ok=True)


def read_items(end):
    """The SQL predicate bounds access to historical items at extraction."""
    with sqlite3.connect(DB.as_uri() + "?mode=ro", uri=True) as db:
        return pd.read_sql_query(
            """SELECT customer,event_at,sku,description FROM event_items
            WHERE event_at < ? ORDER BY event_at,customer,sku""",
            db,
            params=(str(pd.Timestamp(end)),),
            parse_dates=["event_at"],
        )


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    prepare()
