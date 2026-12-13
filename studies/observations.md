# Phase 7B retrospective results

Run from the research checkout with python -B -m studies.phase7b.
The studies directory is intentionally outside the operational installer.
Protocol SHA-256 before calculation was
490df2290ceb6cd32665a8dcf6d2b27beef33ab9f66feebf5db5d7a7be29c749.
No data export, chart connection, orders or account simulation.

Adjusted November MNQ, prescreened development cohort only. All price
measurements in basis points. Favorable and adverse excursions use the
entire window, even after hypothetical touches. They measure opportunity
and exposure independently, not tradable gains or losses. The mean is
signed close change. No trade has zero market exposure and zero cost.

| Subgroup | n | Returned inside | Mean | Mean less 3 | Mean favorable | Mean adverse |
|---|---:|---:|---:|---:|---:|---:|
| Original |764|394|0.753|-2.247|14.054|13.627|
| Long |335|170|-0.939|-3.939|11.332|12.668|
| Short |429|224|2.074|-0.926|16.181|14.377|
| Day |220|107|2.219|-0.781|22.054|19.908|
| Overnight |544|287|0.160|-2.840|10.819|11.087|
| Both timeframes |358|186|2.813|-0.187|16.781|14.459|
| Both and day |145|63|6.176|3.176|24.933|19.361|
| Both overnight |213|123|0.523|-2.477|11.232|11.123|
| Trend |413|208|1.037|-1.963|14.553|13.600|
| Range |332|175|-0.041|-3.041|13.180|13.857|

All-window maxima were 113.719 favorable and 126.198 adverse. Both/day
maxima were 99.169 favorable and 126.198 adverse. Its remaining mean
after 6 bp was 0.176. This subgroup still contained the worst adverse
excursion. No strategy promotion. Two shock windows are inadequate.

The signed baseline decision-close to observation-open movement averaged
-0.064. An assumption of systematically missed favorable moves is unsupported.
Retrospective returns inside had -3.325 during the delay and -2.345 after
it. Those holding levels had +3.409 then +4.052. Classification uses
future closes, so these labels are unavailable at entry and cannot be
used to select observations. The same 17 sessions are already explored.
All earlier failures remain in docs/experiments.md. No eligible validation
sample or historical trading expectancy inferred.
