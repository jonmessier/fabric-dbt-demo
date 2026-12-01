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

# # nb_tutorial_setup
# # Shared setup for every tutorial episode. Each episode's first code cell runs it with `%run nb_tutorial_setup`.
# # It does three things:
# # 1. **Installs dbt** (Fabric only). The Python notebook runtime doesn't have dbt, and a Fabric Environment can't
#    add libraries to a Python notebook yet (docs/SPIKE.md item 24), so this cell installs the same versions
#    the Fabric dbt job runs. pandas, matplotlib and networkx are pinned to the versions the runtime already
#    has, so pip leaves them alone. Locally the `.venv` already has everything (`tutorials/requirements-tutorials.txt`).
# 2. **Loads the helpers** (`dbt()`, `sql()`, `show_file()`, `lineage()`, ...). In the repo they live in
#    `tutorials/_tutorial.py`; in Fabric, `.\tasks.ps1 tutorials-deploy` pastes that file into the cell below.
# 3. **Prepares a scratch copy of the project** with `setup()`: copies the dbt project to a temp folder (from the
#    dbt job item `dbt_lpb` in Fabric, from `dbt/` locally), writes a profile, and clones the warehouse's real
#    tables into the tutorial schemas (`tutorial_ref`, `tutorial_silver`, `tutorial_gold`, ...).
#    Everything the episodes build lands there, never in the tables the pipeline and Power BI use.

# CELL ********************

# Pinned like tutorials/requirements-tutorials.txt (tutorials-deploy checks that they match).
PINS = ["dbt-core~=1.11.0", "dbt-fabric==1.10.0",
        "pandas==2.1.4", "numpy==1.26.4", "matplotlib==3.8.2", "networkx==3.6.1", "pygments==2.20.0"]

import importlib.util, os, subprocess, sys, time
if importlib.util.find_spec("notebookutils"):   # Fabric: install into this session
    started = time.time()
    subprocess.run([sys.executable, "-m", "pip", "install", "--quiet", "--disable-pip-version-check", *PINS],
                   check=True)
    os.environ["TUTORIAL_PIP_SECONDS"] = str(round(time.time() - started))   # shown by setup()

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "jupyter_python"
# META }

# MARKDOWN ********************

# The helpers. Locally this imports `tutorials/_tutorial.py`; in Fabric the file's code is in this cell.

# CELL ********************

# tutorials/_tutorial.py, pasted in by .\tasks.ps1 tutorials-deploy. Edit the file in the repo, not here.
"""Helpers for the Larkspur & Pine dbt tutorial notebooks (tutorials/).

Every episode starts with `%run nb_tutorial_setup`, which loads this file and calls setup(). The same
notebook runs in two places:

  Fabric (notebookutils is importable): tutorials-deploy pastes this file into the setup notebook. The dbt
      project is copied out of the dbt job item (dbt_lpb), the same way nb_dbt_freshness does it, and dbt
      and SQL run as the notebook's identity (authentication: fabricnotebook).
  Local (the "dbt-tutorial" kernel on .venv): dbt/ is copied to tutorials/.tmp/dbt, auth is `az login`
      (authentication: CLI), and names come from config/environments.yml and .env like the scripts.

Builds never touch the tables the pipeline and Power BI use. The profile uses the project's `ci` target,
whose generate_schema_name puts the target schema in front of every schema, so the tutorial builds into
tutorial_ref, tutorial_silver, tutorial_snapshots, tutorial_gold and tutorial_audit. setup() fills those
schemas with zero-copy clones of the environment's real tables (`dbt clone`), so any selection can be built
without building its parents first. Nothing here writes to the repo's dbt/ folder or to the dbt job item.

Helpers used by the notebooks:
  dbt(*args)                 dbtRunner().invoke() on the temp project; prints a condensed table
  sql(query, target)         a pandas DataFrame from the warehouse ("warehouse") or lh_bronze ("bronze")
  ref(name)                  the relation a model or seed was built as, for sql()
  show_file(path, lines)     a project file with SQL/YAML highlighting
  lineage(select)            the DAG for a selection, left to right, colored by layer
  landing(pattern)           landing files (data/landing locally, lh_bronze Files/landing in Fabric)
  last_full_run()            timing of the newest full dbt build of the dbt job (its run_results.json)
  stage(episode) / unstage   make or undo an episode's planted change in the temp copy only
  cleanup()                  delete the temp copy
"""
from __future__ import annotations

import base64
import fnmatch
import importlib.util
import json
import os
import re
import shutil
import struct
import sys
import tempfile
import time
from itertools import chain, repeat
from pathlib import Path

IN_FABRIC = importlib.util.find_spec("notebookutils") is not None
RUNTIME = "fabric" if IN_FABRIC else "local"

SCHEMA_PREFIX = "tutorial"          # -> tutorial_silver, tutorial_gold, ... (ci target, see module docstring)
TARGET = "ci"
ODBC_DRIVER = "ODBC Driver 18 for SQL Server"   # dbt-fabric 1.10 uses pyodbc
FABRIC_API = "https://api.fabric.microsoft.com/v1"
ONELAKE = "https://onelake.dfs.fabric.microsoft.com"

if IN_FABRIC:
    TUTORIALS_DIR = None
    REPO_ROOT = None
    TMP = Path(tempfile.gettempdir()) / "lpb_tutorial"
