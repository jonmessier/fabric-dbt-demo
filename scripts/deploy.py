"""Deploy one environment from the repo: workspace, dbt job, and the Fabric items in fabric/ (ADR 0003).

    python scripts/deploy.py --env dev|test|prod [--capacity "<name>"] [--skip-refresh] [--allow-prod]
    python scripts/deploy.py --env dev --export-report

Steps, in this order:
  1. provision.py: workspace, lh_bronze (lakehouse schemas off), wh_analytics and its schemas.
  2. dbt_job.py: the dbt job dbt_lpb, built from dbt/ (ADR 0001). Before step 3, because the pipeline's dbt
     activity points at it.
  3. fabric-cicd: publish fabric/ with item_type_in_scope = Notebook, DataPipeline, SemanticModel, Report and
     fabric/parameter.yml, then unpublish orphans of those types. The tutorial notebooks (folder Tutorials,
     deployed by tutorials.py) are never unpublished.
  4. Post-steps: copy the Teams webhook URL to the lakehouse (as pipeline.py does) and refresh (frame) the
     semantic model. A new environment has no gold tables yet, so the refresh is skipped there; Direct Lake
     frames on its own once dbt has built gold.

Guards:
  * fabric/ may hold only the four item types above. Anything else (a lakehouse, warehouse or dbt job
    exported from Fabric) fails the deploy before anything is published.
  * parameter.yml may not contain literal IDs.
  * The workspace must not be connected to Git (no workspace of this project is); the deploy stops if it is.
  * A running notebook, pipeline or dbt job stops the deploy before step 2 (no definition swapped under a run).
  * prod needs --allow-prod.

--export-report: style the report in the browser (Fabric > report > Edit), then run this to write the
service's definition back into fabric/<report>.Report, so the change can be committed. Nothing is deployed.
definition.pbir (byPath) and .platform are kept as they are; pages and visuals deleted in the browser are
deleted here too. Anything else edited in Fabric is overwritten by the next deploy.

The pipeline's dbt activity needs a tenant-level DataBuildToolJob connection (docs/SPIKE.md item 27). It is
found by name from config environments.<env>.dbt_connection, else the one the deployed pipeline already
uses, else the only DataBuildToolJob connection you can see, and passed to parameter.yml as
LPB_DBT_CONNECTION_ID.

Ends with a one-line JSON summary on stdout. Progress (including fabric-cicd's log) goes to stderr.
"""
from __future__ import annotations

import argparse
import base64
import json
import os
import re
import shutil
import time

from dbt_job import ensure_dbt_job, job_definition
from fabric_common import (ENVIRONMENTS, REPO_ROOT, FabricClient, FabricError, OneLake, TokenCache, env_config,
                           finish, log, sql_connect)
from pipeline import sync_teams_webhook
from provision import provision
from tutorials import FOLDER as TUTORIALS_FOLDER

FABRIC_DIR = REPO_ROOT / "fabric"
ITEM_TYPES = ["Notebook", "DataPipeline", "SemanticModel", "Report"]
FRESHNESS_SRC = FABRIC_DIR / "nb_dbt_freshness.Notebook" / "notebook-content.py"
CONNECTION_ENV_VAR = "LPB_DBT_CONNECTION_ID"     # referenced as $ENV:... in fabric/parameter.yml
DBT_ACTIVITY_TYPE = "InvokeDataBuildToolJob"
MODEL_NAME = "LPB Analytics"
REPORT_NAME = "LPB Sales and Distribution"
GUID =re.compile(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}")

PBI_API = "https://api.powerbi.com/v1.0/myorg"
PBI_SCOPE = "https://analysis.windows.net/powerbi/api/.default"


# --------------------------------------------------------------------------- checks on the repo

