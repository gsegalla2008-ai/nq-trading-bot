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
| /risk | Operational count caps and separate offline USD budgets |
| /paper synthetic | In-memory software rehearsal with a virtual clock |
| /criteria | Versioned research thresholds, never a trading authorization |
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

## MarketParquet adjusted historical research only

For one authorized private user. Review [the licensing notes](docs/data.md)
and [source terms](https://marketparquet.com/terms) before evaluation.
Leave the original April 6–10, 2026 ZIP at
`~/Downloads/futures_intraday_sample.zip`. Stop the existing bot and close
SQLite clients. From a separate trusted copy of this release run
`python3.12 -I migrate.command && bash "$HOME/Downloads/nq-trading-bot-main/start.command"`.
Startup installs PyArrow. No new keys or settings required. Confirm paused
with /status. Send /quality parquet then /backtest parquet MNQ or
/backtest parquet NQ. Omit the symbol to inspect both. The existing
/quality synthetic and /backtest synthetic remain separate.

These commands read five fingerprinted Snappy Parquet files directly from
the ZIP on demand. No downloads, extraction, persistent cache, raw Telegram
rows or integration with quotes, signals, execution or account performance.
A revised sample needs separate review. Expected fields in order are
timestamp (naive microseconds), symbol and asset_type (UTF-8), then open,
high, low, close and volume (float64, volume must represent positive whole units).
Only Futures NQ and MNQ are evaluated. Interpret Eastern minute opens in UTC
and reconstruct 18:00–16:59 Eastern sessions across civil dates. This calendar
is specific to these five trade dates. Each requires 1,380 ordered unique
minutes. Session checks include ranges, prices, volume and movement limits.
April 6 lacks the Sunday open. April 8 exceeds the default movement limit.
An exclusion does not establish a vendor error.

Ratio-adjusted continuous history has no verified contract identity or
point-in-time adjustment vintage. Preserve float prices without tick rounding.
Reset indicators, risk and exposure each session. No roll stitching.
A decision uses closed prefixes only. Entry references the open after the
configured waiting bars. Prior volume limits size. Current volume can only
invalidate the experiment. Insufficient exit capacity invalidates the run.
A stop uses ATR with a minimum distance. Adverse opening gaps use the open.
Stress adds one waiting bar, halves capacity, doubles spread and slippage
and uses the adverse extreme on intrabar stops. Last-minute open is the
scheduled exit. Drawdown assumes favorable then adverse extremes within
a held bar. Risk reserves twice the stop plus stressed costs. Gaps can exceed it.

All MP_ settings use hundredths of a basis point of requested reference
notional. Defaults charge 0.25 bp commission per side, 1 bp round-trip
spread and 0.75 bp slippage per side. Stop floor 2 bp, risk 20 bp,
drawdown 50 bp less 15 bp buffer. These illustrative costs cannot recover
executable fills, real commissions or dollar returns. Normal and stress runs report independently.
A pair requires both scenarios to complete. With default participation limits the inspected
sample yields no accepted pairs. Whole-session exclusions can create
selection bias. Never infer profitability or funded-account eligibility.

### Execution diagnostics

* `/backtest parquet MNQ events 1` lists the first 18 baseline events. Replace
  the page number or symbol as needed. Trade day precedes the ET execution
  timestamp. An event identifies prior versus current minute, required
  volume and whether the threshold was met. Raw market volume stays local.
  Risk and drawdown checks apply even when sufficient capacity exists.
* `/backtest parquet NQ sensitivity` compares the configured cap first, then
  half (rounded down to at least 1 bp) and double (at most 100 bp). Stress
  halves each again. These comparisons never change settings or select a
  winner. A completed zero-trade run supplies no execution evidence.
* From the installed directory, `.venv/bin/python -m tests.test_marketparquet`
  explicitly tests the local ZIP with PyArrow. CI and normal discovery use
  generated fixtures. `.venv/bin/python -m bot.adjusted` prints all events,
  including observed volume for each capacity check. Both commands use
  defaults and leave credentials, databases and pause state untouched.
  Keep terminal output private. Telegram uses configured assumptions.

For one contract, default participation of 50 bp (0.50%) requires 200
contracts traded in the previous minute and 200 in the execution minute.
Stress requires 400. A same-minute entry and exit consume twice the capacity.
The previous minute limits sizing. Current volume can invalidate an attempted
execution only after observation. This is a feasibility proxy with no order
book or queue data. Rejected entries permit later independent decisions.
An unsupported exit immediately halts and invalidates the run. The separate
unfilled scenario measures the worst adverse move from entry over the
rejection minute through the session end, scaled by position fraction plus
stressed costs. It assumes continued exposure, includes potentially
pre-trigger intrabar extremes and provides no bound beyond the close.
Future bars in that calculation cannot influence any decision or rescue
a failed trade. No retry, guaranteed fill or realized return is inferred.

April 6 starts at midnight in the sample. The absent Sunday prefix is
reported separately from internal gaps. The pinned April 7 18:32 ET
announcement minute falls in the April 8 session. Its review annotation
requires complete NQ and MNQ sessions, both exceeding the range threshold,
same-direction close changes within the movement tolerance and elevated
volume versus the preceding 30 minutes on both roots. See the
[contemporaneous reporting](https://apnews.com/article/bcd3342cd0b4e60ebedc1e81db08f465).
Both roots share one vendor. This corroborates volatility without certifying
individual prints. Other unexplained moves remain unverified. All movement
violations and all incomplete sessions remain excluded.

## Phase 5 | Continuous account research

See [the free-source and Mac review](docs/data.md). No additional packages,
subscriptions, tokens, platform integrations or database migrations required.
The existing installer still verifies the release and preserves private state.

Send `/account synthetic` while paused for independent normal and stressed
software checks. Three repeated artificial sessions exercise ledger arithmetic.
These have no statistical value. No history is enabled via Telegram. Results
never touch the simulation database, control state, live feeds or orders.

### Offline interface

A provider supplies an ordered tuple of reviewed, closed, one-minute outright
windows. Use this example inside a trusted local Python caller. The caller
must supply its approved settings and private file specifications. No real
history ships with the bot.

```python
import time
from bot.account import Limits, load_reviewed, run

# files is a tuple of ReviewedFile records, cfg is settings.research.
windows = load_reviewed(files)
cutoff = int(time.time())
for stress in (False, True):
    result = run(windows, cfg, cutoff, Limits(), stress=stress)
    print(result.kind, result.stress, result.stats)
```

Each ReviewedFile takes a local path, SHA-256 hex digest pinned before the
run, dated contract, exclusive session end as UTC epoch seconds, provider
name, and three explicit attestations (license_reviewed, calendar_reviewed,
unadjusted_outright). These require external review. A hash binds bytes,
it cannot establish a license or detect falsely labeled adjustments.
Use canonical CSV headers `ts_event,symbol,open,high,low,close,volume` and
offset-aware minute opens. No extra fields. Keep files under ignored
market-data/. Never relabel synthetic, adjusted, live or delayed sources.
The current engine accepts consecutive regular weekdays within one verified
contract, excludes expiry month and requires 1,380 historical minutes each.
Missing days, holidays requiring special schedules, short sessions and rolls
block the run. Do not remove difficult sessions to manufacture continuity.

### Accounting assumptions

All settings use integer USD cents unless labeled otherwise. Illustrative
Limits defaults are $10,000 initial equity and $100 session loss allowance
less $25 buffer. These are unrelated to any funded program. Pass a different
Limits object for reviewed experiments. Existing ResearchConfig governs
contract caps, entry count, costs, participation, stop, latency and buffered
cumulative drawdown. Position size is capped by previous volume, risk budget,
cash, daily headroom and remaining account drawdown using stressed costs and
double stop distance. A completed minute can invalidate capacity, never choose
a fill. Stops, adverse gaps, conservative intrabar ordering, insufficient exits
and stress assumptions follow the existing outright engine. No margin model,
order book, guaranteed fills or broker-specific cost calibration.

Indicators and daily allowance restart at the next session. Flatten at the
final minute open. Carry closing cash and intraday liquidation high-water
marks across sessions. A daily loss breach stops that session. A cumulative
breach ends the ledger even across dates. Gaps can exceed either allowance.
Each Day stores the session replay, opening/closing balances and account peak.
The maximum drawdown includes open exposure. Net trade results deduct costs
once. Win rate includes flats in the denominator. Profit factor is total wins
over absolute losses. Expectancy is mean net cents per trade. Realized
risk-to-reward is average absolute loss divided by average win. Undefined
ratios return None. Net divided by maximum drawdown is descriptive only.
Walk-forward validation, out-of-sample results and Monte Carlo remain future work.

## Offline validation and readiness

* `/readiness` lists unresolved evidence requirements. It cannot authorize orders.
* `/stress synthetic` runs normal, stress, thin volume, doubled commissions
  and additional slippage scenarios on the existing software fixture.
  The last three retain stress latency and participation controls.
* `.venv/bin/python -B -m tests.test_validation` exercises chronological
  splits and two 10,000-path software checks with deliberately repeated
  synthetic fixtures and artificial gap tests. Never use these outputs for
  financial inference. There is no trained or optimized model.
* `.venv/bin/python -B -m bot.sample_audit` checks the optional pinned
  November pack in Downloads. See [sample rights](docs/data.md).
  The command does not download data, run vendor code or write any files.

### Chronological protocol

For licensed complete outright windows accepted by bot.account, use
`bot.validation.evaluate(windows, cfg, now, plan, limits)` locally. Set
`Plan(train, forward, holdout, embargo)` in sessions before evaluating.
It requires at least two full forward folds, an embargo of at least one
session before each forward block and a separate gap before the holdout.
Each window starts with a fresh research account and runs a fixed rule set.
Training periods are baselines only. No fitting occurs. Forward periods
do not overlap. Never concatenate their independent balance curves.

Record the source review, commit, predeclared criteria, plan, returned
input/settings digest and all trial outcomes privately, including failures.
The first call hashes the holdout without scoring it. Only after freezing
the research decision call evaluate with the original digest as `frozen=`.
The second call evaluates the holdout alone. The hash detects changed
inputs and settings. It cannot enforce single use, prove preregistration
or authenticate the source. Never optimize after viewing holdout results
and then describe that period as untouched.

### Resampling assumptions

`bot.validation.bootstrap(windows, cfg, now, limits, seed=42, block=5,
paths=10000, stress=True)` samples contiguous blocks of whole flat-to-flat
sessions with replacement. It replays account sizing and halts along each
new path, retaining intraday order, costs and stop mechanics. An invalid
replay aborts the experiment. No paths are dropped to improve results.
Outputs include the lower median net cents, nearest-rank 95th and 99th
percentile drawdowns, counts of paths hitting daily or cumulative halts,
seed, horizon and scenario. These are sample-dependent diagnostics.

Minimum historical screening gates are 30 sessions, five block lengths,
100 completed trades and 10,000 paths. These are engineering floors, never
a statistical sufficiency claim. The single-contract calendar restrictions
still apply. Test multiple block lengths and market regimes independently.
No regime generation, liquidity calibration, risk-of-ruin guarantee or
live readiness is implied. Synthetic checks bypass history-size floors
only and retain explicit synthetic labels.

### Lucid compatibility is blocked

The optional bot.compatibility.review function flags possible issues for
one **illustrative reference only**, LucidFlex $25K evaluation. No product
has been selected or purchased. See [review notes](docs/data.md).
This is a retrospective screen, never a pass or an order control.
The generic account replay's scheduled final-minute open is later than
the reference cutoff. Do not treat it as a compliant evaluation.

## Phase 6 | Isolated rehearsal only

The installed SQLite control row governs the legacy simulator. Its trades
contain root, side, quantity and ticks. They lack dated identity, historical
equity marks, protective stops and actual fees. Gross contract-ticks cannot
establish net USD drawdown. Operational limits count open quantity and UTC
entries only. The offline ledger uses a session clock, tracks net liquidation
equity and has its own dollar limits. Never transfer its balance, apparent
headroom or loss controls to the operational ledger. No database changes,
automatic resume, new threads, feeds or broker adapters are introduced.

Use /risk while paused. The second section reports the configured offline
entry budget, cumulative ceiling and illustrative daily limit after buffers.
These amounts are separate from SQLite. /paper synthetic consumes only the
existing one-session fixture. Its virtual clock steps through the shared
replay engine with stop checks, adverse gaps, participation limits, position
sizing and monetary halts. Each scenario starts fresh. Duplicate, missing or
misordered clock events invalidate a run. Shutdown preserves the last receipt
and makes no liquidation claim. The immutable receipts are in memory for
this exercise only. /resume cannot turn this into a forward feed.

Read [the evidence protocol](docs/evidence.md) and [provider review](docs/sources.md).
No real-time paper operation is available. Before adding it, require a
licensed stream, verified exchange clock and flat deadline, persistent
isolated journal, atomic event identities, restart reconciliation, marked
equity including costs, protective exits, independent kill latch and tested
disconnect handling. Never derive new risk capacity from the old database.

## Phase 6B offline checks
See [private diagnostics](docs/phase6b.md). Use /quality mnq10 for
single-user adjusted timing diagnostics and /lucid for blocked readiness.
The optional synthetic SQLite journal is CLI-only. No operational migration
of accounting, broker, signal delivery or forward feed is enabled.

## Phase 6C
See [frozen hypotheses, negative results and limitations](docs/experiments.md).
Use /lab for the private adjusted MNQ comparison and /defense for a default
synthetic two-loss rehearsal. Neither can enter a trade. For a separate new
local synthetic journal use python -m bot.series rehearsal.sqlite3 then
python -m bot.series rehearsal.sqlite3 --verify. Add --stress to both
commands with a new filename to exercise stress. A halt is expected.
