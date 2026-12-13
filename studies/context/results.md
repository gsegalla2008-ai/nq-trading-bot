# Exploratory adjusted MNQ, November development sample

Reproduce with python -B -m studies.context.describe on the private input.
764 overlapping observations in 17 sessions are neither trades nor independent.
Equal-weight paired differences in basis points, positive days and deletion ranges:

* Day minus night +2.075, 10/17, +1.054 to +3.017.
* Short minus long +2.350, 10/17, +1.662 to +3.412.
* Trend minus range +0.770, 11/17, +0.170 to +1.223.

These are influence checks only. Day shorts (135 in 14 days) average +3.495 bp
versus night shorts (294 in 17) +1.422. Median diagnostic distances are
21.671 and 9.212 bp. Mean signed movement divided by distance reverses
the ordering at 0.088 versus 0.126. Day trend shorts (71 in 14 days)
average +4.348 before friction and -1.652 after 6 bp. Do not select this
intersection. No stop execution, drawdown or net profitability is inferred.

Use studies.feasibility.profile.snapshot for budgets 25, 50, 75, 100.
Pine affordability is 0, 0, 1, 2 of three December candidates.
Guarded initial MNQ stop ceilings are 17, 42, 66, 66 ticks. None accommodates
111, 188 or 250 ticks. Keep current limits and the independent protocol.
