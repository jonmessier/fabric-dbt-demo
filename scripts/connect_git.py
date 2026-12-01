"""Fabric Git sync for a workspace: connect it to GitHub, then commit, pull or check status.

    python scripts/connect_git.py connect --env dev     # one time: connect + first sync
    python scripts/connect_git.py status  --env dev     # what differs between workspace and GitHub
    python scripts/connect_git.py commit  --env dev [--message "..."]   # workspace -> GitHub
    python scripts/connect_git.py pull    --env dev     # GitHub -> workspace

Where it syncs (config/environments.yml):
  github.owner / github.repo          the GitHub repository
  environments.<env>.git_branch       branch (dev: main)
  environments.<env>.git_directory    folder in the repo (dev: fabric)
Only environments with git_sync: true can be connected. Test/Prod are deployed by fabric-cicd.

Credentials: Fabric can't use your az login to reach GitHub. It needs a Fabric connection
(github.connection, type GitHubSourceControl) that holds a GitHub fine-grained personal access
token with Contents: read and write on the repository. `connect` reuses that connection if it
exists; otherwise it creates it from GITHUB_PAT in .env. The token is never printed. Once the
connection exists you can delete GITHUB_PAT from .env.

Needs: Workspace admin on the workspace, and the tenant setting "Users can sync workspace items
with GitHub repositories" turned on.

Idempotent: `connect` on a workspace already connected to the same repo, branch and folder only
reports it. Connected somewhere else is an error (disconnect in the workspace settings first).

Ends with a one-line JSON summary on stdout. Progress goes to stderr.
"""
from __future__ import annotations

import argparse

from fabric_common import ENVIRONMENTS, FabricClient, FabricError, env_config, finish, log, read_env_file

FALLBACK_CREATION_METHOD = "GitHubSourceControl.Contents"


# --------------------------------------------------------------------------- settings

def git_settings(cfg: dict) -> dict:
    if not cfg.get("git_sync"):
        raise FabricError(f"environment '{cfg['env']}' has git_sync: false in config/environments.yml. "
                          f"Only Dev is git-synced; Test/Prod are deployed by fabric-cicd.")
    gh = cfg.get("github") or {}
    missing = [k for k in ("owner", "repo", "connection") if not gh.get(k)]
    if missing:
        raise FabricError(f"config/environments.yml github: is missing {missing}")
    return {
        "owner": gh["owner"],
        "repo": gh["repo"],
        "connection": gh["connection"],
        "branch": cfg.get("git_branch", "main"),
        "directory": cfg.get("git_directory", "fabric"),
        "url": f"https://github.com/{gh['owner']}/{gh['repo']}",
    }


# --------------------------------------------------------------------------- GitHub connection

def github_creation_method(client: FabricClient) -> tuple[str, str]:
    """(creationMethod, url parameter name) for GitHubSourceControl, from the service itself."""
    try:
        for t in client.list("connections/supportedConnectionTypes?showAllCreationMethods=true"):
            if t.get("type") == "GitHubSourceControl":
                method = (t.get("creationMethods") or [{}])[0]
                params = [p["name"] for p in method.get("parameters", [])]
                url_param = next((p for p in params if p.lower() == "url"), params[0] if params else "url")
                return method.get("name", FALLBACK_CREATION_METHOD), url_param
    except FabricError as exc:
        log(f"  could not list supported connection types ({exc}); using defaults")
    return FALLBACK_CREATION_METHOD, "url"


def ensure_connection(client: FabricClient, git: dict, steps: dict) -> str:
    conn = client.find("connections", git["connection"])
    if conn is not None:
        if (conn.get("connectionDetails") or {}).get("type") != "GitHubSourceControl":
            raise FabricError(f"connection '{git['connection']}' exists but is not a GitHub source control "
                              f"connection; rename it or change github.connection")
        steps["connection"] = "exists"
        return conn["id"]

    pat = read_env_file().get("GITHUB_PAT", "")
    if not pat:
        raise FabricError(
            f"no Fabric connection '{git['connection']}' yet, and GITHUB_PAT is empty in .env. "
            f"Create a GitHub fine-grained token (github.com > Settings > Developer settings > "
            f"Fine-grained tokens) for repository {git['owner']}/{git['repo']} with "
            f"Contents: Read and write, put it in .env as GITHUB_PAT=..., and run this again.")

    method, url_param = github_creation_method(client)
    log(f"Creating Fabric connection {git['connection']} ({method}) for {git['url']}")
    conn = client.request("POST", "connections", lro=False, json_body={
        "connectivityType": "ShareableCloud",
        "displayName": git["connection"],
        "connectionDetails": {
            "type": "GitHubSourceControl",
            "creationMethod": method,
            "parameters": [{"dataType": "Text", "name": url_param, "value": git["url"]}],
        },
        "privacyLevel": "Organizational",
        "credentialDetails": {
            "singleSignOnType": "None",
            "connectionEncryption": "NotEncrypted",
            "skipTestConnection": False,
            "credentials": {"credentialType": "Key", "key": pat},
        },
    })
    steps["connection"] = "created (GITHUB_PAT can now be removed from .env)"
    return conn["id"]


