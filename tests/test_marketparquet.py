"""Generated fixtures only. Never read a developer's Downloads in CI."""
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from importlib.util import find_spec
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from bot import marketparquet as mp
from bot.adjusted import Assumptions, simulate
from bot.quality import Blocked
from bot.research import report
from bot.research_config import ResearchConfig
from bot.strategy import walk, analyze

CFG = ResearchConfig(max_entries=1)
COST = Assumptions()


def table(day):
    rows = {key: [] for key in mp.COLUMNS}
    for i in range(1440 if day != mp.DAYS[-1] else 1020):
        if 1020 <= i < 1080:
            continue
        ts = datetime.combine(day, datetime.min.time()) + timedelta(minutes=i)
        price = 10000.137 + i*.001
        for root in mp.ROOTS:
            row = (ts, root, "Futures", price, price+.01, price-.01, price, 2000.)
            for key, value in zip(rows, row):
                rows[key].append(value)
    return rows


def fixture():
    bars = []
    for i in range(mp.MINUTES):
        price = 10000.137 + min(i, 22)
        bars.append(mp.AdjustedBar(mp.start_of(mp.DAYS[1])+60*i, price, price+.2,
                                   price-.2, price, 2000))
    return mp.SampleDay("MNQ", mp.DAYS[1], tuple(bars), 0, 0, ())


def change(day, i, **kwargs):
    bars = list(day.bars)
    bars[i] = replace(bars[i], **kwargs)
    return replace(day, bars=tuple(bars))


class Sample(unittest.TestCase):
    def test_calendar_and_precision(self):
        buckets = {}
        for day in mp.DAYS:
            mp.collect(day, table(day), buckets)
        for root in mp.ROOTS:
            for day in mp.DAYS:
                result = mp.inspect_day(root, day, buckets[root, mp.start_of(day)], CFG)
                self.assertEqual(result.missing, 360 if day == mp.DAYS[0] else 0)
                self.assertEqual(bool(result.issues), day == mp.DAYS[0])
                if not result.issues:
                    first = result.bars[0]
                    self.assertEqual(datetime.fromtimestamp(first.ts, timezone.utc).hour, 22)
                    self.assertEqual(first.close, 10000.137 + 1080*.001)

    def test_malformed(self):
        day = mp.DAYS[1]
        rows = table(day)
        for key, bad in [('timestamp', datetime(2026, 4, 7, 17)),
                         ('timestamp', datetime(2026, 4, 7, 4, 0, 1)),
                         ('timestamp', datetime(2026, 4, 7, tzinfo=timezone.utc)),
                         ('asset_type', 'Equity')]:
            with self.assertRaises(Blocked):
                mp.collect(day, {**rows, key: [bad]+rows[key][1:]}, {})
        for key, bad in [('volume', 1.1), ('volume', None), ('volume', 0.),
                         ('open', float('nan')), ('low', 20000.), ('high', float('inf'))]:
            buckets = {}
            mp.collect(day, {**rows, key: [bad]+rows[key][1:]}, buckets)
            self.assertIn("invalid OHLCV", buckets["NQ", mp.start_of(day)][1])

    def test_duplicate_gap_outlier(self):
        day = mp.DAYS[1]
        rows = table(day)
        rows['timestamp'][2] = rows['timestamp'][0]
        rows['high'][4] *= 1.1
        buckets = {}
        mp.collect(day, rows, buckets)
        result = mp.inspect_day("NQ", day, buckets["NQ", mp.start_of(day)], CFG)
        self.assertEqual((result.missing, result.duplicates), (361, 1))
        self.assertIn("move limit", str(result.issues))
        with self.assertRaises(Blocked):
            simulate(result, CFG, COST)

    def test_invalid_archive(self):
        with TemporaryDirectory() as folder:
            path = Path(folder)/'sample.zip'
            for extra in ('../escape', None):
                with ZipFile(path, 'w') as z:
                    for day in mp.DAYS:
                        z.writestr(mp.member(day), b'untrusted')
                    if extra:
                        z.writestr(extra, b'')
                with patch.object(mp, 'decode') as decode, self.assertRaises(Blocked):
                    mp.load(path, CFG)
                decode.assert_not_called()

    @unittest.skipUnless(find_spec('pyarrow'), 'PyArrow required for Parquet transport')
    def test_arrow_zip(self):
        import pyarrow as pa
        import pyarrow.parquet as pq
        with TemporaryDirectory() as folder:
            path = Path(folder)/'sample.zip'
            pins = []
            with ZipFile(path, 'w') as z:
                for day in mp.DAYS:
                    stream = BytesIO()
                    pq.write_table(pa.table(table(day)), stream, compression='snappy')
                    data = stream.getvalue()
                    z.writestr(mp.member(day), data)
                    pins.append(sha256(data).hexdigest())
            with patch.object(mp, 'PINS', pins):
                days, _ = mp.load(path, CFG)
                self.assertEqual(sum(not d.issues for d in days), 8)
            stream = BytesIO()
            pq.write_table(pa.table({'bad': [0]}), stream)
            with self.assertRaises(Blocked):
                mp.decode(stream.getvalue())

    def test_reporting(self):
        settings = SimpleNamespace(users={1}, research=CFG, adjusted=COST)
        with patch('bot.adjusted.load', return_value=([fixture()], 'fixture')) as load:
            for cmd in ('quality', 'backtest'):
                reply = report(cmd, ('parquet', 'MNQ'), settings, None)
                self.assertIn(mp.LABEL, reply)
                self.assertNotIn('10000.137', reply)
                self.assertNotIn('$', reply)
            self.assertIn('Stress', reply)
            load.reset_mock()
            for arg in ('../file', 'ES'):
                self.assertIn('blocked', report('quality', ('parquet', arg), settings, None))
            settings.users.add(2)
            self.assertIn('blocked', report('quality', ('parquet',), settings, None))
            load.assert_not_called()


