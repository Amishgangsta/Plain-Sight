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
"""MATLAB and GNU Octave: from the parser's tree to everyday steps.

x(3) is an entry of a list or a call of a function, and only the names tell which. So every function is surveyed first
for the names that are set in it. In a function any other name is a function; in a script it may also be a value set
elsewhere, and then the words fit both."""
import re
from analyze_code import Rules, Steps
from phrases import ASSIGN, Act, P, Phrase, THIS, as_step, assign, binary, call, closed, fitted, listed, member, q, sentences, set_to, unary, whether
from rules.common import Common

# ---- Octave: its own spellings, rewritten for the parser, byte for byte ----
TOKEN = re.compile(rb"""(?P<block>(?<![^\n])[ \t]*[%#]\{[ \t\r]*\n.*?(?:\n[ \t]*[%#]\}[ \t\r]*(?=\n|\Z)|\Z))|(?P<comment>[%#][^\n]*)|(?P<rest>\.\.\.[^\n]*)"""
                   rb"""|(?P<string>"(?:""|\\.|[^"\\\n])*"?)|(?P<quote>')|(?P<name>[A-Za-z_]\w*)|(?P<op>!=|!|\+=|-=|\*=|/=|==|~=|<=|>=|\.'|[^\s])|(?P<space>\n|[ \t\r]+)""", re.S)
SINGLE = re.compile(rb"'(?:''|[^'\n])*'?")
ENDS = {b"endif", b"endfor", b"endwhile", b"endfunction", b"endswitch", b"end_try_catch", b"endparfor", b"endclassdef", b"endmethods",
        b"endproperties", b"endevents", b"endenumeration", b"endarguments", b"endspmd"}


# Only a line with one of these can need another spelling; going through every line of a large file is slow.
MARKS = re.compile(rb"^.*(?:#|!|\+=|-=|\*=|/=|\bend[a-z_]).*$", re.M)


def octave(data):
    """(the code in the spelling the parser knows, {place of a "=": the operator that stood before it})."""
    out, added = bytearray(data), {}
    for line in MARKS.finditer(data):
        spell(data, line.start(), line.end(), out, added)
    return bytes(out), added


def spell(data, at, stop, out, added):
    depth, spaced, last, start = 0, False, b"", True
    while at < stop:
        m = TOKEN.match(data, at, stop)
        if not m:
            break
        kind, word, end = m.lastgroup, m.group(), m.end()
        if kind in ("comment", "block"):
            for i in range(at, end):
                if data[i : i + 1] == b"#":
                    out[i] = 37
        elif kind == "quote":
            closing = last and (last[-1:].isalnum() or last[-1:] in b"_)]}'.") and not (spaced and depth)
            if not closing:
                end = SINGLE.match(data, at).end()
        elif kind == "name":
            if word in ENDS and start:
                out[at:end] = b"end".ljust(end - at)
        elif kind == "op":
            if word in (b"[", b"{", b"("):
                depth += 1
            elif word in (b"]", b"}", b")"):
                depth = max(0, depth - 1)
            elif word == b"!=":
                out[at] = 126
            elif word == b"!" and not start:
                out[at] = 126
            elif word in (b"+=", b"-=", b"*=", b"/=") and not depth:
                out[at:end] = b"= "
                added[at] = word[:1].decode()
        if kind == "space":
            spaced = True
            if word == b"\n":
                start, last = True, b""
        else:
            spaced, start, last = False, kind == "op" and word in (b";", b",") and not depth, data[at:end]
        at = end


COUNTED = re.compile(rb"(?m)^([ \t]*[A-Za-z_][\w.]*(?:\([^()\n]*\))?[ \t]*)(\+\+|--)(?=[ \t]*(?:;|,|[%#]|$))")
DO, UNTIL = re.compile(rb"(?m)^[ \t]*(do)[ \t]*;?[ \t]*(?:[%#].*)?$"), re.compile(rb"(?m)^[ \t]*(until)\b(?=[ \t(]*[^ \t(=\n])")
CLEAN_UP = ((re.compile(rb"(?m)^[ \t]*(unwind_protect)(?=[ \t]*(?:;|[%#]|$))"), b"try"), (re.compile(rb"(?m)^[ \t]*(unwind_protect_cleanup)(?=[ \t]*(?:;|[%#]|$))"), b"catch"),
            (re.compile(rb"(?m)^[ \t]*(end_unwind_protect)(?=[ \t]*(?:;|[%#]|$))"), b"end"))


def prepare(reading, grammar):
    out, reading.added = octave(reading.data)
    out = bytearray(out)
    for m in COUNTED.finditer(out):  # "x++" is "x += 1"
        reading.added[m.start(2)] = m[2][:1].decode()
        out[m.start(2) : m.end(2)] = b"=1"
    # "do … until x" has no counterpart: the parser gets "unti= x", and block() puts the two ends together.
    reading.untils = set()
    if b"until" in out and len(DO.findall(out)) == len(UNTIL.findall(out)):
        for m in list(UNTIL.finditer(out)):
            out[m.end() - 1] = 61
            reading.untils.add(m.start(1))
    # "unwind_protect" is written like a "try".
    reading.kept_clean = set()
    if all(len(pattern.findall(out)) for pattern, _ in CLEAN_UP):
        for pattern, word in CLEAN_UP:
            for m in list(pattern.finditer(out)):
                out[m.start(1) : m.end(1)] = word.ljust(m.end(1) - m.start(1))
                reading.kept_clean.add(m.start(1))
    return bytes(out) + b"\n"  # without a last line break the parser loses the last "end"


SEMICOLON = re.compile(rb"(?:[ \t]|\.\.\.[^\n]*\n)*;")

# ---- Words ----
COMPARE = {"==": "==", "~=": "!=", "!=": "!=", "<": "<", ">": ">", "<=": "<=", ">=": ">="}
EACH = "{0}, entry by entry"
SWAPS = {"'": "{0} with rows and columns swapped (imaginary parts with the opposite sign)", ".'": "{0} with rows and columns swapped, imaginary parts unchanged"}
# What stands before its values, so that a word after them could be taken for part of the last one.
LEADING = {"the matrix product of {0} and {1}", "the values that, multiplied by the matrix {0}, give {1}", "the matrix power of {0} to {1}", "the numbers from {0} to {1}",
           "the numbers from {0} to {1}, in steps of {2}", "{0} and {1}", "{0} or {1}", EACH, "what {0} gives for {1}", "{0} divided by {1} (as matrices)",
           "a row of zeros of length {0}", "a column of zeros of length {0}", "a row of ones of length {0}", "a column of ones of length {0}"}

# Values MATLAB knows by name.
CONSTANTS = {"pi": "the number pi", "inf": "infinity", "Inf": "infinity", "nan": "not a number", "NaN": "not a number",
             "eps": "the smallest step between numbers near 1", "true": "true", "false": "false",
             "nargin": "the number of values handed to this function", "nargout": "the number of results asked for"}

