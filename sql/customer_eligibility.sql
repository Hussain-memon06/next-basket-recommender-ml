WITH customer_orders AS (
    SELECT customer_id, COUNT(DISTINCT invoice) AS order_count
    FROM retail_transactions
    WHERE customer_id IS NOT NULL
      AND invoice NOT ILIKE 'C%'
      AND quantity > 0
    GROUP BY customer_id
)
SELECT COUNT(*) AS customers_with_at_least_three_orders
FROM customer_orders
WHERE order_count >= 3;
