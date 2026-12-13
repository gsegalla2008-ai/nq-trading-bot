"""Local only. No Telegram, database, broker, persistence or secret output."""
import logging
import sys
from datetime import datetime
from pathlib import Path

from .config import Settings
from .daily import ROOTS, FinzData
from .finz_auth import configuration, failure
from .sessions import CT


def check(root, online=False):
    env, credential = configuration(root)
    print("FinzData credential source:", credential.source)
    if credential.shadowed:
        print("Another source is overridden. Priority: environment > .env > .env.finz.")
    if credential.issue:
        print(credential.issue)
        return 2
    try:
        settings = Settings.read(env)
    except ValueError:
        print("Bot configuration invalid. Check simulation mode, Telegram settings and limits.")
        return 2
    if len(settings.users) != 1:
        print("Personal plan requires one authorized Telegram user.")
        return 2
    print("Local configuration passed. GET /v1/futures/daily using X-API-Key over verified HTTPS.")
    if not online:
        print("Offline only. Authentication and free-plan access untested.")
        return 0
    provider = FinzData(credential.key)
    today = datetime.now(CT).date()
    ok = True
    for symbol in ROOTS:
        try:
            bars = provider.history(symbol, today)
        except Exception as exc:
            print(symbol, failure(exc))
            ok = False
            if getattr(exc, "code", None) in (401, 429):
                break
        else:
            print(symbol, "validated historical sessions:", len(bars),
                  bars[0].day.isoformat(), "to", bars[-1].day.isoformat())
    return 0 if ok else 1


def main(root, args):
    logging.disable(logging.CRITICAL)
    if args not in ([], ["--offline"], ["--online"]):
        print("Usage: diagnose.command [--offline | --online]")
        return 2
    try:
        return check(root, args == ["--online"])
    except Exception:
        print("Local configuration or diagnostic error. Details suppressed.")
        return 2


if __name__ == "__main__":
    sys.exit(main(Path(__file__).resolve().parent.parent, sys.argv[1:]))
