# Fun fact: Linked lists can be used to implement stacks and queues efficiently.
# VERO Coding AI

An API-based coding assistant built incrementally. No local model, no GPU, no training.

## What works right now

**Phase 1 - `vero.py`**: takes a natural-language task, sends it to a free
Groq-hosted model, and prints back a plan + code.

**Phase 2 - `repo_reader.py`**: reads a real GitHub repository's file tree
and contents (public repos work with no token; private repos need a
`GITHUB_TOKEN`), and can hand that context to VERO so it can answer
questions about an actual project instead of toy examples.

**Phase 3 - `editor.py` + `pr.py`**: VERO can now propose an edit to one
file, push it to a new branch (never to main/master directly), and open a
pull request for a human to review. Nothing is ever merged automatically.

## Setup

1. Get a free Groq API key at https://console.groq.com (no credit card needed).
2. Get a GitHub personal access token at https://github.com/settings/tokens
   (classic token, `repo` scope - needed to push branches and open PRs,
   even on repos you own).
3. Set them as environment variables (never commit them to this repo):

```bash
export GROQ_API_KEY="gsk_..."
export GITHUB_TOKEN="ghp_..."
```

Or, if running this via GitHub Actions later, add them as repository secrets:
Settings -> Secrets and variables -> Actions -> New repository secret.

## Run

**Phase 1** - plan + code for a task:
```bash
python3 vero.py "write a function that checks if a string is a palindrome"
```

**Phase 2** - read a repo's structure, optionally ask a question about it:
```bash
python3 repo_reader.py owner/repo
python3 repo_reader.py owner/repo "what does this project do?"
```

**Phase 3** - propose an edit to one file, pushed to a new branch:
```bash
python3 editor.py owner/repo path/to/file.py "add input validation"
```
This prints the branch name it created. Then open a PR for it:
```bash
python3 pr.py owner/repo vero/add-input-validation "Add input validation"
```
Review the diff on GitHub and merge manually when you're happy with it.

## Roadmap (do not skip ahead)

- [x] Phase 1: natural-language task -> plan + code
- [x] Phase 2: read a GitHub repo, understand its structure
- [x] Phase 3: edit files on a branch + open a pull request (human merges)
- [ ] Phase 4: run tests, read failures, retry
- [ ] Phase 5: fully automated branch -> test -> fix -> PR loop
- [ ] Phase 6: project memory + fallback model on repeated failure

Each phase must work before starting the next one. No local model, no
fine-tuning, no training until all of this is solid and we've confirmed we
actually need it.

## Security notes

- VERO never merges to main or deletes a repo on its own. It can open pull
  requests; a human merges them.
- VERO never force-pushes and never touches a branch other than the new
  `vero/...` branch it just created.
- Never put API keys or secrets directly in code or commit history. Use
  environment variables or GitHub Actions secrets.
- If a key is ever pasted in plain text anywhere (chat, issue, commit),
  treat it as compromised and revoke/rotate it immediately.