#!/usr/bin/env python3
"""
VERO Phase 3 - file editor.

Takes a repo + a task, asks VERO (via Groq) to propose an edit to ONE
specific file, writes the result to a NEW branch (never main/master), and
leaves it there for a human to review via a pull request (see pr.py for
that step - this script only creates the branch + commit).

Safety model:
  - Never writes to the default branch directly.
  - Never deletes a repo or force-pushes.
  - Only ever touches the one file path you pass it.
  - You review the diff on GitHub before anything is merged.

Usage:
    export GROQ_API_KEY="gsk_..."
    export GITHUB_TOKEN="ghp_..."      # needs 'repo' scope to push
    python3 editor.py owner/repo path/to/file.py "add input validation"
"""

import os
import sys
import json
import base64
import urllib.request
import urllib.error

from vero import call_groq
from repo_reader import get_default_branch, get_file_content, _request, USER_AGENT, GITHUB_API

EDIT_SYSTEM_PROMPT = (
    "You are VERO, a careful coding assistant editing ONE existing file. "
    "You will be given the file's current full content and an instruction. "
    "Respond with ONLY the complete new file content - no explanation, no "
    "markdown fences, no commentary before or after. The output must be the "
    "full file, ready to save as-is, including any parts that are unchanged."
)


def propose_edit(current_content: str, instruction: str, api_key: str) -> str:
    task = (
        f"Current file content:\n\n{current_content}\n\n"
        f"Instruction: {instruction}\n\n"
        "Remember: output ONLY the full new file content, nothing else."
    )
    # Reuse call_groq but swap in the edit-specific system prompt by
    # constructing the payload directly (call_groq hardcodes its own
    # system prompt, which is meant for plan+code answers, not raw edits).
    import vero as vero_mod
    original_prompt = vero_mod.SYSTEM_PROMPT
    vero_mod.SYSTEM_PROMPT = EDIT_SYSTEM_PROMPT
    try:
        result = call_groq(task, api_key)
    finally:
        vero_mod.SYSTEM_PROMPT = original_prompt

    # Strip accidental markdown fences if the model added them anyway.
    result = result.strip()
    if result.startswith("```"):
        lines = result.split("\n")
        if lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        result = "\n".join(lines)
    return result


def get_file_sha(owner: str, repo: str, path: str, branch: str, token: str) -> str | None:
    url = f"{GITHUB_API}/repos/{owner}/{repo}/contents/{path}?ref={branch}"
    try:
        data = _request(url, token)
        return data.get("sha")
    except SystemExit:
        return None  # file doesn't exist yet - that's fine, it's a new file


def create_branch(owner: str, repo: str, new_branch: str, from_branch: str, token: str) -> None:
    ref_url = f"{GITHUB_API}/repos/{owner}/{repo}/git/ref/heads/{from_branch}"
    base = _request(ref_url, token)
    sha = base["object"]["sha"]

    body = json.dumps({"ref": f"refs/heads/{new_branch}", "sha": sha}).encode("utf-8")
    req = urllib.request.Request(
        f"{GITHUB_API}/repos/{owner}/{repo}/git/refs",
        data=body,
        headers={
            "Authorization": f"Bearer {token}",
            "User-Agent": USER_AGENT,
            "Accept": "application/vnd.github+json",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    try:
        urllib.request.urlopen(req, timeout=30)
    except urllib.error.HTTPError as e:
        if e.code == 422:
            return  # branch already exists - fine, we'll push to it
        raise SystemExit(f"Failed to create branch: {e.read().decode()}")


def commit_file(
    owner: str, repo: str, path: str, content: str, branch: str,
    message: str, token: str, existing_sha: str | None,
) -> str:
    payload = {
        "message": message,
        "content": base64.b64encode(content.encode("utf-8")).decode("ascii"),
        "branch": branch,
    }
    if existing_sha:
        payload["sha"] = existing_sha

    body = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        f"{GITHUB_API}/repos/{owner}/{repo}/contents/{path}",
        data=body,
        headers={
            "Authorization": f"Bearer {token}",
            "User-Agent": USER_AGENT,
            "Accept": "application/vnd.github+json",
            "Content-Type": "application/json",
        },
        method="PUT",
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            return data["commit"]["html_url"]
    except urllib.error.HTTPError as e:
        raise SystemExit(f"Failed to commit file: {e.read().decode()}")


def main() -> None:
    if len(sys.argv) < 4:
        raise SystemExit(
            'Usage: python3 editor.py owner/repo path/to/file.py "instruction"'
        )

    repo_arg, path, *instruction_parts = sys.argv[1:]
    instruction = " ".join(instruction_parts)

    if "/" not in repo_arg:
        raise SystemExit("Repo must be in 'owner/repo' format")
    owner, repo = repo_arg.split("/", 1)

    groq_key = os.environ.get("GROQ_API_KEY")
    if not groq_key:
        raise SystemExit("GROQ_API_KEY is not set.")

    github_token = os.environ.get("GITHUB_TOKEN")
    if not github_token:
        raise SystemExit(
            "GITHUB_TOKEN is not set. This script needs to push a branch, "
            "so it requires a token with 'repo' scope: "
            "https://github.com/settings/tokens"
        )

    default_branch = get_default_branch(owner, repo, github_token)
    current = get_file_content(owner, repo, path, default_branch, github_token)
    if current is None:
        current = ""  # new file
        print(f"[VERO] '{path}' doesn't exist yet - will create it as new.")
    else:
        print(f"[VERO] Read current '{path}' ({len(current)} chars).")

    print(f"[VERO] Asking Groq to apply: {instruction}")
    new_content = propose_edit(current, instruction, groq_key)

    safe_suffix = "".join(c if c.isalnum() else "-" for c in instruction.lower())[:40].strip("-")
    branch_name = f"vero/{safe_suffix or 'edit'}"

    print(f"[VERO] Creating branch '{branch_name}' from '{default_branch}'.")
    create_branch(owner, repo, branch_name, default_branch, github_token)

    existing_sha = get_file_sha(owner, repo, path, branch_name, github_token)
    commit_url = commit_file(
        owner, repo, path, new_content, branch_name,
        message=f"VERO: {instruction}",
        token=github_token,
        existing_sha=existing_sha,
    )

    print(f"[VERO] Pushed change to branch '{branch_name}'.")
    print(f"[VERO] Commit: {commit_url}")
    print(
        f"[VERO] Nothing was merged. Review the diff, then open a PR "
        f"(see pr.py) or merge manually on GitHub."
    )


if __name__ == "__main__":
    main()
