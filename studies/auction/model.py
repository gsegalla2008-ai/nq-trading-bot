"""Offline auction hypotheses. Profile mass can represent prints or close counts."""
from collections import Counter
from dataclasses import dataclass
from math import floor, isfinite


@dataclass(frozen=True)
class Profile:
    poc: int
    val: int
    vah: int
    basis: str


def profile(mass, basis):
    if basis not in ("traded volume", "minute close count") or not mass or any(
        type(k) is not int or k <= 0 or type(v) is not int or v <= 0
        for k, v in mass.items()
    ):
        raise ValueError("Invalid profile observations")
    levels = sorted(mass)
    poc = min(levels, key=lambda k: (-mass[k], k))
    low = high = levels.index(poc)
    included, total = mass[poc], sum(mass.values())
    while 10*included < 7*total:
        left = mass[levels[low-1]] if low else 0
        right = mass[levels[high+1]] if high+1 < len(levels) else 0
        if left >= right:
            low -= 1
            included += left
        else:
            high += 1
            included += right
    return Profile(poc, levels[low], levels[high], basis)


def traded_profile(prints):
    """Aggregate unique, validated trade events upstream as (tick, quantity)."""
    mass = Counter()
    for tick, quantity in prints:
        if type(tick) is not int or tick <= 0 or type(quantity) is not int or quantity <= 0:
            raise ValueError("Invalid trade print")
        mass[tick] += quantity
    return profile(mass, "traded volume")


def close_bucket(price):
    if not isfinite(price) or price <= 0:
        raise ValueError("Invalid adjusted close")
    return floor(price)


def classify(previous, last, value):
    if previous > value.vah and last > value.vah:
        return "imbalance up"
    if previous < value.val and last < value.val:
        return "imbalance down"
    if value.val <= previous <= value.vah and value.val <= last <= value.vah:
        return "balance"
    return "transition"


def signals(before, previous, last, value):
    regime = classify(previous, last, value)
    continuation = (1 if before <= value.vah else 0) if regime == "imbalance up" else (
        -1 if before >= value.val else 0) if regime == "imbalance down" else 0
    inside = value.val <= last <= value.vah
    failed = (-1 if previous > value.vah else 1 if previous < value.val else 0) if inside else 0
    rotation = 0
    if regime == "balance" and value.val < value.poc < value.vah:
        if previous == value.val and previous < last < value.poc:
            rotation = 1
        elif previous == value.vah and value.poc < last < previous:
            rotation = -1
    return dict(acceptance=continuation, failure=failed, rotation=rotation,
                regime=continuation or rotation or failed)


def budget_stop_ticks(budget, tick_value=50, costs=800):
    """Integer cents. Double-distance reserve and strictly inside daily cap."""
    if any(type(x) is not int or x <= 0 for x in (budget, tick_value, costs)):
        raise ValueError("Invalid budget scenario")
    maximum = (min(budget, 7499) - costs) // (2*tick_value)
    return maximum if maximum >= 4 else None
