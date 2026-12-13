import asyncio
import logging
from contextlib import suppress

from .market import describe_market
from .strategy import signals

MARKET_COMMANDS = ("market", "price", "indicators", "session")
COMMANDS = MARKET_COMMANDS + ("start", "help", "status", "signals", "positions", "performance",
            "risk", "pause", "resume", "shutdown")
HELP = ("Simulation only. Live orders disabled.\n"
        "/start /help — show commands\n/status — control state\n"
        "/signals — strategy availability\n/positions — open simulations\n"
        "/performance — closed simulations\n/risk — limits and usage\n"
        "/pause — block entries\n/resume — allow simulated entries\n"
        "/market /price /indicators /session — read-only CME data\n"
        "/shutdown — emergency stop, requires local reset")


class Controller:
    def __init__(self, settings, store, market=None):
        self.settings = settings
        self.store = store
        self.market = market

    def callback(self, command):
        async def handle(update, context):
            user, chat = update.effective_user, update.effective_chat
            if (not user or user.id not in self.settings.users or not chat
                    or chat.type != "private" or not update.message):
                return
            if command in ("start", "help"):
                reply = HELP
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
            await update.message.reply_text(reply)
        return handle


async def on_error(update, context):
    logging.error("Telegram operation failed (%s)", type(context.error).__name__)


def build(settings, store, market=None):
    from telegram.ext import Application, CommandHandler

    task = None

    async def start_polling(app):
        nonlocal task
        if market:
            task = asyncio.create_task(market.poll())

    async def stop_polling(app):
        if task:
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task

    app = (Application.builder().token(settings.token)
           .post_init(start_polling).post_shutdown(stop_polling).build())
    controller = Controller(settings, store, market)
    for name in COMMANDS:
        app.add_handler(CommandHandler(name, controller.callback(name)))
    app.add_error_handler(on_error)
    return app
