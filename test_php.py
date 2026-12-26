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
"""PHP in PlainSight: the everyday tests of every language, and what is special about PHP."""
import unittest

import analyze_code, filetypes
from language_checks import checks

EXPECTED = {
    "Top-level code": [
        "Switch on the setting strict_types", "The code below belongs to Teashop", "Use Logger from Vendor\\Log", "Run the code in the file \"/config.php\", found from the folder this file is in, unless it has already run",
        "The fixed value TAX is 0.19", "Define the class Shop, based on Countable", "Each object has stock (array), starting as an empty list. Marked as: only for this class",
        "Set $shop to a new Shop using \"Randy\"", "Write this part of the page: “<h1>Stock</h1> <ul>”", "For each key $name and its value $count in the result of calling all on $shop", "Write out $count",
    ],
    "Shop.add": ["If $count is at most 0", "Stop Shop.add and raise a new InvalidArgumentException using \"nothing to add\"",
                 "Set the entry at $name in this object’s stock to (the entry at $name in this object’s stock or, if that is missing, 0) plus $count"],
    "Shop.missing": ["Return the items of this object’s stock that pass (a small function: given $count, it gives whether $count equals 0)"],
    "load": ["If the file $file does not exist", "Return false", "Set $parts to $line without spaces at the ends split at each \",\""],
    "describe": ["Return the outcome of the case chosen below using $size", "Case \"small\" or \"tiny\"", "The outcome of this case is \"Small\""],
}

# Every kind of value, with how tightly it holds together and how tightly its parts must (bare words are fixed values).
SHAPES = [
    (1, 20, [0], "f({})"), (2, 20, [0, 0], "f({}, {})"), (2, 13, [13, 14], "{} + {}"), (2, 13, [13, 14], "{} - {}"), (2, 14, [14, 15], "{} * {}"),
    (2, 11, [11, 12], "{} . {}"), (2, 9, [10, 10], "{} > {}"), (2, 8, [9, 9], "{} == {}"), (2, 8, [9, 9], "{} === {}"), (2, 8, [9, 9], "{} !== {}"),
    (2, 5, [5, 6], "{} && {}"), (2, 4, [4, 5], "{} || {}"), (2, 3, [4, 3], "{} ?? {}"), (3, 2, [3, 2, 2], "{} ? {} : {}"), (2, 2, [2, 3], "{} ?: {}"),
    (1, 16, [16], "!{}"), (1, 17, [18], "-{}"), (1, 17, [17], "(int) {}"), (1, 17, [17], "(string) {}"), (2, 20, [20, 0], "{}[{}]"),
    (2, 20, [20, 0], "$v->m({}, {})"), (2, 20, [0, 0], "Thing::m({}, {})"), (2, 19, [0, 0], "new Thing({}, {})"), (1, 1, [1], "fn($q) => {}"),
    (2, 20, [0, 0], "[{}, {}]"), (2, 20, [0, 0], "['u' => {}, 'v' => {}]"), (1, 20, [0], "isset($v[{}])"), (1, 20, [0], "empty({})"), (1, 20, [0], "count({})"),
    (1, 20, [0], "strlen({})"), (2, 20, [0, 0], "explode({}, {})"), (2, 20, [0, 0], "in_array({}, {})"), (3, 20, [0, 0, 0], "str_replace({}, {}, {})"),
    (1, 11, [12], "\"x\" . {}"),
]

Common = checks("php", "php", expected=EXPECTED, links=("Top-level code", "load"),
                good="<?php\nfunction f%d($a) {\n    return $a + %d;\n}\n?>\n", bad="<?php function ( {{{ ;\n?>\n",
                deep=("<?php $a = ", "[", "1", "]", ";", "if ($a) {\n"), shapes=SHAPES, around=("<?php", "$x = {};", ""))


