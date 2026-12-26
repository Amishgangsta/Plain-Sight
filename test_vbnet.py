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
"""Visual Basic .NET: the tests every language passes, and what is special or easy to get wrong."""
import unittest

import analyze_code, filetypes
from language_checks import checks

Common = checks("vbnet", "vb", expected={
    "Definitions": ["Require every change from one type of value to another to be written out", "Use everything from System", "Use System.IO (called IO here)",
                    "The code below belongs to TeaShop", "Every IStock must offer the function Count(name), giving Integer", "The choice Small, stored as 1",
                    "Define the class Shop, based on IStock. Marked as: open to all code", "The fixed value Tax is 0.19. Marked as: only for this class", "Each object has Owner (String), starting as \"Ada\". Marked as: open to all code"],
    "Shop.Add": ["If name is missing or empty or price is at most 0", "Stop Shop.Add and raise a new ArgumentException using \"nothing to add\"", "Set the entry at name in _items to price"],
    "Shop.Count": ["If _items does not have name", "Return 0"],
    "Shop.Total": ["For each pair in _items", "Add pair’s Value times (1 plus Tax) to sum", "Return sum minus discount"],
    "Shop.Label": ["Choose a case using price", "Case more than 100", "Case the numbers from 10 to 100", "If no case matches"],
    "Shop.Save": ["Rethrow the current exception", "Whatever happened above, finish with these steps"],
    "Program.Main": ["Set shop to a new Shop using \"Randy\"", "Whenever shop’s SoldOut happens, run ShowSoldOut", "Set answer to the line typed in",
                     "Repeat while tries is less than 3", "Leave the loop", "Set dear to a small function: given x, it gives whether x is greater than 10", "Print item 0 of sizes"],
}, links=("Program.Main", "Shop.Add"),
    good="Class C%d\n  Function F(a As Integer) As Integer\n    Return a + %d\n  End Function\nEnd Class\n", bad="Class (((\n",
    deep=("Module A\nFunction F() As Integer\nReturn ", "(", "1", ")", "\nEnd Function\nEnd Module\n", "If a Then\n"),
    shapes=[
        (1, 20, [0], "f({})"), (2, 20, [0, 0], "f({}, {})"), (2, 8, [8, 9], "{} + {}"), (2, 8, [8, 9], "{} - {}"), (2, 11, [11, 12], "{} * {}"), (2, 11, [11, 12], "{} / {}"),
        (2, 10, [10, 11], "{} \\ {}"), (2, 9, [9, 10], "{} Mod {}"), (2, 13, [13, 14], "{} ^ {}"), (2, 7, [7, 8], "{} & {}"), (2, 5, [6, 6], "{} > {}"), (2, 5, [6, 6], "{} = {}"),
        (1, 12, [13], "-{}"), (1, 4, [5], "Not {}"), (2, 3, [3, 4], "{} And {}"), (2, 2, [2, 3], "{} Or {}"), (2, 3, [3, 4], "{} AndAlso {}"), (2, 2, [2, 3], "{} OrElse {}"),
        (2, 1, [1, 2], "{} Xor {}"), (2, 6, [6, 7], "{} << {}"), (1, 20, [20], "{}.k"), (2, 20, [20, 0], "{}.m({})"), (1, 19, [0], "New Thing({})"), (2, 19, [0, 0], "New Thing({}, {})"),
        (3, 20, [0, 0, 0], "If({}, {}, {})"), (2, 20, [0, 0], "If({}, {})"), (1, 20, [0], "CInt({})"), (1, 20, [0], "CStr({})"),
        (1, 20, [0], "DirectCast({}, T)"), (1, 20, [0], "TryCast({}, T)"), (1, 1, [1], "Function(q) {}"), (2, 20, [0, 0], "{{{}, {}}}"), (2, 20, [0, 0], "Math.Max({}, {})"),
        (2, 20, [20, 0], "{}.Split({})"), (1, 20, [20], "{}.Length"), (1, 5, [6], "{} Is Nothing"), (1, 5, [6], "TypeOf {} Is T")],
    around=("Module T\nSub S()", "x = {}", "End Sub\nEnd Module"))


def rows(code):
    """(tag, sentence) of every step of some statements inside a Sub."""
    report = analyze_code.analyze(f"Module M\nSub S()\n{code}\nEnd Sub\nEnd Module\n".encode(), filetypes.LANGUAGES["vbnet"], "t")
    assert not report["build"]["faults"], report["build"]["faults"]
    return [(x["tag"], x["body"]) for f in report["functions"] if f["name"] == "M.S" for x in f["rows"]]


