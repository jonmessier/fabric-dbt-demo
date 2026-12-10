# Fabric + dbt Demo — Design (v0.8)

**Status:** spike done (except service principal / OIDC); Dev deployed from the repo by `scripts/deploy.py` (fabric-cicd), bronze loaded and the full dbt build running in Fabric, locally and as the dbt job · **Owner:** Jon Messier · **Last updated:** 2026-12-09
**Repo:** `C:\Dev\dbt-tutorial` (Windows, Python 3.11, PowerShell), pushed to the public GitHub repo `jonmessier/fabric-dbt-demo` (remote `personal`) since 2026-11-16. `main` is deployed to Dev (later Test/Prod); no workspace is connected to Git, and every change reaches `main` by pull request ([ADR 0003](decisions/0003-deploy-fabric-items-from-main.md)). GitHub Actions are not set up yet.
**Guiding principle:** build it the way a real client would run it: real-looking source systems, daily loads, history tracking, data contracts, CI/CD, dev/test/prod. The dbt features are the stars, but each one shows up because the business needs it, not as a toy example.

Changes from v0.7 (ADR 0003 amended 2026-12-09): the Git-connected sandbox workspace (`LPB-Data-Sandbox`, branch `ws/sandbox`) is dropped; no workspace is connected to Git. The `sandbox` environment, `-Env sandbox` and the `git_sync` setting are removed. Report styling done in the browser comes back with `.\tasks.ps1 export-report -Env dev` (`deploy.py --export-report`). Fabric Git integration stays a spike finding (`docs/SPIKE.md` items 26–30).

Changes from v0.6 ([ADR 0003](decisions/0003-deploy-fabric-items-from-main.md), supersedes ADR 0002): `fabric/` is back as the single source for the notebooks, `pl_daily_load`, the semantic model and the report, in Fabric's Git format (one `<name>.<Type>` folder with `.platform` each); `notebooks/`, `powerbi/` and `scripts/powerbi.py` are gone. `scripts/deploy.py` (`.\tasks.ps1 deploy -Env dev|test|prod`) deploys every environment: provision → dbt job → fabric-cicd publish of `fabric/` with `fabric/parameter.yml` (regex rules, `$workspace`/`$items`/`$ENV` lookups, no literal IDs) → Teams webhook + model refresh. Dev, Test and Prod are never connected to Git; a Git-connected `LPB-Data-Sandbox` (branch `ws/sandbox`) was added for editing in the Fabric UI and dropped in v0.8. Spike items 26–29 (`docs/SPIKE.md`).

Changes from v0.5: Fabric Git sync dropped for Dev. The repo is the only source of truth and the scripts deploy every environment from it, Dev included; nothing in a workspace is committed back to git. No `fabric/` folder, no `connect_git.py` ([ADR 0002](decisions/0002-repo-is-source-of-truth-no-fabric-git-sync.md)).

Changes from v0.4.1 (spike results, `docs/SPIKE.md`): pinned to the dbt job runtime (dbt-core 1.11, dbt-fabric 1.10.0, which needs ODBC Driver 18); the dbt job is built from `dbt/` and published by `scripts/dbt_job.py`, not from the git-synced `fabric/` folder ([ADR 0001](decisions/0001-dbt-job-built-from-dbt-folder.md)); the job builds everything because it ignores `selector`; `dbt source freshness` can't run as a job operation; the pipeline refreshes the lakehouse SQL endpoint before dbt; `drop_dbt_tmp_relations` cleans up dbt-fabric's temp objects.

Changes from v0.4: the repo stays on the local machine for now. Everything runs from local scripts, including deploys to Test and Prod with `fabric-cicd`. Fabric Git sync for the Dev workspace and the GitHub Actions workflows are deferred until there is a remote.

Changes from v0.3.2: gold layer built. Brands and products are separate dimensions (taproom pours have a brand and a serving size but no ERP item); customers are a type 2 dimension straight from the snapshot; channel inventory is monthly because depletion reports are monthly; shipments are part of `fct_sales_line` rather than a separate fact; `fct_excise_tax_monthly` added; keys are readable business keys rather than integers; distributors now sell through 85-99% of each month's shipments so channel inventory never goes negative.

Changes from v0.3.1: intermediate models named for what they hold (`int_batch_summary`, `int_order_price_vs_list` prices at the order date); bronze loads every value as a string and tracks loaded files in `_ingest_log`; the notebook source lives in `notebooks/`; the excise-rate check warns in silver and becomes an error in the gold excise fact.