def fabric_items() -> list[str]:
    """'<name>.<Type>' for every item folder in fabric/. Fails on any type outside ITEM_TYPES."""
    items, wrong = [], []
    for platform in sorted(FABRIC_DIR.rglob(".platform")):
        meta = json.loads(platform.read_text(encoding="utf-8"))["metadata"]
        folder = platform.parent.relative_to(FABRIC_DIR).as_posix()
        if meta["type"] not in ITEM_TYPES:
            wrong.append(f"{folder} ({meta['type']})")
        elif platform.parent.name != f"{meta['displayName']}.{meta['type']}":
            wrong.append(f"{folder} (.platform says {meta['displayName']}.{meta['type']})")
        else:
            items.append(folder)
    if wrong:
        raise FabricError(f"fabric/ may only hold {', '.join(ITEM_TYPES)} items (ADR 0003). Remove: "
                          f"{'; '.join(wrong)}. Lakehouse, warehouse, dbt job and tutorials are deployed by "
                          "their own scripts.")
    if not items:
        raise FabricError("fabric/ holds no items")
    return items


def check_parameter_file() -> None:
    text = (FABRIC_DIR / "parameter.yml").read_text(encoding="utf-8")
    if GUID.search(text):
        raise FabricError("fabric/parameter.yml contains a literal ID. Use $workspace/$items/$ENV lookups (ADR 0003).")


def check_dbt_pins() -> None:
    """nb_dbt_freshness installs dbt itself; its pins must match requirements.txt."""
    req = {re.split(r"[=~<>!]", line)[0].strip(): line.strip()
           for line in (REPO_ROOT / "requirements.txt").read_text().splitlines()
           if line.strip() and not line.startswith("#")}
    nb = re.search(r"DBT_PACKAGES = \[(.*)\]", FRESHNESS_SRC.read_text(encoding="utf-8"))
    pins = re.findall(r'"([^"]+)"', nb.group(1)) if nb else []
    if not pins:
        raise FabricError(f"{FRESHNESS_SRC.relative_to(REPO_ROOT)}: DBT_PACKAGES not found")
    for pin in pins:
        name = re.split(r"[=~<>!]", pin)[0]
        if req.get(name) != pin:
            raise FabricError(f"nb_dbt_freshness pins {pin} but requirements.txt has {req.get(name)}")


# --------------------------------------------------------------------------- lookups in the workspace

def git_state(client: FabricClient, ws_id: str) -> str:
    conn = client.request("GET", f"workspaces/{ws_id}/git/connection", lro=False)
    return conn.get("gitConnectionState", "NotConnected")


def dbt_connection_id(client: FabricClient, cfg: dict, ws_id: str) -> tuple[str, str]:
    """(connection id, how it was found) for the pipeline's dbt activity."""
    name = cfg.get("dbt_connection")
    if name:
        conn = client.find("connections", name)
        if conn is None:
            raise FabricError(f"connection '{name}' (config dbt_connection) not found or not shared with you")
        return conn["id"], f"config: {name}"
    pl = client.item(ws_id, "dataPipelines", cfg["items"]["pipeline"], required=False)
    if pl is not None:
        d = client.request("POST", f"workspaces/{ws_id}/items/{pl['id']}/getDefinition", json_body={})
        for part in d["definition"]["parts"]:
            if part["path"] != "pipeline-content.json":
                continue
            for act in json.loads(base64.b64decode(part["payload"]))["properties"].get("activities", []):
                conn_id = (act.get("externalReferences") or {}).get("connection")
                if act.get("type") == DBT_ACTIVITY_TYPE and conn_id and set(conn_id) - {"0", "-"}:
                    return conn_id, "kept from the deployed pipeline"
    conns = [c for c in client.list("connections")
             if (c.get("connectionDetails") or {}).get("type") == "DataBuildToolJob"]
    if len(conns) == 1:
        return conns[0]["id"], f"the only DataBuildToolJob connection: {conns[0].get('displayName')}"
    raise FabricError(f"no connection for the dbt activity ({len(conns)} DataBuildToolJob connections visible). "
                      "Create one in Fabric (pipeline editor > dbt job activity > Connection > New) and set "
                      f"environments.{cfg['env']}.dbt_connection in config/environments.yml")


