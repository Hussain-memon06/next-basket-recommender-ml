-- Independent verification after selection. Bind cutoff and exclusive end, in that order.
WITH eligible AS (
    SELECT customer
    FROM event_items
    WHERE event_at < ?1
    GROUP BY customer
    HAVING COUNT(DISTINCT event_at) >= 2
),
first_return AS (
    SELECT e.customer, MIN(p.event_at) AS event_at
    FROM eligible e
    LEFT JOIN event_items p
        ON p.customer = e.customer AND p.event_at >= ?1 AND p.event_at < ?2
    GROUP BY e.customer
)
SELECT f.customer, f.event_at, p.sku
FROM first_return f
LEFT JOIN event_items p ON p.customer = f.customer AND p.event_at = f.event_at
ORDER BY f.customer, p.sku;
