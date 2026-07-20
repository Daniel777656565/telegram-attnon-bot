# AGENTS.md

## Cursor Cloud specific instructions

### What this is
`boti/` is a single-file Python Telegram bot (`boti/bot.py`, using `pyTelegramBotAPI`/`telebot`). It takes crop orders in a private chat, posts them to a hardcoded Telegram group, and tracks per-week stats in a local SQLite file (`stats.db`, auto-created on startup). There is no web server, no external DB, and no build step. `boti/Procfile` runs it as a worker: `python bot.py`.

### Environment
Dependencies are installed into a virtualenv at `/workspace/.venv` by the update script. Use `/workspace/.venv/bin/python` to run anything. The base image's `python3 -m venv` needs the system package `python3-venv` (already installed in the VM snapshot); if venv creation ever fails on a fresh VM, run `sudo apt-get install -y python3-venv`.

### Running the bot
- Requires the `BOT_TOKEN` env var (a real token from Telegram's @BotFather). Without it the process raises `RuntimeError` immediately and exits. There is no local Telegram mock, so full end-to-end interaction requires a valid token plus outbound access to `api.telegram.org`.
- Run: `cd boti && BOT_TOKEN=<token> ../.venv/bin/python bot.py`. On start it prints `BOT STARTED`, creates `stats.db` in the current working directory, schedules a weekly-summary timer, and long-polls.
- Gotcha: `stats.db` is created relative to the process's working directory, so always start the bot from inside `boti/` (or the same dir each time) so it reuses the same database.
- Gotcha: a fake/invalid token still lets the process start and reach polling, then fails with `401 Unauthorized` from Telegram — useful for verifying startup/network without a real token.
- The bot posts finished orders and weekly top-10 summaries to a hardcoded `GROUP_ID` in `bot.py`; those calls only succeed if the bot account is a member of that group.

### Lint / test / build
There is no configured linter, test suite, or build. Compile-check with `.venv/bin/python -m py_compile boti/bot.py`. The core order-tracking logic lives in the SQLite helper functions (`init_db`, `add_weekly_stat`, `get_top_week`, `get_all_week`, `get_me_week`) and can be exercised directly by importing `bot` (set any well-formed `BOT_TOKEN` like `123456:abc` so the module-level token check passes).
