"""Prepare the code repository using the existing Git credential manager.

Credentials stay in process memory and are never printed, written to a file,
embedded in a URL, or stored in Git configuration. Default operation is read-only.
Creating a private draft is explicit. Public visibility requires --publish.
"""
import argparse
import json
import os
import subprocess
import urllib.error
import urllib.request


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--name", default="AgentXCommerce")
    parser.add_argument("--create-private", action="store_true")
    parser.add_argument("--publish", action="store_true")
    args = parser.parse_args()
    if not args.name or any(c not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_." for c in args.name):
        parser.error("Invalid repository name")
    env = {**os.environ, "GCM_INTERACTIVE": "never", "GIT_TERMINAL_PROMPT": "0"}
    auth = subprocess.run(["git", "-c", "credential.interactive=false", "credential", "fill"],
                          input="protocol=https\nhost=github.com\n\n", text=True, capture_output=True, env=env)
    if auth.returncode:
        raise SystemExit("No usable cached GitHub credential; no credential details were printed.")
    credential = dict(line.split("=", 1) for line in auth.stdout.splitlines() if "=" in line)
    token = credential.get("password")
    if not token:
        raise SystemExit("Credential manager returned no token.")
    def api(path, method="GET", data=None):
        request = urllib.request.Request("https://api.github.com" + path,
            data=json.dumps(data).encode() if data is not None else None,
            headers={"Authorization": "Bearer " + token, "Accept": "application/vnd.github+json",
                     "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "AgentX-Ledger-build"}, method=method)
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                return json.load(response)
        except urllib.error.HTTPError as error:
            if error.code == 404:
                return None
            raise SystemExit(f"GitHub request failed: HTTP {error.code}; no credentials disclosed.") from None
    account = api("/user")["login"]
    path = f"/repos/{account}/{args.name}"
    repo = api(path)
    if repo is None and args.create_private:
        repo = api("/user/repos", "POST", dict(name=args.name, private=True,
                   description="AgentX seller negotiation: policy gates, official benchmarks, and reproducible evidence"))
    if args.publish:
        if repo is None:
            raise SystemExit("Prepare and review a private draft before publishing.")
        repo = api(path, "PATCH", {"private": False})
    result = dict(account=account, exists=repo is not None)
    if repo is not None:
        result.update(url=repo["html_url"], private=repo["private"], default_branch=repo["default_branch"])
    print(json.dumps(result))


if __name__ == "__main__":
    main()