# (name, how many values; None for any) -> the sentence. A capital marks something done.
KNOWN = {
    ("disp", 1): "Print {0}", ("display", 1): "Show {0}", ("numel", 1): "the number of items in {0}", ("length", 1): "the length of {0} (its longest side)",
    ("size", 1): "the size of {0}", ("ndims", 1): "the number of dimensions of {0}",
    ("sum", 1): "the total of {0}", ("mean", 1): "the average of {0}", ("median", 1): "the middle value of {0}", ("prod", 1): "all of {0} multiplied together",
    ("cumsum", 1): "the running totals of {0}", ("diff", 1): "the differences between neighbouring entries of {0}",
    ("std", 1): "the standard deviation (spread) of {0}", ("var", 1): "the variance (spread) of {0}",
    ("max", 1): "the largest of {0}", ("min", 1): "the smallest of {0}", ("max", 2): "the larger of {0} and {1}", ("min", 2): "the smaller of {0} and {1}",
    ("abs", 1): "{0} without its sign", ("sqrt", 1): "the square root of {0}", ("exp", 1): "e to the power of {0}", ("log", 1): "the natural logarithm of {0}",
    ("log2", 1): "the logarithm of {0} to base 2", ("log10", 1): "the logarithm of {0} to base 10",
    ("sin", 1): "the sine of {0}", ("cos", 1): "the cosine of {0}", ("tan", 1): "the tangent of {0}", ("atan", 1): "the angle whose tangent is {0}",
    ("atan2", 2): "the angle of the point with height {0} and width {1}",
    ("floor", 1): "{0} rounded down", ("ceil", 1): "{0} rounded up", ("round", 1): "{0} rounded to a whole number", ("round", 2): "{0} rounded to {1} decimal places",
    ("fix", 1): "{0} rounded toward zero", ("sign", 1): "the sign of {0}", ("mod", 2): "{0} remainder after dividing by {1}",
    ("rem", 2): "what is left of {0} after dividing by {1}, with the sign of the first",
    ("linspace", 2): "100 evenly spaced numbers from {0} to {1}", ("linspace", 3): "{2} evenly spaced numbers from {0} to {1}",
    ("repmat", 3): "{0} repeated in a grid of {1} by {2}", ("repmat", 2): "{0} repeated in a grid of size {1}",
    ("sort", 1): "{0} in sorted order", ("unique", 1): "{0} without repeats", ("fliplr", 1): "{0} with the order of its columns reversed",
    ("flipud", 1): "{0} with the order of its rows reversed", ("inv", 1): "the inverse of the matrix {0}", ("norm", 1): "the norm (size) of {0}",
    ("dot", 2): "the dot product of {0} and {1}", ("kron", 2): "the Kronecker product of {0} and {1}",
    ("num2str", 1): "{0} as text", ("num2str", 2): "{0} as text, written as {1}", ("int2str", 1): "{0} rounded, as text", ("mat2str", 1): "{0} written out as text",
    ("str2double", 1): "{0} as a number", ("str2num", 1): "{0} worked out as code to get a number",
    ("strrep", 3): "{0} with {1} replaced by {2}", ("strsplit", 1): "{0} split into words", ("strsplit", 2): "{0} split at each {1}",
    ("strjoin", 1): "the items of {0} joined with spaces", ("strjoin", 2): "the items of {0} joined with {1}", ("strcat", None): "{0} joined end to end",
    ("upper", 1): "{0} in capitals", ("lower", 1): "{0} in lower case", ("strtrim", 1): "{0} without spaces at the ends",
    ("regexp", 2): "where the pattern {1} is found in {0}", ("regexprep", 3): "{0} with every match of the pattern {1} replaced by {2}",
    ("strfind", 2): "the places where {1} is found in {0}",
    ("strcmp", 2): "{0} equals {1}", ("strcmpi", 2): "{0} equals {1}, ignoring capitals", ("isequal", 2): "{0} is exactly the same as {1}",
    ("isempty", 1): "{0} is empty", ("isfield", 2): "{0} has {1}", ("isa", 2): "{0} is a kind of {1}", ("ismember", 2): "{0} is in {1}",
    ("ischar", 1): "{0} is a text", ("isstring", 1): "{0} is a string (text in double quotes)", ("isnumeric", 1): "{0} is a number",
    ("iscell", 1): "{0} is a cell list", ("isstruct", 1): "{0} is a group of named values", ("islogical", 1): "{0} is true or false",
    ("isnan", 1): "{0} is not a number", ("isinf", 1): "{0} is infinite", ("isfile", 1): "the file {0} exists", ("isfolder", 1): "the folder {0} exists",
    ("isdir", 1): "the folder {0} exists",
    ("double", 1): "{0} converted to a decimal number", ("int32", 1): "{0} converted to a whole number (int32)", ("uint8", 1): "{0} converted to a whole number from 0 to 255",
    ("logical", 1): "{0} converted to true or false", ("char", 1): "{0} converted to text", ("cellstr", 1): "{0} as a cell list of texts",
    ("num2cell", 1): "{0} as a cell list, one entry each", ("cell2mat", 1): "the cells of {0} joined into one table",
    ("fieldnames", 1): "the field names of {0}", ("func2str", 1): "the function {0} written as text", ("str2func", 1): "the function named by the text {0}",
    ("fullfile", None): "the file path made of {0}", ("fileparts", 1): "the parts of the file path {0}",
    ("pwd", 0): "the current folder", ("now", 0): "the current date and time", ("clock", 0): "the current date and time", ("date", 0): "today’s date",
    ("datestr", 1): "{0} written as a date", ("datestr", 2): "{0} written as a date, in the form {1}",
    ("rand", 0): "a random number from 0 up to 1", ("randn", 0): "a random number from the bell curve", ("randi", 1): "a random whole number from 1 to {0}",
    ("randperm", 1): "the numbers from 1 to {0} in random order",
    ("gcf", 0): "the current chart window", ("gca", 0): "the current chart", ("lasterr", 0): "the last error message",
    ("input", 1): "what is typed in after the question {0}, worked out as code",
    ("figure", 0): "Open a new chart window", ("xlabel", 1): "Label the horizontal axis {0}", ("ylabel", 1): "Label the vertical axis {0}",
    ("zlabel", 1): "Label the depth axis {0}", ("title", 1): "Give the chart the title {0}", ("legend", None): "Show a legend with {0}",
    ("drawnow", 0): "Update the charts now", ("colorbar", 0): "Show the color scale", ("clc", 0): "Clear the command window",
    ("tic", 0): "Start a stopwatch", ("toc", 0): "the seconds since the stopwatch was started",
    ("pause", 0): "Wait for a key press", ("pause", 1): "Wait {0} seconds", ("rng", 1): "Set the start of the random numbers to {0}",
    ("mkdir", 1): "Make the folder {0}", ("delete", 1): "Delete {0}", ("addpath", 1): "Also look for functions in the folder {0}",
    ("close", 1): "Close {0}", ("fclose", 1): "Close {0}", ("run", 1): "Run the file {0}",
}
TESTS_HERE = {words for (name, _), words in KNOWN.items() if name.startswith("is") or name.startswith("strcmp")} | {
    "{0} holds for at least one entry", "{0} holds for every entry", "at least one entry of {0} is true (not 0)", "every entry of {0} is true (not 0)", "{0} exists", "the file {0} exists", "the folder {0} exists"}
# Names that are functions of MATLAB even where no list above has words for them.
BUILTINS = {name for name, _ in KNOWN} | set(
    "zeros ones eye cell struct rand randn nan inf NaN Inf any all find exist fprintf sprintf error warning fopen plot set get subplot axis grid hold close input "
    "feval cellfun arrayfun bsxfun max min sum mean size sort numel length".split())

# Commands written without brackets: (name, argument) -> sentence; None for none.
COMMANDS = {
    ("hold", "on"): "Keep what is already drawn and add to it", ("hold", "off"): "From here on, new drawings replace what is drawn",
    ("clf", None): "Clear the chart window", ("close", "all"): "Close all chart windows", ("close", None): "Close the current chart window", ("clc", None): "Clear the command window",
    ("clear", None): "Forget all stored values", ("clear", "all"): "Forget all stored values and loaded functions",
    ("format", "long"): "From here on, show numbers with more digits", ("format", "short"): "From here on, show numbers with fewer digits",
    ("grid", "on"): "Show grid lines", ("grid", "off"): "Hide grid lines", ("axis", "equal"): "Use the same scale on both axes",
    ("axis", "tight"): "Fit the axes closely around the data", ("axis", "off"): "Hide the axes", ("axis", "on"): "Show the axes",
    ("axis", "square"): "Make the chart square", ("warning", "off"): "Turn off all warnings", ("warning", "on"): "Turn on all warnings",
    ("figure", None): "Open a new chart window", ("tic", None): "Start a stopwatch", ("drawnow", None): "Update the charts now",
    ("pause", None): "Wait for a key press", ("colorbar", None): "Show the color scale", ("toc", None): "Show the time since the stopwatch was started",
    ("hold", "all"): "Keep what is already drawn and add to it", ("axis", "image"): "Use the same scale on both axes and fit them closely around the data",
    ("legend", "off"): "Remove the legend", ("legend", "boxoff"): "Hide the box around the legend", ("legend", "show"): "Show the legend",
    ("box", "on"): "Draw a box around the chart", ("box", "off"): "Remove the box around the chart",
    ("more", "off"): "Show long output all at once", ("more", "on"): "Show long output page by page",
}
# Octave words the parser takes for commands: nothing certain can be said about them.
FOREIGN = {"do", "until", "unwind_protect", "unwind_protect_cleanup", "end_unwind_protect", "arguments", "else", "end"}


