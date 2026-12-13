# Local historical replay API

FastAPI recomputes the five recommendations from a snapshot taken before 1 October 2011. Callers cannot supply features, a later cutoff or target data. Only the evaluation route opens the separate outcome bundle. Read the [operating guide](operations.md) before starting.

## Access

The [local reference](http://127.0.0.1:8765/docs) is a static page. The [OpenAPI schema](http://127.0.0.1:8765/openapi.json) describes the request fields. Neither page loads third-party scripts. Both are accessible without the key, as are the two health probes.

All other routes require an Authorization header. Its value consists of the word Bearer, a space and the current key. The dashboard adds it automatically. Never put keys in URLs or screenshots. The API checks the configured key for each protected request. The secret file named by BASKET_TOKEN_FILE takes precedence over BASKET_TOKEN. An unreadable or invalid file disables access. Keys must contain 32 to 256 printable ASCII characters without whitespace.

| Route | Result |
|---|---|
| GET /livez | Process liveness only |
| GET /health | Configured key and prediction snapshot ready, model name, cutoff and selection hash prefix |
| GET /monitor | Uptime, response counts grouped by status, rejected keys and recent prediction latency |
| GET /customers | Eligible customer IDs. The optional include_fallback boolean also includes shoppers with just one earlier event |
| GET /customers/{customer_id}/history | Prior baskets, newest first. Replace the braces and their contents with a numeric ID |
| POST /recommendations | Send a JSON object containing customer_id as a positive integer. Optional policy values are selected, learned and baseline. The default is selected |
| GET /evaluation/{customer_id} | First subsequent basket and metrics for the requested policy. The optional policy query parameter has the same choices |
| GET /models/metrics | Verified aggregate validation and final evaluation results |

A GET reads a resource. A POST submits a body to request a ranking without writing to the experiment. Recommendations include the ranked products, prior appearances and dates. Learned scores include a history sensitivity check. Rules have no numerical scores. A single-event shopper receives a popularity fallback outside the evaluation cohort. A non-returning eligible customer has no observed basket and null metrics.

## Failures

Missing or wrong credentials return 401 for protected calls. An unsupported host returns 400. Unknown IDs and out-of-cohort outcome requests return 404. Invalid bodies, extra fields and string IDs in a prediction body return 422. Configuration or bundle failures return 503. The readiness probe tests prediction availability. Run the full release check to test outcome retrieval as well.

Request IDs help correlate unexpected failures. Application counters omit IDs, paths, headers and bodies. The API returns customer-level data to authorized callers despite the dashboard aliases. Keep it on a trusted local machine.
