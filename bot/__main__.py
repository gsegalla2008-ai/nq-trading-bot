import argparse
import logging
import os
from pathlib import Path

from .config import Settings
from .database import Store
from .daily import DailyHistory
from .market import Market
from .finz_auth import configuration
from .telegram_ui import build


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--reset-shutdown", action="store_true")
    args = parser.parse_args()
    os.umask(0o077)
    root = Path(__file__).resolve().parent.parent
    store = Store(root / "simulation.sqlite3", protected=True)
    if args.reset_shutdown:
        store.change("reset")
        logging.info("Shutdown reset to paused. Restart manually.")
        return
    # Never carry a running state across launches. A shutdown stays latched.
    if store.change("pause") == "shutdown":
        raise SystemExit("Emergency stop active. Use --reset-shutdown locally.")
    env, credential = configuration(root)
    settings = Settings.read(env)
    if credential.issue:
        logging.warning("Daily data disabled: %s", credential.issue)
    if credential.shadowed:
        logging.warning("FinzData: %s overrides another credential source", credential.source)
    logging.info("Starting simulation-only Telegram polling")
    daily = DailyHistory.configure(root, env, settings.users)
    build(settings, store, Market.configure(root, env), daily).run_polling(
        allowed_updates=["message"], drop_pending_updates=True)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    for logger in ("httpx", "httpcore", "telegram", "asyncio"):
        logging.getLogger(logger).disabled = True
        logging.getLogger(logger).setLevel(logging.CRITICAL + 1)
    try:
        main()
    except Exception as exc:
        logging.error("Startup or polling failed (%s). Check settings and connectivity.",
                      type(exc).__name__)
        raise SystemExit(1) from None
