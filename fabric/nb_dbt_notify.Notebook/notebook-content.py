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

# # nb_dbt_notify
# 
# A reusable notebook that reports a dbt run to Microsoft Teams. Drop it into any Fabric project whose dbt
# project logs its results with the `log_run_results` on-run-end hook.
# 
# **The contract:** this notebook reads the table written by `log_run_results` (default `audit.dbt_run_log`,
# one row per model, seed, snapshot and test, all rows of a run sharing one `invocation_id`). The macro
# and the notebook travel together; the table's columns are the interface between them. Required columns:
# `invocation_id, target_name, resource_type, node_name, status, failures, message,
# execution_time_seconds, run_started_at`. Optional detail columns, used when present:
# `parent_model, column_name, test_kind, severity, declared_in, description, failures_relation,
# parent_relation`.
# 
# **Typical use:** last activity of a pipeline, after the dbt job, with the condition *Completed* (so it
# also runs when dbt fails, which is the run you most want to hear about). Pass it:
# * `since_utc = @pipeline().TriggerTime` so it reports *this* pipeline's dbt run, not an older one or a
#   developer's local run against the same warehouse
# * `target_name` = the dbt target the job uses (for example `prod`)
# * `pipeline_run_id = @pipeline().RunId`
# 
# **Which run it reports** (first rule that applies):
# 1. `invocation_id` set: exactly that run.
# 2. Otherwise the newest run matching `target_name` (if set) that started at or after `since_utc` (if set).
#    If `since_utc` is set and nothing matches, the dbt step never logged its results (it failed before
#    on-run-end: connection error, compile error, cancelled) and the card says so.
# 3. Without `since_utc`, a newest run older than `max_age_hours` is reported the same way.
# 
# **Where the Teams webhook URL comes from** (a Teams *Workflows* webhook: channel > ... > Workflows >
# "Send webhook alerts to a channel"; the URL is a secret):
# 1. Azure Key Vault, when `key_vault_url` is set: secret `webhook_secret_name`, read as the identity
#    running the notebook (for a pipeline, its owner), which needs *Get* on secrets. If the vault is set
#    but the read fails, the notebook fails: a misconfigured vault should not silently turn into a dry run.
# 2. Otherwise a text file in a lakehouse: `config_lakehouse` / `webhook_file`.
# 3. Neither: **dry run**. The card is built and, if `config_lakehouse` is set, saved to its
#    `Files/_alerts/` folder (paste it into https://adaptivecards.io/designer to preview); nothing is posted.
# 
# **When it fails the pipeline:** `fail_on = "never"` (default) only fails if it cannot read the log or
# Teams rejects the message; the dbt step already reports dbt's own failures. `"errors"` also fails when
# the run had errors or logged nothing; `"warnings"` also fails on warnings. It posts first, then fails.
# 
# Everything is looked up by name in the current workspace; no IDs are stored here.

# PARAMETERS CELL ********************

# These are the defaults. The pipeline can override any of them (base parameters of the notebook activity).

# --- What to read ---
warehouse_name = ""                      # required: the warehouse holding the run log
log_table = "audit.dbt_run_log"          # schema.table written by the log_run_results macro
target_name = ""                         # only runs of this dbt target ("" = any target)
since_utc = ""                           # only runs started at/after this UTC time; pass @pipeline().TriggerTime
invocation_id = ""                       # report exactly this dbt run (overrides the two above)
max_age_hours = 6                        # without since_utc: a newest run older than this = "no new results"

# --- How the card looks ---
title = ""                               # small line above the headline, e.g. "Contoso · nightly load"
job_label = "dbt build"                  # headline prefix: "dbt build: 2 errors" / "dbt build passed"
link_url = ""                            # the card's button; "" = this workspace in Fabric
max_lines = 8                            # errors/warnings listed per section; the rest are counted

# --- When to send, and when to fail ---
notify = "problems"                      # "errors"   = only errors (or no results)
                                         # "problems" = errors, warnings or skipped nodes
                                         # "always"   = also a short "passed" message
fail_on = "never"                        # "never" | "errors" | "warnings"
dry_run = False                          # True = build (and save) the card, don't post it

# --- Where the webhook URL lives ---
key_vault_url = ""                       # e.g. "https://kv-contoso-data.vault.azure.net/"
webhook_secret_name = "teams-webhook-url"
config_lakehouse = ""                    # lakehouse with the URL file (fallback) and Files/_alerts (dry runs)
webhook_file = "Files/_config/teams_webhook_url.txt"

