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
"""R: run with `python3 -m unittest test_r`."""
import unittest

import analyze_code, filetypes
from language_checks import checks

SHAPES = [
    (1, 20, [0], "f({})"), (2, 20, [0, 0], "f({}, {})"), (2, 20, [0, 0], "f({}, w = {})"), (2, 13, [13, 14], "{} + {}"), (2, 13, [13, 14], "{} - {}"),
    (2, 14, [14, 15], "{} * {}"), (2, 15, [15, 16], "{} %% {}"), (2, 18, [19, 18], "{}^{}"), (1, 17, [17], "-{}"), (1, 10, [11], "!{}"), (2, 16, [16, 17], "{}:{}"),
    (2, 11, [12, 12], "{} > {}"), (2, 11, [12, 12], "{} == {}"), (2, 15, [15, 16], "{} %in% {}"), (2, 9, [9, 10], "{} && {}"), (2, 8, [8, 9], "{} || {}"),
    (2, 9, [9, 10], "{} & {}"), (2, 8, [8, 9], "{} | {}"), (2, 20, [20, 0], "{}[{}]"), (2, 20, [20, 0], "{}[[{}]]"), (2, 20, [20, 0], "{}[{}, ]"), (2, 20, [20, 0], "{}[, {}]"),
    (3, 20, [20, 0, 0], "{}[{}, {}]"), (1, 20, [20], "{}$k"), (1, 20, [20], "{}@k"), (2, 20, [0, 0], "c({}, {})"), (2, 20, [0, 0], "list({}, {})"),
    (1, 6, [6], "function(q) {}"), (1, 20, [0], "length({})"), (1, 20, [0], "sum({})"), (2, 20, [0, 0], "max({}, {})"), (2, 20, [0, 0], "paste0({}, {})"),
    (2, 20, [0, 0], "paste({}, {})"), (1, 20, [0], "is.null({})"), (1, 20, [0], "as.character({})"), (2, 20, [0, 0], "round({}, {})"), (2, 20, [0, 0], "strsplit({}, {})"),
    (3, 20, [0, 0, 0], "ifelse({}, {}, {})"), (3, 3, [8, 8, 3], "if ({}) {} else {}"), (2, 15, [15, 16], "{} |> f({})"), (2, 15, [15, 16], "{} %||% {}"),
    (2, 20, [0, 0], "sapply({}, {})"), (2, 20, [0, 0], "lapply({}, {})"), (2, 20, [0, 0], "rep({}, {})")]

Common = checks("r", "r", expected={
    "Top-level code": ["Use the module dplyr", "Define the class Basket", "items starts as nothing (null)", "Call main"],
    "Basket.initialize": ["Set this object’s items to an empty list of texts"],
    "Basket.add": ["Set this object’s total to this object’s total plus price", "Return this object without printing it"],
    "load_stock": ["If the file path does not exist", "Show the message the text \"No stock file yet: \" then path", "Return the table read from the CSV file path"],
    "with_tax": ["Return (price times (1 plus rate)) rounded to 2 decimals"],
    "sell": ["Stop sell and raise the text \"We do not sell \" then name", "Warn about this: \"Not enough in stock\""],
    "to_order": ["Keep only the rows where count is less than low_stock", "Sort the rows by count", "Keep only the columns name and count"],
    "save_stock": ["Show the message the text \"Could not save: \" then the result of calling conditionMessage with e"],
    "main": ["Set basket to a new Basket", "Skip to the next loop round", "Call add on basket with name and price"],
}, links=("main", "sell"), good="f%d <- function(a) a + %d\n", bad="g <- function( {{{ ;\n", deep=("x <- ", "(", "1", ")", "", "if (a) {\n"), shapes=SHAPES, around=("", "x = {}", ""))


def said(code):
    report = analyze_code.analyze(code.encode(), filetypes.LANGUAGES["r"], "t")
    return [row["body"] for f in report["functions"] for row in f["rows"]], report