Changes from v0.3: ERP price list is effective-dated, so only customers need a snapshot; one generator script with `backfill` and `advance` subcommands; `ref_distributor` seed and `scripts/load_env.ps1` added; history lands as a full extract dated the business date.

Changes from v0.2: domain, silver engine, environments, capacity and identity decided (full tenant admin available); added `setup_identity.ps1` and tenant-settings prerequisites.

---

## 1. Goals

1. **Modular builds**: run one seed, one model, a model plus upstream/downstream, a layer, or only what changed.
2. **Unit tests**: prove business logic (margin, SKU mapping, fiscal calendar, SCD logic) with fixed inputs.
3. **Warnings vs errors, reviewable**: freshness and data tests that warn or fail by severity or threshold; results land in logs, `run_results.json`, and an `audit` schema in the Warehouse.
4. **Medallion**: Bronze (raw, as landed) → Silver (dbt: cleaned, conformed, history) → Gold (dbt: star schema, contracted).
5. **Gold feeds a semantic model** (phase 8).
6. **Scripted and Claude-friendly** end to end.

---

## 2. The business

**Larkspur & Pine Brewing Co.** (fictional), a regional craft beverage manufacturer in the Upper Midwest. About 60 SKUs (beer, seltzer, NA) in kegs, cans and bottles. Three channels:

| Channel | How it works | Revenue recognized from |
|---|---|---|
| **Wholesale (3-tier)** | sells to 3 distributors in MN/WI/IA, who sell to retailers and bars | ERP invoices (shipments to distributors) |
| **Taproom** | on-site sales | POS transactions |
| **Direct / events** | festivals, private events, metro self-distribution | ERP invoices |

### Business questions Gold must answer
1. Revenue, volume (barrels and cases) and **gross margin** by SKU, channel, region, fiscal period.
2. **Shipments vs depletions**: sold *to* distributors vs sold *through* to retailers → weeks of inventory in the channel.
3. **Price realization**: invoiced price vs the list price in effect on the order date, for the customer's price tier on that date (needs price and customer history).
4. **Production**: batch yield and loss %, cost per barrel, packaging efficiency.
5. **Account performance**: top and declining retail accounts (from depletions), new vs lost accounts.
6. Excise tax liability by state (rates are reference data).

---

## 3. Source systems (simulated) → Bronze

All generated by `scripts/generate_data.py` (deterministic random seed). Files land in a **landing zone** by system and date, like a real ingestion setup.

| # | System (stand-in for) | Feed | Format & cadence | Bronze tables |
|---|---|---|---|---|
| 1 | **ERP** (Business Central-style) | customers, items, price list, sales orders, order lines, shipments, invoices | CSV, daily incremental (changed rows) | `erp_customer`, `erp_item`, `erp_price_list`, `erp_sales_header`, `erp_sales_line`, `erp_shipment`, `erp_invoice_line` |
| 2 | **Brewery production** (Ekos/Orchestrated-style) | batches, ingredient usage, packaging runs, batch costs | JSON, daily | `prod_batch`, `prod_ingredient_usage`, `prod_packaging_run`, `prod_batch_cost` |
| 3 | **Taproom POS** (Square/Toast-style) | transactions and line items | JSON, daily | `pos_transaction`, `pos_line_item` |
| 4 | **Distributor depletion reports** | each distributor's monthly sell-through by retail account, **in their own SKU codes and account names** | CSV/XLSX, monthly, 3 different layouts | `dist_depletion_northland`, `dist_depletion_badger`, `dist_depletion_hawkeye` |

**Landing → Bronze:** `Files/landing/<system>/<yyyy-mm-dd>/…` → notebook `nb_ingest_bronze` appends to Delta tables in `lh_bronze`, adding `_source_file`, `_landed_date`, `_ingested_at` and recording each file in `_ingest_log` (see `docs/BRONZE.md`). Bronze is **append-only and never cleaned**.

**Time simulation:** the generator builds about 18 months of history up to a "business date" and lands it as one full extract in that date's folder (distributor reports land in the folder of the day each was received). `advance-day` drops the next day's files (new orders, a customer address change, a price change, a late-arriving file), so incremental models, snapshots and freshness checks do real work during the demo.

