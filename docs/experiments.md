# Frozen exploratory protocol 6C, 13 December 2026

Before comparing variants, freeze PR 10's strategy, indicators and default
config. November MNQ is already observed adjusted development data. Use
only the existing 17 passing regular days. No tuning, validation, holdout
or evidence of executable performance here. No reusable market data output.

Every rule uses completed minutes. Mirror long and short. Require valid
RSI, positive ATR and volume. Exclude new experimental entries in shocks
(ATR at least twice the trailing 20 ATR mean). The comparator is unchanged.

* Baseline uses EMA alignment, RSI 55/45 and a break of both VWAP and
  prior 20-bar range. Risk: late momentum.
* Breakout: hold the preceding baseline break beyond its original level
  one more close to reject single-bar failures. Risk: added delay.
* Trend: EMA-aligned fast-average recross with rising/falling slow EMA
  and VWAP agreement. Risk: lag in chop.
* VWAP: trade a directional rejection of session VWAP in an EMA trend.
  Risk: persistent reversal through VWAP.
* Opening: first crossing of the completed 09:30–09:44 New York range
  on each excursion before noon. Risk: news gaps.
* Reversion: fade a two-ATR displacement from VWAP with RSI 30/70
  in a range (EMA gap below half ATR). Risk: trend onset.
* Momentum: baseline plus rising directional RSI and volume above the
  previous 20-minute mean. Risk: climax volume.
* Adaptive: choose trend recross in trend, reversion in range. Risk:
  regime instability. No training on future observations.

Independent per-rule sampling. Wait one full minute then observe the
next open through ten minutes, no overlapping windows within a rule.
Diagnostic stop distance 1.5 ATR or one point minimum. Target 2R.
Use barrier levels for classification only. Treat ties as adverse.
Compare 1m and 10s first touches, count directions and early failures
(close back inside broken level within three minutes for baseline).
Report signed open-to-horizon change in bp irrespective of touches,
and subtract hypothetical 1/3/6 bp friction. These are markouts, never
fills. No strategy P&L, monetary position or executable orders.
Report every rule, including negative outcomes. Screening hypothesis:
positive mean after 3 bp and majority positive sessions across all 17,
plus improvement over baseline. No winner selection. For any future
outright test require the full evidence.md protocol, independent new
data, predeclared multiplicity control, stressed sizing, stops, gap
and capacity checks, daily and cumulative buffered limits. Until then
all experiments stay outside the account, paper and operational engines.

## Results (private aggregates, adjusted November MNQ)

Run python -m bot.lab with the pinned file in Downloads. The 1m series
is assembled from six 10s records. Times are decision-bar opening times.
Warmup and shock both abstain for the variants, while the control stays
unchanged. The full-session quality quarantine is retrospective. It creates
selection risk and must never be treated as an online filter. Overlap across
rules and clustering within days preclude independent trade inference.

| Rule | Windows | Mean bp | Less 1 bp | Less 3 bp | Less 6 bp | Positive days at 3 bp |
|---|---:|---:|---:|---:|---:|---:|
| Original |764|0.753|-0.247|-2.247|-5.247|3|
| Break hold |587|0.751|-0.249|-2.249|-5.249|3|
| Trend |720|0.276|-0.724|-2.724|-5.724|1|
| VWAP |215|0.020|-0.980|-2.980|-5.980|6|
| Opening |37|0.620|-0.380|-2.380|-5.380|11|
| Reversion |11|-8.121|-9.121|-11.121|-14.121|2|
| Momentum |681|0.566|-0.434|-2.434|-5.434|4|
| Adaptive |301|-1.911|-2.911|-4.911|-7.911|2|

Every candidate failed. Opening had more positive days but only 37 windows
and a negative friction-adjusted mean. Baseline returned inside 394/764
times. Day/overnight raw means 2.219/0.160 bp, long/short -0.939/2.074 bp,
trend/range 1.037/-0.041 bp. Only two shock observations after separating
17 warmup observations. One trend 1m tie resolved in 10s. The baseline
tie remained ambiguous. The earlier /quality mnq10 study used a different
horizon and symmetric barriers. No winner, new fit or actionable signal.
April losses before costs cannot be causally explained from November.
Investigate continuation decay on independent dated history.

## Evidence and risk diagnostics

bot.statistics_lab describes complete reviewed ledgers only after 60 days
and 100 trades. Daily zero-reference Sharpe uses sample deviation, Sortino
uses root mean squared downside across all sessions. No annualization.
The exploratory 95% interval uses 10000 moving-block means, block 5, seed
42. Overlapping blocks and edge weights, nonstationarity, multiple trials
and omitted regimes limit interpretation. These diagnostics cannot verify
provenance or authorize an account. No eligible historical ledger yet.

Stress regression used tests.test_validation.W repeated once 14 days
later (20 synthetic sessions). Seed 42, 10000 paths per block and scenario.
2/5/10-day block account halts were 1723/2393/1832 normal and 1563/1499/1820
stressed. Dynamic sizing and rejected trades change exposure, so stress
need not produce more halts. No real-world ruin estimate.

The separate series rehearsal reserves stressed costs and twice the stop
distance before admission, blocks on unknown exposure, and stops after two
losses. Synthetic losses reach USD 20 normal and 27 stressed in two sessions.
This deterministic fixture cannot establish an optimal lock. Clock inputs
are virtual. No live reconnect, broker reconciliation or order submission.
Reverify existing files read-only, never resume an interrupted journal.
Keep private journals outside Git. Existing single-session journal stays
compatible. Telegram /defense is in memory only.

The isolated Flex 25K tier checker uses prior closing profit, and the
internal simulated flattening deadline subtracts 15 minutes by default
from the earlier of a reviewed close and 16:45 America/New_York.
See [official tiers](https://support.lucidtrading.com/en/articles/12945808-lucidflex-scaling-plan)
and [times](https://support.lucidtrading.com/en/articles/11404729-allowed-trading-times).
The buffer is an internal assumption. Confirm DST interpretation, holiday
schedule, pricing and API rights separately. No permission inferred.

## Platform blocker
[Tradovate API Access](https://support.tradovate.com/s/article/Tradovate-API-Access?language=en_US)
updated 10 December 2026 explicitly excludes prop and evaluation accounts
from direct API access. Even eligible brokerage accounts need $1,000,
a directly registered username and the subscription. Real-time data is
separate. This supersedes any earlier suggestion that merely buying the
add-on would suffice. [Lucid's conditional automation permission](https://support.lucidtrading.com/en/articles/11404728-other-trading-activities)
does not override platform restrictions. Other routes remain unverified.
