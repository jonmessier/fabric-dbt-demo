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

# # 03 · Reference data is code
# # **The one command to remember:** `dbt build -s my_seed+` (load the seed and rebuild everything that uses it).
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

# Stage this episode: `stage("03")` makes sure the temp copy of the distributor SKU cross-reference seed
# (`ref_distributor_sku_xref`) is in its "act 1" state: no Cranberry Bog Sour rows for Northland or Hawkeye.
# If the Dev project already has the fix, they are taken out of the temp copy only. Nothing in the repo or the
# dbt job changes.

# CELL ********************

stage("03")

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "jupyter_python"
# META }

# MARKDOWN ********************

# ## 1. The problem
# # Larkspur & Pine launched a new beer, **Cranberry Bog Sour** (brand code `CBS`), about two months ago. Each
# distributor reports sell-through in **its own product codes**, and a seed maps those codes to our ERP items.
# Someone added Badger Ridge's codes for the new beer. Nobody added Northland's. Hawkeye's are missing too,
# but its September report is the demo's late file and hasn't arrived yet, so there's nothing of theirs to
# map today. Episode 07 is about that file.
# # Northland's depletion rows still load (dbt never drops volume silently), but they can't be tied to a product, so
# they land on the `UNMAPPED` product. The new brand looks smaller than it is, and channel inventory is off.
# # Build the seed and everything downstream of it, the same command we'll use for the fix later. Look under
# **warnings and errors** for:
# # - `relationships(distributor_sku)` on the Northland staging model: codes not in the seed
# - `assert_no_unmapped_skus_in_gold`: the same gap, seen from the gold fact
# # (Other warnings are planted in the demo data on purpose and stay.)

# CELL ********************

dbt("build", "-s", "ref_distributor_sku_xref+")

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "jupyter_python"
# META }

# MARKDOWN ********************

# ## 2. Which codes are missing?
# # `int_depletions_mapped` keeps every depletion row and flags the ones it couldn't map (`is_sku_mapped = 0`).
# Group them by distributor and code. The distributor's own product description comes along, which is how a
# person would work out what the code means.

# CELL ********************

unmapped = sql(f"""
    select distributor_code, distributor_sku, product_description,
           count(*) as depletion_rows, sum(quantity) as units
    from {ref('int_depletions_mapped')}
    where is_sku_mapped = 0
    group by distributor_code, distributor_sku, product_description
    order by distributor_code, distributor_sku
""")
unmapped

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "jupyter_python"
# META }

# MARKDOWN ********************

# And what that does to the numbers in gold: units by distributor for the new brand and for the `UNMAPPED`
# product. (Units mix cases and kegs; barrels can't be computed for unmapped rows, because the package is
# unknown.) We'll compare this with the same query after the fix.

# CELL ********************

VOLUME_SQL = f"""
    select distributor_code, brand_code, sum(quantity) as units
    from {ref('fct_depletion')}
    where brand_code in ('CBS', 'UNMAPPED')
    group by distributor_code, brand_code
"""
before = sql(VOLUME_SQL)
before.pivot(index="distributor_code", columns="brand_code", values="units").fillna(0).astype(int)

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "jupyter_python"
# META }

# MARKDOWN ********************

# ## 3. What should they map to?
# # Look the descriptions up in the ERP item master (`stg_erp__item`). In this demo the distributors repeat our
# item description word for word, so a join is enough. In real life this is where a person from sales ops
# confirms the match, and that confirmation is what goes into the pull request.

# CELL ********************

mapping = sql(f"""
    select u.distributor_code, u.distributor_sku, i.item_no, i.item_description, i.brand_name, i.package_code
    from (select distinct distributor_code, distributor_sku, product_description
          from {ref('int_depletions_mapped')}
          where is_sku_mapped = 0) as u
    left join {ref('stg_erp__item')} as i
        on i.item_description = u.product_description
    order by u.distributor_code, u.distributor_sku
""")
assert mapping.item_no.notna().all(), "some codes matched no ERP item; check them by hand"
mapping

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "jupyter_python"
# META }

# MARKDOWN ********************

# ## 4. A seed is a CSV in the project
# # The mapping lives in `seeds/ref_distributor_sku_xref.csv`, next to the models, in git. Here are Badger Ridge's
# rows for the new beer, the ones someone did add:

# CELL ********************

SEED = PROJECT / "seeds" / "ref_distributor_sku_xref.csv"

def seed_lines() -> list[str]:
    return SEED.read_text(encoding="utf-8").splitlines()

def write_seed(lines: list[str]) -> None:
    # Same format as the file in the repo (\r\n line endings), so git would show only the rows that changed.
    SEED.write_text("\r\n".join(lines) + "\r\n", encoding="utf-8", newline="")

lines = seed_lines()
print(lines[0])
print("\n".join(l for l in lines if l.split(",")[-1].startswith("CBS-")))
print(f"... {len(lines) - 1} rows in total")

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "jupyter_python"
# META }

# MARKDOWN ********************

# A seed is declared in YAML like a model: a description, the column types to load it with, and **tests**. The
# `unique` test is on the pair (distributor, code), because two distributors can use the same code.

# CELL ********************

show_file("seeds/_seeds.yml", lines=(14, 28))

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "jupyter_python"
# META }

