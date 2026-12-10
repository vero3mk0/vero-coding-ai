# VERO Coding AI

An API-based coding assistant built incrementally. No local model, no GPU, no training.

## Talk to VERO from a phone app (Telegram), not Termux

The easiest way to use VERO day-to-day is the Telegram bot (`telegram_bot.py`).
Once it's deployed (see below), you just message it like any other chat -
no terminal commands needed on your phone.

### Bot setup

1. Create a bot via **@BotFather** on Telegram (`/newbot`), get its token.
2. Get your own numeric Telegram user ID by messaging **@userinfobot**.
3. Get a free Groq API key: https://console.groq.com
4. Get a GitHub personal access token (classic, `repo` scope): https://github.com/settings/tokens

### Run it 24/7 without your phone (recommended)

Deploy to Render's free tier so the bot keeps running even when your phone
is off:

1. Push this repo to GitHub (already done if you're reading this here).
2. Go to https://render.com, sign up free, "New +" -> "Background Worker".
3. Connect this repo - Render auto-detects `render.yaml`.
4. In Render's dashboard, add these environment variables (never commit them):
   - `TELEGRAM_BOT_TOKEN`
   - `GROQ_API_KEY`
   - `GITHUB_TOKEN`
   - `ALLOWED_TELEGRAM_USER_ID` (locks the bot to only you)
5. Deploy. Open Telegram, message your bot, send `/help`.

Check Render's current free-tier terms on their pricing page before
relying on this long-term - free tiers change.

### Or run it from Termux for now (quick test)

```bash
export TELEGRAM_BOT_TOKEN="123456:ABC..."
export GROQ_API_KEY="gsk_..."
export GITHUB_TOKEN="ghp_..."
export ALLOWED_TELEGRAM_USER_ID="your-telegram-user-id"
python3 telegram_bot.py
```
This only works while Termux stays open and your phone stays on - fine for
testing, not for a real always-on bot. Deploy to Render (above) for that.

### Bot commands (type these as Telegram messages)

```
/ask <task>                              - plan + code for a task
/read <owner/repo> [question]            - read a GitHub repo
/edit <owner/repo> <path> <instruction>  - propose a file edit on a new branch
/pr <owner/repo> <branch> <title>        - open a PR for review
/help                                     - show commands
```

## What each script does (for reference / direct CLI use)

**Phase 1 - `vero.py`**: natural-language task -> plan + code via Groq.

**Phase 2 - `repo_reader.py`**: reads a real GitHub repo's file tree and contents.

**Phase 3 - `editor.py` + `pr.py`**: proposes a file edit, pushes it to a new
branch (never main directly), and opens a PR for human review. Nothing is
ever merged automatically.

**Telegram interface - `telegram_bot.py`**: wraps all of the above behind
chat commands so you don't need a terminal.

## Roadmap (do not skip ahead)

- [x] Phase 1: natural-language task -> plan + code
- [x] Phase 2: read a GitHub repo, understand its structure
- [x] Phase 3: edit files on a branch + open a pull request (human merges)
- [x] Phone interface: Telegram bot, deployable to a free always-on host
- [ ] Phase 4: run tests, read failures, retry
- [ ] Phase 5: fully automated branch -> test -> fix -> PR loop
- [ ] Phase 6: project memory + fallback model on repeated failure

## Security notes

- VERO never merges to main or deletes a repo on its own. It can open pull
  requests; a human merges them.
- VERO never force-pushes and never touches a branch other than the new
  `vero/...` branch it just created.
- The Telegram bot checks `ALLOWED_TELEGRAM_USER_ID` and ignores everyone
  else - without it, anyone who finds your bot's username could trigger
  GitHub actions using your token.
- Never put API keys, bot tokens, or secrets directly in code or commit
  history. Use environment variables or your host's secret manager.
- If a key or token is ever pasted in plain text anywhere (chat, issue,
  commit), treat it as compromised and revoke/rotate it immediately.
