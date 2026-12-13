# Instructions for all contributors and coding agents

Read [RISK_POLICY.md](RISK_POLICY.md) before changing this repository. All its
requirements are mandatory for future development. Distinguish design requirements
from implemented and tested protections in every review and handoff.

- Keep live execution disabled. Prioritize capital preservation and risk-adjusted
  results. Never present simulated profit as proof of real profitability.
- Fail closed on unreliable prices, timestamps, contract identity, missing bars,
  stale feeds or anomalous data. Preserve protective controls during outages.
- Backtests and paper trading must model commissions, bid-ask spreads, adverse
  slippage, latency, partial fills, rejections and liquidity limits.
- Require conservative configurable buffers below verified drawdown limits.
  Never invent Lucid Trading rules or assume API or automation permission.
- Require out-of-sample, walk-forward, stress and sensitivity validation before
  considering live execution. Future execution requires duplicate-order
  prevention, position reconciliation, protective stops and emergency shutdown.
- FinzData daily history cannot validate intraday strategies. Respect personal
  licensing and free limits. Never claim authenticated access from mocked tests.
- Keep secrets and databases out of Git and logs. Preserve existing credentials,
  caches and databases through updates. Include both policy files in releases.
- For changes to release files, refresh the SHA-256 pin in migrate.command using
  its fingerprint function on a reviewed tree. Run python -m unittest -v and
  bash -n on each shell launcher. Test migration in a disposable installation.
  Check CI at the exact reviewed commit before merging. Report failures, gaps,
  skipped checks and remaining assumptions.
