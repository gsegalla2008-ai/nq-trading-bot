import sqlite3
from pathlib import Path
from contextlib import closing, contextmanager


class Store:
    def __init__(self, path, *, protected=False):
        self.path = path
        with self.transaction() as db:
            tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            self.protected = (protected or Path(path).name == "simulation.sqlite3"
                              or bool(db.execute("PRAGMA user_version").fetchone()[0])
                              or "monetary_v1" in tables)
            if self.protected and tables:
                if not {"trades", "control"} <= tables or not db.execute(
                        "SELECT 1 FROM control WHERE id=1 AND state IN ('paused','running','shutdown')").fetchone():
                    raise PermissionError("Existing simulator requires control reconciliation")
            db.execute("""CREATE TABLE IF NOT EXISTS control(
                id INTEGER PRIMARY KEY CHECK(id=1),
                state TEXT NOT NULL CHECK(state IN ('paused','running','shutdown')))""")
            db.execute("INSERT OR IGNORE INTO control VALUES(1,'paused')")
            db.execute("""CREATE TABLE IF NOT EXISTS trades(
                id INTEGER PRIMARY KEY, symbol TEXT NOT NULL, side TEXT NOT NULL,
                qty INTEGER NOT NULL, entry INTEGER NOT NULL, exit INTEGER,
                opened TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, closed TEXT)""")

            if self.protected:
                from .monetary import initialize
                # Commit the pause together with successful journal verification.
                db.execute("UPDATE control SET state='paused' WHERE state='running'")
                initialize(db)

    @contextmanager
    def transaction(self):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.row_factory = sqlite3.Row
            db.execute("BEGIN IMMEDIATE")
            yield db

    @staticmethod
    def state(db):
        return db.execute("SELECT state FROM control WHERE id=1").fetchone()[0]

    def change(self, action):
        with self.transaction() as db:
            state = self.state(db)
            if action == "reset":
                if state != "shutdown":
                    raise ValueError("No emergency latch")
                state = "paused"
            elif state != "shutdown":
                state = {"pause": "paused", "resume": "running",
                         "shutdown": "shutdown"}[action]
            if self.protected and state == "running":
                from .monetary import read
                from .sessions import session
                import time
                try:
                    risk = read(db)
                    if risk.lock or risk.position or (risk.daily and (session(int(time.time()))[1] or 0) <= risk.start):
                        state = "paused"
                except (PermissionError, ValueError):
                    state = "paused"
            db.execute("UPDATE control SET state=? WHERE id=1", (state,))
            return state

    @staticmethod
    def usage(db):
        return tuple(db.execute("""SELECT
            COALESCE(SUM(CASE WHEN exit IS NULL THEN qty ELSE 0 END),0),
            COUNT(CASE WHEN date(opened)=date('now') THEN 1 END)
            FROM trades""").fetchone())

    def report(self, command, limits):
        with self.transaction() as db:
            if command == "status":
                return f"Simulation: {self.state(db)}. Live orders disabled."
            if command == "risk":
                contracts, entries = self.usage(db)
                if self.protected:
                    from .monetary import describe
                    return (f"Operational simulator ({self.state(db)}). Open contracts {contracts}/{limits.contracts}. "
                            f"Entries today (UTC) {entries}/{limits.entries}. " + describe(db))
                return (f"Operational simulator ({self.state(db)}). Open contracts {contracts}/{limits.contracts}. "
                        f"Entries today (UTC) {entries}/{limits.entries}. "
                        "Only quantity and entry caps enforced here. Dollar drawdown and daily "
                        "loss limits are unavailable on this ledger. Live orders disabled.")
            if command == "positions":
                rows = db.execute("SELECT * FROM trades WHERE exit IS NULL ORDER BY id LIMIT 51").fetchall()
                lines = [f"#{r['id']} {r['symbol']} {r['side']} x{r['qty']} at tick {r['entry']}"
                         for r in rows[:50]]
                if len(rows) > 50:
                    lines.append("Showing first 50 only.")
                return "\n".join(lines) or "No open simulated positions."
            rows = db.execute("""SELECT symbol, COUNT(*),
                SUM((exit-entry)*qty*CASE side WHEN 'long' THEN 1 ELSE -1 END)
                FROM trades WHERE exit IS NOT NULL GROUP BY symbol""")
            return "\n".join(f"{s}: {n} closed, {t} gross contract-ticks"
                             for s, n, t in rows) or "No closed simulated trades."