else:
    TUTORIALS_DIR = Path(__file__).resolve().parent
    REPO_ROOT = TUTORIALS_DIR.parent
    TMP = TUTORIALS_DIR / ".tmp"

PROJECT = TMP / "dbt"               # the temp copy of the dbt project
STATE = TMP / "state"               # episode 02 saves a manifest here
DEV_STATE = TMP / "dev_state"       # manifest of the real environment, used by dbt clone

LAYER_COLORS = {"source": "#C98A4B", "silver": "#AEB9C6", "seed": "#5AA9E6", "gold": "#E8C15A",
                "exposure": "#F2A33A"}

# Episode 02's planted change: one Badger Ridge code that the depletion reports use every month.
XREF_SEED = "seeds/ref_distributor_sku_xref.csv"
XREF_ROW = "BADGER,LPNSL-16C,NSL-C16"

CTX: dict = {}      # filled by setup()
_LOG: list = []     # one entry per helper call; cleanup() saves it in Fabric (Files/_runs/tutorials/)

__all__ = ["IN_FABRIC", "RUNTIME", "PROJECT", "STATE", "TMP", "CTX", "setup", "dbt", "sql", "ref",
           "show_file", "lineage", "landing", "last_full_run", "stage", "unstage", "cleanup"]


# ----------------------------------------------------------------------------------------- identity

def _token(kind: str) -> str:
    """kind: fabric (REST), storage (OneLake), sql (warehouse)."""
    if IN_FABRIC:
        import notebookutils
        audience = {"fabric": "pbi", "storage": "storage", "sql": "https://database.windows.net/"}[kind]
        return notebookutils.credentials.getToken(audience)
    from fabric_common import FABRIC_SCOPE, SQL_SCOPE, STORAGE_SCOPE, TokenCache
    cache = CTX.setdefault("_tokens", TokenCache())
    return cache.get({"fabric": FABRIC_SCOPE, "storage": STORAGE_SCOPE, "sql": SQL_SCOPE}[kind])


def _api(method: str, path: str, body=None) -> dict:
    """Fabric REST call; follows long-running operations (getDefinition)."""
    import requests
    headers = {"Authorization": f"Bearer {_token('fabric')}"}
    resp = requests.request(method, f"{FABRIC_API}/{path}", headers=headers, json=body, timeout=120)
    if resp.status_code == 202 and resp.headers.get("Location"):
        location, state = resp.headers["Location"], None
        for _ in range(120):
            time.sleep(int(resp.headers.get("Retry-After", 2)))
            resp = requests.get(location, headers=headers, timeout=120)
            state = resp.json().get("status") if resp.content else None
            if state in ("Succeeded", "Failed", "Cancelled") or resp.status_code != 200:
                break
        if state != "Succeeded":
            raise RuntimeError(f"{method} {path}: operation {state}")
        resp = requests.get(location.rstrip("/") + "/result", headers=headers, timeout=120)
    if resp.status_code >= 400:
        raise RuntimeError(f"{method} {path} -> {resp.status_code}: {resp.text[:300]}")
    return resp.json() if resp.content else {}


def _items(kind: str) -> dict:
    ws = CTX["workspace_id"]
    out, token = {}, None
    while True:
        page = _api("GET", f"workspaces/{ws}/items?type={kind}" + (f"&continuationToken={token}" if token else ""))
        out.update({i["displayName"]: i for i in page.get("value", [])})
        token = page.get("continuationToken")
        if not token:
            return out


def _item(kind: str, name: str) -> dict:
    found = _items(kind).get(name)
    if not found:
        raise RuntimeError(f"{kind} {name} not found in workspace {CTX['workspace']}")
    return found


# ------------------------------------------------------------------------------------------ OneLake

def _onelake_list(directory: str, recursive: bool = True) -> list[dict]:
    """Paths under '<item id>/<dir>' in the workspace: [{name, isDirectory, lastModified}]."""
    import requests
    out, params = [], {"resource": "filesystem", "recursive": str(recursive).lower(), "directory": directory}
    while True:
        resp = requests.get(f"{ONELAKE}/{CTX['workspace_id']}", params=params, timeout=120,
                            headers={"Authorization": f"Bearer {_token('storage')}", "x-ms-version": "2023-11-03"})
        if resp.status_code == 404:
            return out
        resp.raise_for_status()
        out.extend(resp.json().get("paths", []))
        cont = resp.headers.get("x-ms-continuation")
        if not cont:
            return out
        params["continuation"] = cont


def _onelake_read(path: str) -> bytes | None:
    import requests
    resp = requests.get(f"{ONELAKE}/{CTX['workspace_id']}/{path}", timeout=300,
                        headers={"Authorization": f"Bearer {_token('storage')}", "x-ms-version": "2023-11-03"})
    if resp.status_code == 404:
        return None
    resp.raise_for_status()
    return resp.content


# -------------------------------------------------------------------------------------------- setup