### Realistic data problems (planted on purpose)
| Problem | Where | dbt mechanism | Severity |
|---|---|---|---|
| POS file re-sent → duplicate transactions | `pos_transaction` | dedupe in stg (unit-tested) + `unique` | error if dupes survive |
| Distributor SKU code not in cross-reference | depletions | `relationships` to seed → **fix by adding a seed row** | warn |
| Distributor file late (one distributor a month behind the others) | depletions | singular test `assert_distributor_reports_not_late`; source freshness only covers "nothing loaded for 35/45 days" | warn |
| ERP feed not refreshed today | `erp_*` | `source freshness` on `_ingested_at` | warn 26h / error 50h |
| Invoice line with no matching shipment | ERP | relationships test | warn |
| Returns as negative qty | ERP | **valid**, modeled as credit, unit-tested | none |
| Batch yield > 100% (data-entry error) | production | custom test `between(0, 1.0)` | error |
| Missing excise rate for a state we ship to (an ND event account) | seed | `assert_excise_rate_for_every_sales_state` warns in silver; `not_null` on `fct_excise_tax_monthly.rate_per_barrel` errors in gold. Fix: add the state to the seed | warn, then error |
| Customer moved or changed tier mid-year | ERP customer | snapshot (SCD2) | none |
| List price change mid-period | ERP price list (effective-dated: `starting_date`, `ending_date`) | point-in-time join, unit-tested | none |

---

## 4. Platform architecture

```
 Landing (Files)      BRONZE                 SILVER                    GOLD                     (Phase 8)
 erp/ prod/ pos/  →  lh_bronze (Lakehouse) → wh_analytics.silver  →  wh_analytics.gold     →  Semantic model
 dist/            nb_ingest_bronze         stg_*, int_*, snapshots   dim_*, fct_* (contracted)   (Direct Lake)
                                           ▲ dbt (dbt-fabric)        ▲ dbt
                  seeds → wh_analytics.ref     audit schema: test failures + run log
```

### Decisions
| Decision | Choice | Rationale |
|---|---|---|
| Bronze | **Lakehouse** `lh_bronze`, Delta, append-only | standard Fabric landing pattern; notebook ingestion of JSON/CSV |
| Silver + Gold | **Fabric Warehouse** `wh_analytics`, schemas `ref` (seeds), `silver`, `snapshots`, `gold`, `audit` | `dbt-fabric` is the mature adapter, and Fabric's native **dbt job only supports Warehouse**; T-SQL is familiar to client teams |
| Silver on Lakehouse via `dbt-fabricspark` | **Not in v1**; optional "Act 2" | Spark session startup is slow for a live demo, and the dbt job can't run it |
| dbt reads Bronze | `sources:` over the lakehouse SQL endpoint, three-part names | no copy; lineage starts at Bronze |
| Packages | none in v1 (own generic tests and macros) | the dbt job runs `dbt deps` itself, but installing from the hub is untested (SPIKE item 11); try in Dev before adding `dbt_utils` |
| Gold stability | **model contracts** on `dim_`/`fct_` + `exposures:` for the semantic model | protects the semantic model from breaking changes |

### Workspaces and environments
| Workspace | Contents | How it's updated |
|---|---|---|
| `LPB-Data-Dev` | `lh_bronze`, `wh_analytics`, `dbt_lpb` (dbt job), the `fabric/` items (4 notebooks, `pl_daily_load`, `LPB Analytics`, `LPB Sales and Distribution`), tutorials folder | Deployed from `main` by `.\tasks.ps1 deploy -Env dev`; dbt also runs locally against it. **Never connected to Git**: edits made in Fabric are overwritten by the next deploy (report styling: export it first, `.\tasks.ps1 export-report -Env dev`) |
| `LPB-Data-Test` | same | `.\tasks.ps1 deploy -Env test` from the local repo; later on merge to `main` |
| `LPB-Data-Prod` | same | `.\tasks.ps1 deploy -Env prod -Yes`, run deliberately; later after approval in GitHub |
| `LPB-Analytics-<env>` *(later)* | semantic model, reports | separate BI workspace. For now the semantic model `LPB Analytics` and its report live in `LPB-Data-Dev` (decision 9) |

One capacity hosts everything (name set in `config/environments.yml`; `provision.py` lists available capacities if unset). Scripts take `-Env dev|test|prod` (the list in `config/environments.yml`); Dev is built first.

