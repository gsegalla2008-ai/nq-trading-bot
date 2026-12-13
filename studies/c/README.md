# Exploratory results only
Protocol SHA256 8f0942af0fffdfe01e10437e2bf021158d5e03fc02f0dd7e6db8d1d81be5015c.
Adjusted November MNQ observations, basis points. Do not rank or deploy.
Rule / count / mean / minus 3 / minus 6 / positive sessions after 3
- A 142 7.095 4.095 1.095 11
- B 4 10.433 7.433 4.433 2
- C 45 0.853 -2.147 -5.147 6
- D 1 54.563 51.563 48.563 1

All fail breadth. Different clocks per rule mean different opportunities.
Prior cohort worst adverse move was a trend short extended 10.77 ATR
from VWAP with no early return inside. Excursions include post-stop
movement. Exhaustion is plausible but cannot be identified causally.

Native Pine v6 manual checks only. Open each .pine individually in
Pine Editor on standard MNQ1! 1m electronic hours and Add to chart.
Record chart adjustment, loaded dates, session, invalid gaps, counts
and directional means manually. Circles denote decisions. Only completed
windows count. No orders, alerts, fees or Strategy Tester equity.
Discard incomplete sessions and invalidate comparisons on missing data.
The table covers loaded history, not a date-filtered December replay.
Chart EMA seeding is continuous, HTF uses previous confirmed bars even
at boundaries, and VWAP follows chart daily resets. These approximate
Python rules. No Pine compilation or native comparison verified here.
Do not transfer chart data. No independent validation or holdout yet.

## Optional B strategy overlay
The four indicator instructions above exclude VWAP_Strategy.pine.
Paste that complete file alone in Pine v6 for native manual testing.
It adds emulator orders only, no order alerts. Default Dec 6–11 2026 ET.
Load full electronic sessions starting at 18:00 ET and enough earlier
history to warm both trends. Use ordinary candles. Reject incomplete dates,
gaps, ambiguous fills, margin liquidations or open trades at sample end.
No claim of native compilation. Same confirmed-context approximation as B.
One MNQ, USD 25k, 10% margin, USD 0.75 each way, two ticks each way.
Keep Properties unchanged. Skip above USD 50 planned including both sides
of friction. The stop is relative to the simulated fill, so the entry
slippage reserve is conservative. Gaps can exceed plan. Max three
submissions per session. Decision i, next bar close submits, i+2 open
entry, protective 1.5 ATR stop rounded out to ticks (minimum four), no
target, time exit at i+12 open. This differs from i+11 close. Flat-only,
no same-close re-entry while exposed. Candidate markers precede risk checks.
Not an account simulator. No depth, partial fills, separate spread, portfolio
drawdown or daily loss engine. Never use as a readiness or validation gate.
