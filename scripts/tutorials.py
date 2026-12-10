"""Run the tutorial notebooks locally (rendered copies for GitHub) or deploy them to Fabric.

    python scripts/tutorials.py run    --env dev [--episode 01|02|03]
    python scripts/tutorials.py deploy --env dev [--run] [--episode 01|02|03] [--timeout 1800]

run     Executes tutorials/<episode>/<episode>.ipynb with papermill on the "dbt-tutorial" kernel (registered
        here if needed, on .venv, with the _tutorial extension that makes `%run nb_tutorial_setup` work
        locally). Scrubs the outputs (SQL endpoint and warehouse server names, workspace, item and tenant
        GUIDs, UPNs and emails, C:\\Users\\<name> paths become placeholders such as <sql-endpoint>) and
        writes tutorials/rendered/<episode>.ipynb. Fails if a scrub pattern survives. Always deletes the temp
        project (tutorials/.tmp). Also sets up the nbstripout git filter that .gitattributes names.
deploy  Uploads nb_tutorial_setup (with tutorials/_tutorial.py pasted into its helper cell) and the episode
        notebooks into the workspace folder "Tutorials", as Python notebooks, by name (idempotent). Checks
        that the setup notebook's pins match tutorials/requirements-tutorials.txt and requirements.txt.
        With --run: runs each episode through the job scheduler API, waits, and reads the run log the
        notebook's cleanup() saves to lh_bronze Files/_runs/tutorials/<notebook>.json.

Ends with a one-line JSON summary on stdout. Progress goes to stderr.
"""
from __future__ import annotations

import argparse
import base64
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

from fabric_common import (ENVIRONMENTS, REPO_ROOT, FabricClient, FabricError, OneLake, TokenCache, env_config, finish, log,
                           read_env_file)

TUTORIALS = REPO_ROOT / "tutorials"
RENDERED = TUTORIALS / "rendered"
TMP = TUTORIALS / ".tmp"
SETUP_NB = TUTORIALS / "nb_tutorial_setup.ipynb"
HELPERS = TUTORIALS / "_tutorial.py"
REQUIREMENTS = TUTORIALS / "requirements-tutorials.txt"
EPISODES = {"01": TUTORIALS / "01-why-dbt" / "01-why-dbt.ipynb",
            "02": TUTORIALS / "02-build-only-what-you-need" / "02-build-only-what-you-need.ipynb",
            "03": TUTORIALS / "03-reference-data-is-code" / "03-reference-data-is-code.ipynb"}
KERNEL = "dbt-tutorial"
FOLDER = "Tutorials"
HELPER_IMPORT = "from _tutorial import *"
MAX_OUTPUT_LINES = 40


# ------------------------------------------------------------------------------------------- scrubbing

GUID = r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}"
SURVIVOR_PATTERNS = {
    "sql endpoint": r"[A-Za-z0-9-]+\.(datawarehouse\.fabric\.microsoft\.com|database\.windows\.net|pbidedicated\.windows\.net)",
    "guid": GUID,
    "email/upn": r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}",
    "user path": r"[A-Za-z]:[\\/]+Users[\\/]+(?!<user>)[^\\/\s'\"<>]+",
}


def scrubber(known: dict[str, str]):
    """known: literal value -> placeholder (workspace id, tenant id, item ids, server), applied first."""
    rules = [(re.escape(v), p) for v, p in sorted(known.items(), key=lambda kv: -len(kv[0])) if v]
    rules += [
        (SURVIVOR_PATTERNS["sql endpoint"], "<sql-endpoint>"),
        (GUID, "<guid>"),
        (SURVIVOR_PATTERNS["email/upn"], "<user@domain>"),
        (r"([A-Za-z]:[\\/]+Users[\\/]+)(?!<user>)[^\\/\s'\"<>]+", r"\1<user>"),
    ]
    compiled = [(re.compile(p, re.IGNORECASE), r) for p, r in rules]

    def scrub(text: str) -> tuple[str, int]:
        n = 0
        for pattern, repl in compiled:
            text, k = pattern.subn(repl, text)
            n += k
        return text, n
    return scrub


