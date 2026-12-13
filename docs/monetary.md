# Disconnected simulator monetary guard

Only the application simulator ledger uses this guard. No trade source or order
route exists. Never use a real price feed or operational database for tests.
The legacy four-argument entry API is unavailable on the protected ledger.
Unprotected demonstration stores remain separate. First startup adds a SQLite
risk checkpoint and reserves user_version 801. Existing trades require review
and block all new exposure. Back up before upgrading. Never run old binaries
against a migrated ledger. Preserve the entire database for reconciliation.

Simulator.event records one explicit synthetic enter, mark or close at a time.
Timestamps are integer UTC seconds. Sequence starts at one. Use fresh strictly
increasing events, one position and one contract. Tick indices are already
quantized inputs. Distances are caller supplied, minimum four ticks. No automatic
distance selection, market fill prediction or protective order placement.
All costs use a conservative fixed round trip of 500 cents plus six ticks.
Reserve twice stop distance plus this cost. NQ at minimum distance needs USD 75
so cannot enter under USD 50. Risk constants use project defaults independently
of offline research overrides. Existing UTC entry and contract caps still apply.
Also enforce three per regular Chicago session, USD 75 daily loss, USD 150
peak-to-current drawdown and two consecutive net losses. Limits include costs.
A new regular session while flat can clear daily restrictions only. No holiday
calendar is inferred. Peak and streak persist across dates. Pause allows exit
recording. Shutdown stays latched. Risk locks survive ordinary resume requests.

The checkpoint and trade changes commit together. Digests detect accidental
divergence, not malicious tampering or rollback. Marks update equity and peak.
A stop touch without confirmed exit sets a lock. Unknown execution cannot be
recorded as flat. No unattended watchdog, broker reconciliation, independent
marks, full mark history or automatic liquidation. Gaps are detected only on
input or reopening with exposure. Explicit reconciliation is required for
latched accounts. No auto-reset. The guard cannot certify paper readiness.
