"""Regular Globex equity futures schedule. No holiday or status feed."""
from datetime import datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

CT = ZoneInfo("America/Chicago")


def session(at):
    local = datetime.fromtimestamp(at, CT)
    day = local.weekday()
    hour = local.hour
    if day == 5 or (day == 4 and hour >= 16) or (day == 6 and hour < 17):
        return "weekend", None
    if hour == 16:
        return "maintenance", None
    start_day = local.date() - timedelta(days=int(hour < 17))
    start = datetime.combine(start_day, time(17), CT)
    return "scheduled open", int(start.timestamp())


def stamp(at):
    return datetime.fromtimestamp(at, timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


def describe(at):
    status, start = session(at)
    local = datetime.fromtimestamp(at, CT)
    return (f"CME NQ/MNQ | {local:%a %Y-%m-%d %H:%M %Z}: {status}. "
            + (f"Session from {stamp(start)}. " if start else "")
            + "Regular schedule estimate only. Holidays, expiry and halts unverified.")
