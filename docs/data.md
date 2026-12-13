# CME NQ and MNQ data choices

Research snapshot, 13 December 2026. USD list prices can change. No account,
API subscription, data purchase or broker connection is created by this code.
The default cost is zero because data retrieval is disabled until configured.

| Source | Price and timing | Scope and constraints |
| --- | --- | --- |
| [CME public quotes](https://www.cmegroup.com/trading/about-all-delayed-quotes.html) | Free browser display, at least 10 minutes delayed, refresh stops after inactivity | Useful for manual spot checks. No scraping or assumed API, history, storage or forwarding rights. |
| [FirstRate Data NQ](https://firstratedata.com/i/futures/NQ) | Sample link, paid archive, first month of daily updates included, then $99.95/year for updates | Individual NQ contracts and continuous series. Check sample content and permissions. Only import unadjusted individual one-minute contracts after normalizing. No MNQ coverage assumed. |
| [Databento historical](https://databento.com/docs/faqs/usage-pricing-and-data-credits) | Usage per GB, billed per byte. New teams get $125 shared credit for six months. Historical requests are not live. | Estimate cost before requesting GLBX.MDP3. Credits expire and are not a spending cap. Use a licensed export of outright [OHLCV-1m](https://databento.com/docs/schemas/ohlcv), verify symbol mapping and convert timestamps and prices to the format below. No automatic API calls. |
| [IBKR CME](https://portal.interactivebrokers.com/en/pricing/market-data-pricing.php?menu=B) | Published CME delay 10 minutes where available. Non-professional real-time L1 listed at $1.55/month | Requires eligible account, funding and entitlements. L1 does not guarantee historical bars or volume. [API rights vary](https://www.interactivebrokers.com/support/faq/content/live-market-data-available-via-629299474). Research only. No broker code. |
| [Databento CME Standard](https://databento.com/blog/updates-to-subscription-pricing) | Live CME Globex MDP 3.0 Standard listed at $199/month before applicable additional fees | Dedicated live alternative outside the low-cost target. Check current plan, historical depth, subscriber classification and exchange agreements. No subscription enabled. |

**Licensing matters even for private automation.** Confirm the provider and
[CME non-display rules](https://www.cmegroup.com/market-data/distributor/files/cme-group-data-licensing-policy-guidelines-and-non-display-licensing-faq.pdf)
permit programmatic use, cache retention, derived indicators and display via
Telegram to every authorized user. Personal display access alone does not
establish those rights. Keep data disabled if unsure. No redistribution of
vendor data or sample bars is included. Delete expired cache files with the
bot stopped if required by the license. The cache has no automatic expiry.

## Phase 2B — FinzData daily history

Reviewed 13 December 2026. FinzData advertises the latest 30 calendar days of
daily bars for [NQ](https://finzdata.com/futures/nq) and
[MNQ](https://finzdata.com/futures/mnq). The [free API](https://api.finzdata.com/)
requires a personal account and no card, with 1,000 calls/day. No purchase,
checkout, billing, intraday or streaming endpoint is used. **Availability is
conditional.** Both public coverage tables show November 10, 2026 as their
last daily date. Those tables alone do not verify current delivery. A free
account must return valid dated bars in the requested window for import to
succeed. Check /data. If access is denied, verify your key and free futures
entitlement with the provider. Do not upgrade automatically. No valid records
means unavailable. No public prices, proxy tickers or fixtures are substituted.

[Terms §§2, 4–6 and 12](https://finzdata.com/terms) restrict free use to one
individual's personal research and trading. Keep the key and SQLite cache
private, including all backups. No raw redistribution, shared account, business
or prop-firm use. Retain source credits and follow any additional vendor terms.
If rights end, stop access and remove data no longer licensed, including backups.
This integration gates retrieval on exactly one configured Telegram user, who
must be the key holder. Only metadata and derived indicators are reported.
No Telegram command exports daily OHLCV. No signals or execution consume them.

The [futures API](https://finzdata.com/futures-data) documents continuous series
and adjust=none. Requests use the fixed HTTPS /v1/futures/daily route with
the X-API-Key header, continuous=true, adjust=none and format=csv. Automatic
polling runs at startup and every six hours, retrying after one hour on failure.
It requests both roots and discards the current Chicago date. Expected columns
are date (or trade_date), contract, open, high, low, close, volume. Only an
explicit dated front contract is accepted. Unrecognized headers, root changes,
invalid ticks, impossible ranges, backward rolls or conflicting duplicates
invalidate that root's response. Invalid responses keep the prior cache.
Each valid rolling snapshot replaces the root atomically in market.sqlite3,
table finz_daily. DailyHistory.history(root, today) returns ordered DailyBar
objects plus the fetch timestamp. This is a rolling cache, not a long-term archive.

The vendor chooses roll dates. Prices remain unadjusted. /data shows the
first and last Chicago trade dates, latest successful fetch time in UTC, and
contract transitions. Dates are trade dates, not fabricated intraday timestamps.
Data is stale after a failed request, more than 24 hours without a refresh, or
a last session over four calendar days old. Daily history is never labeled
real-time or delayed. /indicators resets EMA 9/21 and Wilder RSI/ATR 14 at
rolls and missing weekdays (conservatively including holidays). Short windows
may not warm up all indicators. Session VWAP cannot be inferred from daily
bars. The optional minute feed below stays separate.

## Optional one-minute snapshot

1. Obtain an authorized one-minute trade-bar export for one actual CME outright.
   Verify the exchange, expiry, timestamps, unadjusted point units and trade
   volume against the vendor metadata. Do not relabel an index, ETF, continuous
   series or different expiry. The bot validates format but cannot authenticate
   the source or verify your license.
2. Normalize to UTF-8 CSV with header below. Use ISO 8601 **bar start** with Z
   or explicit UTC offset, whole minutes, decimal index points on the 0.25 grid
   and integer contract volume. Optional Databento rtype must be 33. Map raw
   symbols to NQ or MNQ plus H/M/U/Z and two year digits using verified expiry
   metadata. Example identifier MNQH26 means March 2026, not an active contract
   recommendation. No automatic rollover. Supply only actual traded bars.
3. Put the file in ignored market-data/ and append the optional MARKET_ keys
   from .env.example to your existing .env. Set MARKET_SOURCE=market-data/bars.csv,
   MARKET_CONTRACT to the exact symbol in the file, and keep historical mode.
   Restart. Check /market and /price before /indicators. A blank source disables
   data. For new contracts change the file and symbol together. Never commit data.

    ts_event,symbol,open,high,low,close,volume

Alternatively set MARKET_SOURCE to a trusted, authorized HTTPS snapshot URL
returning that same CSV. No redirects, cookies, broker login or vendor API keys
are needed. Avoid credentials in URLs. Use local files for protected exports.
Only use an endpoint you know is free to poll and permitted to serve this data.
The bot fetches the whole snapshot at startup and after each refresh, up to 8
MiB per fetch. Use rolling files, atomic replacement and a suitable rate.
An HTTPS request has an 8-second socket timeout. Failures back off exponentially
from the chosen interval to max(300 seconds, interval). Polling resumes on
success. No new dependency or paid plan is needed.

## Reading the output

- MARKET_KIND defaults to historical. For licensed delayed data set delayed
  and MARKET_DELAY_SECONDS to the actual positive delay, e.g. 600 for ten
  minutes. Real-time requires real-time and zero delay. This label is the
  operator's declaration, never an inference from a recent timestamp.
  All prices are completed one-minute closes. Even a real-time source incurs
  aggregation and polling latency. No bid/ask or tick stream is provided.
- MARKET_REFRESH_SECONDS accepts 10–86400 (default 60). MARKET_MAX_AGE_SECONDS
  accepts 1–3600 (default 150). Age is measured from bar close against UTC,
  allowing for the declared delay. Stale and failed snapshots remain explicitly
  labeled. Historical files never become real-time. Keep the system clock synced.
- One active contract at a time. Cache identity combines source, symbol, kind
  and delay. Cache.history(feed, start, end) returns sorted bars fully inside
  the UTC seconds range. Corrections replace existing timestamps. Conflicting
  duplicates within a snapshot reject the batch. Missing minutes stay missing.
  A rolling snapshot cannot backfill gaps outside its coverage.
- /session estimates the normal Sunday 17:00 through Friday 16:00 Chicago
  schedule with daily 16:00–17:00 maintenance and DST. See the [CME FAQ](https://www.cmegroup.com/articles/faqs/micro-e-mini-equity-index-futures-frequently-asked-questions.html)
  and [2021 halt removal](https://www.cmegroup.com/market-regulation/rule-filings/2021/6/21-244R_2.pdf).
  Verify [holiday exceptions](https://www.cmegroup.com/trading-hours), expiry
  times and unscheduled halts separately. This is not a market status feed.
- EMA 9/21 use SMA seeds. RSI 14 and ATR 14 use Wilder smoothing after 14
  changes (15 bars). Flat RSI is undefined. After gaps, including maintenance,
  warmup restarts. Session VWAP weights bar typical price (H+L+C)/3 by volume.
  It approximates trade VWAP and requires uninterrupted coverage from session
  open and positive total volume. No gap filling. Results can differ from charts
  using settlement bars, other sessions, longer warmups or continuous symbols.

## Alternative free continuous-series samples

Checked 13 December 2026. **MarketParquet's free futures sample** is
an option for a short format evaluation with both NQ
and MNQ, without starting a trial or adding a payment method. Its [NQ / MNQ
guide](https://marketparquet.com/guides/free-nq-mnq-futures-historical-data)
offers a static ZIP for April 6–10, 2026 (one-minute through hourly bars).
The [documented API](https://marketparquet.com/documentation) also exposes
roughly one year of daily futures history with a free account and a limit of
60 requests per minute per key. A week is insufficient to evaluate profitability.

**Integration boundary.** The manual parquet commands read the local ZIP in memory,
verify the inspected minute file hashes and classify rows as
historical continuous ratio-adjusted NQ or MNQ. See [NQ](https://marketparquet.com/data/futures/nq)
and [MNQ](https://marketparquet.com/data/futures/mnq). Those bars are not
dated contract prints. Do not assign an expiry, round to fit the tick grid,
or send them to this bot's outright CSV importer, Telegram or simulator.
Keep daily and minute observations separate. No such download is enabled.

**License check.** The [terms](https://marketparquet.com/terms) permit
personal research and prohibit scraping around access limits. The
[license](https://marketparquet.com/license) allows internal backtesting and
private storage for licensees, forbids raw redistribution, reconstructible
copies and outside credential sharing, and ties the grant to archive payment.
The free download and API are documented, but perpetual sample retention and
unattended recurring backtests under a free license are not unambiguous. Obtain
confirmation for those uses before automating. Do not post raw data in GitHub
or Telegram. No independently verified perpetual free API for unadjusted,
dated CME minute contracts was established. Databento credits are a finite
alternative for outright history, never a zero-cost guarantee.

Historical files are past observations. Delayed quotes trail the current
market by a defined lag (CME public quotes at least ten minutes). Real-time
feeds deliver current observations subject to processing latency and entitlements.
Neither kind of current quote is included in the historical sample.

## Diagnose FinzData authentication on macOS

Use a private Terminal. Stop polling before changing a credential. If a key has
been exposed, revoke it with FinzData before using a replacement. Never put a
key in a command, URL, screenshot or chat.

Run ./diagnose.command for local checks only. From a separate release without
a local .env it checks ~/Downloads/nq-trading-bot-main using that installation's
Python. From a configured checkout it uses that checkout. Setup, startup and
diagnostics select the first nonblank FINZDATA_API_KEY in the process environment
or .env, then the private .env.finz file. A malformed selected credential is
rejected. Lower-priority credentials cannot override it. The sidecar must be
an owner-only regular file with no links. Use setup.command to replace a
sidecar key. Correct an overriding export or .env assignment at its source.
Restart the bot after changes. A syntax check cannot prove the key is active.

Run ./diagnose.command --online only with your own unexposed key. This sends
up to two verified HTTPS GET requests to api.finzdata.com/v1/futures/daily
using X-API-Key and CSV responses, with redirects refused. No key in the URL,
no database writes and no Telegram or trading startup. Success requires
validated historical bars for both roots. Check returned date ranges separately
for freshness. Exit status 0 means the chosen check passed, 1 means an online
request or validation failed, and 2 means configuration or usage error.

The [REST documentation](https://finzdata.com/docs) distinguishes 401 (missing
or rejected credential), 403 (permission denied) and 429 (daily limit). A 401
cannot tell you whether the key expired, was revoked, was pasted incorrectly
or never reached the service. Check the selected source and your account.
For 403 check the [published free scope](https://finzdata.com/futures-data)
and contact the provider if it differs. Do not purchase an upgrade as a fix.
Wait for quota reset on 429. Fix certificate trust for TLS errors. Never turn
off verification. Invalid CSV or no completed bars is a separate data issue.

## Phase 5A | December 13, 2026 | No spending or payment card

No qualified multi-year pair of licensed, unadjusted NQ and MNQ minute
histories was established. Nothing here authorizes redistribution, automated
trading, prop-firm use or access outside an entitlement. No new account or
trial was started. Research findings are public claims, without authenticated
verification.

* [Historical Futures Data pricing](https://historicalfuturesdata.com/en/pricing)
  and [registration](https://historicalfuturesdata.com/en/register) describe
  free latest-month CME bars including NQ, three monthly samples for MNQ,
  email verification and read-only download keys. The public form shows no
  card field. [Schema](https://historicalfuturesdata.com/en/docs) includes
  UTC one-minute bars derived from additively adjusted continuous ticks.
  Even prices on a tick grid cannot establish dated identity. A separate
  [no-card sample](https://historicalfuturesdata.com/en/samples) includes
  NQZ6 trades for November 9, 2026. A single day cannot validate continuity.
  The stated internal backtest rights concern purchases. Before importing
  free files, confirm provenance, exchange entitlement, automated local
  analysis, retention and derived output rights in writing. Use separate
  adjusted research if permitted. Never feed these bars to the dollar ledger.
* [FirstRate NQ](https://firstratedata.com/i/futures/NQ) and
  [MNQ](https://firstratedata.com/i/futures/MNQ) advertise samples. No
  adequate free span and automation license verified. [Databento](https://databento.com/blog/why-payment-information-required/)
  requires card verification despite credits. FinzData's free daily data
  and MarketParquet's April adjusted sample remain separate.
* [NinjaTrader Web](https://ninjatrader.com/trading-platform/web-trading/)
  works on Mac. [Desktop](https://support.ninjatrader.com/s/article/NinjaTrader-Desktop-Installation-Guide?language=en_US)
  targets Windows. Its NinjaScript strategy workflow is separate from this
  Python application. A [14-day simulation trial](https://ninjatrader.com/trading-platform/trading-simulator/)
  does not establish historical depth, no-card access or external processing
  rights. [Minute export](https://static.ninjatrader.com/support/helpGuides/nt8/exporting.htm)
  depends on available local data. Review [merge policy](https://static.ninjatrader.com/support/helpGuides/nt8/merge_policy.htm)
  and require DoNotMerge, dated identity and verified timestamp convention.
  Require explicit broker API, automation and exchange permissions before
  considering execution. No bridge or Windows VM is required here.
* [TradingView Desktop](https://www.tradingview.com/support/solutions/43000624193-system-requirements-for-tradingview-desktop-app/)
  supports macOS. [Chart depth](https://www.tradingview.com/support/solutions/43000480679-historical-intraday-data-bars-and-limits-explained/)
  starts at 5,000 intraday bars. [Optional back-adjustment](https://www.tradingview.com/support/solutions/43000685266-how-can-i-enable-backadjustment-for-continuous-futures/)
  changes past prices by roll differences. [Policy §3](https://www.tradingview.com/policies/)
  restricts supplied data to display use. Keep charts for manual inspection
  only. No scraping, exports into this engine, webhook automation or routing.

## Fixed November sample and evaluation reference | December 13, 2026

The [vendor sample page](https://historicalfuturesdata.com/en/samples)
expressly permits private/internal evaluation, research and backtesting
of the fixed ES/NQ pack. No redistribution of raw or cleaned files,
commercial use, resale or account sharing. This clarification applies
only to that pack. Do not extrapolate it to monthly account downloads.
Keep es-nq-tick-sample-2026-11-09.zip private in Downloads. The audit
checks the published ZIP checksum before reading the NQ members in memory.
No extraction, vendor script execution or transfer to Telegram. Tick
timestamps are UTC feed receipts. Equal timestamps can represent
different records. Executed volume fields cannot establish resting depth.
The 24-hour UTC slice spans two incomplete Chicago sessions. Even perfect
OHLCV reconciliation does not qualify it for continuous account testing.

[LucidFlex evaluation](https://support.lucidtrading.com/en/articles/12945790-lucidflex-evaluation-account)
lists a $1,250 target, 2 minis or 20 micros for the $25K size, optional
daily loss limit and 40% consistency with a 50% option. Options are unknown.
[End-of-day drawdown](https://support.lucidtrading.com/en/articles/12945815-lucidflex-drawdown)
uses highest closing balance minus $1,000 capped at $25,100. Reaching the
floor breaches it. Compare each day's lowest modeled liquidation equity
against the previous close's trailing floor plus a required positive buffer.
[Trading hours](https://support.lucidtrading.com/en/articles/11404729-allowed-trading-times)
specify 4:45 PM EST. Flag exits at or after 16:45 New York local time
pending exact DST and holiday verification. Automatic closure alone does
not imply account failure. The [automation policy](https://support.lucidtrading.com/en/articles/11404728-other-trading-activities)
does not establish Python API access, the suitability of these execution
assumptions or compliance with other restrictions. No automated pass
decision, funded account rules, payout behavior or broker connection.
Reverify plan, terms, options, costs, rules and API before further use.
