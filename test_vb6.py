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
"""Visual Basic 6 and VBA: the tests every language passes, and what is special or easy to get wrong here."""
import unittest

import analyze_code, filetypes
from language_checks import checks

SUMS = [(2, 9, [9, 10], "{} + {}"), (2, 9, [9, 10], "{} - {}"), (2, 12, [12, 13], "{} * {}"), (2, 12, [12, 13], "{} / {}"), (2, 11, [11, 12], "{} \\ {}"),
        (2, 10, [10, 11], "{} Mod {}"), (2, 14, [14, 15], "{} ^ {}"), (2, 8, [8, 9], "{} & {}"), (2, 7, [8, 8], "{} > {}"), (2, 7, [8, 8], "{} = {}")]
LOGIC = [(2, 5, [5, 6], "{} And {}"), (2, 4, [4, 5], "{} Or {}"), (2, 3, [3, 4], "{} Xor {}"), (1, 6, [7], "Not {}"), (1, 13, [13], "-{}")]
PARTS = [(1, 20, [0], "f({})"), (2, 20, [0, 0], "f({}, {})"), (2, 20, [20, 0], "{}.m({})"), (1, 20, [20], "{}.k"), (1, 20, [0], "Len({})"), (1, 20, [0], "Trim({})"),
         (1, 20, [0], "UCase({})"), (2, 20, [0, 0], "Left({}, {})"), (3, 20, [0, 0, 0], "Mid({}, {}, {})"), (2, 20, [0, 0], "InStr({}, {})"), (1, 20, [0], "CStr({})"),
         (1, 20, [0], "CLng({})"), (1, 20, [0], "Int({})"), (1, 20, [0], "Abs({})"), (3, 20, [0, 0, 0], "IIf({}, {}, {})"), (2, 20, [0, 0], "Array({}, {})"),
         (3, 20, [0, 0, 0], "Replace({}, {}, {})"), (1, 1, [8], "{} Is Nothing"), (1, 20, [0], "{}(1)")]

Common = checks(
    "vb6", "bas",
    expected={
        "Definitions": ["This module is called \"Shop\"", "Use the function Sleep from the library \"kernel32\"", "The fixed value TaxRate is 0.19. Marked as: only for this file",
                        "Each object has Price (amount of money)", "Make the variables ItemCount (large whole number) and Owner (text). Marked as: only for this file"],
        "AddItem": ["If Count is not given, it is 1", "Leave this function", "Set Name of the entry at ItemCount in Items to ItemName in capital letters"],
        "TotalValue": ["For each i from 1 to ItemCount", "Set what TotalValue gives back to Total times (1 plus TaxRate)"],
        "Describe": ["Case anything from 1 to 5", "Case more than 50", "If no case matches"],
        "SaveList": ["From here on, continue at Failed if something fails", "Go on with the line after the one that failed", "Close file number FileNo"],
        "LoadList": ["Read the next line of file number FileNo into TextLine", "Otherwise, if TextLine is not equal to \"\""],
        "Main": ["Set Names to a new Collection", "Leave the loop", "Call AddItem with Answer and Price set to 2.5"],
    },
    links=("Main", "AddItem"),
    good="Sub s%d()\n    x = %d\nEnd Sub\n",
    bad="Sub ( {{ \n    x = = 1\n",
    deep=("Sub t()\n    x = ", "(", "1", ")", "\nEnd Sub\n", "If a Then\n"),
    shapes=SUMS + LOGIC + PARTS,
    around=("Sub t()", "    x = {}", "End Sub"),
)


def rows(code):
    report = analyze_code.analyze(code.encode() if isinstance(code, str) else code, filetypes.LANGUAGES["vb6"], "t")
    assert report["build"]["faults"] == [], report["build"]["faults"]
    return [r["body"] for f in report["functions"] for r in f["rows"]], report


