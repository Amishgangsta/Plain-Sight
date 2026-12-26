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
"""R (4.x, with the tidyverse, testthat, R6 and S4 that everyday scripts use): from the parser's tree to everyday steps.
Everything in R is an expression, so one method reads statements and is told what becomes of the last value."""
import re
from analyze_code import Steps
from phrases import CALLS, OPPOSITE, TESTS, Act, P, Phrase, THIS, as_step, assign, bare, binary, call, capital, closed, code, fitted, item, listed, member, q, sentences, set_to, unary, whether
from rules.common import Common, lower

# Functions everyone knows: (name, how many values without a name of their own; None for any). A capital marks something done.
KNOWN = {
    ("print", 1): "Print {0}", ("show", 1): "Print {0}",
    ("length", 1): "the number of items in {0}", ("nrow", 1): "the number of rows in {0}", ("NROW", 1): "the number of rows in {0}",
    ("ncol", 1): "the number of columns in {0}", ("nchar", 1): "the number of characters in {0}", ("dim", 1): "the numbers of rows and columns of {0}",
    ("sum", 1): "the sum of {0}", ("sum", None): "the sum of {0}", ("mean", 1): "the average of {0}", ("median", 1): "the middle value of {0}",
    ("max", None): "the largest of {0}", ("min", None): "the smallest of {0}", ("abs", 1): "{0} without its sign", ("sqrt", 1): "the square root of {0}",
    ("round", 1): "{0} rounded", ("round", 2): "{0} rounded to {1} decimals", ("floor", 1): "{0} rounded down", ("ceiling", 1): "{0} rounded up",
    ("cumsum", 1): "the running totals of {0}", ("rev", 1): "{0} in reverse order", ("sort", 1): "{0} in sorted order",
    ("order", 1): "the positions that would put {0} in order", ("order", None): "the positions that would put {0} in order",
    ("unique", 1): "{0}, without repeats", ("table", 1): "how often each value appears in {0}", ("names", 1): "the names in {0}",
    ("colnames", 1): "the column names of {0}", ("rownames", 1): "the row names of {0}", ("levels", 1): "the categories of {0}",
    ("nlevels", 1): "the number of categories of {0}", ("class", 1): "the type of {0}", ("attributes", 1): "the attributes of {0}",
    ("attr", 2): "the attribute {1} of {0}", ("environment", 1): "the environment of {0}", ("body", 1): "the body of {0}", ("diag", 1): "the diagonal of {0}",
    ("head", 1): "the first 6 entries of {0}", ("head", 2): "the first {1} entries of {0}", ("tail", 1): "the last 6 entries of {0}", ("tail", 2): "the last {1} entries of {0}",
    ("toupper", 1): "{0} in capitals", ("tolower", 1): "{0} in lower case", ("trimws", 1): "{0} without spaces around it",
    ("substr", 3): "the part of {0} from position {1} to {2}", ("substring", 3): "the part of {0} from position {1} to {2}", ("substring", 2): "the part of {0} from position {1} on",
    ("strsplit", 2): "{0} split at each {1}", ("as.character", 1): "{0} as text", ("as.numeric", 1): "{0} as a number", ("as.double", 1): "{0} as a number",
    ("as.integer", 1): "{0} as a whole number", ("as.logical", 1): "{0} as true or false", ("as.factor", 1): "{0} as categories", ("factor", 1): "{0} as categories",
    ("as.Date", 1): "{0} as a date", ("as.data.frame", 1): "{0} as a table", ("as_tibble", 1): "{0} as a table", ("as.list", 1): "{0} as a list",
    ("seq_len", 1): "the whole numbers from 1 up to {0}", ("seq_along", 1): "the positions in {0}", ("seq", 2): "the numbers from {0} to {1}", ("seq", 3): "the numbers from {0} to {1}, in steps of {2}",
    ("rep", 2): "{0} repeated {1} times", ("numeric", 1): "a list of {0} zeros", ("integer", 1): "a list of {0} zeros", ("character", 1): "a list of {0} empty texts",
    ("logical", 1): "a list of {0} false values", ("numeric", 0): "an empty list of numbers", ("integer", 0): "an empty list of whole numbers",
    ("character", 0): "an empty list of texts", ("logical", 0): "an empty list of true and false values",
    ("nargs", 0): "the number of values this function was given", ("interactive", 0): "a person is using R at the keyboard",
    ("Sys.time", 0): "the current time", ("Sys.Date", 0): "today’s date", ("getwd", 0): "the current folder", ("setwd", 1): "Make {0} the current folder",
    ("Sys.getenv", 1): "the system setting {0}", ("tempfile", 0): "a name for a temporary file", ("tempdir", 0): "the folder for temporary files",
    ("file.path", None): "the file path made of {0}", ("basename", 1): "the file name part of {0}", ("dirname", 1): "the folder part of {0}",
    ("file.exists", 1): "the file {0} exists", ("dir.exists", 1): "the folder {0} exists", ("dir.create", 1): "Create the folder {0}",
    ("unlink", 1): "Remove the file {0}", ("file.remove", 1): "Remove the file {0}", ("file.copy", 2): "Copy the file {0} to {1}", ("file.rename", 2): "Rename {0} to {1}",
    ("readLines", 1): "the lines of the file {0}", ("writeLines", 1): "Print {0}", ("writeLines", 2): "Write {0} to {1}",
    ("read.csv", 1): "the table read from the CSV file {0}", ("read_csv", 1): "the table read from the CSV file {0}", ("write.csv", 2): "Write {0} to the CSV file {1}",
    ("write_csv", 2): "Write {0} to the CSV file {1}", ("readRDS", 1): "the value saved in the file {0}", ("saveRDS", 2): "Save {0} to the file {1}",
    ("set.seed", 1): "Start the random numbers from {0}, so that they repeat the same way", ("Sys.sleep", 1): "Wait {0} seconds", ("quit", 0): "Stop the program", ("q", 0): "Stop the program",
    ("source", 1): "Run the file {0}", ("system", 1): "Run the command {0}", ("system2", 1): "Run the program {0}", ("system2", 2): "Run the program {0} with {1}",
    ("plot", 1): "Draw a chart of {0}", ("plot", 2): "Draw a chart of {1} against {0}", ("hist", 1): "Draw a histogram of {0}",
    ("inherits", 2): "{0} is a kind of {1}", ("identical", 2): "{0} is exactly the same as {1}", ("isTRUE", 1): "{0} is exactly true", ("isFALSE", 1): "{0} is exactly false",
    ("is.null", 1): "{0} is not set", ("is.na", 1): "{0} is a missing value (NA)", ("anyNA", 1): "{0} holds a missing value",
    ("is.numeric", 1): "{0} holds numbers", ("is.character", 1): "{0} holds text", ("is.logical", 1): "{0} holds true or false values",
    ("is.function", 1): "{0} is a function", ("is.list", 1): "{0} is a list", ("is.data.frame", 1): "{0} is a table", ("is.factor", 1): "{0} holds categories",
    ("is.vector", 1): "{0} is a plain list of values", ("exists", 1): "something called {0} exists", ("nzchar", 1): "{0} is not an empty text",
    ("any", 1): "at least one of {0} is true", ("all", 1): "every one of {0} is true", ("which", 1): "the positions where {0}",
    ("which.max", 1): "the position of the largest of {0}", ("which.min", 1): "the position of the smallest of {0}",
    ("setdiff", 2): "the values of {0} that are not in {1}", ("intersect", 2): "the values found in both {0} and {1}", ("union", 2): "the values found in {0} or {1}",
    ("append", 2): "{0} with {1} added at the end", ("unlist", 1): "the values of {0}, in one list", ("nchar", 2): "the size of {0}, counted as {1}",
}
# Names that answer yes or no.
MINE = {KNOWN[key, 1] for key in ("is.na", "anyNA", "is.numeric", "is.character", "is.logical", "is.function", "is.list", "is.data.frame", "is.factor", "is.vector", "isTRUE", "isFALSE",
                                "nzchar", "any", "all", "file.exists", "dir.exists", "exists")} | {KNOWN[key, 2] for key in ("inherits", "identical")} | {"{0} is not set"}
MINE |= {"{0} for at least one item", "{0} for every item", "a person is using R at the keyboard", "{0} matches the pattern {1}", "{0} contains {1}", "the module {0} is installed", "{0} was not given", "{0} counts as true"}
NOT = {"{0} is not set": "{0} is set", "a person is using R at the keyboard": "a person is not using R at the keyboard",
       "{0} is a list": "{0} is not a list", "{0} is a missing value (NA)": "{0} is not a missing value (NA)", "{0} matches the pattern {1}": "{0} does not match the pattern {1}",
       "{0} contains {1}": "{0} does not contain {1}", "{0} is a kind of {1}": "{0} is not a kind of {1}", "{0} was not given": "{0} was given", "the file {0} exists": "the file {0} does not exist",
       "the folder {0} exists": "the folder {0} does not exist"}
MINE |= set(NOT.values())
PASTED = ("the text {0}", "{0}, with spaces between the parts", "{0}, with {1} between the parts", "{0}, all joined into one text with {1} between them")
# The verbs of dplyr and its friends, said as what is done to the table. Each takes what follows the table.
VERBS = {"filter": "keep only the rows where {0}", "select": "keep only the columns {0}", "mutate": "add or change the columns: {0}", "transmute": "make the columns {0} and drop all others",
         "summarise": "work out a summary: {0}", "summarize": "work out a summary: {0}", "reframe": "work out a summary: {0}", "group_by": "group the rows by {0}", "rowwise": "handle each row as its own group, named by {0}",
         "arrange": "sort the rows by {0}", "rename": "rename columns: {0}", "count": "count the rows for each {0}", "distinct": "drop rows that repeat in {0}", "relocate": "move these columns: {0}",
         "pull": "take out the column {0}", "slice": "keep only the rows at the positions {0}", "drop_na": "drop the rows with a missing value in {0}"}
ALONE = {"ungroup": "forget the grouping", "distinct": "drop repeated rows", "rowwise": "handle each row as its own group", "count": "count the rows", "drop_na": "drop the rows with a missing value"}
JOINS = {"left_join": "add the matching columns of {0}, keeping every row", "right_join": "add the matching columns, keeping every row of {0}", "inner_join": "add the columns of {0}, keeping only rows that match",
         "full_join": "combine with all rows and columns of {0}", "semi_join": "keep only the rows that have a match in {0}", "anti_join": "keep only the rows that have no match in {0}"}
LAYERS = {"geom_point": "add the points", "geom_line": "add the lines", "geom_col": "add the bars", "geom_bar": "add bars that count the rows", "geom_histogram": "add a histogram", "geom_boxplot": "add box plots",
          "geom_smooth": "add a trend line", "geom_text": "add text labels"}
# Functions whose value is another function applied to each item.
EACH = {"lapply": "the results of applying {1} to each item of {0}, as a list", "sapply": "the results of applying {1} to each item of {0}, simplified if possible",
        "map": "the results of applying {1} to each item of {0}", "vapply": "the results of applying {1} to each item of {0}, each shaped like {2}",
        "Map": "the results of applying {0} to the items of {1}, position by position", "Filter": "the items of {1} for which {0} says yes", "Reduce": "{1} combined two at a time using {0}",
        "apply": "the results of applying {2} along dimension {1} of {0}", "mapply": "the results of applying {0} to the items of {1}, position by position, simplified if possible",
        "tapply": "the results of applying {2} to the values of {0} in each group of {1}", "do.call": "the result of calling {0} with the values in {1}",
        "walk": "Do {1} for each item of {0}"}
TAKES_FORMULA = {"map", "map2", "pmap", "imap", "walk", "keep", "discard", "map_chr", "map_dbl", "map_int", "map_lgl", "map_dfr", "across", "if_any", "if_all", "summarise_all", "mutate_all", "mutate_at", "mutate_if", "group_map", "group_modify"}
EXPECT = {"expect_equal": "Check that {0} equals {1}", "expect_identical": "Check that {0} is exactly the same as {1}", "expect_named": "Check that the names in {0} are {1}",
          "expect_s3_class": "Check that {0} is a kind of {1}", "expect_s4_class": "Check that {0} is a kind of {1}", "expect_is": "Check that {0} is a kind of {1}", "expect_type": "Check that {0} is stored as the type {1}",
          "expect_length": "Check that the number of items in {0} is {1}", "expect_match": "Check that {0} matches the pattern {1}", "expect_gt": "Check that {0} is greater than {1}",
          "expect_lt": "Check that {0} is less than {1}", "expect_gte": "Check that {0} is at least {1}", "expect_lte": "Check that {0} is at most {1}", "expect_in": "Check that {0} is in {1}",
          "expect_contains": "Check that {0} contains {1}", "expect_setequal": "Check that {0} and {1} hold the same values"}
