# From workbook rows to purchase events

Chen, D. (2012). [Online Retail II](https://doi.org/10.24432/C5CG6D) [Dataset]. UCI Machine Learning Repository. Licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). This analysis combines sheets, removes the duplicated date range, filters transactions and groups purchases. It describes one UK retailer, including wholesale orders. The data does not identify the shopper's intent.

Use the original workbook in `data/online_retail_II.xlsx`. The [audit](../reports/verified/audit.json) records its checksum. No PostgreSQL credentials are required. SQLite is the reproducible local SQL engine. Keep the workbook, transaction details, local caches and models outside version control.

## Reconcile the two sheets

| Step | Remaining | Unit and decision |
|---|---:|---|
| Read both worksheets | 1,067,371 | Raw lines, including 525,461 in year one |
| Keep one copy of 1–9 December 2010 | 1,044,848 | The two multisets of all eight fields match, including multiplicities. Keep the 22,523 overlapping lines from sheet one only |
| Require an identified customer | 809,561 | 235,287 lines lack a customer key after consolidation |
| Positive quantity and no cancellation prefix | 791,115 | 18,446 further removals. The remaining lines represent 36,975 invoices |
| Exclude charges, corrections and unknown entries | 788,267 | 2,848 lines removed, 36,597 invoices left |
| Require a positive price | 788,206 | 61 zero-price lines removed. Three invoices lose all merchandise |
| One instance per invoice and stock code | 766,098 | Presence matters. Repeated lines and units contribute a single item |
| Combine simultaneous invoices by customer | 765,997 | Distinct products across 36,415 events, 5,852 customers and 4,621 stock codes |

The source includes returns and cancellations. A cancellation line is excluded. The original positive order remains evidence of a purchase at that time. Netting it against a subsequent return would require knowledge of the future. The target measures ordering, not kept units or net revenue. Preserve stock code spelling and case. Equal descriptions do not prove two codes are interchangeable. Do not discard every nonnumeric code.

| Excluded codes | Rows | Evidence in description |
|---|---:|---|
| POST, C2, DOT | 1,803 + 248 + 16 | Postage, carriage and Dotcom postage |
| M | 698 | Manual entry. The underlying product cannot be recovered reliably |
| ADJUST, ADJUST2 | 32 + 3 | Account corrections |
| BANK CHARGES, D | 31 + 5 | Bank charges and discount |
| TEST001, TEST002 | 11 + 1 | Explicit test products |

Keep SP1002 (chalkboard) and PADS (cushion pads) when paid. The latter's nominal price of £0.001 on 17 lines suggests a possible bundled accessory. Treat it cautiously. No stock or discontinuation feed is available.

## Invoice integrity and eligibility

All 36,975 qualifying invoices have one owner. In 63 cases line timestamps span one minute, and one spans two minutes. The last qualifying line, including charges, defines when the invoice is complete. The pipeline rejects mixed owners or longer spans. Of 36,594 paid invoices, 357 share a customer and time with another invoice. These form 178 joint events. Merging their product sets removes 101 additional duplicate appearances and avoids inventing an ordering.

| At least three distinct… | Year one | Both years |
|---|---:|---:|
| Invoices under the original SQL filters | 2,083 | 3,311 |
| Paid merchandise invoices | 2,066 | 3,289 |
| Paid purchase times | 2,063 | 3,285 |

Year one reproduces the notebook checkpoint of 407,695 purchase lines, 19,215 invoices and 18,966 retained product invoices. The original notebook keeps simultaneous invoices separate. The original [PostgreSQL query](../sql/customer_eligibility.sql) uses both years and includes administrative invoices. The workbook-based SQL count matches the earlier 3,311 result. The [read-only PostgreSQL audit](../sql/postgres_audit.sql) verified the original database. Its 1,067,371 transaction lines include both copies of the overlap, yielding 805,620 qualifying lines before consolidation. The SQL aggregation makes repeated lines immaterial for this presence-based task. Independently hashing all 765,997 ordered customer, timestamp and product triples returned the same SHA-256 as SQLite. This checks event identity, not quantities or revenue.

The table above is a retrospective check. A deployed decision cannot require a known third order. At each cutoff, use only the two or more earlier events rule and let the observation window reveal who returns.

## What the training data suggests

![Distributions and purchase behaviour](../reports/figures/purchase_patterns.png)

Through 31 January 2011, 4,387 customers made 20,495 purchase events. The median customer had two events and the maximum was 192. Single-event customers were 32.5%. Median gap was 21.1 days, the 90th percentile 103. A two-month horizon will miss some slower repeaters.

The median basket contained 15 products. The 90th percentile was 46 and the maximum 250. With 78.7% of baskets larger than five products, even perfect picks often have low recall. The 100 most common products accounted for 20.7% of event items. Only 2,591 of 4,026 products appeared in the final 60 days. Last sale and recent share are activity proxies, not inventory checks.

November 2010 had 2,555 events, compared with 978 in January 2011. The sample contains too few annual cycles to separate holiday effects from growth. Among events with two or more prior purchases, 52.1% of products in the average basket were repeats. This rises from 37.5% for two to four prior events to 69.1% at ten or more, supporting repeat-focused baselines and separate performance reporting.