def walk_strings(obj, fn, skip_keys=("image/png", "image/jpeg")):
    """Apply fn to every string in a notebook (outputs, metadata, sources), except binary image payloads."""
    if isinstance(obj, dict):
        return {k: (v if k in skip_keys else walk_strings(v, fn, skip_keys)) for k, v in obj.items()}
    if isinstance(obj, list):
        return [walk_strings(v, fn, skip_keys) for v in obj]
    if isinstance(obj, str):
        return fn(obj)
    return obj


def survivors(nb: dict, known: dict[str, str]) -> list[str]:
    found = []

    def check(s: str) -> str:
        for name, pattern in SURVIVOR_PATTERNS.items():
            m = re.search(pattern, s, re.IGNORECASE)
            if m:
                found.append(f"{name}: {m.group(0)[:12]}…")
        for value in known:
            if value and value.lower() in s.lower():
                found.append(f"known value ({known[value]})")
        return s
    walk_strings(nb, check)
    return found


def known_values(env: str) -> dict[str, str]:
    """IDs and names that must never appear in a rendered notebook, with their placeholders."""
    cfg = env_config(env)
    dotenv = read_env_file()
    tokens = TokenCache()
    client = FabricClient(tokens)
    known = {tokens.tenant_id(): "<tenant-id>"}
    for key in ("FABRIC_TENANT_ID", "AZURE_TENANT_ID"):
        if dotenv.get(key):
            known[dotenv[key]] = "<tenant-id>"
    if dotenv.get("FABRIC_SQL_ENDPOINT"):
        known[dotenv["FABRIC_SQL_ENDPOINT"]] = "<sql-endpoint>"
    ws = client.workspace(cfg["workspace"])
    known[ws["id"]] = "<workspace-id>"
    for item in client.list(f"workspaces/{ws['id']}/items"):
        known[item["id"]] = "<item-id>"
    user = os.environ.get("USERNAME") or os.environ.get("USER")
    if user and len(user) > 3:
        known[user] = "<user>"
    return known


# --------------------------------------------------------------------------------------------- local

def ensure_kernel() -> str:
    """Register the "dbt-tutorial" kernel on this venv, with the _tutorial extension (local %run of the
    setup notebook by name, like Fabric). Rewritten every time, so moving the repo is fine."""
    from ipykernel.kernelspec import install
    path = Path(install(user=True, kernel_name=KERNEL, display_name="dbt-tutorial (.venv)"))
    spec = json.loads((path / "kernel.json").read_text(encoding="utf-8"))
    spec["argv"] = [sys.executable, "-m", "ipykernel_launcher", "-f", "{connection_file}",
                    "--IPKernelApp.extensions=_tutorial"]
    spec["env"] = {"PYTHONPATH": str(TUTORIALS), "PYTHONIOENCODING": "utf-8", "MPLBACKEND": "module://matplotlib_inline.backend_inline"}
    (path / "kernel.json").write_text(json.dumps(spec, indent=1), encoding="utf-8")
    return str(path)


def ensure_git_filter() -> None:
    """The nbstripout filter .gitattributes names for tutorials/**/*.ipynb (local git config, idempotent)."""
    py = Path(sys.executable).as_posix()
    for key, value in (("filter.nbstripout.clean", f'"{py}" -m nbstripout'),
                       ("filter.nbstripout.smudge", "cat"),
                       ("diff.ipynb.textconv", f'"{py}" -m nbstripout -t')):
        subprocess.run(["git", "config", "--local", key, value], cwd=REPO_ROOT, check=True)


