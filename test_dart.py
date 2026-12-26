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
"""Tests for the Dart rules."""
import unittest

import analyze_code, filetypes
from language_checks import checks
from test_sentences import CALLS, PARTS, SUMS, WORDS

Common = checks(
    "dart", "dart",
    once=r"(?m)^import .*\n",
    expected={
        "Definitions": ['Use everything from "dart:async"', 'Use max from "dart:math"', "The fixed value taxRate is 0.2", "Define the class Item",
                        "Each object has name (String)", "Define how a new Item is set up", "Define what reading isLow gives",
                        "Define the class OutOfStock, based on Exception", "The choices are cash and card"],
        "Item.priceWithTax": ["Return price times (1 plus taxRate)"],
        "Shop.find": ["If item’s name equals name", "Return item"],
        "Shop.sell": ["Set item to the result of calling find with name", 'Stop Shop.sell and raise a new OutOfStock using the text "No item called " then name',
                      "Subtract count from item’s stock", "Set the entry at name in sold to (the entry at name in sold or, if that is missing, 0) plus count",
                      "Case Payment.cash"],
        "Shop.save": ['Wait for: the result of calling write on storage with "shop.txt" and the items of items joined with "\\n"'],
        "main": ["Set shop to a new Shop", 'Call add on shop with a new Item using "apple", 0.5 and stock set to 10',
                 "If the preceding steps raise OutOfStock (called e), handle it here", "Set biggest to the largest of total and 10"],
    },
    links=("main", "Shop.sell"),
    good="int f%d(int a) {\n  return a + %d;\n}\n",
    bad="int g( {{{ ;\n",
    deep=("void f() { x = ", "(", "1", ")", "; }", "if (a) {\n"),
    shapes=CALLS + SUMS + PARTS + [(2, 4, [4, 5], "{} && {}"), (2, 3, [3, 4], "{} || {}"), (3, 1, [2, 1, 1], "{} ? {} : {}"),
        (1, 20, [0], "Thing({})"), (2, 20, [0, 0], "Thing({}, {})"), (2, 20, [0, 0], "[{}, {}]"), (2, 20, [0, 0], "f({}, w: {})"),
        (1, 1, [1], "(q) => {}"), (1, 20, [20], "{}!"), (2, 2.5, [2.5, 2.6], "{} ?? {}"), (2, 11, [12, 13], "{} ~/ {}"), (1, 14, [15], "await {}"),
        (2, 20, [20, 0], "{}.split({})"), (1, 20, [20], "{}.length")],
    around=("void t() {", "x = {};", "}"))


def said(code):
    """Every sentence about some code, as one list."""
    report = analyze_code.analyze((code + "\n").encode(), filetypes.LANGUAGES["dart"], "t")
    assert not report["build"]["faults"], report["build"]["faults"]
    return [row["body"] for f in report["functions"] for row in f["rows"]]


