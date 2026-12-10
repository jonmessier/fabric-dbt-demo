# 03 · Reference data is code

📺 Video: [Reference data is code on YouTube](https://youtu.be/aU0J__8Z34k) · Notebook: [03-reference-data-is-code.ipynb](03-reference-data-is-code.ipynb)
· With outputs: [rendered/03-reference-data-is-code.ipynb](../rendered/03-reference-data-is-code.ipynb)

**The one command to remember:**

```
dbt build -s my_seed+
```

Load the seed, run its tests, and rebuild everything that uses it.

## What you'll learn

- How a missing mapping hides real volume: Cranberry Bog Sour launched, Badger Ridge's product codes were
  added to the distributor SKU cross-reference seed, Northland's weren't. Northland's depletions land on the
  `UNMAPPED` product, and a `relationships` test and a gold check warn. (Hawkeye's codes are missing too, but
  its September report is the demo's late file and hasn't arrived yet; episode 07 is about that file.)
- How to find the missing codes (`int_depletions_mapped` where `is_sku_mapped = 0`) and what they should map
  to (the ERP item master).
- What a seed is: a CSV in the project, in git, declared in YAML with a description, column types and tests.
- That seeds get tests too: a row pasted twice fails the seed's `unique` test and skips everything downstream.
- The fix: append the rows, then `dbt build -s ref_distributor_sku_xref+`. The warnings clear, and the units
  move from `UNMAPPED` to Cranberry Bog Sour (before and after, with a chart).
- In real life: the change is a pull request, `git log` is the audit trail, CI builds `state:modified+`,
  `--full-refresh` when a seed's columns change, and what does and doesn't belong in a seed.

## Run it in Fabric

1. `.\tasks.ps1 tutorials-deploy -Env dev` (once).
2. Open `LPB-Data-Dev` → folder **Tutorials** → **03-reference-data-is-code**, and run the cells in order.

## Run it locally

`.\tasks.ps1 tutorials -Env dev -Episode 03` runs it and writes the rendered copy. To step through it, open
the notebook in VS Code with the **dbt-tutorial** kernel. See [the tutorials README](../README.md#run-locally)
for prerequisites.

## Where it builds

Into the tutorial schemas (`tutorial_ref`, `tutorial_silver`, `tutorial_gold`, ...), never the tables the
pipeline and Power BI use. The seed edits exist only in the temp copy of the project, which `cleanup()`
deletes. To apply the same fix to the real project, use `.\tasks.ps1 demo-fix -Fix skus` (act 2 of the demo).
