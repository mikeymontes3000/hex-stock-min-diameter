"""
Arithmetic for the hex stock calculators.

No GUI imports, so it can be tested on its own (see test_hexcalc.py).
It mirrors the HexCalc block in ../index.html; keep the two in step.
"""

import math
import re
from dataclasses import dataclass
from typing import Optional

EPS = 1e-9

# Across corners = across flats x 2/sqrt(3)
CORNER_FACTOR = 2 / math.sqrt(3)

_DECIMAL = re.compile(r"^([0-9]+\.?[0-9]*|\.[0-9]+)$")
_MIXED = re.compile(r"^([0-9]+)\s*[-\s]\s*([0-9]+)\s*/\s*([0-9]+)$")
_FRACTION = re.compile(r"^([0-9]+)\s*/\s*([0-9]+)$")


def parse_number(text) -> float:
    """
    Read "0.75", ".75", "3/4", "1 1/2" or "1-1/2". NaN for anything else,
    commas included: "1,250" is rejected rather than guessed at.
    """
    s = str("" if text is None else text).strip()
    if _DECIMAL.match(s):
        return float(s)
    m = _MIXED.match(s)
    if m:
        whole, num, den = (int(g) for g in m.groups())
        return whole + num / den if den else math.nan
    m = _FRACTION.match(s)
    if m:
        num, den = (int(g) for g in m.groups())
        return num / den if den else math.nan
    return math.nan


@dataclass
class StockResult:
    across_corners: float
    min_dia: float


def stock(across_flats: float, buffer: float) -> StockResult:
    """Hex across flats + buffer at each corner -> smallest round bar."""
    across_corners = across_flats * CORNER_FACTOR
    return StockResult(across_corners, across_corners + 2 * buffer)


def next_size_up(value: float, step: float) -> float:
    """Smallest multiple of `step` that is not below `value`."""
    return math.ceil(value / step - EPS) * step


def fraction(value: float, denominator: int) -> str:
    """0.9375 -> "15/16", 1.125 -> "1-1/8" (rounded to the nearest 1/denominator)."""
    n = math.floor(value * denominator + 0.5)
    whole, n = divmod(n, denominator)
    if not n:
        return str(whole)
    g = math.gcd(n, denominator)
    return f"{whole}-{n // g}/{denominator // g}" if whole else f"{n // g}/{denominator // g}"


@dataclass
class BarResult:
    blade: float
    per_part: float
    min_length: float
    bar_length: float
    bars_by_length: float
    bars_by_length_rounded: int
    parts_per_bar: int
    fits: bool
    bars: Optional[int] = None
    last_bar_parts: Optional[int] = None
    full_bars: Optional[int] = None
    drop_per_bar: Optional[float] = None
    last_bar_leftover: Optional[float] = None


def bars(part_length: float, blade: float, qty: int, bar_length: float) -> BarResult:
    """
    (part length + blade thickness) x quantity = min length required.
    Bars are counted in whole parts per bar, so the count never comes out short.
    """
    per_part = part_length + blade
    min_length = per_part * qty
    bars_by_length = min_length / bar_length
    parts_per_bar = math.floor(bar_length / per_part + EPS)
    out = BarResult(
        blade=blade,
        per_part=per_part,
        min_length=min_length,
        bar_length=bar_length,
        bars_by_length=bars_by_length,
        bars_by_length_rounded=math.ceil(bars_by_length - EPS),
        parts_per_bar=parts_per_bar,
        fits=parts_per_bar >= 1,
    )
    if not out.fits:
        return out
    out.bars = math.ceil(qty / parts_per_bar)
    out.last_bar_parts = qty - (out.bars - 1) * parts_per_bar
    out.full_bars = out.bars if out.last_bar_parts == parts_per_bar else out.bars - 1
    out.drop_per_bar = max(0.0, bar_length - parts_per_bar * per_part)
    out.last_bar_leftover = max(0.0, bar_length - out.last_bar_parts * per_part)
    return out