pipeline_run_id = ""                     # set by the pipeline (@pipeline().RunId); shown on the card

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "jupyter_python"
# META }

# CELL ********************

# ---------------------------------------------------------------------------------------------------
# 1. Summarize a run and build the card. Pure Python, no Fabric calls: this cell can be tested outside
#    Fabric by feeding it rows shaped like the log table.
# ---------------------------------------------------------------------------------------------------
# dbt's statuses, and how they are grouped:
#   models / seeds / snapshots: success | error | skipped
#   tests:                      pass | warn | fail | error | skipped
# "fail" is a test that found bad rows with severity error; "error" is something that could not run at all
# (bad SQL, missing table). Both stop the downstream models, so both count as errors here.
# "warn" is a test with severity warn: logged, the run carries on.
# "skipped" is a node that did not run because something upstream errored.
from datetime import datetime, timezone

ERROR_STATUSES = {"error", "fail", "runtime error"}
BUILT_TYPES = ("model", "seed", "snapshot")
TEST_TYPES = ("test", "unit_test")


def summarize(rows):
    """Count the run's results and pick out what needs attention."""
    errors = [r for r in rows if r["status"] in ERROR_STATUSES]
    warnings = [r for r in rows if r["status"] == "warn"]
    skipped = [r for r in rows if r["status"] == "skipped"]
    passed = [r for r in rows if r["status"] in ("pass", "success")]
    seconds = sum(float(r.get("execution_time_seconds") or 0) for r in rows)
    return {
        "nodes": len(rows),
        "passed": len(passed),
        "errors": errors,
        "warnings": warnings,
        "skipped": skipped,
        "models_built": sum(1 for r in rows if r["resource_type"] in BUILT_TYPES and r["status"] == "success"),
        "tests_run": sum(1 for r in rows if r["resource_type"] in TEST_TYPES),
        "seconds": round(seconds),
    }


def parse_utc(value):
    """'2026-11-17T14:00:03.1234567Z' (a pipeline's TriggerTime) -> aware datetime in UTC. '' -> None.
    Python's fromisoformat takes at most 6 fractional digits; Fabric sends 7."""
    value = (value or "").strip()
    if not value:
        return None
    value = value.replace("Z", "+00:00")
    if "." in value:
        head, _, rest = value.partition(".")
        digits = "".join(c for c in rest if c.isdigit())
        value = f"{head}.{digits[:6]}{rest[len(digits):]}"
    parsed = datetime.fromisoformat(value)
    return (parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)).astimezone(timezone.utc)


def plain_name(node_name):
    """dbt names generic tests like 'relationships_stg_erp__invoice_line_shipment_no__shipment_no__ref_stg_'.
    Keep it, but cut it to something that fits on a phone."""
    return node_name if len(node_name) <= 70 else node_name[:67] + "..."


def issue_title(r):
    """What failed, in words a reader can place: 'int_batch_summary.yield_pct · between'.

    Built from the detail columns: the model the test is on, the tested column (generic tests only) and the
    kind of test. Singular tests show their own name, unit tests 'unit test <name>'. Returns None when the
    detail columns are missing (older log tables); the caller then shows dbt's node name."""
    kind, model = r.get("test_kind"), r.get("parent_model")
    if not kind:
        return None
    readable = {"singular": r["node_name"], "unit": f"unit test {r['node_name']}"}.get(kind, kind)
    if not model:
        return readable
    target = model + (f".{r['column_name']}" if r.get("column_name") else "")
    return f"{target} · {readable}"


def short_relation(relation):
    """'[wh].[audit].[between_...]' -> 'audit.between_...': schema.table, ready to paste into a query."""
    if not relation:
        return None
    parts = [p.strip("[]\"") for p in relation.split(".")]
    return ".".join(parts[-2:])


