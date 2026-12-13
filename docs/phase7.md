# Phase 7 diagnostic protocol, December 13 2026

This is secondary analysis of already observed development data. No new
fit, strategy selection, P&L, monetary ledger, or external data connection.
Keep the frozen rules, original embargoes and evidence gates. One analysis
on the same prescreened adjusted November MNQ cohort. Count only the
original rule-specific nonoverlapping ten-minute observation windows.

Before computing subgroup results, specify these questions.

* Did movement occur before the observation started? Measure signed change
  in bp from decision close to the observation open separately. No assumed
  earlier fill. Compare 10s first adverse, target, tie and no-touch counts
  using the existing 1R/2R barriers. A touch does not guarantee execution.
* How many windows per session, how many represented days, and how much
  concentration? Report median and worst-window influence without removing
  any observation from the original screen. Use unweighted window means.
* For baseline observations only, compare agreement of completed 5m and
  15m EMA 9/21 directions with the 1m decision. Aggregate from session open,
  reset every session. Warm up both before comparison. Neutral is separate.
  Cross-tab by decision-bar US daytime (09:30 through 15:59 New York)
  and other hours. Compare existing trend, range and shock labels separately.
  Use the original 3 bp sensitivity charge, without choosing thresholds.
  Any apparent difference is descriptive. Do not select an entry rule.
  Independent future hypothesis: require both higher trends to agree.
  Evaluate once on fresh eligible outright sessions after a frozen protocol,
  including matched time-of-day controls and the evidence.md gates.

## Observations

Run python -B -m bot.context_study locally. See experiments.md for the
frozen means, fixed friction scenarios and original exclusions. These
are overlapping observations across rules, never individual-contract trades.

| Rule | Windows | Days | Pre-window move bp | Median bp | Worst bp | Stop / target / tied / timeout |
|---|---:|---:|---:|---:|---:|---|
| Baseline |764|17|-0.064|-0.545|-108.491|346 / 101 / 1 / 316|
| Break hold |587|17|-0.008|-0.279|-100.520|261 / 81 / 1 / 244|
| Trend |720|17|0.212|0|-111.888|341 / 74 / 0 / 305|
| VWAP |215|17|0.690|-1.685|-79.899|105 / 22 / 1 / 87|
| Opening |37|17|0.524|-2.686|-82.058|18 / 8 / 0 / 11|
| Reversion |11|6|-3.310|0|-79.635|5 / 3 / 0 / 3|
| Momentum |681|17|0.194|-0.529|-108.491|315 / 91 / 1 / 274|
| Adaptive |301|17|-0.195|-1.872|-111.888|152 / 30 / 0 / 119|

Positive pre-window motion is consistent with lost continuation, especially
VWAP, but cannot prove a faster fill. Break confirmation barely changed
the mean. Trend and momentum did not isolate sustained follow-through.
Opening saw uneven tails and sparse observations. Reversion and adaptive
were already negative before friction. Touches do not define a payout
ratio because timeouts, intrabar paths, liquidity and fills remain unknown.

| 5m / 15m alignment with baseline | n | Mean bp | Less 3 bp |
|---|---:|---:|---:|
| Both |358|2.813|-0.187|
| 5m only |69|-3.158|-6.158|
| 15m only |94|-3.201|-6.201|
| Neither |46|-0.978|-3.978|
| Incomplete warmup |197|0.669|-2.331|

Daytime both 145 windows, +6.176 bp raw, +3.176 after charge, 12/17
positive days. Overnight both 213 windows, +0.523 raw and -2.477 after
charge. Additional influence check after seeing the split: removing any
one day leaves at least +1.596 bp after charge for daytime both. This
is a post hoc sensitivity check, not independent validation. The session
label uses decision-bar open. Windows can cross 16:00. No selection.
Regime means after charge: trend -1.963, range -3.041, shocks +34.587
on only two events. Do not trade volatility shocks on this evidence.

## Audit of the frozen suite

PR 11, Python 3.12 line events grouped by unittest identity. 408 passed.
393 cases executed bot package lines with 244 distinct nonempty line sets.
211 cases in 62 groups shared a set. The other 15 cover migration, setup,
update or source pins outside the measured package. Shared lines are
not proof of redundant assertions. For example 21 sizing cases reached
the same lines with distinct budgets, limits and expected quantities.
The duplicated-path review prioritizes interaction tests over new threshold
permutations. Existing limitations include sparse coverage of the advanced
ledger statistics, lab summaries and true startup. Guarded same-bar stop
raised TypeError because a function shadowed numeric liquidity. Regression
checks now exercise sufficient and insufficient shared capacity, plus
inherited loss lock. No change to unguarded or operational execution.
