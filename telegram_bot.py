#!/usr/bin/env python3
"""
VERO Telegram bot - talk to VERO like a normal chat app.

Just send a normal message (no slash command needed) and VERO replies
using Groq, like any chat assistant. Slash commands are still available
for the GitHub-specific actions that need an explicit, deliberate trigger
(reading/editing a repo, opening a PR) - those always touch your GitHub
account, so they stay opt-in and explicit on purpose. Plain chat never
touches GitHub.

Commands (optional, for GitHub actions):
  /read <owner/repo> [question]   -> read a repo, optionally ask about it
  /edit <owner/repo> <path> <instruction>
                                   -> propose an edit on a new branch
  /pr <owner/repo> <branch> <title>
                                   -> open a PR for review (never auto-merges)
  /help                            -> show this list

This script polls Telegram for new messages (no public URL/webhook needed,
so it works from anywhere this process can reach the internet - including
a free always-on host). It never merges PRs or deletes anything on its
own; GitHub writes only ever happen via explicit /edit or /pr commands.

Setup:
    export TELEGRAM_BOT_TOKEN="123456:ABC..."
    export GROQ_API_KEY="gsk_..."
    export GITHUB_TOKEN="ghp_..."
    export ALLOWED_TELEGRAM_USER_ID="123456789"   # see note below
    python3 telegram_bot.py

IMPORTANT - lock the bot to you only:
Anyone who finds your bot's username on Telegram can message it, and
without a check, a stranger could trigger /edit or /pr on YOUR GitHub
repos using YOUR token. Set ALLOWED_TELEGRAM_USER_ID to your own numeric
Telegram user ID (message @userinfobot on Telegram to get it) and the bot
will ignore everyone else.
"""

import os
import sys
import time
import json
import traceback
import urllib.request
import urllib.error

from vero import call_groq
import repo_reader
import editor
import pr as pr_module

TELEGRAM_API = "https://api.telegram.org/bot{token}/{method}"
POLL_TIMEOUT_SECONDS = 30
MAX_TELEGRAM_MESSAGE = 3500  # Telegram's real limit is 4096; leave margin

# Keep a short rolling history per chat so VERO remembers the last few
# turns instead of answering each message cold, like a normal chat.
MAX_HISTORY_TURNS = 10
chat_histories: dict[int, list[dict]] = {}


def tg_call(token: str, method: str, params: dict | None = None) -> dict:
    url = TELEGRAM_API.format(token=token, method=method)
    data = json.dumps(params or {}).encode("utf-8")
    req = urllib.request.Request(
        url, data=data, headers={"Content-Type": "application/json"}, method="POST"
    )
    with urllib.request.urlopen(req, timeout=POLL_TIMEOUT_SECONDS + 10) as resp:
        return json.loads(resp.read().decode("utf-8"))


def send_message(token: str, chat_id: int, text: str) -> None:
    # Telegram caps message length - split long replies into chunks.
    for i in range(0, len(text), MAX_TELEGRAM_MESSAGE):
        chunk = text[i:i + MAX_TELEGRAM_MESSAGE]
        try:
            tg_call(token, "sendMessage", {"chat_id": chat_id, "text": chunk})
        except urllib.error.HTTPError as e:
            print(f"[bot] failed to send message: {e.read().decode()}", file=sys.stderr)


HELP_TEXT = (
    "Just talk to me normally - no commands needed for regular questions.\n\n"
    "Optional commands for GitHub actions (these are the only things that "
    "ever touch your repos):\n"
    "/read <owner/repo> [question] - read a GitHub repo, optionally ask about it\n"
    "/edit <owner/repo> <path> <instruction> - propose a file edit on a new branch\n"
    "/pr <owner/repo> <branch> <title> - open a PR for review (never auto-merges)\n"
    "/help - show this message"
)


def reply_as_chat(chat_id: int, text: str, groq_key: str) -> str:
    \"\"\"Plain conversational reply, with short rolling memory per chat.\"\"\"
    history = chat_histories.setdefault(chat_id, [])
    history.append({"role": "user", "content": text})
    history = history[-MAX_HISTORY_TURNS:]
    chat_histories[chat_id] = history

    reply = call_groq_chat(history, groq_key)
    history.append({"role": "assistant", "content": reply})
    chat_histories[chat_id] = history[-MAX_HISTORY_TURNS:]
    return reply


def call_groq_chat(history: list[dict], api_key: str) -> str:
    \"\"\"Like vero.call_groq but carries multi-turn history instead of one task.\"\"\"
    import urllib.request as _ur
    import urllib.error as _ue

    system_prompt = (
        "You are VERO, a helpful coding and general-purpose assistant chatting "
        "with the user over Telegram. Reply naturally and conversationally, "
        "like a normal chat - not every reply needs a PLAN/CODE format. Use "
        "code blocks only when actually sharing code. Keep replies reasonably "
        "concise since this is a phone chat."
    )
    payload = {
        "model": "openai/gpt-oss-120b",
        "messages": [{"role": "system", "content": system_prompt}] + history,
        "temperature": 0.4,
    }
    data = json.dumps(payload).encode("utf-8")
    req = _ur.Request(
        "https://api.groq.com/openai/v1/chat/completions",
        data=data,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "User-Agent": "Mozilla/5.0 (Linux; Android 10) VERO-CodingAssistant/0.1",
            "Accept": "application/json",
        },
        method="POST",
    )
    try:
        with _ur.urlopen(req, timeout=60) as resp:
            body = json.loads(resp.read().decode("utf-8"))
    except _ue.HTTPError as e:
        return f"[Groq error {e.code}] {e.read().decode('utf-8', errors='replace')}"
    except _ue.URLError as e:
        return f"[network error reaching Groq] {e.reason}"
    try:
        return body["choices"][0]["message"]["content"]
    except (KeyError, IndexError):
        return f"[unexpected Groq response] {body}"