def _resolve_local(env: str) -> None:
    sys.path.insert(0, str(REPO_ROOT / "scripts"))
    from fabric_common import env_config, read_env_file
    cfg = env_config(env)
    dotenv = read_env_file()
    CTX.update(env=env, workspace=cfg["workspace"], lakehouse=cfg["items"]["lakehouse"],
               warehouse=dotenv.get("FABRIC_WAREHOUSE") or cfg["items"]["warehouse"],
               dbt_job=cfg["items"]["dbt_job"], landing_path=cfg["landing_path"])
    ws = [w for w in _api("GET", "workspaces").get("value", []) if w["displayName"] == cfg["workspace"]]
    if not ws:
        raise RuntimeError(f"workspace {cfg['workspace']} not found; run .\\tasks.ps1 setup -Env {env}")
    CTX["workspace_id"] = ws[0]["id"]
    # The scripts' connection setting: FABRIC_SQL_ENDPOINT in .env is the dev warehouse's server.
    server = dotenv.get("FABRIC_SQL_ENDPOINT") if env == "dev" else None
    if not server:
        wh = _item("Warehouse", CTX["warehouse"])
        server = _api("GET", f"workspaces/{CTX['workspace_id']}/warehouses/{wh['id']}")["properties"]["connectionString"]
    CTX["server"] = server


def _resolve_fabric() -> None:
    import notebookutils
    ctx = notebookutils.runtime.context
    CTX.update(env=None, workspace=ctx.get("currentWorkspaceName"), workspace_id=ctx["currentWorkspaceId"],
               lakehouse="lh_bronze", warehouse="wh_analytics", dbt_job="dbt_lpb", landing_path="Files/landing")
    wh = _item("Warehouse", CTX["warehouse"])
    CTX["server"] = _api("GET", f"workspaces/{CTX['workspace_id']}/warehouses/{wh['id']}")["properties"]["connectionString"]


def _rmtree(path: Path) -> None:
    """shutil.rmtree with retries: on Windows an editor or indexer can hold a file for a moment."""
    for attempt in range(6):
        if not path.exists():
            return
        try:
            shutil.rmtree(path)
            return
        except OSError:
            if attempt == 5:
                raise
            time.sleep(1 + attempt)


def _copy_project() -> str:
    _rmtree(PROJECT)
    if IN_FABRIC:
        job = _item("DataBuildToolJob", CTX["dbt_job"])
        definition = _api("POST", f"workspaces/{CTX['workspace_id']}/items/{job['id']}/getDefinition")
        n = 0
        for part in definition["definition"]["parts"]:
            if part["path"].startswith("Code/dbt/"):
                target = PROJECT / part["path"][len("Code/dbt/"):]
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(base64.b64decode(part["payload"]))
                n += 1
        source = f"dbt job item {CTX['dbt_job']} ({n} files)"
    else:
        shutil.copytree(REPO_ROOT / "dbt", PROJECT, ignore=shutil.ignore_patterns(
            "target", "logs", "dbt_packages", "profiles.yml", ".user.yml", "__pycache__"))
        source = "dbt/ in this repo"
    for leftover in ("target", "logs"):
        _rmtree(PROJECT / leftover)
    return source


def _write_profile() -> None:
    base = {"type": "fabric", "driver": ODBC_DRIVER, "server": CTX["server"], "port": 1433,
            "database": CTX["warehouse"], "authentication": "fabricnotebook" if IN_FABRIC else "CLI",
            "threads": 4, "retries": 2}
    profile = {"lpb": {"target": TARGET, "outputs": {
        TARGET: {**base, "schema": SCHEMA_PREFIX},   # tutorial_silver, tutorial_gold, ...
        "env": {**base, "schema": "dbo"},             # the real schemas; only parsed, for dbt clone
    }}}
    (PROJECT / "profiles.yml").write_text(json.dumps(profile, indent=2))


def setup(env: str | None = None, clone: bool = True) -> None:
    """Copy the dbt project to a temp folder, write its profile and clone the environment's tables into
    the tutorial schemas. Called by nb_tutorial_setup."""
    started = time.time()
    _LOG.clear()
    CTX.clear()
    if IN_FABRIC:
        _resolve_fabric()
    else:
        _resolve_local(env or os.environ.get("TUTORIAL_ENV", "dev"))
    TMP.mkdir(parents=True, exist_ok=True)
    source = _copy_project()
    _write_profile()
    rows = [("runtime", f"{RUNTIME} (Python {sys.version.split()[0]})"),
            ("workspace", CTX["workspace"]),
            ("dbt project", f"{source} -> temp copy"),
            ("target", f"{TARGET}: {CTX['warehouse']}, schemas {SCHEMA_PREFIX}_ref / _silver / _gold / ..."),
            ("auth", "notebook identity (fabricnotebook)" if IN_FABRIC else "az login (CLI)")]
    if clone:
        # The real environment's manifest (target "env": schemas ref, silver, gold, ...), then zero-copy
        # clones of its tables (views for views) into the tutorial schemas.
        _invoke(["parse", "--target", "env", "--target-path", str(DEV_STATE)])
        res = _invoke(["clone", "--state", str(DEV_STATE)])
        results = list(getattr(res.result, "results", []) or [])
        failed = [r for r in results if _status(r) != "success"]
        missing = [r.node.name for r in failed if "invalid object name" in str(r.message).lower()]
        other = [r for r in failed if r.node.name not in missing]
        if other:
            # Parallel DDL in one schema can hit a snapshot-isolation conflict (SQLSTATE 40001) on Fabric
            # Warehouse, mostly right after another session rebuilt the same views. Retry those once.
            retry = _invoke(["clone", "--state", str(DEV_STATE), "-s", *[r.node.name for r in other]])
            again = {r.node.name for r in getattr(retry.result, "results", []) or [] if _status(r) == "success"}
            other = [r for r in other if r.node.name not in again]
            failed = [r for r in failed if r.node.name not in again]
        rows.append(("clone", f"{len(results) - len(failed)} of {len(results)} relations cloned from the real "
                              "schemas" + (f"; not built there yet: {', '.join(missing[:5])}" if missing else "")))
        for r in other[:3]:
            rows.append(("clone error", f"{r.node.name}: {_short(r.message, 160)}"))
    CTX["setup_seconds"] = round(time.time() - started, 1)
    pip_seconds = os.environ.get("TUTORIAL_PIP_SECONDS")   # set by the install cell of nb_tutorial_setup
    if pip_seconds:
        rows.append(("dbt install", f"{pip_seconds} s (pip)"))
    rows.append(("setup time", f"{CTX['setup_seconds']} s"))
    _LOG.append({"call": "setup", "seconds": CTX["setup_seconds"], "summary": dict(rows)})
    width = max(len(k) for k, _ in rows)
    for k, v in rows:
        print(f"{k:<{width}}  {v}")


