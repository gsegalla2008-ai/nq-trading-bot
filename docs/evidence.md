# Evidence protocol v1 | 2026-12-13

These conservative project decisions were fixed before any optimization.
They are screening thresholds, not exchange rules, statistical guarantees or
authorization to spend. The current datasets fail intake. No tuning or
evaluation purchase is approved. Record errors, outages and every attempt.

1. Before fitting, require at least 252 fully reviewed exchange sessions
   per instrument covering at least four expiries, with licensed unadjusted
   dated history, pinned files, an independently verified holiday and roll
   schedule and verified fee, spread and latency assumptions. Count every
   scheduled session. No silent omissions, imputation or overlapping contract
   double-counting. Block on any unresolved anomaly. Current one-contract
   replay cannot meet this gate. Do not remove the contract checks.
2. Freeze commit, input hashes, configuration, hypotheses, trial budget
   and split dates. Only one fixed strategy for v1. Reserve the last 60
   or more sessions before inspecting outcomes. Require at least six
   nonoverlapping forward folds of 10 or more sessions, with at least
   60 training sessions per fold and at least one full embargo session
   before every test and holdout. Extend the embargo for any longer label
   horizon. No tuning on this holdout. A failed trial requires new evidence
   and a new preregistered protocol before retesting.
3. Per root require at least 100 forward trades and 50 holdout trades in
   each scenario. Require at least two thirds of forward folds positive
   net after costs in both normal and stress. Require positive pooled
   forward and independent holdout expectancy, profit factor >=1.20 normal
   and >=1.00 stressed. Check fees, slippage and thin-volume stresses too.
   No undefined ratios, invalid fills, unresolved positions, missing runs,
   daily or account halts. Maximum drawdown must be <=75% of the buffered
   ceiling. Report loss streak, net/DD and worst day. Never pool NQ and MNQ.
4. Replay at least 10,000 session-block paths per normal/stress scenario
   and block lengths 2, 5 and 10 (seed 42, identical holdout horizon).
   The engine's stricter 100-trade bootstrap minimum still applies.
   Require positive 5th percentile net, 99th percentile DD <=75% of
   buffered ceiling and zero sampled account or daily halts in each run.
   These are empirical tail screens. No sampled breaches cannot prove
   zero future risk. Block resampling cannot create unseen regimes.
5. Before any purchase review require all preceding checks plus 60 consecutive
   licensed forward sessions with at least 50 completed paper trades per root,
   zero unresolved discrepancies, no risk violations, positive expectancy
   and the same drawdown ceiling. Resolve plan rules, API, data rights and
   all costs independently. The current zero budget remains binding.

The /criteria summary and bot.criteria holdout and bootstrap functions provide
partial negative checks only. Split provenance, distinct samples, folds,
calibration, schedule and forward evidence require independent review.
An empty list of reasons cannot activate trading or authorize purchases.
