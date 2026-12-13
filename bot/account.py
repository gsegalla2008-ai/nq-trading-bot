"""Offline account ledger. No broker, network, database or credentials."""
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from fractions import Fraction

from .backtest import Result, replay
from .quality import Blocked, Window, synthetic_fixture, validate
from .sessions import CT


@dataclass(frozen=True)
class Limits:
    # Illustrative USD cents only. No provider or evaluation rules implied.
    starting: int = 1_000_000
    daily_loss: int = 10_000
    daily_buffer: int = 2_500

    def __post_init__(self):
        if (any(type(x) is not int or x <= 0 for x in vars(self).values())
                or not self.daily_buffer < self.daily_loss < self.starting):
            raise Blocked("Invalid account limits.")


@dataclass(frozen=True)
class Carry:
    balance: int
    high_water: int
    daily_ceiling: int


@dataclass(frozen=True)
class Day:
    trade_date: str
    opening: int
    closing: int
    high_water: int
    replay: Result


@dataclass(frozen=True)
class Metrics:
    count: int
    win_rate: Fraction | None
    profit_factor: Fraction | None
    expectancy_cents: Fraction | None
    risk_to_reward: Fraction | None
    loss_streak: int
    net: int
    costs: int
    max_drawdown: int
    net_to_drawdown: Fraction | None


def metrics(days):
    trades = [t for d in days for t in d.replay.trades]
    pnl = [t.net_cents for t in trades]
    wins = [v for v in pnl if v > 0]
    losses = [-v for v in pnl if v < 0]
    streak = longest = 0
    for v in pnl:
        streak = streak+1 if v < 0 else 0
        longest = max(longest, streak)
    dd = max(d.replay.max_drawdown for d in days)
    return Metrics(len(pnl), Fraction(len(wins), len(pnl)) if pnl else None,
                   Fraction(sum(wins), sum(losses)) if losses else None,
                   Fraction(sum(pnl), len(pnl)) if pnl else None,
                   Fraction(sum(losses)*len(wins), sum(wins)*len(losses))
                   if losses and wins else None, longest, sum(pnl),
                   sum(t.costs_cents for t in trades), dd,
                   Fraction(sum(pnl), dd) if dd else None)


@dataclass(frozen=True)
class Ledger:
    kind: str
    stress: bool
    days: tuple[Day, ...]
    stats: Metrics
    scheduled: int


def check_series(windows, cfg, now):
    if (type(windows) is not tuple or not 2 <= len(windows) <= 1500
            or any(type(w) is not Window for w in windows)):
        raise Blocked("Provide 2–1500 dated session windows and valid settings.")
    dates = []
    first = windows[0]
    for w in windows:
        validate(w, cfg, now)
        if w.kind != first.kind or w.contract != first.contract:
            raise Blocked("Mixed provenance, symbols or unreviewed rolls.")
        if w.kind == "historical" and len(w.bars) != 1380:
            raise Blocked("Only complete regular historical sessions are supported.")
        date = datetime.fromtimestamp(w.bars[0].ts, CT).date()+timedelta(days=1)
        if dates and date != dates[-1]+timedelta(days=3 if dates[-1].weekday() == 4 else 1):
            raise Blocked("Missing, repeated or out-of-order session. Review calendar.")
        dates.append(date)
    return dates


def run(windows, cfg, now, limits=Limits(), *, stress=False):
    """One validated, flat-at-close session per consecutive exchange weekday."""
    if type(limits) is not Limits or type(stress) is not bool or cfg.ceiling >= limits.starting:
        raise Blocked("Check account capital, drawdown and scenario settings.")
    dates = check_series(windows, cfg, now)
    carry = Carry(limits.starting, limits.starting, limits.daily_loss-limits.daily_buffer)
    ledger = []
    for date, w in zip(dates, windows, strict=True):
        result = replay(w, cfg, now, stress=stress, carry=carry)
        closing = carry.balance+result.net
        high = carry.balance+result.peak
        ledger.append(Day(date.isoformat(), carry.balance, closing, high, result))
        if result.account_halt:
            break
        carry = Carry(closing, high, carry.daily_ceiling)
    return Ledger(windows[0].kind, stress, tuple(ledger), metrics(ledger), len(windows))


