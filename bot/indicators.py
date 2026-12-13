from .sessions import session


def smooth(values, period, alpha):
    if len(values) < period:
        return None
    value = sum(values[:period]) / period
    for sample in values[period:]:
        value += alpha * (sample - value)
    return value


def calculate(bars):
    """SMA seeds, Wilder RSI/ATR. Restart warmup after missing minutes."""
    tail = []
    for bar in reversed(bars):
        if tail and tail[-1].ts - bar.ts != 60:
            break
        tail.append(bar)
    tail.reverse()
    volume = sum(b.volume for b in tail)
    vwap = None
    if volume and tail[0].ts == session(tail[-1].ts)[1]:
        vwap = sum((b.high + b.low + b.close) * b.volume for b in tail) / (3 * volume)
    return {**trend(tail), "Session VWAP (HLC3 approx.)": vwap}


def trend(tail):
    """Compute on one validated, contiguous segment at a single frequency."""
    closes = [b.close for b in tail]
    changes = [b - a for a, b in zip(closes, closes[1:])]
    gain = smooth([max(x, 0) for x in changes], 14, 1/14)
    loss = smooth([max(-x, 0) for x in changes], 14, 1/14)
    ranges = [max(b.high, a.close) - min(b.low, a.close) for a, b in zip(tail, tail[1:])]
    return {"EMA 9": smooth(closes, 9, 2/10), "EMA 21": smooth(closes, 21, 2/22),
            "RSI 14": 100 * gain / (gain + loss) if gain is not None and gain + loss else None,
            "ATR 14": smooth(ranges, 14, 1/14)}
