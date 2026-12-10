#!/usr/bin/env python3
"""
VERO - Minimal coding orchestrator.
Reads a natural-language task, calls a free Groq-hosted model, and returns
a plan + code. This is the Phase 1 skeleton: no file editing, no GitHub
write actions yet - just prove the request -> plan -> code loop works.

Usage:
    export GROQ_API_KEY="gsk_..."
    python3 vero.py "write a function that reverses a linked list in python"
"""

import os
import sys
import json
import urllib.request
import urllib.error

GROQ_API_URL = "https://api.groq.com/openai/v1/chat/completions"
# Smaller, widely-available-on-free-tier model. If your account has access
# to a bigger one (check https://console.groq.com/docs/models), swap this.
MODEL = "llama-3.1-8b-instant"

SYSTEM_PROMPT = (
    "You are VERO, a careful coding assistant. For every task, respond in "
    "two clearly labeled sections:\n"
    "PLAN: a short numbered plan (max 5 steps).\n"
    "CODE: a single complete, runnable code block that implements the plan.\n"
    "Do not skip either section. Do not add unrelated commentary."
)


def call_groq(task: str, api_key: str) -> str:
    payload = {
        "model": MODEL,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": task},
        ],
        "temperature": 0.2,
    }
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        GROQ_API_URL,
        data=data,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            # Cloudflare (which fronts api.groq.com) can reject requests
            # that look like a bare script - a browser-like UA avoids the
            # generic "error code: 1010" block some networks trigger.
            "User-Agent": (
                "Mozilla/5.0 (Linux; Android 10) VERO-CodingAssistant/0.1"
            ),
            "Accept": "application/json",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            body = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        err_body = e.read().decode("utf-8", errors="replace")
        if e.code == 403 and "1010" in err_body:
            raise SystemExit(
                "Groq API error 403 (Cloudflare code 1010): the request was "
                "blocked before reaching Groq, usually due to the network's "
                "IP reputation (common on some mobile carriers/VPNs in "
                "certain regions), not your API key. Try: a different "
                "network (e.g. Wi-Fi vs mobile data), a reputable VPN "
                "endpoint (US/EU), or running this from a cloud host "
                "(GitHub Actions, Oracle Cloud free tier) instead of "
                "directly from the phone's carrier network."
            )
        if e.code == 404 and "model_not_found" in err_body:
            raise SystemExit(
                f"Groq API error 404: model '{MODEL}' is not available on "
                "this account. Check which models your account can use at "
                "https://console.groq.com/docs/models (log in and check the "
                "Playground's model dropdown, which only lists models you "
                "actually have access to), then edit MODEL in vero.py."
            )
        raise SystemExit(f"Groq API error {e.code}: {err_body}")
    except urllib.error.URLError as e:
        raise SystemExit(f"Network error reaching Groq: {e.reason}")

    try:
        return body["choices"][0]["message"]["content"]
    except (KeyError, IndexError):
        raise SystemExit(f"Unexpected Groq response shape: {body}")


def main() -> None:
    api_key = os.environ.get("GROQ_API_KEY")
    if not api_key:
        raise SystemExit(
            "GROQ_API_KEY is not set. Get a free key at console.groq.com "
            "and run: export GROQ_API_KEY=gsk_..."
        )

    if len(sys.argv) < 2:
        raise SystemExit('Usage: python3 vero.py "<task description>"')

    task = " ".join(sys.argv[1:])
    print(f"[VERO] task: {task}\n")
    result = call_groq(task, api_key)
    print(result)


if __name__ == "__main__":
    main()