# ---------------------------------------------------------------------------------------------- dbt

def _invoke(args: list[str], callbacks=None):
    from dbt.cli.main import dbtRunner
    if not PROJECT.exists():
        raise RuntimeError("no temp project; run %run nb_tutorial_setup first")
    # --target is always explicit: a DBT_TARGET environment variable (set by scripts/load_env.ps1 from .env)
    # would otherwise point the tutorial at the real schemas.
    target = [] if "--target" in args else ["--target", TARGET]
    argv = [*args, *target, "--project-dir", str(PROJECT), "--profiles-dir", str(PROJECT),
            "--log-level", "none", "--log-path", str(PROJECT / "logs"), "--no-use-colors",
            "--no-send-anonymous-usage-stats"]
    return dbtRunner(callbacks=callbacks or []).invoke(argv)


def _status(r) -> str:
    s = getattr(r.status, "value", r.status)
    return str(s).lower()


def _attached_to(node, ran: set) -> str | None:
    """The model/seed/snapshot of this run a test belongs to: the one it is declared on, or else (a test on a
    model outside the selection, picked up because it also tests a selected one) its last parent that ran."""
    if node.resource_type == "unit_test":
        return getattr(node, "tested_node_unique_id", None)
    deps = [d for d in node.depends_on.nodes if d.split(".")[0] in ("model", "seed", "snapshot")]
    for candidate in [getattr(node, "attached_node", None), *reversed(deps)]:
        if candidate in ran:
            return candidate
    return deps[-1] if deps else None


def _test_label(node) -> str:
    """not_null(customer_no), relationships(distributor_sku), or the test's own name."""
    meta = getattr(node, "test_metadata", None)
    column = getattr(node, "column_name", None)
    if meta is not None and getattr(meta, "name", None):
        return f"{meta.name}({column})" if column else meta.name
    return node.name


def _short(text, n: int) -> str:
    text = " ".join(str(text or "").split())
    return text if len(text) <= n else text[: n - 1] + "…"


def _print_table(rows: list[tuple], headers: tuple) -> None:
    widths = [max(len(str(x)) for x in col) for col in zip(headers, *rows)]
    line = lambda r: "  ".join(str(x).ljust(w) for x, w in zip(r, widths)).rstrip()  # noqa: E731
    print(line(headers))
    print("  ".join("-" * w for w in widths))
    for r in rows:
        print(line(r))


def _print_results(res, detail: bool) -> None:
    results = list(getattr(res.result, "results", []) or [])
    if not results:
        print("nothing selected" if res.success else "")
        return
    tests: dict[str | None, list] = {}
    others = []
    ran = {r.node.unique_id for r in results}
    for r in results:
        if r.node.resource_type in ("test", "unit_test") and not detail:
            tests.setdefault(_attached_to(r.node, ran), []).append(r)
        else:
            others.append(r)
    others = [r for r in others if r.node.resource_type != "operation"]   # on-run-start/end hooks
    others.sort(key=_build_order)
    rows = []
    for r in others:
        rows.append((r.node.name, r.node.resource_type, _status(r), f"{r.execution_time:.1f}s",
                     _short(r.message if _status(r) in ("error", "fail", "warn", "skipped") else "", 48)))
        group = tests.pop(r.node.unique_id, [])
        if group:
            rows.append(_test_row(group))
    for group in tests.values():   # tests whose model was not part of this run
        rows.append(_test_row(group))
    if len(rows) > 32:
        rows = rows[:30] + [("…", "", "", "", f"{len(rows) - 30} more rows")]
    _print_table(rows, ("node", "type", "status", "time", "message"))
    counts: dict[str, int] = {}
    nodes = [r for r in results if r.node.resource_type != "operation"]   # not the hooks
    for r in nodes:
        counts[_status(r)] = counts.get(_status(r), 0) + 1
    elapsed = getattr(res.result, "elapsed_time", None)
    print(f"\n{len(nodes)} node{'s' if len(nodes) != 1 else ''}" + (f" in {elapsed:.0f} s" if elapsed else "")
          + ": " + ", ".join(f"{v} {k}" for k, v in sorted(counts.items())))
    problems = [r for r in results if _status(r) in ("warn", "fail", "error")]
    if problems and not detail:
        print("warnings and errors:")
        for r in problems[:8]:
            on = (getattr(r.node, "attached_node", None) or "").split(".")[-1]
            n = getattr(r, "failures", None)
            rows_failing = f"  ({n} row{'s' if n != 1 else ''})" if n else ""
            print(f"  {_status(r):<5} {_test_label(r.node)}" + (f" on {on}" if on else "") + rows_failing)
        if len(problems) > 8:
            print(f"  … {len(problems) - 8} more")