class Replay(unittest.TestCase):
    def test_prefix(self):
        bars = fixture().bars[:60]
        for i, decision in enumerate(walk(iter(bars), CFG)):
            expected = analyze(bars[:i+1], CFG)
            if expected is None:
                self.assertIsNone(decision)
                continue
            self.assertEqual(decision.direction, expected.direction)
            for name in vars(expected):
                self.assertAlmostEqual(getattr(decision, name), getattr(expected, name), places=8)

    def test_delay_costs(self):
        day = fixture()
        base = simulate(day, CFG, COST)
        stress = simulate(day, CFG, COST, stress=True)
        self.assertEqual((base.trades, base.costs, stress.costs), (1, 3., 5.5))
        self.assertAlmostEqual(base.net, -3.)
        # Index 20 decision, 22 entry. An earlier low cannot trigger its stop.
        self.assertEqual(simulate(change(day, 21, low=10000.), CFG, COST), base)
        self.assertLess(simulate(change(day, 22, low=10000.), CFG, COST).net, base.net)
        self.assertEqual(simulate(change(day, 22, low=10000.), CFG, COST, stress=True), stress)

    def test_gap_and_halt(self):
        day = fixture()
        gap = change(day, 25, open=9970., low=9969.)
        result = simulate(gap, CFG, COST)
        self.assertTrue(result.halted)
        self.assertLess(result.net, -50)
        self.assertGreaterEqual(result.drawdown, -result.net)
        wick = change(day, 25, low=9999.)
        self.assertLess(simulate(wick, CFG, COST, stress=True).net, simulate(wick, CFG, COST).net)

    def test_capacity(self):
        day = fixture()
        for i in (22, mp.MINUTES-2, mp.MINUTES-1):
            with self.assertRaises(Blocked):
                simulate(change(day, i, volume=1), CFG, COST)
        partial = simulate(change(day, 21, volume=200), replace(CFG, contracts=2), COST)
        self.assertEqual(partial.partial, 1)
        with self.assertRaises(ValueError):
            Assumptions.read({'MP_FEE': '0'})


