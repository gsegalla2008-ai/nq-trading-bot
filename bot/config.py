from dataclasses import dataclass, field

from .risk import Limits
from .adjusted import Assumptions
from .research_config import ResearchConfig
from .research import Review


@dataclass(frozen=True)
class Settings:
    token: str = field(repr=False)
    users: frozenset[int]
    limits: Limits
    research: ResearchConfig = ResearchConfig()
    review: Review = Review()
    adjusted: Assumptions = Assumptions()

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
        review = Review(env.get("RESEARCH_SHA256", ""), env.get("RESEARCH_END_UTC", ""),
                        env.get("RESEARCH_APPROVED") == "yes")
        return cls(token, frozenset(map(int, ids)), limits, ResearchConfig.read(env, limits), review,
                   Assumptions.read(env))