def running_items(client: FabricClient, ws_id: str) -> list[str]:
    """Notebooks, pipelines and dbt jobs with a job NotStarted or InProgress. Replacing a definition under a
    running job is unsafe (a pipeline run picks up half-deployed items), and fabric-cicd doesn't check."""
    running = []
    for item in client.list(f"workspaces/{ws_id}/items"):
        if item["type"] not in ("Notebook", "DataPipeline", "DataBuildToolJob"):
            continue
        jobs = client.request("GET", f"workspaces/{ws_id}/items/{item['id']}/jobs/instances", lro=False)
        if any(j.get("status") in ("NotStarted", "InProgress") for j in jobs.get("value", [])):
            running.append(f"{item['displayName']}.{item['type']}")
    return running


def tutorial_items(client: FabricClient, ws_id: str) -> list[str]:
    """Names of the items in the Tutorials folder (deployed by tutorials.py, not from fabric/)."""
    folder = next((f for f in client.list(f"workspaces/{ws_id}/folders")
                   if f["displayName"] == TUTORIALS_FOLDER and not f.get("parentFolderId")), None)
    if folder is None:
        return []
    return [i["displayName"] for i in client.list(f"workspaces/{ws_id}/items") if i.get("folderId") == folder["id"]]


# --------------------------------------------------------------------------- step 3: fabric-cicd

def publish_fabric(client: FabricClient, ws_id: str, env: str, items: list[str], connection_id: str,
                   keep: list[str]) -> dict:
    # Imported here: fabric-cicd is slow to import and only this step needs it.
    from azure.identity import AzureCliCredential
    from fabric_cicd import (FabricWorkspace, append_feature_flag, disable_file_logging, publish_all_items,
                             unpublish_all_orphan_items)

    def deployed() -> set[str]:
        return {f"{i['displayName']}.{i['type']}" for i in client.list(f"workspaces/{ws_id}/items")
                if i["type"] in ITEM_TYPES}

    disable_file_logging()
    append_feature_flag("enable_environment_variable_replacement")   # $ENV: in parameter.yml
    os.environ[CONNECTION_ENV_VAR] = connection_id
    workspace = FabricWorkspace(workspace_id=ws_id, environment=env, repository_directory=str(FABRIC_DIR),
                                item_type_in_scope=ITEM_TYPES, token_credential=AzureCliCredential())
    before = deployed()
    publish_all_items(workspace)
    exclude = "^(" + "|".join(re.escape(n) for n in keep) + ")$" if keep else "^$"
    unpublish_all_orphan_items(workspace, item_name_exclude_regex=exclude)
    after = deployed()
    return {"published": items, "created": sorted(set(items) - before), "unpublished": sorted(before - after),
            "kept_tutorials": keep}


# --------------------------------------------------------------------------- step 4: refresh (Power BI REST API)

def gold_table_count(endpoint: str, database: str, tokens: TokenCache) -> int:
    """Tables in wh_analytics.gold. Zero in a new environment until dbt has built it."""
    with sql_connect(endpoint, database, tokens) as conn:
        return conn.execute("select count(*) from INFORMATION_SCHEMA.TABLES where TABLE_SCHEMA = 'gold'").fetchone()[0]