### Deploying (`scripts/deploy.py`, ADR 0003)
1. `provision.py`: workspace, lakehouse (schemas off), warehouse, schemas.
2. `dbt_job.py`: `dbt_lpb` from `dbt/` (ADR 0001); first, because the pipeline refers to it.
3. fabric-cicd: publish `fabric/` (`item_type_in_scope` = Notebook, DataPipeline, SemanticModel, Report) with `fabric/parameter.yml`, then unpublish orphans of those types. The tutorial notebooks (folder `Tutorials`, `tutorials.py`) are excluded. `parameter.yml` sets the notebook's default lakehouse, the OneLake URL in `expressions.tmdl`, the pipeline's workspace and dbt job IDs (`$items.DataBuildToolJob.dbt_lpb.$id` resolves although the dbt job is out of scope), and the dbt activity's connection (`$ENV:LPB_DBT_CONNECTION_ID`). fabric-cicd itself resolves the notebooks' logical IDs in the pipeline and switches the report's `byPath` to `byConnection`.
4. Post-steps: Teams webhook URL to `lh_bronze`, semantic model refresh (skipped while `gold` is empty).

Guards: `fabric/` may hold only those four types; no literal IDs in `parameter.yml`; a workspace connected to Git stops the deploy; prod needs `-Yes`.

`deploy.py --export-report` (`.\tasks.ps1 export-report -Env dev`) deploys nothing: it writes the report's definition from Fabric back into `fabric/LPB Sales and Distribution.Report` (keeping `definition.pbir` byPath and `.platform`), for styling done in the browser. Notebooks, the pipeline and the TMDL model are edited as files.

### Orchestration (`pl_daily_load`)
`Ingest bronze` (`nb_ingest_bronze`) → `Check source freshness` (`nb_dbt_freshness`) → **dbt job activity** (`dbt_lpb`, `dbt build`) → `Alert Teams` (`nb_dbt_alert`, runs when the dbt step completes, pass or fail). The Direct Lake model reframes automatically when gold changes, so there is no refresh step. Defined in `fabric/pl_daily_load.DataPipeline` and deployed by `deploy.py`; `.\tasks.ps1 pipeline -Env dev -Run` runs it.

- **`nb_dbt_freshness`** (Python notebook) does what the dbt job can't. It refreshes the lakehouse SQL endpoint metadata (otherwise new bronze rows reach the warehouse ~45 s later), takes the dbt project from `dbt_lpb`'s definition, installs the pinned dbt, and runs `dbt source freshness` as the notebook's identity (`authentication: fabricnotebook`). Warnings pass; a source in error fails the activity, so dbt doesn't build on stale data.
- **The dbt job activity** (`InvokeDataBuildToolJob`, `selectorName: nightly`, so the pipeline runs `dbt build --selector nightly`) needs a tenant-level `DataBuildToolJob` connection. Dev uses an OAuth connection created in the pipeline editor. Test/Prod will use a service-principal connection named in `config/environments.yml` (`dbt_connection`). The connection is tenant-level and belongs to an identity, not a workspace (SPIKE item 27): `deploy.py` takes it from `dbt_connection`, else the deployed pipeline, else the only `DataBuildToolJob` connection visible, and passes it to `parameter.yml`.
- The job reports Failed whenever dbt exits non-zero, including error-severity test failures, so the planted "act 1" defects turn it red.
- **`nb_dbt_alert`** (Python notebook) reads the newest run from `audit.dbt_run_log` and posts one Adaptive Card to a Teams channel through a Teams Workflows webhook: headline (`dbt build: 2 errors, 6 warnings, 7 skipped`), counts, each error and warning, and what was skipped. Each problem shows the model and column it is on and the kind of test, the test's `description` (dbt's message if it has none), and where it is declared with its severity; the `log_run_results` hook logs those with every result (`parent_model`, `column_name`, `test_kind`, `severity`, `declared_in`, `description`, plus `failures_relation` and `parent_relation`, which errors show as `Bad rows: select * from audit.<test>` and `Model: <schema>.<model>`; added to an existing table with `ALTER TABLE ... ADD`). `notify` = `problems` (default) or `always`. If the newest logged run is older than `max_age_hours`, the card says the dbt step logged nothing (it failed before `on-run-end`), which separates platform failures from data errors. The webhook URL is `TEAMS_WEBHOOK_URL` in `.env`; `deploy.py` (and `pipeline.py`) copy it to `lh_bronze` `Files/_config/teams_webhook_url.txt` so it never enters git or the pipeline definition. Without it the notebook does a dry run and saves the card to `Files/_alerts/`. If freshness fails, dbt and the alert are skipped; the failed pipeline run shows in the Monitoring hub.
- An empty warehouse (new environment, or after `reset`) needs a first build with unit tests last: the `fct_sales_line` unit test reads `{{ this }}`. `.\tasks.ps1 build -FirstBuild` builds everything except unit tests, then runs them. `deploy.py` does the same from the local venv, because the job can't. (The `--empty` bootstrap in plain `build` only covers a missing incremental table whose parents exist. Running the snapshot with `--empty` would close every customer's history, because it uses `invalidate_hard_deletes`.)

