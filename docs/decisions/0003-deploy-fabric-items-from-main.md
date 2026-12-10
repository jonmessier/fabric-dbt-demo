# ADR 0003: `fabric/` is the source for Fabric items, deployed from `main`

**Status:** accepted · **Date:** 2026-12-01 (spike: docs/SPIKE.md items 26-29; `scripts/deploy.py`; Dev deployed
from `fabric/`) · **Amended:** 2026-12-09: the Git-connected sandbox workspace (`LPB-Data-Sandbox`, branch
`ws/sandbox`) is no longer part of the design; report styling comes back through `.\tasks.ps1 export-report`.
· **Supersedes:** ADR 0002 (no Fabric Git sync at all)

## Context

ADR 0002 kept every workspace off Fabric Git sync so the repo stays the only source of truth, and kept the
notebooks, pipeline and Power BI files in formats of our own (`notebooks/*.py`, a pipeline generated in
`pipeline.py`, `powerbi/`). A trial sync of `LPB-Data-Dev` on 2026-12-01 showed what goes wrong when the
deployed workspace itself is synced:

- Every script deploy shows up in the workspace as an uncommitted change, so Git and the scripts fight.
- Git sync exports *every* supported item. `wh_analytics.Warehouse` came out as ~300 table/view definitions that
  dbt creates (gold, silver, `audit` test tables, `tutorial_*`), and `dbt_lpb.DataBuildToolJob` as a second copy
  of `dbt/` (what ADR 0001 avoids).
- Committed files carry workspace and item IDs (notebook default lakehouse, the semantic model's OneLake URL,
  the dbt job's warehouse). Nothing secret was exposed, but the files only work in the workspace they came from.

The same trial showed that Fabric's own Git format is a good file format for these items, and that fabric-cicd
can deploy it to any workspace with the IDs rewritten.

## Decision

### `main` is deployed; no workspace is connected to Git
`LPB-Data-Dev` (later Test and Prod) is deployed from the repo only, by `.\tasks.ps1 deploy` (scripts and
fabric-cicd). No workspace of this project is connected to Git; `deploy.py` stops if the target workspace is.
Every change, to any item, is a change to files in the repo, reviewed and merged to `main` by pull request,
then deployed.

### What lives in `fabric/` (single source for these item types)
| Item | Old source | New source | Deployed by |
|---|---|---|---|
| `nb_ingest_bronze`, `nb_dbt_freshness`, `nb_dbt_alert`, `nb_dbt_notify` | `notebooks/*.py` | `fabric/<name>.Notebook/notebook-content.py` | fabric-cicd |
| `pl_daily_load` | generated in `scripts/pipeline.py` | `fabric/pl_daily_load.DataPipeline/pipeline-content.json` | fabric-cicd |
| `LPB Analytics` semantic model | `powerbi/...SemanticModel` | `fabric/LPB Analytics.SemanticModel` | fabric-cicd |
| `LPB Sales and Distribution` report | `powerbi/...Report` | `fabric/LPB Sales and Distribution.Report` | fabric-cicd |

`notebooks/` and `powerbi/` are removed. The files keep Fabric's own bytes (see the spike results below), so
they can be edited by hand and compared with what Fabric returns.

### What stays out of `fabric/` (script-deployed)
- `lh_bronze`, `wh_analytics` and the warehouse schemas: `scripts/provision.py` (lakehouse
  schemas off, `docs/BRONZE.md`). Warehouse objects belong to dbt.
- `dbt_lpb`: `scripts/dbt_job.py` from `dbt/` (ADR 0001).
- Tutorial notebooks (Fabric folder `Tutorials`): `scripts/tutorials.py` (they also run locally, and
  `nb_tutorial_setup` is generated from `tutorials/_tutorial.py`).

The deploy refuses a `fabric/` folder holding any item type outside the four above.

### Editing
- Notebooks, the pipeline and the semantic model (TMDL): edit the files in `fabric/` on a branch.
- The report: style it in the browser in Dev, then `.\tasks.ps1 export-report -Env dev` writes the service's
  definition back into `fabric/LPB Sales and Distribution.Report` (`definition.pbir` and `.platform` stay as they
  are). Commit on a branch, open a pull request, merge, deploy. Anything else edited in Dev's Fabric UI is
  overwritten by the next deploy.

### Environment IDs: `fabric/parameter.yml`
The files on `main` hold zero IDs. fabric-cicd rewrites ID positions on deploy with `parameter.yml`: regex
`find_replace` rules that match an ID by its position (e.g. the notebook's `default_lakehouse`, the workspace
segment of the OneLake URL) and replace it with a lookup such as `$workspace.$id` or
`$items.Lakehouse.lh_bronze.$id`. The rules match a real ID as well as zeros, so a file pasted from Fabric with
IDs in it still deploys correctly. **No literal IDs in `parameter.yml`.** This replaces the `{{WORKSPACE_ID}}`
placeholders in `powerbi.py` and the METADATA rewrite in `load_bronze.py`. The report's `byPath` →
`byConnection` switch is done by fabric-cicd.

### Secrets
Unchanged: the Teams webhook URL stays in `.env` and is copied to `lh_bronze Files/_config/` by a script, never
into git or the pipeline.

### Deploy order (`.\tasks.ps1 deploy -Env dev|test|prod`)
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
4. Notebook `notebook-content.py` as committed by Fabric vs. the current `notebooks/*.py`: same format?

**Results (2026-12-01, `docs/SPIKE.md` items 26–29):** 1 and 3 work, so no post-step patches the pipeline.
2: the connection belongs to an identity, not a workspace; `parameter.yml` takes it from `$ENV:LPB_DBT_CONNECTION_ID`,
which `deploy.py` sets by name (or from the deployed pipeline). 4: same format, but a blank line in a markdown
cell must be `# `; the files in `fabric/` round-trip through Fabric with only ID changes.

## Amendment 2026-12-09: no sandbox workspace
As accepted on 2026-12-01, this ADR also had a Git-connected sandbox workspace, `LPB-Data-Sandbox` on branch
`ws/sandbox`, where items would be edited in the Fabric UI, committed, and promoted to `main` by pull request.
It was built and tried on 2026-12-02 (first sync, a commit from Fabric, and branch out: `docs/SPIKE.md` item
30). It is dropped because:

- It added a second way to change items, with its own rules (which item types not to commit, IDs in every
  diff, update from Git after each merge), for little gain: only report styling really needs the browser.
- Its first sync committed the lakehouse, warehouse and dbt job, which `deploy.py` refuses. Every sandbox
  commit has to be checked for that by hand.
- That workspace is now a personal DP-700 study workspace, not part of this project.

Fabric Git integration stays a spike finding (items 26–30), not part of the demo. The `sandbox` environment,
`-Env sandbox`, the `git_sync` setting and the `ws/sandbox` branch are removed; the report export from ADR 0002
(`powerbi.py --export`) is back as `deploy.py --export-report`.

## Consequences
- One source per item, one way to change it (a pull request); Dev, Test and Prod are reproducible from `main`.
- No workspace is connected to Git. Dev's earlier trial connection is gone and must not be recreated.
- Report changes made in the browser are lost unless exported before the next deploy.
- Changes to script-deployed items (warehouse, dbt job, tutorials) are made in `dbt/`, `tutorials/` or the
  scripts.
