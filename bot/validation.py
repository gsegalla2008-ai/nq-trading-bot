"""Offline diagnostic experiments. Never issue signals or select a winner."""
from dataclasses import dataclass, replace
from hashlib import sha256
from random import Random

from .account import Carry, Ledger, Limits, run
from .backtest import replay
from .quality import Blocked, Window


@dataclass(frozen=True)
class Plan:
    train: int
    forward: int
    holdout: int
    embargo: int = 1

    def splits(self, count):
        if type(count) is not int or not 2 <= count <= 1500:
            raise Blocked('Invalid session count')
        if any(type(x) is not int or x < 2 for x in (self.train, self.forward, self.holdout)):
            raise Blocked("Each replay needs at least two sessions.")
        if type(self.embargo) is not int or self.embargo < 1:
            raise Blocked("Require a gap before each test.")
        stop = count-self.holdout-self.embargo
        first = self.train+self.embargo
        if stop-first < 2*self.forward or (stop-first) % self.forward:
            raise Blocked("Need two or more whole forward folds and a separate holdout.")
        return tuple((slice(i-first, i-self.embargo), slice(i, i+self.forward))
                     for i in range(first, stop, self.forward))


@dataclass(frozen=True)
class Trial:
    label: str
    scenario: str
    first: int
    end: int
    kind: str
    ledger: Ledger | None
    blocked: str


def scenarios(cfg):
    yield "normal", cfg, False
    yield "stress", cfg, True
    yield "thin", replace(cfg, participation_bps=max(1, cfg.participation_bps//2)), True
    yield "fees", replace(cfg, commission_cents=cfg.commission_cents*2), True
    yield "slippage", replace(cfg, slippage_ticks=cfg.slippage_ticks*2), True


def experiment_id(windows, cfg, limits, plan):
    digest = sha256(repr((cfg, limits, plan)).encode())
    for window in windows:
        digest.update(sha256(repr(window).encode()).digest())
    return digest.hexdigest()


def evaluate(windows, cfg, now, plan, limits=Limits(), *, frozen=None):
    """Fixed strategy. No fitting. Only an explicit second call opens the holdout."""
    from .account import check_series
    if (type(windows) is not tuple or type(plan) is not Plan or not 2 <= len(windows) <= 1500
            or any(type(w) is not Window for w in windows)):
        raise Blocked("A fixed plan and immutable series are required.")
    folds = plan.splits(len(windows))
    # Inspect the calendar/quality of development data only before release.
    stop = len(windows)-plan.holdout
    tag = experiment_id(windows, cfg, limits, plan)
    if frozen is not None and tag != frozen:
        raise Blocked("Split, input or settings changed.")
    check_series(windows if frozen is not None else windows[:stop], cfg, now)
    if frozen is None:
        chunks = [(f"{i} {name}", part) for i, pair in enumerate(folds, 1)
                  for name, part in zip(("train", "forward"), pair)]
    else:
        chunks = [("holdout", slice(stop, len(windows)))]
    trials = []
    for label, part in chunks:
        for name, settings, stress in scenarios(cfg):
            try:
                result = run(windows[part], settings, now, limits, stress=stress)
                reason = "cumulative halt" if result.days[-1].replay.account_halt else ""
            except Blocked as exc:
                result, reason = None, str(exc)
            trials.append(Trial(label, name, part.start, part.stop, windows[0].kind, result, reason))
    return tag, tuple(trials)


@dataclass(frozen=True)
class Bootstrap:
    kind: str
    stress: bool
    seed: int
    paths: int
    block: int
    horizon: int
    account_halts: int
    daily_halt_paths: int
    median_net: int
    dd95: int
    dd99: int
    net05: int


def bootstrap(windows, cfg, now, limits=Limits(), *, seed=42, block=5,
              paths=10_000, stress=True):
    """Moving blocks of whole sessions. Replay with fresh sizing on every path."""
    from functools import lru_cache
    if (type(windows) is not tuple or type(seed) is not int or type(paths) is not int or not 1 <= paths <= 100_000
            or type(block) is not int or not 2 <= block <= len(windows)//2):
        raise Blocked("Invalid resampling parameters.")
    baseline = run(windows, cfg, now, limits, stress=stress)
    n = len(windows)
    if baseline.days[-1].replay.account_halt:
        raise Blocked("Original path breached. Do not resample a truncated account.")
    if baseline.kind == "historical" and (n < 30 or n < block*5 or baseline.stats.count < 100
                                          or paths < 10_000):
        raise Blocked("Insufficient independent history, trades or paths for bootstrap.")
    # Session indicators always restart flat. Balance and peak are part of
    # the cache key, so a reordered day cannot inherit its original sizing.
    @lru_cache(maxsize=2048)
    def step(index, carry):
        return replay(windows[index], cfg, now, stress=stress, carry=carry)

    rng = Random(seed)
    nets, drawdowns = [], []
    breaches = daily = 0
    for _ in range(paths):
        state = Carry(limits.starting, limits.starting, limits.daily_loss-limits.daily_buffer)
        worst = 0
        hit = False
        for i in range(n):
            if i % block == 0:
                start = rng.randrange(n-block+1)
            r = step(start+i%block, state)
            worst = max(worst, r.max_drawdown)
            hit |= r.daily_halt
            state = replace(state, balance=state.balance+r.net, high_water=state.balance+r.peak)
            if r.account_halt:
                breaches += 1
                break
        daily += hit
        nets.append(state.balance-limits.starting)
        drawdowns.append(worst)
    nets.sort()
    drawdowns.sort()
    return Bootstrap(baseline.kind, stress, seed, paths, block, n, breaches, daily,
                     nets[(paths-1)//2], drawdowns[(95*paths-1)//100],
                     drawdowns[(99*paths-1)//100], nets[(5*paths-1)//100])


def readiness():
    return ("OFFLINE ONLY | Historical validation blocked pending sufficient licensed "
            "dated sessions and independent holdout. Adjusted and synthetic data excluded. "
            "Lucid compatibility unverified. Operational dollar protection unavailable. "
            "Forward paper disabled. No live orders. See /risk and /criteria.")


def stress_report(cfg, now):
    from .account import fixtures
    lines = ["SYNTHETIC TEST ONLY | repeated fixtures, no market evidence"]
    for name, settings, stress in scenarios(cfg):
        try:
            ledger = run(fixtures(), settings, now, stress=stress)
            stats = ledger.stats
            lines.append(f"SYNTHETIC {name} | trades {stats.count}, "
                         f"USD net {stats.net/100:.2f}, DD {stats.max_drawdown/100:.2f}, "
                         f"halt {ledger.days[-1].replay.account_halt}")
        except Blocked as exc:
            lines.append(f"SYNTHETIC {name} INVALID {exc}")
    return "\n".join(lines)
