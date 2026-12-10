# VERO Coding AI

Phase 1 of an API-based coding assistant. No local model, no GPU, no training.

## What this does right now

Takes a natural-language task, sends it to a free Groq-hosted model, and
prints back a plan + code. That's it. No file editing, no GitHub write
actions, no autonomy yet - this is the smallest possible slice that proves
the request -> plan -> code loop actually works end to end.

## Setup

1. Get a free API key at https://console.groq.com (no credit card needed).
2. Set it as an environment variable (never commit it to this repo):

```bash
export GROQ_API_KEY="gsk_..."
```

Or, if running this via GitHub Actions later, add it as a repository secret:
Settings -> Secrets and variables -> Actions -> New repository secret,
name `GROQ_API_KEY`.

## Run

```bash
python3 vero.py "write a function that checks if a string is a palindrome"
```

## Roadmap (do not skip ahead)

- [x] Phase 1: natural-language task -> plan + code (this script)
- [ ] Phase 2: read a GitHub repo, understand its structure
- [ ] Phase 3: edit files in an isolated working copy
- [ ] Phase 4: run tests, read failures, retry
- [ ] Phase 5: create a branch, push changes, open a pull request
- [ ] Phase 6: project memory + fallback model on repeated failure

Each phase must work before starting the next one. No local model, no
fine-tuning, no training until all of this is solid and we've confirmed we
actually need it.

## Security notes

- VERO never merges to main or deletes a repo on its own. It can open pull
  requests; a human merges them.
- Never put API keys or secrets directly in code or commit history. Use
  environment variables or GitHub Actions secrets.
- If a key is ever pasted in plain text anywhere (chat, issue, commit),
  treat it as compromised and revoke/rotate it immediately.