def issue_lines(issues, color, *, max_lines, log_table, where_to_look=False):
    """One small block per problem:
         line 1 (bold, colored): what failed, and how many rows
         line 2 (small):         what the test checks (its description), or dbt's message if it has none
         with where_to_look (errors only, so warnings stay short), in monospace to copy into a query:
           "Bad rows: select * from audit.<test>"   the failing rows dbt saved (store_failures)
           "Model:    silver.<model>"               the table or view the test is on
         last line (small, subtle): where the test is declared and its severity"""
    blocks = []
    for r in issues[:max_lines]:
        n = r.get("failures")
        rows_txt = f" · {n} row{'s' if n != 1 else ''}" if n else ""
        title = issue_title(r)
        items = [
            {"type": "RichTextBlock", "inlines": [
                {"type": "TextRun", "text": title or plain_name(r["node_name"]), "weight": "Bolder",
                 "color": color, "size": "Small"},
                {"type": "TextRun", "text": rows_txt, "color": color, "size": "Small"}]},
            {"type": "TextBlock", "text": (r.get("description") or r.get("message") or r["status"])[:400],
             "wrap": True, "size": "Small", "spacing": "None", "isSubtle": not r.get("description")},
        ]
        if where_to_look:
            bad_rows, model = short_relation(r.get("failures_relation")), short_relation(r.get("parent_relation"))
            for label, value in (("Bad rows", f"select * from {bad_rows}" if bad_rows else None),
                                 ("Model", model)):
                if value:
                    items.append({"type": "TextBlock", "text": f"{label}: {value}", "wrap": True,
                                  "fontType": "Monospace", "size": "Small", "spacing": "None"})
        where = " · ".join(part for part in (
            f"declared in {r['declared_in']}" if r.get("declared_in") else "",
            f"severity {r['severity']}" if r.get("severity") else "") if part)
        if title and where:
            items.append({"type": "TextBlock", "text": where, "wrap": True, "isSubtle": True,
                          "size": "Small", "spacing": "None"})
        blocks.append({"type": "Container", "spacing": "Small", "items": items})
    if len(issues) > max_lines:
        blocks.append({"type": "TextBlock", "size": "Small", "isSubtle": True,
                       "text": f"…and {len(issues) - max_lines} more in {log_table}"})
    return blocks


def headline_for(summary, *, job_label, no_results):
    """The card's headline and its Adaptive Card color: red for errors (or no results), amber for warnings
    or skips, green otherwise."""
    n_err, n_warn, n_skip = len(summary["errors"]), len(summary["warnings"]), len(summary["skipped"])
    if no_results:
        return f"{job_label}: no new results", "Attention"
    if n_err or n_warn or n_skip:
        parts = [f"{n} {word}{'s' if n != 1 and word != 'skipped' else ''}"
                 for n, word in ((n_err, "error"), (n_warn, "warning"), (n_skip, "skipped")) if n]
        return f"{job_label}: " + ", ".join(parts), "Attention" if n_err else "Warning"
    return f"{job_label} passed", "Good"


def build_card(summary, *, title, job_label, run_started_utc, invocation_id, target_name, no_results_reason,
               link_url, log_table, max_lines=8, pipeline_run_id=""):
    """The Teams message: an Adaptive Card (version 1.4, what Teams Workflows webhooks accept reliably)
    wrapped in the 'message' envelope a Workflows webhook expects. Designer:
    https://adaptivecards.io/designer (host app "Microsoft Teams")."""
    n_err, n_warn, n_skip = len(summary["errors"]), len(summary["warnings"]), len(summary["skipped"])
    headline, color = headline_for(summary, job_label=job_label, no_results=bool(no_results_reason))

    body = []
    if title:
        body.append({"type": "TextBlock", "text": title, "isSubtle": True, "size": "Small"})
    body.append({"type": "TextBlock", "text": headline, "weight": "Bolder", "size": "Large", "color": color,
                 "wrap": True, "spacing": "None"})

    if no_results_reason:
        body.append({"type": "TextBlock", "wrap": True, "text": no_results_reason})

    if summary["nodes"]:
        facts = [
            {"title": "Started", "value": f"{run_started_utc:%a %d %b %Y, %H:%M} UTC" if run_started_utc else "?"},
            {"title": "Models built", "value": str(summary["models_built"])},
            {"title": "Tests run", "value": str(summary["tests_run"])},
            {"title": "Passed", "value": f"{summary['passed']} of {summary['nodes']}"},
            {"title": "dbt time", "value": f"{summary['seconds'] // 60} min {summary['seconds'] % 60} s"},
        ]
        if target_name:
            facts.append({"title": "Target", "value": str(target_name)})
        body.append({"type": "FactSet", "facts": facts})

    common = {"max_lines": max_lines, "log_table": log_table}
    if n_err:
        body.append({"type": "TextBlock", "text": f"Errors ({n_err}): downstream models were skipped",
                     "weight": "Bolder", "color": "Attention", "spacing": "Medium"})
        body.extend(issue_lines(summary["errors"], "Attention", where_to_look=True, **common))
    if n_warn:
        body.append({"type": "TextBlock", "text": f"Warnings ({n_warn}): logged, the build carried on",
                     "weight": "Bolder", "color": "Warning", "spacing": "Medium"})
        body.extend(issue_lines(summary["warnings"], "Warning", **common))
    if n_skip:
        # Name the skipped models, seeds and snapshots; just count the tests.
        built = [r["node_name"] for r in summary["skipped"] if r["resource_type"] not in TEST_TYPES]
        n_tests = n_skip - len(built)
        text = ", ".join(built[:10]) + (f" and {len(built) - 10} more" if len(built) > 10 else "")
        if n_tests:
            text += f"{' plus ' if built else ''}{n_tests} test{'s' if n_tests != 1 else ''}"
        body.append({"type": "TextBlock", "text": f"Not built because of the errors: {text}", "wrap": True,
                     "size": "Small", "isSubtle": True, "spacing": "Medium"})

    footer = " · ".join(part for part in (
        f"dbt invocation {invocation_id}" if invocation_id else "",
        f"pipeline run {pipeline_run_id}" if pipeline_run_id else "") if part)
    if footer:
        body.append({"type": "TextBlock", "text": footer, "size": "Small", "isSubtle": True, "wrap": True,
                     "spacing": "Medium"})

    card = {
        "$schema": "http://adaptivecards.io/schemas/adaptive-card.json",
        "type": "AdaptiveCard",
        "version": "1.4",
        "msteams": {"width": "Full"},
        "body": body,
    }
    if link_url:
        card["actions"] = [{"type": "Action.OpenUrl", "title": "Open in Fabric", "url": link_url}]
    return {"type": "message", "attachments": [
        {"contentType": "application/vnd.microsoft.card.adaptive", "contentUrl": None, "content": card}]}


