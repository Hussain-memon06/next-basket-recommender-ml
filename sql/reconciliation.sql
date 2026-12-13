-- Check each population independently. Use distinct invoices for the original SQL comparison.
SELECT 'source_lines', COUNT(*) FROM source_lines
UNION ALL SELECT 'consolidated', COUNT(*) FROM consolidated
UNION ALL SELECT 'missing_customer', COUNT(*) FROM consolidated WHERE customer IS NULL
UNION ALL SELECT 'base', COUNT(*) FROM base
UNION ALL SELECT 'base_invoices', COUNT(*) FROM invoices
UNION ALL SELECT 'year1_lines', COUNT(*) FROM base WHERE sheet=0
UNION ALL SELECT 'year1_invoices', COUNT(DISTINCT invoice) FROM base WHERE sheet=0
UNION ALL SELECT 'eligible_sql', COUNT(*) FROM (
    SELECT customer FROM base GROUP BY customer HAVING COUNT(DISTINCT invoice)>=3)
UNION ALL SELECT 'merchandise', COUNT(*) FROM base WHERE merchandise
UNION ALL SELECT 'paid_lines', COUNT(*) FROM base WHERE merchandise AND price>0
UNION ALL SELECT 'invoice_items', COUNT(*) FROM paid
UNION ALL SELECT 'paid_invoices', COUNT(DISTINCT invoice) FROM paid
UNION ALL SELECT 'events', COUNT(*) FROM (SELECT DISTINCT customer,event_at FROM event_items)
UNION ALL SELECT 'event_items', COUNT(*) FROM event_items
UNION ALL SELECT 'customers', COUNT(DISTINCT customer) FROM event_items
UNION ALL SELECT 'products', COUNT(DISTINCT sku) FROM event_items
UNION ALL SELECT 'eligible_events', COUNT(*) FROM (
    SELECT customer FROM event_items GROUP BY customer HAVING COUNT(DISTINCT event_at)>=3);
