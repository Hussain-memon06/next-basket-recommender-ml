# Next-Basket Recommender

Which five products should a retailer suggest before a returning shopper's next order? This project compares four simple ranking rules with logistic regression, random forests and gradient boosting on two years of [Online Retail II](https://doi.org/10.24432/C5CG6D).

**Held-out Precision@5 was 28.81% for gradient boosting and 25.54% for personal frequency.** The paired gain was 3.27 percentage points (95% customer bootstrap interval 2.52 to 4.02). Of 3,775 eligible customers, 1,705 returned within the two-month window.

![Validation and held-out performance](reports/figures/model_comparison.png)

## What the experiment measures

At each cutoff the customer must have at least two prior purchase events. Generate suggestions for everyone eligible. Score the **first** eligible purchase event in the next two calendar months. All products in that basket count, including those missed by retrieval. Simultaneous invoices form one event. Customers who do not return have no observed basket to score.

Four expanding validation periods select a configuration using equal-period mean Precision@5. The system freezes that selection, refits on all earlier fully observed labels, stores its forecasts and then opens the October–November 2011 outcomes. [Protocol](docs/methodology.md) · [Technical report](docs/technical_report.md) · [Evidence](reports/verified/)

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

Reusable logic lives in [src/next_basket](src/next_basket/). Review [customer behaviour](notebooks/02_customer_behaviour.ipynb), [selection](notebooks/03_validation.ipynb) and [held-out results](notebooks/04_held_out_results.ipynb) from the recorded aggregates. [Data decisions](docs/data.md) explain overlap, exclusions, invoice integrity and SQL parity. [Feature notes](docs/features.md) describe historical availability and ranking.

## Verify the service safely

[GitHub Actions run 49126618168](https://github.com/Hussain-memon06/next-basket-recommender-ml/actions/runs/49126618168) passed. The [manual workflow](.github/workflows/checks.yml) verified that Streamlit could call FastAPI in Docker Compose using synthetic orders. The native Windows replay matched all 3,775 saved historical rankings. Historical Docker verification remains deferred. See [verification scope](docs/readiness.md) and [workflow instructions](docs/operations.md).

The three notebooks and aggregate results can be reviewed without private files.

This review copy excludes real purchase histories, customer examples and fitted models. The historical service requires a separately controlled original release. The image below shows aggregate results from that service.

![Historical evaluation comparison](reports/figures/dashboard.png)

## Reproduce the analysis

See the [reproduction guide](docs/reproduction.md) for the dependency lock, independent offline analysis and synthetic service checks. The [API reference](docs/api.md) describes how the private replay keeps historical prediction and subsequent outcomes separate.

## Interpretation

The model works best as a reorder aid. It matched at least one item for 68.74% of returning shoppers, yet only three correct picks were new to the customer. The shortlist captured 37.24% of the average target basket. Ranking concentrated exposure on a smaller portion of the catalogue than the frequency rule. Future work should test wider retrieval and a separately evaluated discovery objective.

The source has no inventory feed, recommendation exposures or randomized control group. Evaluate incremental value with a customer-randomized experiment before claiming a commercial benefit. The service is scoped to a private, single-host historical demonstration.

## Attribution

Daqing Chen (2019), [Online Retail II](https://doi.org/10.24432/C5CG6D), UCI Machine Learning Repository, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). This project reconciles duplicate periods, filters merchandise and creates customer purchase events and aggregate analyses.