def output_lines(cell: dict) -> int:
    n = 0
    for out in cell.get("outputs", []):
        if out.get("output_type") == "stream":
            n += "".join(out.get("text", "")).count("\n")
        elif "data" in out and "text/plain" in out["data"] and "image/png" not in out["data"]:
            n += "".join(out["data"]["text/plain"]).count("\n") + 1
    return n


def run_local(env: str, episodes: list[str]) -> dict:
    import papermill
    ensure_git_filter()
    kernel_path = ensure_kernel()
    log(f"Kernel {KERNEL}: {kernel_path}")
    known = known_values(env)
    scrub = scrubber(known)
    RENDERED.mkdir(exist_ok=True)
    results = {}
    os.environ["TUTORIAL_ENV"] = env
    for ep in episodes:
        src = EPISODES[ep]
        raw = TMP.parent / ".tmp_rendered" / src.name
        raw.parent.mkdir(exist_ok=True)
        started = time.time()
        res: dict = {"notebook": src.name}
        try:
            log(f"Running {src.name}")
            papermill.execute_notebook(str(src), str(raw), kernel_name=KERNEL, cwd=str(src.parent),
                                       progress_bar=False, log_output=False)
            res["ok"] = True
        except Exception as e:  # noqa: BLE001 - papermill raises PapermillExecutionError and others
            res.update(ok=False, error=str(e).strip().splitlines()[-1][:400] if str(e).strip() else repr(e))
        finally:
            shutil.rmtree(TMP, ignore_errors=True)   # the notebook's cleanup() may not have run
        res["seconds"] = round(time.time() - started)
        if raw.exists():
            nb = json.loads(raw.read_text(encoding="utf-8"))
            count = {"n": 0}

            def fix(s: str) -> str:
                s2, k = scrub(s)
                count["n"] += k
                return s2
            nb = walk_strings(nb, fix)
            left = survivors(nb, known)
            code = [c for c in nb["cells"] if c["cell_type"] == "code"]
            res.update(scrubbed=count["n"], code_cells=len(code),
                       executed=sum(1 for c in code if c.get("execution_count")),
                       errors=sum(1 for c in code for o in c.get("outputs", []) if o.get("output_type") == "error"),
                       images=sum(1 for c in code for o in c.get("outputs", []) if "image/png" in o.get("data", {})),
                       longest_output=max((output_lines(c) for c in code), default=0))
            if left:
                res.update(ok=False, error=f"scrub patterns survived: {sorted(set(left))[:5]}")
            elif res["ok"]:
                out = RENDERED / src.name
                out.write_text(json.dumps(nb, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
                res["rendered"] = out.relative_to(REPO_ROOT).as_posix()
            if res["ok"] and res["longest_output"] > MAX_OUTPUT_LINES:
                res["warning"] = f"a cell prints {res['longest_output']} lines (aim for ~30)"
            raw.unlink()
        results[ep] = res
    shutil.rmtree(TMP.parent / ".tmp_rendered", ignore_errors=True)
    return results


# -------------------------------------------------------------------------------------------- Fabric

def check_pins() -> list[str]:
    """The setup notebook's PINS must match requirements-tutorials.txt, and its dbt pins requirements.txt."""
    def reqs(path: Path) -> dict[str, str]:
        return {re.split(r"[=~<>!]", line)[0].strip().lower(): line.strip()
                for line in path.read_text().splitlines() if line.strip() and not line.startswith("#")}
    tut, main = reqs(REQUIREMENTS), reqs(REPO_ROOT / "requirements.txt")
    setup = json.loads(SETUP_NB.read_text(encoding="utf-8"))
    source = "\n".join("".join(c["source"]) for c in setup["cells"] if c["cell_type"] == "code")
    m = re.search(r"PINS = \[(.*?)\]", source, re.S)
    pins = re.findall(r'"([^"]+)"', m.group(1)) if m else []
    if not pins:
        raise FabricError("nb_tutorial_setup: PINS not found")
    for pin in pins:
        name = re.split(r"[=~<>!]", pin)[0].lower()
        if tut.get(name) != pin:
            raise FabricError(f"nb_tutorial_setup pins {pin}, requirements-tutorials.txt has {tut.get(name)}")
        if name.startswith("dbt-") and main.get(name) != pin:
            raise FabricError(f"nb_tutorial_setup pins {pin}, requirements.txt has {main.get(name)}")
    return pins


def to_fabric_source(path: Path, inline_helpers: bool = False) -> str:
    """An .ipynb as a Fabric Python notebook in the git source format (the format of
    fabric/*.Notebook/notebook-content.py). For the setup notebook, the `from _tutorial import *` cell gets the helpers' code."""
    nb = json.loads(path.read_text(encoding="utf-8"))
    meta = {"kernel_info": {"name": "jupyter", "jupyter_kernel_name": "python3.11"}, "dependencies": {}}
    parts = ["# Fabric notebook source\n", "# METADATA ********************\n",
             "\n".join(f"# META {line}" for line in json.dumps(meta, indent=2).splitlines()) + "\n"]
    cell_meta = ('# METADATA ********************\n\n# META {\n# META   "language": "python",\n'
                 '# META   "language_group": "jupyter_python"\n# META }\n')
    for cell in nb["cells"]:
        src = "".join(cell["source"]).rstrip("\n")
        if cell["cell_type"] == "markdown":
            parts.append("# MARKDOWN ********************\n")
            # A blank markdown line is "# ": Fabric drops a bare "#" and merges the next line (SPIKE item 29).
            parts.append("\n".join(f"# {line}" for line in src.splitlines()) + "\n")
        elif cell["cell_type"] == "code":
            if inline_helpers and src.strip().startswith(HELPER_IMPORT):
                src = ("# tutorials/_tutorial.py, pasted in by .\\tasks.ps1 tutorials-deploy. Edit the file in the "
                       "repo, not here.\n" + HELPERS.read_text(encoding="utf-8").rstrip("\n"))
            parts.append("# CELL ********************\n")
            parts.append(src + "\n")
            parts.append(cell_meta)
    return "\n".join(parts)


def ensure_folder(client: FabricClient, ws_id: str) -> str:
    found = [f for f in client.list(f"workspaces/{ws_id}/folders") if f["displayName"] == FOLDER
             and not f.get("parentFolderId")]
    if found:
        return found[0]["id"]
    log(f"Creating folder {FOLDER}")
    return client.request("POST", f"workspaces/{ws_id}/folders", json_body={"displayName": FOLDER}, lro=False)["id"]


def deploy_notebook(client: FabricClient, ws_id: str, folder_id: str, name: str, source: str) -> tuple[dict, str]:
    definition = {"format": "fabricGitSource",
                  "parts": [{"path": "notebook-content.py", "payloadType": "InlineBase64",
                             "payload": base64.b64encode(source.encode("utf-8")).decode("ascii")}]}
    nb = client.item(ws_id, "notebooks", name, required=False)
    if nb is None:
        log(f"Creating notebook {FOLDER}/{name}")
        client.request("POST", f"workspaces/{ws_id}/notebooks",
                       json_body={"displayName": name, "definition": definition, "folderId": folder_id})
        return client.item(ws_id, "notebooks", name), "created"
    jobs = client.request("GET", f"workspaces/{ws_id}/items/{nb['id']}/jobs/instances", lro=False).get("value", [])
    if any(j.get("status") in ("NotStarted", "InProgress") for j in jobs):
        raise FabricError(f"notebook {name} is running; not updating it. Try again when it finishes.")
    log(f"Updating notebook {FOLDER}/{name}")
    client.request("POST", f"workspaces/{ws_id}/notebooks/{nb['id']}/updateDefinition",
                   json_body={"definition": definition})
    action = "updated"
    if nb.get("folderId") != folder_id:
        client.request("POST", f"workspaces/{ws_id}/items/{nb['id']}/move",
                       json_body={"targetFolderId": folder_id}, lro=False)
        action += ", moved to " + FOLDER
    return nb, action


def run_fabric(client: FabricClient, tokens: TokenCache, ws_id: str, lakehouse_id: str, nb: dict,
               timeout_s: int) -> dict:
    from load_bronze import run_notebook
    lake = OneLake(ws_id, tokens)
    log_path = f"{lakehouse_id}/Files/_runs/tutorials/{nb['displayName']}.json"
    lake.delete(log_path)
    log(f"Running {nb['displayName']} in Fabric")
    job = run_notebook(client, ws_id, nb["id"], {}, timeout_s)
    res = {"status": job.get("status"), "seconds": job["_seconds"]}
    if job.get("status") != "Completed":
        res["error"] = json.dumps(job.get("failureReason"))[:500]
    raw = lake.read(log_path)
    if raw:
        run_log = json.loads(raw)["log"]
        setup_entry = next((e for e in run_log if e.get("call") == "setup"), {})
        res["setup_seconds"] = setup_entry.get("seconds")
        res["setup"] = {k: v for k, v in (setup_entry.get("summary") or {}).items()
                        if k in ("runtime", "clone", "clone error", "dbt install")}
        res["calls"] = [f"{e['call']}: {e['seconds']}s" + ("" if e.get("success", True) else " FAILED")
                        + (" " + json.dumps(e["statuses"]) if e.get("statuses") else "")
                        for e in run_log if e.get("call") != "setup"]
    else:
        res["run_log"] = "not found (cleanup() did not run)"
    return res


def deploy(env: str, episodes: list[str], run: bool, timeout_s: int) -> dict:
    pins = check_pins()
    cfg = env_config(env)
    tokens = TokenCache()
    client = FabricClient(tokens)
    ws = client.workspace(cfg["workspace"])
    folder_id = ensure_folder(client, ws["id"])
    deployed, notebooks = {}, {}
    nb, deployed["nb_tutorial_setup"] = deploy_notebook(client, ws["id"], folder_id, "nb_tutorial_setup",
                                                        to_fabric_source(SETUP_NB, inline_helpers=True))
    for ep in sorted(EPISODES):     # always deploy every episode; --episode only limits --run
        name = EPISODES[ep].stem
        notebooks[ep], deployed[name] = deploy_notebook(client, ws["id"], folder_id, name,
                                                        to_fabric_source(EPISODES[ep]))
    out = {"folder": FOLDER, "deployed": deployed, "pins": pins}
    if run:
        lh = client.item(ws["id"], "lakehouses", cfg["items"]["lakehouse"])
        out["runs"] = {ep: run_fabric(client, tokens, ws["id"], lh["id"], notebooks[ep], timeout_s)
                       for ep in episodes}
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("action", choices=["run", "deploy"])
    ap.add_argument("--env", required=True, choices=ENVIRONMENTS)
    ap.add_argument("--episode", choices=sorted(EPISODES), help="only this episode (default: all)")
    ap.add_argument("--run", action="store_true", help="deploy: also run the episodes in Fabric and wait")
    ap.add_argument("--timeout", type=int, default=1800, help="deploy --run: seconds to wait per notebook")
    args = ap.parse_args()
    episodes = [args.episode] if args.episode else sorted(EPISODES)
    summary: dict = {"ok": False, "action": args.action, "env": args.env}
    try:
        if args.env == "prod":
            raise FabricError("tutorials don't run against prod")
        if args.action == "run":
            summary["episodes"] = run_local(args.env, episodes)
            summary["ok"] = all(r.get("ok") for r in summary["episodes"].values())
        else:
            summary.update(deploy(args.env, episodes, args.run, args.timeout))
            runs = summary.get("runs", {})
            summary["ok"] = all(r.get("status") == "Completed" for r in runs.values())
    except FabricError as e:
        summary["error"] = str(e)
    finish(summary)


if __name__ == "__main__":
    main()
