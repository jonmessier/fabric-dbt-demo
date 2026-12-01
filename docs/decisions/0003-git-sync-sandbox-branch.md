# ADR 0003: `main` is deployed; a sandbox workspace syncs with a branch

**Status:** accepted, built 2026-12-01 (spike: docs/SPIKE.md items 26-29; `scripts/deploy.py`; Dev deployed from `fabric/`) · **Date:** 2026-12-01 · **Supersedes:** ADR 0002 (no Fabric Git sync at all)

## Context

ADR 0002 kept every workspace off Fabric Git sync so the repo stays the only source of truth. That holds, but
Fabric Git integration (connect, commit, update from Git, branch out, conflicts) is part of DP-700, and the demo
should show it. A trial sync of `LPB-Data-Dev` on 2026-12-01 showed what goes wrong when the deployed workspace
itself is synced:

- Every script deploy shows up in the workspace as an uncommitted change, so Git and the scripts fight.
- Git sync exports *every* supported item. `wh_analytics.Warehouse` came out as ~300 table/view definitions that
  dbt creates (gold, silver, `audit` test tables, `tutorial_*`), and `dbt_lpb.DataBuildToolJob` as a second copy
  of `dbt/` (what ADR 0001 avoids).
- Committed files carry workspace and item IDs (notebook default lakehouse, the semantic model's OneLake URL,
  the dbt job's warehouse). Nothing secret was exposed, but the files only work in the workspace they came from.

## Decision

### Branches and workspaces
| Branch | Workspace | How the workspace changes |
|---|---|---|
| `main` | `LPB-Data-Dev` (later Test, Prod) | Deployed from the repo only (scripts + fabric-cicd). **Never connected to Git**, never edited in the browser. |
| `ws/sandbox` | `LPB-Data-Sandbox` (new) | Connected to Git, folder `fabric/`. Edit freely in Fabric, commit, update from Git. |

Promotion is a pull request `ws/sandbox` → `main`, reviewed on GitHub, then a deploy of `main` to Dev.
Short-lived feature branches (Fabric "Branch out to new workspace") follow the same rule: they merge into `main`
by PR, never by syncing a deployed workspace.

### What lives in `fabric/` (single source for these item types)
| Item | Old source | New source | Deployed by |
|---|---|---|---|
| `nb_ingest_bronze`, `nb_dbt_freshness`, `nb_dbt_alert`, `nb_dbt_notify` | `notebooks/*.py` | `fabric/<name>.Notebook/notebook-content.py` | fabric-cicd |
| `pl_daily_load` | generated in `scripts/pipeline.py` | `fabric/pl_daily_load.DataPipeline/pipeline-content.json` | fabric-cicd |
| `LPB Analytics` semantic model | `powerbi/...SemanticModel` | `fabric/LPB Analytics.SemanticModel` | fabric-cicd |
| `LPB Sales and Distribution` report | `powerbi/...Report` | `fabric/LPB Sales and Distribution.Report` | fabric-cicd |

`notebooks/` and `powerbi/` are removed. `powerbi.py --export` is no longer needed: style the report in the
sandbox and commit it.

### What stays out of `fabric/` (script-deployed, never committed from a workspace)
- `lh_bronze`, `wh_analytics` and the warehouse schemas: `scripts/provision.py` (lakehouse
  schemas off, `docs/BRONZE.md`). Warehouse objects belong to dbt.
- `dbt_lpb`: `scripts/dbt_job.py` from `dbt/` (ADR 0001).
- Tutorial notebooks (Fabric folder `Tutorials`): `scripts/tutorials.py` (they also run locally, and
  `nb_tutorial_setup` is generated from `tutorials/_tutorial.py`).

A Git-connected workspace still lists these as uncommitted; **don't commit them**. The deploy refuses a
`fabric/` folder holding any item type outside the four above, so a stray commit is caught at the PR/deploy
step rather than silently deployed.

### Environment IDs: `fabric/parameter.yml`
Fabric commits whatever IDs the sandbox has. fabric-cicd rewrites them on deploy with `parameter.yml`:
regex `find_replace` rules that match an ID by its position (e.g. the notebook's `default_lakehouse`, the
workspace segment of the OneLake URL) and replace it with a lookup such as `$workspace.$id` or
`$items.Lakehouse.lh_bronze.$id`. **No literal IDs in `parameter.yml`**, so recreating the sandbox doesn't
break it. This replaces the `{{WORKSPACE_ID}}` placeholders in `powerbi.py` and the METADATA rewrite in
`load_bronze.py`. The report's `byPath` → `byConnection` switch is done by fabric-cicd.

### Secrets
Unchanged: the Teams webhook URL stays in `.env` and is copied to `lh_bronze Files/_config/` by a script, never
into git or the pipeline. The GitHub token for the sandbox's connection lives only in the Fabric connection.

### Deploy order (`.\tasks.ps1 deploy -Env dev|sandbox|test|prod`)
1. `provision.py` (workspace, lakehouse, warehouse, schemas)
2. `dbt_job.py` (dbt job from `dbt/`)
3. fabric-cicd publish of `fabric/` with `item_type_in_scope` = Notebook, DataPipeline, SemanticModel, Report
   and `parameter.yml`; unpublish of orphans limited to those types
4. Post-steps: Teams webhook file, semantic model refresh (framing)

## To verify first (spike, record in `docs/SPIKE.md`)
1. Can `parameter.yml` resolve `$items.DataBuildToolJob.dbt_lpb.$id` when the dbt job is not in
   `item_type_in_scope`? If not, a post-step patches the pipeline's dbt activity (as `pipeline.py` does today).
2. The dbt activity's `externalReferences.connection` (a tenant-level DataBuildToolJob connection): one value
   for all environments (`_ALL_`), or per environment?
3. Does fabric-cicd resolve the pipeline's notebook references (Git exports them as logical IDs with a zero
   workspace ID) to the deployed notebooks automatically?
4. Notebook `notebook-content.py` as committed by Fabric vs. the current `notebooks/*.py`: same format? Diff
   after moving, so the first sandbox commit shows only ID changes.

**Results (2026-12-01, `docs/SPIKE.md` items 26–29):** 1 and 3 work, so no post-step patches the pipeline.
2: the connection belongs to an identity, not a workspace; `parameter.yml` takes it from `$ENV:LPB_DBT_CONNECTION_ID`,
which `deploy.py` sets by name (or from the deployed pipeline). 4: same format, but a blank line in a markdown
cell must be `# `; the files in `fabric/` round-trip through Fabric with only ID changes.

## Consequences
- One source per item; Dev, Test and Prod are reproducible from `main`.
- The sandbox's first commit after connecting shows the sandbox's IDs in the diff. That's expected; reviewers
  look past ID-only lines because `parameter.yml` rewrites them.
- Changes made in the sandbox to script-deployed items (warehouse, dbt job, tutorials) don't flow through Git;
  make them in `dbt/`, `tutorials/` or the scripts.
- Dev's earlier Git connection is gone and must not be recreated (CLAUDE.md says so).