def _build_order(r) -> tuple:
    """Rows in the order dbt's DAG forces: seeds, snapshots, staging, intermediate, dimensions, facts."""
    name, kind = r.node.name, r.node.resource_type
    rank = {"seed": 0, "snapshot": 1}.get(kind)
    if rank is None:
        rank = next((i for i, p in enumerate(("stg_", "int_", "dim_", "fct_"), start=2) if name.startswith(p)), 6)
    started = r.timing[0].started_at.timestamp() if r.timing and r.timing[0].started_at else 0
    return rank, started


def _test_row(group: list) -> tuple:
    n_unit = sum(r.node.resource_type == "unit_test" for r in group)
    n_data = len(group) - n_unit
    plural = lambda n, what: f"{n} {what}" + ("s" if n != 1 else "")  # noqa: E731
    label = "  └ " + " + ".join(x for x in (plural(n_data, "data test") if n_data else "",
                                             plural(n_unit, "unit test") if n_unit else "") if x)
    statuses: dict[str, int] = {}
    for r in group:
        statuses[_status(r)] = statuses.get(_status(r), 0) + 1
    problems = [r for r in group if _status(r) not in ("pass", "success")]
    status = "pass" if not problems else ", ".join(f"{v} {k}" for k, v in statuses.items() if k != "pass")
    message = "; ".join(_short(_test_label(r.node), 40) for r in problems[:2]) + (" …" if len(problems) > 2 else "")
    return (label, "tests", status, f"{sum(r.execution_time for r in group):.1f}s", message)


def _print_ls(items: list[dict]) -> None:
    order = ["source", "seed", "snapshot", "model", "test", "unit_test", "exposure"]
    by_type: dict[str, list[str]] = {}
    for it in items:
        by_type.setdefault(it["resource_type"], []).append(it["name"])
    print(f"{len(items)} nodes")
    for kind in sorted(by_type, key=lambda k: order.index(k) if k in order else 99):
        names = by_type[kind]
        if kind in ("test", "unit_test"):
            print(f"  {kind + 's':<11} {len(names):>3}  (not listed)")
            continue
        text, lines = "", []
        for name in sorted(names):
            if len(text) + len(name) > 84:
                lines.append(text.rstrip(", "))
                text = ""
            text += name + ", "
        lines.append(text.rstrip(", "))
        print(f"  {kind + 's':<11} {len(names):>3}  {lines[0]}")
        for extra in lines[1:]:
            print(" " * 19 + extra)


def _ls(select_args: list[str]) -> list[dict]:
    res = _invoke(["ls", *select_args, "--output", "json", "--output-keys", "name resource_type unique_id"])
    if not res.success:
        raise RuntimeError(f"dbt ls failed: {res.exception}")
    return [json.loads(x) for x in res.result]


def dbt(*args: str, detail: bool = False) -> None:
    """Run a dbt command on the temp project and print a condensed result (detail=True: one row per test).
    Returns nothing, so a notebook cell doesn't echo it; the result is kept in dbt.last (dbt's own result
    object, or for `ls` the list of nodes)."""
    args = [str(a) for a in args]
    print("$ dbt " + " ".join(args))
    started = time.time()
    cmd = args[0] if args else ""
    if cmd in ("ls", "list"):
        items = _ls(args[1:])
        _print_ls(items)
        _LOG.append({"call": "dbt " + " ".join(args), "seconds": round(time.time() - started, 1),
                     "nodes": len(items)})
        dbt.last = items
        return
    messages: list[str] = []
    callback = ((lambda e: messages.append(e.info.msg) if e.info.name.startswith("DebugCmd") else None)
                if cmd == "debug" else None)
    res = _invoke(args, [callback] if callback else None)
    if cmd == "debug":
        keep = ("dbt version", "python version", "adapter type", "adapter version", "connection test",
                "all checks passed", "profiles.yml file", "dbt_project.yml file", "database:", "schema:",
                "authentication:", "error")
        for msg in messages:
            for line in re.sub(r"\x1b\[[0-9;]*m", "", str(msg)).splitlines():
                if any(k in line.lower() for k in keep) and "Using " not in line:
                    print(_short(line, 110))
    elif cmd == "parse":
        manifest = PROJECT / "target" / "manifest.json"
        if manifest.exists():
            nodes = json.loads(manifest.read_text())["nodes"]
            print(f"parsed: {len(nodes)} nodes")
    else:
        _print_results(res, detail)
    if res.exception:
        print(f"dbt error: {_short(res.exception, 400)}")
    statuses: dict[str, int] = {}
    for r in list(getattr(res.result, "results", []) or []):
        statuses[_status(r)] = statuses.get(_status(r), 0) + 1
    _LOG.append({"call": "dbt " + " ".join(args), "seconds": round(time.time() - started, 1),
                 "success": bool(res.success), "statuses": statuses})
    dbt.last = res


