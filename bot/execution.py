from dataclasses import dataclass

from .database import Store
from .risk import Limits


def validate_tick(value):
    if type(value) is not int or not 0 < value <= 2**31 - 1:
        raise ValueError("Expected positive integer tick index")


@dataclass(frozen=True)
class Simulator:
    store: Store
    limits: Limits

    def event(self, action, seq, stamp, tick, **kwargs):
        from .monetary import apply
        return apply(self.store, self.limits, action, seq, stamp, tick, **kwargs)

    def _legacy_only(self, db):
        if (self.store.protected or db.execute("PRAGMA user_version").fetchone()[0]
                or db.execute("SELECT 1 FROM sqlite_master WHERE name='monetary_v1'").fetchone()):
            raise PermissionError("Unprotected fills disabled on monetary ledger")

    def enter(self, symbol, side, quantity, tick):
        validate_tick(tick)
        if symbol not in ("NQ", "MNQ") or side not in ("long", "short"):
            raise ValueError("Invalid instrument or side")
        with self.store.transaction() as db:
            self._legacy_only(db)
            if self.store.state(db) != "running":
                raise PermissionError("Simulation stopped")
            self.limits.check(*self.store.usage(db), quantity)
            return db.execute("""INSERT INTO trades(symbol,side,qty,entry)
                                 VALUES(?,?,?,?)""", (symbol, side, quantity, tick)).lastrowid

    def close(self, trade_id, tick):
        validate_tick(tick)
        with self.store.transaction() as db:
            self._legacy_only(db)
            if self.store.state(db) == "shutdown":
                raise PermissionError("Emergency shutdown")
            changed = db.execute("""UPDATE trades SET exit=?, closed=CURRENT_TIMESTAMP
                                    WHERE id=? AND exit IS NULL""", (tick, trade_id))
            if not changed.rowcount:
                raise ValueError("Position is not open")