class Matlab(Common):
    DEFINITIONS = ("function_definition", "class_definition")
    CALLS = ("function_call", "command")
    BLOCKS = ("block", "source_file")
    COMPOUND = ("binary_operator", "comparison_operator", "boolean_operator", "range", "lambda")
    TEXTS = ("string",)
    PLAIN = ("identifier", "number")
    TRUTH = "{0} is true"
    KNOWN = KNOWN

    def __init__(self, reading):
        super().__init__(reading)
        self.vars = set()  # names that hold values where we are
        self.sure = False  # every other name is certainly a function
        self.scalars = set()  # loop counters: one number each
        self.me = None  # the name a method gives its own object
        self.broken_starts, self.broken_ends = set(), set()  # lines where an unread part begins or ends
        self.negated = set()  # values a "~" in front of a larger expression belongs to
        self.set_here = set()  # the left sides of "="
        self.handles = set()  # names that only ever hold a function
        self.given = set()  # values handed in: a list or a function, as the caller likes
        self.data_fields = set()  # fields this file stores into: they hold values
        self.methods = set()  # methods of the class being read
        self.properties = set()

    def failed(self, n, error):
        if not n.has_error:  # damaged code has parts missing; it is shown as not explained
            super().failed(n, error)

    # ---- Looking at nodes ----
    def inner(self, n):
        while n.type in ("parenthesis", "_expression") and self.kids(n):
            n = self.kids(n)[0]
        return n

    def op(self, n):
        return next(self.text(c) for c in n.children if not c.is_named and c.type not in ("(", ")"))

    def two(self, n):
        a, b = [c for c in self.kids(n) if c.type != "line_continuation"]
        return a, b

    def kids(self, n):
        return [c for c in super().kids(n) if c.type != "line_continuation"]

    def arguments(self, n):
        given = self.first(n, "arguments")
        return self.kids(given) if given else []

    def braces(self, n):
        return any(c.type == "{" for c in n.children)

    # ---- Values ----
    def say_identifier(self, n):
        name = self.text(n)
        if name == self.me:
            return THIS
        if name in self.vars:
            return P("any further values") if name == "varargin" else name
        if name in CONSTANTS:
            return P(CONSTANTS[name])
        if name in self.own_names:
            return call(name)
        if (name, 0) in KNOWN and not KNOWN[name, 0][0].isupper():
            return P(KNOWN[name, 0])
        return name

    say_property_name = Common.plain
    say_boolean = lambda self, n: P(self.text(n))

    def say_string(self, n):
        raw = self.text(n)
        mark = raw[:1]
        return q(raw[1:-1].replace(mark * 2, mark))

    def say_number(self, n):
        if self.text(n) in "+-":  # the second sign of "x++", which the parser got as a 1
            return "1"
        text = self.text(n)
        return P("{0} times the imaginary unit", text[:-1]) if text[-1:] in "ij" else text

    def say_end_keyword(self, n):
        return P("the last position")

    def say_spread_operator(self, n):
        return P("all of them")

    def say_parenthesis(self, n):
        return self.say(self.kids(n)[0])

    say__expression = say_parenthesis  # the parser wraps some values once more

    def side(self, n):
        text = self.say(n)
        inner = self.inner(n)
        if isinstance(text, Phrase) and text.key != "({0})" and (inner.type == "not_operator" or
                inner is not n and inner.type in (*self.COMPOUND, "unary_operator") or text.key in LEADING):
            return P("({0})", text)
        return text

    def bracketed(self, n):
        inner, text = self.inner(n), self.value(n)
        key = getattr(text, "key", "")
        return P("({0})", text) if key != "({0})" and (inner.type in self.COMPOUND and inner.type != "lambda" and " " in text or key in LEADING) else text

    def is_string(self, n):
        n = self.inner(n)
        return n.type == "string" and self.text(n).startswith('"')

    def say_power(self, n):
        """-x^2 is -(x^2) and x^2^y is (x^2)^y; the parser gives the "-" to the x and reads the powers from the right."""
        base, signs = self.two(n)[0], []
        while base.type == "unary_operator" and self.op(base) in ("-", "+"):
            signs.append(self.op(base))
            base = self.kids(base)[-1]
        text, plain, at, dotted = self.side(base), self.scalar(base), n, False
        while at is not None:
            sign, by = ".^" if dotted else self.op(at), self.two(at)[1]
            at = by if by.type == "binary_operator" and self.op(by) in ("^", ".^") else None
            by, swaps = self.two(at)[0] if at is not None else by, []
            while by.type == "postfix_operator":  # a^b' is (a^b)'
                swaps.insert(0, self.op(by))
                by = self.kids(by)[0]
            if text.__class__ is Phrase and text.key != "({0})" and text.key.endswith("}") and text.key != "{0}’s {1}":
                text = P("({0})", text)
            plain = plain and self.scalar(by)
            power = self.side(by)
            if at is not None and by.type == "number" and power.endswith("."):  # the dot of "2.^y" belongs to the sign
                power, dotted = power[:-1], True
            else:
                dotted = False
            text = binary("**", text, power) if sign == ".^" or plain else P("the matrix power of {0} to {1}", text, power)
            text = P(EACH, text) if sign == ".^" else text
            for swap in swaps:
                if swap not in SWAPS:
                    return self.r.unknown(n)
                text = P(SWAPS[swap], P("({0})", text))
        for sign in reversed(signs):
            text = unary(sign, P("({0})", text) if text.key != "({0})" else text) if sign == "-" else text
        return text

    def say_binary_operator(self, n):
        a, b = self.two(n)
        op = self.op(n)
        if op in ("^", ".^") and not (a.type == "number" and self.text(a).endswith(".")):
            return self.say_power(n)
        if op == "+" and (self.is_string(a) or self.is_string(b)):
            return self.joined([self.side(a), self.side(b)])
        if op in ("&", "|"):
            return P(EACH, P("{0} and {1}" if op == "&" else "{0} or {1}", self.test(a, True), self.test(b, True)))
        each = op.startswith(".")
        sign = op.lstrip(".")
        dotted = a.type == "number" and self.text(a).endswith(".") and sign in ("*", "/", "^", "\\")
        each = each or dotted  # "1./x" is "1 ./ x": the parser gives the dot to the number
        def side(x):
            return self.text(x)[:-1] if dotted and x == a else self.side(x)

        if sign == "^":
            text = binary("**", side(a), side(b))
            if not each and not (self.scalar(a) and self.scalar(b)):
                text = P("the matrix power of {0} to {1}", side(a), side(b))
        elif sign == "*":
            text = binary("*", side(a), side(b))
            if not each and not (self.scalar(a) or self.scalar(b)):
                text = P("the matrix product of {0} and {1}", side(a), side(b))
        elif sign == "/":
            text = binary("/", side(a), side(b))
            if not each and not self.scalar(b):
                text = P("{0} divided by {1} (as matrices)", side(a), side(b))
        elif sign == "\\":
            if each:
                text = binary("/", side(b), side(a))
            elif self.scalar(a):
                text = binary("/", side(b), side(a))
            else:
                text = P("the values that, multiplied by the matrix {0}, give {1}", side(a), side(b))
        elif sign in ("+", "-"):
            return binary(sign, side(a), side(b))
        else:
            return self.r.unknown(n)
        return P(EACH, text) if each else text

    def scalar(self, n):
        """Code that certainly gives one number."""
        n = self.inner(n)
        if n.type == "number":
            return True
        if n.type == "identifier":
            name = self.text(n)
            return name in self.scalars or name not in self.vars and name in ("pi", "eps")
        if n.type == "unary_operator":
            return self.scalar(self.kids(n)[-1])
        if n.type == "function_call":
            name = n.child_by_field_name("name")
            word = self.text(name)
            return word not in self.vars and word not in self.own_names and (
                word in ("numel", "length") or word == "size" and len(self.arguments(n)) == 2)
        return False

    def say_comparison_operator(self, n):
        a, b = self.two(n)
        return binary(COMPARE[self.op(n)], self.side(a), self.side(b))

    def say_boolean_operator(self, n):
        a, b = self.two(n)
        op = self.op(n)
        text = binary("and" if op in ("&&", "&") else "or", self.test(a, True), self.test(b, True))
        return P(EACH, text) if op in ("&", "|") else text

    def test(self, n, within=False):
        if n.type == "_expression":
            return self.test(self.kids(n)[0], within)
        inner = self.inner(n)
        if inner is not n:
            text = self.test(inner)
            if inner.type in ("binary_operator", "range", "unary_operator") and getattr(text, "key", "") == "{0} is true":
                return P("{0} is true", P("({0})", text.parts[0]))  # all of it is what is true or not
            return P("({0})", text) if within and inner.type in self.COMPOUND else text
        if n.type == "boolean_operator" or n.type == "binary_operator" and self.op(n) in ("&", "|"):
            a, b = self.two(n)
            return binary("and" if self.op(n) in ("&&", "&") else "or", self.test(a, True), self.test(b, True))
        text = self.say(n)
        if isinstance(text, Phrase) and (text.key in TESTS_HERE or whether(text, TESTS_HERE) is not text or text.key == "not ({0})"
                                         or text.key in ("true", "false")) or n.type == "comparison_operator" \
                or n.type == "not_operator" and self.kids(n)[-1].type == "comparison_operator":
            return text
        return P("{0} is true", text)

    def value(self, n):
        text = self.say(n)
        if isinstance(text, Phrase) and text.key == EACH and getattr(text.parts[0], "key", "") in ("{0} and {1}", "{0} or {1}"):
            return P("whether {0}", text)
        if isinstance(text, Phrase) and text.key in (EACH, "({0})"):
            return text
        if isinstance(text, Phrase) and text.key in ("{0} and {1}", "{0} or {1}"):
            return P("whether {0}", text)
        return whether(text, TESTS_HERE)

    def say(self, n):
        if n.id not in self.negated:
            return super().say(n)
        self.negated.discard(n.id)
        text = P("({0})", unary("not", self.test(n)))
        self.negated.add(n.id)
        return text

    def say_not_operator(self, n):
        value = self.kids(n)[-1]
        first = value
        while first.type in ("comparison_operator", "range") or first.type == "binary_operator" and not self.op(first).endswith("^"):
            first = self.kids(first)[0]
        if first.id != value.id:  # "~a == b" is "(~a) == b": the parser gives "~" all of it
            self.negated.add(first.id)
            return self.say(value)
        inner = self.inner(value)
        text = self.test(value)
        if inner.type in self.COMPOUND and getattr(text, "key", "") in ("{0} and {1}", "{0} or {1}", EACH):
            return P("not ({0})", text)
        return unary("not", text)

    def say_unary_operator(self, n):
        op, value = self.op(n), self.kids(n)[-1]
        if op not in ("-", "+"):
            return self.r.unknown(n)
        text = self.side(value)
        if value.type in self.COMPOUND and getattr(text, "key", "") != "({0})":
            text = P("({0})", text)
        return unary(op, text)

    def say_postfix_operator(self, n):
        value = self.kids(n)[0]
        text = self.side(value)
        if isinstance(text, Phrase) and text.parts and text.key not in ("({0})", "{0}’s {1}", "this object’s {0}"):
            text = P("({0})", text)
        op = self.op(n)
        if op == "'" and re.fullmatch(r"[\d\s.,;:+\-\[\]()]*", self.text(value)):
            return P("{0} with rows and columns swapped", text)  # written-out numbers: no imaginary parts
        return P(SWAPS[op], text) if op in SWAPS else self.r.unknown(n)

    def say_range(self, n):
        parts = self.kids(n)
        if len(parts) == 2:
            return P("the numbers from {0} to {1}", *map(self.bracketed, parts))
        start, step, end = parts
        return P("the numbers from {0} to {1}, in steps of {2}", self.bracketed(start), self.bracketed(end), self.bracketed(step))

    def say_lambda(self, n):
        given = self.first(n, "arguments")
        params = [self.text(c) for c in self.kids(given)] if given else []
        body = n.child_by_field_name("expression")
        kept = self.vars, self.given
        self.vars, self.given = kept[0] | set(params), kept[1] | set(params)
        try:
            result = self.value(body)
        finally:
            self.vars, self.given = kept
        params = [P("any further values") if p == "varargin" else p for p in params]
        return P("a small function: given {0}, it gives {1}", listed(params), result) if params else P("a small function that gives {0}", result)

    def say_handle_operator(self, n):
        return P("the function {0}", self.text(n)[1:])

    def say_metaclass_operator(self, n):
        return P("the description of the class {0}", self.text(n)[1:])

    def say_indirect_access(self, n):
        return self.r.unknown(n)  # only meaningful after a dot, see say_field_expression

    # ---- Lists, tables and cells ----
    def rows(self, n):
        return [self.kids(row) for row in self.kids(n) if row.type == "row"] if all(c.type == "row" for c in self.kids(n)) else None

    def say_matrix(self, n):
        rows = self.rows(n)
        if rows is None:
            return self.r.unknown(n)
        rows = [r for r in rows if r]
        if not rows:
            return P("an empty list")
        if len(rows) == 1:
            row = rows[0]
            if len(row) == 1 and self.is_text(self.inner(row[0])):
                return self.say(row[0])  # ['one'] is 'one'
            if len(row) == 1:
                return P("a list made of {0}", self.bracketed(row[0]))
            if any(self.inner(e).type == "string" for e in row):
                return self.joined([self.bracketed(e) for e in row])
            return self.group(n, "list", row, self.element)
        flat = [e for r in rows for e in r]
        if len(flat) > 12 and all(len(r) == len(rows[0]) for r in rows):
            return P("a table with {0} rows and {1} columns, written out in the code", len(rows), len(rows[0]))
        return P("a table with the rows {0}", listed(P("({0})", listed(self.bracketed(e) for e in r)) for r in rows))

    def element(self, n):
        """One of several in a list: a value of more than a name keeps to itself."""
        text = self.value(n)
        return P("({0})", text) if n.type not in self.COMPOUND and isinstance(text, Phrase) and text.parts and " " in text and text.key not in ("({0})", "{0}’s {1}", "negative {0}") else text

    def say_cell(self, n):
        rows = self.rows(n)
        if rows is None:
            return self.r.unknown(n)
        rows = [r for r in rows if r]
        if not rows:
            return P("an empty cell list")
        flat = [e for r in rows for e in r]
        if len(flat) > 12:
            return P("a cell list of {0} values, starting with {1}", len(flat), listed(self.bracketed(e) for e in flat[:3]))
        if len(rows) == 1:
            return P("the cell list of {0}", listed(self.bracketed(e) for e in rows[0]))
        return P("a cell table with the rows {0}", listed(P("({0})", listed(self.bracketed(e) for e in r)) for r in rows))

    # ---- Indexing and calls ----
    def is_end(self, n):
        return n.type == "end_keyword"

    def position(self, n):
        return n.type in ("number", "end_keyword") or n.type == "identifier" and self.text(n) in self.scalars or \
            n.type == "binary_operator" and self.op(n) in ("+", "-") and all(map(self.position, self.two(n)))

    def certainly_index(self, args):
        """":" and "end" only mean something inside an index."""
        stack = list(args)
        while stack:
            n = stack.pop()
            if n.type in ("spread_operator", "end_keyword"):
                return True
            if n.type != "function_call":
                stack.extend(n.named_children)
        return False

    def is_mask(self, n):
        return n.type in ("comparison_operator", "not_operator") or n.type == "boolean_operator" or n.type == "binary_operator" and self.op(n) in ("&", "|")

    def mentions(self, word, args):
        """d(isinf(d)): a function is not handed itself, so d is a list."""
        stack = list(args)
        while stack:
            n = stack.pop()
            if n.type == "identifier" and self.text(n) == word:
                return True
            stack.extend(n.named_children)
        return False

    def filled(self, body):
        """Names that get new entries here, x(…) = …: they hold a list, not a function."""
        found, stack = set(), [body]
        while stack:
            n = stack.pop()
            left = n.child_by_field_name("left") if n.type == "assignment" else None
            for t in (self.kids(left) if left is not None and left.type == "multioutput_variable" else [left] if left is not None else []):
                name = t.child_by_field_name("name") if t.type == "function_call" else None
                if name is not None and name.type == "identifier":
                    found.add(self.text(name))
            stack.extend(c for c in n.named_children if c.type != "function_definition")
        return found

    def index(self, of, args, braces):
        """The part of a value that the numbers in brackets pick out."""
        if not args:
            return of
        if isinstance(of, Phrase) and " " in of and of.key not in ("{0}’s {1}", "this object’s {0}", "this object"):
            of = P("({0})", of)
        colon = [a.type == "spread_operator" for a in args]
        if braces:
            if len(args) == 1:
                if colon[0]:
                    return P("everything in the cells of {0}, as separate values", of)
                if self.is_end(args[0]):
                    return P("what is in the last cell of {0}", of)
                return P("what is in cell {0} of {1}", self.bracketed(args[0]), of)
            if len(args) == 2:
                return P("what is in the cell at row {0}, column {1} of {2}", self.bracketed(args[0]), self.bracketed(args[1]), of)
            return P("what is in the cell of {0} at {1}", of, listed(map(self.bracketed, args)))
        if len(args) == 1:
            a = args[0]
            if colon[0]:
                return P("all entries of {0} as one column", of)
            if self.is_end(a):
                return P("the last entry of {0}", of)
            if self.is_mask(self.inner(a)) or getattr(self.value(a), "key", "") == "whether {0}":
                return P("the entries of {0} where {1}", of, self.test(a))
            if a.type == "range":
                return P("the entries of {0} at {1}", of, self.value(a))
            if self.position(a):
                return P("item {0} of {1}" if a.type == "number" else "the entry at {0} in {1}", self.bracketed(a), of)
            return P("what is at {0} in {1}", self.bracketed(a), of)
        if len(args) == 2:
            a, b = args
            if all(colon):
                return P("all of {0}", of)
            if colon[0]:
                if self.is_end(b):
                    return P("the last column of {0}", of)
                return P("column {0} of {1}", self.bracketed(b), of) if self.position(b) else P("the columns of {0} at {1}", of, self.row_words(b))
            if colon[1]:
                if self.is_end(a):
                    return P("the last row of {0}", of)
                return P("row {0} of {1}", self.bracketed(a), of) if self.position(a) else P("the rows of {0} at {1}", of, self.row_words(a))
            if self.position(a) and self.position(b):
                return P("the entry in row {0}, column {1} of {2}", self.bracketed(a), self.bracketed(b), of)
            return P("the part of {2} in rows {0} and columns {1}", self.row_words(a), self.row_words(b), of)
        if len(args) == 3 and colon[0] and colon[1] and self.position(args[2]):
            return P("layer {0} of {1}", self.bracketed(args[2]), of)
        return P("the part of {0} at {1}", of, listed(map(self.row_words, args)))

    def row_words(self, n):
        return self.test(n) if self.is_mask(self.inner(n)) else self.bracketed(n)

    def either_way(self, name, args):
        """An entry of a list or the result of a function: these words are true for both."""
        return P("what {0} gives for {1}", name, listed(map(self.bracketed, args))) if args else name

    def is_value(self, word):
        return word in self.vars or word == self.me

    def read_at(self, word, of, args, braces):
        """x(…) where x is a name that holds something here."""
        if not braces and args and not self.certainly_index(args):
            if word in self.handles:
                return call(of, None, self.values(args))
            if word in self.given and not self.mentions(word, args) and not all(self.position(a) or a.type == "range" or self.is_mask(self.inner(a)) for a in args):
                return self.either_way(of, args)
        return self.index(of, args, braces)

    def say_function_call(self, n):
        return self.call(n)

    def call(self, n, effect=False):
        name, args = n.child_by_field_name("name"), self.arguments(n)
        if name is None:
            return self.r.unknown(n)
        if any(c.type == "@" for c in n.children):  # method@Base(…)
            base = self.text(self.first(n, "superclass"))
            method = self.text(name)
            if method == self.me or method in self.vars:
                return call(P("the setup of the class {0}", base), None, self.values(args))
            return call(P("the {0} of the class {1}", method, base), None, self.values(args))
        if name.type == "function_call":
            return self.index(self.say(name), args, self.braces(n))
        word = self.text(name)
        if n.id in self.set_here and self.is_value(word):  # only a list can be given new entries, not a function
            return self.index(self.say_identifier(name), args, self.braces(n))
        if self.braces(n) or self.is_value(word):
            return self.read_at(word, self.say_identifier(name), args, self.braces(n))
        if word in self.own_names:
            return call(word, None, self.values(args))
        if self.certainly_index(args):
            return self.index(word, args, False)
        found = self.special(word, args, effect)
        if found is not None:  # brackets where the words after a value could be taken for part of it
            found = type(found)(found.key, *fitted(found.key, found.parts))
        if found is None:
            found = self.known(None, word, word, args, effect)
        if found is not None:
            return found
        if self.sure or effect or word in BUILTINS or any(a.type == "string" for a in args):
            return call(word, None, self.values(args))
        return self.either_way(word, args)

    def shape(self, args, what, words):
        """zeros(n), zeros(m, n): `words` = (square, row, column, table, same shape, of a size)."""
        square, row, column, table, like, sized = words
        if not args:
            return None
        if len(args) == 2:
            a, b = args
            if self.text(a) == "1":
                return P(row, self.bracketed(b))
            if self.text(b) == "1":
                return P(column, self.bracketed(a))
            return P(table, self.bracketed(a), self.bracketed(b))
        if len(args) == 1:
            a = args[0]
            if a.type == "number" or self.scalar(a):
                return P(square, self.bracketed(a))
            if a.type == "function_call" and self.text(a.child_by_field_name("name")) == "size" and len(self.arguments(a)) == 1 and "size" not in self.vars:
                return P(like, self.bracketed(self.arguments(a)[0]))
            return P(sized, self.bracketed(a))
        if all(a.type != "string" for a in args):
            return P(sized, listed(map(self.bracketed, args)))
        return None

    SHAPES = {
        "zeros": ("a {0} by {0} table of zeros", "a row of zeros of length {0}", "a column of zeros of length {0}", "a table of zeros with {0} rows and {1} columns",
                  "zeros in the same shape as {0}", "a table of zeros of size {0}"),
        "ones": ("a {0} by {0} table of ones", "a row of ones of length {0}", "a column of ones of length {0}", "a table of ones with {0} rows and {1} columns",
                 "ones in the same shape as {0}", "a table of ones of size {0}"),
        "rand": ("a {0} by {0} table of random numbers from 0 up to 1", "a row of random numbers from 0 up to 1 of length {0}", "a column of random numbers from 0 up to 1 of length {0}",
                 "a table of random numbers from 0 up to 1 with {0} rows and {1} columns", "random numbers from 0 up to 1 in the same shape as {0}",
                 "a table of random numbers from 0 up to 1 of size {0}"),
        "randn": ("a {0} by {0} table of random numbers from the bell curve", "a row of random numbers from the bell curve of length {0}",
                  "a column of random numbers from the bell curve of length {0}", "a table of random numbers from the bell curve with {0} rows and {1} columns",
                  "random numbers from the bell curve in the same shape as {0}", "a table of random numbers from the bell curve of size {0}"),
        "cell": ("a {0} by {0} table of empty cells", "a row of empty cells of length {0}", "a column of empty cells of length {0}", "a table of empty cells with {0} rows and {1} columns",
                 "empty cells in the same shape as {0}", "a table of empty cells of size {0}"),
    }

    def special(self, word, args, effect):
        """The calls that need more than their values put in a sentence."""
        count = len(args)
        strings = [a.type == "string" for a in args]
        text = [self.text(a)[1:-1] if a.type == "string" else None for a in args]

        def done(words, *parts):
            return Act(words[0].lower() + words[1:], *parts) if effect else P(words, *parts)

        if word in self.SHAPES:
            return self.shape(args, word, self.SHAPES[word])
        if word == "eye" and count == 1 and (args[0].type == "number" or self.scalar(args[0])):
            return P("a {0} by {0} identity matrix (ones on its diagonal)", self.bracketed(args[0]))
        if word == "eye" and count == 2:
            return P("an identity matrix (ones on its diagonal) with {0} rows and {1} columns", *map(self.bracketed, args))
        if word == "size" and count == 2:
            d = self.text(args[1])
            of = self.bracketed(args[0])
            if d in ("1", "2"):
                return P("the number of rows of {0}" if d == "1" else "the number of columns of {0}", of)
            return P("the size of {0} along dimension {1}", of, self.bracketed(args[1]))
        if word in ("sum", "mean") and count == 2 and self.text(args[1]) in ("1", "2"):
            words = {("sum", "1"): "the total of each column of {0}", ("sum", "2"): "the total of each row of {0}",
                     ("mean", "1"): "the average of each column of {0}", ("mean", "2"): "the average of each row of {0}"}[word, self.text(args[1])]
            return P(words, self.bracketed(args[0]))
        if word in ("max", "min") and count == 3 and self.text(args[1]) == "[]" and self.text(args[2]) in ("1", "2"):
            words = {("max", "1"): "the largest in each column of {0}", ("max", "2"): "the largest in each row of {0}",
                     ("min", "1"): "the smallest in each column of {0}", ("min", "2"): "the smallest in each row of {0}"}[word, self.text(args[2])]
            return P(words, self.bracketed(args[0]))
        if word in ("sum", "mean") and count == 2 and args[1].type != "string":
            return P("the total of {0} along dimension {1}" if word == "sum" else "the average of {0} along dimension {1}", *map(self.bracketed, args))
        if word == "reshape" and count >= 2:
            return P("{0}, rearranged into the size {1}", self.bracketed(args[0]), listed(map(self.bracketed, args[1:])))
        if word == "sort" and count == 2 and text[1] in ("descend", "ascend"):
            return P("{0} from high to low" if text[1] == "descend" else "{0} in sorted order", self.bracketed(args[0]))
        if word in ("any", "all") and count == 1:
            if self.is_mask(self.inner(args[0])):
                return P("{0} holds for at least one entry" if word == "any" else "{0} holds for every entry", self.closed_test(args[0]))
            return P("at least one entry of {0} is true (not 0)" if word == "any" else "every entry of {0} is true (not 0)", self.bracketed(args[0]))
        if word == "find" and count in (1, 2):
            a = self.inner(args[0])
            where = self.test(args[0]) if self.is_mask(a) else P("{0} is not zero", self.bracketed(args[0]))
            if count == 1:
                return P("the positions where {0}", where)
            if self.text(args[1]) == "1":
                return P("the first position where {0}", where)
            return P("the first {0} positions where {1}", self.bracketed(args[1]), where)
        if word == "exist" and count in (1, 2) and (strings[0] or count == 2 and strings[1]):
            kind = text[1] if count == 2 else None
            words = {None: "{0} exists", "var": "a variable called {0} exists", "file": "the file {0} exists", "dir": "the folder {0} exists",
                     "builtin": "a built-in function called {0} exists", "class": "a class called {0} exists"}.get(kind)
            return P(words, self.bracketed(args[0])) if words else None
        if word == "struct":
            if not count:
                return P("an empty group")
            if count % 2 == 0 and all(strings[::2]):
                return P("a group with {0}", listed(set_to(text[i], self.bracketed(args[i + 1])) for i in range(0, count, 2)))
            return None
        if word == "input" and count == 2 and text[1] == "s":
            return P("the text typed in after the question {0}", self.bracketed(args[0]))
        if word == "regexp" and count >= 3 and all(strings[2:]):
            words = {"match": "the parts of {0} that fit the pattern {1}", "names": "the named parts of {0} picked out by the pattern {1}",
                     "tokens": "the pieces of {0} picked out by the pattern {1}", "split": "{0} split at each match of the pattern {1}"}
            if count == 3 and text[2] in words:
                return P(words[text[2]], self.bracketed(args[0]), self.bracketed(args[1]))
            return None
        if word == "sprintf" and count:
            if count == 1:
                return P("{0} with its codes filled in", self.bracketed(args[0]))
            return P("{0} filled in with {1}", self.bracketed(args[0]), listed(map(self.bracketed, args[1:])))
        if word == "fprintf" and count:
            return self.printed(args, strings, done)
        if word == "fopen" and count in (1, 2):
            if count == 1 and text[0] == "all":
                return P("the list of all open files")
            return P("the file {0}, opened with the mode {1}", self.bracketed(args[0]), self.bracketed(args[1]) if count == 2 else q("r"))
        if word in ("fclose", "close") and count == 1 and text[0] == "all":
            return done("Close all open files" if word == "fclose" else "Close all chart windows")
        if word == "warning" and count:
            if text[0] in ("off", "on") and count == 2:
                return done("Turn off the warning {0}" if text[0] == "off" else "Turn on the warning {0}", self.bracketed(args[1]))
            if text[0] in ("off", "on", "query", "error"):
                return None
            return done("Print the warning {0}", self.message(args))
        if word == "plot" and count:
            return self.plot(args, strings, done)
        if word == "subplot" and count == 3:
            return done("Divide the window into {0} rows and {1} columns of charts, and use place {2}", *map(self.bracketed, args))
        if word == "set" and count >= 3 and count % 2 and all(strings[1::2]):
            pairs = listed(set_to(text[i], self.bracketed(args[i + 1])) for i in range(1, count, 2))
            return done("Change {0}: {1}", self.bracketed(args[0]), pairs)
        if word == "get" and count == 2 and strings[1]:
            return P("the setting {1} of {0}", self.bracketed(args[0]), text[1])
        if word in ("hold", "grid", "axis", "close") and count == 1 and (word, text[0]) in COMMANDS:
            return done(COMMANDS[word, text[0]])
        if word == "feval" and count:
            return call(self.bracketed(args[0]), None, self.values(args[1:]))
        if word in ("cellfun", "arrayfun") and count >= 2:
            return self.applied(word, args, text)
        if word == "bsxfun" and count == 3:
            return P("{0} applied entry by entry to {1} and {2}, repeating single rows or columns as needed", *map(self.bracketed, args))
        return None

    def closed_test(self, n):
        text = self.test(n)
        return P("({0})", text) if self.inner(n).type in self.COMPOUND else text

    def message(self, args):
        """The words of error(…) and warning(…): perhaps a code first, then a text with values to fill in."""
        code = None
        if len(args) > 1 and args[0].type == "string" and re.fullmatch(r"['\"]\w+(?::\w+)+['\"]", self.text(args[0])):
            code, args = args[0], args[1:]
        text = self.bracketed(args[0]) if len(args) == 1 else P("{0} filled in with {1}", self.bracketed(args[0]), listed(map(self.bracketed, args[1:])))
        return P("{0} with the error code {1}", text, self.say(code)) if code is not None else text

    def printed(self, args, strings, done):
        where = None
        if not strings[0] and len(args) > 1 and (strings[1] or self.text(args[0]) in ("1", "2", "fid")):
            where, args = args[0], args[1:]
        elif not strings[0] and len(args) > 1:
            return None  # the first value may be a file or the text
        text = self.bracketed(args[0]) if len(args) == 1 else P("{0} filled in with {1}", self.bracketed(args[0]), listed(map(self.bracketed, args[1:])))
        if where is None or self.text(where) == "1":
            return done("Print {0}", text)
        if self.text(where) == "2":
            return done("Write to the error stream {0}", text)
        return done("Write {0} to {1}", text, self.bracketed(where))

    def plot(self, args, strings, done):
        if len(args) == 1:
            return done("Draw {0} as a line chart", self.bracketed(args[0]))
        if len(args) == 2 and strings[1] and not strings[0]:
            return done("Draw {0} as a line chart, with the style {1}", *map(self.bracketed, args))
        if not strings[0] and not strings[1]:
            rest = args[2:]
            if not rest:
                return done("Draw a line chart of {1} against {0}", *map(self.bracketed, args))
            if rest[0].type == "string" or len(rest) % 2 == 0:
                return done("Draw a line chart of {1} against {0}, with the style {2}", self.bracketed(args[0]), self.bracketed(args[1]), listed(map(self.bracketed, rest)))
        return done("Draw a chart from {0}", listed(map(self.bracketed, args)))

    def applied(self, word, args, text):
        options = [i for i in range(2, len(args) - 1) if text[i] == "UniformOutput"]
        packed = False
        data = args[1:]
        if options:
            i = options[0]
            if i + 2 != len(args) or self.text(args[i + 1]) not in ("false", "0"):
                return None
            data, packed = args[1:i], True
        elif any(t == "ErrorHandler" for t in text):
            return None
        if not data:
            return None
        if word == "cellfun":
            words = P("what {0} gives for each cell of {1}, as a cell list" if packed else "what {0} gives for each cell of {1}", "", "").key
        else:
            words = P("what {0} gives for each entry of {1}, as a cell list" if packed else "what {0} gives for each entry of {1}", "", "").key
        return P(words, self.bracketed(args[0]), listed(map(self.bracketed, data)))

    def say_field_expression(self, n):
        parts = self.kids(n)
        base = parts[0]
        fields = n.children_by_field_name("field")
        if not fields:
            return self.r.unknown(n)
        value = base.type != "identifier" or self.is_value(self.text(base))
        text = self.say(base)
        for i, field in enumerate(fields):
            if field.type == "identifier":
                word = self.text(field)
                if text is THIS and word in self.methods and word not in self.properties:
                    text = call(word, text)
                else:
                    text = member(word, self.enclosed(text))
            elif field.type == "indirect_access":
                text = P("the field of {0} named by {1}", self.enclosed(text), self.bracketed(self.kids(field)[0]))
            elif field.type == "function_call":
                chain, at = [], field
                while at.child_by_field_name("name").type == "function_call":
                    chain.append(at)
                    at = at.child_by_field_name("name")
                name = at.child_by_field_name("name")
                if name.type != "identifier":
                    return self.r.unknown(n)
                word, args = self.text(name), self.arguments(at)
                if any(c.type == "@" for c in at.children):
                    base_name = self.text(self.first(at, "superclass"))
                    text = P("the result of calling {0} on {1} with {2}", P("the {0} of the class {1}", word, base_name), self.enclosed(text), listed(self.values(args))) \
                        if args else call(P("the {0} of the class {1}", word, base_name), text)
                elif text is THIS and word in self.methods and word not in self.properties:
                    text = call(word, text, self.values(args))
                elif self.braces(at) or self.certainly_index(args) or text is THIS and word in self.properties \
                        or args and value and word in self.data_fields and word not in self.own_names:
                    text = self.index(member(word, self.enclosed(text)), args, self.braces(at))
                elif not args or not value:
                    text = call(word, self.enclosed(text), self.values(args))
                else:
                    text = self.either_way(member(word, self.enclosed(text)), args)
                for outer in reversed(chain):
                    text = self.index(text, self.arguments(outer), self.braces(outer))
            else:
                return self.r.unknown(n)
            value = True
        return text

    def enclosed(self, text):
        if isinstance(text, Phrase) and " " in text and text.key not in ("{0}’s {1}", "this object’s {0}", "{1} of {0}", "this object", "({0})"):
            return P("({0})", text)
        return text

    # ---- Commands ----
    def command_parts(self, n):
        name = self.first(n, "command_name")
        return self.text(name), [self.text(c) for c in n.named_children if c.type == "command_argument"]

    def command(self, n):
        """(tag, sentence) of a command written without brackets, or None."""
        word, args = self.command_parts(n)
        if word.startswith("!"):
            program, rest = word[1:], args
            if not program and args:
                program, rest = args[0], args[1:]
            if not program:
                return None
            return "Action", P("Run the program {0} with {1}", program, q(" ".join(rest))) if rest else P("Run the program {0}", program)
        if self.is_value(word) or word in FOREIGN or not re.fullmatch(r"[A-Za-z]\w*", word):
            return None
        if word not in self.own_names:
            key = (word, args[0] if args else None)
            if len(args) < 2 and key in COMMANDS:
                return "Action", P(COMMANDS[key])
            plain = all(re.fullmatch(r"[\w.*/\\:~-]+", a) for a in args)
            if word == "clear" and plain and args and not args[0].startswith("-"):
                return "Action", P("Forget the stored values {0}", listed(args))
            if word in ("load", "save") and plain and args and not any(a.startswith("-") for a in args):
                if word == "load":
                    return "Action", P("Load the values saved in the file {0}", args[0]) if len(args) == 1 else P("Load {1} from the file {0}", args[0], listed(args[1:]))
                return "Action", P("Save all values to the file {0}", args[0]) if len(args) == 1 else P("Save {1} to the file {0}", args[0], listed(args[1:]))
            if word == "disp" and args and plain:
                return "Action", P("Print {0}", q(" ".join(args)))
            if word == "import" and len(args) == 1:
                name = args[0]
                return "Prepare", P("Use everything from {0}", name[:-2]) if name.endswith(".*") else P("Use {0}", name)
            if word == "colormap" and plain and len(args) == 1:
                return "Action", P("Use the color scheme called {0}", args[0])
            if word == "pkg" and len(args) >= 2 and args[0] == "load" and plain:
                return "Prepare", P("Use the package {0}", listed(args[1:]))
        if not args:
            return "Action", P("Call {0}", word) if self.sure or word in self.own_names else P("Run {0}, or show it if it is a value", word)
        if word in self.own_names and all(re.fullmatch(r"[\w.\\/:-]+", a) for a in args):
            return "Action", P("Call {0} with {1}", word, listed(q(a) for a in args))
        if all(re.fullmatch(r"[\w.\\/:-]+", a) for a in args):  # a word after a name that is no value: it is handed over as text
            return "Action", P("Run the command {0} with {1}", word, listed(q(a) for a in args))

    # ---- Statements ----
    def silent(self, n):
        """A ";" after a statement: its value is not shown."""
        return SEMICOLON.match(self.r.data, n.end_byte) is not None  # asking the tree takes too long in a long file

    def damaged(self, n):
        stack = [n]
        while stack:
            for c in stack.pop().children:
                if c.is_missing or c.is_error and c.parent.type != "block":
                    return True
                if c.has_error and c.type != "block":
                    stack.append(c)
        return False

    def until(self, n):
        return n.type == "assignment" and n.start_byte in self.r.untils

    def block(self, n, steps, skip=None):
        kids = self.kids(n) if n.type in self.BLOCKS and self.r.untils else []
        if not any(map(self.until, kids)):
            return super().block(n, steps, skip)
        self.sequence([c for c in kids if c != skip], steps)

    def sequence(self, kids, steps):
        """Statements one after the other, with "do … until" in one piece."""
        at = 0
        while at < len(kids):
            c, depth, end = kids[at], 0, None
            if self.text(c).rstrip(";, \t") == "do":
                for i in range(at, len(kids)):
                    depth += (self.text(kids[i]).rstrip(";, \t") == "do") - self.until(kids[i])
                    if not depth:
                        end = i
                        break
            if end is None:
                if self.until(c):
                    steps.unknown(c)
                else:
                    kept = self.vars, self.sure, self.scalars
                    self.step(c, steps)
                    self.vars, self.sure, self.scalars = kept
                at += 1
                continue
            label = P("Do the steps below, and repeat them until {0}", self.test(kids[end].child_by_field_name("right")))
            steps.add("Loop", label, c)
            with steps.inside(label), self.place("loop"):
                if end == at + 1:
                    steps.add("Prepare", P("Do nothing here"), c)
                self.sequence(kids[at + 1 : end], steps)
            self.r.cover(*self.r.span(kids[end]))
            at = end + 1

    def step(self, n, steps):
        if n.type == "function_definition" and not n.is_error:
            return self.step_function_definition(n, steps)
        if not n.is_error and (n.has_error and self.damaged(n) or self.broken_line(n)):
            return steps.unknown(n)
        super().step(n, steps)

    def broken_line(self, n):
        """A part that could not be read stands on the same line: this is perhaps only a scrap of that line."""
        return n.start_point.row in self.broken_ends or n.end_point.row in self.broken_starts

    def step_command(self, n, steps):
        word, args = self.command_parts(n)
        if not args and self.is_value(word):
            return steps.unknown(n) if self.silent(n) else steps.add("Action", P("Show {0}", word), n)
        found = self.command(n)
        if found is None:
            return steps.unknown(n)
        steps.add(*found, n)

    def shown(self, text, n):
        return text if self.silent(n) else P("{0}, and show it", text)

    def expression(self, n, steps):
        """A value that stands alone."""
        if n.type == "identifier" and self.text(n) in FOREIGN and not self.is_value(self.text(n)):
            return steps.unknown(n)
        if n.type == "function_call":
            name = n.child_by_field_name("name")
            word = self.text(name)
            if name.type == "identifier" and not self.is_value(word) and word not in self.own_names and not self.braces(n):
                if word == "error" and self.arguments(n):
                    return steps.add("Exit", self.raises(self.message(self.arguments(n)), steps), n)
                if word == "assert" and len(self.arguments(n)) >= 1:
                    args = self.arguments(n)
                    return steps.add("Guard", sentences(P("Stop with an error unless {0}", self.test(args[0])),
                                                        P("The error says {0}", self.message(args[1:])) if len(args) > 1 else None), n)
            text = self.call(n, True)
            is_call = not (name.type == "identifier" and self.is_value(word)) and name.type == "identifier" and not self.braces(n)
        elif n.type == "field_expression":
            text = self.say(n)
            fields = n.children_by_field_name("field")
            is_call = bool(fields) and fields[-1].type == "function_call"
            # Standing alone with a ";", an entry would be of no use: "tc.verifyEqual(a, b);" is a call.
            of = text.parts[0] if is_call and getattr(text, "key", "") == "what {0} gives for {1}" and self.silent(n) and not self.braces(fields[-1]) else None
            if getattr(of, "key", "") in ("{0}’s {1}", "this object’s {0}"):
                text = P("the result of calling {0} on {1} with {2}", of.parts[-1], of.parts[0] if len(of.parts) > 1 else THIS, text.parts[1])
        else:
            text, is_call = self.say(n), False
        if is_call:
            steps.add("Action", as_step(text), n)
        elif self.silent(n):
            steps.add("Action", P("Work out {0}", text), n)
        else:
            steps.add("Action", P("Show {0}", text), n)

    def simple(self, n, values, steps):
        self.expression(n, steps)

    def base_of(self, n):
        """The name of the variable a target is a part of."""
        while n is not None and n.type != "identifier":
            n = n.child_by_field_name("object") or n.child_by_field_name("name")
        return self.text(n) if n is not None else None

    def target(self, n):
        return P("the value left out") if n.type == "ignored_argument" else self.say(n)

    def step_assignment(self, n, steps):
        left, right = n.child_by_field_name("left"), n.child_by_field_name("right")
        self.set_here.update(c.id for c in (self.kids(left) if left.type == "multioutput_variable" else [left]))
        sign = next((c for c in n.children if c.type == "="), None)
        op = self.r.added.get(sign.start_byte) if sign is not None else None
        tag = "Prepare" if left.type == "identifier" else "Action"
        if left.type == "multioutput_variable":
            return steps.add("Action", self.shown(self.several(left, right), n), n)
        if op:
            return steps.add("Action", self.shown(assign(op, self.say(left), self.side(right)), n), n)
        if left.type == "function_call" and left.child_by_field_name("name").type == "identifier":
            of, args = self.say_identifier(left.child_by_field_name("name")), self.arguments(left)
            added = [a for a in args if a.type == "binary_operator" and self.op(a) == "+" and self.is_end(a.children[0]) and self.text(a.children[-1]) == "1"]
            if added and len(args) == 1:
                words = "Add {1} to the end of the cell list {0}" if self.braces(left) else "Add {1} to the end of {0}"
                return steps.add("Action", self.shown(P(words, of, self.bracketed(right)), n), n)
            if len(args) == 2 and len(added) == 1 and not self.braces(left):
                other = args[1] if args[0] is added[0] or args[0].id == added[0].id else args[0]
                if other.type == "spread_operator":
                    words = "Add {1} to {0} as a new row" if args[0].id == added[0].id else "Add {1} to {0} as a new column"
                    return steps.add("Action", self.shown(P(words, of, self.bracketed(right)), n), n)
        if left.type == "function_call" and not self.braces(left) and [a.type for a in self.arguments(left)] == ["spread_operator"] \
                and left.child_by_field_name("name").type == "identifier" and not (right.type == "matrix" and not self.kids(right)):
            of = self.say_identifier(left.child_by_field_name("name"))
            return steps.add("Action", self.shown(P("Set all entries of {0} to {1}", of, self.value(right)), n), n)
        if right.type == "matrix" and not self.kids(right) and left.type == "function_call" and not self.braces(left):
            return steps.add("Action", self.shown(P("Remove {0}", self.say(left)), n), n)
        steps.add(tag, self.shown(P("Set {0} to {1}", self.say(left), self.value(right)), n), n)

    def several(self, left, right):
        """[a, b] = f(x): a function may give several results, in order."""
        targets = self.kids(left)
        named = [self.say(t) for t in targets if t.type != "ignored_argument"]
        skip = [t.type == "ignored_argument" for t in targets]
        places = [str(i + 1) for i, left_out in enumerate(skip) if not left_out]
        ordered = places == [str(i + 1) for i in range(len(places))]
        name = right.child_by_field_name("name") if right.type == "function_call" else None
        if name is None or name.type != "identifier" or self.braces(right) or self.is_value(self.text(name)):
            value = self.value(right)
        else:
            word, args = self.text(name), self.arguments(right)
            if word not in self.own_names and len(targets) == 2 and args:
                if word == "size" and len(args) == 1 and not any(skip):
                    return P("Set {0} to the number of rows and {1} to the number of columns of {2}", *named, self.bracketed(args[0]))
                dims = len(args) == 3 and self.text(args[1]) == "[]" and self.text(args[2]) in ("1", "2")
                sorting = word == "sort" and (len(args) == 1 or len(args) == 2 and self.text(args[1])[1:-1] in ("ascend", "descend"))
                if (word in ("max", "min") and (len(args) == 1 or dims) or sorting) and not skip[1]:
                    whole = self.special(word, args, False) or self.known(None, word, word, args, False)
                    if skip[0]:
                        return P("Set {0} to the earlier positions of the entries of {1}" if sorting else "Set {0} to the position of {1}", named[-1], whole)
                    return sentences(P("Set {0} to {1}", named[0], whole), P("Set {0} to the earlier positions of those entries" if sorting else "Set {0} to where it stands", named[1]))
            if named and ordered:  # only a function gives several results
                given = listed(self.values(args))
                if len(named) == 1:
                    return P("Set {0} to the first result of calling {1} with {2}", named[0], word, given) if args else P("Set {0} to the first result of calling {1}", named[0], word)
                if args:
                    return P("Call {1} with {2} and set {0} to its results, in this order", listed(named), word, given)
                return P("Call {1} and set {0} to its results, in this order", listed(named), word)
            value = call(word, None, self.values(args))
        if not named:
            return P("Work out {0}, keeping none of its results", value)
        if not ordered:
            return P("Set {0} to result number {1} of {2}", listed(named), listed(places), value)
        if len(named) == 1:
            return P("Set {0} to the first result of {1}", named[0], value)
        return P("Set {0} to the results of {1}, in this order", listed(named), value)

    def step_if_statement(self, n, steps):
        test = n.child_by_field_name("condition")
        label = P("If {0}", self.test(test))
        body = self.first(n, "block")
        steps.add("Check", label, n, body if body is not None else test)
        self.branch(label, body, steps)
        for c in self.kids(n):
            if c.type == "elseif_clause":
                label = P("Otherwise, if {0}", self.test(c.child_by_field_name("condition")))
                steps.add("Else", label, c, self.first(c, "block") or c.child_by_field_name("condition"), test=True)
                self.branch(label, self.first(c, "block"), steps)
            elif c.type == "else_clause":
                label = P("Otherwise")
                inside = self.first(c, "block")
                steps.add("Else", label, c, inside)
                self.branch(label, inside, steps)

    def branch(self, label, body, steps, kind=None):
        if body is not None:
            self.body(label, body, steps, kind)

    def step_switch_statement(self, n, steps):
        value = n.child_by_field_name("condition")
        steps.add("Branch", P("Choose a case using {0}", self.value(value)), n, value)
        with steps.inside():
            for c in self.kids(n):
                if c.id == value.id:
                    continue
                if c.type == "case_clause":
                    given = c.child_by_field_name("condition")
                    rows = self.rows(given) if given.type == "cell" else None
                    label = P("Case {0}", self.either([self.value(e) for r in rows for e in r]) if rows and rows[0] else self.value(given))
                elif c.type == "otherwise_clause":
                    given, label = c, P("If no case matches")
                else:
                    steps.unknown(c)
                    continue
                body = self.first(c, "block")
                steps.add("Case", label, c, body if body is not None else given)
                self.branch(label, body, steps)

    def step_for_statement(self, n, steps):
        iterator = self.first(n, "iterator")
        name, values = self.kids(iterator)
        words = self.text(name)
        of = self.inner(values)
        if of.type == "range":
            parts = self.kids(of)
            if len(parts) == 2:
                label = P("For each {0} from {1} to {2}", words, *map(self.bracketed, parts))
            else:
                start, step, end = parts
                down = step.type == "unary_operator" and self.op(step) == "-"
                size = self.kids(step)[-1] if down else step
                if self.text(size) == "1":
                    label = P("For each {0} from {1} down to {2}" if down else "For each {0} from {1} to {2}", words, self.bracketed(start), self.bracketed(end))
                else:
                    label = P("For each {0} from {1} down to {2}, in steps of {3}" if down else "For each {0} from {1} to {2}, in steps of {3}",
                              words, self.bracketed(start), self.bracketed(end), self.bracketed(size))
        else:
            label = P("For each column {0} of {1} (each entry, if it is a single row)", words, self.value(values))
        together = n.children[0].type == "parfor"
        options = self.first(n, "parfor_options")
        if together:
            label = P("{0}, several rounds at the same time", label)
            if options:
                label = P("{0}, using at most {1} workers", label, self.value(self.kids(options)[0]))
        body = self.first(n, "block")
        steps.add("Loop", label, n, body if body is not None else iterator)
        self.branch(label, body, steps, "loop")

    def step_while_statement(self, n, steps):
        test = n.child_by_field_name("condition")
        label = P("Repeat forever") if self.text(test).strip("() ") in ("true", "1") else P("Repeat while {0}", self.test(test))
        body = self.first(n, "block")
        steps.add("Loop", label, n, body if body is not None else test)
        self.branch(label, body, steps, "loop")

    def step_break_statement(self, n, steps):
        steps.add("Exit", P("Leave the loop"), n)

    def step_continue_statement(self, n, steps):
        steps.add("Exit", P("Skip to the next loop round"), n)

    def step_return_statement(self, n, steps):
        steps.add("Return", P("Leave this function") if self.function_depth else P("Stop reading this file here"), n)

    function_depth = 0

    def step_try_statement(self, n, steps):
        body = self.first(n, "block")
        kept_clean = n.start_byte in self.r.kept_clean
        steps.add("Try", P("Do the following steps; whatever happens, the steps for the end are done as well") if kept_clean else P("Try the following steps"), n, body)
        if body is not None:
            self.body(None, body, steps, "try")
        for c in self.kids(n):
            if c.type != "catch_clause":
                continue
            name = self.first(c, "identifier")
            label = P("If the preceding steps raise {0} (called {1}), handle it here", P("an error"), self.text(name)) if name else \
                P("If the preceding steps raise {0}, handle it here", P("an error"))
            inside = self.first(c, "block")
            if kept_clean:
                label = P("At the end, whatever happened before")
            steps.add("Finally" if kept_clean else "Catch", label, c, inside)
            self.branch(label, inside, steps)

    def step_global_operator(self, n, steps):
        steps.add("Prepare", P("Use the shared {0} from outside this function", listed(self.text(c) for c in self.kids(n))), n)

    def step_persistent_operator(self, n, steps):
        steps.add("Prepare", P("Keep {0} from one call of this function to the next", listed(self.text(c) for c in self.kids(n))), n)

    def step_spmd_statement(self, n, steps):
        body = self.first(n, "block")
        steps.add("Prepare", P("Run the steps below on several workers at the same time"), n, body)
        if body is not None:
            self.body(None, body, steps)

    def step_arguments_statement(self, n, steps):
        steps.add("Prepare", P("Check the values handed to this function"), n, self.first(n, "property", "class_property"))
        with steps.inside():
            for c in self.kids(n):
                if c.type == "class_property":
                    steps.add("Prepare", P("Also accept the settings that {0} has, as {1}", self.text(c).split(".?", 1)[1], self.text(c).split(".?", 1)[0]), c)
                elif c.type == "property":
                    name, rules = self.declared(c)
                    steps.add("Guard", sentences(P("Expect the value {0}", name), *rules), c)
                else:
                    steps.unknown(c)

    def declared(self, n):
        """(name, what is demanded of it) of a line in an arguments or properties block."""
        name = n.child_by_field_name("name")
        rules = []
        for c in self.kids(n):
            if c.id == name.id:
                continue
            if c.type == "dimensions":
                rules.append(P("It has the size {0}", " by ".join("any" if x.type == "spread_operator" else self.text(x) for x in self.kids(c))))
            elif c.type in ("identifier", "property_name"):
                rules.append(P("It is of the kind {0}", self.text(c)))
            elif c.type == "validation_functions":
                rules.append(P("It must pass {0}", listed(self.text(x) for x in self.kids(c))))
            elif c.type == "default_value":
                rules.append(P("If not given, it is {0}", self.value(self.kids(c)[0])))
            else:
                rules.append(self.r.unknown(c))
        return self.text(name), rules

    # ---- Functions ----
    def names_set(self, body):
        """(names set in this code, not inside functions of their own; whether others may appear unseen)."""
        found, unseen, stack = set(), False, [body]
        while stack:
            n = stack.pop()
            if n != body and n.type in ("function_definition", "class_definition", "lambda"):
                continue
            targets = []
            if n.type == "assignment":
                left = n.child_by_field_name("left")
                if left is not None:
                    targets = self.kids(left) if left.type == "multioutput_variable" else [left]
            elif n.type == "iterator":
                targets = self.kids(n)[:1]
            elif n.type in ("global_operator", "persistent_operator", "catch_clause"):
                targets = [c for c in self.kids(n) if c.type == "identifier"]
            elif n.type == "function_call":
                name = n.child_by_field_name("name")
                word = self.text(name)
                if word in ("eval", "evalin", "assignin") or word == "load" and n.parent is not None and n.parent.type in ("block", "source_file"):
                    unseen = True
            elif n.type == "command" and self.command_parts(n)[0] in ("load", "eval"):
                unseen = True
            found.update(filter(None, map(self.base_of, targets)))
            stack.extend(n.named_children)
        return found, unseen

    def function_names(self, body):
        """Names that are given a function in this code, and never a written list, text or number."""
        holds, data, stack = set(), set(), [body]
        while stack:
            n = stack.pop()
            if n.type == "assignment":
                left, right = n.child_by_field_name("left"), n.child_by_field_name("right")
                if left is not None and left.type == "identifier" and right is not None:
                    if right.type in ("lambda", "handle_operator") or right.type == "function_call" and self.text(right.child_by_field_name("name")) == "str2func":
                        holds.add(self.text(left))
                    elif right.type in ("number", "string", "matrix", "cell", "range"):
                        data.add(self.text(left))
            stack.extend(c for c in n.named_children if c.type != "function_definition")
        return holds - data

    def parameters(self, n):
        given = self.first(n, "function_arguments")
        return [c for c in self.kids(given) if c.type in ("identifier", "ignored_argument")] if given else []

    def outputs(self, n):
        out = self.first(n, "function_output")
        if out is None:
            return []
        inside = self.kids(out)
        return self.kids(inside[0]) if inside and inside[0].type == "multioutput_variable" else inside

    def scalar_names(self, body):
        """Names that certainly hold one number each time they are set: loop counters, counts and written numbers."""
        sure, other, stack = set(), set(), [body]
        while stack:
            n = stack.pop()
            if n.type == "iterator":
                kids = self.kids(n)
                (sure if len(kids) == 2 and kids[1].type == "range" else other).add(self.text(kids[0]))
            elif n.type == "assignment":
                left, right = n.child_by_field_name("left"), n.child_by_field_name("right")
                if left is not None and right is not None:
                    name = right.child_by_field_name("name") if right.type == "function_call" else None
                    word = self.text(name)
                    args = len(self.arguments(right)) if name is not None else 0
                    if left.type == "identifier":
                        one = right.type == "number" or word in ("numel", "length") or word == "size" and args == 2
                        (sure if one else other).add(self.text(left))
                    elif left.type == "multioutput_variable":
                        for t in self.kids(left):
                            (sure if word == "size" else other).add(self.base_of(t))
            stack.extend(c for c in n.named_children if c.type != "function_definition")
        return sure - other

    def step_function_definition(self, n, steps):
        name = n.child_by_field_name("name")
        if name is None:
            return steps.unknown(n)
        word = self.text(name)
        accessor = next((c.type for c in n.children if c.type in ("set.", "get.")), "")
        full = f"{self.owner_name}.{accessor}{word}" if self.owner_name else accessor + word
        params = [self.text(c) for c in self.parameters(n)]
        outputs = [self.text(c) for c in self.outputs(n)]
        body = self.first(n, "block")
        kept = self.vars, self.sure, self.scalars, self.me, self.places, self.function_depth
        outer = self.handles, self.given
        nested = self.function_depth > 0
        found, unseen = self.names_set(body) if body is not None else (set(), False)
        self.vars = (kept[0] if nested else set()) | found | set(params) | set(outputs)
        self.sure = not unseen and (not nested or kept[1])
        self.scalars = self.scalar_names(n) - set(params)
        self.handles = self.function_names(n.child_by_field_name("name").parent if body is None else body) | (outer[0] if nested else set())
        self.given = (set(params) | (outer[1] if nested else set())) - (self.filled(body) if body is not None else set())
        self.places, self.function_depth = [], self.function_depth + 1
        static = self.owner_name and word not in self.static
        self.me = None
        if static and word == self.owner_name and outputs:
            self.me = outputs[0]
        elif static and params:
            self.me = params[0]
        inner = Steps(self.r, full, self.owner)
        for c in self.kids(n):
            if c.type == "arguments_statement":
                self.step(c, inner)
            elif c.is_error:
                inner.unknown(c)
        if body is not None:
            self.block(body, inner)
        head = body or n
        results = f"[{', '.join(outputs)}] = " if len(outputs) > 1 else f"{outputs[0]} = " if outputs else ""
        record = self.r.function(full, n, inner, params, f"{results}{full}({', '.join(params)})", self.help(n), self.owner, body, word == "main" and not nested)
        first = self.r.span(n)[0]
        self.r.cover(first, self.r.span(name)[1])
        given = self.first(n, "function_arguments")
        if given is not None:
            self.r.cover(first, self.r.span(given)[1])
        self.separate.add(n.id)
        if body is not None:
            self.separate.add(body.id)
            self.trace(body, record, dict.fromkeys(self.vars))
        self.vars, self.sure, self.scalars, self.me, self.places, self.function_depth = kept
        self.handles, self.given = outer

    def help(self, n):
        """The comment below the first line of a definition, or above it."""
        comment = next((c for c in n.children if c.type == "comment"), None)
        if comment is None:
            comment = n.prev_sibling if n.prev_sibling is not None and n.prev_sibling.type == "comment" and n.prev_sibling.end_point.row >= n.start_point.row - 1 else None
        if comment is None:
            return None
        lines = []
        for line in self.text(comment).split("\n"):
            line = re.sub(r"^\s*[%#]+[{}]?", "", line).strip()
            if not line and lines:
                break
            if line:
                lines.append(line)
        return self.clean("\n".join(lines))

    # ---- Classes ----
    static = frozenset()

    def attributes(self, n):
        given = self.first(n, "attributes")
        return ["".join(self.text(a).split()) for a in self.kids(given)] if given else []

    def step_class_definition(self, n, steps):
        name = self.text(n.child_by_field_name("name"))
        above = self.first(n, "superclasses")
        bases = [self.text(c) for c in self.kids(above)] if above else []
        blocks = [c for c in self.kids(n) if c.type in ("methods", "properties", "events", "enumeration")]
        fields, methods, static = [], set(), set()
        for b in blocks:
            attributes = self.attributes(b)
            for c in self.kids(b):
                if b.type == "properties" and c.type == "property" and c.child_by_field_name("name") is not None:
                    kind = next((self.text(x) for x in self.kids(c)[1:] if x.type == "identifier"), "")
                    fields.append((self.text(c.child_by_field_name("name")), kind, c))
                elif b.type == "methods" and c.type == "function_definition" and c.child_by_field_name("name") is not None:
                    word = self.text(c.child_by_field_name("name"))
                    methods.add(word)
                    if any(a.lower() in ("static", "static=true") for a in attributes):
                        static.add(word)
        usr = self.r.type(name, n, fields, self.help(n), bases)
        text = P("Define the class {0}, based on {1}", name, listed(bases)) if bases else P("Define the class {0}", name)
        if "handle" in bases:
            text = sentences(text, P("Copies of its objects all refer to the same object"))
        steps.add("Prepare", text, n, blocks[0] if blocks else None)
        head = self.first(n, "superclasses") or n.child_by_field_name("name")
        self.r.cover(self.r.span(n)[0], self.r.span(head)[1])
        kept = self.methods, self.properties, self.static, self.own_names
        self.methods, self.properties, self.static = methods, {f[0] for f in fields}, static
        with self.inside_class(name, usr, bases), steps.inside():
            for c in self.kids(n):
                if c.type == "properties":
                    self.properties_block(c, steps)
                elif c.type == "methods":
                    self.methods_block(c, steps)
                elif c.type == "events":
                    words = [self.text(x) for x in self.kids(c) if x.type == "identifier"]
                    steps.add("Prepare", P("Each object can announce {0}", listed(words)), c) if words else steps.unknown(c)
                elif c.type == "enumeration":
                    words = [self.text(self.kids(x)[0]) if len(self.kids(x)) == 1 else P("{0} (made from {1})", self.text(self.kids(x)[0]), listed(map(self.value, self.kids(x)[1:])))
                             for x in self.kids(c) if x.type == "enum"]
                    steps.add("Prepare", P("The only possible values are {0}", listed(words)), c) if words else steps.unknown(c)
                elif c.is_error:
                    steps.unknown(c)
        self.methods, self.properties, self.static, self.own_names = kept

    def properties_block(self, n, steps):
        words = {a.lower() for a in self.attributes(n)}
        shared = "constant" in words or "constant=true" in words
        inside = [c for c in self.kids(n) if c.type != "attributes"]
        words_of = P("The values below follow these rules: {0}", listed(self.attributes(n))) if self.attributes(n) else P("What each object of {0} holds", self.owner_name)
        steps.add("Prepare", words_of, n, inside[0] if inside else None)
        for c in inside:
            if c.type != "property" or c.child_by_field_name("name") is None:
                steps.unknown(c)
                continue
            name, rules = self.declared(c)
            start = P("All objects share the fixed value {0}", name) if shared else P("Each object has {0}", name)
            steps.add("Prepare", sentences(start, *rules), c)

    def methods_block(self, n, steps):
        inside = [c for c in self.kids(n) if c.type != "attributes"]
        words = P("The functions below follow these rules: {0}", listed(self.attributes(n))) if self.attributes(n) else P("The functions of {0}", self.owner_name)
        steps.add("Prepare", words, n, inside[0] if inside else None)
        for c in inside:
            if c.type == "function_definition":
                self.step_function_definition(c, steps)
            elif c.type == "function_signature":
                name = c.child_by_field_name("name")
                steps.add("Prepare", P("Every {0} must offer the function {1}", self.owner_name, self.text(name)), c) if name else steps.unknown(c)
            else:
                steps.unknown(c)

    # ---- Links ----
    def wanted(self, n, env):
        if n.type == "command":
            word, args = self.command_parts(n)
            return (word, [word], len(args)) if word in self.own_names and word not in env else (None, [], 0)
        name = n.child_by_field_name("name")
        if name is None or name.type != "identifier" or self.braces(n) or any(c.type == "@" for c in n.children):
            return None, [], 0
        word, args = self.text(name), self.arguments(n)
        if self.r.data[n.start_byte - 1 : n.start_byte] == b".":  # after a dot; asking for the parent is slow in a long file
            own = self.me and self.r.data[: n.start_byte].endswith(f"{self.me}.".encode())
            if own and self.owner_name and word in self.methods:
                return word, [f"{self.owner_name}.{word}"], len(args)
            return None, [], 0
        if word in env or word in BUILTINS and word not in self.own_names or self.certainly_index(args):
            return None, [], 0
        names = [f"{self.owner_name}.{word}", word] if self.owner_name else [word]
        return word, names, len(args)

    # ---- The file ----
    def survey(self, root):
        stack = [root]
        while stack:
            n = stack.pop()
            if n.type == "function_definition":
                name = n.child_by_field_name("name")
                if name is not None:
                    self.own_names.add(self.text(name))
            elif n.type == "assignment":
                left = n.child_by_field_name("left")
                if left is not None and left.type == "field_expression":
                    for f in left.children_by_field_name("field"):
                        while f is not None and f.type == "function_call":
                            f = f.child_by_field_name("name")
                        self.data_fields.add(self.text(f))
            elif n.type == "function_call" and self.text(n.child_by_field_name("name")) == "struct":
                self.data_fields.update(self.text(a)[1:-1] for a in self.arguments(n)[::2] if a.type == "string")
            elif n.type == "property":
                self.data_fields.add(self.text(n.child_by_field_name("name")))
            stack.extend(n.named_children)


def sections(reading):
    """"%% title" starts a part of its own."""
    for at, line in enumerate(reading.code, 1):
        found = re.match(r"\s*%%[ \t]+(.*\S)", line)
        if found and any(f["line"] <= at <= f["end"] for f in reading.functions):
            reading.note(at, at, P("The part below is called {0}", q(found[1])))


def read(reading, root):
    m = Matlab(reading)
    m.survey(root)
    stack = [root] if root.has_error else []
    while stack:
        n = stack.pop()
        if n.is_error:
            m.broken_starts.add(n.start_point.row)
            m.broken_ends.add(n.end_point.row)
        else:
            stack.extend(c for c in n.children if c.has_error)
    found, unseen = m.names_set(root)
    m.vars, m.sure, m.scalars = found, False, m.scalar_names(root)
    m.handles = m.function_names(root)
    handles = m.handles
    steps = Steps(reading, P("the program"))
    script = any(c.type not in m.DEFINITIONS and not c.is_error for c in m.kids(root))
    m.sequence(m.kids(root), steps)
    m.handles = handles
    if steps.rows:
        m.vars = found
        record = reading.top(steps, script, script)
        m.trace(root, record, dict.fromkeys(found))
    sections(reading)
