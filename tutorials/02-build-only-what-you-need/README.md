# 02 · Build only what you need

📺 Video: [Build only what you need on YouTube](https://youtu.be/974_zCQQJgY) · Notebook: [02-build-only-what-you-need.ipynb](02-build-only-what-you-need.ipynb)
· With outputs: [rendered/02-build-only-what-you-need.ipynb](../rendered/02-build-only-what-you-need.ipynb)

**The one command to remember:**

```
dbt build -s my_model+
```

The model and everything downstream of it: what a fix needs to reach the reports, and nothing else.

## What you'll learn

- Why rebuilding everything for a one-row fix wastes time and Fabric capacity, and how many nodes
  "everything" is (`dbt ls`, plus the timing of the last full build the Fabric dbt job ran).
- `-s my_model`: one model (`dbt run -s stg_pos__transaction`).
- `-s my_seed+`: a seed and everything downstream. The episode removes one Badger Ridge row from the
  distributor SKU cross-reference seed so the unmapped-SKU warning fires, then puts it back and runs
  `dbt build -s ref_distributor_sku_xref+`. The warning is gone, and only that path was rebuilt.
- `-s +my_model`: a model and everything upstream (`+fct_depletion`).
- Selecting by source and by tag: `source:pos+`, `tag:gold`.
- State: `state:modified+ --state <dir>` picks what changed since a saved manifest, even a comment. `--defer`
  lets a CI build use production tables for everything it didn't select.
- A cheat sheet of selectors.

## Run it in Fabric

1. `.\tasks.ps1 tutorials-deploy -Env dev` (once).
2. Open `LPB-Data-Dev` → folder **Tutorials** → **02-build-only-what-you-need**, and run the cells in order.

## Run it locally

`.\tasks.ps1 tutorials -Env dev -Episode 02` runs it and writes the rendered copy. To step through it, open
the notebook in VS Code with the **dbt-tutorial** kernel (registered by that task). See
[the tutorials README](../README.md#run-locally) for prerequisites.

## Where it builds

Into the tutorial schemas (`tutorial_ref`, `tutorial_silver`, `tutorial_gold`, ...), never the tables the
pipeline and Power BI use. The removed seed row and the edited model exist only in the temp copy of the
project, which `cleanup()` deletes. The other warnings (Northland product codes missing from the seed, a late
distributor report) are planted in the demo data on purpose and stay after the fix.