def refresh_model(client: FabricClient, ws_id: str, model_id: str, timeout_s: int = 600) -> dict:
    """Start a refresh and wait for it. For Direct Lake this only reframes (points the model at the latest
    version of each Delta table); no data is copied. Fabric also reframes on its own when gold changes."""
    def headers() -> dict:
        return {"Authorization": f"Bearer {client.tokens.get(PBI_SCOPE)}"}

    url = f"{PBI_API}/groups/{ws_id}/datasets/{model_id}/refreshes"
    resp = client.session.post(url, headers=headers(), json={"notifyOption": "NoNotification"}, timeout=60)
    if resp.status_code not in (200, 202):
        raise FabricError(f"refresh request -> {resp.status_code}: {resp.text[:600]}")
    # The refresh history also lists earlier refreshes; follow ours by its request id.
    request_id = resp.headers.get("RequestId") or resp.headers.get("x-ms-request-id")
    started = time.time()
    while time.time() - started < timeout_s:
        time.sleep(5)
        resp = client.session.get(url, headers=headers(), params={"$top": 5}, timeout=60)
        runs = resp.json().get("value", []) if resp.ok else []
        run = next((r for r in runs if request_id and r.get("requestId") == request_id), None)
        if run is None and (not request_id or time.time() - started > 60):
            run = runs[0] if runs else None
        status = (run or {}).get("status", "Unknown")
        if status in ("Completed", "Failed", "Cancelled", "Disabled"):
            out = {"status": status, "seconds": int(time.time() - started)}
            if status != "Completed":
                out["error"] = (run.get("serviceExceptionJson") or "")[:600]
            return out
    return {"status": "StillRunning", "seconds": timeout_s}


# --------------------------------------------------------------------------- --export-report

def export_report(client: FabricClient, ws_id: str) -> dict:
    """Write the deployed report's definition back into fabric/<report>.Report (PBIR, Fabric's own bytes)."""
    folder = FABRIC_DIR / f"{REPORT_NAME}.Report"
    report = client.item(ws_id, "reports", REPORT_NAME, required=False)
    if report is None:
        raise FabricError(f"report {REPORT_NAME} not found. Deploy it first: .\\tasks.ps1 deploy -Env <env>")
    d = client.request("POST", f"workspaces/{ws_id}/reports/{report['id']}/getDefinition",
                       params={"format": "PBIR"}, json_body={})
    parts = [p for p in d["definition"]["parts"] if p["path"] not in ("definition.pbir", ".platform")]
    if not any(p["path"].startswith("definition/") for p in parts):
        raise FabricError("Fabric returned the old single-file format (PBIR-Legacy), not PBIR. Nothing written.")
    # Replace the definition folder wholesale, so pages and visuals deleted in the browser disappear here too.
    shutil.rmtree(folder / "definition", ignore_errors=True)
    with_ids = []
    for p in parts:
        target = folder / p["path"]
        target.parent.mkdir(parents=True, exist_ok=True)
        data = base64.b64decode(p["payload"])
        target.write_bytes(data)
        if any(set(g) - {"0", "-"} for g in GUID.findall(data.decode("utf-8", "replace"))):
            with_ids.append(p["path"])
    return {"report": REPORT_NAME, "files_written": len(parts), "folder": folder.relative_to(REPO_ROOT).as_posix(),
            "files_with_ids": with_ids,
            "next": "git diff fabric/ (check files_with_ids), commit on a branch, pull request to main"}


# --------------------------------------------------------------------------- main

