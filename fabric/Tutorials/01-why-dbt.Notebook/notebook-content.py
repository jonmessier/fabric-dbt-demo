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

# # 01 · Why dbt?
# # **The one thing to remember:** every dbt model is just a `SELECT`. `ref()` and `source()` inside those
# SELECTs are how dbt learns the order to build things, and that map is the whole trick.
# # 📺 Video: *(link coming soon)*
# # **Setup.** The first cell runs the shared setup notebook: it installs dbt in Fabric, copies the dbt project
# to a temp folder and points it at the tutorial schemas. Look for the runtime (Fabric or local) and the setup
# time. (`%run` has to be alone in its cell in a Fabric Python notebook.)

# CELL ********************

%run nb_tutorial_setup

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "jupyter_python"
# META }

# MARKDOWN ********************

# Stage this episode's planted change in the temp copy. Episode 01 changes nothing, so `stage("01")` just says so.

# CELL ********************

stage("01")

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "jupyter_python"
# META }

# MARKDOWN ********************

# `dbt debug` checks the project, the profile and the connection. Look for the adapter (`fabric 1.10.0`, the
# version the Fabric dbt job runs), the schema `tutorial` and **Connection test: OK**.

# CELL ********************

dbt("debug")

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "jupyter_python"
# META }

# MARKDOWN ********************

# ## 1. The business
# # **Larkspur & Pine Brewing Co.** is a (fictional) regional craft brewery in the Upper Midwest: about 60 SKUs
# of beer, seltzer and NA drinks in kegs, cans and bottles. It sells through three channels:
# # | Channel | How it works | Where the sales come from |
# |---|---|---|
# | **Wholesale** | three distributors (MN, WI, IA) resell to bars and stores | ERP invoices to the distributors |
# | **Taproom** | pints and cans on site | the POS system |
# | **Direct / events** | festivals, private events, local self-distribution | ERP invoices |
# # The gold layer exists to answer questions like these:
# # - Revenue, volume and **gross margin** by product, channel, region and fiscal period
# - **Shipments vs depletions**: what we sold *to* distributors vs what they sold *through* to stores
# - Price realization, brewery yield and cost, top and declining accounts, excise tax by state
# # ## 2. The mess
# # The raw files are not ready for any of that. First, the three distributors each send a monthly depletion
# report **in their own layout**. Here is the first row of each one's August 2026 report, side by side.
# Look at the column names, the period format, the product codes and how quantity is expressed.

# CELL ********************

import pandas as pd

reports = {
    "Northland (CSV)": (landing("dist/*/northland_depletions_2026-08.csv")[0], ","),
    "Badger Ridge (CSV)": (landing("dist/*/badger_ridge_sales_202608.csv")[0], ","),
    "Hawkeye (pipe-delimited)": (landing("dist/*/HPW_DEPL_202608.txt")[0], "|"),
}
first_rows = {}
for name, (path, sep) in reports.items():
    row = pd.read_csv(path, sep=sep, dtype=str, nrows=1).iloc[0]
    first_rows[name] = pd.Series([f"{col} = {val}" for col, val in row.items()])
pd.DataFrame(first_rows).fillna("")

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "jupyter_python"
# META }

# MARKDOWN ********************

# Three periods (`2026-08`, `08/31/2026`, `202608`), three ways to count (cases and kegs in two columns, a
# quantity plus a unit, plain units), account names in mixed and upper case. And **the product codes are the
# distributors' own**. This is one of our products, North Shore Lager in 16 oz cans, in each distributor's
# words. The mapping lives in a seed (a CSV in the dbt project), which we'll meet again in episode 02.

# CELL ********************

xref = pd.read_csv(PROJECT / "seeds" / "ref_distributor_sku_xref.csv", dtype=str)
xref[xref.item_no == "NSL-C16"]

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "jupyter_python"
# META }

# MARKDOWN ********************

# Second, the taproom POS. One day's file was **sent twice**, so the same transaction IDs appear twice in the
# landing zone. Look for the file and how many transactions are duplicated.

# CELL ********************

pos = pd.concat(pd.read_json(p, lines=True, dtype=False)[["transaction_id"]].assign(file=p.name)
                for p in landing("pos/*/transactions_*.json"))
dupes = pos[pos.duplicated("transaction_id", keep=False)]
print(f"{len(pos):,} transactions in {pos.file.nunique()} files; "
      f"{dupes.transaction_id.nunique():,} transaction IDs appear more than once")
