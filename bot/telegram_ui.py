import asyncio
import logging
from contextlib import suppress

from .market import describe_market
from .strategy import signals
from .research import report as research_report

MARKET_COMMANDS = ("data", "market", "price", "indicators", "session")
RESEARCH_COMMANDS = ("lab", "defense", "lucid", "paper", "criteria", "readiness", "stress", "account", "strategy", "quality", "backtest")
COMMANDS = RESEARCH_COMMANDS + MARKET_COMMANDS + ("start", "help", "status", "signals", "positions", "performance",
            "risk", "pause", "resume", "shutdown")
HELP = ("Simulation only. Live orders disabled.\n"
        "/start /help — show commands\n/status — control state\n"
        "/signals — strategy availability\n/positions — open simulations\n"
        "/performance — closed simulations\n/risk — operational caps vs offline budgets\n"
        "/pause — block entries\n/resume — allow simulated entries\n"
        "/data — provider, coverage and freshness\n"
        "/market /price /indicators /session — read-only CME data\n"
        "/strategy /quality /backtest — offline research. Try /backtest synthetic\n"
        "/quality parquet or /backtest parquet [NQ|MNQ] — adjusted historical research only\n"
        "/backtest parquet MNQ events 1 or /backtest parquet NQ sensitivity\n"
        "/account synthetic — multi-session software test only\n"
        "/readiness and /stress synthetic — offline checks only\n"
        "/lab — adjusted MNQ observations. /defense — synthetic risk rehearsal\n"
        "/quality mnq10 — private adjusted audit. /lucid — offline rules only\n"
        "/paper synthetic — isolated exercise only. /criteria — research gates\n"
        "/shutdown — emergency stop, requires local reset")


class Controller:
    def __init__(self, settings, store, market=None, daily=None):
        self.settings = settings
        self.store = store
        self.market = market
        self.daily = daily if len(settings.users) == 1 else None

    def callback(self, command):
        async def handle(update, context):
            user, chat = update.effective_user, update.effective_chat
            if (not user or user.id not in self.settings.users or not chat
                    or chat.type != "private" or not update.message):
                return
            if command in ("start", "help"):
                reply = HELP
            elif command in RESEARCH_COMMANDS:
                args = tuple(getattr(context, "args", None) or ())
                reply = await asyncio.to_thread(research_report, command, args, self.settings, self.market)
            elif command == "data":
                if self.daily:
                    reply = await asyncio.to_thread(self.daily.report)
                else:
                    reply = "FinzData daily unavailable. Requires one authorized user and a personal key."
                if self.market:
                    reply += "\nSnapshot provider | " + await asyncio.to_thread(
                        describe_market, self.market, "market")
            elif command == "indicators" and self.daily:
                reply = await asyncio.to_thread(self.daily.report, True)
                if self.market:
                    reply += "\n" + await asyncio.to_thread(describe_market, self.market, command)
            elif self.daily and not self.market and command in ("market", "price"):
                reply = "Only FinzData historical daily research is configured. See /data. No intraday quote."
            elif command in MARKET_COMMANDS:
                reply = await asyncio.to_thread(describe_market, self.market, command)
            elif command == "signals":
                try:
                    reply = signals()
                except NotImplementedError as exc:
                    reply = str(exc)
            elif command in ("pause", "resume", "shutdown"):
                state = self.store.change(command)
                logging.info("Simulation state: %s", state)
                reply = f"Simulation: {state}."
                if state == "shutdown":
                    reply += " Local reset required."
                    context.application.stop_running()
            else:
                reply = self.store.report(command, self.settings.limits)
                if command == "risk" and not self.store.protected:
                    from .account import Limits
                    limits, cfg = Limits(), self.settings.research
                    reply += (f"\nSeparate offline account and synthetic paper test only. "
                              f"USD {cfg.risk_cents/100:.2f} per entry budget, "
                              f"{(limits.daily_loss-limits.daily_buffer)/100:.2f} daily halt, "
                              f"{cfg.ceiling/100:.2f} trailing halt after buffers. "
                              "No operational protection from these thresholds. Forward paper disabled.")
            if len(reply) > 3900 and reply.startswith("ADJUSTED HISTORICAL RESEARCH ONLY"):
                chunk = ""
                for line in reply.splitlines():
                    if len(chunk)+len(line) > 3850:
                        await update.message.reply_text(chunk)
                        chunk = "ADJUSTED HISTORICAL RESEARCH ONLY (continued)\n"
                    chunk += line + "\n"
                reply = chunk
            await update.message.reply_text(reply)
        return handle


async def on_error(update, context):
    logging.error("Telegram operation failed (%s)", type(context.error).__name__)


def build(settings, store, market=None, daily=None):
    from telegram.ext import Application, CommandHandler

    tasks = []

    async def start_polling(app):
        for feed in (market, daily):
            if feed:
                tasks.append(asyncio.create_task(feed.poll()))

    async def stop_polling(app):
        for task in tasks:
            task.cancel()
        for task in tasks:
            with suppress(asyncio.CancelledError):
                await task

    app = (Application.builder().token(settings.token)
           .post_init(start_polling).post_shutdown(stop_polling).build())
    controller = Controller(settings, store, market, daily)
    for name in COMMANDS:
        app.add_handler(CommandHandler(name, controller.callback(name)))
    app.add_error_handler(on_error)
    return app
