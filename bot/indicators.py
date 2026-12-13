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


def trend(tail, fast=9, slow=21, rsi=14, atr=14):
    """Compute on one validated, contiguous segment at a single frequency."""
    closes = [b.close for b in tail]
    changes = [b - a for a, b in zip(closes, closes[1:])]
    gain = smooth([max(x, 0) for x in changes], rsi, 1/rsi)
    loss = smooth([max(-x, 0) for x in changes], rsi, 1/rsi)
    ranges = [max(b.high, a.close) - min(b.low, a.close) for a, b in zip(tail, tail[1:])]
    return {f"EMA {fast}": smooth(closes, fast, 2/(fast+1)), f"EMA {slow}": smooth(closes, slow, 2/(slow+1)),
            f"RSI {rsi}": 100 * gain / (gain + loss) if gain is not None and gain + loss else None,
            f"ATR {atr}": smooth(ranges, atr, 1/atr)}
