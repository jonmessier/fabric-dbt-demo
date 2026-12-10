# ADR 0002: The repo is the source of truth; no Fabric Git sync

**Status:** superseded by [ADR 0003](0003-deploy-fabric-items-from-main.md) (2026-12-01): `main` is still deployed from the repo and Dev is still never Git-synced, but a separate sandbox workspace now syncs with branch `ws/sandbox`, and `fabric/` is back as the single source for notebooks, the pipeline and the Power BI items · **Date:** 2026-12-01 · **Supersedes:** DESIGN v0.5, which planned Fabric Git sync for `LPB-Data-Dev` (folder `fabric/` on `main`), and the Git sync note in ADR 0001's consequences

## Context

DESIGN v0.5 planned to connect `LPB-Data-Dev` to GitHub with Fabric Git sync once the repo had a remote.
On 2026-12-01 that was tried with a GitHub fine-grained token and `scripts/connect_git.py`. It showed:

- Fabric Git sync is two-way. Connecting needs a first sync, and with an empty `fabric/` folder and a full
  workspace that first sync is a commit **from Fabric into the repo**. After that, anyone with access to the
  workspace can commit to `main` from the UI.
- Fabric writes its own definition of every item into `fabric/`: the lakehouse, warehouse, notebooks, pipeline,
  dbt job, semantic model and report. The repo already defines those in `notebooks/`, `dbt/`, `powerbi/` and the
  scripts, so every item would exist twice in git and could drift. For the dbt job this is the second copy of
  `dbt/` that ADR 0001 avoided.
- A read-only token would block Fabric's commits but leave the workspace showing uncommitted changes forever.

The demo is meant to show the client-grade pattern: what is in git is what runs.

## Decision

- The repo is the only source of truth for every workspace. Nothing is committed to git from a workspace.
- No workspace is connected to Git. `git_sync` is `false` for every environment in `config/environments.yml`;
  `scripts/connect_git.py`, the `git-sync` task and the `fabric/` folder are removed.
- Dev is deployed from the repo by the existing scripts (`setup`, `bronze`, `dbt-job`, `pipeline`, `powerbi`,
  `tutorials-deploy`), the same way Test/Prod will be deployed by `deploy.py`.
- If `deploy.py` uses fabric-cicd for some items, their definitions are written and kept in the repo, never
  exported from a workspace.
- The one round trip from Fabric stays explicit: report styling done in the browser is pulled with
  `.\tasks.ps1 powerbi -Export`, reviewed, and committed from the repo like any other change.

## Consequences

- Edits made in the Fabric UI are overwritten by the next deploy. Make the change in the repo and redeploy.
- No GitHub token is stored in Fabric. The tenant setting for GitHub sync is not needed by this project.
- Drift between a workspace and the repo isn't reported automatically. A redeploy fixes it; a drift check
  (compare each item's definition with what the scripts would publish) can be added later if needed.
