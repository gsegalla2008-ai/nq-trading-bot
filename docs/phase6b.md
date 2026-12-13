# Private development protocol, 13 December 2026

Before running the comparison: keep the baseline unchanged. Hypothesis:
six subintervals can sometimes order two opposing level touches within
one minute. Test only the 18 regular November MNQ sessions through the
25th. Use every eligible closed baseline signal, including overlapping
probes, after the normal full minute delay. At the future minute open
place symmetric diagnostic barriers at 1.5 prior ATR or one point,
whichever is larger. This adds no take-profit to the strategy.
Count a reduction only when first touches are in distinct sub-bars.
Same sub-bar stays unresolved and must be adverse-first for risk.
Report all probes and both directions, including a zero reduction.
This is development data, ineligible for validation, dollar returns,
fill calibration or optimization. No independent trades inferred.
Keep the existing evidence protocol for any future comparison.

## Observations and limits

[Provider schema](https://historicalfuturesdata.com/en/docs) specifies
UTC opening instants on adjusted continuous bars. The MNQ roll uses a
30-day window, strictly greater incoming completed-session volume and
fresh common-time prices. The additive adjustment uses the difference of
the two reference trades. Segment changes occur at 17:00 Chicago on the
decision date or Sunday after Friday/Saturday. No symbol, expiry, offsets
or ledger in this file. Never infer outright identity from the month.
[Sample terms](https://historicalfuturesdata.com/en/samples) describe private
evaluation. The docs illustrate local programmatic reading. No assumption
of perpetual retention, commercial rights, bulk collection, redistribution
or permission for prop-firm use. Leave the original private. No cache or
derived file. Verify monthly-specific terms before expanding use.

Run python -m bot.tensecond locally. Only the pinned file is accepted.
Six consecutive intervals per minute, first open, extrema, last close,
summed volume and trade count. Opening stamps span Nov 1 23:00 through
Nov 27 18:14:50 UTC. No nulls, duplicate stamps, irregular grid or
invalid OHLCV in the observed schedule. Feed latency is unknown.
18 regular grids, two holiday grids (1140 and 1155 minutes), no Nov 30.
No inference of exchange completeness. Nov 23 quarantined for three
over-1% ranges versus prior close at 13:55, 13:56 and 14:30 UTC.
17 regular days left. 740 long and 1082 short overlapping probes.
One double touch resolved favorable first. No performance inference.
No BBO, spread, queue, partial fill, impact or gap calibration possible.
April adjusted MNQ normal Apr 7/9/10 lost 21.05/22.00/14.91 bp after
9/9/6 bp costs. All three are negative even adding costs back. No
successful baseline stress evidence. Do not select only liquid survivors.
Future hypothesis: predeclared daytime versus overnight participation
may change unresolved exit rates. Require matched outright sessions and
the complete evidence protocol before testing. No parameter changes.

## Rehearsal

Use python -m bot.journal normal rehearsal.sqlite3 in a private test
directory with the package available, then python -m bot.journal verify
rehearsal.sqlite3. Use a fresh filename for stress. One session, default
settings, no imports from operational accounts. Opening an existing file
for creation fails. One transaction per virtual minute. A missing ending,
stop marker, different settings or divergent event blocks reconciliation.
No automatic restart or assumption that an interrupted position closed.
This is deterministic replay, not tamper-proof storage or outage protection
for a connected account. Telegram /paper synthetic remains in memory.
No forward trading, no order adapter. Operational limits remain count-only.
Forward screens require matched scenario dates, one contract, all folds,
no halts and the evidence thresholds. Multi-expiry replay remains blocked.
A clean screen never certifies provenance, continuity across folds or readiness.

## Additional Lucid review

See sources.md for Flex, platforms, times, fees and remaining blockers.
[Flex payouts](https://support.lucidtrading.com/en/articles/12945796-lucidflex-payouts)
at 25K require five $100 days, positive cycle, $500 minimum and half
of profit capped at $1000. The isolated checker tests necessary conditions only.
[Pro](https://support.lucidtrading.com/en/articles/12890029-lucidpro-evaluation-account)
and [Daily](https://support.lucidtrading.com/en/articles/15996664-luciddaily-evaluation)
share Flex evaluation sizes 25/50/100/150K, targets 1250/3000/6000/9000,
loss limits 1000/2000/3000/4500 and mini caps 2/4/6/10 (tenfold micros).
Pro daily limits none/1200/1800/2700. [Pro payouts](https://support.lucidtrading.com/en/articles/12890092-lucidpro-payouts)
at 25K include $250 profit goal, 40% consistency and $26100 buffer.
[Direct](https://support.lucidtrading.com/en/articles/12890148-luciddirect-funded-account)
skips evaluation. Loss limits 1000/2000/3500/5000 and daily limits
none/1200/2100/3000 initially. [Direct payouts](https://support.lucidtrading.com/en/articles/12890164-luciddirect-payout-objectives)
require 20% consistency, 25K goals 1500 then 1250. Pro and Direct
use EOD trailing. Daily evaluation uses 50% consistency. [Daily funded](https://support.lucidtrading.com/en/articles/15997244-luciddaily-funded-account)
adds a hard news blackout around qualifying US releases and drawdown
options. No verified economic calendar or Daily payout model. No static
plan assumed. Confirm add-ons, taxes, platform/API permissions and data
fees in writing before any commitment. No purchasing or activation.