dupes.groupby("file").agg(rows=("transaction_id", "size"), duplicated_ids=("transaction_id", "nunique"))

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "jupyter_python"
# META }

# MARKDOWN ********************

# ## 3. Bronze keeps it as landed
# # The ingest notebook appends every file to a Delta table in the lakehouse `lh_bronze`, exactly as it arrived:
# **every column is a string**, nothing is fixed or deduplicated, and three columns record where each row came
# from (`_source_file`, `_landed_date`, `_ingested_at`). Look at the row counts and that all business columns are strings.

# CELL ********************

columns = sql("""
    select TABLE_NAME as table_name,
           count(*) as columns,
           sum(case when DATA_TYPE like '%char%' then 1 else 0 end) as string_columns,
           string_agg(case when DATA_TYPE not like '%char%' then COLUMN_NAME end, ', ') as other_columns
    from INFORMATION_SCHEMA.COLUMNS
    where TABLE_SCHEMA = 'dbo' and TABLE_NAME not like '[_]%'
    group by TABLE_NAME
""", target="bronze")
counts = sql(" union all ".join(f"select '{t}' as table_name, count_big(*) as rows from dbo.{t}"
                                for t in columns.table_name), target="bronze")
counts.merge(columns, on="table_name").sort_values("table_name").reset_index(drop=True)

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "jupyter_python"
# META }

# MARKDOWN ********************

# The duplicated POS transaction is in bronze twice, as landed. Fixing that is a job for the staging model,
# not for the ingest.

# CELL ********************

example = dupes.transaction_id.iloc[0]
sql(f"""
    select transaction_id, created_at, total, _landed_date, _ingested_at,
           right(_source_file, charindex('/', reverse(_source_file)) - 1) as source_file
    from dbo.pos_transaction
    where transaction_id = '{example}'
""", target="bronze")

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "jupyter_python"
# META }

# MARKDOWN ********************

# ## 4. A model is just a SELECT
# # Here is the staging model for Badger Ridge. The top half reads the bronze table through **`source()`** and
# keeps only the newest copy of each row (the dedupe that bronze leaves to us).

# CELL ********************

show_file("models/staging/dist/stg_dist__depletion_badger.sql", lines=(1, 18))

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "jupyter_python"
# META }

# MARKDOWN ********************

# The bottom half renames Badger's columns into the shared shape, turns `08/31/2026` into a date and `CS`/`KG`
# into `CASE`/`KEG`. Plain SQL, one `SELECT`; dbt decides whether it becomes a view or a table.

# CELL ********************

show_file("models/staging/dist/stg_dist__depletion_badger.sql", lines=(20, 45))

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "jupyter_python"
# META }

# MARKDOWN ********************

# One layer up, `int_depletions_mapped` translates every distributor's codes into our products. Look at the
# import CTEs at the top: each one is a **`ref()`** to another model or a seed. That's all dbt needs to know
# this model comes after them.

# CELL ********************

show_file("models/intermediate/int_depletions_mapped.sql", lines=(1, 33))

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "jupyter_python"
# META }

# MARKDOWN ********************

# When dbt compiles a model, each `ref()` becomes a real table or view name for the target you run against.
# Here that's the tutorial schemas:

# CELL ********************

print(ref("int_depletions_unioned"))
print(ref("ref_distributor_sku_xref"))

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "jupyter_python"
# META }

# MARKDOWN ********************

# ## 5. dbt draws the map
# # dbt reads every `source()` and `ref()` and builds a graph. `dbt ls` lists what a selection contains;
# `+fct_depletion` means "fct_depletion and everything upstream of it".

# CELL ********************

dbt("ls", "-s", "+fct_depletion")

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "jupyter_python"
# META }

# MARKDOWN ********************

# The same selection as a picture, left to right: bronze sources (brown), seeds (blue), staging and
# intermediate (gray), gold (yellow).

# CELL ********************

lineage("+fct_depletion")

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "jupyter_python"
# META }

# MARKDOWN ********************

# And everything the Power BI semantic model needs. The model is declared in the project as an
# **exposure** (orange), so dbt knows which gold tables it reads.

# CELL ********************

lineage("+exposure:lpb_semantic_model")

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "jupyter_python"
# META }

# MARKDOWN ********************

