# Python baseline parity worksheet for Pine v6

Reference PR 11 (4ecaa10a), default ResearchConfig, account.run and
backtest._steps. This is a specification for an independent native TradingView
comparison. No TradingView input to Python, alerts, scraping, webhooks,
broker accounts or orders. Keep the chart and its results inside TradingView.
See [strategy emulator](https://www.tradingview.com/pine-script-docs/concepts/strategies/)
and [confirmed data](https://www.tradingview.com/pine-script-docs/concepts/repainting/).

## Match the inputs first

Use ordinary 1-minute candles with the full electronic session. Record the
symbol, roll and adjustment options, timezone, date span, session settings,
chart type and emulator settings privately. MNQ1! is a continuous chart.
It cannot establish price or contract parity with dated Python execution or
even the provider-specific adjusted November history. Never use a partial
first day to seed indicators. Compare signal counts before considering fills.

The regular Python calendar uses America/Chicago. Open at 17:00 Sunday
through Thursday, next-day 16:00 exclusive close, 16:00–17:00 maintenance.
Exchange trade date is the next local date after the opening date. Reset
indicator state and daily risk at every open. Carry balance and account
peak across days, never positions. Account history requires 1380 contiguous
minutes per normal session and consecutive trading weekdays in one dated
contract. No automatic holiday or rollover resolution. Require independent
review of closures, expiry and calendar. Expiry month itself, expired,
continuous and more than three months ahead are blocked. Reject stale or
missing candles, duplicates, off-grid prices, invalid OHLC, nonpositive
volume, volume above 1000000, a true range over 1% of prior close (use
first open initially), and flat sessions. If chart history is truncated or
inconsistent, label it ineligible. A full-session retrospective quality screen
is selection, never an implementable advance warning.

## Closed-bar decision at zero-based index i

* Seed each close EMA with the simple average of its first N closes
  (9 and 21). Next value = old + 2/(N+1) times (close minus old).
  Do not assume a platform EMA starts this way.
* Starting on candle two, split close changes into positive gains and
  absolute losses. Seed both averages with 14 changes then smooth with
  alpha 1/14. RSI = 100 times avgGain/(avgGain+avgLoss). Undefined for
  zero denominator. True range = max(high, prior close) minus min(low,
  prior close). Start with candle two and seed ATR with 14 true ranges,
  then use the same Wilder smoothing.
* Session VWAP = running sum of ((high+low+close)/3) times volume
  divided by running volume, including this completed candle.
* Support = lowest low and resistance = highest high of the 20 bars
  strictly before i. First eligible decision is i=20.
* Long when EMA9 > EMA21, RSI >=55 and close > both VWAP and resistance.
  Short when EMA9 < EMA21, RSI <=45 and close < both VWAP and support.
  Require positive ATR and defined RSI. No cross event required. No volume
  signal, intraday time filter, take-profit or reversal exit in this baseline.
* Evaluate after managing that minute's position. Require no open or pending
  position and fewer than three closed trades. No external confirmation
  enabled. A veto-only verifier exists separately. A close after an exit
  can schedule a new entry. Bars advance indicators even while invested.

## Timing, size and costs

Decision i schedules the OPEN of i+2 normal, i+3 stress. Skip if due at
or beyond the final bar index. In the native emulator, model the extra
delay explicitly before submitting an emulated next-open market order.
Do not use fills on close, tick recalculation or future bars. Example using
New York bar-open labels: 10:00 decision candle ends at 10:01, normal
observation opens 10:02, stressed 10:03. Do not recalculate distance at fill.

Quarter-point tick. Tick value MNQ $0.50, NQ $5. Stop distance D in ticks
= max(4, ceil(ATR at decision times 6)). Long stop = opening ticks minus D,
short plus D. Default commission $2.50 per side. Per-side friction in ticks
= ceil(1 times m/2) + 1 times m, where m is 1 normal or 2 stress. Round
trip C = twice (commission + tick value times friction). MNQ costs $7/$8
normal/stress and NQ $30/$40. Python deducts cash from unshifted reference
prices. Do not also shift fills or double count spread. An emulated flat
cash fee per contract per side can approximate this part only.

Initial balance $10000. Account high-water mark starts there. Daily limit
$100 less $25 buffer. Drawdown limit $200 less $50 buffer. In integer cents,
with X realized equity before entry, H account peak, O day opening equity,
budget = min(5000,15000-(H-X)-1,7500+X-O-1,X-1).
Reserve per contract = 2 times D times tick cents + stressed round trip
cents. Size = min(1, floor(budget/reserve), floor(previous minute volume
times 50 divided by 10000 normal or 20000 stress)). Reject zero size,
nonpositive possible long stop, or projected drawdown touching the ceiling.
Rejected entries expire. Prior volume gives a 200/400 minimum per contract.
Share capacity across same-minute entry and exit. Completed-minute volume
can invalidate participation afterward, never resize favorably. Insufficient
exit capacity invalidates the run. Single-window replay without account
carry omits the daily and account-equity sizing terms and retrospective
participation bound, while retaining the raw volume and session risk checks.

## Exit order

Net liquidation equity includes full round-trip costs. First test gap through
stop, opening drawdown, scheduled last-minute open and daily loss. Exit at
that open if triggered. Otherwise model favorable extreme first for the
peak, then adverse extreme for risk. Normal touched stop marks at trigger,
stress marks at adverse extreme. Check loss from opening equity and drawdown
from peak at that mark. At or over either limit force exit and halt the
session. Account halt ends the series. Daily-only halt permits next session.
Otherwise retain protection until stop or final bar open (16:59 New York
on regular days). No Lucid approval. A native emulator can handle gaps,
intrabar ordering, margin and closing fills differently. Mark divergent
or unresolved cases explicitly. Never infer fills from OHLC alone.

## Keep the event study separate

The /lab study measures signed change from i+2 open to i+11 close,
per-rule windows with no overlapping observation minutes. No three-trade
cap, capital sizing or executable trade returns. The minimum one-point or
1.5 ATR barrier and 2R target classify touches only. Ties remain ambiguous
and count adverse for risk. For higher timeframes aggregate inside the
native chart, starting at session open. Hold the most recently completed
5m and 15m EMA directions. First possible paired context is close of minute
315. No forward-looking security calls. If comparing native higher-frame
requests, check the exact boundary bar since a prior-frame offset can lag.
Keep the independent workflow local to Pine. No chart export needed.