class VisualBasic(unittest.TestCase):
    def says(self, code, *sentences):
        self.assertEqual([body for _, body in rows(code)], list(sentences), code)

    def test_case_does_not_matter(self):
        self.says("IF a THEN b = 1", "If a is true", "Set b to 1")

    def test_not_is_weaker_than_a_comparison(self):
        self.says("x = Not a = b", "Set x to whether a is not equal to b")
        self.says("x = Not y Is Nothing", "Set x to whether y is set")

    def test_divisions(self):
        self.says("x = a \\ b", "Set x to the whole-number part of a divided by b")
        self.says("x = a / b", "Set x to a divided by b")
        self.says("x \\= 2", "Set x to the whole-number part of x divided by 2")

    def test_both_sides_or_not(self):
        self.says("If a > 1 AndAlso f(b) > 2 Then Stop", "If a is greater than 1 and what f gives for b is greater than 2", "Pause here while someone is watching with a debugger")
        self.says("If a > 1 And f(b) > 2 Then Stop", "If a is greater than 1 and what f gives for b is greater than 2 (both sides are always worked out)",
                  "Pause here while someone is watching with a debugger")
        self.says("x = flags And 4", "Set x to the bits set in both flags and 4")

    def test_both_outcomes(self):
        self.says("x = IIf(a, 1, f(b))", "Set x to 1 if a is true, otherwise what f gives for b (both outcomes are always worked out)")
        self.says("x = If(a, 1, f(b))", "Set x to 1 if a is true, otherwise what f gives for b")
        self.says("x = a IsNot Nothing", "Set x to whether a is set")

    def test_entry_or_call(self):
        self.says("Dim a(10) As Integer\nx = a(3)", "Set a to a new list with room for 11 Integer", "Set x to item 3 of a")
        self.says("x = a(3)", "Set x to what a gives for 3")
        self.says("a(3)", "Call a with 3")
        self.says("a(3) = 4", "Set the entry at 3 in a to 4")

    def test_array_sizes(self):
        self.says("ReDim Preserve a(n)", "Change the size of a, keeping what is in it: a new list with room for (n plus 1) values")
        self.says("ReDim a(n - 1)", "Set a to a new list with room for n values")

    def test_loops(self):
        self.says("Do Until done\nLoop", "Repeat until done is true", "Do nothing here")
        self.says("Do\nx += 1\nLoop While x < 3", "Do the following, then repeat while x is less than 3", "Add 1 to x")
        self.says("For i = 10 To 1 Step -1\nNext", "For each i from 10 down to 1", "Do nothing here")
        self.says("For i = 1 To 3\nDo\nExit For\nLoop\nNext", "For each i from 1 to 3", "Repeat forever", "Leave the For loop")

    def test_with(self):
        self.says("With box\n.Width = .Height\nEnd With", "Work with box in the steps below", "Set box’s Width to box’s Height")

    def test_errors(self):
        self.says("On Error Resume Next\nOn Error GoTo oops\nOn Error GoTo 0", "From here on, skip whatever fails and go on", "From here on, continue at oops if something fails",
                  "From here on, a failure stops the program again")

    def test_interpolation_and_texts(self):
        self.says("x = $\"a {n,5:N2} {{b}}\"", "Set x to the text \"a \" then (n in the format \"N2\") in a space 5 characters wide then \" {b}\"")
        self.says("x = \"say \"\"hi\"\"\"", "Set x to “say \"hi\"”")

    def test_lines_go_on(self):
        self.says("x = a + _\n    b", "Set x to a plus b")
        self.says("x = f(a,\n      b)", "Set x to what f gives for a and b")
        self.says("x = 1 : y = 2", "Set x to 1", "Set y to 2")

    def test_what_is_not_read_is_said(self):
        for code in ("x = <a b=\"1\"/>", "x = From a In b Group By a.k Into Count()", "x = y +", "Mid(s, 1) = = 2"):
            found = rows(code)
            self.assertTrue(any(tag == "Review" for tag, _ in found), (code, found))
            self.assertFalse(any(body.startswith(("Call ", "Add ")) for _, body in found), (code, found))

    def test_nothing_is_guessed_in_other_text(self):
        report = analyze_code.analyze(b"SELECT name FROM shop WHERE id = 1;\ndef f(x):\n    return x\n", filetypes.LANGUAGES["vbnet"], "t")
        self.assertEqual(report["build"]["faults"], [])
        self.assertTrue(report["issues"])


if __name__ == "__main__":
    unittest.main()
