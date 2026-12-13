"""Historical research only. External observations can veto, never initiate."""
from dataclasses import dataclass
from typing import Protocol

from .indicators import trend


def signals():
    raise NotImplementedError("Signals unavailable. Offline research only.")


@dataclass(frozen=True)
class Observation:
    source: str
    contract: str
    direction: int
    issued: int
    received: int
    expires: int
    identifier: str


class ExternalVerifier(Protocol):
    def verify(self, observation: Observation) -> bool:
        """Future adapter must authenticate provenance, signature and payload."""
        ...


def corroborates(obs, contract, direction, at, allowed, verifier: ExternalVerifier, seen):
    if (type(obs) is not Observation or type(obs.direction) is not int
            or type(obs.source) is not str or type(obs.identifier) is not str
            or type(obs.contract) is not str or len(obs.identifier) > 128
            or obs.direction not in (-1, 1) or direction != obs.direction
            or obs.contract != contract or not obs.source or obs.source not in allowed
            or not obs.identifier or (obs.source, obs.identifier) in seen
            or any(type(t) is not int for t in (obs.issued, obs.received, obs.expires))
            or not at-60 <= obs.issued <= obs.received <= at < obs.expires <= obs.issued+60):
        return False
    try:
        if verifier.verify(obs) is not True:
            return False
    except Exception:
        return False
    seen.add((obs.source, obs.identifier))
    return True


@dataclass(frozen=True)
class Analysis:
    fast: float
    slow: float
    rsi: float | None
    atr: float
    vwap: float
    support: float
    resistance: float
    direction: int


def analyze(prefix, cfg):
    """Caller supplies only the already validated bars closed at decision time."""
    if len(prefix) < cfg.warmup:
        return None
    values = trend(prefix, cfg.fast, cfg.slow, cfg.rsi, cfg.atr)
    fast, slow = values[f"EMA {cfg.fast}"], values[f"EMA {cfg.slow}"]
    rsi, atr = values[f"RSI {cfg.rsi}"], values[f"ATR {cfg.atr}"]
    prior = prefix[-cfg.levels-1:-1]
    support, resistance = min(b.low for b in prior), max(b.high for b in prior)
    def basis(b):
        return b.close if cfg.vwap_basis == "close" else (b.high+b.low+b.close)/3
    vwap = sum(basis(b)*b.volume for b in prefix) / sum(b.volume for b in prefix)
    return classify(cfg, prefix[-1].close, fast, slow, rsi, atr, vwap, support, resistance)


def classify(cfg, close, fast, slow, rsi, atr, vwap, support, resistance):
    direction = 0
    if rsi is not None and atr > 0:
        if fast > slow and rsi >= cfg.rsi_threshold and close > max(vwap, resistance):
            direction = 1
        elif fast < slow and rsi <= 100-cfg.rsi_threshold and close < min(vwap, support):
            direction = -1
    return Analysis(fast, slow, rsi, atr, vwap, support, resistance, direction)


def walk(bars, cfg):
    """Streaming equivalent of analyze on each closed prefix, reset per session."""
    from collections import deque

    def smoother(period, alpha):
        seed = []
        value = None

        def update(x):
            nonlocal value
            if value is None:
                seed.append(x)
                if len(seed) == period:
                    value = sum(seed) / period
                    seed.clear()
            else:
                value += alpha * (x - value)
            return value
        return update

    fast = smoother(cfg.fast, 2/(cfg.fast+1))
    slow = smoother(cfg.slow, 2/(cfg.slow+1))
    gains = smoother(cfg.rsi, 1/cfg.rsi)
    losses = smoother(cfg.rsi, 1/cfg.rsi)
    ranges = smoother(cfg.atr, 1/cfg.atr)
    prior = deque(maxlen=cfg.levels)
    volume = weighted = 0
    prev = None
    for i, b in enumerate(bars):
        f, s = fast(b.close), slow(b.close)
        if prev is not None:
            gain = gains(max(0, b.close-prev))
            loss = losses(max(0, prev-b.close))
            atr = ranges(max(b.high, prev)-min(b.low, prev))
        basis = b.close if cfg.vwap_basis == "close" else (b.high+b.low+b.close)/3
        weighted += basis*b.volume
        volume += b.volume
        if i+1 >= cfg.warmup:
            rsi = 100*gain/(gain+loss) if gain+loss else None
            yield classify(cfg, b.close, f, s, rsi, atr, weighted/volume,
                           min(x.low for x in prior), max(x.high for x in prior))
        else:
            yield None
        prior.append(b)
        prev = b.close
