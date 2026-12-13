# Research update | 2026-12-13

## No-card data review

* [Historical Futures Data](https://historicalfuturesdata.com/en/docs) offers
  current monthly samples (three for MNQ). Its published bars are adjusted.
  The separately licensed [NQZ6 pack](https://historicalfuturesdata.com/en/samples)
  is private evaluation material only. The reconciled UTC day spans two
  incomplete sessions. No commercial use or raw redistribution.
* [FirstRate](https://firstratedata.com/i/futures/MNQ) lists individual
  contracts and samples. No sufficient free paired series or clear external
  automation grant verified. [Databento](https://databento.com/blog/why-payment-information-required/)
  requires card verification despite credits. Prior alternatives in data.md
  remain unqualified. No account or trial was activated.
* [CME quotes](https://www.cmegroup.com/trading/about-all-delayed-quotes.html)
  lag by at least ten minutes. [CME non-display guidance](https://www.cmegroup.com/market-data/distributor/files/cme-group-data-licensing-policy-guidelines-and-non-display-licensing-faq.pdf)
  covers delayed as well as real-time processing. A visible quote grants no
  automatic right to collect, retain or feed it to a simulator.
  [TradingView section 3](https://www.tradingview.com/policies/) restricts
  non-display use. [NinjaTrader](https://support.ninjatrader.com/s/article/How-Can-I-Get-a-Free-Trial-of-NinjaTrader?language=en_US)
  advertises two weeks of simulation with streaming data. No continuing
  zero-cost Python feed rights verified. Require specific provider permission
  before any ingestion. Delayed observations must never stand in for live fills.

## LucidFlex 25K evaluation reference only

* [Evaluation](https://support.lucidtrading.com/en/articles/12945790-lucidflex-evaluation-account)
  is simulated, $1,250 target, 2 minis or 20 micros. One-time evaluation fee,
  no monthly rebilling or funded activation fee. [Customization](https://support.lucidtrading.com/en/articles/16226050-lucidflex-customization)
  changes price. No current all-in price, reset cost, specific DLL amount,
  tax or FX quote verified. Optional DLL locks the account until next session
  when touched. Always retain our own internal daily buffer.
* [Consistency](https://support.lucidtrading.com/en/articles/12945805-lucidflex-consistency-percentage)
  uses largest net winning day divided by total account profit, at most
  40% standard or 50% with add-on. Nonpositive totals are undefined.
  [Drawdown](https://support.lucidtrading.com/en/articles/12945815-lucidflex-drawdown)
  trails highest closing balance by $1,000, locks at $25,100 and is breached
  on contact. Compare intraday lows to the prior floor, not only closes.
* [Times](https://support.lucidtrading.com/en/articles/11404729-allowed-trading-times)
  specify 18:00 Sunday–Thursday reopening and 16:45 Monday–Friday flattening
  in stated EST. Earlier holiday closures override. Confirm DST before use.
  Automatic closure alone is not failure. Generic 16:59 exit is incompatible.
* [Automation and Flex news trading](https://support.lucidtrading.com/en/articles/11404728-other-trading-activities)
  are conditionally allowed. [HFT](https://support.lucidtrading.com/en/articles/11404736-prohibited-high-frequency-trading)
  is prohibited. [Microscalping](https://support.lucidtrading.com/en/articles/11404742-prohibited-microscalping)
  is flagged when over half of profits come from trades held five seconds
  or less. Minute bars cannot certify compliance. Review safety remains blocked.
* [Approved products](https://support.lucidtrading.com/en/articles/11508978-approved-products-and-commissions)
  list commissions per side NQ $1.75, MNQ $0.50. Keep the higher existing
  illustrative $2.50/side baseline. Never assume commissions cover every
  fee. [Platforms](https://support.lucidtrading.com/en/articles/11404614-lucid-trading-supported-platforms)
  include CQG options NinjaTrader, Tradovate and TradingView and Rithmic
  options such as R|Trader Pro. Verify platform-specific licensing separately.
  [Direct Tradovate API](https://support.tradovate.com/s/article/Tradovate-API-Access?language=en_US)
  describes funded-account and subscription conditions. No entitlement
  to a Lucid-specific Python integration established.
* [Funded rules](https://support.lucidtrading.com/en/articles/12945795-lucidflex-funded-account)
  differ. No evaluation consistency rule carries forward. [Funded scaling](https://support.lucidtrading.com/en/articles/12945808-lucidflex-scaling-plan)
  starts at 1 mini or 10 micros for $0–999 simulated profit and increases
  to 2 or 20 at $1,000 for this size, reviewed after session close.
  These limits do not modify any bot setting.