# ---------------------------------------------------------------------------------------------- SQL

def _connect(database: str):
    import pyodbc
    token = _token("sql").encode("utf-8")
    encoded = bytes(chain.from_iterable(zip(token, repeat(0))))
    attrs = {1256: struct.pack("<i", len(encoded)) + encoded}  # SQL_COPT_SS_ACCESS_TOKEN
    conn_str = (f"Driver={{{ODBC_DRIVER}}};Server={CTX['server']},1433;Database={database};"
                "Encrypt=yes;TrustServerCertificate=no")
    return pyodbc.connect(conn_str, attrs_before=attrs, autocommit=True, timeout=60)


def sql(query: str, target: str = "warehouse"):
    """Run a query and return a pandas DataFrame. target: "warehouse" (wh_analytics) or "bronze" (lh_bronze,
    through its SQL endpoint)."""
    import pandas as pd
    database = {"warehouse": CTX["warehouse"], "bronze": CTX["lakehouse"]}[target]
    started = time.time()
    with _connect(database) as conn:
        cur = conn.cursor()
        cur.execute(query)
        columns = [c[0] for c in cur.description]
        df = pd.DataFrame.from_records([tuple(r) for r in cur.fetchall()], columns=columns)
    _LOG.append({"call": f"sql({target})", "seconds": round(time.time() - started, 1), "rows": len(df)})
    return df


def ref(name: str) -> str:
    """The relation dbt built a model, seed or snapshot as (tutorial schemas), for use in sql()."""
    manifest = json.loads((PROJECT / "target" / "manifest.json").read_text())
    for node in manifest["nodes"].values():
        if node.get("name") == name and node.get("relation_name"):
            return node["relation_name"]
    raise KeyError(f"{name} not found in the manifest")


# -------------------------------------------------------------------------------------------- files

class _Code:
    def __init__(self, title: str, text: str, language: str, first_line: int):
        self.title, self.text, self.language, self.first = title, text, language, first_line

    def __repr__(self) -> str:
        lines = self.text.rstrip("\n").splitlines()
        width = len(str(self.first + len(lines)))
        return f"── {self.title}\n" + "\n".join(f"{i:>{width}}  {line}" for i, line in
                                               enumerate(lines, start=self.first))

    def _repr_html_(self) -> str:
        from pygments import highlight
        from pygments.formatters import HtmlFormatter
        from pygments.lexers import SqlJinjaLexer, TextLexer, YamlLexer
        lexer = {"sql": SqlJinjaLexer, "yaml": YamlLexer}.get(self.language, TextLexer)()
        body = highlight(self.text, lexer, HtmlFormatter(noclasses=True, style="friendly", linenos="inline",
                                                        linenostart=self.first, nobackground=True))
        return (f'<div style="font-size:12px;color:#555;margin:4px 0">{self.title}</div>'
                f'<div style="background:#f7f7f4;border:1px solid #e3e3dc;border-radius:6px;padding:4px 10px;'
                f'overflow-x:auto;font-size:12px">{body}</div>')


def show_file(path: str, lines: tuple[int, int] | None = None):
    """Show a project file (path relative to the dbt project) with highlighting. lines=(first, last)."""
    file = PROJECT / path
    text = file.read_text(encoding="utf-8")
    first = 1
    if lines:
        all_lines = text.splitlines(keepends=True)
        first, last = lines
        text = "".join(all_lines[first - 1:last])
    language = {".sql": "sql", ".yml": "yaml", ".yaml": "yaml"}.get(file.suffix, "text")
    title = path + (f"  (lines {lines[0]}-{lines[1]})" if lines else "")
    from IPython.display import display
    display(_Code(title, text, language, first))


def landing(pattern: str) -> list[Path]:
    """Landing files matching a glob relative to the landing zone (e.g. "dist/*/HPW_*.txt"), as local paths.
    In Fabric they are downloaded from lh_bronze Files/landing to the temp folder first."""
    if not IN_FABRIC:
        return sorted((REPO_ROOT / "data" / "landing").glob(pattern))
    lakehouse = CTX.get("lakehouse_id") or _item("Lakehouse", CTX["lakehouse"])["id"]
    CTX["lakehouse_id"] = lakehouse
    root = f"{lakehouse}/{CTX['landing_path']}"
    top = pattern.split("/")[0]
    listing = CTX.setdefault("_landing", {})
    if top not in listing:
        listing[top] = [p["name"] for p in _onelake_list(f"{root}/{top}")
                        if str(p.get("isDirectory", "false")).lower() != "true"]
    out = []
    for name in listing[top]:
        rel = name.split(f"{CTX['landing_path']}/", 1)[-1]
        if fnmatch.fnmatch(rel, pattern):
            local = TMP / "landing" / rel
            if not local.exists():
                local.parent.mkdir(parents=True, exist_ok=True)
                local.write_bytes(_onelake_read(name) or b"")
            out.append(local)
    return sorted(out)