class Special(unittest.TestCase):
    def one(self, statement, expected):
        self.assertIn(expected, said("void f() {\n" + statement + "\n}"))

    def test_signs_are_joined_the_way_dart_reads_them(self):
        self.one("x = a - b + c;", "Set x to a minus b plus c")
        self.one("x = a - (b + c);", "Set x to a minus (b plus c)")
        self.one("x = a && b || c;", "Set x to whether (a is true and b is true) or c is true")
        self.one("x = a && (b || c);", "Set x to whether a is true and (b is true or c is true)")
        self.one("x = a && b ? c : d;", "Set x to c if a is true and b is true, otherwise d")

    def test_two_types_are_not_two_comparisons(self):
        self.one("x = t.widget<M>(\n k,\n );", "Set x to the result of calling widget<M> on t with k")
        self.one("x = S<U>(a: 1);", "Set x to a new S<U> using a set to 1")

    def test_new_objects_and_calls(self):
        self.one("x = const Duration(seconds: 1);", "Set x to a new Duration using seconds set to 1")
        self.one("x = Theme.of(c);", "Set x to the result of calling of on Theme with c")
        self.one("x = make(1);", "Set x to the result of calling make with 1")

    def test_missing_values(self):
        self.one("a?.run();", "If a is set: call run on a")
        self.one("x ??= y;", "If x is missing, set it to y")
        self.one("x = [?a, b];", "Set x to the list a (if there is one) and b")

    def test_cascade_works_on_one_object(self):
        rows = said("void f() {\n  list\n    ..add(1)\n    ..size = 2;\n}")
        for row in ("Do the steps below on list", "Call add on it with 1", "Set size of it to 2"):
            self.assertIn(row, rows)

    def test_set_state(self):
        rows = said("void f() {\n  setState(() {\n    n++;\n  });\n}")
        self.assertIn("Do the steps below, then draw this part of the screen again", rows)
        self.assertIn("Increase n by one", rows)

    def test_a_widget_tree_has_a_row_for_each_part(self):
        rows = said("w() {\n  return Column(\n    mainAxisSize: size,\n    children: [\n      Text('a'),\n      Text(\n        'b',\n      ),\n    ],\n  );\n}")
        self.assertIn('Entry: a new Text using "a"', rows)
        self.assertIn("mainAxisSize set to size", rows)

    def test_patterns(self):
        self.one("final (a, b) = p;", "Take the items a and b, in this order, from p")
        self.one("final Point(:x, y: other) = p;", "Set other to p’s y")
        self.one("x = switch (v) { > 0 => 1, _ => 2 };", "Case anything greater than 0")

    def test_constructors(self):
        rows = said("class A extends B {\n  A(this.x, int y) : z = y, super(y);\n}")
        for row in ("Store the supplied x in this object", "Set this object’s z to y", "Start with the setup of the class this one is based on, using y"):
            self.assertIn(row, rows)

    def test_texts(self):
        self.one("x = 'a $b ${c + 1}';", 'Set x to the text "a " then b then " " then (c plus 1)')
        self.one("x = 'a' 'b';", 'Set x to "ab"')

    def test_imports(self):
        self.assertIn('Use everything from "a.dart" (called b here). It is loaded only when asked for', said("import 'a.dart' deferred as b;"))
        self.assertIn('Use everything from "a.dart", except C', said("import 'a.dart' hide C;"))

    def test_shorthand_and_start(self):
        self.one("x = .red;", "Set x to .red")
        report = analyze_code.analyze(b"void main() {\n}\n", filetypes.LANGUAGES["dart"], "t")
        self.assertTrue(any(f.get("start") for f in report["functions"]))

    def test_items_set_together(self):
        self.assertEqual(said("void f() {\n(a, b) = await g();\n(p, q) = (q, p);\n}")[1:],
                         ["Set a and b, in this order, to the items of the result of waiting for the result of calling g",
                          "Set p and q, in this order, to the items of a group with q and p"])

    def test_a_library_without_a_name(self):
        self.assertEqual(said("@JS()\nlibrary;\n\nimport 'x.dart';\n\nResponse? r;\n"),
                         ["Mark the definition below with JS", "This file is a library of its own", "Use everything from \"x.dart\"", "Declare r as Response?"])

    def test_a_declaration_in_a_file_with_unread_parts(self):
        rows = said("void f() {\n  String? pin;\n  Foo q;\n}\nvoid g() {\n  a b c ( d;\n}")
        self.assertIn("Declare pin as String?", rows)
        self.assertIn("Declare q as Foo", rows)

    def test_what_is_not_understood_is_marked(self):
        for code in ("(x: p, y: q) = r;", "x = #[];"):
            rows = said("void f() {\n" + code + "\n}")
            self.assertTrue(any(r.startswith("Not explained") for r in rows), rows)
            self.assertFalse(any(r.startswith("Set ") for r in rows), rows)

    def test_text_in_another_language_does_not_stop_the_reader(self):
        """A rule that breaks is reported as "A rule failed", never silently: there must be none."""
        for text in ("The sea is calm to-night.\nThe tide is full, the moon lies fair\nUpon the straits; on the French coast the light\n",
                     "def f(a, b):\n    return a if b else {x: y for x in a}\n", "SELECT a, b FROM t WHERE c = 'x';\n", "<a href='x'>y</a>\n", "String? a b; List<int"):
            report = analyze_code.analyze(text.encode(), filetypes.LANGUAGES["dart"], "t")
            self.assertEqual(report["build"].get("faults") or [], [], text)

    def test_template_marks_are_not_guessed(self):
        rows = said("{{#a}}{{> b }}{{/a}}")
        self.assertTrue(rows and all(r.startswith("Not explained") for r in rows), rows)


if __name__ == "__main__":
    unittest.main()
