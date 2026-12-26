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
"""PowerShell: the tests every language passes, and what is special in PowerShell."""
import re, unittest
from unittest import mock

import analyze_code, filetypes, test_sentences
from language_checks import checks

# What the shapes are made of; see test_sentences.py. A part that is a value of its own needs brackets after a command.
SHAPES = [(1, 1, [20], "f {}"), (2, 1, [20, 20], "f {} {}"), (1, 1, [2], "g({})"), (2, 20, [20, 2], "{}[{}]"), (1, 20, [20], "{}.k"), (1, 20, [20], "{}.Count"),
          (2, 20, [20, 2], "{}.m({})"), (1, 20, [2], "[T]::m({})"), (2, 20, [2, 2], "[Math]::Max({}, {})"), (1, 20, [2], "[Math]::Floor({})"), (1, 14, [15], "-{}"),
          (1, 14, [14], "-not {}"), (1, 14, [14], "[int]{}"), (1, 14, [14], "-join {}"),
          (2, 12, [12, 13], "{} * {}"), (2, 10, [10, 11], "{} + {}"), (2, 10, [10, 11], "{} - {}"), (2, 11, [11, 12], "{} -f {}"), (2, 13, [13, 14], "{}..{}"),
          (2, 7, [7, 8], "{} -gt {}"), (2, 7, [7, 8], "{} -eq {}"), (2, 7, [7, 8], "{} -ceq {}"), (2, 7, [7, 8], "{} -like {}"), (2, 7, [7, 8], "{} -split {}"),
          (2, 7, [7, 8], "{} -join {}"), (2, 7, [7, 8], "{} -contains {}"), (2, 6, [6, 7], "{} -band {}"), (2, 4, [4, 5], "{} -and {}"), (2, 4, [4, 5], "{} -or {}"),
          (2, 9, [10, 9], "{} ?? {}"), (3, 2, [3, 2, 2], "{} ? {} : {}"), (2, 19, [2, 2], "@({}, {})"), (2, 19, [2, 2], "@{{u = {}; v = {}}}"), (1, 19, [2], "@({})"),
          (1, 19, [2], '"x$({})"'), (1, 19, [2], "{{ {} }}")]

Common = checks(
    "powershell", "ps1",
    expected={
        "Top-level code": ["It needs PowerShell version 5.1 or newer", "This script takes ShopName and Days", "ShopName must be filled in", "If Days is not given, it is 7",
                           "Set prices to a group with green set to 3, black set to 2 and mint set to 4", "Define the class Shop", "For each tea in prices’s Keys",
                           "Print the warning (the text \"We do not sell \" then answer)", "If the preceding steps raise System.IO.IOException, handle it here",
                           "Do the following, then repeat until Days is at most 0", "Stop the program with the code 0",
                           "If LogFile (shared by the whole file) does not exist", "Create the file LogFile (shared by the whole file), throwing away what it prints"],
        "Shop.Shop": ["Set this object’s Name to name"],
        "Shop.Add": ["If count is at most 0", "Stop Shop.Add and raise \"nothing to add\"", "Add count to the entry at tea in this object’s Stock"],
        "Write-Sale": ["Count must be from 1 to 99", "Add line to the end of the file LogFile (shared by the whole file)"],
        "Get-Total": ["Skip to the next loop round", "Return total rounded to 2 decimal places"],
    },
    links=("Top-level code", "Write-Sale"),
    good="function f%d($a) {\n  return $a + %d\n}\n",
    bad="function ( {{ ;\n",
    deep=("$x = ", "(", "1", ")", "", "if ($a) {\n"),
    shapes=SHAPES,
    around=("", "$x = {}", ""),
)


def same_meaning(code):
    """g($a).m() is g with the one value ($a).m(); -f binds tighter than *, so some brackets change nothing."""
    return re.match(r"g\(\$\w\)[.\[]", code) or re.search(r"\(\$\w -f \$\w\) \*|\* \(\$\w -f \$\w\)|\(\$\w \?\? \$\w\) \?\?", code)


