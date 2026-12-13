# nq-trading-bot

Read the [mandatory risk policy](RISK_POLICY.md) and [contributor instructions](AGENTS.md). Targets for future development are distinct from current capabilities.

Simulation-only NQ/MNQ infrastructure. Starts paused on every launch unless emergency shutdown is latched. There is no live
order API, broker, Lucid Trading connection, bundled price feed or live strategy. Resuming
allows the Python simulator to accept inputs. It does not generate trades.
No paid data or cloud service is required. Telegram polling needs internet
and runs only while this process and Mac are awake.

## Phase 3 — offline intraday research

See [research controls and assumptions](docs/research.md). Try /strategy,
then /quality synthetic and /backtest synthetic. These explicit test runs
do not need a data subscription. Historical runs require a reviewed local
minute file. No daily FinzData input, account changes or executable signals.

## Phase 2B — optional personal daily history

For HTTP 401 or connectivity issues, see [local authentication checks](docs/data.md#diagnose-finzdata-authentication-on-macos).

For the existing ZIP installation, stop the bot with Ctrl-C and close database
tools. Get your own free key at [FinzData](https://api.finzdata.com/). Review
[license limits and availability](docs/data.md#phase-2b--finzdata-daily-history).
Run **setup.command** from a separate trusted new release. It runs the verified
migration below, prompts privately for the key and starts the installed bot.
On subsequent key changes run setup.command from the installed folder.
The key is saved separately in .env.finz with owner-only permissions. Do not
paste keys in chat, in shell commands or into Git. Return skips key changes.
Existing FINZDATA_API_KEY in the environment or .env takes priority.
Exactly one Telegram ID is required for daily research. Normal restarts use
start.command. Check /data for the first successful import.

For a new installation or a Git checkout use start.command as documented below,
set FINZDATA_API_KEY privately in .env and restart. Without a key, daily retrieval
stays disabled. setup.command targets only the existing ZIP installation.

## macOS quick start

Install Python 3.11+ and open Terminal in this checkout. Run:

    ./start.command

If python3 is too old, use PYTHON=python3.12 ./start.command with an installed
interpreter. The script creates .venv, installs dependencies and copies
.env.example to .env on first setup. Edit .env locally in a plain text editor.
Use a dedicated bot token obtained from Telegram's @BotFather and set
TELEGRAM_USER_IDS to comma-separated positive numeric user IDs you have verified.
Use user IDs, never usernames. Keep the token private. Never commit .env or
paste it in chat. Exported variables override .env. Restart after changes.

Run ./start.command again, then send /status privately to the bot.
Use one process per token and database. Pending Telegram messages are dropped
on startup, so repeat any commands sent while offline. Ctrl-C stops polling
without changing the persisted state. At startup, any running state resets to paused.
Read-only research does not require /resume. Logs go to the terminal.

## Controls

Only allowlisted senders in private chats can use commands. All have equal
control. Other messages are ignored.

| Command | Result |
| --- | --- |
| /start, /help | List controls without changing state |
| /status | Show stored state and simulation mode |
| /signals | Report disabled strategy |
| /strategy | Describe offline rules and monetary limits |
| /quality | Validate the approved replay window and show indicator context |
| /backtest | Compare base and stressed one-session simulations |
| /data | Provider, historical coverage, contract changes, fetch time and staleness |
| /market | Configured contract, source type, cache and freshness |
| /price | Last completed one-minute close and time |
| /indicators | EMA 9/21, RSI 14, ATR 14 and approximate session VWAP |
| /session | Regular Chicago schedule estimate, including DST |
| /positions | Show up to 50 open simulated positions |
| /performance | Show gross closed contract-ticks per symbol, excluding fees and slippage |
| /risk | Show shared usage and limits |
| /pause | Block new entries while allowing simulated closes |
| /resume | Enable simulation entries unless shutdown is latched |
| /shutdown | Persist emergency stop, block entries and closes, stop polling |

Shutdown preserves positions. If Telegram is unavailable, stop the local
process with Ctrl-C. Verify the shutdown state before assuming a remote command
succeeded. After emergency shutdown, run the following locally:

    ./start.command --reset-shutdown
    ./start.command

Reset returns to paused. Only /resume enables entries. Keep simulation.sqlite3
and its journals private and intact. Removing the database loses all history,
limits usage and the shutdown latch.

## Phase 2 market data and updates

See [data sources, costs, permissions and setup](docs/data.md). The optional
read-only CSV/HTTPS poller is off by default. /pause controls simulation entries
only. /shutdown also stops the poller. No indicator is connected to execution.

### Existing ZIP installation on macOS

1. Stop the bot with Ctrl-C in its Terminal and close any SQLite tools.
   Leave the existing folder at ~/Downloads/nq-trading-bot-main. Keep it
   stopped until migration finishes.
2. Use a separate trusted release folder from this private repository. Do
   not unzip over the old folder. Run migrate.command in the new folder
   (or run /usr/bin/python3 -I migrate.command there). No GitHub token,
   Git checkout, network fetch or administrator permission is required for
   this step. If macOS blocks execution, verify the release origin first.
3. After success, open start.command in the original Downloads location.
   Check /status and /market. The updater does not start the bot.

Repeat with each reviewed ZIP release. This is a ZIP-to-ZIP migration.
The installer verifies the release file digest pinned in the trusted launcher,
checks for a running Python process in the installation directory, stages a
new private folder and verifies the private files before switching. It requires
the existing .env and simulation.sqlite3. It carries forward .env.finz if present and root SQLite files
(.db, .sqlite, .sqlite3 and sidecars), .venv and market-data/. Other custom
files and code changes stay in the original backup. Keep data exports in
market-data/ or outside the installation. The existing .env remains unchanged.

The printed nq-private-backup-* directory in Downloads is owner-only and
contains **credentials**. Keep it private. To roll back, stop the bot, move
the updated folder aside and move the backup's nq-trading-bot-main back
to its original location. Restoring an older database also restores its
pause state and history. Review these before restarting.

For Git clones, use ./update.command on clean main with the official HTTPS
origin. It checks paths and fast-forwards only. Both update methods leave
startup and installing dependencies to ./start.command.

## Development

- bot/config.py reads credentials and rejects any TRADING_MODE except simulation.
- bot/telegram_ui.py handles authorization, commands and polling callbacks.
- bot/providers.py validates snapshots. bot/market.py manages polling and
  market.sqlite3. bot/sessions.py and bot/indicators.py provide calculations.
  bot/strategy.py keeps signals unavailable.
- bot/execution.py provides Simulator.enter(symbol, side, quantity, tick) and
  close(trade_id, tick). Callers must supply actual integer tick indices, not
  decimal prices. Each entry creates a separate position. Closes are full only.
  No Telegram command submits fills. Synthetic research is separate from this ledger.
- bot/risk.py caps total gross open contracts across both symbols
  (MAX_OPEN_CONTRACTS, default 1) and successful entries per UTC calendar day
  (MAX_DAILY_ENTRIES, default 3). These are engineering defaults. The persistent ledger
  is separate from the research engine’s monetary risk model.
- bot/database.py serializes state checks, limit checks and writes in SQLite.

Run offline tests after installation:

    .venv/bin/python -m unittest -v
    bash -n start.command

Install requirements for the complete suite. No real token is needed.
Before considering Lucid Trading, independently verify API access, automation
permission, market data rights, account-specific risk rules and session boundaries.
