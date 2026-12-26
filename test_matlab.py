# ============================================================
# ORIGINAL SOFTWARE
#
# Creator: Randy Vickers
# Software Architect: Randy Vickers
# Copyright (c) 2026 Randy Vickers
#
# License: MIT (see the LICENSE file)
# PlainSight is distributed under the MIT License, permitting use,
# modification, redistribution, and commercial application, subject to
# preservation of the original copyright and license notices.
# ============================================================
"""MATLAB: the tests every language passes, and what is special in MATLAB."""
import unittest

import analyze_code, filetypes, test_sentences
from language_checks import checks

Common = checks(
    "matlab", "m",
    expected={
        "Top-level code": ["Forget all stored values", "Set prices to the list 2.5, 3.0 and 4.25", "Set all entries of stock’s count as one column to 10",
                           "For each k from 1 to the number of items in orders", "Skip to the next loop round", "Draw stock’s count as a line chart, with the style \"o-\"",
                           "Set with_tax to a small function: given x, it gives x times 1.19", "Set best to the largest of taxed. Set where to where it stands"],
        "sell": ["Set stock’s sold to stock’s sold plus 1"],
        "report": ["If low is empty", "Case 1 or 2", "If no case matches"],
        "save_total": ["Try the following steps", "If fid equals negative 1", "If the preceding steps raise an error (called problem), handle it here", "Leave this function"],
    },
    links=("Top-level code", "sell"),
    good="function r = f%d(a)\n  r = a + %d;\nend\n",
    bad="function ( {{ ;\n",
    deep=("x = ", "(", "1", ")", ";", "if a\n"),
    shapes=test_sentences.CALLS + test_sentences.SUMS + [
        (2, 20, [20, 0], "s.m({}, {})"), (1, 12.5, [13], "-{}"), (1, 14, [15], "~{}"), (1, 20, [20], "{}'"),
        (2, 4, [4, 5], "{} && {}"), (2, 3, [3, 4], "{} || {}"), (2, 12, [12, 13], "{} .* {}"), (2, 12, [12, 13], "{} ./ {}"), (2, 13, [14, 21], "{}^{}"),
        (2, 20, [0, 0], "[{}, {}]"), (2, 9, [10, 10], "{}:{}"), (1, 20, [0], "sum({})"),
        (1, 20, [0], "numel({})"), (2, 20, [0, 0], "max({}, {})"), (2, 20, [0, 0], "strsplit({}, {})"), (1, 20, [0], "zeros({})"), (2, 20, [0, 0], "zeros({}, {})")],
    around=("", "x = {};", ""),
)


def said(code):
    report = analyze_code.analyze(code.encode(), filetypes.LANGUAGES["matlab"], "t")
    assert report["build"]["faults"] == [], report["build"]["faults"]
    return [x["body"] for f in report["functions"] for x in f["rows"]]


