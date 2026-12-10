#!/usr/bin/env python3
"""
VERO Phase 2 - GitHub repo reader.

Fetches a repo's file tree and the contents of relevant text files (skipping
binaries, media, lockfiles, and anything huge) via the public GitHub REST
API, so VERO can reason about a real project instead of toy examples.

No write access here - this module only reads. Phase 3 will add editing.

Usage:
    export GITHUB_TOKEN="ghp_..."   # optional but raises your rate limit
    python3 repo_reader.py owner/repo
    python3 repo_reader.py owner/repo "explain what this project does"

If GITHUB_TOKEN is not set, this still works for public repos, just with a
lower (60 requests/hour) unauthenticated rate limit instead of 5000/hour.
"""

import os
import sys
import json
import base64
import urllib.request
import urllib.error

GITHUB_API = "https://api.github.com"
USER_AGENT = "Mozilla/5.0 (Linux; Android 10) VERO-CodingAssistant/0.1"

# Files/extensions worth reading as text. Everything else is listed in the
# tree but its content is skipped (images, binaries, lockfiles, etc).
TEXT_EXTENSIONS = {
    ".py", ".js", ".ts", ".tsx", ".jsx", ".json", ".md", ".txt", ".yml",
    ".yaml", ".toml", ".cfg", ".ini", ".sh", ".html", ".css", ".java",
    ".go", ".rs", ".c", ".h", ".cpp", ".rb", ".php", ".sql",
}

# Skip huge generated/vendored noise even if the extension matches.
SKIP_PATH_PARTS = {
    "node_modules", ".git", "dist", "build", "vendor", "__pycache__",
    ".venv", "venv", "package-lock.json", "yarn.lock",
}

MAX_FILE_BYTES = 30_000       # don't pull huge files into context
MAX_FILES_TO_READ = 25        # cap total files read per repo, keep it cheap


def _request(url: str, token: str | None) -> dict:
    headers = {
        "User-Agent": USER_AGENT,
        "Accept": "application/vnd.github+json",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", errors="replace")
        if e.code == 403 and "rate limit" in body.lower():
            raise SystemExit(
                "GitHub API rate limit hit. Set GITHUB_TOKEN (a personal "
                "access token, repo scope not required for public repos) "
                "to raise the limit from 60/hr to 5000/hr."
            )
        if e.code == 404:
            raise SystemExit(
                f"Repo or path not found (404): {url}\n"
                "Check the owner/repo spelling, or whether it's private "
                "(private repos need GITHUB_TOKEN with repo access)."
            )
        raise SystemExit(f"GitHub API error {e.code}: {body}")
    except urllib.error.URLError as e:
        raise SystemExit(f"Network error reaching GitHub: {e.reason}")


def get_default_branch(owner: str, repo: str, token: str | None) -> str:
    data = _request(f"{GITHUB_API}/repos/{owner}/{repo}", token)
    return data.get("default_branch", "main")


def get_tree(owner: str, repo: str, branch: str, token: str | None) -> list:
    url = f"{GITHUB_API}/repos/{owner}/{repo}/git/trees/{branch}?recursive=1"
    data = _request(url, token)
    if data.get("truncated"):
        print(
            "[warning] repo tree was truncated by GitHub's API (very large "
            "repo) - not every file is listed below.",
            file=sys.stderr,
        )
    return [item for item in data.get("tree", []) if item["type"] == "blob"]


def _is_skippable(path: str) -> bool:
    parts = path.split("/")
    return any(p in SKIP_PATH_PARTS for p in parts)


def _is_text_file(path: str) -> bool:
    for ext in TEXT_EXTENSIONS:
        if path.endswith(ext):
            return True
    return False


def get_file_content(
    owner: str, repo: str, path: str, branch: str, token: str | None
) -> str | None:
    url = f"{GITHUB_API}/repos/{owner}/{repo}/contents/{path}?ref={branch}"
    data = _request(url, token)
    if data.get("encoding") != "base64":
        return None
    try:
        raw = base64.b64decode(data["content"])
    except Exception:
        return None
    if len(raw) > MAX_FILE_BYTES:
        return (
            f"[skipped - {len(raw)} bytes, over the "
            f"{MAX_FILE_BYTES}-byte read limit]"
        )
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return "[skipped - not valid UTF-8 text]"


def summarize_repo(owner: str, repo: str, token: str | None) -> str:
    branch = get_default_branch(owner, repo, token)
    tree = get_tree(owner, repo, branch, token)

    lines = [f"Repository: {owner}/{repo} (branch: {branch})", "", "FILE TREE:"]
    for item in tree:
        lines.append(f"  {item['path']} ({item.get('size', 0)} bytes)")

    readable = [
        item for item in tree
        if _is_text_file(item["path"]) and not _is_skippable(item["path"])
    ]
    readable.sort(key=lambda i: i.get("size", 0))  # smaller files first
    readable = readable[:MAX_FILES_TO_READ]

    lines.append("")
    lines.append(
        f"FILE CONTENTS (showing {len(readable)} of "
        f"{sum(1 for i in tree if _is_text_file(i['path']))} text files):"
    )
    for item in readable:
        content = get_file_content(owner, repo, item["path"], branch, token)
        lines.append(f"\n--- {item['path']} ---")
        lines.append(content or "[could not read file]")

    return "\n".join(lines)


def main() -> None:
    if len(sys.argv) < 2:
        raise SystemExit(
            'Usage: python3 repo_reader.py owner/repo ["question about it"]'
        )

    repo_arg = sys.argv[1]
    if "/" not in repo_arg:
        raise SystemExit("Repo must be in 'owner/repo' format")
    owner, repo = repo_arg.split("/", 1)

    token = os.environ.get("GITHUB_TOKEN")
    summary = summarize_repo(owner, repo, token)

    if len(sys.argv) >= 3:
        # Hand the repo summary + question to VERO's Groq call.
        from vero import call_groq

        api_key = os.environ.get("GROQ_API_KEY")
        if not api_key:
            raise SystemExit("GROQ_API_KEY is not set.")
        question = " ".join(sys.argv[2:])
        task = (
            f"Here is a GitHub repository's structure and file contents:\n\n"
            f"{summary}\n\n"
            f"Question about this repository: {question}"
        )
        print(call_groq(task, api_key))
    else:
        print(summary)


if __name__ == "__main__":
    main()