def decide(summary, *, no_results, notify, fail_on):
    """Whether to post and whether to fail the notebook afterwards."""
    has_errors = bool(summary["errors"]) or no_results
    has_problems = has_errors or bool(summary["warnings"]) or bool(summary["skipped"])
    should_post = {"errors": has_errors, "problems": has_problems, "always": True}[notify]
    should_fail = {"never": False, "errors": has_errors,
                   "warnings": has_errors or bool(summary["warnings"])}[fail_on]
    return should_post, should_fail

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "jupyter_python"
# META }

# CELL ********************

# ---------------------------------------------------------------------------------------------------
# 2. Check the parameters and connect
# ---------------------------------------------------------------------------------------------------
# pyodbc talks to the warehouse through "ODBC Driver 18 for SQL Server", which the Fabric Python runtime
# already has. The pyodbc package itself may not be installed, so make sure it is (a few seconds).
import subprocess
import sys

subprocess.run([sys.executable, "-m", "pip", "install", "--quiet", "--disable-pip-version-check", "pyodbc"],
               check=True)

import json
import re
import struct
import time
from itertools import chain, repeat

import notebookutils  # Fabric's helper library: tokens, secrets, file system, runtime context
import pyodbc
import requests

started = time.time()

problems = []
if not warehouse_name:
    problems.append("warehouse_name is required")
if not re.fullmatch(r"[A-Za-z_][\w]*\.[A-Za-z_][\w]*", log_table or ""):
    problems.append(f"log_table must be schema.table, got {log_table!r}")
if notify not in ("errors", "problems", "always"):
    problems.append(f"notify must be errors, problems or always, got {notify!r}")
if fail_on not in ("never", "errors", "warnings"):
    problems.append(f"fail_on must be never, errors or warnings, got {fail_on!r}")
try:
    since = parse_utc(since_utc)
except ValueError:
    problems.append(f"since_utc is not an ISO date/time: {since_utc!r}")
if problems:
    raise ValueError("Bad parameters: " + "; ".join(problems))

API = "https://api.fabric.microsoft.com/v1"
workspace_id = notebookutils.runtime.context["currentWorkspaceId"]


def fabric_api(path):
    """GET a Fabric REST endpoint as this notebook's identity."""
    headers = {"Authorization": f"Bearer {notebookutils.credentials.getToken('pbi')}"}
    resp = requests.get(f"{API}/{path}", headers=headers, timeout=60)
    resp.raise_for_status()
    return resp.json()


def find_item(item_type, name):
    """Look an item up by its display name in this workspace (no hard-coded IDs)."""
    items = fabric_api(f"workspaces/{workspace_id}/items?type={item_type}").get("value", [])
    match = [i for i in items if i["displayName"] == name]
    if not match:
        raise RuntimeError(f"{item_type} '{name}' not found in this workspace")
    return match[0]