# MARKDOWN ********************

# The check that found the gap lives on the staging models: a `relationships` test from each distributor's
# `distributor_sku` to the seed, with `severity: warn`, because unmapped volume shouldn't stop the nightly
# build.

# CELL ********************

show_file("models/staging/dist/_dist__models.yml", lines=(13, 26))

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "jupyter_python"
# META }

# MARKDOWN ********************

# ## 5. Seeds get tests too
# # Before the real fix, a mistake: paste one of Badger Ridge's rows a second time, as happens with copy and paste
# in a spreadsheet. Build the seed and everything downstream, and look for the `unique` test on
# `ref_distributor_sku_xref`: it **fails with an error**, and the models downstream are **skipped**. A duplicate
# mapping would double-count those depletions, so the build stops before it reaches gold.

# CELL ********************

duplicate = next(l for l in lines if l.startswith("BADGER,LPCBS-16C,"))
write_seed(lines + [duplicate])
print(f"pasted twice: {duplicate}")
dbt("build", "-s", "ref_distributor_sku_xref+")

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "jupyter_python"
# META }

# MARKDOWN ********************

# Take the duplicate out again (put the file back the way it was).

# CELL ********************

write_seed(lines)
print(f"{len(seed_lines()) - 1} rows, no duplicate")

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "jupyter_python"
# META }

# MARKDOWN ********************

# ## 6. The fix: add the rows
# # One row per code from step 3, appended to the CSV. This is the whole fix; in the repo it would be a
# pull request that changes one file.

# CELL ********************

new_rows = [f"{r.distributor_code},{r.distributor_sku},{r.item_no}" for r in mapping.itertuples()]
write_seed(lines + new_rows)
print("seeds/ref_distributor_sku_xref.csv")
for row in new_rows:
    print(f"+ {row}")

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "jupyter_python"
# META }

# MARKDOWN ********************

# ## 7. Rebuild just that path
# # `dbt build -s ref_distributor_sku_xref+` loads the seed, runs its tests, then rebuilds and tests everything
# that uses it (episode 02). Look under **warnings and errors**: the Northland `relationships`
# warning and `assert_no_unmapped_skus_in_gold` are gone.

# CELL ********************

dbt("build", "-s", "ref_distributor_sku_xref+")

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "jupyter_python"
# META }

# MARKDOWN ********************

# The path that fix rebuilt:

# CELL ********************

lineage("ref_distributor_sku_xref+")

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "jupyter_python"
# META }

# MARKDOWN ********************

# ## 8. The numbers fix themselves
# # The same query as in step 2. Cranberry Bog Sour's units go up by exactly what the `UNMAPPED` product loses.

# CELL ********************

import matplotlib.pyplot as plt

after = sql(VOLUME_SQL)
import pandas as pd
compare = (pd.concat([before.assign(state="before"), after.assign(state="after")])
           .pivot_table(index=["state", "distributor_code"], columns="brand_code", values="units",
                        aggfunc="sum", fill_value=0)
           .reindex(["before", "after"], level=0))
display(compare.astype(int))

fig, axes = plt.subplots(1, 2, figsize=(10, 3.2), sharey=True)
for ax, state in zip(axes, ["before", "after"]):
    d = compare.loc[state]
    ax.bar(d.index, d.get("CBS", 0), color="#E8C15A", label="Cranberry Bog Sour")
    ax.bar(d.index, d.get("UNMAPPED", 0), bottom=d.get("CBS", 0), color="#F2A33A", label="UNMAPPED")
    ax.set_title(state)
    ax.spines[["top", "right"]].set_visible(False)
axes[0].set_ylabel("units (cases and kegs)")
axes[1].legend(frameon=False)
plt.tight_layout()
plt.show()

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "jupyter_python"
# META }

# MARKDOWN ********************

# ## 9. In real life
# # - **The change is a pull request.** The three rows are a diff on one CSV. A reviewer from sales ops checks the
#   mapping, and `git log -- dbt/seeds/ref_distributor_sku_xref.csv` shows who changed what, when and why,
#   for every mapping change since the file was created.
# - **CI builds only what changed.** dbt compares a seed's contents with the saved state, so
#   `dbt build -s state:modified+ --defer --state prod-artifacts` (episode 02) builds this seed and its
#   downstream, and nothing else.
# - **Changing a seed's columns** (adding or renaming one) needs `dbt seed --full-refresh` (or
#   `dbt build --full-refresh -s my_seed`), because dbt otherwise truncates and reloads the existing table.
# - **What belongs in a seed:** small, slow-changing, business-owned lists such as mappings, code lists,
#   calendars and rates. **What doesn't:** anything large or loaded by a system (that's a source), and anything
#   secret or personal, because the CSV is in git.
# # ## 10. Recap
# # - Reference data that drives the numbers belongs in the project as a **seed**: a CSV in git, loaded with
#   `dbt seed` or as part of `dbt build`.
# - Seeds get **descriptions, column types and tests**, like models. A bad edit fails the build before it reaches
#   gold.
# - The fix flows through with `dbt build -s my_seed+`.
# # Next: episode 04, unit tests protect the margin math.
# # ## 11. Clean up
# # Delete the temp copy of the project (with the edited seed).

# CELL ********************

cleanup()

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "jupyter_python"
# META }
