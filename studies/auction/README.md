# Auction research protocol

The CBOT Market Profile study guide treats time-price opportunities as a way
to study where an auction spends time. Rotemberg's Fair Pricing and BCG's
Solving the Paradox of Fair Prices concern economic or retail pricing.
They provide context for price formation and perceived fairness. They do
not establish futures trading rules or substitute for observed trade prints.

Freeze before running. For adjusted development bars, use a 60-minute
rolling profile of integer one-adjusted-point close buckets ending three
bars before the decision. Each close contributes one unit regardless of
volume. This is a close occupancy proxy, not TPO or volume at price.
Actual dated-contract prints may be aggregated by native tick with observed
size. Profile expansion uses neighboring occupied levels until at least
70 percent of mass is included. Break ties toward the lower level.
Freeze each profile through the three decision bars. Two closes outside
establish imbalance. Two inside establish balance. Crossing back inside
after one outside defines failure. A close moving away from a boundary
toward POC while still on its original side defines rotation.
Regime selection admits continuation in imbalance, rotation in balance and
failed auction reversal on transition. All rules are frozen.

Reuse the original baseline signal and entry horizon. Apply a two-index
decision-to-entry lag, ten-minute windows, per-rule nonoverlap and 0, 1, 3,
6 bp round trip deductions. Stop touches, fills and monetary returns cannot
be established on adjusted data. Compare economic stop affordability only
on the separate one-contract integer-cent grid with six ticks of stressed
friction plus 500 cents of round-trip fees, doubling stop distance for the
reserve. Budgets are 25/50/75/100 USD only. No operational settings change.

Treat all 17 November sessions as spent development. First nine and last
seven form retrospective chronological partitions with one embargo day.
Jackknife ranges measure session influence. No inferential test or strategy
promotion. Independent evaluation requires entitled identified contracts,
execution evidence and a new preregistration before checking outcomes.
Preserve existing holdouts and the prior primary validation protocol.
