#!/usr/bin/env python3
"""
VERO Phase 3b - open a pull request for a branch editor.py created.

This never merges anything. It only opens a PR so a human can review the
diff on GitHub and decide whether to merge.

Usage:
    export GITHUB_TOKEN="ghp_..."
    python3 pr.py owner/repo vero/add-input-validation "Add input validation"
"""

import os
import sys
import json
import urllib.request
import urllib.error

from repo_reader import get_default_branch, USER_AGENT, GITHUB_API


def open_pr(
    owner: str, repo: str, head: str, base: str, title: str, body: str, token: str
) -> str:
    payload = json.dumps({
        "title": title,
        "head": head,
        "base": base,
        "body": body,
    }).encode("utf-8")
    req = urllib.request.Request(
        f"{GITHUB_API}/repos/{owner}/{repo}/pulls",
        data=payload,
        headers={
            "Authorization": f"Bearer {token}",
            "User-Agent": USER_AGENT,
            "Accept": "application/vnd.github+json",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            return data["html_url"]
    except urllib.error.HTTPError as e:
        raise SystemExit(f"Failed to open PR: {e.read().decode()}")


def main() -> None:
    if len(sys.argv) < 4:
        raise SystemExit(
            'Usage: python3 pr.py owner/repo branch-name "PR title"'
        )
    repo_arg, head_branch, *title_parts = sys.argv[1:]
    title = " ".join(title_parts)

    if "/" not in repo_arg:
        raise SystemExit("Repo must be in 'owner/repo' format")
    owner, repo = repo_arg.split("/", 1)

    token = os.environ.get("GITHUB_TOKEN")
    if not token:
        raise SystemExit("GITHUB_TOKEN is not set.")

    base = get_default_branch(owner, repo, token)
    body = (
        "Opened automatically by VERO.\n\n"
        "This PR was NOT merged automatically - a human must review the "
        "diff and merge it manually."
    )
    url = open_pr(owner, repo, head_branch, base, title, body, token)
    print(f"[VERO] Pull request opened: {url}")
    print("[VERO] Nothing was merged. Review and merge manually when ready.")


if __name__ == "__main__":
    main()
