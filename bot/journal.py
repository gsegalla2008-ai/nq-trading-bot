"""One private synthetic session per new file. Never resumes an interrupted run."""
import json
import os
import sqlite3
from contextlib import closing
from dataclasses import asdict
from pathlib import Path

from .account import Limits
from .paper import Rehearsal
from .quality import Blocked
from .research_config import ResearchConfig


def encode(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"))


def event(sim, stamp):
    receipt = sim.advance(stamp)
    data = asdict(receipt)
    data["balance"] = Limits().starting + receipt.realized
    if sim.result:
        data["result"] = asdict(sim.result)
    else:
        data["checkpoint"] = asdict(sim._state)
    return encode(data)


class Recorder:
    """Exclusive single writer. An incomplete transaction leaves a blocked prefix."""

    def __init__(self, path, *, stress=False):
        self.sim = Rehearsal(ResearchConfig(), stress=stress)
        if path.suffix != ".sqlite3":
            raise Blocked("Expected a new synthetic SQLite file")
        os.close(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
        self.db = sqlite3.connect(path)
        with self.db:
            self.db.execute("PRAGMA synchronous=FULL")
            self.db.execute("CREATE TABLE events(seq INTEGER PRIMARY KEY, payload TEXT NOT NULL)")
            self.db.execute("INSERT INTO events VALUES(0,?)", (header(stress),))

    def stop(self):
        self.sim.shutdown()
        with self.db:
            self.db.execute("INSERT INTO events(payload) VALUES('STOP')")

    def record(self, stamp):
        try:
            payload = event(self.sim, stamp)
            with self.db:
                self.db.execute("INSERT INTO events VALUES(?,?)", (len(self.sim.journal), payload))
        except BaseException:
            self.stop()
            raise

    def close(self):
        self.db.close()


def header(stress):
    return encode(["synthetic-v1", stress, asdict(ResearchConfig()), asdict(Limits())])


def reconcile(path):
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 2_000_000:
        raise Blocked("Unsafe rehearsal file")
    with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro", uri=True)) as db:
        db.execute("PRAGMA trusted_schema=OFF")
        rows = db.execute("SELECT seq,payload FROM events ORDER BY seq LIMIT 63").fetchall()
    if not rows or rows[0] not in [(0, header(False)), (0, header(True))]:
        raise Blocked("Unrecognized rehearsal")
    sim = Rehearsal(ResearchConfig(), stress=rows[0][1] == header(True))
    for i, (seq, payload) in enumerate(rows[1:], 1):
        if i != seq or payload == "STOP" or not sim.due or event(sim, sim.due) != payload:
            raise Blocked("Stopped or divergent journal. Exposure unresolved.")
    if not sim.result:
        qty = sim.journal[-1].open_quantity if sim.journal else 0
        raise Blocked(f"Incomplete. Last recorded quantity {qty}. Exposure unresolved.")
    return sim.result


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("normal", "stress", "verify"))
    parser.add_argument("file", type=Path)
    args = parser.parse_args()
    if args.action != "verify":
        with closing(Recorder(args.file, stress=args.action == "stress")) as rec:
            while rec.sim.due:
                rec.record(rec.sim.due)
    result = reconcile(args.file)
    print("SYNTHETIC flat, verified. Net cents", result.net, "DD cents", result.max_drawdown,
          "daily halt", result.daily_halt, "account halt", result.account_halt)