class Special(unittest.TestCase):
    def said(self, code, *wanted):
        got = rows("Sub t()\n" + code + "\nEnd Sub\n")[0]
        for sentence in wanted:
            self.assertIn(sentence, got, code)
        return got

    def test_comments_and_texts(self):
        self.said("x = \"it's \"\"here\"\"\" ' a note", "Set x to “it's \"here\"”")
        self.assertEqual(self.said("Rem x = 1\ny = 2"), ["Set y to 2"])
        self.assertEqual(self.said("' goes on _\n x = 1\ny = 2"), ["Set y to 2"])

    def test_lines_joined_and_cut(self):
        self.said("x = a + _\n  b: y = 1", "Set x to a plus b", "Set y to 1")

    def test_one_line_if(self):
        self.said("If a > 1 Then b = 1: c = 2 Else b = 3", "If a is greater than 1", "Set b to 1", "Set c to 2", "Otherwise", "Set b to 3")

    def test_dim_gives_only_the_last_a_kind(self):
        self.said("Dim a, b As Integer", "Make the variables a (any kind of value) and b (whole number)")

    def test_list_or_function(self):
        self.said("Dim a(5)\nx = a(3)\ny = g(3)", "Set x to the entry at 3 in a", "Set y to what g gives for 3")

    def test_bits_or_truth(self):
        self.said("Dim n As Long, ok As Boolean\nIf n And 4 Then n = 0\nIf ok And n > 1 Then n = 1", "If n and 4 have a bit in common", "If ok is true and n is greater than 1")
        self.said("If Not x Is Nothing Then x = 1", "If x is set")

    def test_precedence(self):
        self.said("x = -a ^ 2", "Set x to negative (a to the power of 2)")
        self.said("x = (a + b) * c", "Set x to (a plus b) times c")

    def test_loops(self):
        self.said("For i = 10 To 1 Step -1\nNext i", "For each i from 10 down to 1", "Do nothing here")
        self.said("Do\n x = 1\nLoop Until x > 0", "Do the following, then repeat until x is greater than 0")

    def test_changes_reach_the_caller(self):
        got = rows("Sub t(a, ByVal b)\n a = 1\n b = 2\nEnd Sub\n")[0]
        self.assertEqual(got[0], "A change made to a here also changes it for the caller")

    def test_with_and_bang(self):
        self.said("With rs\n x = !Name & .Count\nEnd With", "Set x to the text the entry at \"Name\" in rs then rs’s Count")

    def test_conditional_building(self):
        got = self.said("#If Win64 Then\n x = 1\n#Else\n x = 2\n#End If")
        self.assertIn("Only when this is true while the program is built, the lines below are used: Win64 is true", got)

    def test_a_window(self):
        got, report = rows("VERSION 5.00\nBegin VB.Form Main\n   Caption = \"Hi\"\n   Begin VB.CommandButton cmdOk\n      Default = -1  'True\n   End\nEnd\n"
                           "Attribute VB_Name = \"Main\"\nPrivate Sub cmdOk_Click()\n    Unload Me\nEnd Sub\n")
        for sentence in ("a window, called Main", "Caption is set to \"Hi\"", "a button, called cmdOk", "Default is set to on (true)", "It runs when cmdOk is clicked",
                         "Close this window and remove it from memory"):
            self.assertIn(sentence, got)
        self.assertEqual(report["build"]["explained"][0], report["build"]["explained"][1])

    def test_other_code_pages(self):
        got = rows("Sub t()\n x = \"Привет, мир\"\nEnd Sub\n".encode("cp1251"))[0]
        self.assertIn("Set x to \"Привет, мир\"", got)
        rows(b"Sub t()\n x = \"\x81\x8d\xff\"\nEnd Sub\n")

    def test_statements_on_the_line_of_else(self):
        self.said("If a Then\nElseIf b Then x = 1\nElse y = 2\nEnd If", "Otherwise, if b is true", "Set x to 1", "Set y to 2")

    def test_nested_loops_closed_by_one_next(self):
        self.said("For i = 1 To 3\nFor j = 1 To 3\nx = 1\nNext j, i\ny = 2", "For each j from 1 to 3", "Set x to 1", "Set y to 2")

    def test_one_block_opened_in_two_ways(self):
        self.said("#If A Then\nIf p Then\n#Else\nIf q Then\n#End If\nx = 1\nEnd If", "If p is true", "If q is true", "Set x to 1")

    def test_one_procedure_with_two_headings(self):
        got, report = rows("#If A Then\nSub t()\nAttribute t.VB_Description = \"d\"\n#Else\nSub u()\n#End If\n x = 1\nEnd Sub\n")
        self.assertIn("Set x to 1", got)
        self.assertEqual(report["issues"], [])

    def test_field_named_like_a_keyword(self):
        got, report = rows("Private Type S\n    sLB As Long\n    sUB As Long\nEnd Type\nSub t()\n x = 1\nEnd Sub\n")
        self.assertIn("Each object has sUB (large whole number)", got)
        self.assertIn("Set x to 1", got)
        self.assertEqual(report["issues"], [])

    def test_open_block_stops_at_the_next_declaration(self):
        for code in ("Private Type S\n a As Long\n", "Enum E\n a\n", "Sub u()\n If a Then\n", "If a Then\n"):
            got = rows(code + "Private n As Long\nSub t()\n x = 1\nEnd Sub\n")[0]
            self.assertIn("Make the variable n (large whole number). Marked as: only for this file", got, code)
            self.assertIn("Set x to 1", got, code)

    def test_redim_inside_a_record_in_a_list(self):
        self.said("ReDim c(i).p(0 To n) As T", "Give the list p of the entry at i in c the positions 0 to n, emptying it")

    def test_drawing(self):
        self.said("UserControl.Line (-1, i)-(i, -1), vbBlack", "Draw a line from the point (negative 1, i) to the point (i, negative 1), in the color vbBlack, on UserControl")
        self.said("Me.Line (0, 0)-Step(x, y), c, BF", "Draw a filled box with corners at the point (0, 0) and the point moved by (x, y) from there, in the color c, on this window")
        self.said("pic.Circle (x, y), r, , 1, 2", "Draw a circle around the point (x, y) with radius r, starting at the angle 1, ending at the angle 2, on pic")
        self.said("pic.PSet (x, y), c", "Color the point (x, y), in the color c, on pic")
        self.said('pic.Print "a"; b;', 'Write "a" then b on pic, without ending the line')

    def test_two_headings_with_lines_of_their_own(self):
        got, report = rows("#If A Then\nSub t()\n x = 1\n#Else\nSub t(b)\n x = 2\n#End If\nEnd Sub\n")
        for sentence in ("Set x to 1", "Built the other way, t starts here", "Set x to 2"):
            self.assertIn(sentence, got)
        self.assertEqual(report["issues"], [])

    def test_errors(self):
        self.said("On Error GoTo -1", "Forget the error being handled")
        self.said("x = Err", "Set x to the last error (Err)")

    def test_not_explained(self):
        got = self.said("x = = 1\ny = 2", "Not explained: “x = = 1”", "Set y to 2")
        self.assertEqual(len(got), 2)
        got = self.said("foo(); bar\ny = 2", "Not explained: “foo(); bar”", "Set y to 2")
        self.assertEqual(len(got), 2)


if __name__ == "__main__":
    unittest.main()
