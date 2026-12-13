# What was verified

## Historical evidence

The original Windows replay reproduced the saved ordered recommendations for all 3,775 eligible customers. The original local suite passed 35 tests. Its historical replay test requires private model artifacts and is skipped in a clean review environment. The October–November 2011 observation window is closed to further model selection.

The [technical report](technical_report.md) gives the fixed aggregate results. The [methodology](methodology.md), [selection record](../reports/verified/selection.json), [forecasts summary](../reports/verified/forecast.json) and [evaluation](../reports/verified/test.json) preserve the original experiment. No model has been refit for this distribution.

## Distribution integrity

The earlier invoice notebook, individual recommendation screenshot and three individual case summaries were withheld. The final evaluation notebook and related prose refer to aggregate metrics only. The three review notebooks have cleared outputs. Personal documents and machine-specific launch scripts are omitted.

Thirteen of the fourteen reference files are byte-identical to the original. In [verification.json](../reports/verified/verification.json), only the individual illustrations were removed. All remaining values are unchanged. The selection digest and the digest references in the forecast and test records remain intact.

- [Review pin](../configs/review.json) authenticates the aggregate file set for the distribution tests.
- [Original release pin](../configs/replay.json) identifies the complete private evidence. The test suite requires this pin to reject the reduced file set. Historical serving stays disabled until the original complete evidence and approved artifacts are available.

These checks detect accidental changes against trusted files. They do not establish who produced an untrusted copy. Keep original files and pins together in trusted storage.

## Hosted synthetic Docker verification passed

[GitHub Actions run 49126618168](https://github.com/Hussain-memon06/next-basket-recommender-ml/actions/runs/49126618168) passed on 13 December 2026 at commit `284e43b` while the repository was private. The manual workflow skips its job in public repositories. The Ubuntu 24.04 runner used Docker Engine 28.0.4 and Compose 2.38.2. The test suite reported 35 passes and one expected skip for the private historical replay.

Both containers became healthy. Streamlit's test harness ran inside the dashboard container and reached FastAPI over the Compose network. The service returned the expected synthetic ranking, and the job removed the containers and network.

## Historical Docker verification deferred

The hosted run used two fictional customers and a small logistic regression model. Reproducing all 3,775 ordered rankings with the frozen gradient booster inside Docker remains deferred. The full historical replay passed on Windows. No live service was deployed. See [operating boundaries](operations.md).
