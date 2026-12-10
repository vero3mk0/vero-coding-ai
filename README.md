# VERO Coding AI

An API-based coding assistant built incrementally. No local model, no GPU, no training.

## What works right now

**Phase 1 - `vero.py`**: takes a natural-language task, sends it to a free
Groq-hosted model, and prints back a plan + code.

**Phase 2 - `repo_reader.py`**: reads a real GitHub repository's file tree
and contents (public repos work with no token; private repos need a
`GITHUB_TOKEN`), and can hand that context to VERO so it can answer
questions about an actual project instead of toy examples.

Still no file editing, no GitHub write actions, no autonomy - this is
read-only. Phase 3 adds editing.

## Setup

1. Get a free Groq API key at https://console.groq.com (no credit card needed).
2. (Optional, for private repos or higher rate limits) Get a GitHub personal
   access token at https://github.com/settings/tokens.
3. Set them as environment variables (never commit them to this repo):

```bash
export GROQ_API_KEY="gsk_..."
export GITHUB_TOKEN="ghp_..."   # optional
```

Or, if running this via GitHub Actions later, add them as repository secrets:
Settings -> Secrets and variables -> Actions -> New repository secret.

## Run

Phase 1 - plan + code for a task:
```bash
python3 vero.py "write a function that checks if a string is a palindrome"
```

Phase 2 - read a repo's structure only:
```bash
python3 repo_reader.py owner/repo
```

Phase 2 - read a repo AND ask VERO a question about it:
```bash
python3 repo_reader.py owner/repo "what does this project do, and what would you change first?"
```

## Roadmap (do not skip ahead)

- [x] Phase 1: natural-language task -> plan + code
- [x] Phase 2: read a GitHub repo, understand its structure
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
