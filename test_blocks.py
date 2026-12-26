# # ============================================================
# # ORIGINAL SOFTWARE
# #
# # Creator: Randy Vickers
# # Software Architect: Randy Vickers
# # Copyright (c) 2026 Randy Vickers
# #
# # License: MIT (see the LICENSE file)
# # PlainSight is distributed under the MIT License, permitting use,
# # modification, redistribution, and commercial application, subject to
# # preservation of the original copyright and license notices.
# # ============================================================
"""Building-block explanations: true summaries for common shapes, no claim for traps.

The test sets in bench/ carry their expected answers in comments, so each file is
analyzed from a copy with comments removed.
"""

import re
import tempfile
import unittest
from pathlib import Path

from analyze import analyze

BENCH = Path(__file__).parent / "bench"


def summaries(path):
    lines = [l for l in path.read_text().splitlines() if not l.strip().startswith("//")]
    with tempfile.TemporaryDirectory() as d:
        copy = Path(d) / path.name
        copy.write_text("\n".join(lines) + "\n")
        result = analyze(copy, Path(d))
    return {f["name"]: f for f in result["functions"]}


EXPECT = {
    "holdout/holdout.cpp": {
        "paid_count": "Counts the orders whose “paid” flag is set",
        "how_many": "Counts how many items in v are equal to x",
        "above": "Counts the values greater than limit",
        "revenue": "Adds up the amount of all the orders",
        "paid_items": "Adds up the items of the orders whose “paid” flag is set",
        "smallest": "Returns the smallest value in the list. It starts from the first one",
        "biggest": "Returns the largest value in v",
        "any_unpaid": "Returns true if any order has its “paid” flag not set",
        "all_paid": "Returns true only if every order has its “paid” flag set",
        "has_name": "Returns true if n is in names",
        "order_by_id": "Finds the first order whose id equals id and returns a pointer to it",
        "price_of": "Looks up name in prices and returns the stored value, or -1",
        "volume": "Keeps v between 0 and 11",
        "pct": "Keeps p between 0 and 100",
        "speed": "Keeps s between 0 and 120",
        "letter": "“F” for 59 and below, “D” for 60 through 69, “C” for 70 through 79, “B” for 80 through 89, and “A” for 90 and above",
        "shipping": "10 below 20, 5 from 20 to just under 50, and 0 for 50 or more",
    },
    "holdout/final-check.cpp": {
        "long_books": "Counts the books whose pages is greater than 300",
        "shelf_value": "Adds up the price of all the books",
        "any_loaned": "Returns true if any book has its “loaned” flag set",
        "thickest": "Returns the largest pages among the books, or 0",
        "position": "Finds the first book whose title equals t and returns its position",
        "sensor": "Keeps c between -40 and 50",
        "fare_class": "0 below 18, 1 for 18 through 64, 2 for 65 and above",
        "cheapest": "Returns the smallest price among the books. It starts from the first one",
        "nick": "Looks up who in m and returns the stored value, or “unknown”",
        "not_min": "Returns the largest value in the list",
    },
    "challenge/fresh-3.cpp": {
        "find_by_email": "Finds the first user whose email equals e and returns a pointer to it",
        "contains": "Returns true if x is in v",
        "count_active": "Counts the users whose “active” flag is set",
        "total_age": "Adds up the age of all the users",
        "oldest": "Returns the largest age among the users, or 0",
        "clamp_0_100": "Keeps p between 0 and 100",
        "clamp_std": "Keeps p between 0 and 100",
        "price_band": "0 below 10, 1 from 10 up to 50, 2 from above 50 up to 100, and 3 above 100",
    },
}

TRAPS = {
    "holdout/holdout.cpp": ["product", "not_count", "last_paid", "first_paid", "bad_clamp", "bad_ladder", "off_by_one", "sneaky_lookup"],
    "holdout/final-check.cpp": ["sum_indexes", "count_both", "only_first", "bad_sensor"],
    "challenge/fresh-3.cpp": ["not_a_clamp", "ladder_trap", "find_ci", "find_second"],
    "challenge/fresh-2.cpp": ["must_stop_wrong_flag", "must_stop_no_early", "clamp_wrong_dir"],
    "challenge/variations.cpp": ["min_wrong", "find_last", "find_reversed", "find_zero_fail", "grade_fall"],
}

CLAIM = re.compile(r"^(Counts|Adds up|Returns the (largest|smallest)|Returns true (if any|only if every)|Finds the|Keeps|Sorts|Looks up)")


class Blocks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.found = {name: summaries(BENCH / name) for name in set(EXPECT) | set(TRAPS)}

    def test_expected_summaries(self):
        for name, cases in EXPECT.items():
            for fn, phrase in cases.items():
                with self.subTest(file=name, function=fn):
                    self.assertIn(phrase, self.found[name][fn]["summary"])

    def test_traps_get_no_claim(self):
        for name, fns in TRAPS.items():
            for fn in fns:
                with self.subTest(file=name, function=fn):
                    f = self.found[name][fn]
                    self.assertIsNone(f.get("block"))
                    self.assertNotRegex(f["summary"], CLAIM)

    def test_a_single_return_is_said_once(self):
        """Project reports once read "Returns Return true if …, otherwise return false."."""
        source = """struct S { int n; void stop(); bool ok() const; int pick(int a) const; };
void S::stop() { return; }
bool S::ok() const { return n > 0; }
int S::pick(int a) const { return a > n ? a : n; }
bool yes() { return true; }
"""
        with tempfile.TemporaryDirectory() as d:
            file = Path(d) / "returns.cpp"
            file.write_text(source)
            said = {f["name"]: f["summary"] for f in analyze(file, Path(d))["functions"]}
        self.assertEqual(said["ok"], "Returns true if this object’s n is greater than 0, otherwise false.")
        self.assertEqual(said["pick"], "Returns a if a is greater than this object’s n, otherwise this object’s n.")
        self.assertEqual(said["yes"], "Returns true.")
        self.assertEqual(said["stop"], "Leave this function")
        meter = Path(__file__).parent / "fixtures" / "project" / "meter.cpp"
        for f in analyze(meter, meter.parent)["functions"]:
            self.assertNotRegex(f["summary"], r"(?i)\breturns? (?:leave|returns?)\b")


if __name__ == "__main__":
    unittest.main()
