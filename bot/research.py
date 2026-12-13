"""Read-only Telegram research reports. No connection to account state or orders."""
import csv
from dataclasses import dataclass
from datetime import datetime
import hashlib
from pathlib import Path
import time

from .backtest import replay
from .providers import MAX_BYTES, Snapshot, parse
from .quality import Blocked, Window, validate, synthetic_fixture
from .sessions import stamp
from .strategy import analyze
from . import adjusted, account


@dataclass(frozen=True)
class Review:
    digest: str = ""
    end: str = ""
    approved: bool = False

    def load(self, market):
        if not market:
            raise Blocked("No minute source. FinzData daily bars are excluded.")
        if market.kind != "historical":
            raise Blocked(f"{market.kind} feed is display only. Historical file required.")
        if not self.approved or not self.digest or not self.end:
            raise Blocked("Review license, contract, calendar, file hash and cutoff first.")
        if market.health != "snapshot loaded":
            raise Blocked("Source unavailable or refresh failed. No cache fallback.")
        if not isinstance(market.provider, Snapshot) or market.provider.remote:
            raise Blocked("Use a reviewed local file only.")
        if market.provider.contract != market.contract:
            raise Blocked("Provider contract mismatch.")
        cutoff = datetime.fromisoformat(self.end)
        if cutoff.tzinfo is None or cutoff.utcoffset().total_seconds() or cutoff.microsecond:
            raise Blocked("Expected UTC replay cutoff.")
        end = int(cutoff.timestamp())
        path = Path(market.provider.source)
        if path.is_symlink() or not path.is_file():
            raise Blocked("Expected a regular local snapshot.")
        with path.open("rb") as stream:
            data = stream.read(MAX_BYTES+1)
        if len(data) > MAX_BYTES or hashlib.sha256(data).hexdigest() != self.digest:
            raise Blocked("Snapshot changed or exceeds size limit.")
        bars = parse(data, market.contract, 0, end, strict=True)
        return Window("historical", market.contract, tuple(bars), end, True)


def summary(name, result):
    costs = sum(t.costs_cents for t in result.trades)
    if result.kind == "synthetic":
        return (f"SYNTHETIC TEST | {name}: {len(result.trades)} test trades, "
                f"{result.rejected} rejected, {result.partial} partial. "
                f"Test cents: net {result.net}, costs {costs}, max drawdown {result.max_drawdown}."
                + (" TEST HALT." if result.halted else ""))
    ratio = f"{result.net/result.max_drawdown:.2f}" if result.max_drawdown else "undefined"
    return (f"HISTORICAL SIMULATION | {name}: {len(result.trades)} trades, {result.rejected} rejected, "
            f"{result.partial} partial. Net ${result.net/100:.2f} after ${costs/100:.2f} costs. "
            f"Max drawdown ${result.max_drawdown/100:.2f}. Net/DD {ratio}. Longest loss streak {result.loss_streak}."
            + (" RISK HALT." if result.halted else ""))


def report(command, args, settings, market):
    cfg = settings.research
    if command == "lab":
        if args or len(settings.users) != 1:
            return "Private adjusted research requires one user and no arguments."
        from .lab import report as lab_report
        return lab_report()
    if command == "defense":
        if args:
            return "Synthetic only. No account activation."
        from .series import summary as defense_summary
        return defense_summary()
    if command == "lucid":
        return ("OFFLINE REFERENCE ONLY | Flex 25K evaluation: USD 1250 target, "
                "1000 EOD trail, 40% standard consistency. Funded rules differ. "
                "16:45 Eastern cutoff conflicts with generic exit. Direct Tradovate API excludes prop and "
                "evaluation accounts. API add-on excludes real-time data. Other routes, licensing and "
                "operational dollar protection unresolved. BLOCKED.")
    if command == "quality" and args == ("mnq10",):
        if len(settings.users) != 1:
            return "Private adjusted audit requires one authorized user."
        from .tensecond import report as sample_report
        return sample_report()
    if command == "paper":
        from .paper import report as paper_report
        return paper_report(args, cfg)
    if command == "criteria":
        from .criteria import summary as criteria_summary
        return criteria_summary()
    if command == "readiness":
        from .validation import readiness
        return readiness()
    if command == "stress":
        if args != ("synthetic",):
            return "Blocked. Use /stress synthetic for a software test only."
        from .validation import stress_report
        return stress_report(cfg, int(time.time()))
    if command == "account":
        return account.report(args, cfg, int(time.time()))
    if command == "strategy":
        return (f"Simulation research only. CSV/synthetic settings. 1m breakout beyond prior {cfg.levels} bars, "
                f"EMA {cfg.fast}/{cfg.slow}, RSI {cfg.rsi} at {cfg.rsi_threshold}/{100-cfg.rsi_threshold}, "
                f"session VWAP ({cfg.vwap_basis}). ATR {cfg.atr} stop ×{cfg.stop_atr_pct/100:g}, "
                f"minimum {cfg.min_stop_ticks} ticks. Risk budget ${cfg.risk_cents/100:.2f}, "
                f"drawdown halt ${cfg.ceiling/100:.2f}. No live signals or orders.")
    if args and args[0].lower() == "parquet":
        try:
            return adjusted.report(command, args, settings)
        except Blocked as exc:
            return f"{adjusted.LABEL} | blocked: {exc}"
    if args not in ((), ("synthetic",)):
        return f"Use /{command} or /{command} synthetic."
    now = int(time.time())
    label = "SYNTHETIC TEST" if args else "HISTORICAL"
    if not args and market and market.kind in ("delayed", "real-time"):
        label = "DELAYED" if market.kind == "delayed" else "LIVE (declared real-time)"
    try:
        window = synthetic_fixture() if args else settings.review.load(market)
        validate(window, cfg, now)
        fingerprint = hashlib.sha256(repr((cfg, window)).encode()).hexdigest()[:12]
        title = (f"{label} | {window.contract} | {len(window.bars)} × 1m | "
                 f"cutoff {stamp(window.end)} | run {fingerprint}")
        if window.kind == "synthetic":
            title = f"SYNTHETIC TEST | invented inputs | {len(window.bars)} test bars | run {fingerprint}"
        if command == "quality":
            a = analyze(window.bars, cfg)
            if a.rsi is None or not a.atr:
                raise Blocked("Undefined RSI or zero ATR.")
            return (f"{title}\n{label} | Contiguous from session open. EMA {cfg.fast}/{cfg.slow}: "
                    f"{a.fast:.2f}/{a.slow:.2f}, RSI {a.rsi:.2f}, ATR {a.atr:.2f}, "
                    f"approx. VWAP {a.vwap:.2f}. Prior support/resistance "
                    f"{a.support:.2f}/{a.resistance:.2f}. No trading advice.")
        base = replay(window, cfg, now)
        stress = replay(window, cfg, now, stress=True)
        return (f"{title}\n{summary('Base', base)}\n{summary('Stress', stress)}\n"
                "Exploratory simulation only. No profitability evidence or orders.")
    except Blocked as exc:
        return f"{label} blocked: {exc} " + ("" if args else f"Try /{command} synthetic.")
    except (OSError, ValueError, OverflowError, csv.Error):
        return f"{label} blocked: invalid file, timestamp, duplicate, order or contract."
