# Can a learned ranker improve five reorder suggestions?

## Decision and design

A retailer can offer five products to each identified shopper with at least two historical purchase events. The question is how well those slots anticipate the next observed order. Precision@5 was fixed in advance because each occupied slot has the same opportunity cost. The conditional benchmark cannot tell us whom to contact.

Both years of Online Retail II yield 36,415 purchase events after overlap and merchandise checks. PostgreSQL and SQLite independently agree on all 765,997 event-product keys. The history at each cutoff ends strictly before midnight. Combine tied invoices for one customer. The first eligible event in the following two calendar months supplies one target. Later orders in that window do not count. Ignore December 2011 as an incomplete observation month.

Nine windows supplied 948,300 candidate labels from 9,483 returning customer-windows, including 75,488 positives (7.96%). Customers can appear in multiple windows. Four expanding validation periods determined the model, settings and strongest rule. All training horizons had closed by the corresponding validation cutoff. Every candidate, sale frequency and transformation used its own historical data.

## Development evidence

Each period has equal weight. Metrics are percentages. The training column is an in-sample diagnostic. Full-precision results and per-fold classification metrics are in [validation.csv](../reports/verified/validation.csv).

| Method | Training P@5 | Validation P@5 | Recall@5 | NDCG@5 | Hit rate |
|---|---:|---:|---:|---:|---:|
| Store popularity | — | 10.72 | 3.21 | 11.67 | 40.22 |
| Last basket | — | 25.08 | 10.32 | 28.42 | 62.14 |
| Decayed frequency | — | 28.16 | 12.47 | 31.73 | 67.39 |
| Personal frequency | — | 29.08 | 12.55 | 32.63 | 68.86 |
| Logistic, stronger penalty | 31.55 | 31.05 | 13.06 | 35.14 | 72.40 |
| Logistic | 31.55 | 31.06 | 13.06 | 35.15 | 72.42 |
| Deep forest | 44.08 | 32.11 | 13.51 | 36.13 | 73.97 |
| Shallow forest | 33.84 | 32.32 | 13.52 | 36.31 | 73.95 |
| Larger gradient booster | 34.07 | 32.31 | 13.61 | 36.26 | 74.27 |
| **Smaller gradient booster** | 33.18 | 32.59 | 13.70 | 36.53 | 74.62 |

The deep forest fit its training purchases closely and generalized worse than the shallower forest. The selected histogram gradient booster uses 80 iterations, up to 15 leaves, learning rate 0.09 and L2 penalty 5. It beat the strongest simple rule in all four folds. Its advantage over the shallow forest is small, so these results do not establish general superiority over forests.

| Forecast start | Eligible | Returned | Return rate | Booster P@5 | Frequency P@5 |
|---|---:|---:|---:|---:|---:|
| February 2011 | 2,961 | 1,006 | 33.98% | 31.51% | 29.48% |
| April | 3,136 | 1,137 | 36.26% | 31.98% | 28.41% |
| June | 3,364 | 1,214 | 36.09% | 31.70% | 28.01% |
| August | 3,563 | 1,315 | 36.91% | 35.18% | 30.40% |

The paired validation gain was 3.52 percentage points. Resampling 2,202 distinct shoppers together with their windows gave a descriptive 95% interval of 3.03 to 4.01 points. Model selection used these same data.

The 100-item retrieval stage covered 44.12% of the average validation basket. Replacing up to 15 related items with more popular alternatives yielded 43.05%. Of 105,150 target occurrences, 68,384 went unretrieved. These included 16,032 previously seen by the customer, 46,419 new to that customer but known to the retailer and 5,933 unseen by the retailer. All 218 completely missed baskets remained in evaluation.

## Held-out result

For 1 October 2011, all 3,775 eligible customers received five unique recommendations. Of these, 1,705 (45.17%) purchased by 30 November. The other 2,070 had no observed target. An independent SQL extraction agreed on every eligible customer, first return time and product. Only the frozen learned configuration and the four rules reached this evaluation.

