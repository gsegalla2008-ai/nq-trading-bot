import argparse
import logging
import os
from pathlib import Path

from .config import Settings
from .database import Store
from .daily import DailyHistory
from .market import Market
from .telegram_ui import build


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--reset-shutdown", action="store_true")
    args = parser.parse_args()
    os.umask(0o077)
    root = Path(__file__).resolve().parent.parent
    store = Store(root / "simulation.sqlite3")
    if args.reset_shutdown:
        store.change("reset")
        logging.info("Shutdown reset to paused. Restart manually.")
        return
    with store.transaction() as db:
        if store.state(db) == "shutdown":
            raise SystemExit("Emergency stop active. Use --reset-shutdown locally.")
    from dotenv import load_dotenv
    load_dotenv(root / ".env", interpolate=False)
    settings = Settings.read(os.environ)
    logging.info("Starting simulation-only Telegram polling")
    env = dict(os.environ)
    keyfile = root / ".env.finz"
    if not env.get("FINZDATA_API_KEY") and keyfile.is_file() and not keyfile.is_symlink():
        env["FINZDATA_API_KEY"] = keyfile.read_text().strip()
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
