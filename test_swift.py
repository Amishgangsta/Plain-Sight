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
"""The Swift reader."""
import unittest

import analyze_code, filetypes
from language_checks import checks

EXPECTED = {
    "Definitions": ["Use the module Foundation", "Define the set of choices ShopError, based on Error", "Define the structure Item",
                    "Define what a type must offer to count as Sellable", "Define the class Shop, based on Sellable (no class may build on it)", "Add to the type Shop",
                    "All objects of the class share tax, starting as 0.19", "Each object has count (Int), starting as 0 (it may change later)"],
    "Item.isAvailable": ["Return whether count is greater than 0"],
    "Shop.add": ["Unless item’s count is greater than 0 and item’s name is not empty", "Leave this function", "Set the entry at item’s name in items to item"],
    "Shop.sell": ["Unless the entry at name in items has a value, called item from here on", "Stop Shop.sell and raise ShopError.unknownItem",
                  "Subtract 1 from item’s count"],
    "Shop.price": ["Return item’s price times (1 plus Shop’s tax)"],
    "Shop.describe": ["Choose a case using count", "Case the numbers from 1 to 5", "If no case matches"],
    "Shop.restock": ["For each name in names, only where the entry at name in items is set"],
    "Program.main": ["Set shop to a new Shop using owner: \"Ada\"", "Repeat once for each of the numbers from 0 to just before 3",
                     "If the preceding steps raise ShopError.soldOut, holding anything (called name), handle it here",
                     "If shop’s owner has a value, called owner from here on"],
}
SHAPES = [(1, 20, [0], "f({})"), (2, 20, [0, 0], "f({}, {})"), (2, 10, [10, 11], "{} + {}"), (2, 10, [10, 11], "{} - {}"), (2, 12, [12, 13], "{} * {}"),
          (2, 7, [8, 8], "{} > {}"), (2, 4, [4, 5], "{} && {}"), (2, 3, [3, 4], "{} || {}"), (2, 8, [9, 8], "{} ?? {}"), (3, 2, [3, 2, 2], "{} ? {} : {}"),
          (2, 20, [20, 0], "{}[{}]"), (2, 20, [20, 0], "{}.m({})"), (1, 20, [20], "{}.k"), (1, 14, [15], "-{}"), (1, 14, [15], "!{}"),
          (2, 20, [0, 0], "[{}, {}]"), (2, 20, [0, 0], "({}, {})"), (1, 20, [0], "String({})"), (1, 20, [0], "f(a: {})"),
          (2, 20, [0, 0], "Thing({}, {})"), (1, 20, [0], "max({}, 1)")]

Common = checks("swift", "swift", expected=EXPECTED, links=("Shop.sell", "Shop.price"), shapes=SHAPES, around=("func t() {", "x = {}", "}"),
                good="func f%d(_ a: Int) -> Int {\n    return a + %d\n}\n", bad="func ( {{{ ;\n",
                deep=("let a = ", "[", "1", "]", "\n", "if a {\n"))


