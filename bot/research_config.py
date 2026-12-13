"""Exploratory assumptions only. Money is integer USD cents."""
from dataclasses import dataclass, fields


@dataclass(frozen=True)
class ResearchConfig:
    fast: int = 9
    slow: int = 21
    rsi: int = 14
    atr: int = 14
    levels: int = 20
    rsi_threshold: int = 55
    stop_atr_pct: int = 150
    min_stop_ticks: int = 4
    commission_cents: int = 250
    spread_ticks: int = 1
    slippage_ticks: int = 1
    latency_bars: int = 1
    participation_bps: int = 50
    contracts: int = 1
    max_entries: int = 3
    risk_cents: int = 5000
    drawdown_cents: int = 20000
    buffer_cents: int = 5000
    max_move_bps: int = 100
    max_volume: int = 1000000
    vwap_basis: str = "hlc3"

    @property
    def ceiling(self):
        return self.drawdown_cents - self.buffer_cents

    @property
    def warmup(self):
        return max(self.slow, self.rsi+1, self.atr+1, self.levels+1)

    def __post_init__(self):
        if self.vwap_basis not in ("hlc3", "close"):
            raise ValueError("Invalid VWAP basis")
        for field in fields(self):
            if field.name == "vwap_basis":
                continue
            value = getattr(self, field.name)
            if type(value) is not int or not 1 <= value <= 100_000_000:
                raise ValueError("Expected bounded positive research settings")
        if not (2 <= self.fast < self.slow and min(self.rsi, self.atr, self.levels) >= 2
                and self.warmup <= 500 and 50 < self.rsi_threshold < 100
                and self.risk_cents < self.ceiling and self.latency_bars <= 30
                and self.participation_bps <= 100 and self.max_move_bps <= 1000
                and self.contracts <= 10 and self.max_entries <= 20):
            raise ValueError("Unsafe research configuration")

    @classmethod
    def read(cls, env, limits):
        values = {}
        for f in fields(cls):
            raw = env.get("RESEARCH_" + f.name.upper())
            if raw is not None:
                values[f.name] = raw if f.name == "vwap_basis" else int(raw)
        values.setdefault("max_entries", min(3, limits.entries))
        cfg = cls(**values)
        if cfg.contracts > limits.contracts or cfg.max_entries > limits.entries:
            raise ValueError("Research limits exceed simulation limits")
        return cfg
