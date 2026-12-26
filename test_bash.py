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
"""Bash: the everyday file, and what is easy to get wrong in shell code."""
import unittest

import analyze_code, filetypes
from language_checks import checks

Common = checks(
    "bash", "sh",
    expected={
        "Top-level code": [
            "Tells the system which program runs this file", "Take in everything from \"lib/colors.sh\"", "Set SHOP_NAME to \"Corner Tea\", never to be changed",
            "Set STOCK_FILE to STOCK_FILE or, if that is empty, the text the system setting HOME then \"/stock.txt\"",
            "Set prices to the list \"green\" set to 4 and \"black\" set to 3, as a lookup table", "Set orders to an empty list", "Call main with the values the program was started with"],
        "die": ["Write to the error stream the text \"error: \" then the values handed in", "Stop the program with the code 1"],
        "load_stock": ["If the file STOCK_FILE does not exist", "Empty the file STOCK_FILE", "Leave this function, reporting success",
                       "For each line name and count of the file STOCK_FILE, split at each \":\"", "If name is empty: skip to the next loop round"],
        "add_order": ["Set price to what the function price_of given tea prints", "If price equals 0", "Otherwise, if amount is greater than 10",
                      "Add tea to the end of orders", "Set total to total plus (price times amount)"],
        "main": ["Repeat while there is another option among \"vh\", now put into option", "Choose a case using option", "Case \"v\"", "If no case matches",
                 "If there is no program called \"curl\": call die with \"curl is needed\"", "If the file STOCK_FILE has no line matching \"green\"",
                 "If count is greater than 0: call log with the text count then \" kinds of tea in \" then SHOP_NAME"],
    },
    links=("main", "add_order"),
    good="f%d() {\n  echo %d\n}\n",
    bad="fi fi )\n",
    deep=("", "if true; then\n", "echo x\n", "fi\n", "", "count=$((count + 1))\n"),
    shapes=[(1, 20, [0], "$(f {})"), (2, 20, [0, 0], "$(f {} {})"), (2, 10, [10, 11], "{} + {}"), (2, 10, [10, 11], "{} - {}"), (2, 12, [12, 13], "{} * {}"),
            (2, 7, [8, 8], "{} > {}"), (2, 4, [4, 5], "{} && {}"), (2, 3, [3, 4], "{} || {}"), (3, 2, [3, 2, 2], "{} ? {} : {}"), (1, 14, [15], "-{}"),
            (1, 14, [15], "!{}"), (1, 20, [0], "v[{}]")],
    around=("g() {", ": $(( {} ))", "}"),
)


def read(code):
    report = analyze_code.analyze((code + "\n").encode(), filetypes.LANGUAGES["bash"], "t")
    assert not report["build"]["faults"], report["build"]["faults"]
    return report


def said(code):
    return [row["body"] for f in read(code)["functions"] for row in f["rows"]]


