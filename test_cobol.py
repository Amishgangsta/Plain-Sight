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
"""COBOL: the tests every language passes, and what is special or easy to get wrong in it."""
import unittest

import analyze_code, filetypes
from language_checks import checks

# A small program around the steps under test; they start at line 5.
TOP = "       IDENTIFICATION DIVISION.\n       PROGRAM-ID. T.\n       PROCEDURE DIVISION.\n       MAIN-PARA.\n"


def lines(code, indent="           "):
    return "".join(indent + line + "\n" for line in code.split("\n"))


def read(text):
    report = analyze_code.analyze(text.encode(), filetypes.LANGUAGES["cobol"], "t")
    assert not report["build"]["faults"], report["build"]["faults"]
    return report


def said(text):
    return [row["body"] for f in read(text)["functions"] for row in f["rows"]]


def steps(code):
    """The sentences for these statements, without those for the lines around them."""
    return [row["body"] for f in read(TOP + lines(code))["functions"] if f["name"] == "MAIN-PARA" for row in f["rows"]]


def data(code):
    return said("       WORKING-STORAGE SECTION.\n" + lines(code, "       "))[1:]


Common = checks(
    "cobol", "cob",
    expected={
        "Definitions": ["This program is called TEASHOP", "Use the file \"orders.txt\", calling it ORDER-FILE, a file of text lines, putting the outcome of each use into WS-FILE-STATUS",
                        "ORDER-PRICE: a number with 4 digits and 2 decimals", "END-OF-ORDERS means that WS-END-FLAG is \"Y\""],
        "MAIN-PARA": ["Run the part OPEN-ORDERS", "Repeat until END-OF-ORDERS is true", "Count with WS-INDEX from 1 in steps of 1, until WS-INDEX is greater than 3", "Stop the program"],
        "OPEN-ORDERS": ["Set item 1 of WS-SIZE-NAME to \"small\"", "Open the file ORDER-FILE to read from it", "If WS-FILE-STATUS is not equal to \"00\""],
        "READ-ORDER": ["Read a record of the file ORDER-FILE", "If there are no more records", "Make END-OF-ORDERS true by setting WS-END-FLAG to \"Y\""],
        "HANDLE-ORDER": ["If ORDER-COUNT does not hold a number or ORDER-NAME equals all spaces", "Set WS-LINE-SUM to ORDER-COUNT times ORDER-PRICE times (1 plus WS-TAX-RATE), rounding the result",
                         "Choose the first case below that is true", "If no case matches"],
        "SHOW-TOTAL": ["Print \"Total: \" then WS-SHOWN without spaces around it", "Run the program \"SAVE-TOTAL\" with a copy of WS-TOTAL", "If it fails"],
    },
    links=("MAIN-PARA", "HANDLE-ORDER"),
    good="       PARA-%d.\n           ADD %d TO TOTAL.\n",
    bad="       ??? (((.\n",
    deep=("       PROCEDURE DIVISION.\n       MAIN-PARA.\n           COMPUTE X = ", "(", "1", ")", ".", "           IF A = 1\n"),
    shapes=[(2, 10, [10, 11], "{} + {}"), (2, 10, [10, 11], "{} - {}"), (2, 12, [12, 13], "{} * {}"), (2, 12, [12, 13], "{} / {}"), (2, 14, [14, 15], "{} ** {}"),
            (1, 15, [15], "- {}"), (1, 20, [0], "T({})"), (2, 20, [0, 0], "T({} {})"), (2, 20, [0, 0], "T({}:{})"), (2, 20, [0, 0], "FUNCTION MAX({} {})"),
            (1, 20, [0], "FUNCTION LENGTH({})"), (1, 20, [0], "FUNCTION TRIM({})"), (2, 20, [0, 0], "FUNCTION MOD({} {})")],
    around=("       PROCEDURE DIVISION.", "           COMPUTE R = {}", "       ."),
)