def _different(self, expressions=test_sentences.expressions):
    # The shapes are written with plain letters; in PowerShell a value is a variable.
    def variables(shapes, count):
        return [c for c in (re.sub(r"(?<![\w:$])(?<!(?<!\.)\.)([a-eg-jl-o])(?![\w(:=])", r"$\1", c) for c in expressions(shapes, count)) if not same_meaning(c)]

    with mock.patch.object(test_sentences, "expressions", variables):
        test_sentences.Sentences.test_different_code_reads_differently(self)


Common.test_different_code_reads_differently = _different


def said(code):
    report = analyze_code.analyze(code.encode(), filetypes.LANGUAGES["powershell"], "t")
    assert report["build"]["faults"] == [], report["build"]["faults"]
    return [x["body"] for f in report["functions"] for x in f["rows"]]


class PowerShell(unittest.TestCase):
    def check(self, code, *wanted):
        self.assertEqual(said(code), list(wanted), code)

    def test_the_ways_of_giving_something_out_read_differently(self):
        self.check("$x", "Send x on as output")
        self.check("return $x", "Return x")
        self.check("Write-Output $x", "Send x on as output")
        self.check("Write-Host $x", "Print x")
        self.check("$x | Out-Null", "Take x, throwing away what it prints")
        self.check("[void]$a.Add($x)", "Call Add on a with x, ignoring the outcome")
        self.check("$null = $a.Add($x)", "Call Add on a with x, ignoring the outcome")

    def test_a_word_without_a_dollar_is_a_text(self):
        self.check("Write-Host x", "Print \"x\"")
        self.check("Write-Host '$x'", "Print the text \"$x\", exactly as written")
        self.check("Write-Host \"$x\"", "Print x as text")

    def test_and_and_or_are_equally_strong(self):
        self.check("$r = $a -or $b -and $c", "Set r to whether (a is set or b is set) and c is set")
        self.check("$r = $a -or ($b -and $c)", "Set r to whether a is set or (b is set and c is set)")

    def test_order_of_working_out(self):
        self.check("$r = $a + $b * $c", "Set r to a plus (b times c)")
        self.check("$r = ($a + $b) * $c", "Set r to (a plus b) times c")
        self.check("$r = -not ($a -eq 1)", "Set r to whether a is not equal to 1")
        self.check("$r = $null -ne $a", "Set r to whether a is set")

    def test_commands_and_their_parameters(self):
        self.check("Remove-Item -Path $p -Recurse -Force", "Delete p and everything inside it, hidden and read-only ones too")
        self.check("rm $p", "Delete p")
        self.check("Get-Thing -Name a -Deep", "Call Get-Thing with -Name set to \"a\" and -Deep")
        self.check("git commit -m 'x'", "Run the program git with \"commit\" and -m set to \"x\"")
        self.check("Copy-Item @options", "Call Copy-Item with each value held in options")

    def test_a_text_with_values_says_what_goes_in(self):
        self.check('$k = "P$($i + 1)"', "Set k to the text \"P\" then (i plus 1)")
        self.check('$p = "$env:TEMP\\disks.xlsx"', "Set p to the text (the system setting TEMP) then \"\\disks.xlsx\"")
        self.check('$p = "$x"', "Set p to x as text")
        self.check('$p = "a`tb `$x"', "Set p to the text \"a\\tb $x\", exactly as written")
        self.check('$p = @"\nHi $name\n"@', "Set p to the text \"Hi \" then name")
        self.assertIn("the text (the folder this file is in) then \"\\x.txt\"", said("Get-Content $PSScriptRoot\\x.txt")[0])

    def test_settings_everybody_uses(self):
        self.check("Remove-Item $p -ErrorAction Ignore", "Delete p, going on without a message if it fails")
        self.check("Get-Thing -ErrorAction Stop", "Call Get-Thing, stopping if it fails")
        self.check("Remove-Item $p -WhatIf", "Delete p, only showing what would happen, without doing it")
        self.check("Stop-Service x -Confirm:$false", "Stop the service \"x\", without asking to confirm")

    def test_ordinary_forms(self):
        self.check("($a, $b) = $c", "Set a and b to the items of c, one each (the last takes what is left)")
        self.check("$c = [Color]::$name", "Set c to the property of Color named by name")
        self.check("while ($a) {$i ++}", "Repeat while a is set", "Increase i by one")
        self.check("Mock x { 1 }.GetNewClosure()", "Call Mock with \"x\" and (the result of calling GetNewClosure on (a small function that gives 1))")
        self.assertEqual(said("if ($a) { 1 } $b")[-1], "Send b on as output")
        self.assertEqual(said("$x | Where-Object -Property Name -Value a -Match"), said("$x | Where-Object Name -Match a"))

    def test_return_and_break_inside_for_each_object(self):
        rows = said("function f {\n  $x | ForEach-Object {\n    if ($_) { return }\n    break\n  }\n}\n")
        self.assertIn("Go on with the next item", rows)
        self.assertIn("Leave the loop around this step; with no such loop, stop the whole script", rows)

    def test_comparisons_with_nothing_and_counts(self):
        self.check("$r = $null -eq $x", "Set r to whether x is not set")
        self.check("$r = $x -eq $null", "Set r to whether x equals nothing (null)")
        self.check("$r = !$a.Count", "Set r to whether the number of items in a is zero")

    def test_references_groups_and_loop_names(self):
        self.check("[int]::TryParse($a, [ref]$n)", "Call TryParse on int with a and (n, so that the call can change it)")
        self.check("$s = $t -replace '(a)', '$1x'", "Set s to t with every match of the pattern \"(a)\" replaced by \"$1x\", where $1, $2 … stand for what the pattern captured")
        self.check("foreach ($_ in $a) { }", "For each item in a", "Do nothing here")

    def test_where_output_goes(self):
        self.check("git status 2>$null", "Run the program git with \"status\", throwing away its error messages")
        self.check("Get-Date > now.txt", "Work out the current date and time, writing what it prints to the file \"now.txt\"")
        self.check("Get-Date >> now.txt", "Work out the current date and time, adding what it prints to the end of the file \"now.txt\"")

    def test_pipelines(self):
        self.check("Get-Process | Where-Object CPU -gt 5 | ForEach-Object Name",
                   "Take the running processes, then hand what comes out to: keep those for which CPU of the current item is greater than 5, then hand what comes out to: take the Name of each one")
        self.check("$a | % { $_ }", "Take a, then hand what comes out to: for each one: send the current item on as output")

    def test_switch_leaves_and_goes_on(self):
        rows = said("switch ($x) {\n 1 { break }\n 2 { continue }\n}\n")
        self.assertIn("Leave the choice, skipping the remaining cases", rows)
        self.assertIn("Go on with the next value, skipping the remaining cases", rows)

    def test_break_in_a_loop(self):
        self.check("while ($true) { break }", "Repeat forever", "Leave the loop")

    def test_trap_and_throw(self):
        self.check("throw", "Rethrow the current exception")
        self.check("function f { throw 'no' }", "Define the function f", "Stop f and raise \"no\"")

    def test_a_module_description(self):
        self.check("@{\n  Version = '1.0'\n  Data = @{ Tags = 'a' }\n}\n",
                   "This file is a list of settings", "Version set to \"1.0\"", "Data is a group of one setting", "Tags set to \"a\"")

    def test_what_cannot_be_read_is_marked(self):
        for code in ("$x = = 1", "if $x { }", "Write-Host 'open", "data { 'x' }\n$y = @("):
            with self.subTest(code):
                report = analyze_code.analyze(code.encode(), filetypes.LANGUAGES["powershell"], "t")
                rows = [x for f in report["functions"] for x in f["rows"]]
                self.assertTrue(any(x["tag"] == "Review" for x in rows), rows)
                self.assertEqual(report["build"]["faults"], [])
                self.assertLess(*report["build"]["explained"])

    def test_nothing_is_guessed_beside_it(self):
        self.check("$a = 1\n}\n$b = 2", "Set a to 1", "Not explained: “}”", "Set b to 2")
        self.check("$x = = 1", "Not explained: “$x = = 1”")

    def test_links_to_a_class(self):
        report = analyze_code.analyze(b"class A { [void] Go() {} }\n$a = [A]::new()\n$a.Go()\n", filetypes.LANGUAGES["powershell"], "t")
        self.assertEqual([c["wanted"] for c in report["functions"][0]["calls"]], [["A.A"], ["A.Go"]])


if __name__ == "__main__":
    unittest.main()