warehouse = fabric_api(f"workspaces/{workspace_id}/warehouses/{find_item('Warehouse', warehouse_name)['id']}")
sql_server = warehouse["properties"]["connectionString"]
onelake_files = None
if config_lakehouse:
    lakehouse_id = find_item("Lakehouse", config_lakehouse)["id"]
    onelake_files = f"abfss://{workspace_id}@onelake.dfs.fabric.microsoft.com/{lakehouse_id}"
link_url = link_url or f"https://app.fabric.microsoft.com/groups/{workspace_id}"

print(f"Warehouse {warehouse_name}: {sql_server}")


def sql_connection():
    """Connect with an Entra token, the same way dbt-fabric does in a notebook. ODBC wants the token as a
    length-prefixed UTF-16-LE byte string in connection attribute SQL_COPT_SS_ACCESS_TOKEN (1256)."""
    token = notebookutils.credentials.getToken("https://database.windows.net/").encode("utf-8")
    encoded = bytes(chain.from_iterable(zip(token, repeat(0))))
    attrs = {1256: struct.pack("<i", len(encoded)) + encoded}
    conn_str = (f"Driver={{ODBC Driver 18 for SQL Server}};Server={sql_server},1433;"
                f"Database={warehouse_name};Encrypt=yes;TrustServerCertificate=no")
    return pyodbc.connect(conn_str, attrs_before=attrs, timeout=60)

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "jupyter_python"
# META }

# CELL ********************

# ---------------------------------------------------------------------------------------------------
# 3. Find the run and read its rows
# ---------------------------------------------------------------------------------------------------
DETAIL_COLUMNS = ["parent_model", "column_name", "test_kind", "severity", "declared_in", "description",
                  "failures_relation", "parent_relation"]

with sql_connection() as conn:
    cur = conn.cursor()

    cur.execute("select object_id(?)", log_table)
    if cur.fetchone()[0] is None:
        raise RuntimeError(f"{log_table} does not exist in {warehouse_name}. Is the log_run_results macro "
                           "installed as an on-run-end hook, and has dbt run against this warehouse yet?")

    if invocation_id:
        where, params = "invocation_id = ?", [invocation_id]
    else:
        clauses, params = [], []
        if target_name:
            clauses.append("target_name = ?")
            params.append(target_name)
        if since:
            # run_started_at is stored as UTC without a time zone; compare like with like.
            clauses.append("run_started_at >= ?")
            params.append(since.replace(tzinfo=None))
        where = " and ".join(clauses) or "1 = 1"
    cur.execute(f"select top 1 invocation_id, target_name, run_started_at from {log_table} "
                f"where {where} order by run_started_at desc", *params)
    latest = cur.fetchone()

    rows, run_id, run_target, run_started_utc = [], None, target_name, None
    if latest:
        run_id, run_target, run_started = latest
        run_started_utc = run_started.replace(tzinfo=timezone.utc)

        # Older versions of the macro wrote no detail columns: read them as null when missing.
        cur.execute("select name from sys.columns where object_id = object_id(?)", log_table)
        present = {r[0] for r in cur.fetchall()}
        details = ", ".join(c if c in present else f"cast(null as varchar(10)) as {c}" for c in DETAIL_COLUMNS)
        cur.execute(f"""
            select resource_type, node_name, status, failures, message, execution_time_seconds, {details}
            from {log_table}
            where invocation_id = ?
        """, run_id)
        columns = [c[0] for c in cur.description]
        rows = [dict(zip(columns, r)) for r in cur.fetchall()]

# Did the dbt step log anything for us?
filters = " and ".join(part for part in (f"target {target_name}" if target_name else "",
                                         f"since {since:%Y-%m-%d %H:%M} UTC" if since else "") if part)
if invocation_id and not latest:
    no_results_reason = f"No rows for dbt invocation {invocation_id} in {log_table}."
elif not latest:
    no_results_reason = (f"No dbt run in {log_table}{' for ' + filters if filters else ''}: the dbt step did "
                         "not log any results (it failed before its on-run-end hook, or did not run). "
                         "Check the pipeline run in Fabric.")
elif not since and not invocation_id:
    age_hours = (datetime.now(timezone.utc) - run_started_utc).total_seconds() / 3600
    no_results_reason = (f"The newest run in {log_table} started {age_hours:.0f} hours ago, so the latest dbt "
                         "step did not log any results. Check the pipeline run in Fabric."
                         if age_hours > max_age_hours else None)