# --------------------------------------------------------------------------- git operations

def git_connection(client: FabricClient, ws_id: str) -> dict:
    return client.request("GET", f"workspaces/{ws_id}/git/connection", lro=False)


def git_status(client: FabricClient, ws_id: str) -> dict:
    return client.request("GET", f"workspaces/{ws_id}/git/status")


def summarize_changes(status: dict) -> list[str]:
    out = []
    for c in status.get("changes", []):
        meta = c.get("itemMetadata") or {}
        name = f"{meta.get('displayName', '?')}.{meta.get('itemType', '?')}"
        ws, remote = c.get("workspaceChange"), c.get("remoteChange")
        side = "workspace " + ws if ws else ""
        if remote:
            side += (", " if side else "") + "GitHub " + remote
        if c.get("conflictType") not in (None, "None"):
            side += f" (CONFLICT: {c['conflictType']})"
        out.append(f"{name}: {side}")
    return out


def commit(client: FabricClient, ws_id: str, workspace_head: str | None, message: str) -> None:
    body = {"mode": "All", "comment": message[:300]}
    if workspace_head:
        body["workspaceHead"] = workspace_head
    client.request("POST", f"workspaces/{ws_id}/git/commitToGit", json_body=body)


def pull(client: FabricClient, ws_id: str, remote_hash: str, workspace_head: str | None) -> None:
    body = {
        "remoteCommitHash": remote_hash,
        "conflictResolution": {"conflictResolutionType": "Workspace",
                               "conflictResolutionPolicy": "PreferRemote"},
        "options": {"allowOverrideItems": True},
    }
    if workspace_head:
        body["workspaceHead"] = workspace_head
    client.request("POST", f"workspaces/{ws_id}/git/updateFromGit", json_body=body)


def _connect(client: FabricClient, ws_id: str, git: dict, conn_id: str) -> None:
    client.request("POST", f"workspaces/{ws_id}/git/connect", lro=False, json_body={
        "gitProviderDetails": {
            "gitProviderType": "GitHub",
            "ownerName": git["owner"],
            "repositoryName": git["repo"],
            "branchName": git["branch"],
            "directoryName": git["directory"],
        },
        "myGitCredentials": {"source": "ConfiguredConnection", "connectionId": conn_id},
    })


# --------------------------------------------------------------------------- commands