---

## 5. dbt project

```
dbt/
  dbt_project.yml  profiles.yml (env-var driven, no secrets)  selectors.yml  .sqlfluff (tsql)
  seeds/   ref_distributor.csv  ref_distributor_sku_xref.csv  ref_distributor_account_xref.csv  ref_channel.csv
           ref_state_region.csv  ref_excise_tax_rate.csv  ref_fiscal_calendar_445.csv  ref_uom_conversion.csv
  snapshots/  snap_erp_customer.sql   (the ERP keeps no customer history; the price list is already effective-dated)
  models/
    staging/erp/ prod/ pos/ dist/     _<system>__sources.yml (with freshness)  stg_<system>__<entity>.sql
    intermediate/  int_sales_lines_unioned (ERP + POS)  int_depletions_unioned (3 layouts → 1)
                   int_depletions_mapped (xref)  int_batch_summary (yield, cost per bbl)  int_order_price_vs_list
    marts/core/    dim_date (4-4-5)  dim_brand  dim_product  dim_customer (SCD2)  dim_distributor
                   dim_retail_account  dim_channel
           sales/  fct_sales_line (incremental, cost and margin)  fct_price_realization  fct_excise_tax_monthly
           channel/ fct_depletion  fct_channel_inventory_monthly
           production/ fct_batch
           _exposures.yml (the semantic model)  _marts__unit_tests.yml
  tests/generic/  between.sql  non_negative.sql
        singular/ assert_distributor_reports_not_late.sql  assert_excise_rate_for_every_sales_state.sql
                  assert_gold_revenue_reconciles_to_erp.sql  assert_no_unmapped_skus_in_gold.sql
  macros/  generate_schema_name.sql  log_run_results.sql (on-run-end → audit.dbt_run_log)
           drop_dbt_tmp_relations.sql (on-run-start/end: removes dbt-fabric's leftover __dbt_tmp objects)
  analyses/
```

### Layer rules (mirrored in CLAUDE.md)
- **stg_<system>__<entity>**: 1:1 with a source; rename, cast, trim, dedupe, standardize units. No cross-source joins. Views.
- **int_**: unions, mappings, business logic. Ephemeral or views. Not exposed to BI.
- **gold dim_/fct_**: star schema, surrogate keys, business-friendly names, **contract enforced**, documented. The only layer the semantic model reads.
- Every model: YAML description + tests. Every int_/fct_ with arithmetic or mapping: unit test. Every source: freshness.

### Feature showcase map
| dbt feature | Where it shows up for a real reason |
|---|---|
| **Seeds** | distributor SKU/account cross-references, excise rates, 4-4-5 fiscal calendar: business-owned reference data in git |
| **Run one / in series** | `dbt seed -s ref_distributor_sku_xref` → `dbt build -s ref_distributor_sku_xref+` after fixing an unmapped SKU |
| **Sources + freshness** | each system has freshness SLAs; a late distributor file warns, a stale ERP feed errors |
| **Unit tests** | 16: dedupe, returns as credits, barrels conversion, depletion layouts, unmapped SKUs, batch yield, price and tier at order date, 4-4-5 periods, incremental filter and costing, running channel inventory |
| **Data tests + severity** | warn/error thresholds per §3; `store_failures` → `audit` |
| **Snapshots (SCD2)** | customer tier/territory changes (the ERP overwrites them); price realization uses the effective-dated price list |
| **Incremental** | `fct_sales_line` reprocesses only lines loaded in the last 3 days (`delete+insert` on `sales_line_key`); `--full-refresh` when logic changes |
| **Contracts** | gold columns and types locked; a breaking change fails the build before it reaches Power BI |
| **Exposures + docs** | semantic model declared as an exposure; lineage from landing file to report |
| **Selectors / state** | `nightly`, `production_only`, `state:modified+` in CI (local runs only: the Fabric dbt job takes `select`/`exclude`, not selectors) |
| **Hooks** | `on-run-end` writes `audit.dbt_run_log`; `on-run-start`/`on-run-end` drop leftover `__dbt_tmp` objects |

