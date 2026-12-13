# Mandatory risk policy for NQ and MNQ

This policy governs future research, backtests, paper trading, data integrations
and execution changes. It specifies acceptance criteria. It does not certify
that the current implementation meets them. The current bot is simulation-only.
Live execution must remain disabled. Passing CI, a profitable run, or completing
the checks below does not authorize live orders.

## 1. Capital preservation

Prioritize capital preservation and risk-adjusted returns over maximum theoretical
profits. Compare alternatives on the same samples and realistic net costs.
Report maximum drawdown, downside exposure, loss streaks and a justified
risk-adjusted measure alongside returns. Reject a higher-profit configuration
that breaches the risk budget. Record uncertainty and unresolved risks.

## 2. Data integrity and fail-closed behavior

- Verify provenance, entitlement, instrument, exchange, expiry, contract multiplier,
  tick size, bar frequency, adjustments and roll dates. Keep NQ and MNQ distinct.
  Never substitute a continuous series, ETF or cash index for an outright.
- Validate timestamp units, time zones, clock skew, session boundaries, holidays,
  bar completion, duplicates, missing candles, sequence and feed-specific freshness.
  Check for impossible OHLC, abnormal price and volume changes, invalid spreads
  and conflicting sources. Investigate outliers before use.
- Fail closed whenever reliability cannot be established. Quarantine suspect
  observations, invalidate affected results and block new exposure. Never invent
  prices, silently fill gaps or treat cached prices as executable. Labeled stale
  history may be inspected for diagnosis only. Keep protective controls active
  and reconcile existing exposure before resuming.
- Require fresh, validated inputs and explicit recovery checks after outages,
  corrections and rolls. Test failures as well as successful recovery.

## 3. Realistic simulation and costs

Backtests and paper trading must model commissions and applicable fees on both
sides, bid-ask spreads, adverse slippage, observation and order latency, partial
fills, rejected orders, available liquidity and size limits. Use information
available at decision time. Avoid same-bar hindsight, guaranteed limit fills and
unjustified fills at a midpoint or candle extreme. Model gaps through stops and
ambiguous intrabar sequences conservatively. Document assumptions, calibration
sources, net results and worse-than-expected scenarios. If the resolution or
evidence is inadequate, label the experiment exploratory and reject execution
claims.

## 4. Funded-account boundaries

Before any evaluation or funded-account use, verify the specific provider,
plan, phase, automation permission, API availability, fees, session resets,
drawdown calculation and breach conditions against dated official terms.
Never infer Lucid Trading rules from another plan, remembered numbers or examples.
Unknown or outdated rules block use.

Require a configurable positive safety buffer inside every verified loss limit.
In loss units the internal ceiling is the applicable external allowance minus
the buffer. Recompute it as thresholds move. Include open risk, pending orders,
fees and stressed exit costs in projected loss. Block entries at or beyond the
internal ceiling, on invalid configuration or if remaining headroom is unknown.
Test boundary values, trailing changes and resets. Document why the buffer is
conservative. A buffer cannot guarantee protection from every loss.

## 5. Evidence before considering live execution

Require chronological out-of-sample testing with an untouched holdout,
walk-forward validation, stress testing and sensitivity analysis. Freeze
acceptance criteria before evaluation. Prevent leakage across time and rolls.
Stress spreads, slippage, latency, thin markets, gaps, rejected fills, data
outages and drawdown paths. Vary parameters, costs and safety buffers.
Preserve reproducible data versions, splits, settings, failed trials and
limitations. Reject fragile results. Simulated profitability never proves
real-world profitability.

## 6. Future execution safeguards

Require durable idempotency keys and duplicate-order prevention across retries,
timeouts and restarts. Reconcile positions, fills and open orders against the
authoritative account before entry and after disruptions. An unknown submission
outcome requires reconciliation before retry. Require protective stops sized
to actual fills and safe behavior if protection fails. Emergency shutdown must
persist, block new entries, address outstanding orders and existing exposure,
verify outcomes and require deliberate recovery. Test disconnects, partial
fills, stop rejections and restart races. A polling shutdown alone cannot
protect an external account.

## 7. FinzData research boundary

Reviewed 13 December 2026. Recheck the [registration page](https://api.finzdata.com/),
[NQ](https://finzdata.com/futures/nq), [MNQ](https://finzdata.com/futures/mnq)
and [terms, sections 4–6 and 12](https://finzdata.com/terms) before changing use.

The advertised free tier offers the last 30 calendar days of daily bars and
1,000 API requests per day without a card. Daily OHLCV cannot establish the
intraday price path, quote spread, liquidity, order timing or fill sequence.
**FinzData daily history is insufficient to validate intraday strategies.**
Never present this source as delayed intraday or real-time data.

Free access is personal to one individual. Keep keys, licensed data, local
caches and backups private. Prohibit raw or reconstructible redistribution and
use on behalf of a firm under this plan. Respect source credits, additional
terms and deletion obligations. Reverify licensing before any prop-firm use.

Public coverage tables end November 10, 2026 at this review. A published plan
does not establish current availability. Do not claim authenticated connectivity
until an authorized request succeeds and both roots return validated, dated
bars. Record observed coverage, fetch time, entitlement and freshness without
exposing credentials. Fixtures, CI and a previously populated cache cannot
establish current connectivity.
