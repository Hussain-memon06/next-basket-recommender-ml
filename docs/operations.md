# Operating boundaries

This portfolio repository contains service code, aggregate research evidence and synthetic tests. The workbook, customer histories, credentials and fitted model stay outside this distribution.

## Hosted verification

The [manual GitHub Actions run](https://github.com/Hussain-memon06/next-basket-recommender-ml/actions/runs/49126618168) passed at commit `284e43b` on Ubuntu 24.04 while the repository was private. The job built and tested both containers with synthetic orders, then removed the stack.

## Private-only workflow

The [workflow](../.github/workflows/checks.yml) accepts manual dispatch only. Its single job requires both a private repository and the default branch. GitHub skips the job when the repository is public, even after a manual dispatch. A skipped job provides no verification. Pushes and pull requests do not trigger the workflow.

The job has read-only access to repository contents. The three actions are pinned to commit hashes. The workflow disables the uv action's cache and has no artifact upload, image publishing or deployment step. Before any authorized private rerun, confirm the included allowance and billing controls. Record the commit, run link, test results and usage afterward.

For a fresh check in a public checkout, follow the [local synthetic check](reproduction.md#local-synthetic-check). It exercises the service and dashboard on the local machine without a hosted runner. The linked Ubuntu run records the Docker Compose test.

## What the synthetic check proves

The check generates two fictitious customers and a small logistic regression fixture in an isolated temporary directory. It creates short-lived credentials, builds the service images, checks loopback health and API authorization, compares a synthetic ranking and runs Streamlit's application harness inside the dashboard container. The dashboard reaches the API over the Compose network. Neither the historical artifact directory nor any customer files are mounted from the repository. Tests use synthetic artifacts generated during the job.

The fixture checks a returning and a non-returning customer, a baseline switch, service status and locking. It does not measure the historical gradient booster's accuracy or prove that the private artifacts load on Linux. The harness checks Streamlit application logic. Browser layout and real user sign-in require separate verification.

## Historical Docker replay remains deferred

The native Windows replay matched all 3,775 saved rankings. Keep the complete original release in controlled storage. The source code refuses to load the aggregate review as the private release. To verify historical predictions, use a trusted Linux host with a local Docker engine and Compose, the original release files and the locked runtime. Recheck integrity, compare the ordered five recommendations for every eligible customer, verify outcome separation and stop the stack. Keep the historical files outside Git and the image build context. Do not bypass checksum failures.

The [API guide](api.md) describes the fully provisioned private service. The [readiness notes](readiness.md) record the Windows replay and the hosted synthetic checks separately.