| System | Matches | P@5 | Recall@5 | NDCG@5 | Hit rate | Catalogue |
|---|---:|---:|---:|---:|---:|---:|
| Store popularity | 670 | 7.86% | 1.87% | 8.33% | 31.14% | 0.11% |
| Last basket | 1,959 | 22.98% | 8.68% | 25.94% | 58.12% | 51.94% |
| Personal frequency | 2,177 | 25.54% | 9.64% | 28.30% | 63.40% | 50.34% |
| Decayed frequency | 2,152 | 25.24% | 9.64% | 27.98% | 61.58% | 53.99% |
| **Gradient booster** | 2,456 | 28.81% | 10.76% | 31.81% | 68.74% | 29.43% |

The booster matched **279 more products** across 8,525 scored slots than the strongest rule. It won on 448 customers, lost on 233 and tied on 1,024. The difference was **+3.27 percentage points** (paired 95% bootstrap interval +2.52 to +4.02). The model's own 95% interval was 27.48% to 30.10%. Both intervals use 2,000 seeded customer resamples. They describe uncertainty among customers in this period and exclude year-to-year variation, model selection and retraining uncertainty.

Precision divides matches by five even for short lists. Recall and binary NDCG use the full basket. Each returner has equal weight. Hit rate measures at least one match. Catalogue coverage divides the number of different products shown across all eligible users by 4,499 historically observed products. The booster reduced catalogue breadth substantially versus personal frequency. Across all eligible customers, 31.05% had both an observed return and a match.

The shortlist covered 37.24% of an average target and 12,675 of 45,111 pooled items (28.10%). Of the 32,436 missed items, 2,125 were entirely unseen at cutoff. In 94 cases no target item was retrievable. With a perfect ranking over this shortlist, Precision@5 could reach 77.09%, compared with 95.55% without the retrieval constraint. These ceilings respect short target baskets. There is scope to improve both retrieval and ranking. Mean precision fell 3.78 points from validation alongside lower retrieval coverage. One seasonal window cannot isolate the causes.

**Classification diagnostic.** Of 170,500 shortlisted returner pairs, 7.43% were positive. Using the pooled validation F1 threshold of 0.17747 gave precision 27.16%, recall 50.14% and F1 35.24%. Average precision was 0.2938, trapezoidal PR AUC 0.2937 and ROC AUC 0.8228. These numbers exclude products outside the shortlist. Ranking always uses the five highest scores.

## Who benefits and where it fails

| Previous events | Eligible | Returned | Return rate | Booster P@5 | Frequency P@5 |
|---|---:|---:|---:|---:|---:|
| 2–4 | 1,929 | 573 | 29.70% | 22.37% | 18.22% |
| 5–9 | 1,037 | 511 | 49.28% | 31.47% | 27.63% |
| 10+ | 809 | 621 | 76.76% | 32.56% | 30.56% |

Frequent buyers are overrepresented among evaluated customers. Customers with at least ten events make up 21.4% of eligible customers but 36.4% of returners. Results cannot be transferred to anonymous shoppers, first purchases or unobserved returns.

Of 2,456 matches, **2,453 were repeat products**. The system found only three of 27,840 first-time customer-product purchases. Pooled recall was 14.20% on repeat items, 21.75% on the historical top 100 and 2.59% on the remaining catalogue. Popular products contributed 265 of the 279 extra matches over frequency. The system has little evidence of effective cross-selling.

![Validation ablations and feature importance](../reports/figures/explanation.png)

Refitting without personal product history reduced mean validation precision from 32.59% to 24.45%. Removing store features yielded 31.39% and removing context yielded 32.38%. The shortlist remained personalized in each refit. The largest increases in August log loss after shuffling inputs came from personal purchase share, recency-weighted frequency and recent store share. These are predictive associations. [Feature definitions and caveats](features.md)

The [aggregate checks](../reports/verified/verification.json) reconcile the recorded evaluation with the independent SQL counts. Individual purchase examples are withheld.

## Recommended next experiment

Test the booster as a reorder aid. Randomize eligible customers to no widget, the frequency rule or the learned ranking. Keep placement and contact frequency identical in the recommendation arms. Predefine power, minimum detectable difference and a two-month margin-per-assigned-customer outcome. Measure everyone assigned, including non-purchasers. Track returns, unsubscribes, product diversity and stockouts. The offline gain is evidence about prediction only. There is no measured effect on sales, retention or customer response.

For further offline research, test a wider history shortlist and separate candidate sources for new products. Evaluate discovery with a separately declared objective. Require fresh time periods, inventory data and a prospective evaluation before recommending rollout. The October–November test has now been used.