def handle_command(text: str) -> str:
    parts = text.strip().split(maxsplit=1)
    cmd = parts[0].lower()
    rest = parts[1] if len(parts) > 1 else ""

    groq_key = os.environ["GROQ_API_KEY"]
    github_token = os.environ.get("GITHUB_TOKEN")

    if cmd in ("/start", "/help"):
        return HELP_TEXT

    if cmd == "/read":
        args = rest.split(maxsplit=1)
        if not args:
            return 'Usage: /read <owner/repo> [question]'
        repo_arg = args[0]
        if "/" not in repo_arg:
            return "Repo must be in 'owner/repo' format"
        owner, repo = repo_arg.split("/", 1)
        summary = repo_reader.summarize_repo(owner, repo, github_token)
        if len(args) > 1:
            question = args[1]
            task = (
                f"Here is a GitHub repository's structure and file contents:"
                f"\n\n{summary}\n\nQuestion about this repository: {question}"
            )
            return call_groq(task, groq_key)
        return summary[:MAX_TELEGRAM_MESSAGE]

    if cmd == "/edit":
        args = rest.split(maxsplit=2)
        if len(args) < 3:
            return 'Usage: /edit <owner/repo> <path> <instruction>'
        repo_arg, path, instruction = args
        if "/" not in repo_arg:
            return "Repo must be in 'owner/repo' format"
        if not github_token:
            return "GITHUB_TOKEN is not set on the server running this bot."
        owner, repo = repo_arg.split("/", 1)

        default_branch = editor.get_default_branch(owner, repo, github_token)
        current = editor.get_file_content(owner, repo, path, default_branch, github_token)
        is_new = current is None
        if is_new:
            current = ""
        new_content = editor.propose_edit(current, instruction, groq_key)

        safe_suffix = "".join(
            c if c.isalnum() else "-" for c in instruction.lower()
        )[:40].strip("-")
        branch_name = f"vero/{safe_suffix or 'edit'}"
        editor.create_branch(owner, repo, branch_name, default_branch, github_token)
        existing_sha = editor.get_file_sha(owner, repo, path, branch_name, github_token)
        commit_url = editor.commit_file(
            owner, repo, path, new_content, branch_name,
            message=f"VERO: {instruction}", token=github_token,
            existing_sha=existing_sha,
        )
        note = "(new file)" if is_new else ""
        return (
            f"Pushed to branch '{branch_name}' {note}\n{commit_url}\n\n"
            f"Nothing merged. Open a PR with:\n"
            f"/pr {repo_arg} {branch_name} \"{instruction}\""
        )

    if cmd == "/pr":
        args = rest.split(maxsplit=2)
        if len(args) < 3:
            return 'Usage: /pr <owner/repo> <branch> <title>'
        repo_arg, head_branch, title = args
        if "/" not in repo_arg:
            return "Repo must be in 'owner/repo' format"
        if not github_token:
            return "GITHUB_TOKEN is not set on the server running this bot."
        owner, repo = repo_arg.split("/", 1)
        base = pr_module.get_default_branch(owner, repo, github_token)
        body = (
            "Opened automatically by VERO.\n\n"
            "This PR was NOT merged automatically - review the diff and "
            "merge manually when ready."
        )
        url = pr_module.open_pr(owner, repo, head_branch, base, title, body, github_token)
        return f"Pull request opened: {url}\nNothing merged - review and merge manually."

    return None  # not a recognized command - caller falls back to plain chat


def main() -> None:
    token = os.environ.get("TELEGRAM_BOT_TOKEN")
    if not token:
        raise SystemExit("TELEGRAM_BOT_TOKEN is not set.")
    groq_key = os.environ.get("GROQ_API_KEY")
    if not groq_key:
        raise SystemExit("GROQ_API_KEY is not set.")

    allowed_user = os.environ.get("ALLOWED_TELEGRAM_USER_ID")
    if not allowed_user:
        print(
            "[bot] WARNING: ALLOWED_TELEGRAM_USER_ID is not set - anyone who "
            "finds this bot on Telegram can use it and trigger GitHub "
            "actions with your token. Set it to lock the bot to yourself.",
            file=sys.stderr,
        )

    print("[bot] VERO Telegram bot starting. Just message it normally to begin.")
    offset = None

    while True:
        try:
            params = {"timeout": POLL_TIMEOUT_SECONDS}
            if offset is not None:
                params["offset"] = offset
            result = tg_call(token, "getUpdates", params)
        except Exception as e:
            print(f"[bot] poll error: {e}", file=sys.stderr)
            time.sleep(5)
            continue

        for update in result.get("result", []):
            offset = update["update_id"] + 1
            message = update.get("message")
            if not message or "text" not in message:
                continue

            chat_id = message["chat"]["id"]
            user_id = str(message["from"]["id"])
            text = message["text"]

            if allowed_user and user_id != allowed_user:
                send_message(token, chat_id, "Not authorized.")
                continue

            try:
                if text.startswith("/"):
                    reply = handle_command(text)
                    if reply is None:
                        reply = f"Unknown command. Send /help to see available commands."
                else:
                    reply = reply_as_chat(chat_id, text, groq_key)
            except SystemExit as e:
                reply = f"Error: {e}"
            except Exception:
                reply = f"Unexpected error:\n{traceback.format_exc()[-1500:]}"

            send_message(token, chat_id, reply)


if __name__ == "__main__":
    main()
