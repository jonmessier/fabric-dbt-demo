# Fabric notebook source

# METADATA ********************

# META {
# META   "kernel_info": {
# META     "name": "jupyter",
# META     "jupyter_kernel_name": "python3.11"
# META   },
# META   "dependencies": {}
# META }

# MARKDOWN ********************

# # 02 · Build only what you need
# # **The one command to remember:** `dbt build -s my_model+` (the model and everything downstream of it).
# # 📺 Video: *(link coming soon)*
# # **Setup.** The first cell runs the shared setup notebook: it installs dbt in Fabric, copies the dbt project
# to a temp folder and points it at the tutorial schemas. (`%run` has to be alone in its cell in a Fabric
# Python notebook.)

# CELL ********************

%run nb_tutorial_setup

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "jupyter_python"
# META }

# MARKDOWN ********************

# Stage this episode: `stage("02")` removes one row from the distributor SKU cross-reference seed
# (`ref_distributor_sku_xref`) in the temp copy, the mapping for Badger Ridge's code `LPNSL-16C` (North Shore
# Lager, 16 oz cans). That code is in every Badger report, so the "unmapped SKU" check will now warn. Nothing in
# the repo or the dbt job changes.

# CELL ********************

stage("02")

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "jupyter_python"
# META }

# MARKDOWN ********************

# ## 1. The problem
# # A business user fixes reference data all the time: a distributor starts using a new code, someone adds it to
# the seed. The fix is one CSV row. Rebuilding the whole warehouse for that wastes time and Fabric capacity;
# dbt's selectors build just the part of the graph the change touches.
# # First, the broken state. Build the seed and the Badger staging model. Look under **warnings and errors** for
# `relationships(distributor_sku) on stg_dist__depletion_badger`: Badger rows whose code isn't in the seed.
# (Warnings on other distributors are planted on purpose and stay for now.)

# CELL ********************

dbt("build", "-s", "ref_distributor_sku_xref", "stg_dist__depletion_badger")

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "jupyter_python"
# META }

# MARKDOWN ********************

# ## 2. Baseline: everything
# # How big is "everything"? `dbt ls` with no selection lists every node in the project.

# CELL ********************

dbt("ls")

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "jupyter_python"
# META }

# MARKDOWN ********************

# Rather than run all of that again, look at the last full build the Fabric dbt job ran (its
# `run_results.json`). Look at the node count and how long it took.

# CELL ********************

last_full_run()

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "jupyter_python"
# META }

# MARKDOWN ********************

# ## 3. `-s` one model
# # `-s` (`--select`) with a bare name runs exactly that node. Here: the staging view over the taproom POS
# transactions, the model that removes the re-sent duplicates from episode 01. One model, a second or two.

# CELL ********************

dbt("run", "-s", "stg_pos__transaction")

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "jupyter_python"
# META }

# MARKDOWN ********************

# ## 4. `+` downstream: the fix
# # Put the seed row back (in the temp copy), then build the seed **and everything downstream of it** with a `+`
# after the name. Look at what's included: the seed, the intermediate model that maps codes, the gold facts and
# dimension that use it, and their tests. Look under **warnings and errors**: the Badger warning is gone.

# CELL ********************

unstage("02")
dbt("build", "-s", "ref_distributor_sku_xref+")

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "jupyter_python"
# META }

# MARKDOWN ********************

# The path that fix just rebuilt. Compare it with the size of "everything" above.

# CELL ********************

lineage("ref_distributor_sku_xref+")

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "jupyter_python"
# META }

# MARKDOWN ********************

# ## 5. `+` upstream
# # A `+` **before** the name selects everything the model depends on: build a fact and all its inputs.
# List it first, then draw it, then build it.

# CELL ********************

dbt("ls", "-s", "+fct_depletion")

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "jupyter_python"
# META }

# MARKDOWN ********************

# Upstream of `fct_depletion`: three distributor feeds, the item master, and the seeds that map them.

# CELL ********************

lineage("+fct_depletion")

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "jupyter_python"
# META }

# MARKDOWN ********************

# And build it. Seeds first, then staging, intermediate and gold, each with its tests.

# CELL ********************

dbt("build", "-s", "+fct_depletion")

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "jupyter_python"
# META }

# MARKDOWN ********************

# ## 6. By source and by tag
# # Selectors aren't only model names. `source:pos+` is everything fed by the POS system; `tag:gold` is every
# node tagged `gold` (all models under `models/marts`, set once in `dbt_project.yml`). Listing proves the point;
# no need to build.

# CELL ********************

dbt("ls", "-s", "source:pos+")

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "jupyter_python"
# META }

# MARKDOWN ********************

# Every gold model (and its tests):

# CELL ********************

dbt("ls", "-s", "tag:gold")

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "jupyter_python"
# META }

# MARKDOWN ********************

# ## 7. State: only what changed
# # dbt can compare the project with a saved `manifest.json` (the project's "state" at some point, for example
# what's in production) and select what's different. Save the current manifest to a state folder, then change
# the batch summary model by adding a single comment line.

# CELL ********************

import shutil
STATE.mkdir(parents=True, exist_ok=True)
shutil.copy(PROJECT / "target" / "manifest.json", STATE / "manifest.json")

model = PROJECT / "models" / "intermediate" / "int_batch_summary.sql"
model.write_text(model.read_text() + "\n-- tutorial: even a comment counts as a change\n")
print(f"saved state to {STATE.name}/manifest.json; edited {model.name}")

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "jupyter_python"
# META }

# MARKDOWN ********************

# `state:modified` picks the nodes whose files changed since that manifest; the `+` adds everything downstream.
# Look for `int_batch_summary` and the gold `fct_batch` that reads it.

# CELL ********************

dbt("ls", "-s", "state:modified+", "--state", STATE)

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "jupyter_python"
# META }

# MARKDOWN ********************

# **`--defer`** is the other half. A pull-request build in its own schema only builds `state:modified+`; for
# every *unselected* model it refers to, `--defer --state <prod manifest>` makes `ref()` point at the
# production table instead of a table that doesn't exist in the PR schema. So CI can test one changed model
# without rebuilding the warehouse underneath it:
# # ```
# dbt build -s state:modified+ --defer --state prod-artifacts
# ```
# # ## 8. Cheat sheet
# # | Selector | Picks |
# |---|---|
# | `-s my_model` | just that model |
# | `-s my_model+` | the model and everything downstream (the fix flows through) |
# | `-s +my_model` | the model and everything upstream (everything it needs) |
# | `-s +my_model+` | both directions |
# | `-s my_seed+` | a seed and everything that uses it |
# | `-s source:pos+` | everything fed by one source system |
# | `-s tag:gold` | every node with a tag |
# | `-s +exposure:lpb_semantic_model` | everything a dashboard or semantic model needs |
# | `-s test_type:unit` | only unit tests |
# | `-s state:modified+ --state <dir>` | what changed since a saved manifest, plus downstream |
# | `--defer --state <dir>` | read unselected parents from the state's environment |
# | `--exclude ...` | remove nodes from any of the above |
# # ## 9. Clean up
# # Delete the temp copy of the project (with the edited model and the saved state).

# CELL ********************

cleanup()

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "jupyter_python"
# META }