class Matlab(unittest.TestCase):
    def check(self, code, *wanted):
        self.assertEqual(said(code), list(wanted), code)

    def inside(self, code, wanted, params="a, b"):
        self.assertEqual(said(f"function t({params})\n{code}\nend\n"), wanted, code)

    def test_a_value_is_shown_without_a_semicolon(self):
        self.check("x = 1;", "Set x to 1")
        self.check("x = 1", "Set x to 1, and show it")

    def test_an_entry_or_a_call(self):
        self.check("x = [1 2];\ny = x(2);", "Set x to the list 1 and 2", "Set y to item 2 of x")
        self.check("y = q(2);", "Set y to what q gives for 2")  # a script: q may come from elsewhere
        self.inside("y = q(2);", ["Set y to the result of calling q with 2"])
        self.inside("y = a(b);", ["Set y to what a gives for b"])  # handed in: a list or a function
        self.inside("g = @(v) v;\ny = g(a);", ["Set g to a small function: given v, it gives v", "Set y to the result of calling g with a"])

    def test_picking_out_parts(self):
        self.inside("y = a(end);\ny = a(end-1);\ny = a(:, 2);\ny = a(1, :);\ny = a(a > 3);\ny = a{2};",
                    ["Set y to the last entry of a", "Set y to the entry at (the last position minus 1) in a", "Set y to column 2 of a",
                     "Set y to row 1 of a", "Set y to the entries of a where a is greater than 3", "Set y to what is in cell 2 of a"])

    def test_growing_and_removing(self):
        self.inside("a(end+1) = b;\na(2) = [];\na(a == 0) = [];",
                    ["Add b to the end of a", "Remove item 2 of a", "Remove the entries of a where a equals 0"])

    def test_matrix_or_entry_by_entry(self):
        self.inside("y = a * b;\ny = a .* b;\ny = 2 * a;\ny = 1./a;",
                    ["Set y to the matrix product of a and b", "Set y to a times b, entry by entry", "Set y to 2 times a", "Set y to 1 divided by a, entry by entry"])

    def test_brackets_keep_the_order(self):
        self.inside("y = (a + b) * 2;\ny = a + b * 2;", ["Set y to (a plus b) times 2", "Set y to a plus b times 2"])

    def test_negations(self):
        self.inside("if ~isempty(a) && ~b, end", ["If a is not empty and b is not true"])
        self.inside("if ~a == b, end\nif ~(a == b), end", ["If (a is not true) equals b", "If a is not equal to b"])

    def test_several_results(self):
        self.inside("[~, i] = max(a);\n[r, c] = size(a);", ["Set i to the position of the largest of a", "Set r to the number of rows and c to the number of columns of a"])

    def test_commands(self):
        self.check("hold on\nclose all\nclc", "Keep what is already drawn and add to it", "Close all chart windows", "Clear the command window")

    def test_octave_spellings(self):
        self.check("x = 1;\nx += 2;\nif x != 3 # check\nendif", "Set x to 1", "Add 2 to x", "If x is not equal to 3")

        self.check("x = 1;\nx++;\nx--;", "Set x to 1", "Add 1 to x", "Subtract 1 from x")

    def test_do_until(self):
        self.check("do\n  x = 1;\n  do\n    y = 2;\n  until (y > 2)\nuntil x > 5 % enough\nw = 3;",
                   "Do the steps below, and repeat them until x is greater than 5", "Set x to 1", "Do the steps below, and repeat them until y is greater than 2",
                   "Set y to 2", "Set w to 3")
        self.inside("do\n  a = 1;\nuntil a", ["Do the steps below, and repeat them until a is true", "Set a to 1"])

    def test_unwind_protect(self):
        self.check("unwind_protect\n  a = 1;\nunwind_protect_cleanup\n  b = 2;\nend_unwind_protect",
                   "Do the following steps; whatever happens, the steps for the end are done as well", "Set a to 1", "At the end, whatever happened before", "Set b to 2")

    def test_words_standing_alone(self):
        self.check("clf\nbdclose all\nprofile on\nmdl_puma560", "Clear the chart window", "Run the command bdclose with \"all\"", "Run the command profile with \"on\"",
                   "Run mdl_puma560, or show it if it is a value")

    def test_powers(self):
        self.check("y = -x^2;", "Set y to negative (the matrix power of x to 2)")
        self.check("y = (-x)^2;", "Set y to the matrix power of (negative x) to 2")
        self.check("y = -3^2;", "Set y to negative (3 to the power of 2)")
        self.check("y = 2^3^2;", "Set y to (2 to the power of 3) to the power of 2")
        self.check("y = a^b';", "Set y to (the matrix power of a to b) with rows and columns swapped (imaginary parts with the opposite sign)")
        self.check("y = x.^2.^y;", "Set y to (x to the power of 2, entry by entry) to the power of y, entry by entry")

    def test_masks_texts_and_calls(self):
        self.check("d(isinf(d)) = NaN;", "Set the entries of d where d is infinite to not a number")
        self.check("x = {['one']};", "Set x to the cell list of \"one\"")
        self.check("z = [a-b 2];", "Set z to the list (a minus b) and 2")
        self.inside("a.verifyEqual(b, 1);", ["Call verifyEqual on a with b and 1"])

    def test_what_is_not_known_is_said_so(self):
        for code in ("unwind_protect", "do\nx = 1;", "syms x(t)"):
            self.assertIn("Not explained", " ".join(said(code)), code)

    def test_a_class(self):
        self.check("classdef Shop < handle\n  properties\n    Name = 'x'\n  end\nend\n",
                   "Define the class Shop, based on handle. Copies of its objects all refer to the same object", "What each object of Shop holds",
                   "Each object has Name. If not given, it is \"x\"")


if __name__ == "__main__":
    unittest.main()