def last_full_run() -> None:
    """Print the newest full `dbt build` the dbt job ran (its Output/<run>/target/run_results.json in
    OneLake): when, how many nodes, how long, and how they ended. Locally falls back to
    dbt/target/run_results.json. The numbers are kept in last_full_run.last."""
    run = _last_full_run()
    last_full_run.last = run
    if not run:
        print("no full build found (the dbt job has not run a full build yet)")
        return
    statuses = ", ".join(f"{v} {k}" for k, v in sorted(run["statuses"].items(), key=lambda kv: -kv[1]))
    print(f"{run['command']}  ({run['where']}, finished {run['finished']})")
    print(f"{run['nodes']} nodes in {run['seconds']} s: {statuses}")


def _last_full_run() -> dict | None:
    def summarize(rr: dict, where: str) -> dict:
        counts: dict[str, int] = {}
        for r in rr["results"]:
            counts[r["status"]] = counts.get(r["status"], 0) + 1
        return {"where": where, "finished": rr["metadata"]["generated_at"][:16].replace("T", " ") + " UTC",
                "command": "dbt " + rr["args"].get("which", "?") + (" --selector " + rr["args"]["selector"]
                                                                     if rr["args"].get("selector") else ""),
                "nodes": len(rr["results"]), "seconds": round(rr["elapsed_time"]),
                "statuses": counts}
    try:
        job = _item("DataBuildToolJob", CTX["dbt_job"])
        runs = [p for p in _onelake_list(f"{job['id']}/Output", recursive=False)
                if str(p.get("isDirectory", "false")).lower() == "true"]
        runs.sort(key=lambda p: time.mktime(time.strptime(p["lastModified"], "%a, %d %b %Y %H:%M:%S GMT")),
                  reverse=True)
        for run in runs[:10]:
            raw = _onelake_read(f"{run['name']}/target/run_results.json")
            if not raw:
                continue
            rr = json.loads(raw)
            if rr["args"].get("which") == "build" and not rr["args"].get("select"):
                return summarize(rr, f"dbt job {CTX['dbt_job']}")
    except Exception as e:  # noqa: BLE001 - optional information
        print(f"(could not read the dbt job's runs: {_short(e, 120)})")
    if not IN_FABRIC:
        local = REPO_ROOT / "dbt" / "target" / "run_results.json"
        if local.exists():
            return summarize(json.loads(local.read_text()), "local dbt/target")
    return None


# ------------------------------------------------------------------------------------------ lineage

def _layer(uid: str, name: str) -> str:
    kind = uid.split(".")[0]
    if kind in ("source", "seed", "exposure"):
        return kind
    return "gold" if name.startswith(("dim_", "fct_")) else "silver"


def lineage(select: str) -> None:
    """Draw the DAG of a selection (dbt selector syntax), left to right, colored by layer."""
    import matplotlib.pyplot as plt
    import networkx as nx
    from matplotlib.patches import Patch

    started = time.time()
    items = [i for i in _ls(["-s", *select.split()]) if i["resource_type"] not in ("test", "unit_test")]
    manifest = json.loads((PROJECT / "target" / "manifest.json").read_text())
    ids = {i["unique_id"] for i in items}
    names = {i["unique_id"]: i["name"] for i in items}
    g = nx.DiGraph()
    g.add_nodes_from(ids)
    for uid in ids:
        for parent in manifest["parent_map"].get(uid, []):
            if parent in ids:
                g.add_edge(parent, uid)
    if not g:
        print("nothing selected")
        return
    columns = list(nx.topological_generations(g))
    pos: dict[str, tuple[float, float]] = {}
    for x, column in enumerate(columns):
        # order each column by where its parents sit (top to bottom), to keep lines short and uncrossed
        def key(n):
            ys = [pos[p][1] for p in g.predecessors(n) if p in pos]
            return (-(sum(ys) / len(ys)) if ys else 0, names[n])
        column = sorted(column, key=key)
        top = (len(column) - 1) / 2
        for i, n in enumerate(column):
            pos[n] = (x, top - i)
    tallest = max(len(c) for c in columns)
    fig, ax = plt.subplots(figsize=(min(2.7 * len(columns) + 1, 19), max(2.2, 0.36 * tallest + 1)))
    for a, b in g.edges:
        ax.plot([pos[a][0], pos[b][0]], [pos[a][1], pos[b][1]], color="#9aa0a6", lw=0.8, zorder=1)
    font = 8 if tallest < 18 else 7
    for n, (x, y) in pos.items():
        ax.text(x, y, names[n], ha="center", va="center", fontsize=font, zorder=2,
                bbox={"boxstyle": "round,pad=0.3", "fc": LAYER_COLORS[_layer(n, names[n])], "ec": "white", "lw": 0.8})
    used = [k for k in LAYER_COLORS if any(_layer(n, names[n]) == k for n in g)]
    labels = {"source": "source (bronze)", "silver": "staging / intermediate", "seed": "seed",
              "gold": "gold (dim / fct)", "exposure": "exposure"}
    ax.legend(handles=[Patch(color=LAYER_COLORS[k], label=labels[k]) for k in used], loc="upper center",
              bbox_to_anchor=(0.5, -0.01), ncol=len(used), frameon=False, fontsize=8)
    ax.set_title(f"dbt lineage: {select}   ({g.number_of_nodes()} nodes, {g.number_of_edges()} edges)",
                 fontsize=10, loc="left")
    ax.set_xlim(-0.7, len(columns) - 0.3)
    ax.set_ylim(-(tallest / 2) - 0.2, tallest / 2 + 0.2)
    ax.axis("off")
    plt.tight_layout()
    plt.show()
    _LOG.append({"call": f"lineage({select})", "seconds": round(time.time() - started, 1),
                 "nodes": g.number_of_nodes()})


