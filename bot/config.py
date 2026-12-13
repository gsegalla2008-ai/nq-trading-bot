from dataclasses import dataclass, field

from .risk import Limits


@dataclass(frozen=True)
class Settings:
    token: str = field(repr=False)
    users: frozenset[int]
    limits: Limits

    @classmethod
    def read(cls, env):
        if env.get("TRADING_MODE", "simulation") != "simulation":
            raise ValueError("Only simulation is supported")
        token = env.get("TELEGRAM_BOT_TOKEN", "").strip()
        ids = [s.strip() for s in env.get("TELEGRAM_USER_IDS", "").split(",")]
        if not token or not all(s.isascii() and s.isdecimal() and int(s) > 0 for s in ids):
            raise ValueError("Configure token and positive numeric Telegram user IDs")
        limits = Limits(int(env.get("MAX_OPEN_CONTRACTS", "1")),
                        int(env.get("MAX_DAILY_ENTRIES", "3")))
        return cls(token, frozenset(map(int, ids)), limits)