EXPECT_ONE = {"expect_error": "Check that this raises an error: {0}", "expect_no_error": "Check that this raises no error: {0}", "expect_warning": "Check that this gives a warning: {0}",
              "expect_no_warning": "Check that this gives no warning: {0}", "expect_message": "Check that this shows a message: {0}", "expect_no_message": "Check that this shows no message: {0}",
              "expect_snapshot": "Check that what this prints has not changed: {0}", "expect_silent": "Check that this prints nothing and gives no warning: {0}", "expect_output": "Check that this prints something: {0}",
              "expect_invisible": "Check that this gives its value without printing it: {0}", "expect_visible": "Check that this gives a value that would be printed: {0}"}
# Words for a count: as a test such a value holds when it is not 0.
COUNTS = {"the number of items in {0}", "the number of rows in {0}", "the number of columns in {0}", "the number of characters in {0}", "the sum of {0}", "the number of categories of {0}"}
SIGNS = {"^": "**", "%%": "%", "%/%": "//", "%*%": "@", "&&": "and", "||": "or"}
ASSIGNS = ("<-", "<<-", "=", "->", "->>", ":=")
PIPES = ("|>", "%>%")
STANDARD_GENERICS = {"print", "summary", "format", "plot", "length", "toString", "as.character", "all.equal"}
SPECIAL_PACKAGES = {"base", "stats", "utils", "dplyr", "tidyr", "testthat", "readr", "purrr", "ggplot2", "methods", "R6", "rlang"}
NOTHING_MORE = ("return", "invisible", "stop", "abort", "cli_abort", "warning", "message", "library", "require", "requireNamespace", "stopifnot", "tryCatch", "try", "switch", "on.exit", "test_that", "it", "describe", "UseMethod", "setClass", "setGeneric", "setMethod", "setValidity")


def cap(p):
    """A step that starts with another step gets its capital there."""
    if p.key.startswith("{0}") and p.parts and isinstance(p.parts[0], Act):
        return type(p)(p.key, cap(p.parts[0]), *p.parts[1:])
    return capital(p)


def bare_name(text):
    """A name without backticks or quotes; one made of signs keeps quotation marks, so that it reads as a name."""
    if len(text) > 1 and text[0] in "`\"'" and text[-1] == text[0]:
        text = text[1:-1]
    return text if re.fullmatch(r"[\w. ]*", text) else q(text)


def plain_name(text):
    return text[1:-1] if len(text) > 1 and text[0] in "`\"'" and text[-1] == text[0] else text


