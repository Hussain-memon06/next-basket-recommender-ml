-- Read-only cross-check against the original import, which lacks worksheet IDs.
-- The workbook separately establishes identical overlapping rows and quantities.
-- Repetition does not alter MAX(time) or DISTINCT(customer, time, stock_code).
WITH qualifying AS (
    SELECT invoice, customer_id, stock_code, price,
           MAX(invoice_date) OVER (PARTITION BY invoice) AS event_at
    FROM public.retail_transactions
    WHERE customer_id IS NOT NULL AND invoice NOT ILIKE 'C%' AND quantity > 0
),
events AS (
    SELECT DISTINCT customer_id, event_at, stock_code
    FROM qualifying
    WHERE price > 0
      AND stock_code NOT IN ('ADJUST', 'ADJUST2', 'BANK CHARGES', 'C2', 'D',
                             'M', 'POST', 'DOT', 'TEST001', 'TEST002')
),
customer_counts AS (
    SELECT customer_id, COUNT(DISTINCT event_at) AS visits
    FROM events GROUP BY customer_id
)
SELECT (SELECT COUNT(*) FROM public.retail_transactions) AS raw_lines,
       (SELECT COUNT(*) FROM qualifying) AS positive_identified_lines,
       (SELECT COUNT(*) FROM customer_counts WHERE visits >= 3) AS three_visits,
       COUNT(DISTINCT customer_id) AS customers,
       COUNT(DISTINCT (customer_id, event_at)) AS purchase_times,
       COUNT(*) AS event_items, COUNT(DISTINCT stock_code) AS products,
       ENCODE(SHA256(CONVERT_TO(STRING_AGG(
           customer_id::text || '|' || TO_CHAR(event_at, 'YYYY-MM-DD HH24:MI:SS') || '|' || stock_code,
           E'\n' ORDER BY customer_id, event_at, stock_code COLLATE "C"), 'UTF8')), 'hex') AS event_sha256
FROM events;