# ------------------------------------------------------------------------------------ stage / cleanup

def stage(episode: str) -> None:
    """Make the episode's planted change in the temp copy (never in dbt/ or the dbt job)."""
    episode = str(episode).zfill(2)
    if episode == "02":
        seed = PROJECT / XREF_SEED
        original = seed.read_bytes()
        lines = original.splitlines(keepends=True)
        kept = [line for line in lines if line.strip() != XREF_ROW.encode()]
        if len(kept) == len(lines):
            raise RuntimeError(f"{XREF_ROW} not found in {XREF_SEED}")
        backup = TMP / "staged" / XREF_SEED          # outside the project, so dbt never sees it
        backup.parent.mkdir(parents=True, exist_ok=True)
        if not backup.exists():
            backup.write_bytes(original)
        seed.write_bytes(b"".join(kept))
        print(f"stage 02: removed '{XREF_ROW}' from {XREF_SEED} (temp copy only)")
    elif episode == "03":
        # Act 1 state: no Cranberry Bog Sour codes for Northland or Hawkeye (the rows demo_fix.py skus adds).
        seed = PROJECT / XREF_SEED
        original = seed.read_bytes()
        lines = original.splitlines(keepends=True)

        def planted(line: bytes) -> bool:
            parts = line.strip().split(b",")
            return len(parts) == 3 and parts[0] in (b"NORTHLAND", b"HAWKEYE") and parts[2].startswith(b"CBS-")

        kept = [line for line in lines if not planted(line)]
        backup = TMP / "staged" / XREF_SEED          # outside the project, so dbt never sees it
        backup.parent.mkdir(parents=True, exist_ok=True)
        if not backup.exists():
            backup.write_bytes(original)
        seed.write_bytes(b"".join(kept))
        print(f"stage 03: removed {len(lines) - len(kept)} Northland/Hawkeye CBS- rows from {XREF_SEED} "
              "(temp copy only)")
    else:
        print(f"stage {episode}: nothing to change; the temp project matches the source")
    _LOG.append({"call": f"stage({episode})", "seconds": 0})


def unstage(episode: str) -> None:
    """Undo stage(): put the temp copy back the way it was."""
    episode = str(episode).zfill(2)
    if episode == "02":
        backup = TMP / "staged" / XREF_SEED
        if backup.exists():
            (PROJECT / XREF_SEED).write_bytes(backup.read_bytes())
            backup.unlink()
        print(f"unstage 02: '{XREF_ROW}' is back in {XREF_SEED} (temp copy)")
    elif episode == "03":
        backup = TMP / "staged" / XREF_SEED
        if backup.exists():
            (PROJECT / XREF_SEED).write_bytes(backup.read_bytes())
            backup.unlink()
        print(f"unstage 03: {XREF_SEED} is back the way setup copied it (temp copy)")
    _LOG.append({"call": f"unstage({episode})", "seconds": 0})


def cleanup() -> None:
    """Delete the temp copy of the project. The tutorial schemas stay; the next setup re-clones them."""
    if IN_FABRIC:
        _save_log()
    _rmtree(TMP)
    print(f"cleanup: removed the temp project ({'temp folder' if IN_FABRIC else 'tutorials/.tmp'})")


def _save_log() -> None:
    """Fabric only: keep a small record of this run (helper calls and timings) in lh_bronze
    Files/_runs/tutorials/<notebook>.json, so scripts can report on runs started through the API."""
    try:
        import notebookutils
        name = notebookutils.runtime.context.get("currentNotebookName") or "tutorial"
        lakehouse = CTX.get("lakehouse_id") or _item("Lakehouse", CTX["lakehouse"])["id"]
        path = (f"abfss://{CTX['workspace_id']}@onelake.dfs.fabric.microsoft.com/{lakehouse}"
                f"/Files/_runs/tutorials/{name}.json")
        notebookutils.fs.put(path, json.dumps({"notebook": name, "finished": time.time(), "log": _LOG},
                                              default=str), True)
    except Exception as e:  # noqa: BLE001 - never fail the notebook over the log
        print(f"(run log not saved: {_short(e, 120)})")


# ------------------------------------------------------------------------- local kernel ("dbt-tutorial")

def load_ipython_extension(ip) -> None:
    """Loaded by the local "dbt-tutorial" kernel. Fabric's %run finds a notebook by name; this teaches the
    local %run to do the same for nb_tutorial_setup, so one notebook source works in both places."""
    sys.path.insert(0, str(TUTORIALS_DIR))
    original = ip.find_line_magic("run")

    def run(line: str):
        if line.strip() == "nb_tutorial_setup":
            return original(f'-i "{TUTORIALS_DIR / "nb_tutorial_setup.ipynb"}"')
        return original(line)

    ip.register_magic_function(run, "line", "run")

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "jupyter_python"
# META }

# MARKDOWN ********************

# Copy the project, write the profile and clone the tables. Look for the runtime, the target and the setup time.

# CELL ********************

%matplotlib inline
setup()

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "jupyter_python"
# META }