class Bash(unittest.TestCase):
    def check(self, code, *sentences):
        self.assertEqual(said(code), list(sentences), code)

    def test_chains_are_not_if_else(self):
        self.check("a && b || c", "Run the command a, and if that works, run the command b. If either of these fails, run the command c")
        self.check("[ -f x ] && b || c", "If the file \"x\" exists: run the command b. If the test or that step fails: run the command c")
        self.check("[ -f x ] || b", "If the file \"x\" does not exist: run the command b")
        self.check("a || b && c", "(Run the command a, and if it fails, run the command b), and if that works, run the command c")

    def test_order_of_redirections(self):
        self.check("cmd >f 2>&1", "Run the command cmd, writing all it prints, errors too, to the file \"f\"")
        self.check("cmd 2>&1 >f", "Run the command cmd, sending its error messages to where its normal output went before, writing what it prints to the file \"f\"")
        self.check("cmd >/dev/null 2>&1", "Run the command cmd, throwing away everything it prints")
        self.check("echo bad >&2", "Write to the error stream \"bad\"")

    def test_negated_and_joined_tests(self):
        self.check("[ ! \\( -f a -o -d b \\) ] && exit", "If not (the file \"a\" exists or \"b\" is a folder): stop the program")
        self.check("! [ -z \"$a\" ] && exit 2", "If a is not empty: stop the program with the code 2")
        self.check("[[ $a == x* && $b != y ]] && :", "If a fits the pattern \"x*\" and b is not equal to \"y\": do nothing")

    def test_sums(self):
        self.check("x=$((a + b * c))", "Set x to a plus (b times c)")
        self.check("x=$(( (a + b) * c ))", "Set x to (a plus b) times c")
        self.check("(( i++ ))", "Increase i by one")
        self.check("(( x -= y + 1 ))", "Subtract (y plus 1) from x")

    def test_parts_of_a_variable(self):
        self.check("x=${a#*/}", "Set x to a without the shortest start that fits \"*/\"")
        self.check("x=${a%%.*}", "Set x to a without the longest end that fits \".*\"")
        self.check("x=${#a[@]}", "Set x to the number of items in a")
        self.check("x=${#a}", "Set x to the number of characters in a")
        self.check("x=${a:?no name}", "Set x to a, stopping the program with the message \"no name\" if it is empty")
        self.check("x=${a//-/_}", "Set x to a with every match of the pattern \"-\" replaced by \"_\"")

    def test_quotes_and_variables_differ(self):
        self.check("echo '$a'", "Print \"$a\"")
        self.check("echo \"$a\"", "Print a")
        self.check("echo *.txt \"*.txt\"", "Print the files matching \"*.txt\" and \"*.txt\"")

    def test_a_function_is_not_a_program(self):
        self.check("ls() { :; }\nls -l", "Call ls with \"-l\"", "Do nothing")
        self.check("ls() { :; }\ncommand ls", "Run the program ls", "Do nothing")

    def test_the_shell_quoting_comes_before_printf(self):
        self.check('printf "%b  %b %s\\\\n" a b c', 'Print "%b  %b %s" filled in with "a", "b" and "c"')
        self.check("printf 'a\\\\\\\\n'", 'Write "a\\\\\\\\n" without starting a new line')
        self.check('echo "C:\\\\dir"', 'Print "C:\\dir"')
        self.check("echo 'C:\\\\dir'", 'Print "C:\\\\dir"')
        self.check('rm "-rf" d', 'Delete "d" from the disk, with everything inside it, without asking or complaining')

    def test_redirections_from_left_to_right(self):
        everything = "Run the command tool, throwing away everything it prints"
        self.check("tool 2>/dev/null 1>&2", everything)
        self.check("tool >/dev/null 2>&1", everything)
        self.check("tool 2>&1 >/dev/null", "Run the command tool, sending its error messages to where its normal output went before, throwing away what it prints")
        self.check("echo x >&2 2>/dev/null", 'Print "x", sending what it prints to the error output, throwing away its error messages')
        self.check("echo x 2>/dev/null >&2", 'Print "x", throwing away everything it prints')

    def test_only_known_programs_are_called_programs(self):
        self.check("starttestjson", "Run the command starttestjson")
        self.check('pass "x"', 'Run the command pass with "x"')
        self.check("git status", 'Run the program git with "status"')
        self.check("./run.sh", "Run the program ./run.sh")
        self.check('"$BIN/x" -a', 'Run the program the text BIN then "/x" with "-a"')
        self.check('"$cmd" -a', 'Run the command held in cmd with "-a"')

    def test_inner_values_stand_in_brackets(self):
        self.check('x="$(outer "$(inner a b)" --text)"', 'Set x to what the command outer with (what the command inner with "a" and "b" prints) and "--text" prints')

    def test_what_was_found_in_real_scripts(self):
        self.check("x=$(printenv v || echo y)", 'Set x to what (the program printenv with "v", and if it fails, the built-in command echo with "y") prints')
        self.check("@test 'adds up' {\n  true\n}", "Do nothing")
        self.check("echo x >>/dev/stderr", 'Write to the error stream "x"')

    def test_links(self):
        report = read("#!/bin/sh\nf() { g; }\ng() { :; }\nmain() { f; }\nmain")
        calls = {f["name"]: [c["name"] for c in f["calls"]] for f in report["functions"]}
        self.assertEqual((calls["Top-level code"], calls["main"], calls["f"]), (["main"], ["f"], ["g"]))
        self.assertTrue(report["functions"][0]["start"])

    def test_unknown_option_is_shown(self):
        self.check("cp -x a b", "Copy \"a\" to \"b\", with the option \"-x\"")

    def test_loops_over_lines(self):
        self.check("cat f | while read -r line; do echo \"$line\"; done", "For each line line of what the program cat with \"f\" prints", "Print line")
        self.check("while ! ping h; do sleep 1; done", "Repeat while (run the program ping with \"h\") fails", "Wait one second")

    def test_blocks_inside_a_value(self):
        self.check("x=$(for i in a; do echo $i; done)", "Set x to what the steps listed below print", "For each i in \"a\"", "Print i")

    def test_unterminated_quote_is_not_guessed(self):
        report = read("echo \"never closed\nrm -rf /")
        self.assertTrue(report["issues"])
        self.assertEqual([r["tag"] for f in report["functions"] for r in f["rows"]], ["Review"])

    def test_stray_bracket_is_not_guessed(self):
        report = read("echo )")
        self.assertTrue(report["issues"])
        self.assertEqual([r["body"] for f in report["functions"] for r in f["rows"]], ["Not explained: “echo )”"])

    def test_unknown_expansion_is_marked(self):
        report = read("x=${a@Q}")
        self.assertLess(*report["build"]["explained"])
        self.assertIn("the code “", said("x=${a@Q}")[0])


if __name__ == "__main__":
    unittest.main()