else:
    no_results_reason = None
if no_results_reason:
    rows = []   # don't present an old run as if it were today's

print(f"Run {run_id or '(none)'} target {run_target or '?'}, "
      f"started {run_started_utc:%Y-%m-%d %H:%M} UTC, {len(rows)} nodes" if run_started_utc
      else "No matching run")
if no_results_reason:
    print(no_results_reason)

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "jupyter_python"
# META }

# CELL ********************

# ---------------------------------------------------------------------------------------------------
# 4. Build the card
# ---------------------------------------------------------------------------------------------------
summary = summarize(rows)
message = build_card(summary, title=title, job_label=job_label, run_started_utc=run_started_utc,
                     invocation_id=run_id if not no_results_reason else None, target_name=run_target,
                     no_results_reason=no_results_reason, link_url=link_url, log_table=log_table,
                     max_lines=int(max_lines), pipeline_run_id=pipeline_run_id)
headline, _ = headline_for(summary, job_label=job_label, no_results=bool(no_results_reason))
should_post, should_fail = decide(summary, no_results=bool(no_results_reason), notify=notify, fail_on=fail_on)
print(headline)
print(json.dumps({k: (len(v) if isinstance(v, list) else v) for k, v in summary.items()}, indent=2))

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "jupyter_python"
# META }

# CELL ********************

# ---------------------------------------------------------------------------------------------------
# 5. Send it (or save it, on a dry run)
# ---------------------------------------------------------------------------------------------------
def read_webhook_url():
    """Key Vault if configured (and it must work), else the lakehouse file, else '' (dry run)."""
    if key_vault_url:
        url = notebookutils.credentials.getSecret(key_vault_url, webhook_secret_name).strip()
        if not url:
            raise RuntimeError(f"Secret {webhook_secret_name} in {key_vault_url} is empty")
        return url, f"Key Vault secret {webhook_secret_name}"
    if onelake_files:
        try:
            url = notebookutils.fs.head(f"{onelake_files}/{webhook_file}", 4096).strip()
            if url:
                return url, f"{config_lakehouse}/{webhook_file}"
        except Exception:  # file missing: Teams not set up yet
            pass
    return "", "no webhook URL configured"


webhook_url, webhook_source = ("", "dry_run = True") if dry_run else read_webhook_url()
if webhook_url and not webhook_url.startswith("https://"):
    raise RuntimeError(f"The webhook URL from {webhook_source} does not start with https://")

if not should_post:
    outcome = f"not sent: nothing to report (notify = {notify})"
elif not webhook_url:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    if onelake_files:
        notebookutils.fs.put(f"{onelake_files}/Files/_alerts/{stamp}.json", json.dumps(message, indent=2), True)
        outcome = f"dry run ({webhook_source}): card saved to {config_lakehouse}/Files/_alerts/{stamp}.json"
    else:
        print(json.dumps(message, indent=2))
        outcome = f"dry run ({webhook_source}): card printed above"
else:
    resp = requests.post(webhook_url, json=message, timeout=30)
    # Workflows webhooks answer 202 Accepted; the older connectors answered 200.
    if resp.status_code not in (200, 202):
        raise RuntimeError(f"Teams rejected the message: {resp.status_code} {resp.text[:300]}")
    outcome = f"posted to Teams ({resp.status_code}, URL from {webhook_source})"

print(outcome)

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "jupyter_python"
# META }

# CELL ********************

# ---------------------------------------------------------------------------------------------------
# 6. Exit value for the pipeline (visible in the activity's output), or fail if fail_on says so
# ---------------------------------------------------------------------------------------------------
result = {
    "ok": not should_fail,
    "headline": headline,
    "outcome": outcome,
    "invocation_id": run_id if not no_results_reason else None,
    "target_name": run_target,
    "errors": len(summary["errors"]),
    "warnings": len(summary["warnings"]),
    "skipped": len(summary["skipped"]),
    "no_results": bool(no_results_reason),
    "seconds": int(time.time() - started),
}
print(json.dumps(result, indent=2))
if should_fail:
    # After posting, so the alert still goes out. The activity fails with the summary as its error.
    raise RuntimeError(f"fail_on = {fail_on}: {headline}. {json.dumps(result)}")
notebookutils.notebook.exit(json.dumps(result))

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "jupyter_python"
# META }
