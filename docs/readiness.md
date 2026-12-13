# What was verified

## Historical evidence

The original Windows replay reproduced the saved ordered recommendations for all 3,775 eligible customers. The original local suite passed 35 tests. Its historical replay test requires private model artifacts and is skipped in a clean review environment. The November 2011 observation window is closed to further model selection.

The [technical report](technical_report.md) gives the fixed aggregate results. The [methodology](methodology.md), [selection record](../reports/verified/selection.json), [forecasts summary](../reports/verified/forecast.json) and [evaluation](../reports/verified/test.json) preserve the original experiment. No model has been refit for this distribution.

## Distribution integrity

The earlier invoice notebook, individual recommendation screenshot and three individual case summaries were withheld. The final evaluation notebook and related prose refer to aggregate metrics only. The three review notebooks have cleared outputs. The original service launcher and personal documents are omitted.

Thirteen of the fourteen reference files are byte-identical to the original. In [verification.json](../reports/verified/verification.json), only the individual illustrations were removed. All remaining values are unchanged. The selection digest and the digest references in the forecast and test records remain intact.

- [Review pin](../configs/review.json) authenticates the aggregate file set for the distribution tests.
- [Original release pin](../configs/replay.json) identifies the complete private evidence. The test suite requires this pin to reject the reduced file set. Historical serving stays disabled until the original complete evidence and approved artifacts are available.

These checks detect accidental changes against trusted files. They do not establish who produced an untrusted copy. Keep original files and pins together in trusted storage.

## Pending verification

A passing hosted run requires the actual Ubuntu workflow to build and exercise both containers. Historical Docker parity is a separate check on a trusted host with the original private release. Neither result is claimed here. No live recommendation service has been deployed. See [operating boundaries](operations.md).
