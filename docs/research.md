# Intraday research sandbox

This engine runs deterministic experiments in memory. It cannot place orders,
read FinzData daily bars, change positions, write performance records or enable
trading. /pause controls simulated account entries. Read-only research remains
available while paused. /shutdown stops polling as before.

## Try it without credentials for a market feed

In a private authorized Telegram conversation use /strategy, /quality synthetic
and /backtest synthetic. The last two select a fixed 60-minute MNQ test pattern
explicitly. It was designed to exercise breakouts, costs and stops. Its values
are invented test inputs with no connection to actual prices on the fixture
date. No synthetic observations are inserted into a market feed or database.
Results and trades carry their input type. Each synthetic numerical report
line is marked SYNTHETIC TEST. Money appears in test cents without a currency
symbol, market date or real performance ratio. Without the word synthetic
there is no fallback. Unconfigured commands explain
why they are blocked. /signals remains disabled.

## What qualifies for historical replay

Only a manually reviewed, immutable, local one-minute CSV of **one** dated NQ
or MNQ outright can qualify. Review the [source requirements](data.md) and
[risk policy](../RISK_POLICY.md). The operator must independently verify rights
for local research and derived Telegram output to every authorized recipient,
CME identity, contract activity, roll status, calendar, price units and provenance.
A hash detects changes but cannot certify any of those facts.

1. Before looking at results choose the contract and UTC cutoff. Prepare exactly
   one regular session from 17:00 Chicago through that cutoff (exclusive). Exclude
   special sessions, holidays, expiry and roll days. Use the existing CSV header
   and timestamp convention. Set MARKET_KIND=historical, MARKET_SOURCE to the
   local path and MARKET_CONTRACT to the explicit expiry code. Use no delay.
2. Set RESEARCH_END_UTC to the predeclared minute boundary in ISO 8601 UTC
   with Z. Set RESEARCH_SHA256 to the lowercase file digest from
   shasum -a 256 on that file. Set RESEARCH_APPROVED=yes only after review.
   Restart. Wait for /market to report a successful snapshot.
3. Run /quality then /backtest. Retain the approved data version privately
   within license terms, plus the code revision, settings, cutoff and results.
   The short run ID fingerprints the parsed data and research settings.

The strict reader validates raw input before duplicate removal, sorting or
cache merging can hide problems. No fallback to old cache. Each minute must
be present in order, closed and on the tick grid with positive volume and
coherent finite OHLC. The final candle must end exactly at the fixed historical
clock. A stale tail or future cutoff blocks replay. Delayed and declared live
inputs remain display-only regardless of age. Wrong identity or quarter blocks
the entire run. The guard accepts only one to three calendar months before
the expiry month. It deliberately omits the entire expiry month and never
stitches rolls. Start a newly reviewed independent run for the next contract.
Strict import rejects conflicting provenance markers and the complete built-in
fixture price sequence even if relabeled. That cannot authenticate arbitrary
third-party data. The operator must still review provenance.
No positions, P&L, indicator state or observations carry across runs.

## Rules and assumptions

Settings use the RESEARCH_ prefix in [.env.example](../.env.example).
These defaults are illustrative research assumptions, unrelated to a provider's
actual commissions or any funded account's rules.

- FAST/SLOW set SMA-seeded EMA periods. RSI and ATR are Wilder periods.
  LEVELS sets the trailing high/low window excluding the decision candle.
  A completed close above resistance and session VWAP with fast EMA above
  slow EMA and RSI at least RSI_THRESHOLD qualifies long. Shorts mirror
  this below support with RSI at most 100 minus the threshold. VWAP_BASIS
  selects volume-weighted hlc3 or close. Both approximate session VWAP.
- Only a fully closed prefix is passed to the rule. No entry before warmup,
  no pyramiding, and no new entry without room for latency and scheduled
  liquidation. LATENCY_BARS waits that many full additional minutes after
  the decision close. Entry uses the next eligible open. The final open is
  reserved for liquidation at a time chosen before replay.
- COMMISSION_CENTS includes fees per contract per side. Each side additionally
  pays half SPREAD_TICKS rounded up to a whole tick and SLIPPAGE_TICKS adverse
  ticks. These are costs separate from reference prints. CME tick values
  are USD 5 for [NQ](https://www.cmegroup.com/markets/equities/nasdaq/e-mini-nasdaq-100/specs)
  and USD 0.50 for [MNQ](https://www.cmegroup.com/markets/equities/nasdaq/micro-e-mini-nasdaq-100/specs).
- PARTICIPATION_BPS caps fills at a fraction of the **previous** closed bar's
  volume. A same-bar stop shares that capacity with its entry. After the bar
  closes, modeled quantity exceeding actual volume invalidates the experiment.
  Current volume never selects entry size. Unfilled entry quantities are canceled,
  zero capacity rejects the
  order, and inadequate exit capacity invalidates the run. Stress doubles
  spread and slippage, adds one full minute of latency, halves capacity and
  uses the adverse bar extreme to bound losses on intrabar stop triggers.
  Opening gaps use the opening reference plus adverse costs in both cases.
  An opening gap or scheduled exit ignores later prices in the same bar. Stress can skip trades and
  therefore need not yield lower aggregate P&L. Neither case models a real
  queue, tick sequence or guaranteed exit.
- Every simulated entry has an immediate stop at the larger of MIN_STOP_TICKS
  and STOP_ATR_PCT percent of decision ATR, rounded outward. Base stop
  reference is the trigger or a worse gap open. The stop may trigger on
  the entry minute. Before entry reserve two stop distances and stressed
  round-trip costs for the filled quantity. Reject exposure above RISK_CENTS
  or reaching the buffered drawdown threshold. CONTRACTS and MAX_ENTRIES
  cannot exceed the existing account caps. Conservative defaults can reject
  every NQ entry. Do not loosen limits to manufacture results.
- DRAWDOWN_CENTS minus BUFFER_CENTS sets a research-only trailing ceiling.
  Equity starts at zero net P&L. Measure drawdown in integer cents against
  the high-water mark including liquidation costs. For ambiguous intrabar paths
  assume the favorable extreme occurred before the adverse move. This is a
  conservative drawdown bound, not a reconstruction of actual trades.
  A position closed at the open cannot benefit from later extrema. A breach halts further entries and records the modeled exit loss
  without clipping it. Gaps can exceed the ceiling. This is not a continuous
  tick-level high-water mark. MAX_MOVE_BPS limits the span including the
  previous close relative to that close. MAX_VOLUME caps each minute.
- Net/DD divides net P&L by maximum monetary drawdown to compare net outcomes
  against observed downside. It is undefined at zero drawdown. It has no
  predictive interpretation from a single session. Loss streak counts
  consecutive negative closed trades.

Future adapters may supply timestamp-indexed observations to replay with an
explicit source allowlist and an authenticating verifier. They can only veto
an independent decision. Missing, mismatched, future, stale, expired, repeated
or unverifiable observations fail closed. There is no inbound webhook, trust
provider or default external source. Replay deduplication is scoped to one run.

These exercises cannot validate an intraday strategy. Realistically calibrated
costs, licensed intraday quotes, liquidity evidence, larger independent samples,
walk-forward tests, untouched holdouts, sensitivity analysis and stress tests
remain required. Never infer live profitability from this output.