def fixtures():
    w = synthetic_fixture()
    return tuple(replace(w, end=w.end+offset,
                         bars=tuple(replace(b, ts=b.ts+offset) for b in w.bars))
                 for offset in (0, 86400, 172800))


def report(args, cfg, now):
    if args != ("synthetic",):
        return "Account blocked. Use /account synthetic. Historical input requires reviewed outright windows."
    lines = ["SYNTHETIC SOFTWARE TEST ONLY | repeated fixtures, no market evidence"]
    def fmt(x, factor=1):
        return "N/A" if x is None else f"{float(x)*factor:.2f}"
    for stress in (False, True):
        tag = "SYNTHETIC " + ("Stress" if stress else "Normal")
        try:
            ledger = run(fixtures(), cfg, now, stress=stress)
        except Blocked as exc:
            lines.append(f"{tag} INVALID {exc}")
            continue
        s = ledger.stats
        last = ledger.days[-1]
        lines.append(f"{tag} {len(ledger.days)}/{ledger.scheduled} sessions | "
                     f"USD {ledger.days[0].opening/100:.2f} to {last.closing/100:.2f}, "
                     f"net {s.net/100:.2f}, costs {s.costs/100:.2f}, max DD {s.max_drawdown/100:.2f}, "
                     f"net/DD {fmt(s.net_to_drawdown)}, trades {s.count}, "
                     f"win {fmt(s.win_rate, 100)} percent, PF {fmt(s.profit_factor)}, "
                     f"expectancy USD {fmt(s.expectancy_cents, .01)}, "
                     f"avg loss/win {fmt(s.risk_to_reward)}, loss streak {s.loss_streak}, "
                     f"daily halts {sum(d.replay.daily_halt for d in ledger.days)}, "
                     f"account halt {last.replay.account_halt}")
    return "\n".join(lines)


@dataclass(frozen=True)
class ReviewedFile:
    """Caller attests to rights, schedule and unadjusted dated identity per file."""
    path: str
    digest: str
    contract: str
    cutoff: int
    provider: str
    license_reviewed: bool = False
    calendar_reviewed: bool = False
    unadjusted_outright: bool = False


def load_reviewed(files):
    """Read predeclared snapshots only. No fetching, caching or auto-approval."""
    import csv
    from hashlib import sha256
    from pathlib import Path
    from .providers import MAX_BYTES, parse

    if type(files) is not tuple or not 2 <= len(files) <= 1500:
        raise Blocked("Expected multiple reviewed files.")
    sessions = []
    for f in files:
        if (type(f) is not ReviewedFile or type(f.provider) is not str or not f.provider.strip()
                or f.provider != files[0].provider or f.license_reviewed is not True
                or f.calendar_reviewed is not True or f.unadjusted_outright is not True
                or type(f.cutoff) is not int or type(f.path) is not str):
            raise Blocked("Check provider, rights, session calendar and outright identity.")
        try:
            path = Path(f.path)
            if path.is_symlink() or not path.is_file() or path.suffix != ".csv":
                raise Blocked("Regular local CSV required.")
            with path.open("rb") as stream:
                raw = stream.read(MAX_BYTES+1)
            if len(raw) > MAX_BYTES or sha256(raw).hexdigest() != f.digest:
                raise Blocked("Oversized or changed snapshot.")
            if not raw.startswith((b"ts_event,symbol,open,high,low,close,volume\n",
                                   b"ts_event,symbol,open,high,low,close,volume\r\n")):
                raise Blocked("Expected canonical unadjusted CSV columns.")
            bars = parse(raw, f.contract, f.cutoff-1380*60, f.cutoff, strict=True)
        except Blocked:
            raise
        except (OSError, ValueError, OverflowError, TypeError, csv.Error):
            raise Blocked("Unreadable or malformed account input.") from None
        sessions.append(Window("historical", f.contract, tuple(bars), f.cutoff, True))
    return tuple(sessions)