class Diagnostics(unittest.TestCase):
    def test_partial_coverage_and_internal_gap(self):
        day = mp.DAYS[0]
        buckets = {}
        mp.collect(day, table(day), buckets)
        bucket = buckets['MNQ', mp.start_of(day)]
        partial = mp.inspect_day('MNQ', day, bucket, CFG)
        self.assertIn('incomplete sample boundary', str(partial.issues))
        self.assertNotIn('within coverage', str(partial.issues))
        del bucket[0][partial.bars[44].ts]
        damaged = mp.inspect_day('MNQ', day, bucket, CFG)
        self.assertIn('within coverage', str(damaged.issues))

    def test_event_corroboration_never_approves(self):
        day = mp.DAYS[2]
        bars = tuple(replace(b, ts=mp.start_of(day)+60*i)
                     for i, b in enumerate(fixture().bars))
        flagged = change(replace(fixture(), bars=bars, day=day), 32,
                         high=10200., close=10040., volume=5000)
        sample = mp.inspect_day('MNQ', day, ({b.ts: b for b in flagged.bars}, set(), []), CFG)
        peer = replace(sample, root='NQ')
        self.assertIn('unverified', str(mp.corroborate([sample], CFG)[0].issues))
        for bad in (replace(peer, duplicates=1), change(peer, 32, volume=1),
                    change(peer, 32, low=9900., close=9920.)):
            self.assertIn('unverified', str(mp.corroborate([sample, bad], CFG)[0].issues))
        for item in mp.corroborate([sample, peer], CFG):
            self.assertIn('corroborated extreme', str(item.issues))
            with self.assertRaises(Blocked):
                simulate(item, CFG, COST)

    def test_independent_scenarios(self):
        from bot.adjusted import pair
        day = change(fixture(), 22, volume=300)
        # Normal can enter. Stress sees insufficient previous volume and waits.
        normal, stress = pair(day, CFG, COST)
        self.assertEqual(normal[1].trades, 1)
        self.assertEqual(stress[3][0].required, 400)
        self.assertEqual(stress[3][0].ts, day.bars[23].ts)
        self.assertEqual(stress[3][0].window, 'prior')
        normal, stress = pair(change(fixture(), 23, volume=201), CFG, COST)
        self.assertIsNotNone(normal[1])
        self.assertIsNone(stress[1])
        self.assertNotIn('net', stress[2])
        self.assertEqual(stress[3][-1].window, 'current')
        normal, stress = pair(change(fixture(), 22, volume=1), CFG, COST)
        self.assertIsNone(normal[1])
        self.assertIsNotNone(stress[1])

    def test_unresolved_exit_does_not_use_future_to_retry(self):
        day = change(fixture(), 22, low=10000., volume=300)
        logs = []
        messages = []
        for sample in (day, change(day, 25, low=9970.)):
            audit = []
            with self.assertRaisesRegex(Blocked, 'exit unresolved') as error:
                simulate(sample, CFG, COST, audit=audit)
            logs.append(audit)
            messages.append(str(error.exception))
        self.assertEqual(logs[0], logs[1])
        self.assertEqual(logs[0][-1].required, 400)
        self.assertNotEqual(messages[0], messages[1])
        self.assertNotIn('net', messages[0])

    def test_grid_and_paging(self):
        from bot.adjusted import caps, render
        self.assertEqual(caps(CFG), (50, 25, 100))
        day = replace(fixture(), bars=tuple(replace(b, volume=1) for b in fixture().bars))
        args = ([day], 'test', CFG, COST, 'backtest', ('MNQ',))
        before = render(*args)
        grid = render(*args, mode='sensitivity')
        self.assertIn('12.5 bp cap', grid)
        self.assertNotIn('net ', grid)
        self.assertEqual(before, render(*args))
        events = render(*args, mode='events')
        self.assertIn('prior min need 200', events)
        self.assertNotIn('observed 1', events)
        with self.assertRaises(Blocked):
            render(*args, mode='events', page=9999)

    def test_risk_rejections(self):
        audit = []
        simulate(fixture(), CFG, replace(COST, risk=100), audit=audit)
        self.assertIn('risk reserve', audit[0].reason)
        self.assertEqual(audit[0].required, 200)


def verify_private_archive():
    """Explicit local test only. Discovery and CI never access Downloads."""
    from bot.adjusted import pair
    import pyarrow
    case = unittest.TestCase()
    days, digest = mp.load(Path.home()/'Downloads/futures_intraday_sample.zip', ResearchConfig())
    case.assertEqual(digest, 'f5d9c45a0679')
    for root in mp.ROOTS:
        sessions = [d for d in days if d.root == root]
        case.assertEqual(sum(len(d.bars) for d in sessions), 6540)
        case.assertEqual([d.missing for d in sessions], [360, 0, 0, 0, 0])
        case.assertFalse(any(d.duplicates for d in sessions))
        case.assertIn('corroborated extreme', str(sessions[2].issues))
        case.assertEqual([d.day.day for d in sessions if not d.issues], [7, 9, 10])
        for day in sessions:
            if not day.issues:
                runs = list(pair(day, ResearchConfig(), COST))
                case.assertEqual(len(runs), 2)
                for _, result, _, events in runs:
                    case.assertTrue(result or events)
    print(f"Private PyArrow {pyarrow.__version__} archive test passed | {digest}")


if __name__ == '__main__':
    verify_private_archive()
