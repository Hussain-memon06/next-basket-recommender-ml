# Reproduce the analysis

## Local synthetic check

To check the application in a fresh checkout, use Python 3.13 and uv from the repository root. The check needs no workbook, database, private model, Docker engine or GitHub Actions run. Leave local ports 8765 and 8501 free.

```powershell
uv run --locked python tests/check_stack.py
```

Here `uv` manages the project environment. `run` prepares that environment and starts the following program. The two hyphens introduce the `--locked` option, which requires the existing dependency lock to be current. The first run may download dependencies. `python` interprets the script at `tests/check_stack.py`. The slash separates the directory from the filename.

The script creates two fictional shoppers and a small logistic regression model in a temporary directory. Expect confirmations that the API matches the synthetic ranking, the dashboard checks passed and the supervisor closed the dashboard after a simulated API failure. Both services stop automatically.

## Clean run

Use Python 3.13 and uv. The reference run used Python 3.13.5, uv 0.11.7 and the versions in [uv.lock](../uv.lock). Begin in a clean checkout. Put the [UCI workbook](https://doi.org/10.24432/C5CG6D) at `data/online_retail_II.xlsx`. The Excel file must contain both original worksheets. No database service, credentials, GPU or web account are needed.

From the repository root in PowerShell, point uv to its own environment to preserve any existing notebook environment.

```powershell
$env:UV_PROJECT_ENVIRONMENT = "artifacts/runtime"
uv sync --locked
uv run --locked python run.py test
uv run --locked python run.py all
```

- The dollar sign accesses a PowerShell variable. The env prefix and colon address this shell's environment. The equals sign assigns a quoted relative directory to uv. The slash separates folders.
- uv sync installs dependencies, including development tools. The double-dash locked flag refuses to change the lock file.
- uv run starts a program in that environment. The locked flag again protects the dependency record. Python interprets run.py. Its final argument selects the test suite or every offline stage. The full offline run fits new models in this checkout.
- Use the same environment setting in each new terminal. Never point uv at a personal environment containing packages you need to preserve.

The package uses one CPU thread per training process for predictable resource use. Allow several GB of spare disk for the workbook, SQL database, dependencies, snapshots and fitted trees. The reference run is CPU-only. Forest training dominates runtime. Validation records include per-configuration seconds for context, including predictions and diagnostics. No performance guarantee applies to another machine.

## Stage order

| Argument to run.py | Work and persistent output |
|---|---|
| data | Validate Excel, derive SQLite tables and record checks in audit.json |
| explore | Summarize the first training era and plot its distributions |
| selection | Build nine cached development windows, score all models on four folds, freeze selection.json, then refit 12 ablations |
| retrieval | Audit the nine shortlists and compare equal-budget alternatives |
| holdout | Verify selection, estimate validation importance, refit and persist predictions, then score October–November once |
| report | Read back predictions, independently reconstruct first events with SQL, compare metrics and generate figures |
| test | Run tests, including synthetic service requests, without the workbook |
| verify | Check the original private release against its retained run and predictions |
| release | Verify, start both services, exercise the historical API and dashboard, and stop |
| serve | Start both native services and supervise their health |
| compose-release | Check a temporary container stack against the historical bundle and shut it down |
| compose | Run the interactive Compose stack on a supported local Docker host |
| smoke | Check an already running local API using a securely supplied session key |

The pipeline writes local evidence in `reports/experiment_results/`. The aggregate review copy is in `reports/verified/`. To reproduce from scratch use a new checkout without cached data, experiment outputs or models. The code preserves an existing final report and rejects changed selection inputs. Resume a partially completed analysis with its matching caches. If the selection file exists and validation models are missing, reproduce in a fresh checkout. An interrupted pre-selection fit restarts validation. Keep experimental forks in separate directories and treat the October test as already seen.

Compare the selection, every fold, candidate counts, ablation results and held-out metrics with the reference copy. Floating-point reductions, serialized model bytes and timings can differ across platforms. The file hashes protect a local run against inconsistency. They do not authenticate a model from an external source.

Select the runtime kernel from the repository root. The three numbered review notebooks use only the checked aggregate evidence, even after a local rerun. Their outputs are deliberately cleared.

## Separate reproduction from the reviewed application

The runner refuses to repeat offline stages over an existing final evaluation. It allows the first verification report if an earlier run stopped after evaluation. Work in a separate clean checkout to reproduce the research. Never change a checksum to make a fresh model look like the original.

The full service trusts a specific private release pinned by [replay.json](../configs/replay.json). Read the [operations guide](operations.md) before verifying the service. The aggregate distribution has its own test pin and cannot activate historical serving.

## Optional check against the existing PostgreSQL database

```powershell
psql -U postgres -d retail_intelligence -f sql/customer_eligibility.sql
```

The psql client runs the original SQL. The uppercase U flag selects the user, lowercase d selects the database, and f supplies a relative SQL file. Substitute your own authorized role. Do not store credentials in this repository. This historical invoice check returned 3,311 customers on the original import. To compare all event keys, replace only the file path with `sql/postgres_audit.sql` and compare its final hexadecimal digest with the event key digest in verification.json. Both queries are read-only.

## Hosted synthetic Docker check

[GitHub Actions run 49126618168](https://github.com/Hussain-memon06/next-basket-recommender-ml/actions/runs/49126618168) passed at commit `284e43b` while the repository was private. The manual [workflow](../.github/workflows/checks.yml) checked repository contents, locked dependencies, formatting, lint and tests. Its final step ran the synthetic check in Docker Compose on Ubuntu and verified that Streamlit could call FastAPI.

The job runs only on the default branch of a private repository. In a public repository GitHub skips it. Use the [local synthetic check](#local-synthetic-check) to exercise the application without a hosted run.

The separate `compose-release` check requires the original private release. Historical Docker verification remains deferred. The [readiness report](readiness.md) records the 3,775 historical rankings verified on Windows.

## Checks before sharing

The workflow has read-only repository permissions and no publishing step. Review staged names, diffs, Git identity and notebook outputs before sharing.
