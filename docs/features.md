# Retrieval, features and model choices

The decision occurs on a fixed calendar date. For each eligible customer, generate products before consulting any later orders. Train a binary classifier on one row per returning customer, candidate and cutoff. A label of one means the candidate appears in the next eligible event. A missing repeat order contributes no training rows. A returning user whose target is entirely outside the shortlist still contributes 100 valid zeros.

## Shortlist

1. Rank previously bought products by the sum of purchase weights. A purchase today weighs one, one 60 days ago weighs one half, and one 120 days ago weighs one quarter. Keep up to 50.
2. Treat each historical event as a binary vector over products. The cosine similarity of two product columns equals their joint event count divided by the geometric mean of the two event counts. Average these similarities over the last basket and take up to 15 positive-scoring products the customer has never bought.
3. Fill the remaining slots from store popularity. Preserve the first occurrence of each code. Choose at most 100 products. In these windows every customer has 100 candidates.

Popularity counts distinct historical events containing a product. Similarity ties favour popularity, then stock code. A sparse event matrix keeps co-purchase computation practical. A candidate may be unavailable. Previously unseen store products cannot be retrieved. Both count in end-to-end evaluation.

As a retrieval diagnostic, replace related items with further popular products while fixing the personal prefix and the 100-item budget. This measures changes in inclusion, independent of the final ranker. [Development records](../reports/verified/development.csv) partition missed target items into previously bought, new to the customer but known to the store, and unseen in the store.

## Rankers

Popularity returns the store's five most common historical products. Last basket limits the initial ranking to the latest purchase, with prior frequency breaking ties. Frequency ranks by event count, then latest appearance. Weighted frequency uses the 60-day rule. Ties finally use ascending stock code. Short lists are filled by popularity. The rules can draw from the entire applicable history. The comparison therefore evaluates complete systems and does not handicap the rules to match the learned shortlist.

All learned models use the same 23 numeric features, wide shortlist, labels and scoring periods. Customer and product identifiers never enter the classifier. Rank scores descending, with ascending code for equal scores.

| Feature family | Inputs and definitions |
|---|---|
| Customer | Event count, days since last event, days since first event, mean and population SD of distinct basket size, mean elapsed days between successive events |
| Personal product history | Events containing this product, fraction of the customer's events containing it, last-basket indicator, days since last purchase, mean interpurchase gap, weighted purchase count and days since purchase divided by mean gap, capped at 20 |
| Store | Product event count, fraction of all events containing it, days since last and first sale, event share in the preceding 60 days and recent share minus lifetime share |
| Context | Similarity for previously unpurchased items, cyclic sine and cosine of cutoff month, and historical product share in the same two calendar months as the forecast |

The sum of intervals telescopes to the last timestamp minus the first. Divide by the count of intervals for a mean. Undefined item ages, intervals and overdue ratios use −1. Counts and unavailable shares default to zero. Similarity for seen products is suppressed. Cutoff month is constant within a snapshot. It cannot change the within-customer order in an additive linear model, although a tree can use interactions. The score sensitivity displayed by the app changes seven preference inputs together while keeping retrieval fixed. That perturbation is illustrative and can create unusual feature combinations.

## Training and interpretation

- Two regularization levels for logistic regression with fold-fitted standardization. The locked scikit-learn version uses inverse C as the penalty parameter.
- Two 48-tree random forests vary maximum depth and minimum leaf size together. Two histogram gradient boosters vary tree size, shrinkage, number of iterations and regularization. No random early-stopping holdout. See the [fixed grid](../configs/experiment.json).
- Use all candidate labels. No synthetic observations, downsampling or class weighting. Report prevalence and precision–recall diagnostics because class accuracy can reward blanket negatives. Prediction uses continuous scores. The classification threshold has no effect on the five picks.
- Use the four validation periods for grid selection. The validation file records classification at 0.5. The final threshold maximizes pooled out-of-fold F1 for that model. These scores have no independent probability calibration guarantee.
- Training precision is a diagnostic on fitted queries, with stable candidate-order ties. Out-of-time evaluations use stock code ties. Changes in population and season also affect the training–validation gap.
- Refit the winning learned configuration without each of three feature groups. Retrieval stays fixed, so even the no-preference ablation still benefits from personal candidate selection. Separately, permute each single feature three times on the last validation fold and record mean increase in binary log loss. This measures dependence, can split importance among correlated inputs, and does not imply causation or a ranking effect.
- A customer with one prior event can receive a labelled popularity fallback in the API. Unknown customers receive an error. Neither group contributes to the reported benchmark.

Another boosting library would enlarge the search on just four validation periods. Future comparisons should start with stronger retrieval and fresh periods, then consider learning to rank if pointwise scoring is the limiting factor.
