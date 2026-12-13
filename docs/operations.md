# Operating boundaries

This distribution contains the service code, aggregate research evidence and synthetic tests. It contains no credentials, real purchase data or fitted model. The reviewed snapshot lives in a separate private repository with its own history.

## Hosted verification

The [manual GitHub Actions run](https://github.com/Hussain-memon06/next-basket-recommender-ml/actions/runs/49126618168) passed at commit `284e43b` on Ubuntu 24.04. The job built and tested both containers with synthetic orders, then removed the stack. The workflow runs only on manual dispatch. A push does not trigger it.

## Repeating the synthetic check

1. Review the [Private synthetic container verification workflow](../.github/workflows/checks.yml). It runs one standard Ubuntu job on the private repository's default branch. Its repository token has read-only contents permission. The workflow disables the uv action's cache and contains no artifact upload, image publish or deployment step.
2. Before dispatch, verify the owner's remaining included usage and billing controls. Review any other workflows or integrations that could run. Confirm that the three pinned actions are permitted. Only proceed with authorization.
3. For an approved rerun, open **Actions**, choose the workflow, select **Run workflow** and confirm the default branch. Verify that the job ran and every step passed. A skipped job is inconclusive.
4. Record the commit, run link, Docker versions, test counts, elapsed time and final usage. Review errors before any further run. Each attempt uses compute.

## What the synthetic check proves

The check generates two fictitious customers and a small logistic regression fixture in an isolated temporary directory. It creates short-lived credentials, builds the service images, checks loopback health and API authorization, compares a synthetic ranking and runs Streamlit's application harness inside the dashboard container. The dashboard reaches the API over the Compose network. Neither the historical artifact directory nor any customer files are mounted from the repository. Tests use synthetic artifacts generated during the job.

The fixture checks a returning and a non-returning customer, a baseline switch, service status and locking. It does not measure the historical gradient booster's accuracy or prove that the private artifacts load on Linux. The harness checks Streamlit application logic. Browser layout and real user sign-in require separate verification.

## Historical Docker replay remains deferred

The native Windows replay matched all 3,775 saved rankings. Keep the complete original release in controlled storage. The source code refuses to load the aggregate review as the private release. To verify historical predictions, use a trusted Linux host with a local Docker engine and Compose, the original release files and the locked runtime. Recheck integrity, compare the ordered five recommendations for every eligible customer, verify outcome separation and stop the stack. Keep the historical files outside Git and the image build context. Do not bypass checksum failures.

The [API guide](api.md) describes the fully provisioned private service. The [readiness notes](readiness.md) record the Windows replay and the hosted synthetic checks separately.