class Cobol(unittest.TestCase):
    def same(self, code, *wanted):
        self.assertEqual(steps(code), list(wanted))

    def test_which_value_changes(self):
        self.same("ADD A TO B", "Add A to B")
        self.same("ADD A B TO C GIVING D", "Set D to A plus B plus C")
        self.same("SUBTRACT A FROM B", "Subtract A from B")
        self.same("SUBTRACT A B FROM C GIVING D", "Set D to C minus A minus B")
        self.same("DIVIDE A INTO B", "Divide B by A")
        self.same("DIVIDE A INTO B GIVING C", "Set C to B divided by A")
        self.same("DIVIDE A BY B GIVING C REMAINDER D", "Set C to A divided by B", "Set D to what is left over from that division")
        self.same("MULTIPLY A BY B", "Multiply B by A")

    def test_a_period_ends_every_if(self):
        report = steps("IF A = 1\nIF B = 2\nDISPLAY C.\nDISPLAY D.")
        self.assertEqual(report, ["If A equals 1", "If B equals 2", "Print C", "Print D"])
        r = analyze_code.analyze((TOP + lines("IF A = 1\nDISPLAY C.\nDISPLAY D.")).encode(), filetypes.LANGUAGES["cobol"], "t")
        rows = next(f for f in r["functions"] if f["name"] == "MAIN-PARA")["rows"]
        self.assertEqual([x["depth"] for x in rows], [0, 1, 0])

    def test_short_conditions(self):
        self.same("IF A = 1 OR 2\nCONTINUE\nEND-IF", "If A equals 1 or A equals 2", "Do nothing here")
        self.same("IF A > B AND < C\nCONTINUE\nEND-IF", "If A is greater than B and A is less than C", "Do nothing here")
        self.same("IF A NOT = 1 AND 2\nCONTINUE\nEND-IF", "If A is not equal to 1 and A is not equal to 2", "Do nothing here")
        self.same("IF A NOT > B\nCONTINUE\nEND-IF", "If A is at most B", "Do nothing here")
        self.same("IF (A = 1 OR B = 2) AND C = 3\nCONTINUE\nEND-IF", "If (A equals 1 or B equals 2) and C equals 3", "Do nothing here")
        self.same("IF A = 1 OR B = 2 AND C = 3\nCONTINUE\nEND-IF", "If A equals 1 or (B equals 2 and C equals 3)", "Do nothing here")

    def test_a_lone_name_of_unknown_kind_is_not_guessed(self):
        # UNKNOWN may be one more value for A, or a test of its own: the code of this file does not say which.
        found = steps("IF A = B OR UNKNOWN\nDISPLAY C\nEND-IF")
        self.assertTrue(found[0].startswith("Not explained"), found)
        self.assertNotIn("UNKNOWN is", " ".join(found[1:]))

    def test_unknown_statements_are_marked(self):
        self.assertEqual(steps("FROBNICATE A B"), ["Not explained: “FROBNICATE A B”"])
        self.assertTrue(steps("EXEC DLI TERM END-EXEC")[0].startswith("Not explained"))
        self.assertTrue(steps("EXEC CICS SEND MAP('A') SOMETHINGNEW END-EXEC")[0].startswith("Not explained"))
        self.assertTrue(steps("MOVE A TO B C D E )")[0].startswith("Not explained"))

    def test_perform(self):
        self.same("PERFORM A", "Run the part A")
        self.same("PERFORM A THRU B", "Run the parts from A to B")
        self.same("PERFORM A 3 TIMES", "Repeat 3 times", "Run the part A")
        self.same("PERFORM WITH TEST AFTER UNTIL X = 1\nDISPLAY X\nEND-PERFORM", "Do the following, then repeat until X equals 1", "Print X")
        self.same("PERFORM A UNTIL X = 1", "Repeat until X equals 1", "Run the part A")

    def test_one_part_runs_into_the_next(self):
        text = TOP + lines("DISPLAY 1.") + "       B-PARA.\n" + lines("GOBACK.")
        self.assertIn("Then go straight on into the part below, B-PARA", said(text))
        stopped = TOP + lines("STOP RUN.") + "       B-PARA.\n" + lines("GOBACK.")
        self.assertNotIn("Then go straight on into the part below, B-PARA", said(stopped))

    def test_go_to(self):
        self.same("GO TO A", "Continue at the part called A")
        self.same("GO TO A B DEPENDING ON N", "Continue at one of the parts A and B: the first if N is 1, the second if it is 2, and so on")

    def test_free_form_and_fixed_form(self):
        free = ">>SOURCE FORMAT IS FREE\nidentification division.\nprogram-id. f.\nprocedure division.\nmain.\n  display \"a\" *> comment\n  goback.\n"
        self.assertIn('Print "a"', said(free))
        cards = ["PROCEDURE DIVISION.", "MAIN.", "*    DISPLAY 'no'.", "    DISPLAY 'ye".ljust(65), "    's'."]
        marks = [" ", " ", "*", " ", "-"]
        fixed = "".join(f"000{n}00{mark if mark != '*' else '*'}{card[1:] if mark == '*' else card:<65}ABC0000{n}\n" for n, (mark, card) in enumerate(zip(marks, cards), 1))
        found = said(fixed)
        self.assertTrue(any(row.startswith('Print "ye') and row.endswith('s"') for row in found), found)
        self.assertFalse(any('"no"' in row or "ABC" in row for row in found))

    def test_data_in_plain_words(self):
        self.assertEqual(data("77 A PIC S9(5)V99 COMP-3."), ["A: a number with 5 digits and 2 decimals, which may be negative, stored packed to save space"])
        self.assertEqual(data("77 B PIC X(20) VALUE SPACES."), ["B: text of 20 characters, starting as all spaces"])
        self.assertEqual(data("01 C.\n  05 D PIC 9 OCCURS 1 TO 9 TIMES DEPENDING ON N."), ["C: a group of the items below", "D: a number with one digit, repeated 1 to 9 times, as many as N says"])
        self.assertEqual(data("01 E PIC X.\n  88 F VALUES \"a\" THRU \"c\", \"x\"."), ["E: one character of text", "F means that E is one of from \"a\" to \"c\" and \"x\""])
        self.assertTrue(data("77 G PIC X SOMETHINGNEW.")[0].startswith("Not explained"))

    def test_text_work(self):
        self.same("MOVE A(2:3) TO B", "Set B to 3 characters of A from position 2")
        self.same("MOVE T(I J) TO B", "Set B to item J of (item I of T)")
        self.same("INSPECT A REPLACING ALL \",\" BY \".\"", "In A, replace every \",\" with \".\"")
        self.same("UNSTRING A DELIMITED BY \",\" INTO B C", "Split A at \",\", putting the parts into B and C")
        self.same("STRING A DELIMITED BY SPACE \"-\" DELIMITED BY SIZE INTO B", "Write into B, one after the other: (A up to the first space) and \"-\"")

    def test_declaratives_are_not_the_way_through(self):
        code = "       PROCEDURE DIVISION.\n       DECLARATIVES.\n       ERR SECTION.\n           USE AFTER ERROR PROCEDURE ON INPUT.\n       END DECLARATIVES.\n       M1.\n           GOBACK.\n"
        found = said(code)
        self.assertFalse(any("below, ERR" in row for row in found), found)

    def test_nested_if_after_else(self):
        self.same("IF A = 1\nCONTINUE\nELSE\nIF A = 2\nCONTINUE\nELSE\nDISPLAY B\nEND-IF\nEND-IF\nDISPLAY C",
                  "If A equals 1", "Do nothing here", "Otherwise, if A equals 2", "Do nothing here", "Otherwise", "Print B", "Print C")

    def test_a_jump_does_not_run_on(self):
        text = TOP + lines("GO TO B-PARA.\nEXIT.") + "       B-PARA.\n" + lines("GOBACK.")
        self.assertFalse(any("below, B-PARA" in row for row in said(text)))

    def test_lines_of_another_language_are_not_read_as_steps(self):
        found = said(TOP + lines("if x > 0 and y[1]:"))
        self.assertTrue(found[-1].startswith("Not explained"), found)

    def test_waiting_for_enter(self):
        self.same("ACCEPT OMITTED", "Wait until Enter is pressed, and keep nothing of what was typed")

    def test_sizes_named_by_their_type(self):
        self.assertEqual(data("01 A BINARY-LONG UNSIGNED."), ["A: a whole number in 4 bytes, stored in binary, which is never negative"])
        self.assertEqual(data("01 B BINARY-CHAR."), ["B: a whole number in one byte, stored in binary, which may be negative"])
        self.assertEqual(data("01 C FLOAT-LONG."), ["C: a number with a floating point, in 8 bytes"])
        self.assertEqual(data("01 D PIC X(4) USAGE COMP-X."), ["D: a number in 4 bytes, stored in binary"])
        self.assertEqual(data("01 E PIC X ANY LENGTH."), ["E: one character of text, as long as what is handed over"])
        self.assertEqual(data("01 F PIC X BASED."), ["F: one character of text, with no memory of its own until some is given to it"])
        self.assertEqual(data("01 G CONSTANT AS 5."), ["The fixed value G is 5"])
        self.assertEqual(data("01 H USAGE PROGRAM-POINTER."), ["H: the address of something in memory"])

    def test_orders_to_the_builder(self):
        self.same(">>IF DEBUG DEFINED\nDISPLAY A\n>>ELSE\nDISPLAY B\n>>END-IF",
                  "Use the lines below only if DEBUG is set for building", "Print A", "Otherwise, use the lines below", "Print B", "The lines that depend on this end here")
        self.same(">>DEFINE CONSTANT SIZE-N AS 4", "For building the program, SIZE-N is 4")

    def test_memory(self):
        self.same("ALLOCATE 10 CHARACTERS RETURNING P", "Reserve 10 bytes of new memory, and set P to its address")
        self.same("FREE P", "Give back the memory of P")
        self.same("SET ADDRESS OF A TO P", "Let A stand for the memory at P")
        self.same("SET P TO ENTRY \"SUB\"", "Set P to the address of the program \"SUB\"")

    def test_screen(self):
        self.same("DISPLAY \"Hi\" AT 0201", "Print \"Hi\", at row 2, column 1")
        self.same("DISPLAY A LINE 3 COLUMN 5 WITH HIGHLIGHT", "Print A, on row 3, in column 5, in bright letters")
        self.same("ACCEPT A WITH SECURE", "Read a line that is typed in into A, without showing what is typed")

    def test_joined_values_and_functions_without_the_word(self):
        self.same("MOVE A & \"x\" TO B", "Set B to A then \"x\"")
        text = "       ENVIRONMENT DIVISION.\n       REPOSITORY.\n           FUNCTION ALL INTRINSIC.\n" + TOP.split("\n", 2)[2] + lines("MOVE TRIM(A) TO B")
        self.assertIn("Set B to A without spaces around it", said(text))

    def test_more_tests_of_a_value(self):
        self.same("IF A IS NOT OMITTED\nCONTINUE\nEND-IF", "If A was not left out by the caller", "Do nothing here")
        self.same("EVALUATE A\nWHEN < 0\nCONTINUE\nEND-EVALUATE", "Choose a case using A", "Case A is less than 0", "Do nothing here")
        self.same("PERFORM UNTIL EXIT\nEXIT PERFORM CYCLE\nEND-PERFORM", "Repeat forever", "Skip to the next loop round")

    def test_a_block_stays_a_block(self):
        for block in ("PERFORM UNTIL A = 1\n{}\nEND-PERFORM\nDISPLAY C", "EVALUATE A\nWHEN 1\n{}\nEND-EVALUATE\nDISPLAY C"):
            r = read(TOP + lines(block.format("FROB X END-FROB\nXML GENERATE Y END-XML\nDISPLAY B")))
            rows = next(f for f in r["functions"] if f["name"] == "MAIN-PARA")["rows"]
            found = {x["body"]: x["depth"] for x in rows}
            self.assertGreater(found["Print B"], 0, rows)
            self.assertEqual(found["Print C"], 0, rows)

    def test_a_call_from_another_file_finds_the_program(self):
        r = read(TOP + lines("GOBACK."))
        entry = next(f for f in r["functions"] if f["name"] == "T")
        self.assertTrue(entry.get("start"))
        self.assertEqual(entry["calls"][0]["wanted"], ["MAIN-PARA"])

    def test_optional_lines_of_the_test_programs(self):
        card = "{:<72}NC1744.2"
        text = "\n".join(card.format(line) for line in ("003300 PROCEDURE DIVISION.", "003400 M1.", "003500A    DISPLAY 1.")) + "\n"
        self.assertIn("Print 1", said(text))

    def test_copy_inside_a_block_keeps_the_block(self):
        r = read(TOP + lines("IF A = 1\nCOPY STOPPING.\nEND-IF\nDISPLAY B."))
        found = {x["body"]: x["depth"] for f in r["functions"] if f["name"] == "MAIN-PARA" for x in f["rows"]}
        self.assertEqual((found["Put the contents of the file STOPPING in here"], found["Print B"]), (1, 0))

    def test_text_to_replace_over_two_lines(self):
        r = read(TOP + lines("COPY T REPLACING C BY ==A = 0\nAND B = 1==.\nDISPLAY B."))
        self.assertEqual(r["build"]["explained"][0], r["build"]["explained"][1])

    def test_an_indented_copybook_with_level_numbers_in_the_first_columns(self):
        text = "01 HEAD-PART BASED.\n" + "".join("    02 PART-%d PIC X.\n" % i for i in range(30))
        report = read(text)["build"]["explained"]
        self.assertEqual(report[0], report[1])

    def test_bit_by_bit(self):
        self.same("COMPUTE R = A B-AND 127", "Set R to the bits that A and 127 both have")

    def test_database_and_screen(self):
        self.same("EXEC SQL COMMIT END-EXEC", "Keep all changes made since the transaction started")
        self.same("EXEC CICS XCTL PROGRAM('MENU') END-EXEC", "Hand over to the program \"MENU\", without coming back")


if __name__ == "__main__":
    unittest.main()