class R(Common):
    CALLS = ("call",)
    BLOCKS = ("braced_expression", "program")
    NOTHING = ("null",)
    TEXTS = ("string",)
    PLAIN = ("identifier", "float", "integer", "true", "false", "null", "na", "string")
    COMPOUND = ("binary_operator", "function_definition", "if_statement")
    TRUTH = "{0} is true"

    def __init__(self, reading):
        super().__init__(reading)
        self.classes = {}  # name of a class -> its identity
        self.own = set()  # names of the functions this file defines
        self.generics = set()  # names that hand on with UseMethod
        self.assigned_truth = set()  # T or F given another value
        self.broken = set()  # lines where the parser lost its way
        self.tables = False  # the file uses data.table
        self.picking = False  # the condition being read picks rows or items
        self.in_class = False  # inside the methods of an R6 class, where self is the object

    def failed(self, n, error):
        if not n.has_error:  # damaged code has parts missing; it is shown as not explained
            super().failed(n, error)

    # ---- Looking at nodes ----
    def op(self, n):
        found = n.child_by_field_name("operator")
        return self.text(found) if found else ""

    def bare_node(self, n):
        while n is not None and n.type == "parenthesized_expression" and self.kids(n):
            n = self.kids(n)[0]
        return n

    def single(self, n):
        """A block that holds one expression is that expression."""
        while n is not None and n.type == "braced_expression" and len(self.kids(n)) == 1 and not n.has_error:
            n = self.kids(n)[0]
        return n

    def args(self, n):
        """(name or None, value node or None) for each value of a call or of square brackets; empty places are kept."""
        holder = self.part(n, "arguments")
        if holder is None:
            return []
        out, filled, commas = [], False, 0
        for c in holder.children:
            if c.type == "comma":
                if not filled:
                    out.append((None, None))
                filled, commas = False, commas + 1
            elif c.type == "argument":
                name = self.part(c, "name")
                out.append((bare_name(self.text(name)) if name else None, self.part(c, "value")))
                filled = True
            elif c.is_error:
                out.append((None, c))
                filled = True
        if commas and not filled:
            out.append((None, None))
        return out

    def fn_name(self, n):
        """(package or None, name) of the function a call names; (None, None) when it is worked out."""
        f = self.part(n, "function")
        if f is None:
            return None, None
        if f.type == "return":  # return(x) is read as a call of the word
            return None, "return"
        if f.type == "identifier":
            return None, plain_name(self.text(f))
        if f.type == "string":
            return None, self.literal(f)
        if f.type == "namespace_operator":
            package, name = self.part(f, "lhs"), self.part(f, "rhs")
            if package and name:
                return self.text(package), plain_name(self.text(name))
        return None, None

    def standard(self, n):
        """The name of a call that means what R and its usual packages mean by it."""
        package, name = self.fn_name(n)
        if name is None or package is None and name in self.own or package is not None and package not in SPECIAL_PACKAGES:
            return None
        return name

    # ---- Plain values ----
    def say_identifier(self, n):
        text = self.text(n)
        if text in ("T", "F") and text not in self.assigned_truth:
            return P("true") if text == "T" else P("false")
        if text == "self" and self.in_class:
            return THIS
        if text in (".", "_") and self.piped(n):
            return P("what came from the step before")
        return bare_name(text)

    def piped(self, n):
        for _ in range(8):
            n = n.parent
            if n is None or n.type in ("braced_expression", "function_definition"):
                return False
            if n.type == "binary_operator" and self.op(n) in PIPES:
                return True
        return False

    def say_float(self, n):
        return self.text(n)

    def say_integer(self, n):
        return self.text(n).rstrip("L")

    say_complex = say_float
    say_true = lambda self, n: P("true")
    say_false = lambda self, n: P("false")
    say_null = lambda self, n: P("nothing (null)")
    say_nan = lambda self, n: P("not a number (NaN)")
    say_inf = lambda self, n: P("infinity")
    say_na = lambda self, n: P("a missing value (NA)")
    say_dots = lambda self, n: P("any further values")
    say_break = lambda self, n: P("leave the loop")
    say_next = lambda self, n: P("skip to the next loop round")

    def say_dot_dot_i(self, n):
        return P("further value number {0}", self.text(n)[2:])

    def say_return(self, n):
        return P("leave this function")

    def literal(self, n):
        """The characters of a written text, as they stand in the source."""
        text = self.text(n)
        if text[:1] in "rR":
            found = re.match(r"""[rR](["'])(-*)[\[({](.*)[\])}]\2\1$""", text, re.S)
            return found[3].replace("\\", "\\\\") if found else text
        return text[1:-1]

    def say_string(self, n):
        return q(self.literal(n))

    def is_text(self, n):
        return n.type == "string"

    def say_parenthesized_expression(self, n):
        return self.say(self.kids(n)[0])

    def side(self, n):
        text = self.say(n)
        inner = self.bare_node(n)
        if inner is not n and inner.type in (*self.COMPOUND, "unary_operator"):
            return P("({0})", text)
        return text

    # ---- Operators ----
    def say_binary_operator(self, n):
        op, a, b = self.op(n), self.part(n, "lhs"), self.part(n, "rhs")
        if a is None or b is None or not op:
            return self.r.unknown(n)
        if op in PIPES:
            return self.pipeline(n)
        if op == ":=" and not (n.parent is not None and n.parent.type == "argument"):
            return self.r.unknown(n)
        if op in ASSIGNS:
            if op in ("->", "->>"):
                a, b = b, a
            return P("{0} (now set to {1})", self.say(a), self.value(b))
        if op == "~":
            return P("the formula {0}", code(self.text(n)))
        if op == "+" and self.is_chart(n):
            return self.chart(n)
        if op == ":":
            return P("the numbers from {0} to {1}", *[self.tight(x) for x in (a, b)])
        if op == "?":
            return self.r.unknown(n)
        left, right = self.operand(a), self.operand(b)
        if op in ("&", "|"):
            return P("{0} and {1}, item by item" if op == "&" else "{0} or {1}, item by item", left, right)
        if op in ("&&", "||"):
            return binary(SIGNS[op], self.test(a, True), self.test(b, True))
        if op in ("==", "!="):
            return binary(op, left, right)
        if op in ("%in%", "%chin%"):
            return binary("in", left, right)
        if op == "%o%":
            return P("the outer product of {0} and {1}", left, right)
        if op == "%||%":
            return binary("??", left, right)
        if op.startswith("%") and op not in SIGNS:
            return P("the result of the sign {1} between {0} and {2}", left, code(op), right)
        sign = SIGNS.get(op, op)
        if sign in ("+", "-", "*", "/", "%", "**", "//", "@", "<", ">", "<=", ">="):
            return binary(sign, left, right)
        return self.r.unknown(n)

    def operand(self, n):
        """A side of an operator. A minus or "not" in brackets keeps them, so that what it covers can be seen."""
        text = self.side(n)
        if n.type == "binary_operator" and self.op(n) == ":":
            return P("({0})", text)  # a:b comes before + - * /
        if n.type == "unary_operator" and self.op(n) in ("!", "-") and getattr(text, "key", "").startswith("not"):
            return P("({0})", text)
        if getattr(text, "key", "").startswith("{0}, then "):
            return P("({0})", text)
        key = getattr(text, "key", "")
        if key in TESTS:
            return P("({0})", whether(text, MINE))
        return whether(text, MINE) if key in MINE else text

    def tight(self, n):
        """An end of a:b, where a calculation needs brackets."""
        text = self.side(n)
        return P("({0})", text) if n.type == "binary_operator" else text

    def say_unary_operator(self, n):
        op, x = self.op(n), self.part(n, "rhs")
        if x is None:
            return self.r.unknown(n)
        if op == "!":
            injected = self.injected(n)
            return injected if injected is not None else self.negate(x)
        if op == "~":
            return P("the formula {0}", code(self.text(n)))
        if op == "?":
            return P("the help page about {0}", code(self.text(x)))
        if op == "+":
            return self.side(x)
        if op != "-":
            return self.r.unknown(n)
        inner = self.side(x)
        if x.type == "binary_operator":
            inner = P("({0})", inner)
        return unary("-", inner)

    def injected(self, n):
        """!!x and !!!x put a value into code that is kept for later; only the tidy packages mean that."""
        depth, x = 0, n
        while x is not None and x.type == "unary_operator" and self.op(x) == "!":
            depth, x = depth + 1, self.part(x, "rhs")
        holder = n.parent
        if x is None or depth not in (2, 3) or holder is None or not (holder.type == "argument" or holder.type == "binary_operator" and self.op(holder) == ":="):
            return None
        return P("the items of {0}, each put in here as a value of its own" if depth == 3 else "the value of {0}, put in here", self.side(x))

    def negate(self, x):
        text = self.test(x, True)
        inner = text
        if isinstance(text, Phrase) and text.key == "({0})" and getattr(text.parts[0], "key", "") in (*NOT, *NOT.values()):
            inner = text.parts[0]
        key = getattr(inner, "key", "")
        for a, b in NOT.items():
            if key in (a, b):
                return P(b if key == a else a, *inner.parts)
        return unary("not", bare(text))

    def test(self, n, within=False):
        if n.type == "parenthesized_expression" and self.kids(n):
            inner = self.kids(n)[0]
            text = self.test(inner)
            return P("({0})", text) if within and inner.type in self.COMPOUND else text
        if n.type == "binary_operator" and self.op(n) in ("&&", "||", "&", "|") and self.part(n, "lhs") and self.part(n, "rhs"):
            a, b = self.test(self.part(n, "lhs"), True), self.test(self.part(n, "rhs"), True)
            if self.op(n) in ("&", "|") and not self.picking:
                return P("{0} and {1}, item by item" if self.op(n) == "&" else "{0} or {1}, item by item", a, b)
            return binary("and" if self.op(n)[0] == "&" else "or", a, b)
        text = self.say(n)
        key = getattr(text, "key", "")
        if key in MINE or key in TESTS or key.startswith("whether ") or n.type in ("true", "false") or key in ("true", "false"):
            return text
        if key.startswith(("the code ", "{0} and {1}", "{0} or {1}", "not ")):
            return text
        if key in COUNTS:
            return P("{0} is not equal to {1}", text, "0")
        return P("{0} is true", text)

    def picked(self, n, within=False):
        """A condition that picks rows or items: "&" is then simply "and"."""
        kept, self.picking = self.picking, True
        try:
            return self.test(n, within)
        finally:
            self.picking = kept

    def value(self, n):
        text = self.say(n)
        key = getattr(text, "key", "")
        if key in MINE or key in ("{0} and {1}", "{0} or {1}") and self.holds_test(text):
            return P("whether {0}", text)
        return whether(text)

    def say_extract_operator(self, n):
        of_node, name = self.part(n, "lhs"), self.part(n, "rhs")
        if of_node is None:
            return self.r.unknown(n)
        of = self.side(of_node)
        if of_node.type not in ("identifier", "extract_operator", "call", "subset", "subset2") and isinstance(of, Phrase):
            of = P("({0})", of)
        field = bare_name(self.text(name)) if name is not None else ""
        if name is None:
            return self.r.unknown(n)
        if self.op(n) == "@":
            return P("the slot {0} of {1}", field, of)
        if self.text(of_node) == ".data":
            return P("the column {0}", field)
        if self.in_class and self.text(of_node) == "private":
            return P("this object’s private {0}", field)
        return member(field, of)

    def say_namespace_operator(self, n):
        package, name = self.part(n, "lhs"), self.part(n, "rhs")
        if package is None or name is None:
            return self.r.unknown(n)
        return P("{0} from the package {1}", bare_name(self.text(name)), self.text(package))

    # ---- Square brackets ----
    def define_op(self, n):
        """What := changes in a data table: (column code, value code) pairs, or None when this is not a change."""
        if n is not None and n.type == "binary_operator" and self.op(n) == ":=":
            a, b = self.part(n, "lhs"), self.part(n, "rhs")
            return [(a, b)] if a is not None and b is not None else []
        if n is not None and n.type == "call" and self.fn_name(n)[1] == ":=":
            return [(name, value) for name, value in self.args(n)]
        return None

    def data_table(self, args):
        """Whether these square brackets can only be a data table's."""
        for name, v in args:
            if name in ("by", "keyby", ".SDcols", "on") or self.define_op(v) is not None:
                return True
            if v is None:
                continue
            if v.type == "identifier" and (self.text(v) in (".N", ".SD") or self.text(v).startswith("..")):
                return True
            if v.type == "call" and self.fn_name(v)[1] == ".":
                return True
        return False

    def columns_value(self, n):
        """.(a, b = c) inside a data table is list(a, b = c)."""
        if n.type == "call" and self.fn_name(n)[1] == ".":
            given = [a for a in self.args(n) if a[1] is not None]
            return P("a group with {0}", listed(map(self.argument, given))) if given else P("an empty group")
        return self.chosen(n)

    def group_columns(self, n):
        if n.type == "call" and self.fn_name(n)[1] == "." and self.args(n):
            return listed(self.argument(a) for a in self.args(n) if a[1] is not None)
        return self.columns_value(n)

    def table_parts(self, args):
        """The rows, the work and the grouping of DT[i, j, by]; None where one of them is not understood."""
        positional = []
        for name, v in args:
            if name is None or name in ("i", "j"):
                positional.append(v)
        if len(positional) > 3:
            return None
        rows, work, by = (positional + [None] * 3)[:3]
        named = [a for a in args if a[0] not in (None, "i", "j")]
        parts, changes = [], False
        joined = any(name == "on" for name, _ in named)
        if rows is not None:
            inner = self.part(rows, "rhs") if rows.type == "unary_operator" and self.op(rows) == "!" else None
            if inner is not None and (joined or inner.type == "string"):
                parts.append(P("the rows that do not match {0}", self.columns_value(inner)))
            elif joined:
                parts.append(P("the rows that match {0}", self.columns_value(rows)))
            elif self.compares(rows):
                parts.append(P("the rows where {0}", self.picked(rows)))
            else:
                parts.append(P("the rows {0}", self.chosen(rows)))
        if work is not None:
            pairs = self.define_op(work)
            if pairs is not None:
                changes = True
                if not pairs or any(k is None or v is None for k, v in pairs):
                    return None
                for k, v in pairs:
                    target = k if isinstance(k, str) else None
                    if target is None:
                        if k.type == "parenthesized_expression":
                            target = P("named in {0}", self.side(k))
                        elif k.type == "string":
                            target = self.literal(k)
                        else:
                            target = self.say(k)
                    parts.append(P("remove the column {0}", target) if v.type == "null" else P("set {0} to {1}", target, self.columns_value(v)))
            elif work.type == "identifier" and self.text(work).startswith(".."):
                parts.append(P("the columns named in {0}", self.text(work)[2:]))
            elif work.type == "identifier" and self.text(work) == ".N":
                parts.append(P("the number of rows"))
            else:
                parts.append(P("work out {0}", self.columns_value(work)))
        if by is not None:
            named = [("by", by), *named]
        for name, v in named:
            if v is None:
                return None
            if name == "by":
                parts.append(P("for each group of {0}", self.group_columns(v)))
            elif name == "keyby":
                parts.append(P("for each group of {0}, sorted by these groups", self.group_columns(v)))
            elif name == "on":
                parts.append(P("matched on {0}", self.columns_value(v)))
            elif name == ".SDcols":
                parts.append(P("where .SD holds the columns {0}", self.columns_value(v)))
            else:
                parts.append(set_to(name, self.columns_value(v)))
        return parts, changes

    def say_subset(self, n):
        of_node, args = self.part(n, "function"), self.args(n)
        of = self.side(of_node)
        if self.data_table(args):
            found = self.table_parts(args)
            if found is None or not found[0]:
                return self.r.unknown(n)
            words = "the data table {0} after this change: {1}" if found[1] else "from the data table {0}: {1}"
            return P(words, of, self.semicolons(found[0]))
        if self.tables and len(args) >= 2 and args[1][1] is not None and args[1][1].type == "call" and self.fn_name(args[1][1])[1] not in ("c", "seq", "seq_len", "which", "rev", "order"):
            return self.r.unknown(n)  # in a data table this works something out; in a matrix it picks columns
        if self.tables and len(args) == 3 and all(a[0] is None and a[1] is not None for a in args):
            return self.r.unknown(n)  # the third place groups a data table, but is a third direction of an array
        if getattr(of, "key", "") == "the data table {0} after this change: {1}":
            of = P("({0})", of)
        if of_node.type in ("binary_operator", "unary_operator") and isinstance(of, Phrase):
            of = P("({0})", of)
        elif getattr(of, "key", "") == "{0}, with {1}" or getattr(of, "key", "").startswith("the attribute "):
            of = P("({0})", of)
        keep = [a for a in args if a[0] == "drop"]
        args = [a for a in args if a[0] != "drop"]
        named = [a for a in args if a[0] is not None]
        if named:
            text = P("the part of {0} chosen by {1}", of, listed(self.argument(a) for a in args if a != (None, None)))
        elif not args or args == [(None, None)]:
            text = P("all of {0}", of)
        elif len(args) == 1:
            text = self.part_of(of, args[0][1])
        elif len(args) == 2:
            rows, columns = (a[1] for a in args)
            for one, other, words in ((columns, rows, ("{0} without the column at position {1}", "{0} without the columns at the positions {1}")),
                                      (rows, columns, ("{0} without the row at position {1}", "{0} without the rows at the positions {1}"))):
                if one is not None and one.type == "unary_operator" and self.op(one) == "-" and self.part(one, "rhs") is not None:
                    inner = self.part(one, "rhs")
                    text = P(words[0 if inner.type in ("float", "integer") else 1], of, self.side(inner))
                    if other is not None:  # the other direction is picked from what is left
                        picked = P("the rows {1} of {0}", P("({0})", text), self.chosen(other)) if one is columns else P("the columns {1} of {0}", P("({0})", text), self.chosen(other))
                        text = picked
                    return P("{0}, with {1}", closed(text), self.argument(keep[0])) if keep else text
            if rows is not None and columns is not None:
                text = P("the cells of {0} in rows {1} and columns {2}", of, self.chosen(rows), self.chosen(columns))
            elif rows is not None:
                text = P("the rows of {0} where {1}", of, self.picked(rows)) if self.compares(rows) else P("the rows {1} of {0}", of, self.chosen(rows))
            elif columns is not None:
                text = P("the columns {1} of {0}", of, self.chosen(columns))
            else:
                text = P("all of {0}", of)
        else:
            text = P("the part of {0} at {1}", of, listed(self.chosen(a[1]) if a[1] is not None else P("every one") for a in args))
        if keep and keep[0][1] is not None and self.text(keep[0][1]) in ("FALSE", "F"):
            return P("{0}, kept as a table", closed(text))
        if keep:
            return P("{0}, with {1}", closed(text), self.argument(keep[0]))
        return text

    def semicolons(self, parts):
        text = parts[0]
        for more in parts[1:]:
            text = P("{0}; {1}", text, more)
        return text

    def compares(self, n):
        """A condition that picks items: a comparison, or such joined."""
        n = self.bare_node(n)
        if n.type == "unary_operator":
            return self.op(n) == "!"
        if n.type == "binary_operator" and self.op(n) == "%like%":
            return True
        if n.type == "call":
            return (self.standard(n) or "").startswith(("is.", "grepl")) or self.standard(n) in ("startsWith", "endsWith")
        return n.type == "binary_operator" and self.op(n) in ("==", "!=", "<", ">", "<=", ">=", "&", "|", "%in%", "%chin%", "%between%")

    def chosen(self, n):
        text = self.value(n)
        return P("({0})", text) if n.type in self.COMPOUND and self.op(n) != ":" else text

    def part_of(self, of, key):
        if key.type == "unary_operator" and self.op(key) == "-" and self.part(key, "rhs"):
            inner = self.part(key, "rhs")
            if inner.type in ("float", "integer"):
                return P("{0} without the item at position {1}", of, self.say(inner))
            if inner.type == "call" and self.standard(inner) in ("length", "nrow", "ncol"):
                return P("{0} without the item at position {1}", of, P("({0})", self.side(inner)))
            return P("{0} without the items at the positions {1}", of, self.side(inner))
        if self.compares(key):
            return P("the items of {0} where {1}", of, self.picked(key))
        if key.type in ("float", "integer"):
            return P("the part of {0} at position {1}", of, self.say(key))
        if key.type == "string":
            return P("the part of {0} called {1}", of, self.say(key))
        return P("the part of {0} chosen by {1}", of, self.chosen(key))

    def say_subset2(self, n):
        of_node, args = self.part(n, "function"), self.args(n)
        of = self.side(of_node)
        if of_node.type in ("binary_operator", "unary_operator") and isinstance(of, Phrase):
            of = P("({0})", of)
        values = [a for a in args if a[1] is not None and a[0] is None]
        extra = [a for a in args if a[0] is not None]
        if len(values) == 2 and len(args) == 2:
            return P("the cell of {0} in row {1} and column {2}", of, self.chosen(values[0][1]), self.chosen(values[1][1]))
        if len(values) != 1:
            return self.r.unknown(n)
        key = values[0][1]
        text = item(self.chosen(key), of, key.type in ("float", "integer"))
        return P("{0}, with {1}", closed(text), listed(map(self.argument, extra))) if extra else text

    # ---- Calls ----
    def argument(self, a):
        """One value of a call, with its name when it has one."""
        name, node = a
        if node is None:
            return set_to(name, P("nothing")) if name else P("an empty place")
        if node.type == "braced_expression" and len(self.kids(node)) > 1:
            text = self.block_value(node)
        else:
            text = self.bracketed(node)
        return set_to(name, text) if name else text

    def block_value(self, node):
        self.r.apart(node, lambda steps: self.inside_value(node, steps))
        return P("what the steps below give")

    def inside_value(self, node, steps):
        places, self.places = self.places, []
        with steps.inside():
            self.statement(node, steps, "value")
        self.places = places

    def bracketed(self, n):
        inner = self.single(n)
        text = self.value(inner if inner is not None else n)
        inner = inner if inner is not None else n
        key = getattr(text, "key", "")
        inner = self.bare_node(inner)
        compound = inner.type == "binary_operator" and self.op(inner) not in (":", "~") or inner.type == "if_statement"
        return P("({0})", text) if key != "({0})" and (compound and " " in text or key.startswith("{0}, then ")) else text

    def say_braced_expression(self, n):
        kids = self.kids(n)
        if len(kids) == 1 and kids[0].type == "braced_expression" and len(self.kids(kids[0])) == 1:
            inner = self.kids(kids[0])[0]
            if inner.type == "identifier":  # {{ x }}: the code a caller wrote for x is put in here
                return P("what was given as {0}, put in here", self.say(inner))
        if not kids:
            return P("an empty block")
        if len(kids) == 1:
            return self.say(kids[0])
        return self.block_value(n)

    def say_if_statement(self, n):
        test, a, b = self.part(n, "condition"), self.single(self.part(n, "consequence")), self.single(self.part(n, "alternative"))
        if test is None or a is None:
            return self.r.unknown(n)
        if a.type == "braced_expression" or b is not None and b.type == "braced_expression":
            self.r.apart(n, lambda steps: self.inside_value(n, steps))
            return P("the value chosen below")
        no = self.bracketed(b) if b is not None else P("nothing (null)")
        return P("{0} if {1}, otherwise {2}", closed(self.bracketed(a)), self.test(test), no)

    def say_statements(self, n):
        self.r.apart(n, lambda steps: self.inside_value(n, steps))
        return P("what the steps below give")

    say_for_statement = say_while_statement = say_repeat_statement = say_statements

    def say_call(self, n):
        return self.call(n)

    def call(self, n, effect=False):
        f = self.part(n, "function")
        args = self.args(n)
        if f is None:
            return self.r.unknown(n)
        name = self.standard(n)
        if name is not None:
            kept = len(self.r.later)
            found = self.special(n, name, args, effect)
            if found is not None:
                return found
            del self.r.later[kept:]
        if name is not None:
            found = self.from_table(name, args, effect)
            if found is not None:
                return found
        on, word = None, None
        if f.type == "extract_operator" and self.op(f) == "$":
            of, field = self.part(f, "lhs"), self.part(f, "rhs")
            if of is None or field is None:
                return self.r.unknown(n)
            if self.text(field) == "new" and of.type == "identifier" and self.text(of) in self.classes:
                return P("a new {0} using {1}", self.text(of), self.values_of(n, args)) if args else P("a new {0}", self.text(of))
            word, on = bare_name(self.text(field)), self.side(of)
            if self.in_class and self.text(of) == "private":
                on = P("this object’s private part")
            elif isinstance(on, Phrase) and of.type not in ("call", "identifier", "extract_operator"):
                on = P("({0})", on)
        elif f.type in ("identifier", "string"):
            word = bare_name(self.text(f)) if f.type == "identifier" else q(self.literal(f))
        elif f.type == "namespace_operator":
            word = self.text(f)
        else:
            inner = self.side(f)
            word = P("({0})", inner) if isinstance(inner, Phrase) else inner
        if not args:
            return call(word, on)
        given = self.values_of(n, args)
        return call(word, on, [given])

    def values_of(self, n, args):
        """The values of a call in words; a long list gets a row for each."""
        nodes = [a[1] for a in args if a[1] is not None]
        long = len(args) > 1 and self.lines(n) >= 3 and (len(args) > 6 or any(self.lines(x) > 1 for x in nodes) or n.end_byte - n.start_byte > 240)
        if long and not n.has_error:
            self.r.apart(n, lambda steps: self.argument_rows(args, n, steps))
            return P("the values listed below")
        return listed(self.argument(a) for a in args)

    def argument_rows(self, args, n, steps):
        with steps.inside():
            for name, node in args:
                if node is None:
                    continue
                first, last = self.r.span(node)
                if node.parent is not None and name:
                    first = self.r.span(node.parent)[0]
                text = self.argument((name, node))
                if getattr(text, "key", "") == "({0})":
                    text = text.parts[0]
                steps.add("Prepare", text if name else P("Entry: {0}", text), (first, last))

    def from_table(self, name, args, effect):
        positional = [a for a in args if a[0] is None]
        named = [a for a in args if a[0] is not None]
        if any(a[1] is None or a[1].type in ("dots", "braced_expression") or a[1].type == "unary_operator" and self.text(a[1]).startswith("!!!") for a in args) or any(self.is_placeholder(a[1]) for a in named):
            return None
        for count in (len(positional), None):
            words = KNOWN.get((name, count))
            if not words or words[0].isupper() and not effect or count is None and not positional:
                continue
            values = [self.value(positional[0][1])] if words[0].isupper() and len(positional) == 1 else [self.bracketed(a[1]) for a in positional]
            if count is None:
                values = [listed(values)]
            values = fitted(words, values)
            if not named:
                return Act(words[0].lower() + words[1:], *values) if words[0].isupper() else P(words, *values)
            text = P(words, *values)
            leave = [a for a in named if a[0] == "na.rm" and a[1].type in ("true", "identifier") and self.text(a[1]) in ("TRUE", "T")]
            rest = [a for a in named if a not in leave]
            if leave:
                text = P("{0}, leaving out missing values", closed(text))
            if rest:
                text = P("{0}, with {1}", closed(text), listed(map(self.argument, rest)))
            return Act("{0}", lower(text)) if words[0].isupper() else text
        return None

    def is_placeholder(self, n):
        return n is not None and n.type == "identifier" and self.text(n) in (".", "_")

    def special(self, n, name, args, effect):
        """The calls that need more than their values put in a sentence."""
        values = [a[1] for a in args if a[0] is None and a[1] is not None]
        named = {a[0]: a[1] for a in args if a[0] is not None and a[1] is not None}
        count = len(args)
        plain = len(values) == count
        if name == "c":
            if not args:
                return P("an empty list")
            if all(a[0] is None and a[1] is not None and a[1].type in ("float", "integer", "string", "true", "false", "na") or a[0] is not None and a[1] is not None for a in args):
                return self.group(n, "list", args, self.argument)
            if count == 1:
                return P("the values of {0}, in one list", self.argument(args[0]))
            given = self.values_of(n, args)
            long = getattr(given, "key", "") == "the values listed below"
            return P("the values listed below, joined into one list") if long else P("the values of {0}, joined into one list", given)
        if name in ("list", "tibble", "data.frame"):
            if not args:
                return P("an empty group") if name == "list" else P("an empty table")
            if name == "list":
                return self.group(n, "group", args, self.argument)
            if len(named) == count:
                return P("a table with the columns {0}", self.values_of(n, args))
            return P("a table made of {0}", self.values_of(n, args))
        if name in ("paste", "paste0") and args:
            return self.pasted(name, n, args)
        if name == "sprintf" and values and plain:
            if count == 1:
                return None
            return P("{0} filled in with {1}", self.bracketed(values[0]), listed(map(self.bracketed, values[1:])))
        if name == "glue" and count == 1 and values and values[0].type == "string":
            return P("the text {0} with the values in braces filled in", self.say(values[0]))
        if name == "cat" and effect and args and not named:
            last = values[-1] if values else None
            if last is not None and last.type == "string" and self.literal(last) == "\\n" and count > 1:
                return Act("print {0}", listed(self.argument(a) for a in args[:-1]))
            return Act("write {0} without starting a new line", listed(map(self.argument, args)))
        if name == "print" and effect and count == 1 and values:
            return Act("print {0}", self.value(values[0]))
        if name == "message" and effect and args and not named:
            return Act("show the message {0}", self.message_of(values))
        if name in ("any", "all") and count == 1 and values and self.compares(values[0]):
            return P("{0} for at least one item" if name == "any" else "{0} for every item", self.picked(values[0], True))
        if name in ("head", "tail") and count == 2 and plain and values[1].type == "unary_operator" and self.op(values[1]) == "-" and self.part(values[1], "rhs") is not None:
            words = "{0} without its last {1} items" if name == "head" else "{0} without its first {1} items"
            return P(words, self.bracketed(values[0]), self.side(self.part(values[1], "rhs")))
        if name in ("is.null", "is.na", "anyNA") and count == 1 and values:
            return None
        if name in ("grepl", "grep", "sub", "gsub", "regmatches") and len(values) >= 2:
            fixed = "fixed" in named and self.text(named["fixed"]) in ("TRUE", "T")
            rest = [a for a in args if a[0] not in (None, "fixed")] if fixed else [a for a in args if a[0] is not None]
            p, x = map(self.bracketed, values[:2])
            text = None
            if name == "grepl" and len(values) == 2:
                text = P("{0} contains {1}" if fixed else "{0} matches the pattern {1}", x, p)
            elif name == "grep" and len(values) == 2:
                text = P("the positions in {0} that hold the text {1}" if fixed else "the positions in {0} that match the pattern {1}", x, p)
            elif name in ("sub", "gsub") and len(values) == 3:
                s, to, of = p, x, self.bracketed(values[2])
                if name == "gsub":
                    text = P("{0} with every {1} replaced by {2}" if fixed else "{0} with every match of the pattern {1} replaced by {2}", of, s, to)
                else:
                    text = P("{0} with the first {1} replaced by {2}" if fixed else "{0} with the first match of the pattern {1} replaced by {2}", of, s, to)
            if text is not None and rest:
                text = P("{0}, with {1}", closed(text), listed(map(self.argument, rest)))
            return text
        if name == "ifelse" and len(args) == 3 and plain:
            test, a, b = values
            return P("item by item: {0} where {1}, otherwise {2}", closed(self.bracketed(a)), self.test(test), self.bracketed(b))
        if name in ("library", "require") and values:
            module = self.literal(values[0]) if values[0].type == "string" else self.text(values[0])
            if name == "library":
                return Act("use the module {0}", module) if effect else None
            return P("whether the module {0} could be loaded", module)
        if name == "requireNamespace" and values and values[0].type == "string":
            return P("the module {0} is installed", self.literal(values[0]))
        if name == "missing" and count == 1 and values:
            return P("{0} was not given", self.say(values[0]))
        if name == "new" and values and values[0].type == "string":
            made = self.literal(values[0])
            rest = [a for a in args if a[1] is not values[0]]
            return P("a new {0} using {1}", made, listed(map(self.argument, rest))) if rest else P("a new {0}", made)
        if name == "match.arg" and values and plain:
            return P("{0}, checked to be one of the allowed choices", self.bracketed(values[0]))
        if name == "structure" and len(values) == 1 and "class" in named and count == 2:
            return P("{0}, marked as a {1}", self.bracketed(values[0]), self.bracketed(named["class"]))
        if name == "bquote" and count == 1 and values:
            return P("the code {0}, kept without running it, with the parts marked .() filled in", code(self.text(values[0])))
        if name in ("quote", "expr", "quo") and count == 1 and values:
            return P("the code {0}, kept without running it", code(self.text(values[0])))
        if name in ("enquo", "enquos", "ensym", "substitute") and count == 1 and values:
            return P("the code written for {0}, kept without running it", self.say(values[0]))
        if name == "Recall":
            return call(P("this same function"), None, [listed(map(self.argument, args))] if args else [])
        if name == "invokeRestart" and count == 1 and values and values[0].type == "string" and self.literal(values[0]) in ("muffleWarning", "muffleMessage"):
            words = "hide this warning and go on" if self.literal(values[0]) == "muffleWarning" else "hide this message and go on"
            return Act(words) if effect else None
        if name == "NextMethod":
            return P("the result of the next version of this method") if not args else None
        if name == "return" or name == "invisible" and not effect:
            return self.bracketed(values[0]) if count == 1 and values else None
        if name in ("suppressWarnings", "suppressMessages") and count == 1 and values:
            words = "{0}, hiding any warnings" if name == "suppressWarnings" else "{0}, hiding any messages"
            inner = values[0]
            return P(words, closed(self.bracketed(inner) if not (inner.type == "braced_expression" and len(self.kids(inner)) > 1) else self.block_value(inner)))
        if name in EACH:
            return self.applied(name, args, effect)
        if name == "stopifnot" and plain and values:
            return Act("stop with an error unless {0}", listed(self.test(v) for v in values))
        if name in ("stop", "abort", "cli_abort"):
            return P("an error is raised: {0}", self.message_of(values) if values else P("an error"))
        if name == "UseMethod" and values:
            return P("the result of handing this over to the version of {0} for this kind of value", self.say(values[0]))
        if name == "on.exit" and values:
            v = values[0]
            what = self.call(v, True) if v.type == "call" else self.block_value(v) if v.type == "braced_expression" else self.value(v)
            if getattr(what, "key", "") in CALLS:
                what = lower(as_step(what))
            text = Act("when this function ends, however it ends: {0}", what)
            add = next((a for a in args[1:] if a[0] in ("add", None) and a[1] is not None), None)
            rest = [a for a in args if a[1] is not v and a is not add]
            if add is None or self.text(add[1]) in ("FALSE", "F"):
                text = Act("{0}, in place of anything arranged for then before", text)
            elif self.text(add[1]) in ("TRUE", "T"):
                text = Act("{0}, in addition to what was arranged for then before", text)
            else:
                rest = [add, *rest]
            return self.with_rest(text, rest)
        if name == "skip_if_not_installed" and values and values[0].type == "string":
            return Act("skip this test unless {0}", P("the module {0} is installed", self.literal(values[0])))
        if name in ("skip_if", "skip_if_not") and values:
            return Act("skip this test if {0}" if name == "skip_if" else "skip this test unless {0}", self.test(values[0]))
        if effect and name in EXPECT_ONE and values:
            if name == "expect_error" and count == 2 and len(values) == 2:
                return Act("check that this raises {0}: {1}", self.bracketed(values[1]), self.side(values[0]))
            text = Act(lower(P(EXPECT_ONE[name], "")).key, self.argument((None, values[0])))
            return self.with_rest(text, [a for a in args if a[1] is not values[0]])
        if effect and name in EXPECT and len(values) >= 2:
            text = Act(EXPECT[name][0].lower() + EXPECT[name][1:], *fitted(EXPECT[name], [self.bracketed(v) for v in values[:2]]))
            return self.with_rest(text, [a for a in args if a[1] not in values[:2]])
        if effect and name in ("expect_true", "expect_false") and len(values) >= 1:
            test = self.test(values[0]) if name == "expect_true" else self.negate(values[0])
            return self.with_rest(Act("check that {0}", test), [a for a in args if a[1] is not values[0]])
        if effect and name == "expect_null" and count == 1 and values:
            return Act("check that {0}", P("{0} is not set", self.bracketed(values[0])))
        found = self.verb(name, args) if self.fn_name(n)[0] in (None, "dplyr", "tidyr") else None
        if found is not None and len(args) >= 2 and args[0][0] is None and args[0][1] is not None:
            rest = self.verb(name, args[1:])
            if rest is not None:
                return P("{0}, then {1}", closed(self.bracketed(args[0][1])), rest)
        if name == "ggplot" and effect is not None:
            return self.chart(n)
        return None

    def with_rest(self, text, rest):
        return Act("{0}, with {1}", text, listed(map(self.argument, rest))) if rest else text

    def message_of(self, values):
        return self.joined([self.bracketed(v) for v in values]) if values else P("an empty message")

    def group(self, n, kind, args, say):
        """A list or group written out; a long one gets a row for each entry."""
        nodes = [a[1] for a in args if a[1] is not None]
        if len(args) > 6 and all(a[0] is None and a[1] is not None and a[1].type in self.PLAIN for a in args):
            return P("a list of {0} values, starting with {1}", len(args), listed(say(a) for a in args[:3]))
        if len(args) > 1 and self.lines(n) >= 3 and (len(args) > 6 or any(self.lines(x) > 1 for x in nodes) or n.end_byte - n.start_byte > 240) and not n.has_error:
            self.r.apart(n, lambda steps: self.argument_rows(args, n, steps))
            return P("a group with {0} entries, listed below" if kind == "group" else "a list of {0} entries, listed below", len(args))
        parts = [say(a) for a in args]
        if kind == "list":
            return P("the list {0}", listed(parts))
        return P("a group with {0}", listed(parts))

    def pasted(self, name, n, args):
        values = [a for a in args if a[0] is None]
        sep = next((a for a in args if a[0] == "sep"), None)
        collapse = next((a for a in args if a[0] == "collapse"), None)
        if not values or any(a[1] is None for a in args) or any(a[0] not in (None, "sep", "collapse") for a in args) or name == "paste0" and sep:
            return None
        texts = [self.bracketed(a[1]) for a in values]
        texts = [P("({0})", t) if getattr(t, "key", "") in PASTED else t for t in texts]
        if len(texts) == 1 and collapse:
            text = texts[0]
        else:
            text = self.joined(texts) if len(texts) > 1 else P("{0} as text", texts[0])
        if name == "paste" and len(texts) > 1:
            text = P("{0}, with {1} between the parts", text, self.bracketed(sep[1])) if sep else P("{0}, with spaces between the parts", text)
        if collapse:
            text = P("{0}, all joined into one text with {1} between them", closed(text), self.bracketed(collapse[1]))
        return text

    def applied(self, name, args, effect):
        if name in ("mapply", "Map"):
            return self.together(name, args)
        if name == "Reduce":
            return self.reduced(args)
        words = EACH[name]
        need = words.count("{")
        values = [a for a in args if a[0] is None or a[0] in ("X", "FUN", "FUN.VALUE", "MARGIN", ".x", ".f", "f", "x", "INDEX", "what", "args")]
        if len(values) < need or any(a[1] is None for a in values[:need]):
            return None
        said = [self.applied_value(name, a[1]) for a in values[:need]]
        if name == "apply" and self.text(values[1][1]).rstrip("L") in ("1", "2"):
            words = "the results of applying {1} to each row of {0}" if self.text(values[1][1]).startswith("1") else "the results of applying {1} to each column of {0}"
            said = [said[0], said[2]]
        said = fitted(words, said)
        text = Act(words[0].lower() + words[1:], *said) if words[0].isupper() else P(words, *said)
        rest = [a for a in args if a not in values[:need]]
        if rest:
            words = "{0}, also handing it {1}"
            given = listed(map(self.argument, rest))
            text = Act(words, text, given) if isinstance(text, Act) else P(words, closed(text), given)
        return text

    def together(self, name, args):
        """mapply and Map take the items of all the lists side by side."""
        function = next((a for a in args if a[0] in ("FUN", "f")), None) or next((a for a in args if a[0] is None), None)
        if function is None or function[1] is None:
            return None
        rest = [a for a in args if a is not function]
        lists = [a for a in rest if a[0] not in ("SIMPLIFY", "MoreArgs", "USE.NAMES")]
        options = [a for a in rest if a not in lists]
        if not lists or any(a[1] is None for a in rest):
            return None
        words = "the results of applying {0} to the items of {1}, position by position" + (", simplified if possible" if name == "mapply" else "")
        text = P(words, *fitted(words[:words.index("{1}")], [self.applied_value(name, function[1])]), listed(self.bracketed(a[1]) for a in lists))
        return P("{0}, with {1}", closed(text), listed(map(self.argument, options))) if options else text

    def reduced(self, args):
        names = {"f": 0, "x": 1, "init": 2}
        given, free, options = [None] * 3, [], []
        for a in args:
            if a[1] is None:
                return None
            if a[0] in names:
                given[names[a[0]]] = a[1]
            elif a[0] is None:
                free.append(a[1])
            else:
                options.append(a)
        for i in range(3):
            if given[i] is None and free:
                given[i] = free.pop(0)
        f, x, start = given
        if f is None or x is None or free:
            return None
        text = P("{1} combined two at a time using {0}", self.applied_value("Reduce", f), self.bracketed(x))
        if start is not None:
            text = P("{0}, starting from {1}", closed(text), self.bracketed(start))
        for a in options:
            if a[0] == "accumulate" and self.text(a[1]) in ("TRUE", "T"):
                text = P("{0}, keeping every result on the way", closed(text))
            else:
                text = P("{0}, with {1}", closed(text), self.argument(a))
        return text

    def applied_value(self, name, n):
        """A function handed over to be run on each item; a formula stands for one in some packages."""
        if n.type == "unary_operator" and self.op(n) == "~" and name in TAKES_FORMULA:
            return P("a small function that gives {0}", self.value(self.part(n, "rhs")))
        text = self.bracketed(n)
        return P("({0})", text) if getattr(text, "key", "").startswith("a function") else text

    # ---- Pipes ----
    def stages(self, n):
        """The start of a pipe and the steps it goes through."""
        stages = []
        while n.type == "binary_operator" and self.op(n) in PIPES and self.part(n, "lhs") and self.part(n, "rhs"):
            stages.append(self.part(n, "rhs"))
            n = self.part(n, "lhs")
        return n, stages[::-1]

    def pipeline(self, n, effect=False):
        base, stages = self.stages(n)
        if not stages:
            return self.r.unknown(n)
        start = self.bracketed(base)
        if len(stages) == 1 and self.lines(n) < 3:
            return P("{0}, then {1}", closed(start), self.stage(stages[0]))
        if len(stages) == 1 and self.lines(stages[0]) == 1:
            return P("{0}, then {1}", closed(start), self.stage(stages[0]))
        self.r.apart((self.r.span(stages[0])[0] - 1, self.r.span(n)[1] + 1), lambda steps: self.stage_rows(stages, n, steps))
        words = "the result of {0} calls in a row on {1}, listed below"
        return Act("make {0} calls in a row on {1}, listed below", len(stages), start) if effect else P(words, len(stages), start)

    def stage_rows(self, stages, n, steps):
        with steps.inside():
            for i, s in enumerate(stages):
                first, last = self.r.span(s)
                if i + 1 < len(stages):
                    last = max(last, self.r.span(stages[i + 1])[0] - 1) if self.r.span(stages[i + 1])[0] > last else last
                if not s.has_error:
                    steps.add("Action", cap(self.stage(s)), (first, last))
                else:
                    steps.unknown(s)

    def stage(self, s):
        """What one step of a pipe does to what it is handed."""
        if s.type == "call":
            name = self.standard(s)
            args = self.args(s)
            if name is not None and not any(self.is_placeholder(a[1]) for a in args):
                found = self.verb(name, args) if self.fn_name(s)[0] in (None, "dplyr", "tidyr") else None
                if found is not None:
                    return found
                if name in LAYERS or name == "ggplot":
                    return self.layer(s)
            f = self.part(s, "function")
            word = self.text(f) if f.type in ("identifier", "namespace_operator") else self.side(f)
            given = self.values_of(s, args) if args else None
            return Act("call {0} with {1}", word, given) if given else Act("call {0}", word)
        if s.type == "identifier":
            return Act("call {0}", self.text(s))
        return Act("hand it to {0}", self.bracketed(s))

    def verb(self, name, args):
        if name not in VERBS and name not in ALONE and name not in JOINS or any(a[1] is None for a in args):
            return None
        if name in JOINS:
            if not args or args[0][0] not in (None, "y"):
                return None
            text = Act(JOINS[name], self.bracketed(args[0][1]))
            by = [a for a in args[1:] if a[0] == "by" or a[0] is None]
            if by[:1]:
                text = Act("{0}, matching on {1}", text, self.bracketed(by[0][1]))
            rest = [a for a in args[1:] if a not in by[:1]]
            return self.with_rest(text, rest)
        options = [a for a in args if a[0] and a[0].startswith(".")]
        main = [a for a in args if a not in options]
        if not main:
            if name not in ALONE:
                return None
            return self.with_rest(Act(ALONE[name]), options)
        if name not in VERBS:
            return None
        if name == "filter":
            if any(a[0] for a in main):
                return None
            said = [self.picked(a[1], True) for a in main]
            text = said[0]
            for more in said[1:]:
                text = P("{0} and {1}", text, more)
        elif len(main) > 4 and self.lines(args[0][1].parent.parent) >= 3 and not args[0][1].parent.parent.parent.has_error:
            holder = main[0][1].parent.parent.parent
            text = self.values_of(holder, main)
        else:
            text = listed(self.sorted_by(a) for a in main)
        return self.with_rest(Act(VERBS[name], text), options)

    def sorted_by(self, a):
        name, node = a
        if node.type == "call" and self.standard(node) == "desc" and len(self.args(node)) == 1 and name is None:
            return P("{0} from high to low", self.argument(self.args(node)[0]))
        if node.type == "binary_operator" and self.op(node) == ":=":
            left = self.part(node, "lhs")
            return set_to(self.say(left), self.bracketed(self.part(node, "rhs")))
        return self.argument(a)

    # ---- Charts ----
    def terms(self, n):
        out = []
        while n.type == "binary_operator" and self.op(n) == "+" and self.part(n, "lhs") and self.part(n, "rhs"):
            out.append(self.part(n, "rhs"))
            n = self.part(n, "lhs")
        return [n, *reversed(out)]

    def is_layer(self, n):
        if n.type != "call":
            return False
        name = self.standard(n) or ""
        return name.startswith(("geom_", "stat_", "scale_", "theme", "facet_", "coord_")) or name in ("labs", "ggtitle", "xlab", "ylab", "guides", "xlim", "ylim", "annotate", "ggplot")

    def is_chart(self, n):
        return any(map(self.is_layer, self.terms(n)))

    def chart(self, n):
        terms = self.terms(n) if n.type == "binary_operator" else [n]
        base, layers = terms[0], terms[1:]
        if base.type == "call" and self.standard(base) == "ggplot":
            args = self.args(base)
            data = [a for a in args if a[0] in (None, "data") and a[1] is not None and self.standard_call(a[1]) != "aes"]
            look = [a for a in args if a[1] is not None and self.standard_call(a[1]) == "aes"]
            text = P("a chart of {0}", self.bracketed(data[0][1])) if data else P("a chart")
            if look:
                text = P("{0}, with {1}", text, self.mapping(look[0][1]))
        elif base.type == "binary_operator" and self.op(base) in PIPES:
            text = P("a chart of {0}", P("({0})", self.pipeline(base)))
        else:
            text = P("the chart {0}", self.side(base))
        if not layers:
            return text
        if len(layers) == 1 and self.lines(n) < 3:
            return P("{0}, then {1}", text, self.layer(layers[0]))
        self.r.apart((self.r.span(layers[0])[0] - 1, self.r.span(n)[1] + 1), lambda steps: self.layer_rows(layers, steps))
        return P("{0}, built with the layers listed below", text)

    def standard_call(self, n):
        return self.standard(n) if n.type == "call" else None

    def mapping(self, n):
        out = []
        for i, a in enumerate(self.args(n)):
            if a[1] is None:
                continue
            key = a[0] or ("x" if i == 0 else "y" if i == 1 else None)
            value = self.bracketed(a[1])
            out.append(P("{0} across", value) if key == "x" else P("{0} upward", value) if key == "y" else set_to(key, value) if key else value)
        return listed(out) if out else P("nothing")

    def layer_rows(self, layers, steps):
        with steps.inside():
            for x in layers:
                if x.has_error:
                    steps.unknown(x)
                else:
                    steps.add("Action", cap(self.layer(x)), x)

    def layer(self, x):
        if x.type != "call":
            return Act("add the layer {0}", self.bracketed(x))
        name = self.standard(x) or self.text(self.part(x, "function"))
        args = self.args(x)
        if name == "labs" and args:
            return Act("add the labels: {0}", self.values_of(x, args))
        if name in LAYERS:
            text = Act(LAYERS[name])
        elif name == "theme" or name.startswith("theme_"):
            text = Act("use the look {0}", name)
        else:
            text = Act("add the layer {0}", name)
        if not args:
            return text
        if len(args) == 1 and self.standard_call(args[0][1] or x) == "aes" and args[0][1] is not x:
            return Act("{0}, with {1}", text, self.mapping(args[0][1]))
        return self.with_rest(text, args)

    # ---- Functions ----
    def params(self, n):
        out = []
        holder = self.part(n, "parameters")
        for c in self.kids(holder) if holder else ():
            if c.type != "parameter":
                continue
            name, default = self.part(c, "name"), self.part(c, "default")
            if name is None:
                continue
            if name.type == "dots":
                out.append(P("any further values"))
            elif default is not None:
                inner = self.single(default)
                out.append(P("{0} (default {1})", bare_name(self.text(name)), self.bracketed(inner) if inner.type != "braced_expression" else code(self.text(default))))
            else:
                out.append(bare_name(self.text(name)))
        return out

    def say_function_definition(self, n):
        body = self.part(n, "body")
        given = self.params(n)
        if body is None:
            return self.r.unknown(n)
        inner = self.single(body)
        if inner.type == "call" and self.standard(inner) == "return" and len(self.args(inner)) == 1 and self.args(inner)[0][1] is not None:
            inner = self.args(inner)[0][1]
        if inner.type == "braced_expression" and not self.kids(inner):
            return P("a function that does nothing")
        if inner.type not in ("braced_expression", "for_statement", "while_statement", "repeat_statement") and self.lines(n) < 3 and not (inner.type == "call" and self.standard(inner) in NOTHING_MORE):
            result = self.value(inner)
            listed_ = listed(given)
            return P("a small function: given {0}, it gives {1}", listed_, result) if given else P("a small function that gives {0}", result)
        self.r.apart(body, lambda steps: self.inline_function(given, body, steps))
        return P("a function given {0}, shown below", listed(given)) if given else P("a function, shown below")

    def inline_function(self, given, body, steps):
        label = P("The function given {0}", listed(given)) if given else P("The function used here")
        steps.add("Function", label, self.r.span(body), body)
        name, steps.name, places, self.places = steps.name, P("this function"), self.places, []
        with steps.inside(label):
            self.statement(body, steps, "return")
        steps.name, self.places = name, places

    def define(self, name, at, n, steps, label=None):
        """A function that has a name: a step where it is defined, and a record with its own steps."""
        body = self.part(n, "body")
        if body is None:
            return steps.unknown(at)
        steps.add("Prepare", label or P("Define the function {0}", bare_name(name)), at, body)
        inner = Steps(self.r, f"{self.owner_name}.{name}" if self.owner_name else name, self.owner)
        kind = next((g for g in self.generics | STANDARD_GENERICS if name.startswith(g + ".") and len(name) > len(g) + 1), None)
        if kind and not self.owner:
            inner.add("Prepare", P("This is how {0} works for objects of the kind {1}", kind, name[len(kind) + 1:]), (self.r.span(at)[0],) * 2)
        places, self.places = self.places, []
        self.statement(body, inner, None if self.owner and name == "initialize" else "return")  # what "initialize" gives is not used
        self.places = places
        params = self.params(n)
        record = self.r.function(inner.name, at, inner, params, f"{name}({', '.join(params)})", self.remark(at), self.owner, body)
        self.separate.add(n.id)
        self.separate.add(body.id)
        self.trace(body, record, {})

    def remark(self, n):
        """The comment lines directly above a definition; in roxygen ones, what stands before the first tag."""
        at, parts, row = n.prev_sibling, [], n.start_point.row
        while at is not None and at.type == "comment" and at.end_point.row >= row - 1:
            before = at.prev_sibling
            if before is not None and before.end_point.row == at.start_point.row and before.type != "comment":
                break
            parts.insert(0, self.text(at))
            row, at = at.start_point.row, before
        lines = []
        for line in parts:
            line = re.sub(r"^#+'?", "", line).strip()
            if line.startswith("@"):
                break
            lines.append(line.strip("-=# "))
        return self.clean("\n".join(lines))

    # ---- Statements ----
    def damaged(self, n):
        """Something in the statement itself, outside the blocks inside it, could not be read."""
        stack = [n]
        while stack:
            for c in stack.pop().children:
                if c.is_missing or c.is_error and c.parent.type != "braced_expression":
                    return True
                if c.has_error and c.type != "braced_expression":
                    stack.append(c)
        return False

    def step(self, n, steps):
        self.statement(n, steps)

    def block(self, n, steps, skip=None):
        self.statement(n, steps)

    def statement(self, n, steps, gives=None):
        """`gives`: what becomes of the value of the last expression: "return", "value" (of a block used as one), or nothing."""
        if n is None:
            return
        if n.is_error:
            return self.salvage(n, steps)
        if n.type in self.BLOCKS:
            kids = self.kids(n)
            for i, c in enumerate(kids):
                self.statement(c, steps, gives if i == len(kids) - 1 else None)
            return
        first, last = self.r.span(n)
        if first == last and first in self.broken:  # scraps of a line that could not be read
            return steps.unknown(n)
        if n.has_error and self.damaged(n):
            return steps.unknown(n)
        before = len(steps.rows)
        try:
            self.one(n, steps, gives)
        except self.FAILURES as e:
            self.failed(n, e)
            del steps.rows[before:]
            steps.unknown(n)
        self.r.later = []

    def one(self, n, steps, gives):
        kind = n.type
        if kind == "parenthesized_expression" and self.kids(n):
            return self.one(self.kids(n)[0], steps, gives)
        method = getattr(self, "step_" + kind, None)
        if method:
            return method(n, steps, gives)
        if kind == "subset" and self.data_table(self.args(n)):  # := changes the table itself; nothing is printed
            found = self.table_parts(self.args(n))
            if found and found[1]:
                return steps.add("Action", P("Change the data table {0}: {1}", self.side(self.part(n, "function")), self.semicolons(found[0])), n)
        if kind == "binary_operator":
            op = self.op(n)
            if op in ASSIGNS and op != ":=":
                return self.assignment(n, steps, gives)
            if op in PIPES:
                if gives:
                    return self.give(n, steps, gives)
                text = self.pipeline(n, True)
                if not isinstance(text, Act):
                    text = Act("take {0}", text)
                return steps.add("Action", cap(text), n)
        if kind == "string" and self.documented(n, steps) or kind == "null" and self.documented(n, steps):
            return steps.add("Prepare", P("Only a place for the description written above"), n)
        if gives:
            return self.give(n, steps, gives)
        text = self.value(n)
        top = n.parent is not None and n.parent.type == "program"
        if kind == "binary_operator" and self.op(n) == "+" and self.is_chart(n):
            return steps.add("Action", P("Draw {0}", text), n)
        if kind == "function_definition":
            return steps.add("Prepare", P("Make {0}", text), n)
        steps.add("Action", P("Print {0}", text) if top else P("Work out {0}", text), n)

    def documented(self, n, steps):
        return n.parent is not None and n.parent.type == "program" and n.prev_sibling is not None and n.prev_sibling.type == "comment" and self.text(n.prev_sibling).startswith("#'")

    def give(self, n, steps, gives):
        text = self.value(n)
        steps.add("Return", P("Return {0}", text) if gives == "return" else P("Give back {0}", text), n)

    def step_if_statement(self, n, steps, gives=None):
        test, body = self.part(n, "condition"), self.part(n, "consequence")
        if test is None or body is None:
            return steps.unknown(n)
        label = P("If {0}", self.test(test))
        steps.add("Check", label, n, body)
        self.branch(label, body, steps, gives)
        at = self.part(n, "alternative")
        while at is not None:
            if at.type == "if_statement" and self.part(at, "condition") is not None and self.part(at, "consequence") is not None:
                body = self.part(at, "consequence")
                label = P("Otherwise, if {0}", self.test(self.part(at, "condition")))
                steps.add("Else", label, at, body, test=True)
                self.branch(label, body, steps, gives)
                at = self.part(at, "alternative")
            else:
                label = P("Otherwise")
                line = self.r.span(at)[0]
                before = at.prev_sibling
                if before is not None and before.type == "else":
                    line = self.r.span(before)[0]
                steps.add("Else", label, (line, self.r.span(at)[1]), at)
                self.branch(label, at, steps, gives)
                at = None

    def branch(self, label, body, steps, gives, kind=None):
        with steps.inside(label):
            if body.type == "braced_expression" and not self.kids(body):
                return steps.add("Prepare", P("Do nothing here"), body)
            if kind:
                with self.place(kind):
                    self.statement(body, steps, gives)
            else:
                self.statement(body, steps, gives)

    def step_for_statement(self, n, steps, gives=None):
        name, of, body = self.part(n, "variable"), self.part(n, "sequence"), self.part(n, "body")
        if name is None or of is None or body is None:
            return steps.unknown(n)
        name = self.say(name)
        if of.type == "binary_operator" and self.op(of) == ":":
            label = P("For each {0} from {1} to {2}", name, self.tight(self.part(of, "lhs")), self.tight(self.part(of, "rhs")))
        else:
            label = P("For each {0} in {1}", name, self.value(of))
        steps.add("Loop", label, n, body)
        self.branch(label, body, steps, None, "loop")

    def step_while_statement(self, n, steps, gives=None):
        test, body = self.part(n, "condition"), self.part(n, "body")
        if test is None or body is None:
            return steps.unknown(n)
        label = P("Repeat forever") if test.type == "true" else P("Repeat while {0}", self.test(test))
        steps.add("Loop", label, n, body)
        self.branch(label, body, steps, None, "loop")

    def step_repeat_statement(self, n, steps, gives=None):
        body = self.part(n, "body")
        if body is None:
            return steps.unknown(n)
        label = P("Repeat forever")
        steps.add("Loop", label, n, body)
        self.branch(label, body, steps, None, "loop")

    def step_break(self, n, steps, gives=None):
        steps.add("Exit", P("Leave the loop"), n)

    def step_next(self, n, steps, gives=None):
        steps.add("Exit", P("Skip to the next loop round"), n)

    def step_return(self, n, steps, gives=None):
        steps.add("Return", P("Leave this function"), n)

    def step_function_definition(self, n, steps, gives=None):
        if not gives:
            return steps.add("Prepare", P("Make {0}", self.say(n)), n)
        self.give(n, steps, gives)

    # ---- Assignments ----
    def assignment(self, n, steps, gives):
        op, a, b = self.op(n), self.part(n, "lhs"), self.part(n, "rhs")
        if a is None or b is None:
            return steps.unknown(n)
        if op in ("->", "->>"):
            a, b, op = b, a, op[:-1].replace("-", "<-") if op == "->" else "<<-"
        targets = [a]
        while b.type == "binary_operator" and self.op(b) in ("<-", "=") and self.part(b, "lhs") and self.part(b, "rhs"):
            targets.append(self.part(b, "lhs"))
            b = self.part(b, "rhs")
        outer = op == "<<-"
        inner = b
        while inner.type == "parenthesized_expression" and self.kids(inner):
            inner = self.kids(inner)[0]
        if len(targets) == 1 and a.type in ("identifier", "string", "extract_operator") and not outer:
            name = plain_name(self.text(a))
            if inner.type == "function_definition":
                self.define(name, n, inner, steps)
                return
            if inner.type == "call" and a.type == "identifier":
                made = self.standard_call(inner)
                if made in ("R6Class",):
                    return self.r6_class(name, n, inner, steps)
                if made == "setRefClass":
                    return self.reference_class(name, n, inner, steps)
        said = []
        replaced = []
        for t in targets:
            if t.type == "call":
                f = self.standard(t)
                args = self.args(t)
                if f in ("names", "colnames", "rownames", "levels", "class", "attributes", "environment", "body", "diag") and len(args) == 1 or f == "attr" and len(args) == 2:
                    said.append(self.say(t))
                elif f == "is.na" and len(args) == 1:
                    if len(targets) > 1:
                        return steps.unknown(n)
                    return steps.add("Action", P("Mark as missing (NA) the items of {0} chosen by {1}", self.argument(args[0]), self.value(b)), n)
                elif f == "substr" and len(args) == 3:
                    said.append(self.say(t))
                elif args and args[0][1] is not None:
                    replaced.append((self.text(self.part(t, "function")), args))
                else:
                    return steps.unknown(n)
            else:
                said.append(self.say(t))
        if replaced and said:
            return steps.unknown(n)
        name = listed(said)
        if len(targets) == 1 and self.needs_rows(inner):
            words = P("Set {0}, which lives outside this function, to {1}", name, P("what the steps below give")) if outer else P("Set {0} to {1}", name, P("what the steps below give"))
            if replaced:
                return steps.unknown(n)
            steps.add("Prepare" if a.type == "identifier" else "Action", words, n, inner)
            places, self.places = self.places, []
            with steps.inside():
                self.statement(inner, steps, "value")
            self.places = places
            return
        value = self.value(b)
        if replaced:
            changes = []
            for f, args in reversed(replaced):
                rest = listed(map(self.argument, args[1:]))
                of = self.argument(args[0])
                changes.append(P("Change {0} with the replacement function {1}, giving it {2}", of, f, P("{0} and {1}", rest, value) if rest else value))
            text = sentences(*changes)
        elif outer:
            plain = all(t.type in ("identifier", "string") for t in targets)
            text = P("Set {0}, which lives outside this function, to {1}" if plain else "Outside this function, set {0} to {1}", name, value)
        else:
            text = assign("=", name, value)
        tag = "Action" if any(t.type != "identifier" for t in targets) or inner.type == "call" else "Prepare"
        steps.add(tag, text, n)
        if gives:
            kept = said[0] if said and targets[0].type == "identifier" else value  # an assignment gives the value stored
            steps.add("Return", P("Return {0}", kept) if gives == "return" else P("Give back {0}", kept), (self.r.span(n)[1],) * 2)

    def needs_rows(self, n):
        """A value that is made by several steps."""
        if n.type in ("for_statement", "while_statement", "repeat_statement"):
            return True
        if n.type == "braced_expression":
            return len(self.kids(n)) > 1
        if n.type == "if_statement":
            return self.lines(n) > 1
        if n.type == "call":
            name = self.standard_call(n)
            return name in ("tryCatch", "switch", "withCallingHandlers") or name == "local" and self.lines(n) > 1
        return False

    # ---- Calls that are steps ----
    def step_call(self, n, steps, gives=None):
        name = self.standard(n)
        args = self.args(n)
        values = [a[1] for a in args if a[0] is None and a[1] is not None]
        if name in ("stop", "abort", "cli_abort") and not any(a[1] is None for a in args):
            return steps.add("Exit", self.raises(self.message_of(values) if values else P("an error"), steps), n)
        if name == "warning" and values:
            return steps.add("Action", P("Warn about this: {0}", self.message_of(values)), n)
        if name == "return":
            if not args:
                return steps.add("Return", P("Leave this function"), n)
            if len(args) == 1 and values:
                inner = values[0]
                if inner.type == "call" and self.standard(inner) == "invisible":
                    hidden = self.args(inner)
                    text = P("Return {0} without printing it", self.bracketed(hidden[0][1])) if len(hidden) == 1 and hidden[0][1] is not None else P("Leave this function")
                    return steps.add("Return", text, n)
                return steps.add("Return", P("Return {0}", self.value(inner)), n)
        if name == "invisible" and gives and len(args) <= 1:
            text = self.value(values[0]) if values else P("nothing (null)")
            return steps.add("Return", P("Return {0} without printing it", text) if gives == "return" else P("Give back {0}", text), n)
        if name == "stopifnot" and values and len(values) == len(args):
            return steps.add("Guard", P("Stop with an error unless {0}", listed(self.test(v) for v in values)), n)
        if name in ("library", "require") and values and len(args) == 1:
            module = self.literal(values[0]) if values[0].type == "string" else self.text(values[0])
            return steps.add("Prepare", P("Use the module {0}", module), n)
        if name == "withCallingHandlers" and values:
            return self.watched(n, args, steps, gives)
        if name == "tryCatch" and values:
            return self.try_catch(n, args, steps, gives)
        if name == "try" and values:
            return self.try_quietly(n, args, steps, gives)
        if name == "switch" and len(args) >= 2 and args[0][1] is not None:
            return self.switch(n, args, steps, gives)
        if name == "UseMethod" and values:
            return steps.add("Return", P("Hand this over to the version of {0} for this kind of value", self.say(values[0])), n)
        if name in ("test_that", "it", "describe") and len(args) == 2 and len(values) == 2 and values[1].type == "braced_expression":
            words = "The test called {0}" if name != "describe" else "Tests about {0}"
            label = P(words, self.say(values[0]))
            steps.add("Function", label, n, values[1])
            return self.branch(label, values[1], steps, None)
        if name == "local" and len(args) == 1 and values and values[0].type == "braced_expression":
            label = P("Do the steps below; names created there are forgotten afterwards")
            steps.add("Prepare", label, n, values[0])
            return self.branch(None, values[0], steps, gives)
        if name in ("setClass",) and values and values[0].type == "string":
            return self.s4_class(n, args, steps)
        if name == "setGeneric" and len(values) >= 1 and values[0].type == "string":
            return steps.add("Prepare", P("Define {0}, a function that works differently for each class", self.literal(values[0])), n)
        if name in ("setMethod", "setValidity") and args:
            method = self.s4_method(name, n, args, steps)
            if method is not False:
                return method
        named = self.fn_name(n)[1]
        effect = not gives or name in ("print", "message", "cat", "writeLines", "plot", "hist", "library", "set.seed", "on.exit", "stopifnot", "writeRDS", "saveRDS", "write.csv", "write_csv", "source") or (name or "").startswith("expect_")
        if not effect:
            return self.give(n, steps, gives)
        text = self.call(n, True)
        if named is None and not isinstance(text, Phrase):
            return steps.unknown(n)
        if isinstance(text, Act):
            text = cap(text) if text.key != "{0}" else cap(text.parts[0])
        else:
            text = as_step(text)
        steps.add("Action", text, n)

    def handler(self, n, label, node, steps, gives):
        """What a tryCatch runs for one kind of condition."""
        if node.type == "function_definition":
            body = self.part(node, "body")
            params = self.params(node)
            return body, str(params[0]) if params else None
        return None, None

    def try_catch(self, n, args, steps, gives):
        body = next((a for a in args if a[0] in (None, "expr") and a[1] is not None), None)
        others = [a for a in args if a is not body and a != (None, None)]
        if body is None or any(a[0] is None or a[1] is None for a in others):
            return steps.unknown(n)
        body = body[1]
        steps.add("Try", P("Try the following steps"), n, body)
        self.branch(None, body, steps, gives, "try" if any(a[0] != "finally" for a in others) else None)
        for name, node in sorted(others, key=lambda a: a[0] == "finally"):
            first = self.r.span(node.parent)[0]
            if name == "finally":
                steps.add("Prepare", P("Whatever happened above, finish with these steps"), (first, self.r.span(node)[1]), node)
                self.branch(None, node, steps, None)
                continue
            kind = P("an error") if name == "error" else P("a warning") if name == "warning" else P("a message") if name == "message" else P("a condition of the kind {0}", name)
            if node.type == "function_definition" and self.part(node, "body") is not None:
                params, inner = self.params(node), self.part(node, "body")
                if params:
                    label = P("If the preceding steps raise {0} (called {1}), handle it here", kind, params[0])
                else:
                    label = P("If the preceding steps raise {0}, handle it here", kind)
                steps.add("Catch", label, (first, self.r.span(node)[1]), inner)
                self.branch(label, inner, steps, gives)
            else:
                steps.add("Catch", P("If the preceding steps raise {0}, hand it to {1}", kind, self.bracketed(node)), (first, self.r.span(node)[1]))

    def watched(self, n, args, steps, gives):
        """withCallingHandlers: the handlers run at the moment of a warning or message, and the steps then go on."""
        body = next((a for a in args if a[0] in (None, "expr") and a[1] is not None), None)
        others = [a for a in args if a is not body and a != (None, None)]
        if body is None or any(a[0] is None or a[1] is None for a in others):
            return steps.unknown(n)
        steps.add("Try", P("Do the steps below, watching what they report"), n, body[1])
        self.branch(None, body[1], steps, gives)
        for name, node in others:
            first = self.r.span(node.parent)[0]
            kind = P("an error") if name == "error" else P("a warning") if name == "warning" else P("a message") if name == "message" else P("a condition of the kind {0}", name)
            if node.type == "function_definition" and self.part(node, "body") is not None:
                params, inner = self.params(node), self.part(node, "body")
                label = P("Whenever they raise {0} (called {1}), do this at that moment", kind, params[0]) if params else P("Whenever they raise {0}, do this at that moment", kind)
                steps.add("Catch", label, (first, self.r.span(node)[1]), inner)
                self.branch(label, inner, steps, None)
            else:
                steps.add("Catch", P("Whenever they raise {0}, hand it to {1}", kind, self.bracketed(node)), (first, self.r.span(node)[1]))

    def try_quietly(self, n, args, steps, gives):
        body = args[0]
        if body[0] not in (None, "expr") or body[1] is None:
            return steps.unknown(n)
        quiet = next((a for a in args[1:] if a[0] in ("silent", None)), None)
        hidden = quiet is not None and quiet[1] is not None and self.text(quiet[1]) in ("TRUE", "T")
        label = P("Try the following steps; if they fail, go on without showing the error") if hidden else P("Try the following steps; if they fail, show the error and go on")
        steps.add("Try", label, n, body[1])
        self.branch(None, body[1], steps, gives)

    def switch(self, n, args, steps, gives):
        value = args[0][1]
        cases = []
        for c in self.part(n, "arguments").named_children:
            if c.type == "argument":
                name = self.part(c, "name")
                cases.append((bare_name(self.text(name)) if name else None, self.part(c, "value"), c))
        cases = cases[1:]
        steps.add("Branch", P("Choose a case using {0}", self.value(value)), n, cases[0][2] if cases else None)
        waiting, since = [], None
        with steps.inside(), self.place("choice"):
            for name, node, holder in cases:
                if node is None:
                    if name is not None:
                        waiting.append(name)
                        since = since or self.r.span(holder)[0]
                    continue
                names = [q(x) for x in (*waiting, name) if x is not None]
                if name is None and not waiting:
                    label = P("Otherwise")
                else:
                    label = P("Case {0}", self.either(names))
                line = since or self.r.span(holder)[0]
                waiting, since = [], None
                steps.add("Case", label, (line, self.r.span(node)[1]), node)
                with steps.inside(label):
                    self.statement(node, steps, gives or "value")
            if waiting:
                steps.add("Case", P("Case {0}", self.either(q(x) for x in waiting)), (since, self.r.span(n)[1]))
                with steps.inside():
                    steps.add("Prepare", P("Do nothing here"), (self.r.span(n)[1],) * 2)

    # ---- Classes ----
    def class_fields(self, node):
        """(name, value node) for each entry of list(...) or c(...)."""
        if node is None or node.type != "call" or self.standard(node) not in ("list", "c", "representation", "signature"):
            return None
        return [a for a in self.args(node) if a != (None, None)]

    def r6_class(self, name, at, n, steps):
        args = self.args(n)
        parts = {a[0]: a[1] for a in args if a[0]}
        fields, methods = [], []
        for part in ("public", "private", "active"):
            entries = self.class_fields(parts.get(part))
            if part in parts and entries is None:
                return steps.unknown(at)
            for key, node in entries or ():
                if key is None or node is None:
                    return steps.unknown(at)
                (methods if node.type == "function_definition" else fields).append((part, key, node))
        base = self.text(parts["inherit"]) if "inherit" in parts else None
        label = P("Define the class {0}, based on {1}", name, base) if base else P("Define the class {0}", name)
        first = self.r.span(at)[0]
        given = [a[1] for a in args if a[0] is None and a[1] is not None]
        steps.add("Prepare", label, (first, self.r.span(given[0])[1] if given else first))
        usr = self.r.type(name, at, [(key, "", node) for _, key, node in fields], self.remark(at), [base] if base else [])
        self.classes[name] = usr
        with steps.inside():
            for part, key, node in fields:
                text = P("{0} starts as {1}", key, self.bracketed(node))
                if part == "private":
                    text = P("{0}, which only the class itself can reach", text)
                steps.add("Prepare", text, (self.r.span(node.parent)[0], self.r.span(node)[1]))
        kept = self.in_class
        self.in_class = True
        with self.inside_class(name, usr, [base] if base else []), steps.inside():
            for part, key, node in methods:
                words = P("Define the function {0}", key)
                if key == "initialize":
                    words = P("Define how a new {0} is set up", name)
                elif part == "private":
                    words = P("{0}, which only the class itself can reach", words)
                elif part == "active":
                    words = P("Define what reading {0} gives", key)
                self.define(key, node.parent, node, steps, words)
        self.in_class = kept
        for part in ("public", "private", "active"):
            node = parts.get(part)
            if node is not None:
                self.r.cover(*(self.r.span(node)[0],) * 2)
                self.r.cover(*(self.r.span(node)[1],) * 2)
        self.r.cover(*(self.r.span(n)[1],) * 2)

    def reference_class(self, name, at, n, steps):
        args = self.args(n)
        parts = {a[0]: a[1] for a in args if a[0]}
        fields = self.class_fields(parts.get("fields"))
        methods = self.class_fields(parts.get("methods"))
        if "fields" in parts and fields is None or "methods" in parts and (methods is None or any(k is None or v is None or v.type != "function_definition" for k, v in methods)):
            return steps.unknown(at)
        steps.add("Prepare", P("Define the class {0}", name), (self.r.span(at)[0],) * 2)
        named = [(k or (self.literal(v) if v.type == "string" else self.text(v)), "", v) for k, v in fields or () if v is not None]
        usr = self.r.type(name, at, named, self.remark(at), [])
        self.classes[name] = usr
        kept = self.in_class
        self.in_class = True
        with self.inside_class(name, usr, []), steps.inside():
            for key, _, node in named:
                steps.add("Prepare", P("Each {0} keeps {1}", name, key), (self.r.span(node.parent)[0], self.r.span(node)[1]))
            for key, node in methods or ():
                self.define(key, node.parent, node, steps)
        self.in_class = kept
        for part in ("fields", "methods"):
            node = parts.get(part)
            if node is not None:
                self.r.cover(*(self.r.span(node)[0],) * 2)
                self.r.cover(*(self.r.span(node)[1],) * 2)
        self.r.cover(*(self.r.span(n)[1],) * 2)

    def s4_class(self, n, args, steps):
        name = next(self.literal(a[1]) for a in args if a[0] is None and a[1] is not None)
        parts = {a[0]: a[1] for a in args if a[0]}
        slots = self.class_fields(parts.get("representation") or parts.get("slots")) or ()
        base = self.literal(parts["contains"]) if "contains" in parts and parts["contains"].type == "string" else None
        fields = [(k or (self.literal(v) if v.type == "string" else self.text(v)), self.literal(v) if k and v.type == "string" else "", v) for k, v in slots if v is not None]
        rest = [a for a in args[1:] if a[0] not in ("representation", "slots", "contains")]
        label = P("Define the class {0}, based on {1}", name, base) if base else P("Define the class {0}", name)
        if rest:
            label = P("{0}, with {1}", label, listed(map(self.argument, rest)))
        steps.add("Prepare", label, n)
        with steps.inside():
            for key, kind, node in fields:
                steps.add("Prepare", P("Each {0} keeps {1}, of the kind {2}", name, key, q(kind)) if kind else P("Each {0} keeps {1}", name, key), node)
        self.classes[name] = self.r.type(name, n, fields, self.remark(n), [base] if base else [])

    def s4_method(self, kind, n, args, steps):
        values = [a[1] for a in args if a[1] is not None]
        if len(values) != len(args):
            return False
        function = next((v for v in values if v.type == "function_definition"), None)
        texts = [v for v in values if v is not function]
        if len(texts) == 2 and texts[1].type == "call" and self.standard(texts[1]) in ("signature", "c"):
            inner = self.args(texts[1])
            if len(inner) == 1 and inner[0][1] is not None:
                texts[1] = inner[0][1]
        if function is None or not texts or texts[0].type != "string" or len(values) != (2 if kind == "setValidity" else 3):
            return False
        first = self.literal(texts[0])
        if kind == "setValidity":
            return self.define(f"{first}.validity", n, function, steps, P("Define the check that every {0} must pass", first))
        if texts[1].type != "string":
            return False
        cls = self.literal(texts[1])
        usr = self.classes.get(cls)
        with self.inside_class(cls, usr, []):
            self.define(first, n, function, steps, P("Define what {0} does for the class {1}", first, cls))

    # ---- Links ----
    def called(self, n):
        f = self.part(n, "function")
        args = [a[1] for a in self.args(n) if a[1] is not None]
        if f is not None and f.type == "extract_operator":
            return self.part(f, "lhs"), self.part(f, "rhs"), args
        if f is not None and f.type == "namespace_operator":
            return None, self.part(f, "rhs"), args
        return None, f, args

    def wanted(self, n, env):
        on, name, args = self.called(n)
        if name is None or name.type not in ("identifier", "string"):
            return None, [], 0
        word = plain_name(self.text(name))
        if on is None:
            if word == "new" and args and args[0].type == "string":
                made = self.literal(args[0])
                return made, [made], len(args) - 1
            return word, [word], len(args)
        if on.type != "identifier":
            return None, [], 0
        of = self.text(on)
        if of in ("self", "private") and self.owner_name:
            return word, [f"{self.owner_name}.{word}"], len(args)
        if word == "new" and of in self.classes:
            return of, [f"{of}.initialize"], len(args)
        kind = env.get(of)
        return word, [f"{kind}.{word}"] if kind else [], len(args)

    def declares(self, n):
        """x <- Thing$new(): x is a Thing."""
        if n.type != "binary_operator" or self.op(n) not in ("<-", "="):
            return
        a, b = self.part(n, "lhs"), self.part(n, "rhs")
        if a is None or b is None or a.type != "identifier" or b.type != "call":
            return
        f = self.part(b, "function")
        if f is not None and f.type == "extract_operator" and self.text(self.part(f, "rhs")) == "new" and self.text(self.part(f, "lhs")) in self.classes:
            yield self.text(a), self.text(self.part(f, "lhs"))

    def own_fields(self, n):
        if n.type == "extract_operator" and self.text(self.part(n, "lhs")) in ("self", "private") and n.parent is not None and not (n.parent.type == "call" and self.part(n.parent, "function") == n):
            yield self.text(self.part(n, "rhs"))

    # ---- The file ----
    def run_together(self, root):
        """R wants a new line or ";" between two expressions. The parser does not, so lines of other text would pass for code."""
        stack, data = [root], self.r.data
        while stack:
            n = stack.pop()
            if n.type in self.BLOCKS or n.is_error:
                kids = self.kids(n)
                for a, b in zip(kids, kids[1:]):
                    if a.end_point.row == b.start_point.row and b";" not in data[a.end_byte : b.start_byte]:
                        self.broken.add(b.start_point.row + 1)
            stack.extend(c for c in n.named_children if c.child_count)

    def survey(self, root):
        """One pass for the names of the functions and classes this file defines, so that they are not taken for R's own."""
        stack = [root]
        while stack:
            n = stack.pop()
            if n.type == "binary_operator":
                op = self.op(n)
                a, b = self.part(n, "lhs"), self.part(n, "rhs")
                if op in ("<-", "=", "<<-") and a is not None and b is not None and a.type in ("identifier", "string"):
                    name = plain_name(self.text(a))
                    if b.type == "function_definition":
                        self.own.add(name)
                    if name in ("T", "F"):
                        self.assigned_truth.add(name)
                    if b.type == "call" and self.fn_name(b)[1] in ("R6Class", "setRefClass"):
                        self.classes[name] = None
            elif n.type == "call" and self.fn_name(n)[1] == "UseMethod":
                values = [a[1] for a in self.args(n) if a[1] is not None]
                if values and values[0].type == "string":
                    self.generics.add(self.literal(values[0]))
            stack.extend(n.named_children)
        self.own_names = self.own


def read(reading, root):
    r = R(reading)
    r.tables = re.search(r"data\.table|fread\(|setDT\(", "\n".join(reading.code)) is not None
    r.survey(root)
    stack = [root] if root.has_error else []
    while stack:
        n = stack.pop()
        if n.is_error or n.is_missing:
            r.broken.update((n.start_point.row + 1, n.end_point.row + 1) if n.end_point.row - n.start_point.row < 2 else (n.start_point.row + 1,))
        stack.extend(c for c in n.children if c.has_error or c.is_missing)
    r.run_together(root)
    steps = Steps(reading, P("the program"))
    first = reading.code[0] if reading.code else ""
    if first.startswith("#!"):
        steps.add("Prepare", P("Tells the system which program runs this file"), (1, 1))
    r.statement(root, steps)
    if steps.rows:
        record = reading.top(steps, True)
        r.trace(root, record, {})
        if first.startswith("#!") or "main" in r.own and any(c["name"] == "main" for c in record["calls"]) or any(c["name"] == "shinyApp" for c in record["calls"]):
            record["start"] = True