class Php(unittest.TestCase):
    def said(self, code, start="<?php\n"):
        r = analyze_code.analyze((start + code + "\n").encode(), filetypes.LANGUAGES["php"], "t")
        self.assertEqual((r["build"]["faults"], r["issues"]), ([], []), code)
        return [x["body"] for f in r["functions"] for x in f["rows"]]

    def check(self, *cases):
        for code, *wanted in cases:
            with self.subTest(code):
                self.assertEqual(self.said(code), wanted)

    def test_page_parts(self):
        r = analyze_code.analyze(b"<h1>Hi</h1>\n<?php if ($a): ?>\n  <p><?= $b ?></p>\n<?php endif; ?>\n<hr>\n", filetypes.LANGUAGES["php"], "t")
        self.assertEqual([(x["line"], x["depth"], x["body"]) for f in r["functions"] for x in f["rows"]], [
            (1, 0, "Write this part of the page: “<h1>Hi</h1>”"), (2, 0, "If $a is set"), (3, 1, "Write this part of the page: “<p>”"),
            (3, 1, "Write out $b"), (3, 1, "Write this part of the page: “</p>”"), (5, 0, "Write this part of the page: “<hr>”")])
        self.assertEqual(*r["build"]["explained"])
        self.assertEqual(self.said("<p>no code</p>", ""), ["Write this part of the page: “<p>no code</p>”"])
        self.assertEqual(self.said("echo 1 // one ?>\n<b>x</b>"), ["Write out 1", "Write this part of the page: “<b>x</b>”"])

    def test_yes_or_no_as_a_step_a_value_and_a_test(self):
        for code, yes, no in (("class_exists('A')", 'a class called "A" exists', 'there is no class called "A"'),
                              ("function_exists('f')", 'a function called "f" exists', 'there is no function called "f"'),
                              ("method_exists($a, 'f')", '$a has a function called "f"', '$a does not have a function called "f"'),
                              ("is_string($a)", "$a is text", "$a is not text"), ("is_dir($a)", "$a is a folder", "$a is not a folder"),
                              ("is_int($a)", "$a is a whole number", "$a is not a whole number"), ("is_numeric($a)", "$a is a number", "$a is not a number"),
                              ("is_object($a)", "$a is an object", "$a is not an object"), ("is_bool($a)", "$a is true or false", "$a is neither true nor false"),
                              ("in_array($a, $b, true)", "$b contains exactly $a", "$b does not contain exactly $a"), ("in_array($a, $b)", "$b contains $a", "$b does not contain $a"),
                              ("!empty($a)", "$a is there and not empty", "$a is missing or empty"), ("isset($a)", "$a has a value", "$a has no value")):
            with self.subTest(code):
                self.assertEqual(self.said(code + ";"), ["Work out whether " + yes])
                self.assertEqual(self.said("$x = " + code + ";"), ["Set $x to whether " + yes])
                self.assertEqual(self.said("return " + code + ";"), ["Return whether " + yes])
                self.assertEqual(self.said("f(" + code + ");"), ["Call f with whether " + yes])
                self.assertEqual(self.said("if (" + code + ") {}")[0], "If " + yes)
                self.assertEqual(self.said("if (!" + code + ") {}" if code[0] != "!" else "if (empty($a)) {}")[0], "If " + no)
        self.check(("$x = 'a' . is_dir($d);", 'Set $x to the text "a" then (whether $d is a folder)'), ("$x = is_dir($d) === false;", "Set $x to whether (whether $d is a folder) equals false"),
                   ("if (!($a instanceof B)) {}", "If $a is not a kind of B", "Do nothing here"))

    def test_fixed_words_in_any_spelling(self):
        for code, word in (("\\false", "false"), ("FALSE", "false"), ("\\TRUE", "true"), ("\\null", "nothing (null)"), ("NULL", "nothing (null)")):
            self.check(("if (" + code + ") {}", "If " + word, "Do nothing here"), ("$x = " + code + ";", "Set $x to " + word))

    def test_null_is_not_the_same_as_false(self):
        self.check(("$x = $a === NULL;", "Set $x to whether $a equals nothing (null)"), ("$x = is_null($a);", "Set $x to whether $a equals nothing (null)"),
                   ("$x = !$a;", "Set $x to whether $a is not set"), ("$x = !isset($a);", "Set $x to whether $a has no value"),
                   ("$x = empty($a);", "Set $x to whether $a is missing or empty"))

    def test_brackets_where_a_list_ends(self):
        self.check(("$o .= $this->row('M', $m);", 'Add (the result of calling row on this object with "M" and $m) to the end of $o'),
                   ("$x = f($a, $b) === 1;", "Set $x to whether (the result of calling f with $a and $b) equals 1"),
                   ("f(sprintf('%s', $a), $b);", 'Call f with ("%s" filled in with $a) and $b'), ("f(1, sprintf('%s', $a), $b);", 'Call f with 1, ("%s" filled in with $a) and $b'),
                   ("printf('%s', sprintf('%s %s', $a, $b));", 'Write out "%s" filled in with ("%s %s" filled in with $a and $b)'))

    def test_adding_in_the_middle_and_twice(self):
        self.check(("$a['x'][]['y'][] = $b;", 'Add $b to the end of the entry at "y" in a new entry at the end of the entry at "x" in $a'),
                   ("$this->list[] = $this->keys[] = $c;", "Add $c to the end of this object’s keys. Add the same value to the end of this object’s list"))

    def test_the_start_of_a_script_and_short_echo(self):
        self.assertEqual(self.said("<?= $a, $b ?>", "#!/usr/bin/env php\n<?php # a tool ?>\n"), ["Tells the system which program runs this file", "Write out $a and $b"])

    def test_two_kinds_of_equal(self):
        self.check(("$x = $a == $b;", "Set $x to whether $a equals $b, after converting if needed"), ("$x = $a === $b;", "Set $x to whether $a equals $b"),
                   ("$x = $a != $b;", "Set $x to whether $a is not equal to $b, even after converting if needed"), ("$x = $a !== null;", "Set $x to whether $a is not equal to nothing (null)"),
                   ("$x = $a <=> $b;", "Set $x to how $a compares with $b (-1, 0 or 1)"))

    def test_joining_and_missing_values(self):
        self.check(('$x = "a" . $b + 1;', 'Set $x to the text "a" then ($b plus 1)'), ('$x = ("a" . $b) + 1;', 'Set $x to (the text "a" then $b) plus 1'),
                   ("$x = $a ?? 1;", "Set $x to $a or, if that is missing, 1"), ("$x = $a ?: 1;", "Set $x to $a or, if that is empty or false, 1"),
                   ("$a .= 'x';", 'Add "x" to the end of $a'), ("$a ??= 1;", "If $a is missing, set it to 1"), ("$a[] = 1;", "Add 1 to the end of $a"))

    def test_text_with_values(self):
        self.check(('$x = "Hi $name";', 'Set $x to the text "Hi " then $name'), ("$x = 'Hi $name';", 'Set $x to "Hi $name"'),
                   ('$x = "{$a->b}: $c[key]";', 'Set $x to the text $a’s b then ": " then the entry at "key" in $c'),
                   ("$x = <<<END\n  Dear $n,\n  END;", 'Set $x to the text "Dear " then $n then ","'))

    def test_variables_and_fixed_values_stay_apart(self):
        self.check(("$x = $limit;", "Set $x to $limit"), ("$x = limit;", "Set $x to limit"), ("$x = $a->b;", "Set $x to $a’s b"), ("$x = $a->$b;", "Set $x to $a’s $b"),
                   ("$x = A::$b;", "Set $x to $b of A"), ("$x = A::b;", "Set $x to b of A"), ("$x = $$a;", "Set $x to the variable named by $a"))

    def test_order_of_values(self):
        self.check(("$x = str_replace('a', 'b', $s);", 'Set $x to $s with "a" replaced by "b"'), ("$x = explode(',', $s);", 'Set $x to $s split at each ","'),
                   ("$x = in_array($a, $b);", "Set $x to whether $b contains $a"), ("$x = in_array($a, $b, true);", "Set $x to whether $b contains exactly $a"),
                   ("$x = array_map('trim', $b);", 'Set $x to $b with each item changed by "trim"'), ("$x = substr($s, 1, 2);", "Set $x to the part of $s from position 1 on, 2 characters long"))

    def test_named_and_spread_values_are_not_reordered(self):
        self.check(("$x = str_replace(subject: $s, search: 'a', replace: 'b');", 'Set $x to the result of calling str_replace with subject set to $s, search set to "a" and replace set to "b"'))

    def test_one_named_entry_taken_apart(self):
        self.check(("['id' => $id] = $a;", 'Set $id to the entry at "id" in $a'), ("['a' => $x, 'b' => $y] = $z;", 'Set ($x (from "a") and $y (from "b")) to the parts of $z'))

    def test_flipped_bits_say_what_they_are_about(self):
        self.check(("$x = ~str_replace($a, $b, $c);", "Set $x to ($c with $a replaced by $b) with every bit flipped"))

    def test_calls(self):
        self.check(("$this->save(1);", "Call save on this object with 1"), ("Store::save(1);", "Call save on Store with 1"), ("self::save();", "Call save on this class"),
                   ("$save(1);", "Call $save with 1"), ("$a?->b?->c();", "Call c on $a’s b, if available"), ("$x = strlen(...);", "Set $x to the function strlen"),
                   ("parent::__construct($a);", "Start with the setup of the class this one is based on, using $a"))

    def test_early_exits(self):
        self.check(("die('no');", 'Stop the program with the message "no"'), ("exit(2);", "Stop the program with the code 2"),
                   ("$r = f() or die('no');", 'Set $r to the result of calling f. Unless $r is set: stop the program with the message "no"'),
                   ("break 2;", "Leave 2 levels of loops and choices at once"), ("return;", "Stop running this file here"))

    def test_switch_falls_through(self):
        self.assertEqual(self.said("switch ($a) {\ncase 1:\n  f();\ncase 2:\n  return 1;\ndefault:\n  break;\n}"),
                         ["Choose a case using $a", "Case 1", "Call f", "Go on into the next case", "Case 2", "Return 1", "If no case matches", "Leave this case"])

    def test_match(self):
        self.assertEqual(self.said("$x = match ($a) {\n  1, 2 => 'low',\n  default => throw new E('no'),\n};"),
                         ["Set $x to the outcome of the case chosen below using $a", "Case 1 or 2", "The outcome of this case is \"low\"", "If no case matches",
                          'Stop the program and raise a new E using "no"'])

    def test_what_is_not_explained(self):
        for code in ("$x = &$a[];", "$x = $a[];", "$x = (unset) $a;"):
            with self.subTest(code):
                r = analyze_code.analyze(("<?php\n" + code + "\n").encode(), filetypes.LANGUAGES["php"], "t")
                said = [x["body"] for f in r["functions"] for x in f["rows"]]
                self.assertEqual(r["build"]["faults"], [])
                self.assertLess(*r["build"]["explained"])
                self.assertTrue(any("Not explained" in s or "the code “" in s for s in said), said)


if __name__ == "__main__":
    unittest.main()
