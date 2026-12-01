"""Run the daily pipeline pl_daily_load, and copy the Teams webhook URL it needs.

    python scripts/pipeline.py --env dev [--run] [--skip-upload] [--timeout 3600]

The pipeline and its notebooks are deployed from fabric/ by scripts/deploy.py (`tasks.ps1 deploy`):

    Ingest bronze (nb_ingest_bronze) -> Check source freshness (nb_dbt_freshness) -> Build with dbt (dbt_lpb)
        -> Alert Teams (nb_dbt_alert, runs when the dbt step completes, pass or fail)

This script:
  * copies TEAMS_WEBHOOK_URL from .env to lh_bronze Files/_config/teams_webhook_url.txt, where nb_dbt_alert
    reads it (never into git or the pipeline). Without it the notebook does a dry run (card saved to
    Files/_alerts/). deploy.py does the same after every deploy.
  * with --run: uploads new landing files first (as load_bronze.py does, unless --skip-upload), runs the
    pipeline, waits, and prints each activity's status and the notebooks' exit values.

Ends with a one-line JSON summary on stdout. Progress goes to stderr.
"""
from __future__ import annotations

import argparse
import json
import time
from datetime import datetime, timedelta, timezone

from fabric_common import (ENVIRONMENTS, FabricClient, FabricError, OneLake, TokenCache, env_config, finish, log,
                           read_env_file)
from load_bronze import upload_landing

WEBHOOK_FILE = "Files/_config/teams_webhook_url.txt"   # inside lh_bronze; read by nb_dbt_alert


def sync_teams_webhook(onelake: OneLake, lakehouse_id: str) -> str:
    """Copy TEAMS_WEBHOOK_URL from .env to the lakehouse, where nb_dbt_alert reads it.

    The URL works like a password (anyone with it can post to the channel), so it stays out of git and out of
    the pipeline definition. Removing it from .env leaves the lakehouse copy alone; delete
    Files/_config/teams_webhook_url.txt in the lakehouse to go back to dry runs.
    """
    url = read_env_file().get("TEAMS_WEBHOOK_URL", "").strip()
    if not url:
        return "not configured: nb_dbt_alert will do dry runs (set TEAMS_WEBHOOK_URL in .env)"
    if not url.startswith("https://"):
        raise FabricError("TEAMS_WEBHOOK_URL in .env must start with https://")
    onelake.upload(f"{lakehouse_id}/{WEBHOOK_FILE}", url.encode("utf-8"))
    return f"webhook URL copied to lh_bronze {WEBHOOK_FILE}"


def run_pipeline(client: FabricClient, ws_id: str, pl_id: str, timeout_s: int) -> dict:
    resp = client.request("POST", f"workspaces/{ws_id}/items/{pl_id}/jobs/instances",
                          params={"jobType": "Pipeline"}, lro=False)
    location = resp.get("_location")
    if not location:
        raise FabricError(f"pipeline run returned no job location: {resp}")
    run_id = location.rstrip("/").split("/")[-1]
    started = time.time()
    status = "NotStarted"
    while time.time() - started < timeout_s:
        time.sleep(20)
        job = client.request("GET", location, lro=False)
        if job.get("status") != status:
            status = job.get("status")
            log(f"  pipeline {status} after {int(time.time() - started)}s")
        if status in ("Completed", "Failed", "Cancelled", "Deduped"):
            job["_seconds"] = int(time.time() - started)
            job["_run_id"] = run_id
            return job
    raise FabricError(f"pipeline still {status} after {timeout_s}s (job {location})")


def activity_runs(client: FabricClient, ws_id: str, run_id: str) -> list[dict]:
    now = datetime.now(timezone.utc)
    body = {"filters": [], "orderBy": [{"orderBy": "ActivityRunStart", "order": "ASC"}],
            "lastUpdatedAfter": (now - timedelta(days=1)).isoformat(),
            "lastUpdatedBefore": (now + timedelta(hours=1)).isoformat()}
    resp = client.request("POST", f"workspaces/{ws_id}/datapipelines/pipelineruns/{run_id}/queryactivityruns",
                          json_body=body, lro=False)
    rows = resp.get("value", resp if isinstance(resp, list) else [])
    out = []
    for r in rows:
        row = {"activity": r.get("activityName"), "status": r.get("status"),
               "seconds": round((r.get("durationInMs") or 0) / 1000)}
        output = r.get("output") or {}
        exit_value = (output.get("result") or {}).get("exitValue") if isinstance(output, dict) else None
        if exit_value:
            try:
                row["exit_value"] = json.loads(exit_value)
            except (TypeError, json.JSONDecodeError):
                row["exit_value"] = exit_value
        err = r.get("error") or {}
        if err.get("message"):
            row["error"] = err["message"][:400]
        out.append(row)
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--env", required=True, choices=ENVIRONMENTS)
    ap.add_argument("--run", action="store_true", help="run the pipeline and wait")
    ap.add_argument("--skip-upload", action="store_true", help="with --run: don't upload data/landing first")
    ap.add_argument("--timeout", type=int, default=3600, help="seconds to wait for the run")
    args = ap.parse_args()

    cfg = env_config(args.env)
    summary: dict = {"ok": False, "env": args.env, "workspace": cfg["workspace"]}
    try:
        tokens = TokenCache()
        client = FabricClient(tokens)
        ws = client.workspace(cfg["workspace"])
        lh = client.item(ws["id"], "lakehouses", cfg["items"]["lakehouse"])
        pl = client.item(ws["id"], "dataPipelines", cfg["items"]["pipeline"], required=False)
        if pl is None:
            raise FabricError(f"pipeline {cfg['items']['pipeline']} not found. "
                              f"Run: .\\tasks.ps1 deploy -Env {args.env}")
        summary["teams"] = sync_teams_webhook(OneLake(ws["id"], tokens), lh["id"])

        if args.run:
            if not args.skip_upload:
                summary["upload"] = upload_landing(OneLake(ws["id"], tokens), lh["id"], cfg["landing_path"])
            log(f"Running {cfg['items']['pipeline']}")
            job = run_pipeline(client, ws["id"], pl["id"], args.timeout)
            summary["run"] = {"status": job.get("status"), "seconds": job["_seconds"],
                              "activities": activity_runs(client, ws["id"], job["_run_id"])}
            summary["ok"] = job.get("status") == "Completed"
            if not summary["ok"]:
                summary["error"] = f"pipeline {job.get('status')}: {json.dumps(job.get('failureReason'))[:400]}"
        else:
            summary["ok"] = True
    except FabricError as e:
        summary["error"] = str(e)
    finish(summary)


if __name__ == "__main__":
    main()