class Swift(unittest.TestCase):
    def said(self, code, inside=True):
        text = "func t() {\n" + code + "\n}\n" if inside else code
        report = analyze_code.analyze(text.encode(), filetypes.LANGUAGES["swift"], "t")
        self.assertEqual(report["build"]["faults"], [])
        rows = [x["body"] for f in report["functions"] if not inside or f["name"] == "t" for x in f["rows"]]
        return rows

    def one(self, code, sentence):
        self.assertEqual(self.said(code), [sentence], code)

    def test_a_value_inside_another_keeps_its_own_words(self):
        self.assertEqual(self.said("x = a.map(b.map(c))"), ["Set x to a with its content changed by (b with its content changed by c)"])
        self.assertEqual(self.said("x = a.map(b).map(c)"), ["Set x to a with its content changed by b with its content changed by c"])

    def test_order_of_signs(self):
        self.one("x = a > 0 && !b.isEmpty", "Set x to whether a is greater than 0 and b is not empty")
        self.one("x = a ?? 0 > 1", "Set x to whether a or, if that is missing, 0 is greater than 1")
        self.one("x = a + b.c", "Set x to a plus b’s c")
        self.one("x = (a + b).c", "Set x to c of (a plus b)")
        self.one("x = a + f(b)", "Set x to a plus the result of calling f with b")

    def test_leading_not(self):
        self.one("x = !a.b()", "Set x to whether the result of calling b on a is not true")
        self.one("x = (!a).b()", "Set x to the result of calling b on (a is not true)")

    def test_a_sign_in_front_takes_one_value(self):
        self.one("x = -a + b", "Set x to negative a plus b")
        self.one("x = -(a + b)", "Set x to negative (a plus b)")
        self.one("x = a ? b : c ? d : e", "Set x to b if a is true, otherwise d if c is true, otherwise e")

    def test_type_names_and_generics(self):
        self.one('x = URL(string: a)', "Set x to a new URL using string: a")
        self.one("x = f(Box<Int>.self)", "Set x to the result of calling f with the type Box")

    def test_return_alone_on_its_line(self):
        self.assertIn('Return "b"', self.said('func g() -> String {\n    return\n        "b"\n}\n', False))

    def test_a_line_opening_with_a_comparison_is_not_guessed(self):
        rows = self.said("let v = a\n    < b")
        self.assertTrue(rows and all(r.startswith("Not explained") for r in rows), rows)

    def test_two_tests_in_a_row(self):
        self.one("x = a > 0 && b < 1", "Set x to whether a is greater than 0 and b is less than 1")

    def test_optionals(self):
        self.assertEqual(self.said("if let y = x { }")[0], "If x has a value, called y from here on")
        self.assertEqual(self.said("guard let x else { return }")[0], "Unless x has a value")
        self.one("x = a!", "Set x to a, stopping the program if it is missing")
        self.one("x = a?.b", "Set x to a’s b, if available")
        self.one("x = a as? Int", "Set x to a as a Int, or nothing if it is something else")

    def test_errors_and_tries(self):
        self.one("try? save()", "Call save, or nothing if that fails")
        self.one("try! save()", "Call save, stopping the program if that fails")
        self.one("try save()", "Call save, handing any error on to the caller")

    def test_defer(self):
        self.assertEqual(self.said("defer { close() }"), ["When this function ends, however it ends: Call close"])
        self.assertEqual(self.said("if a {\ndefer { close() }\n}")[1], "When this part ends, however it ends, do the steps below")

    def test_labels_and_text(self):
        self.one("move(from: a, to: b)", "Call move with from: a and to: b")
        self.one('x = "Hi \\(name)!"', "Set x to the text \"Hi \" then name then \"!\"")

    def test_closures(self):
        self.one("x = a.map { $0 * 2 }", "Set x to a with its content changed by a small function that gives the first value handed in times 2")
        self.one("x = a.map(\\.name)", "Set x to a with its content changed by the path to name")
        self.assertIn("Set x to name of each item of a", self.said("let a: [Item] = []\nx = a.map(\\.name)"))

    def test_switch_goes_on_only_when_told(self):
        rows = self.said("switch a {\ncase 1: fallthrough\ncase 2: b()\ndefault: break\n}")
        self.assertEqual(rows, ["Choose a case using a", "Case 1", "Go on into the next case", "Case 2", "Call b", "If no case matches", "Leave this case"])

    def test_value_of_a_function(self):
        rows = self.said("func f() -> Int {\n    a + 1\n}\nfunc g() {\n    h()\n}\n", False)
        self.assertIn("Return a plus 1", rows)
        self.assertIn("Call h", rows)

    def test_build_switches(self):
        rows = self.said("#if DEBUG\nlet a = 1\n#else\nlet a = 2\n#endif\n", False)
        self.assertEqual(rows, ["Only when the program is built with DEBUG: line 2", "Set a to 1", "Otherwise: line 4", "Set a to 2"])

    def test_a_sign_of_its_own_is_not_guessed(self):
        self.one("x = a |> b", "Set x to the result of the sign |> between a and b")
        for code in ("x = a |> b |> c", "x = a |> b + c"):
            self.assertIn("code", self.said(code)[0], code)

    def test_functions_with_a_capital_are_not_new_objects(self):
        self.one("x = CGRectMake(a, b, c, d)", "Set x to the result of calling CGRectMake with a, b, c and d")
        self.one("x = CGRect(a)", "Set x to a new CGRect using a")
        self.one("UIGraphicsEndImageContext()", "Call UIGraphicsEndImageContext")

    def test_checks_of_a_test(self):
        self.one("XCTAssertEqual(a, b)", "Check that a equals b")
        self.one("XCTAssertNil(a)", "Check that a is not set")
        self.one("XCTFail()", "Record that the test has failed")
        self.one("#expect(a == 1)", "Check that a equals 1")
        self.one("try #require(a == 1)", "Stop the test unless a equals 1")
        self.one("let x = try #require(a)", "Set x to a, stopping the test if it is missing")
        self.one("let x = try XCTUnwrap(a)", "Set x to a, stopping the test if it is missing")

    def test_what_may_be_missing_has_no_items(self):
        for code in ("func t(_ name: String?) {\n x = name.map { $0 }\n}", "func t() {\n x = load().map { $0 }\n}"):
            self.assertIn("with its content changed by", " ".join(self.said(code, False)), code)
        self.assertIn("with each item changed by", " ".join(self.said("func t(_ name: [String]) {\n x = name.map { $0 }\n}", False)))

        said = self.said("struct S {\n var items: [Int]\n func f() {\n  x = self.items.map { $0 }\n }\n}", False)
        self.assertIn("with each item changed by", " ".join(said))

    def test_how_a_function_holds_on_to_things(self):
        self.one("x = { [weak self] in 1 }", "Set x to a small function that gives 1, without keeping this object alive")
        self.one("x = { [unowned self] in 1 }", "Set x to a small function that gives 1, without keeping this object alive but counting on it being there")
        self.one("x = { [client] in 1 }", "Set x to a small function that gives 1, keeping client as it is now")

    def test_compiler_notes_and_conditions(self):
        self.one("x = unsafe a + b", "Set x to a plus b")
        self.one('x = "unsafe move"', 'Set x to "unsafe move"')
        for code in ("if let x = try await f(a) {\n g()\n}", "if let x = try? await f(a) {\n g()\n}"):
            said = self.said(code)
            self.assertFalse([x for x in said if x.startswith("Not explained") or "code" in x], said)
            self.assertIn("handing any error" if "try " in code else "or nothing if that fails", said[0])

    def test_an_entry_of_a_list_is_not_a_call(self):
        self.one("x = parts[0].trimmed().lowercased()", "Set x to the result of calling trimmed on item 0 of parts, then lowercased")

    def test_a_case_in_a_condition(self):
        said = self.said("if case .x(reason: .y) = a! {\n g()\n}")
        self.assertEqual(said[0], "If (a, stopping the program if it is missing) fits the pattern .x, holding reason: .y")

    def test_self_handed_to_a_function(self):
        self.one("g { (self, v) in v }", "Call g with a small function: given this object and v, it gives v")

    def test_a_dot_value_before_a_sign(self):
        self.one("x = .pi / 2.0", "Set x to .pi divided by 2.0")
        self.one("x = -.pi / 2", "Set x to negative .pi divided by 2")
        self.one("a.rotated(by: .pi / -2.0)", "Call rotated on a with by: (.pi divided by negative 2.0)")
        for code in ("f(.a + 1)", "f(.max - x)", "f(.f ?? g)", "x = .pi * r > 1 ? a : b"):
            said = self.said(code)[0]
            self.assertFalse([w for w in (" + ", " - ", " ?? ", " * ") if w in said], said)

    def test_every_other_system(self):
        said = self.said("if #available(iOS 18.0, macOS 15.0, *) {\n g()\n}")
        self.assertEqual(said[0], "If the system is new enough for iOS 18.0, macOS 15.0")

    def test_a_question_used_as_a_value(self):
        self.one("x = a.isEmpty == false", "Set x to whether a is not empty")
        self.one("try #require(a.isEmpty == false)", "Stop the test unless a is not empty")
        self.one("XCTAssertEqual(a.isEmpty, true)", "Check that a is empty")
        self.one("XCTAssertEqual(false, a.isEmpty)", "Check that a is not empty")
        for code in ("x = a.isEmpty == b", "x = n + a.isEmpty", 'x = "s" + a.isEmpty', 'x = "s \\(a.isEmpty)"', "x = a.isEmpty as Any",
                     "d[a.isEmpty] = 1", "x += a.isEmpty", "XCTAssertNotEqual(a.isEmpty, b)", "x = a?.isEmpty == false"):
            self.assertIn("whether a is empty", self.said(code)[0], code)

        self.one("x = a?.isEmpty == false", "Set x to whether (whether a is empty, if available) equals false")

    def test_setting_a_value_that_may_be_missing(self):
        self.one("q?.isHidden = true", "Set q’s isHidden to true, if available")
        self.one("x = { v in q?.n = v }", "Set x to a small function: given v, it does this: set q’s n to v, if available")

    def test_new_kinds_of_lines(self):
        whole = ('import A\npublic import B\n@freestanding(expression) public macro X(_ a: Int) = #externalMacro(module: "M", type: "T")\n'
                 '@Controller private struct S {\n    #Wrap(using: a) {\n        func me() { g() }\n    }\n}\n'
                 'func f() -> String {\n    return "\\(a)-\\(b)/*"\n}\nfunc h() -> String {\n    return "*/\\(c)"\n}\n')
        report = analyze_code.analyze(whole.encode(), filetypes.LANGUAGES["swift"], "t")
        said = [x["body"] for f in report["functions"] for x in f["rows"]]
        self.assertFalse([x for x in said if x.startswith("Not explained")], said)
        self.assertIn("Use the shortcut Wrap with “using: a”", said)

    def test_what_cannot_be_read_is_not_guessed(self):
        report = analyze_code.analyze(b"func t() {\n    _ = consume a\n}\n", filetypes.LANGUAGES["swift"], "t")
        rows = [x for f in report["functions"] if f["name"] == "t" for x in f["rows"]]
        self.assertTrue(any(x["body"].startswith("Not explained") for x in rows), rows)


if __name__ == "__main__":
    unittest.main()
