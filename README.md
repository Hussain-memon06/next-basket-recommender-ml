# Next-Basket Recommender

Which five products should a retailer suggest before a customer's next order? This project uses **1.07 million transaction lines** from [Online Retail II](https://doi.org/10.24432/C5CG6D) to reconstruct 36,415 purchase events and test whether machine learning can beat a simple strategy of recommending each shopper's most frequent purchases.

**Gradient boosting achieved 28.81% Precision@5, compared with 25.54% for personal frequency.** Across the 1,705 customers who returned in October–November 2011, that meant 279 more correct product suggestions in 8,525 slots. The gain was 3.27 percentage points (paired 95% bootstrap interval of 2.52 to 4.02 points).

[Technical report](docs/technical_report.md) · [Notebooks](#notebooks) · [Application](#application) · [Local synthetic check](docs/reproduction.md#local-synthetic-check) · [Reproduce the analysis](docs/reproduction.md#clean-run)

![Precision@5 across four validation periods and the October–November holdout](reports/figures/model_comparison.png)

## What the result means

The model is most useful for **reorders**. At least one suggestion matched the next basket for 68.74% of returning customers. Only 3 of the 2,456 matches were products the shopper had never purchased before.

The shortlist captured 37.24% of the average target basket. The model also recommended a narrower range of products than personal frequency (29.43% versus 50.34% catalogue coverage). One historical period cannot establish future performance or incremental sales. The data contains no inventory feed, recommendation exposures or randomized control group.

## How the experiment works

1. **Reconstruct purchases.** Reconcile overlapping worksheets, filter out charges and cancellations, and combine simultaneous invoices for each customer. Count each product once per event.
2. **Rank candidates.** For each customer with at least two prior events, retrieve up to 100 products using only earlier purchases. Score each customer–product pair using 23 features and recommend five distinct products.
3. **Validate over time.** Compare four ranking rules and six configurations of logistic regression, random forests and gradient boosting across four expanding validation periods. Give each period equal weight. Refit the selected model on fully observed history and save its rankings before opening the final test outcomes.
4. **Score the next basket.** Use the first eligible purchase in the next two calendar months. Precision@5 counts correct suggestions divided by five, averaged over returning shoppers. The complete basket counts, including products missed by retrieval. All 3,775 eligible shoppers received rankings. The 2,070 who did not return had no observed basket to score.

[Protocol](docs/methodology.md) · [Data checks](docs/data.md) · [Features and models](docs/features.md) · [Aggregate evidence](reports/verified/)

## Application

The Streamlit dashboard lets a reviewer compare the model with the frequency baseline, inspect five recommendations and reveal the next purchase separately. FastAPI scores products from the history available at the cutoff. A separate endpoint retrieves the outcome. The dashboard also shows aggregate performance, service health and request latency.

![Historical dashboard comparing ranking quality for 1,705 returning customers](reports/figures/dashboard.png)

This is a local historical demonstration. The repository includes the application code, aggregate results and synthetic tests. Customer histories and fitted models stay private. The [local synthetic check](docs/reproduction.md#local-synthetic-check) exercises both services with fictional shoppers and shuts them down automatically.

| Verification | Result |
|---|---|
| Historical replay on Windows | FastAPI reproduced all 3,775 saved rankings in exact order. |
| Synthetic Docker Compose integration | [GitHub Actions run 49126618168](https://github.com/Hussain-memon06/next-basket-recommender-ml/actions/runs/49126618168) verified Streamlit-to-FastAPI communication on Ubuntu while the repository was private. |
| Historical replay in Docker | Deferred. The frozen model has yet to be verified inside Docker. |

The [manual workflow](.github/workflows/checks.yml) runs its job only on a private repository's default branch. GitHub skips the job in a public repository. See the [verification record](docs/readiness.md), [operating guide](docs/operations.md) and [API reference](docs/api.md).

## Technology stack

| Area | Tools |
|---|---|
| Data preparation and SQL checks | Python 3.13, pandas, NumPy, SQLite, PostgreSQL |
| Modelling and analysis | scikit-learn, SciPy, Jupyter, Matplotlib |
| Application | FastAPI, Uvicorn, Streamlit |
| Testing and reproducibility | pytest, Ruff, uv, Docker Compose, GitHub Actions |

## Architecture

```mermaid
flowchart LR
    A[Two Excel sheets] --> B[SQL checks and purchase events]
    P[PostgreSQL import] -. Independent check .-> B
    B --> C[Historical snapshots]
    C --> D[Four ranking rules]
    C --> E[Retrieve up to 100 products]
    E --> F[23 features per pair]
    F --> G[Rolling validation and refit]
    D --> H[Store five suggestions]
    G --> H
    H --> I[Score against first future basket]
    B -. Outcome labels .-> I
    G --> J[FastAPI scoring]
    I --> K[Separate outcome lookup]
    J --> L[Streamlit replay]
    K --> L
```

The [Python modules](src/next_basket/) implement data preparation, model selection, evaluation and serving. The [reproduction guide](docs/reproduction.md) covers the locked environment and a fresh offline run using the UCI workbook.

## Notebooks

These notebooks read the included aggregate evidence. They require no private files or model training.

- [Customer behaviour](notebooks/02_customer_behaviour.ipynb) explores purchase frequency and basket sizes.
- [Validation](notebooks/03_validation.ipynb) compares candidates, models and feature ablations.
- [Held-out results](notebooks/04_held_out_results.ipynb) examines ranking quality and performance across shopper groups.

## Dataset attribution

Chen, D. (2012). [Online Retail II](https://doi.org/10.24432/C5CG6D) [Dataset]. UCI Machine Learning Repository. Licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

This project combines both worksheets, removes overlapping records, filters merchandise and groups transaction lines into purchase events for aggregate analysis.