class Special(unittest.TestCase):
    def check(self, code, *sentences):
        rows, report = said(code)
        self.assertEqual(report["build"]["faults"], [])
        for sentence in sentences:
            self.assertIn(sentence, rows)

    def test_assignments(self):
        self.check("1 -> x\ny <<- 2\n", "Set x to 1", "Set y, which lives outside this function, to 2")
        self.check("v[i] <<- 2\n", "Outside this function, set the part of v chosen by i to 2")
        self.check("names(x) <- v\n", "Set the names in x to v")
        self.check("levels(x)[2] <- v\n", "Set the part of the categories of x at position 2 to v")

    def test_square_brackets(self):
        self.check("a <- x[-1]\n", "Set a to x without the item at position 1")
        self.check("a <- x[x > 3]\n", "Set a to the items of x where x is greater than 3")
        self.check("a <- x[i, ]\nb <- x[, j]\n", "Set a to the rows i of x", "Set b to the columns j of x")
        self.check("a <- x[1, , drop = FALSE]\n", "Set a to the rows 1 of x, kept as a table")

    def test_return_of_last_value(self):
        self.check("f <- function(x) {\n  x\n}\n", "Return x")
        self.check("f <- function(x) {\n  if (x) return(x)\n  invisible(x)\n}\n", "Return x", "Return x without printing it")

    def test_alone_at_top(self):
        self.check("x\n", "Print x")

    def test_switch_falls_through(self):
        self.check("y <- switch(x,\n  a = ,\n  b = 1,\n  2)\n", "Case \"a\" or \"b\"", "Otherwise")

    def test_pipe_in_one_line(self):
        self.check("a <- df %>% filter(x > 1)\n", "Set a to df, then keep only the rows where x is greater than 1")

    def test_own_function_hides_the_usual_one(self):
        self.check("mean <- function(x) 1\na <- mean(y)\n", "Set a to the result of calling mean with y")

    def test_missing_values_are_left_out(self):
        self.check("a <- mean(x, na.rm = TRUE)\n", "Set a to the average of x, leaving out missing values")

    def test_double_not(self):
        self.check("a <- !is.null(x)\n", "Set a to whether x is set")
        self.check("if (!length(x)) f()\n", "If the number of items in x equals 0")

    def test_formula_is_not_a_sum(self):
        self.check("m <- lm(y ~ x + z)\n", "Set m to the result of calling lm with the formula “y ~ x + z”")

    def test_raw_text(self):
        self.check("p <- r\"(a\\b)\"\n", "Set p to \"a\\\\b\"")

    def test_try(self):
        self.check("try(f(), silent = TRUE)\n", "Try the following steps; if they fail, go on without showing the error", "Call f")

    def test_s4_and_s3(self):
        self.check("setClass(\"P\", slots = c(name = \"character\"))\n", "Define the class P", "Each P keeps name, of the kind \"character\"")
        self.check("area <- function(s) UseMethod(\"area\")\narea.box <- function(s) 1\n", "This is how area works for objects of the kind box")

    def test_kept_code_and_other_filters(self):
        self.check("a <- expr(x + 1)\n", "Set a to the code “x + 1”, kept without running it")
        self.check("a <- stats::filter(x, f)\n", "Set a to the result of calling stats::filter with x and f")

    def test_on_exit_adds_or_replaces(self):
        self.check("f <- function() {\n  on.exit(g(), add = TRUE)\n  on.exit(h())\n  1\n}\n",
                   "When this function ends, however it ends: call g, in addition to what was arranged for then before",
                   "When this function ends, however it ends: call h, in place of anything arranged for then before")

    def test_last_assignment_is_given_back(self):
        self.check("f <- function(x) {\n  y <- x\n}\n", "Set y to x", "Return y")
        self.assertNotIn("Return y without printing it", said("f <- function(x) {\n  y <- x\n}\n")[0])

    def test_data_table(self):
        self.check("a <- DT[x > 3, .(n = .N), by = g]\n", "Set a to from the data table DT: the rows where x is greater than 3; work out a group with n set to .N; for each group of g")
        self.check("DT[, x := 1]\n", "Change the data table DT: set x to 1")
        self.check("DT[, x := NULL]\n", "Change the data table DT: remove the column x")
        rows, report = said("library(data.table)\nDT[i, j, g]\n")
        self.assertTrue(any("the code" in r or r.startswith("Not explained") for r in rows), rows)

    def test_rows_columns_and_side_by_side(self):
        self.check("a <- apply(m, 1, f)\nb <- apply(m, 2, f)\n", "Set a to the results of applying f to each row of m", "Set b to the results of applying f to each column of m")
        self.check("a <- Map(f, x, y)\n", "Set a to the results of applying f to the items of x and y, position by position")

    def test_watching_is_not_catching(self):
        self.check("withCallingHandlers(f(), warning = function(w) invokeRestart(\"muffleWarning\"))\n",
                   "Do the steps below, watching what they report", "Hide this warning and go on")

    def test_damaged_code_is_not_guessed(self):
        for code in ("x <- f(1,\n", "if (a { b }\n"):
            rows, report = said(code)
            self.assertEqual(report["build"]["faults"], [])
            self.assertTrue(rows and all(r.startswith("Not explained") for r in rows), rows)

    def test_unknown_sign_is_not_guessed(self):
        rows, report = said("a := 1\n")
        self.assertTrue(any("the code" in r or r.startswith("Not explained") for r in rows), rows)
        self.assertEqual(report["build"]["explained"], [0, 1])


if __name__ == "__main__":
    unittest.main()