def cmd_connect(client: FabricClient, ws: dict, git: dict, message: str, steps: dict) -> None:
    ws_id = ws["id"]
    current = git_connection(client, ws_id)
    state = current.get("gitConnectionState")
    details = current.get("gitProviderDetails") or {}

    if state != "NotConnected":
        same = (details.get("ownerName", "").lower() == git["owner"].lower()
                and details.get("repositoryName", "").lower() == git["repo"].lower()
                and details.get("branchName") == git["branch"]
                and (details.get("directoryName") or "").strip("/") == git["directory"].strip("/"))
        if not same:
            raise FabricError(
                f"{ws['displayName']} is already connected to {details.get('ownerName')}/"
                f"{details.get('repositoryName')} branch {details.get('branchName')} folder "
                f"{details.get('directoryName')}. Disconnect it in Workspace settings > Git integration first.")
        steps["git_connect"] = "already connected"
    else:
        conn_id = ensure_connection(client, git, steps)
        log(f"Connecting {ws['displayName']} to {git['owner']}/{git['repo']} "
            f"branch {git['branch']} folder {git['directory']}/")
        try:
            _connect(client, ws_id, git, conn_id)
        except FabricError as exc:
            if "GitProviderResourceNotFound" in str(exc):
                raise FabricError(
                    f"GitHub can't find {git['owner']}/{git['repo']} branch '{git['branch']}' folder "
                    f"'{git['directory']}/' with the token in connection '{git['connection']}'. Check: the "
                    f"folder exists on that branch on GitHub (git ignores empty folders; fabric/README.md "
                    f"keeps it), the branch is pushed, and the token can read the repository.") from exc
            raise
        steps["git_connect"] = "connected"
        state = "Connected"

    if state == "ConnectedAndInitialized":
        steps["initialize"] = "already initialized"
        return

    # Workspace wins if both sides have content: the workspace is what the scripts built and ran.
    log("Initializing the connection (PreferWorkspace)")
    init = client.request("POST", f"workspaces/{ws_id}/git/initializeConnection",
                          json_body={"initializationStrategy": "PreferWorkspace"})
    action = init.get("requiredAction", "None")
    steps["initialize"] = f"done, required action: {action}"
    if action == "CommitToGit":
        log("First commit: workspace items -> GitHub")
        commit(client, ws_id, init.get("workspaceHead"), message)
        steps["first_sync"] = "committed workspace to GitHub"
    elif action == "UpdateFromGit":
        log("First sync: GitHub -> workspace")
        pull(client, ws_id, init["remoteCommitHash"], init.get("workspaceHead"))
        steps["first_sync"] = "updated workspace from GitHub"
    else:
        steps["first_sync"] = "nothing to sync"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("action", choices=["connect", "status", "commit", "pull"])
    ap.add_argument("--env", default="dev", choices=ENVIRONMENTS)
    ap.add_argument("--message", default=None, help="commit message (commit / first sync)")
    args = ap.parse_args()

    summary: dict = {"ok": False, "action": args.action, "env": args.env, "steps": {}}
    try:
        cfg = env_config(args.env)
        git = git_settings(cfg)
        summary.update(repo=f"{git['owner']}/{git['repo']}", branch=git["branch"], folder=git["directory"])
        client = FabricClient()
        ws = client.workspace(cfg["workspace"])
        message = args.message or f"Sync {cfg['workspace']} from Fabric"

        if args.action == "connect":
            cmd_connect(client, ws, git, message, summary["steps"])
        else:
            conn = git_connection(client, ws["id"])
            if conn.get("gitConnectionState") != "ConnectedAndInitialized":
                raise FabricError(f"{ws['displayName']} is not connected to Git yet "
                                  f"(state {conn.get('gitConnectionState')}). Run: .\\tasks.ps1 git-sync -GitAction connect")
            status = git_status(client, ws["id"])
            changes = summarize_changes(status)
            summary["changes"] = changes
            for line in changes:
                log(f"  {line}")
            ws_changes = [c for c in status.get("changes", []) if c.get("workspaceChange")]
            remote_changes = [c for c in status.get("changes", []) if c.get("remoteChange")]

            if args.action == "status":
                summary["steps"]["status"] = (f"{len(ws_changes)} workspace change(s), "
                                              f"{len(remote_changes)} GitHub change(s)")
            elif args.action == "commit":
                if remote_changes:
                    raise FabricError("GitHub has changes the workspace doesn't. Pull first: "
                                      ".\\tasks.ps1 git-sync -GitAction pull")
                if not ws_changes:
                    summary["steps"]["commit"] = "nothing to commit"
                else:
                    log(f"Committing {len(ws_changes)} change(s) to {git['branch']}")
                    commit(client, ws["id"], status.get("workspaceHead"), message)
                    summary["steps"]["commit"] = f"committed {len(ws_changes)} change(s)"
            elif args.action == "pull":
                if not remote_changes:
                    summary["steps"]["pull"] = "workspace already up to date"
                else:
                    log(f"Updating workspace with {len(remote_changes)} change(s) from {git['branch']}")
                    pull(client, ws["id"], status["remoteCommitHash"], status.get("workspaceHead"))
                    summary["steps"]["pull"] = f"applied {len(remote_changes)} change(s)"
        summary["ok"] = True
    except FabricError as exc:
        summary["error"] = str(exc)
        log(f"ERROR: {exc}")
    finish(summary)


if __name__ == "__main__":
    main()