def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--env", required=True, choices=ENVIRONMENTS)
    ap.add_argument("--capacity", help="capacity display name for a new workspace (saved to .env)")
    ap.add_argument("--skip-refresh", action="store_true", help="don't refresh (frame) the semantic model")
    ap.add_argument("--allow-prod", action="store_true", help="required for --env prod")
    ap.add_argument("--export-report", action="store_true",
                    help="write the report from Fabric back into fabric/ instead of deploying")
    args = ap.parse_args()

    cfg = env_config(args.env)
    steps: dict = {}
    summary: dict = {"ok": False, "env": args.env, "workspace": cfg["workspace"], "steps": steps}
    try:
        if args.export_report:
            del summary["steps"]
            client = FabricClient(TokenCache())
            summary["export"] = export_report(client, client.workspace(cfg["workspace"])["id"])
            summary["ok"] = True
            finish(summary)

        if args.env == "prod" and not args.allow_prod:
            raise FabricError("deploying to prod needs --allow-prod (.\\tasks.ps1 deploy -Env prod -Yes)")
        items = fabric_items()
        check_parameter_file()
        check_dbt_pins()

        tokens = TokenCache()
        client = FabricClient(tokens)

        # 1. Workspace, lakehouse, warehouse, schemas
        log(f"[1/4] Provisioning {cfg['workspace']}")
        prov = provision(cfg, tokens, args.capacity)
        ws_id = prov["workspace_id"]
        steps["provision"] = prov["steps"]

        git = git_state(client, ws_id)
        if git != "NotConnected":
            raise FabricError(f"{cfg['workspace']} is connected to Git ({git}). It is deployed from main only "
                              "(ADR 0003): disconnect it in Workspace settings > Git integration, then deploy again.")

        running = running_items(client, ws_id)
        if running:
            raise FabricError(f"not deploying while these are running: {', '.join(running)}. Deploy again when "
                              "they finish (step 1, provisioning, is done and idempotent).")

        # 2. dbt job from dbt/
        log(f"[2/4] Publishing dbt job {cfg['items']['dbt_job']}")
        wh_item = client.item(ws_id, "warehouses", cfg["items"]["warehouse"])
        warehouse = client.request("GET", f"workspaces/{ws_id}/warehouses/{wh_item['id']}", lro=False)
        definition = job_definition(ws_id, warehouse, "build", {"threads": 4, "exclude": ""})
        _, action = ensure_dbt_job(client, ws_id, cfg["items"]["dbt_job"], definition)
        steps["dbt_job"] = action

        # 3. fabric/ with fabric-cicd
        conn_id, found = dbt_connection_id(client, cfg, ws_id)
        log(f"[3/4] Publishing fabric/ ({len(items)} items) with fabric-cicd; dbt connection: {found}")
        steps["fabric"] = publish_fabric(client, ws_id, args.env, items, conn_id, tutorial_items(client, ws_id))
        steps["fabric"]["dbt_connection"] = found

        # 4. Post-steps
        log("[4/4] Post-steps")
        lh = client.item(ws_id, "lakehouses", cfg["items"]["lakehouse"])
        steps["teams"] = sync_teams_webhook(OneLake(ws_id, tokens), lh["id"])
        model = client.item(ws_id, "semanticModels", MODEL_NAME, required=False)
        if args.skip_refresh or model is None:
            steps["refresh"] = "skipped"
        elif gold_table_count(prov["sql_endpoint"], cfg["items"]["warehouse"], tokens) == 0:
            # A new environment: the model can't frame tables dbt hasn't built. Direct Lake frames on its
            # own once the pipeline (or .\tasks.ps1 build -FirstBuild) has built gold.
            steps["refresh"] = "skipped: gold is empty (first build not run yet)"
        else:
            log(f"Refreshing {MODEL_NAME}")
            steps["refresh"] = refresh_model(client, ws_id, model["id"])
        report = client.item(ws_id, "reports", REPORT_NAME, required=False)
        if report is not None:
            summary["report_url"] = f"https://app.fabric.microsoft.com/groups/{ws_id}/reports/{report['id']}"

        refresh = steps["refresh"]
        summary["ok"] = isinstance(refresh, str) or refresh.get("status") == "Completed"
        if not summary["ok"]:
            summary["error"] = (f"everything deployed, but the model refresh {refresh.get('status')} (steps.refresh). "
                                "A missing Delta table: gold isn't fully built, or a gold rename isn't mirrored in "
                                "the table's sourceColumn/entityName. Credentials: Fabric > model > Settings > Data "
                                "source credentials > Edit (OAuth2). Then deploy again.")
    except FabricError as e:
        summary["error"] = str(e)
    except Exception as e:  # fabric-cicd raises its own exception types
        summary["error"] = f"{type(e).__name__}: {e}"
    finish(summary)


if __name__ == "__main__":
    main()
