"""
Checks hexcalc.py against the same hand-worked cases as ../tests/calc.test.js.

Run from the repo root:  python -m unittest discover -s desktop
"""

import math
import unittest

import hexcalc as hc


class StockDiameter(unittest.TestCase):
    def test_750_hex_with_020_buffer_is_9060(self):
        r = hc.stock(0.75, 0.02)
        self.assertAlmostEqual(r.across_corners, 0.8660254, places=7)
        self.assertEqual(f"{r.min_dia:.4f}", "0.9060")

    def test_no_buffer_gives_across_corners(self):
        r = hc.stock(1, 0)
        self.assertAlmostEqual(r.min_dia, 2 / math.sqrt(3), places=12)
        self.assertEqual(f"{r.min_dia:.4f}", "1.1547")

    def test_metric(self):
        self.assertEqual(f"{hc.stock(19, 0.5).min_dia:.3f}", "22.939")

    def test_next_size_up(self):
        self.assertAlmostEqual(hc.next_size_up(0.906, 1 / 16), 0.9375)
        self.assertAlmostEqual(hc.next_size_up(1, 1 / 16), 1)
        self.assertAlmostEqual(hc.next_size_up(1.0001, 1 / 16), 1.0625)
        self.assertAlmostEqual(hc.next_size_up(22.939, 1), 23)

    def test_fractions_are_reduced(self):
        self.assertEqual(hc.fraction(0.9375, 16), "15/16")
        self.assertEqual(hc.fraction(1.125, 16), "1-1/8")
        self.assertEqual(hc.fraction(0.5, 16), "1/2")
        self.assertEqual(hc.fraction(2, 16), "2")


class TypedValues(unittest.TestCase):
    def test_decimals_fractions_and_mixed_numbers(self):
        self.assertEqual(hc.parse_number("0.750"), 0.75)
        self.assertEqual(hc.parse_number(".75"), 0.75)
        self.assertEqual(hc.parse_number("3/4"), 0.75)
        self.assertEqual(hc.parse_number("1 1/2"), 1.5)
        self.assertEqual(hc.parse_number("1-1/2"), 1.5)
        self.assertEqual(hc.parse_number(" 12 "), 12)

    def test_rejects_everything_else(self):
        for bad in ["", "abc", "1/0", "-1", "1.2.3", "1e3", ".", None, "nan", "inf", "0,75", "1,250"]:
            self.assertTrue(math.isnan(hc.parse_number(bad)), f"{bad!r} should not parse")


class BarQuantity(unittest.TestCase):
    def test_formula_on_12_ft_bars(self):
        r = hc.bars(2.5, 0.125, 100, 144)
        self.assertAlmostEqual(r.min_length, 262.5)
        self.assertAlmostEqual(r.bars_by_length, 262.5 / 144)
        self.assertEqual(r.parts_per_bar, 54)
        self.assertEqual(r.bars, 2)
        self.assertEqual(r.full_bars, 1)
        self.assertEqual(r.last_bar_parts, 46)
        self.assertAlmostEqual(r.drop_per_bar, 144 - 54 * 2.625)
        self.assertAlmostEqual(r.last_bar_leftover, 144 - 46 * 2.625)

    def test_long_parts_need_more_bars_than_length_alone(self):
        # 5 parts at 50.125 = 250.625 in, which is 1.74 bars by length,
        # but only 2 whole parts come out of each 144 in bar.
        r = hc.bars(50, 0.125, 5, 144)
        self.assertEqual(r.bars_by_length_rounded, 2)
        self.assertEqual(r.parts_per_bar, 2)
        self.assertEqual(r.bars, 3)
        self.assertEqual(r.last_bar_parts, 1)
        self.assertEqual(r.full_bars, 2)

    def test_exact_fit_is_not_lost_to_rounding(self):
        # 1.1 + 0.1 is 1.2000000000000002 in floating point, so 144 / 1.2 comes out
        # as 119.99999999999999 and 240 parts as 2.0000000000000004 bars.
        r = hc.bars(1.1, 0.1, 240, 144)
        self.assertEqual(r.parts_per_bar, 120)
        self.assertEqual(r.bars, 2)
        self.assertEqual(r.full_bars, 2)
        self.assertEqual(r.bars_by_length_rounded, 2)
        self.assertAlmostEqual(r.drop_per_bar, 0, places=9)

    def test_one_part_and_a_part_longer_than_the_bar(self):
        one = hc.bars(6, 0.125, 1, 144)
        self.assertEqual(one.bars, 1)
        self.assertEqual(one.full_bars, 0)
        self.assertEqual(one.last_bar_parts, 1)
        too_long = hc.bars(150, 0.125, 3, 144)
        self.assertFalse(too_long.fits)
        self.assertIsNone(too_long.bars)

    def test_metric(self):
        r = hc.bars(60, 3, 500, 3000)
        self.assertAlmostEqual(r.min_length, 31500)
        self.assertEqual(r.parts_per_bar, 47)
        self.assertEqual(r.bars, 11)
        self.assertEqual(r.last_bar_parts, 30)


if __name__ == "__main__":
    unittest.main()
