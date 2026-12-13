# Operating boundaries

This distribution contains the service code, aggregate research evidence and synthetic tests. It contains no credentials, real purchase data or fitted model. Use a fresh repository for the reviewed snapshot. An empty private repository can receive a new initial commit without importing any previous author identities. Changing an existing repository's visibility would expose its older commits.

## Verify the snapshot

1. Review the **Private synthetic container verification** workflow. It is manual-only, limited to a private repository's default branch and uses one standard Ubuntu job. Its repository token has read-only contents permission. The workflow disables the uv action's cache and contains no artifact upload, image publish or deployment step.
2. Before dispatch, verify the owner's remaining included usage and billing controls. Review any other workflows or integrations that could run. Confirm that the three pinned actions are permitted. Only proceed with authorization.
3. After an approved upload, open **Actions**, choose the workflow, select **Run workflow** and confirm the default branch. Verify that the job ran and every step passed. A skipped job is inconclusive.
4. Record the commit, run link, Docker versions, test counts, elapsed time and final usage. Review errors before any further run. Each attempt uses compute.

## What the synthetic check proves

The check generates two fictitious customers and a small logistic regression fixture in an isolated temporary directory. It creates short-lived credentials, builds the service images, checks loopback health and API authorization, compares a synthetic ranking and runs Streamlit's application harness inside the dashboard container. The dashboard reaches the API over the Compose network. Neither the historical artifact directory nor any customer files are mounted from the repository. Tests use synthetic artifacts generated during the job.

The fixture checks a returning and a non-returning customer, a baseline switch, service status and locking. It does not measure the historical gradient booster's accuracy or prove that the private artifacts load on Linux. The harness checks Streamlit application logic. Browser layout and real user sign-in require separate verification.

## Historical replay

Keep the complete original release in controlled storage. The source code refuses to load the aggregate review as the private release. To verify historical predictions, use a trusted Linux host with a local Docker engine and Compose, the original release files and the locked runtime. Recheck integrity, compare the ordered five recommendations for every eligible customer, verify outcome separation and stop the stack. Keep the historical files outside Git and the image build context. Do not bypass checksum failures.

The [API guide](api.md) describes the fully provisioned private service. The [readiness notes](readiness.md) separate prior native measurements from pending hosted execution.
