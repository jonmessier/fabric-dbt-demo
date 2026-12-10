# dbt on Fabric: tutorial notebooks

Short notebooks that go with the explainer videos. Each episode makes one point about dbt using the
Larkspur & Pine Brewing Co. project in this repo: real source files, a real bronze lakehouse, and the same
dbt project the nightly pipeline runs.

| # | Episode | Remember | Video | Notebook | With outputs |
|---|---|---|---|---|---|
| 01 | [Why dbt?](01-why-dbt/README.md) | Every model is a `SELECT`; `ref()` draws the map | [**▶ Watch**](https://youtu.be/DCbHedoZBss)| [01-why-dbt.ipynb](01-why-dbt/01-why-dbt.ipynb) | [rendered](rendered/01-why-dbt.ipynb) |
| 02 | [Build only what you need](02-build-only-what-you-need/README.md) | `dbt build -s my_model+` | [**▶ Watch**](https://youtu.be/974_zCQQJgY) | [02-build-only-what-you-need.ipynb](02-build-only-what-you-need/02-build-only-what-you-need.ipynb) | [rendered](rendered/02-build-only-what-you-need.ipynb) |
| 03 | [Reference data is code](03-reference-data-is-code/README.md) | `dbt build -s my_seed+` | [**▶ Watch**](https://youtu.be/aU0J__8Z34k) | [03-reference-data-is-code.ipynb](03-reference-data-is-code/03-reference-data-is-code.ipynb) | [rendered](rendered/03-reference-data-is-code.ipynb) |
| 04 | *(coming soon)* | | | | |

## Just reading?

Open the **rendered** copies in [`rendered/`](rendered/). GitHub shows them with every output: tables, dbt
results and lineage charts. They were run end to end against the Dev workspace, then scrubbed. Server names,
IDs and user names are replaced with placeholders such as `<sql-endpoint>`, `<workspace-id>`, `<guid>` and
`<user>`, so a placeholder in an output is expected. The notebooks next to each README are the same notebooks
without outputs.

## What every episode does

The first code cell is `%run nb_tutorial_setup`. That notebook:

1. installs dbt in Fabric, pinned to the versions the Fabric dbt job runs (dbt-core 1.11, dbt-fabric 1.10.0);
2. loads the helpers: `dbt(...)` runs a dbt command and prints a short results table, `sql(...)` returns a
   DataFrame, `show_file(...)` shows a project file, and `lineage(...)` draws the graph for a selection;
3. copies the dbt project to a temp folder and points it at its **own schemas**: `tutorial_ref`,
   `tutorial_silver`, `tutorial_snapshots`, `tutorial_gold` and `tutorial_audit` in `wh_analytics`. It fills
   them with zero-copy clones of the real tables (`dbt clone`), so any selection can be built right away.

Nothing an episode does touches the tables the pipeline and Power BI read, the repo's `dbt/` folder or the
dbt job item. Some episodes plant a change in the temp copy (`stage("02")`). The last cell, `cleanup()`,
deletes the temp copy. The `tutorial_*` schemas stay, and the next setup re-clones them.

Setup takes about half a minute (plus the Python session start in Fabric).

## Run in Fabric

1. Deploy the notebooks (once, and after any change):
   ```powershell
   .\tasks.ps1 tutorials-deploy -Env dev
   ```
   This creates or updates `nb_tutorial_setup` and the episodes in the workspace folder **Tutorials**.
2. In `LPB-Data-Dev`, open **Tutorials** → an episode, and run the cells one at a time (or **Run all**).
   They are Python notebooks (not PySpark), so they start in seconds. No lakehouse needs to be attached.
   dbt and SQL run as you.

`-Run` also runs every episode through the Fabric job API and reports the setup time and each step's time and
results: `.\tasks.ps1 tutorials-deploy -Env dev -Run`.

## Run locally

Needs the repo's usual setup: `.venv` (`.\tasks.ps1 venv`), ODBC Driver 18, `az login`, and `.env` (see the
main README). Then:

```powershell
.\tasks.ps1 tutorials -Env dev              # every episode
.\tasks.ps1 tutorials -Env dev -Episode 02  # one episode
```

That installs [`requirements-tutorials.txt`](requirements-tutorials.txt) into `.venv` (the dbt pins stay as
they are), registers a Jupyter kernel named **dbt-tutorial**, runs the episodes with papermill, and writes the
scrubbed copies to `rendered/`. The task fails if anything sensitive survives the scrub, and it always deletes
the temp project (`tutorials/.tmp`).

To step through an episode yourself, open it in VS Code or Jupyter and pick the **dbt-tutorial** kernel. That
kernel is what makes `%run nb_tutorial_setup` find the setup notebook by name, as Fabric does. A different
kernel stops at the first cell with "File `nb_tutorial_setup.py` not found".

## Files

```
tutorials/
  README.md                    this page
  requirements-tutorials.txt   dbt pins (same as requirements.txt) + pandas, matplotlib, networkx, papermill
  nb_tutorial_setup.ipynb      shared setup (install, helpers, setup())
  _tutorial.py                 the helpers; pasted into nb_tutorial_setup when deployed to Fabric
  01-why-dbt/                  episode notebook + README
  02-build-only-what-you-need/
  03-reference-data-is-code/
  rendered/                    executed, scrubbed copies with outputs (written by .\tasks.ps1 tutorials)
  .tmp/                        local scratch (gitignored)
```

## For maintainers

- Notebooks are committed **without outputs**. `.gitattributes` runs them through `nbstripout`, which
  `.\tasks.ps1 tutorials` sets up as a git filter in `.git/config`. `rendered/` is excluded from the filter on
  purpose.
- Change the helpers in `_tutorial.py`, not in Fabric; `tutorials-deploy` pastes the file into the setup
  notebook. The pins in the setup notebook's first cell must match `requirements-tutorials.txt` (the deploy
  checks this).
- After changing an episode: run `.\tasks.ps1 tutorials -Env dev -Episode <nn>`, look at the rendered copy, then
  `.\tasks.ps1 tutorials-deploy -Env dev -Run -Episode <nn>`.
- To remove the tutorial schemas, drop the `tutorial_*` schemas in `wh_analytics` (the tables in them are clones).
- Fabric findings behind the design (Environment items don't load libraries into Python notebooks; `%run` must
  be alone in its cell) are items 24 and 25 in [docs/SPIKE.md](../docs/SPIKE.md).
