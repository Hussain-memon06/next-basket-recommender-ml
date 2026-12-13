-- SQLite, one workbook load in source_lines. Overlap equality is checked in Python first.
CREATE TABLE consolidated AS
SELECT * FROM source_lines WHERE sheet = 0 OR purchased_at >= '2010-12-10';

CREATE TABLE base AS
SELECT *, sku NOT IN ('ADJUST','ADJUST2','BANK CHARGES','C2','D','M',
                      'POST','DOT','TEST001','TEST002') AS merchandise
FROM consolidated
WHERE customer IS NOT NULL AND quantity > 0 AND upper(invoice) NOT LIKE 'C%';

-- Completion uses all qualifying invoice lines, including charges.
CREATE TABLE invoices AS
SELECT invoice, MIN(customer) AS customer, MAX(purchased_at) AS event_at,
       COUNT(DISTINCT customer) AS owners,
       ROUND((JULIANDAY(MAX(purchased_at))-JULIANDAY(MIN(purchased_at)))*1440) AS span_minutes
FROM base GROUP BY invoice;
CREATE UNIQUE INDEX invoice_lookup ON invoices(invoice);

CREATE TABLE paid AS
SELECT i.customer, i.event_at, b.invoice, b.sku, MIN(b.description) AS description
FROM base b JOIN invoices i USING(invoice)
WHERE b.merchandise AND b.price > 0
GROUP BY i.customer, i.event_at, b.invoice, b.sku;

-- Union coincident invoices. Each SKU contributes at most once per event.
CREATE TABLE event_items AS
SELECT customer, event_at, sku, MIN(description) AS description
FROM paid GROUP BY customer, event_at, sku;
CREATE UNIQUE INDEX event_lookup ON event_items(customer, event_at, sku);
CREATE INDEX cutoff_lookup ON event_items(event_at);