# ## 6. Build in order
# # `dbt build` runs seeds, models, snapshots and tests in graph order. Look at the order: seeds first, then
# staging, intermediate and gold, each model **followed by its tests** (a model whose tests fail stops what's
# downstream of it). The warnings are planted problems (a late distributor report, unmapped product codes);
# later episodes deal with them.

# CELL ********************

dbt("build", "-s", "+fct_depletion")

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "jupyter_python"
# META }

# MARKDOWN ********************

# ## 7. Gold answers a question
# # Shipments vs depletions: barrels we invoiced to each distributor per month vs barrels they report selling to
# stores. Two gold tables and a dimension, joined on business keys. Here are the last three months; look at sell-through (depleted as a share of shipped) and the gap for a distributor whose report hasn't arrived yet.

# CELL ********************

monthly = sql(f"""
    with shipped as (
        select d.distributor_name, datefromparts(year(s.sale_date), month(s.sale_date), 1) as month,
               sum(s.barrels) as shipped_bbl
        from {ref('fct_sales_line')} as s
        join {ref('dim_distributor')} as d on s.customer_no = d.erp_customer_no
        group by d.distributor_name, datefromparts(year(s.sale_date), month(s.sale_date), 1)
    ),
    depleted as (
        select d.distributor_name, f.report_month as month, sum(f.barrels) as depleted_bbl
        from {ref('fct_depletion')} as f
        join {ref('dim_distributor')} as d on f.distributor_code = d.distributor_code
        group by d.distributor_name, f.report_month
    )
    select s.distributor_name as distributor, s.month, cast(s.shipped_bbl as float) as shipped_bbl,
           cast(p.depleted_bbl as float) as depleted_bbl
    from shipped as s
    left join depleted as p on p.distributor_name = s.distributor_name and p.month = s.month
    where s.month >= dateadd(month, -12, (select max(report_month) from {ref('fct_depletion')}))
      and s.month <= (select max(report_month) from {ref('fct_depletion')})
    order by distributor, month
""")
recent = monthly[monthly.month.isin(sorted(monthly.month.unique())[-3:])].copy()
recent["sell_through_pct"] = 100 * recent.depleted_bbl / recent.shipped_bbl
recent.round(0).reset_index(drop=True)

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "jupyter_python"
# META }

# MARKDOWN ********************

# As a chart, one panel per distributor on the same scale. Where the orange line sits below the blue one,
# beer is piling up in the distributor's warehouse. A missing orange point is a month that distributor
# hasn't reported yet.

# CELL ********************

import matplotlib.pyplot as plt

distributors = sorted(monthly.distributor.unique())
fig, axes = plt.subplots(1, len(distributors), figsize=(12, 3.2), sharey=True)
for ax, name in zip(axes, distributors):
    d = monthly[monthly.distributor == name]
    ax.plot(d.month, d.shipped_bbl, color="#2a78d6", lw=2, label="shipped (sell-in)")
    ax.plot(d.month, d.depleted_bbl, color="#eb6834", lw=2, marker="o", ms=3, label="depleted (sell-through)")
    ax.set_title(name, fontsize=10, loc="left")
    ax.grid(axis="y", color="#e6e6e3", lw=0.8)
    ax.tick_params(axis="x", labelrotation=45, labelsize=8)
    ax.spines[["top", "right"]].set_visible(False)
axes[0].set_ylabel("barrels per month")
axes[0].legend(frameon=False, fontsize=8, loc="lower left")
fig.suptitle("Shipments vs depletions by distributor, last 12 months", x=0.01, ha="left", fontsize=11)
plt.tight_layout()
plt.show()

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "jupyter_python"
# META }

# MARKDOWN ********************

# ## 8. Recap
# # - A dbt model is a `SELECT` in a file. Staging cleans one source; intermediate combines; gold is the star
#   schema the semantic model reads.
# - `source()` and `ref()` are how dbt learns the map. From the map it gets the build order, the lineage and
#   the ability to select parts of the project.
# - Tests run right after the model they check, so bad data stops before it reaches gold.
# # **Next episodes**
# # - 02 · Build only what you need: [`02-build-only-what-you-need`](../02-build-only-what-you-need/02-build-only-what-you-need.ipynb)
# - 03 · *(coming soon)*
# - 04 · *(coming soon)*
# # ## 9. Clean up
# # Delete the temp copy of the project. Nothing in the repo or the dbt job was changed.

# CELL ********************

cleanup()

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "jupyter_python"
# META }