### Demo selection commands
| Show | Command |
|---|---|
| One seed | `dbt seed -s ref_distributor_sku_xref` |
| Fix flows downstream | `dbt build -s ref_distributor_sku_xref+` |
| One model | `dbt run -s stg_pos__transaction` |
| Upstream of a fact | `dbt build -s +fct_depletion` |
| Everything the semantic model needs | `dbt build -s +exposure:lpb_semantic_model` |
| One source system end to end | `dbt build -s source:pos+` |
| A layer | `dbt build -s tag:gold` |
| Freshness | `dbt source freshness` |
| Unit tests only | `dbt test -s test_type:unit` |
| Only what changed | `dbt build -s state:modified+ --defer --state .\prod-artifacts` |
| Rebuild incremental | `dbt run -s fct_sales_line --full-refresh` |

### Reviewing warnings and errors
Console → `dbt\logs\dbt.log` → `target\run_results.json` / `sources.json` → `audit.dbt_run_log` + `audit.<test>` failure tables → Fabric dbt job Output tab / Monitoring hub (files in the item's OneLake folder `Output/<run>/logs/dbt.log` and `target/`) → (optional) a small "Data Quality" report on the audit schema.

---

## 6. Identity, tenant settings and CI/CD

Jon has full admin on the demo tenant, so all of this is scripted.

### Tenant settings to enable (admin portal; `setup_identity.ps1` prints the checklist and verifies what it can via API)
- dbt job (preview)
- Service principals can use Fabric APIs (scoped to a security group `sg-lpb-fabric-automation`)
- Users can create Fabric items

### Identity (`scripts/setup_identity.ps1`, Azure CLI)
- Entra app `app-lpb-fabric-cicd` + service principal, added to `sg-lpb-fabric-automation`.
- GitHub OIDC federated credentials for `repo:jonmessier/fabric-dbt-demo:environment:test` and `:prod` and `:pull_request` (no client secrets).
- Workspace roles: Contributor on Test/Prod (deploy), Contributor on Dev (CI builds into throwaway schemas).
- Outputs tenant ID / client ID to `.env` and prints the `gh secret set` / `gh variable set` commands (or runs them if `gh` is logged in).

### GitHub Actions (deferred: needs a GitHub remote)
| Trigger | Workflow | Does |
|---|---|---|
| Pull request | `ci.yml` | sqlfluff lint · `dbt parse` · `dbt build -s state:modified+ --defer` into a throwaway `ci_pr<N>` schema in Dev warehouse · post summary of warns/errors to the PR · drop schema |
| Merge to `main` | `deploy.yml` (test) | `fabric-cicd` publish to `LPB-Data-Test` · run pipeline · upload `manifest.json` artifact (state for next CI) |
| Manual approval | `deploy.yml` (prod) | same, to `LPB-Data-Prod` |

Local dev uses `az login` (dbt-fabric `authentication: CLI`).

---

## 7. Repo layout (builds on what's already in `C:\Dev\dbt-tutorial`)

```
dbt-tutorial/
  CLAUDE.md                  # repo map, layer rules, commands, do/don't; Claude reads first
  README.md                  # human quickstart (existing starter content moves to docs/ide-setup.md)
  bootstrap.ps1              # existing; extend for az, fab CLI, gh, pinned requirements
  tasks.ps1                  # one entry point: .\tasks.ps1 <task> [-Env dev]
  .vscode/                   # existing (keep)
  .gitignore                 # existing + .env, prod-artifacts/, data/landing/
  .env.example
  requirements.txt           # pinned dbt-core/dbt-fabric to Fabric dbt-job runtime
  config/environments.yml    # tenant, capacity, workspace and item names per env
  .claude/
    settings.json            # allow-list: dbt, .\tasks.ps1, python scripts, git (no push to main)
    commands/                # /add-source, /new-staging-model, /new-mart, /add-unit-test,
                             # /explain-last-run, /demo-reset, /advance-day
  .github/workflows/ci.yml  deploy.yml
  scripts/
    check_prereqs.ps1  load_env.ps1  setup_identity.ps1  provision.py  generate_data.py (backfill | advance)
    load_bronze.py (upload + run the ingest notebook)  dbt_job.py (dbt/ → dbt job item)
    pipeline.py (webhook copy; -Run)  deploy.py (provision + dbt job + fabric-cicd + post-steps)
    reset_demo.py  tutorials.py  teardown.py
  fabric/                    # Fabric items in Git format (ADR 0003); deployed by deploy.py
    nb_ingest_bronze.Notebook  nb_dbt_freshness.Notebook  nb_dbt_alert.Notebook  nb_dbt_notify.Notebook
    pl_daily_load.DataPipeline  LPB Analytics.SemanticModel  LPB Sales and Distribution.Report
    parameter.yml            # fabric-cicd: per-environment IDs by lookup, no literal IDs
  dbt/                       # the project (§5)
  data/landing/              # generated files (gitignored except a small sample)
  tutorials/                 # notebook series for the explainer videos: nb_tutorial_setup + _tutorial.py helpers,
                             # one folder per episode, rendered/ copies with outputs. Builds into the ci target's
                             # tutorial_* schemas (cloned from the real ones), never the pipeline's tables.
                             # .\tasks.ps1 tutorials (local, papermill) / tutorials-deploy (Fabric folder Tutorials)
  docs/DESIGN.md  BRONZE.md (what staging expects in bronze)  DEMO_SCRIPT.md  ide-setup.md  SPIKE.md  decisions/ (ADRs)
```

**Python env:** `.venv` holds **dbt-fabric only**, pinned to the Fabric dbt job runtime confirmed in the spike: dbt-core 1.11 (job: 1.11.8) and dbt-fabric 1.10.0. That adapter version uses pyodbc, so **ODBC Driver 18 for SQL Server** is a prerequisite and `profiles.yml` keeps its `driver:` line. Python stays 3.11 locally (the job uses 3.12). The Spark "Act 2" would get `.venv-spark`.

---

## 8. Demo storyline (~40 min, can be cut to 20)

1. **The business and the mess**: Larkspur & Pine's questions; peek at landing files: three distributor layouts, dupes in POS.
2. **Lineage**: `dbt docs`: landing → bronze → silver → gold → semantic model exposure.
3. **A new day arrives**: `advance-day`; `dbt source freshness` (one distributor late → warn); `dbt build --selector nightly`: incremental fact adds rows, snapshot records a customer move.
4. **Reference data is code**: unmapped distributor SKU warning → add one row to the xref seed → `dbt build -s ref_distributor_sku_xref+` → warning gone, depletions reconcile.
5. **Unit tests protect the margin math**: break returns handling → red unit test with diff → `build` refuses to materialize → fix.
6. **Errors stop the line**: batch yield 140% → error → downstream production facts skipped, sales still built; query `audit.dbt_run_log`.
7. **Contracts**: rename a gold column → build fails before Power BI breaks.
8. **Native in Fabric + CI/CD**: open a PR → CI comment with results → merge → deploy to Test → pipeline runs the dbt job → Monitoring hub.
9. **The business sees it**: Teams card from the alert notebook; report `LPB Sales and Distribution` (Sales & Margin, Distributor Sell-through) on the Direct Lake model. The "Unmapped distributor SKUs" card ties back to the warning in step 4.

---

## 9. Phases

| # | Phase | Exit criteria |
|---|---|---|
| 0 | Finalize design | ✅ done (v0.3) |
| 1 | **Spike** (½–1 day): see §10; results recorded in `docs/SPIKE.md` | ✅ done 2026-11-14, except fabric-cicd deploy of the dbt job and service principal / OIDC (need Test and identity) |
| 2 | Scaffold repo: CLAUDE.md, tasks.ps1, config, .claude/, pinned venv | ✅ runs on Windows, `.venv` rebuilt with the pinned versions; work on branch `feat/scaffold` (local) |
| 3 | Identity + provisioning scripts → Dev workspace | `.\tasks.ps1 setup -Env dev` idempotent ✅; identity still to do |
| 4 | Data generator + landing + bronze ingest + advance-day | ✅ `.\tasks.ps1 bronze -Env dev` uploads, runs the notebook in Fabric and refreshes the SQL endpoint |
| 5 | dbt: seeds → staging/sources → snapshots → int → marts; tests; unit tests; contracts; audit | ✅ runs on Fabric: 13 gold models, 145 data tests, 16 unit tests; only the planted tests fail |
| 6 | dbt job + pipeline in Dev; GitHub Actions CI (deferred until a remote exists) | pipeline runs the dbt job in Dev (done: ingest → freshness → dbt job, `.\tasks.ps1 pipeline -Env dev -Run`; Teams alert `nb_dbt_alert` added 2026-11-15) |
| 7 | Test/Prod workspaces + deploy from the local repo | `scripts/deploy.py` built 2026-12-01 (ADR 0003) and used for Dev: no item changed beyond the intended text fixes, and the pipeline and report work. Still to do: `-Env test`, `-Env prod` |
| 8 | Semantic model on Gold | Direct Lake model `LPB Analytics` + report `LPB Sales and Distribution` (2 pages), from `fabric/` (TMDL + PBIR), deployed by `deploy.py`. Built 2026-11-15 |
| 9 | Demo script, reset, rehearsal | dry run on time (`.\tasks.ps1 reset -Env dev -Yes` written) |

---

## 10. Spike checklist / risks

Results and evidence are in `docs/SPIKE.md`; the outcome is in brackets.

- dbt job runtime version in tenant → pin local `dbt-core`/`dbt-fabric` to match. [dbt-core 1.11.8 / dbt-fabric 1.10.0; pinned]
- `unit_tests:` and **model contracts** on Fabric Warehouse with that adapter version. [work; fixture rules in CLAUDE.md; column-level PK/unique constraints are silently dropped]
- **Snapshots** on Fabric Warehouse (`timestamp` strategy) at that version. [work]
- Three-part-name sources to `lh_bronze` from both local runs and the dbt job runtime. [work in both]
- `dbt source freshness` inside the dbt job / pipeline activity. [not a job operation; runs in `nb_dbt_freshness`, see §4]
- Packages in dbt job (if allowed, add `dbt_utils` later). [job runs `dbt deps`; hub install untested]
- How the dbt job item is represented in Git; `fabric-cicd` deploy of `DataBuildToolJob` with `parameter.yml` swapping the warehouse connection. [project files live inside the item (`Code/dbt/`); published by `dbt_job.py` instead, ADR 0001; fabric-cicd untested]
- Programmatic trigger of the dbt job (pipeline run API is the fallback). [works: `jobType=Execute`]
- Service principal + GitHub OIDC permissions on Fabric workspaces. [untested]
- `mssql-python` driver bundled with dbt-fabric 1.11: confirm no separate ODBC install needed. [moot: the runtime is 1.10, which needs ODBC Driver 18]

---

## 11. Decisions

| # | Decision | Status |
|---|---|---|
| 1 | Domain | **Decided:** Larkspur & Pine Brewing Co. (fictional craft beverage manufacturer) |
| 2 | Git host | **Decided 2026-11-16:** GitHub repo `jonmessier/fabric-dbt-demo` (now public). **2026-12-01:** `main` is deployed to Dev/Test/Prod by `deploy.py` ([ADR 0003](decisions/0003-deploy-fabric-items-from-main.md), superseding ADR 0002). **2026-12-09:** no workspace is connected to Git (the sandbox workspace was dropped); every change reaches `main` by PR. CI is not set up yet |
| 3 | OS / shell | **Decided:** Windows / PowerShell (`tasks.ps1`) |
| 4 | Silver engine | **Decided (v1):** Warehouse (dbt-fabric); Spark silver as optional Act 2 |
| 5 | Environments | **Decided:** Dev/Test/Prod, build Dev first |
| 6 | Capacity | **Decided:** use a capacity on the demo tenant (full admin); name in `config/environments.yml` |
| 7 | Identity for CI/CD | **Decided:** scripted Entra app + GitHub OIDC + tenant settings (`setup_identity.ps1`) |
| 8 | Audience | open, defaults to mixed (affects demo script only) |
| 9 | Power BI layer | **Decided for now:** Direct Lake on OneLake (no SQL endpoint dependency, no DirectQuery fallback, no collation issue), semantic model and report in the data workspace (`LPB-Data-<env>`). Source is `fabric/` in git (TMDL model, PBIR report); styling is done in the browser in Dev and pulled back with `.\tasks.ps1 export-report`, then committed on a branch. A separate `LPB-Analytics-<env>` workspace can come later |
