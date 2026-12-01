# 01 · Why dbt?

📺 Video:  [Why dbt? on YouTube](https://youtu.be/DCbHedoZBss)· Notebook: [01-why-dbt.ipynb](01-why-dbt.ipynb) · With outputs:
[rendered/01-why-dbt.ipynb](../rendered/01-why-dbt.ipynb)

**The one thing to remember:** every dbt model is just a `SELECT`. `source()` and `ref()` inside those
SELECTs are how dbt learns the map, and from the map it gets the build order, the lineage and the tests.

## What you'll learn

- What the raw data looks like: three distributors sending the same kind of report in three layouts (with
  their own product codes), and a POS file that arrived twice.
- What bronze keeps: every file as landed, every column a string, plus `_source_file`, `_landed_date` and
  `_ingested_at`.
- That a staging model is plain SQL: read a `source()`, dedupe, rename, cast. An intermediate model is plain
  SQL with `ref()`s to other models and seeds.
- How dbt turns those references into a graph: `dbt ls -s +fct_depletion` and the lineage up to the Power BI
  semantic model.
- What `dbt build -s +fct_depletion` does, in order: seeds, staging, intermediate, gold, each model followed by
  its tests.
- How the gold layer answers a business question: shipments vs depletions by distributor and month.

## Run it in Fabric

1. `.\tasks.ps1 tutorials-deploy -Env dev` (once).
2. Open `LPB-Data-Dev` → folder **Tutorials** → **01-why-dbt**, and run the cells in order.

## Run it locally

`.\tasks.ps1 tutorials -Env dev -Episode 01` runs it and writes the rendered copy. To step through it, open
the notebook in VS Code with the **dbt-tutorial** kernel (registered by that task). See
[the tutorials README](../README.md#run-locally) for prerequisites.

## Where it builds

Into the tutorial schemas (`tutorial_silver`, `tutorial_gold`, ...), never the tables the pipeline and Power
BI use. This episode plants no change: `stage("01")` does nothing. The warnings in the build (a late
distributor report, unmapped product codes) are planted in the demo data on purpose.
