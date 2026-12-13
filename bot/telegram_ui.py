import logging

from .market import MarketData
from .strategy import signals

COMMANDS = ("start", "help", "status", "signals", "positions", "performance",
            "risk", "pause", "resume", "shutdown")
HELP = ("Simulation only. Live orders disabled.\n"
        "/start /help — show commands\n/status — control state\n"
        "/signals — strategy availability\n/positions — open simulations\n"
        "/performance — closed simulations\n/risk — limits and usage\n"
        "/pause — block entries\n/resume — allow simulated entries\n"
        "/shutdown — emergency stop, requires local reset")


class Controller:
    def __init__(self, settings, store):
        self.settings = settings
        self.store = store

    def callback(self, command):
        async def handle(update, context):
            user, chat = update.effective_user, update.effective_chat
            if (not user or user.id not in self.settings.users or not chat
                    or chat.type != "private" or not update.message):
                return
            if command in ("start", "help"):
                reply = HELP
            elif command == "signals":
                try:
                    reply = signals(MarketData())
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


def build(settings, store):
    from telegram.ext import Application, CommandHandler

    app = Application.builder().token(settings.token).build()
    controller = Controller(settings, store)
    for name in COMMANDS:
        app.add_handler(CommandHandler(name, controller.callback(name)))
    app.add_error_handler(on_error)
    return app
