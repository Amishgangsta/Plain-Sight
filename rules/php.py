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
"""PHP: from the parser's tree to everyday steps. A file mixes page text and code: the page parts are turned into a
marker statement before the file is read, so that they stand in the right block. Variables keep their "$": without it
"$limit" and the fixed value "limit" would read the same."""
import re
from bisect import bisect
from analyze_code import Steps, pieces
from phrases import CALLS, FUNCTIONS, P, Act, Phrase, TESTS, THIS, OPPOSITE, as_step, bare, binary, call, capital, closed, code, fitted, inside, item, listed, member, new, q, sentences, set_to, unary, whether, marked as with_marks
from rules.common import Common

# Functions everyone meets: (name, how many values) -> the sentence, and which value goes in which place when the order
# differs. A capital marks something done.
KNOWN = {
    ("count", 1): "the number of items in {0}", ("sizeof", 1): "the number of items in {0}", ("strlen", 1): "the number of characters in {0}",
    ("mb_strlen", 1): "the number of characters in {0}", ("str_replace", 3): ("{0} with {1} replaced by {2}", (2, 0, 1)),
    ("explode", 2): ("{0} split at each {1}", (1, 0)), ("implode", 2): ("the items of {0} joined with {1}", (1, 0)),
    ("join", 2): ("the items of {0} joined with {1}", (1, 0)), ("in_array", 2): ("{0} contains {1}", (1, 0)),
    ("array_key_exists", 2): ("{0} has {1}", (1, 0)), ("str_contains", 2): "{0} contains {1}", ("str_starts_with", 2): "{0} starts with {1}",
    ("str_ends_with", 2): "{0} ends with {1}", ("array_map", 2): ("{0} with each item changed by {1}", (1, 0)),
    ("array_filter", 2): "the items of {0} that pass {1}", ("array_filter", 1): "the items of {0} that are not empty",
    ("array_merge", 2): "{0} followed by {1}", ("array_push", 2): "Add {1} to the end of {0}", ("array_unshift", 2): "Put {1} at the start of {0}",
    ("array_pop", 1): "the last item of {0}, taken out", ("array_shift", 1): "the first item of {0}, taken out", ("array_keys", 1): "the keys of {0}",
    ("array_values", 1): "the values in {0}", ("array_sum", 1): "the total of {0}", ("array_reverse", 1): "{0} in reverse order",
    ("array_unique", 1): "{0}, without repeats", ("array_slice", 2): "the part of {0} from position {1} on", ("array_search", 2): ("the key of {1} in {0}", (1, 0)),
    ("range", 2): "the numbers from {0} to {1}", ("sort", 1): "Sort {0}", ("rsort", 1): "Sort {0} from high to low", ("usort", 2): "Sort {0}, comparing with {1}",
    ("substr", 2): "the part of {0} from position {1} on", ("substr", 3): ("{0}, {1} characters long", None), ("strpos", 2): "the position of {1} in {0}",
    ("trim", 1): "{0} without spaces at the ends", ("trim", 2): "{0} without {1} around it", ("strtolower", 1): "{0} in lower case",
    ("strtoupper", 1): "{0} in capitals", ("ucfirst", 1): "{0} with a capital first letter", ("str_repeat", 2): "{0} repeated {1} times",
    ("htmlspecialchars", 1): "{0} made safe to show in a page", ("htmlspecialchars", 3): "{0} made safe to show in a page (options: {1}, {2})",
    ("htmlspecialchars", 2): "{0} made safe to show in a page (options: {1})", ("preg_match", 2): ("{0} fits the pattern {1}", (1, 0)),
    ("preg_replace", 3): ("{0} with the pattern {1} replaced by {2}", (2, 0, 1)), ("number_format", 1): "{0} as text, rounded to a whole number",
    ("number_format", 2): "{0} as text with {1} decimals", ("round", 1): "{0} rounded to a whole number", ("round", 2): "{0} rounded to {1} decimals",
    ("floor", 1): "{0} rounded down", ("ceil", 1): "{0} rounded up", ("abs", 1): "{0} without its sign", ("sqrt", 1): "the square root of {0}",
    ("pow", 2): "{0} to the power of {1}", ("max", 2): "the largest of {0} and {1}", ("min", 2): "the smallest of {0} and {1}",
    ("max", 1): "the largest of {0}", ("min", 1): "the smallest of {0}", ("rand", 2): "a random number from {0} to {1}",
    ("random_int", 2): "a random number from {0} to {1}", ("mt_rand", 2): "a random number from {0} to {1}",
    ("intval", 1): "the whole number in {0}", ("floatval", 1): "{0} as a number", ("strval", 1): "{0} as text",
    ("is_array", 1): "{0} is a list", ("is_string", 1): "{0} is text", ("is_int", 1): "{0} is a whole number",
    ("is_numeric", 1): "{0} is a number", ("is_object", 1): "{0} is an object", ("is_bool", 1): "{0} is true or false",
    ("json_encode", 1): "{0} written out as JSON text", ("json_decode", 1): "the data read from the JSON text {0}",
    ("file_get_contents", 1): "all text in the file {0}", ("file_put_contents", 2): ("Write {0} to {1}", (1, 0)), ("file_exists", 1): "the file {0} exists",
    ("is_dir", 1): "{0} is a folder", ("mkdir", 1): "Make the folder {0}", ("unlink", 1): "Delete the file {0}",
    ("fopen", 2): "the file {0}, opened with the mode {1}", ("fclose", 1): "Close {0}", ("header", 1): "Send the header {0} to the browser",
    ("time", 0): "the current time", ("date", 1): "the current time, written as {0}", ("date", 2): ("the time {0}, written as {1}", (1, 0)),
    ("sleep", 1): "Wait {0} seconds", ("uniqid", 0): "a new unique id", ("session_start", 0): "Start a session, to remember this visitor",
    ("error_log", 1): "Write {0} to the error log", ("var_dump", 1): "Write out {0} with its details, for checking",
    ("print_r", 1): "Write out {0} in readable form", ("function_exists", 1): "a function called {0} exists", ("class_exists", 1): "a class called {0} exists",
    ("method_exists", 2): "{0} has a function called {1}",
}
KNOWN_ON = {("getMessage", 0): "the message of {0}"}

# Tests of this language's own, and what they become when turned around.
NOT = {"{0} equals {1}, after converting if needed": "{0} is not equal to {1}, even after converting if needed",
       "{0} is missing or empty": "{0} is there and not empty", "the file {0} exists": "the file {0} does not exist", "{0} exists": "{0} does not exist",
       "{0} is a list": "{0} is not a list", "{0} is text": "{0} is not text", "{0} fits the pattern {1}": "{0} does not fit the pattern {1}",
       "{0} is a whole number": "{0} is not a whole number", "{0} is a number": "{0} is not a number", "{0} is an object": "{0} is not an object",
       "{0} is true or false": "{0} is neither true nor false", "{0} is a folder": "{0} is not a folder", "{0} contains exactly {1}": "{0} does not contain exactly {1}",
       "a function called {0} exists": "there is no function called {0}", "a class called {0} exists": "there is no class called {0}",
       "{0} has a function called {1}": "{0} does not have a function called {1}", "{0} has a value": "{0} has no value"}
NOT |= {b: a for a, b in NOT.items()}
MINE = {*NOT, "either {0} or {1}, but not both"}
# Wordings that end in a list, or in "or": with more words behind them they need brackets.
OPEN = {"{0} filled in with {1}", "{0}, using {1}", "{0}, based on {1}", "the text {0}", "{0} then {1}", "{0} followed by {1}", "{0} or, if that is missing, {1}",
        "{0} or, if that is empty or false, {1}", "{0} if {1}, otherwise {2}", "{0}, then {1}", "{0} and {1}", "{0}, {1}", "{0} and {1} more", "{0} or {1}",
        "the setup of the class this one is based on, using {0}", "the list {0}", "a group with {0}", "a set with {0}"}
# A list goes on in the next part: these need no brackets inside one another.
JOINS = {"{0}, {1}", "{0} and {1}", "{0} and {1} more", "{0} or {1}", "{0} then {1}", "{0}, then {1}"}
CONSTANTS = {"PHP_EOL": "a new line", "__DIR__": "the folder this file is in", "__FILE__": "the path of this file", "__CLASS__": "the name of this class",
             "__FUNCTION__": "the name of this function", "__METHOD__": "the name of this function"}
CASTS = {"int": "a whole number", "integer": "a whole number", "float": "a number", "double": "a number", "real": "a number", "bool": "true or false",
         "boolean": "true or false", "array": "a list", "object": "an object"}
# self, static and parent: what the class is called, and what its name is called.
SCOPES = {"self": ("this class", "the name of this class"), "static": ("the class this is called on", "the name of the class this is called on"),
          "parent": ("the class this one is based on", "the name of the class this one is based on")}
# Functions that PHP runs by itself.
SPECIAL = {"__toString": "Define what {0} looks like as text", "__get": "Define what reading a missing property of {0} gives",
           "__set": "Define what happens when a missing property of {0} is changed", "__isset": "Define how to tell whether a missing property of {0} is set",
           "__unset": "Define what happens when a missing property of {0} is removed", "__call": "Define what happens when a missing function of {0} is called",
           "__callStatic": "Define what happens when a missing function is called on the class {0} itself",
           "__invoke": "Define what happens when {0} is called like a function", "__clone": "Define what happens when {0} is copied",
           "__destruct": "Define what happens when an object is cleared away: {0}"}
# What may stand at the top of a file without doing anything when the file runs.
DECLARED = ("php_tag", "function_definition", "class_declaration", "interface_declaration", "trait_declaration", "enum_declaration",
            "namespace_definition", "namespace_use_declaration", "declare_statement", "const_declaration")


def is_test(x):
    if not isinstance(x, Phrase):
        return False
    if x.key == "{0}, hiding any warnings":
        return is_test(x.parts[0])
    return x.key in TESTS or x.key in MINE or x.key in ("({0})", "{0} and {1}", "{0} or {1}") and all(map(is_test, x.parts))


def runs_on(x):
    """Whether words put behind this could be taken for part of it."""
    if not isinstance(x, Phrase) or x.key == "({0})":
        return False
    if x.key in OPEN or x.key in CALLS and " with " in x.key or x.key in FUNCTIONS or x.key == "a new {0} using {1}":
        return True
    end = re.search(r"\{(\d)\}$", x.key)
    return bool(end) and runs_on(x.parts[int(end[1])])


def last_entry(x):
    """In "a, b" followed by "and c", b is one entry of the list: it gets brackets if it has a list of its own."""
    return type(x)(x.key, x.parts[0], P("({0})", x.parts[1])) if runs_on(x.parts[1]) and x.parts[1].key not in JOINS else x


def tidy(x):
    """Brackets round a value that ends in a list, wherever the sentence goes on after it."""
    if not isinstance(x, Phrase):
        return x
    parts = []
    for i, part in enumerate(x.parts):
        part = tidy(part)
        after = x.key.partition("{%d}" % i)[2]
        listing = x.key in JOINS and getattr(part, "key", "") not in JOINS  # one entry of a list: a comma does not end it
        if (after and (after[0] not in ".:,;)" or listing and after[0] == ",") and runs_on(part) and not isinstance(part, Act) and not part.key[:1].isupper()
                and not (x.key in JOINS and part.key in JOINS) and x.key != "({0})"
                or i == 1 and x.key in ("{0} and {1}", "{0} filled in with {1}") and getattr(part, "key", "") == "{0} filled in with {1}"):
            part = P("({0})", part)
        if after and x.key in ("{0}, {1}", "{0} and {1}", "{0} and {1} more") and getattr(part, "key", "") == "{0}, {1}":
            part = last_entry(part)
        parts.append(part)
    return type(x)(x.key, *parts)


class Php(Common):
    DEFINITIONS = ("function_definition", "class_declaration", "interface_declaration", "trait_declaration", "enum_declaration", "method_declaration")
    CALLS = ("function_call_expression", "member_call_expression", "nullsafe_member_call_expression", "scoped_call_expression")
    NEW = ("object_creation_expression",)
    BLOCKS = ("compound_statement", "colon_block")
    NOTHING = ("null",)
    TEXTS = ("string", "encapsed_string", "heredoc", "nowdoc")
    PLAIN = ("integer", "float", "boolean", "null", "variable_name", "name", "class_constant_access_expression")
    COMPOUND = ("binary_expression", "update_expression", "assignment_expression", "augmented_assignment_expression", "reference_assignment_expression",
                "conditional_expression", "cast_expression", "arrow_function", "match_expression", "include_expression", "include_once_expression",
                "require_expression", "require_once_expression", "error_suppression_expression", "print_intrinsic")
    SIGNS = {"&&": "and", "||": "or", "AND": "and", "OR": "or", "XOR": "xor", "instanceof": "kind"}
    TRUTH = "{0} is set"
    CONSTRUCTOR = "__construct"
    KNOWN, KNOWN_ON = {k: v for k, v in KNOWN.items() if isinstance(v, str)}, KNOWN_ON
    ENDS = ("break_statement", "return_statement", "continue_statement", "goto_statement", "exit_statement")

    def __init__(self, reading, pages):
        super().__init__(reading)
        self.pages = pages  # where the marker statements start -> the page text
        self.writing = False  # the words being made are for a place that is written to
        self.depth = 0  # how many functions the current code is inside of

    # ---- Values ----
    plain = Common.plain
    say_integer = say_float = say_primitive_type = say_named_type = plain
    say_variable_name = lambda self, n: THIS if self.text(n) == "$this" else self.text(n)
    say_boolean = lambda self, n: P("true") if self.text(n).lower() == "true" else P("false")
    say_null = lambda self, n: P("nothing (null)")

    def say_name(self, n):
        text = self.text(n).lstrip("\\")
        if text.lower() in ("true", "false", "null"):
            return P(text.lower()) if text.lower() != "null" else P("nothing (null)")
        if text in CONSTANTS:
            return P(CONSTANTS[text])
        if text.lower() in ("exit", "die"):
            return Act("stop the program")
        return text

    say_qualified_name = say_relative_name = say_name

    def fixed(self, n):
        """"true", "false" or "null" when that is what stands here, also as \\FALSE."""
        text = self.text(self.bare_node(n)).lstrip("\\").lower()
        return text if text in ("true", "false", "null") else None

    def say_relative_scope(self, n):
        return P(SCOPES[self.text(n).lower()][0])

    def say_dynamic_variable_name(self, n):
        inner = self.kids(n)[0]
        return P("the variable named by {0}", self.side(inner))

    def segments(self, n):
        """The pieces of a text with values in it: plain words as str, values as nodes."""
        body = self.first(n, "heredoc_body") if n.type == "heredoc" else n
        if body is None:
            return []
        out, start, end = [], None, None
        for c in [*self.kids(body), None]:
            if c is not None and c.type in ("string_content", "escape_sequence"):
                start, end = c.start_byte if start is None else start, c.end_byte
                continue
            if start is not None:
                out.append(self.r.data[start:end].decode("utf-8", "replace"))
                start = None
            if c is not None:
                out.append(c)
        return out

    def words_of(self, n):
        """Each part of a text, put into words."""
        parts = self.segments(n)
        if n.type == "heredoc":
            parts = [re.sub(r"\s*\n\s*", "\n", p) if isinstance(p, str) else p for p in parts]
            if parts and isinstance(parts[0], str):
                parts[0] = parts[0].lstrip()
            if parts and isinstance(parts[-1], str):
                parts[-1] = parts[-1].rstrip()
        return [q(p) if isinstance(p, str) else self.in_text(p) for p in parts if p != ""]

    def in_text(self, n):
        """A value written inside a text. There "$a[key]" means the entry with the word key, and "${a}" means $a."""
        if n.type == "dynamic_variable_name" and self.kids(n)[0].type == "name":
            return "$" + self.text(self.kids(n)[0])
        if n.type == "subscript_expression" and self.kids(n)[-1].type == "name":
            return item(q(self.text(self.kids(n)[-1])), self.side(self.kids(n)[0]))
        return self.side(n)

    def say_encapsed_string(self, n):
        parts = self.words_of(n)
        if len(parts) == 1 and any(c.type not in ("string_content", "escape_sequence") for c in self.kids(n)):
            return P("{0} as text", parts[0])
        return self.joined([*map(closed, parts[:-1]), *parts[-1:]])

    say_heredoc = say_encapsed_string

    def say_string(self, n):
        text = self.text(n)
        return q(text[text.index(text[-1]) + 1:-1])

    def say_nowdoc(self, n):
        body = self.first(n, "nowdoc_body")
        return q("\n".join(l.strip() for l in self.text(body).strip().split("\n")) if body else "")

    def say_shell_command_expression(self, n):
        return P("what the system command {0} gives back", code(self.text(n)[1:-1]))

    def dotted(self, n):
        """The parts of a . b . "c $d", from left to right."""
        parts, stack = [], [n]
        while stack:
            x = stack.pop()
            if x.type == "binary_expression" and self.text(self.part(x, "operator")) == ".":
                stack += [self.part(x, "right"), self.part(x, "left")]
            else:
                parts.append(x)
        return parts

    def part_words(self, n):
        if n.type in ("encapsed_string", "heredoc"):
            return self.words_of(n)
        text = self.say(n)
        if is_test(text):
            return [P("({0})", P("whether {0}", bare(text)))]
        return [P("({0})", text) if self.bare_node(n).type in self.COMPOUND else text]

    def side(self, n):
        text = self.say(n)
        inner = n
        while inner.type == "parenthesized_expression" and self.kids(inner):
            inner = self.kids(inner)[0]
        return P("({0})", text) if inner is not n and inner.type in self.COMPOUND else text

    def bare_node(self, n):
        while n.type == "parenthesized_expression" and self.kids(n):
            n = self.kids(n)[0]
        return n

    def operator(self, n):
        op = self.text(self.part(n, "operator")) if n.type == "binary_expression" else ""
        return self.SIGNS.get(op.upper() if op.isalpha() and op.lower() != "instanceof" else op, op)

    def say_binary_expression(self, n):
        a, b, op = self.part(n, "left"), self.part(n, "right"), self.operator(n)
        if op == ".":
            parts = [w for p in self.dotted(n) for w in self.part_words(p)]
            return self.joined([*map(closed, parts[:-1]), *parts[-1:]])
        if op in ("and", "or"):
            return binary(op, self.test(a, True), self.test(b, True))
        if op == "xor":
            return P("either {0} or {1}, but not both", closed(self.test(a, True)), self.test(b, True))
        if op == "<=>":
            return P("how {0} compares with {1} (-1, 0 or 1)", closed(self.operand(a)), self.operand(b))
        if op == "kind":
            return binary(op, self.operand(a), self.side(b))
        if op in ("==", "!=", "<>"):
            words = "{0} equals {1}, after converting if needed"
            return P(words if op == "==" else NOT[words], closed(self.operand(a)), self.operand(b))
        if op == "**" and a.type == "unary_op_expression" and self.text(a.children[0]) in ("-", "+", "~"):
            # -$a ** 2 is -($a ** 2); the parser gives the "-" to the $a.
            return unary(self.text(a.children[0]), P("({0})", binary(op, self.operand(self.kids(a)[-1]), self.operand(b))))
        op = {"===": "==", "!==": "!="}.get(op, op)
        return binary(op, self.operand(a), self.operand(b))

    def operand(self, n):
        """A part of a sum or comparison. (int) binds tighter than what it stands in, and a yes or no is "whether …"."""
        if n.type == "cast_expression":
            return P("({0})", self.say(n))
        text = self.side(n)
        if self.bare_node(n).type == "binary_expression" and self.operator(self.bare_node(n)) in ("and", "or", "xor") or is_test(text):
            return P("({0})", P("whether {0}", bare(text)))
        return text

    def say_unary_op_expression(self, n):
        op, value = self.text(n.children[0]), self.kids(n)[-1]
        if op != "!":
            inner = self.side(value)
            # "with every bit flipped" stands after the value, so brackets show what it is about.
            if op == "~" and isinstance(inner, Phrase) and inner.key not in ("({0})", "this object", "{1} of {0}"):
                inner = P("({0})", inner)
            return unary(op, inner)
        test = self.test(value)
        if value.type == "parenthesized_expression" and self.operator(self.bare_node(value)) in ("==", "===", "!=", "!==", "<>"):
            return P("not ({0})", test)  # "!($a !== $b)" keeps both of its signs
        if isinstance(test, Phrase) and test.key in NOT:
            return P(NOT[test.key], *test.parts)
        return unary("not", test)

    def test(self, n, within=False):
        """A value used as a test: whatever is not already a yes or no gets "is set"."""
        if n.type == "parenthesized_expression":
            inner = self.kids(n)[0]
            text = self.test(inner)
            return P("({0})", text) if within and inner.type in self.COMPOUND else text
        if n.type == "cast_expression" and self.text(self.part(n, "type")).lower() in ("bool", "boolean"):
            return self.test(self.part(n, "value"), within)
        if n.type == "binary_expression" and self.operator(n) != "??":
            text = self.say(n)
            if self.operator(n) in ("+", "-", "*", "/", "%", "**", "&", "|", "^", "<<", ">>"):
                return P("{0} is not equal to {1}", text, "0")
            return P("{0} is set", P("({0})", text)) if self.operator(n) == "." else text
        text = self.say(n)
        if n.type in ("boolean", "unary_op_expression") and self.text(n)[:1] != "-" or self.fixed(n) or is_test(text):
            return text
        if isinstance(text, Phrase) and text.key in ("the number of items in {0}", "the number of characters in {0}"):
            return P("{0} is not equal to {1}", text, "0")
        name = self.called(n)[1] if n.type in self.CALLS else n
        yes = re.match(r"_*(?:is|has|can|should|was|are)(?:[A-Z_]|[a-z]+$)", re.split(r"\W", self.text(name))[-1])
        return P("{0} is true" if yes else "{0} is set", text)

    def value(self, n):
        inner = self.bare_node(n)
        if inner.type == "binary_expression" and self.operator(inner) in ("and", "or", "xor"):
            return P("whether {0}", self.test(inner))
        text = self.say(n)
        return P("whether {0}", text) if is_test(text) else text

    def say_conditional_expression(self, n):
        test, a, b = self.part(n, "condition"), self.part(n, "body"), self.part(n, "alternative")
        if a is None:
            first = self.side(test)
            return P("{0} or, if that is empty or false, {1}", closed(P("whether {0}", first) if is_test(first) else first), self.value(b))
        one = lambda x: P("({0})", self.value(x)) if self.bare_node(x).type == "conditional_expression" else self.value(x)
        return P("{0} if {1}, otherwise {2}", closed(one(a)), self.test(test, True), one(b))

    def say_cast_expression(self, n):
        kind, value = self.text(self.part(n, "type")).lower(), self.operand(self.part(n, "value"))
        if kind in ("string", "binary"):
            return P("{0} as text", closed(value))
        return self.cast(value, P(CASTS[kind])) if kind in CASTS else self.r.unknown(n)

    def say_clone_expression(self, n):
        return P("a copy of {0}", self.side(self.kids(n)[0]))

    def say_error_suppression_expression(self, n):
        return P("{0}, hiding any warnings", closed(self.side(self.kids(n)[0])))

    def say_reference_assignment_expression(self, n):
        return P("{0} (now set to {1})", self.say(self.part(n, "left")), P("{0} itself, not a copy", self.side(self.part(n, "right"))))

    def say_assignment_expression(self, n):
        left = self.part(n, "left")
        if left.type == "list_literal" or left.type == "subscript_expression" and len(self.kids(left)) < 2:
            return self.r.unknown(n)
        return super().say_assignment_expression(n)

    def say_augmented_assignment_expression(self, n):
        op = self.text(self.part(n, "operator"))[:-1]
        left, right = self.part(n, "left"), self.part(n, "right")
        if op == ".":
            value = P("{0} followed by {1}", closed(self.say(left)), self.value(right))
        elif op in ("??", "+", "-", "*", "/", "%", "**", "&", "|", "^", "<<", ">>"):
            value = binary(op, self.say(left), self.operand(right))
        else:
            return self.r.unknown(n)
        return P("{0} (now set to {1})", self.say(left), value)

    def say_print_intrinsic(self, n):
        return Act("write out {0}", self.value(self.kids(n)[0]))

    def included(self, n, done):
        inner = self.bare_node(self.kids(n)[0])
        beside = inner.type == "binary_expression" and self.text(self.part(inner, "left")) == "__DIR__" and self.text(self.part(inner, "operator")) == "." \
            and self.part(inner, "right").type in ("string", "encapsed_string")
        if done and beside:
            text = P("Run the code in the file {0}, found from the folder this file is in", self.say(self.part(inner, "right")))
        else:
            text = P("Run the code in {0}" if done else "what the code in {0} gives back", self.side(inner))
        if "once" in n.type:
            text = P("{0}, unless it has already run", text)
        if n.type.startswith("include"):
            text = P("{0}, going on if it is missing", text)
        return text

    def say_include_expression(self, n):
        return self.included(n, False)

    say_include_once_expression = say_require_expression = say_require_once_expression = say_include_expression

    def say_member_access_expression(self, n):
        on, name = self.side(self.part(n, "object")), self.part(n, "name")
        if name.type == "name":
            return member(self.text(name), on)
        if name.type == "variable_name":
            return member(self.text(name), on)
        return P("the property of {1} named by {0}", self.side(name), on)

    def say_nullsafe_member_access_expression(self, n):
        return P("{0}, if available", self.say_member_access_expression(n))

    def scoped(self, n):
        """A::B, A::$b: (the class, the name)."""
        scope, name = self.part(n, "scope"), self.part(n, "name")
        if scope is None:
            scope, name = self.kids(n)[0], self.kids(n)[-1]
        if self.text(scope).lower() in SCOPES:
            return P(SCOPES[self.text(scope).lower()][0]), name
        return self.say(scope), name

    def say_scoped_property_access_expression(self, n):
        on, name = self.scoped(n)
        return P("{1} of {0}", on, self.say(name))

    def say_class_constant_access_expression(self, n):
        on, name = self.scoped(n)
        if self.text(name) == "class":
            scope = self.kids(n)[0]
            if self.text(scope).lower() in SCOPES:
                return P(SCOPES[self.text(scope).lower()][1])
            return P("the type of {0}", on) if scope.type == "variable_name" else P("the type {0}", on)
        return P("{1} of {0}", on, self.text(name) if name.type == "name" else P("the constant named by {0}", self.side(name)))

    def say_subscript_expression(self, n):
        kids = self.kids(n)
        if len(kids) < 2:
            return P("a new entry at the end of {0}", self.say(kids[0])) if self.writing else self.r.unknown(n)
        return item(self.value(kids[1]), self.side(kids[0]), kids[1].type == "integer")

    def say_array_creation_expression(self, n):
        entries = self.kids(n)
        if any(e.type != "array_element_initializer" for e in entries):
            return self.r.unknown(n)
        keyed = any("=>" in [c.type for c in e.children] for e in entries)
        plain = [self.kids(e)[0] if len(self.kids(e)) == 1 and e.children[0].type != "&" else e for e in entries]
        return self.group(n, "group" if keyed else "list", plain, self.entry)

    def entry(self, n):
        if n.type != "array_element_initializer":
            return self.value(n)
        kids = self.kids(n)
        if len(kids) == 2:
            return set_to(self.say(kids[0]), self.value(kids[1]))
        return self.value(kids[0])

    say_array_element_initializer = entry

    def say_by_ref(self, n):
        return P("{0} itself, not a copy", self.say(self.kids(n)[0]))

    def say_variadic_unpacking(self, n):
        return P("everything in {0}", self.say(self.kids(n)[0]))

    def say_argument(self, n):
        name, value = self.part(n, "name"), self.kids(n)[-1]
        text = self.value(value)
        if any(c.type == "reference_modifier" for c in n.children):
            return self.r.unknown(n)
        return set_to(self.text(name), text) if name else text

    def say_match_expression(self, n):
        body = self.part(n, "body")
        self.r.apart(body, lambda steps: self.arms(body, steps))
        return P("the outcome of the case chosen below using {0}", self.say(self.bare_node(self.part(n, "condition"))))

    def arms(self, body, steps):
        with steps.inside():
            for arm in self.kids(body):
                out = self.part(arm, "return_expression")
                if arm.type == "match_default_expression":
                    label = P("If no case matches")
                else:
                    label = P("Case {0}", self.either(self.value(v) for v in self.kids(self.part(arm, "conditional_expressions"))))
                steps.add("Case", label, arm, out)
                with steps.inside(label):
                    if out.type == "throw_expression":
                        steps.add("Exit", self.raises(self.say(self.kids(out)[0]), steps), out)
                    else:
                        steps.add("Return", P("The outcome of this case is {0}", self.value(out)), out)

    def say_throw_expression(self, n):
        return P("an error is raised: {0}", self.say(self.kids(n)[0]))

    def say_yield_expression(self, n):
        if not self.kids(n):
            return P("what comes back after pausing")
        return P("what comes back after handing out {0}", self.handed(n))

    def handed(self, n):
        kid = self.kids(n)[0]
        if kid.type != "array_element_initializer":
            return self.value(kid)
        parts = self.kids(kid)
        return P("{0} under the key {1}", closed(self.value(parts[1])), self.say(parts[0])) if len(parts) == 2 else self.value(parts[0])

    def say_anonymous_function(self, n):
        body = self.part(n, "body")
        text = self.small(n, self.params(self.part(n, "parameters")), body)
        uses = self.first(n, "anonymous_function_use_clause")
        if uses is None:
            return text
        names = [P("{0}, lent to be changed", self.text(self.kids(u)[0])) if u.type == "by_ref" else self.text(u) for u in self.kids(uses)]
        return P("{0}, using {1}", closed(text), listed(names))

    def say_arrow_function(self, n):
        return self.small(n, self.params(self.part(n, "parameters")), self.part(n, "body"))

    # ---- Calls ----
    def called(self, n):
        args = self.kids(self.part(n, "arguments"))
        if n.type == "function_call_expression":
            return None, self.part(n, "function"), args
        return self.part(n, "object", "scope"), self.part(n, "name"), args

    def word(self, name):
        return self.text(name).lstrip("\\") if name.type in ("name", "qualified_name", "relative_name", "variable_name") else closed(self.side(name))

    def unusual(self, a):
        return a.type != "argument" or a.child_by_field_name("name") is not None or self.kids(a)[-1].type == "variadic_unpacking"

    def known(self, on, dotted, name, args, effect):
        """Some functions take their values in another order than the sentence says them."""
        if on is None and name.lstrip("\\").lower() == "is_null" and len(args) == 1:
            return P("{0} equals {1}", closed(self.values(args)[0]), P("nothing (null)"))
        if on is None:
            name = name.lstrip("\\").lower()  # "\strlen" is strlen; PHP does not mind capitals in its names
            dotted = name
            entry = KNOWN.get((name, len(args)))
            if name in ("substr", "array_slice") and any(self.text(a).startswith("-") for a in args[1:]):
                return None  # a number below zero counts from the end: these sentences would say it wrongly
            if isinstance(entry, tuple):
                words, order = entry
                if words[0].isupper() and not effect:
                    return None
                if order is None:  # substr with a length
                    a, b, c = self.values(args)
                    return P(words, P("the part of {0} from position {1} on", closed(a), b), c)
                said = self.values(args)  # once: a function written in a value gets its rows once
                values = fitted(words, [said[i] for i in order])
                return Act(words[0].lower() + words[1:], *values) if words[0].isupper() else P(words, *values)
            if name == "in_array" and len(args) == 3 and self.text(args[2]).lower() == "true":
                a, b = self.values(args[:2])
                return P("{0} contains exactly {1}", closed(b), a)
            if name in ("sprintf", "printf") and args:
                values = self.values(args)
                text = P("{0} filled in with {1}", closed(values[0]), listed(values[1:])) if values[1:] else values[0]
                if name == "sprintf":
                    return text
                return Act("write out {0}", text) if effect else None
        return super().known(on, dotted, name, args, effect)

    def call(self, n, effect=False):
        at, unsure = n, False
        while at is not None and at.type in self.CALLS:
            unsure |= at.type == "nullsafe_member_call_expression"
            at = self.part(at, "object")
        if not unsure:
            return super().call(n, effect)
        text = self.once(super().call(n, False))
        return P("{0}, if available", as_step(text) if effect else text)

    def once(self, text):
        """"if available" is said one time, at the end."""
        if not isinstance(text, Phrase):
            return text
        if text.key == "{0}, if available":
            return self.once(text.parts[0])
        return type(text)(text.key, *map(self.once, text.parts))

    def say_call(self, n, effect=False):
        given = self.part(n, "arguments")
        if any(c.type == "variadic_placeholder" for c in self.kids(given)):
            return P("the function {0}", self.text(n)[: given.start_byte - n.start_byte].lstrip("\\"))
        if n.type == "function_call_expression":
            name = self.text(self.part(n, "function")).lstrip("\\").lower()
            args = self.kids(given)
            if name == "isset" and args:
                return listed([P("{0} has a value", self.say_argument(a)) for a in args])
            if name == "empty" and len(args) == 1:
                return P("{0} is missing or empty", closed(self.say_argument(args[0])))
            if name in ("exit", "die"):
                return self.stop(args[0] if args else None)
            if name == "define" and len(args) >= 2:
                return Act("the fixed value {0} is {1}", self.defined(args[0]), self.value(args[1]))
            if name == "defined" and len(args) == 1:
                return P("{0} exists", P("the fixed value {0}", self.defined(args[0])))
        if n.type == "scoped_call_expression" and self.text(self.part(n, "scope")).lower() == "parent" and self.text(self.part(n, "name")).lower() == "__construct":
            values = self.values(self.kids(given))
            if effect:
                words = P("Start with the setup of the class this one is based on")
                return Act("{0}, using {1}", words, listed(values)) if values else Act("start with the setup of the class this one is based on")
            return P("the setup of the class this one is based on, using {0}", listed(values)) if values else P("the setup of the class this one is based on")
        return self.call(n, effect)

    say_function_call_expression = say_member_call_expression = say_nullsafe_member_call_expression = say_scoped_call_expression = say_call

    def defined(self, a):
        value = self.kids(a)[-1]
        return self.text(value)[1:-1] if value.type == "string" else self.say(value)

    def stop(self, value):
        """exit and die: a number is the code the program ends with, a text is written out first."""
        if value is None:
            return Act("stop the program")
        kind = self.kids(value)[-1] if value.type == "argument" else value
        words = "stop the program with the code {0}" if kind.type == "integer" else "stop the program with the message {0}" if kind.type in self.TEXTS else "stop the program, giving {0}"
        return Act(words, self.value(value))

    def say_object_creation_expression(self, n):
        inner = self.first(n, "anonymous_class")
        args = self.first(inner if inner is not None else n, "arguments")
        values = self.values(self.kids(args)) if args else []
        if inner is not None:
            body, bases = self.part(inner, "body"), self.based_on(inner)
            made = P("a new object of a class without a name")
            if bases:
                made = P("{0}, based on {1}", made, listed(bases))
            if values:
                made = P("{0}, using {1}", made, listed(values))
            self.r.apart(body, lambda steps: self.nameless(body, bases, steps))
            return P("{0} with functions of its own, shown below", made)
        kind = self.kids(n)[0]
        word = self.text(kind).lstrip("\\")
        if word.lower() in ("self", "static", "parent"):
            made = P({"self": "a new object of this class", "static": "a new object of the class this is called on",
                      "parent": "a new object of the class this one is based on"}[word.lower()])
            return P("{0}, using {1}", made, listed(values)) if values else made
        if kind.type in ("name", "qualified_name", "relative_name"):
            return new(word, values)
        return new(P("object of the class named by {0}", self.side(kind)), values)

    def nameless(self, body, bases, steps):
        with steps.inside(), self.inside_class("class", self.owner, bases):
            self.block_of(body, steps)

    # ---- Statements ----
    def done(self, e):
        if e.type == "parenthesized_expression" and self.kids(e):
            return self.done(self.kids(e)[0])
        if e.type == "assignment_expression":
            return self.change(e)
        if e.type == "augmented_assignment_expression":
            return self.augmented(e)
        if e.type == "reference_assignment_expression":
            return self.store(self.part(e, "left"), P("{0} itself, not a copy", self.side(self.part(e, "right"))))
        if e.type == "update_expression":
            return capital(self.step_of_change(e)[0])
        if e.type == "function_call_expression":
            name, args = self.text(self.part(e, "function")).lstrip("\\"), self.kids(self.part(e, "arguments"))
            if name in ("array_pop", "array_shift") and len(args) == 1 and not self.unusual(args[0]):
                return P("Take the last item out of {0}" if name == "array_pop" else "Take the first item out of {0}", self.value(args[0]))
        if e.type in self.CALLS:
            text = self.say_call(e, True)
            if isinstance(text, Act):
                return text if text.key.startswith("{") else capital(text)
            if isinstance(text, Phrase) and text.key == "{0}, if available":
                return text if text.parts[0].key[:1].isupper() else as_step(text)
            return self.worked(self.chained(text))
        if e.type == "error_suppression_expression":
            return P("{0}, hiding any warnings", self.done(self.kids(e)[0]))
        if e.type.startswith(("include", "require")):
            return self.included(e, True)
        if e.type == "binary_expression" and self.operator(e) in ("or", "and"):
            left, right = self.part(e, "left"), self.part(e, "right")
            words = "Unless {0}: {1}" if self.operator(e) == "or" else "If {0}: {1}"
            if left.type == "assignment_expression":
                return sentences(self.done(left), P(words, self.test(self.part(left, "left")), inside(self.done(right))))
            return P(words, self.test(left), inside(self.done(right)))
        return self.worked(self.say(e))

    def worked(self, text):
        return as_step(P("whether {0}", text) if is_test(text) else text)

    def target(self, n):
        """The words for a place that is written to."""
        kept, self.writing = self.writing, True
        try:
            return self.say(n)
        finally:
            self.writing = kept

    def appends(self, n):
        return n.type == "subscript_expression" and len(self.kids(n)) < 2

    def store(self, left, value):
        """Set a place to a value that is already in words. "$a[] = x" puts x at the end of $a."""
        if self.appends(left):
            return P("Add {1} to the end of {0}", self.target(self.kids(left)[0]), value)
        if left.type == "list_literal":
            one = self.one_by_key(left)
            if one:
                return P("Set {0} to {1}", self.target(one[1]), item(self.say(one[0]), value, one[0].type == "integer"))
            return P("Set {0} to the parts of {1}", self.parts(left), value)
        return P("Set {0} to {1}", self.target(left), value)

    def one_by_key(self, n):
        """(key, target) when ['k' => $a] = … takes a single named entry."""
        kids = [c for c in n.children if c.is_named and "comment" not in c.type]
        if len(kids) == 2 and any(c.type == "=>" for c in n.children) and kids[1].type not in ("list_literal", "by_ref") and not self.appends(kids[1]):
            return kids
        return None

    def parts(self, n):
        """The names in [$a, , 'k' => $b] = …, with what each one takes."""
        out, key, skipped, seen = [], None, True, False
        for c in n.children:
            if c.type in (",", "]", ")"):
                if skipped and c.type == ",":
                    out.append(P("one left out"))
                key, skipped, seen = None, True, False
            elif c.type == "=>":
                key = out.pop()
            elif c.is_named and "comment" not in c.type:
                text = self.parts(c) if c.type == "list_literal" else self.say(c)
                text = P("({0})", text) if c.type == "list_literal" else text
                out.append(P("{0} (from {1})", text, key) if key is not None else text)
                skipped = False
        return listed(out)

    def change(self, e):
        left, right = self.part(e, "left"), self.part(e, "right")
        lefts = [left]
        while right.type == "assignment_expression":
            lefts.append(self.part(right, "left"))
            right = self.part(right, "right")
        if len(lefts) > 1 and not any(self.appends(x) or x.type == "list_literal" for x in lefts):
            kept, self.writing = self.writing, True
            text = super().change(e)
            self.writing = kept
            return text
        value = self.value(right)
        steps = [self.store(x, value if not i else P("the same value")) for i, x in enumerate(reversed(lefts))]
        return steps[0] if len(steps) == 1 else sentences(*steps)

    def augmented(self, e):
        op = self.text(self.part(e, "operator"))[:-1]
        left, right = self.part(e, "left"), self.part(e, "right")
        if self.appends(left):
            return as_step(self.r.unknown(e))
        target, value = self.target(left), self.value(right)
        if op == ".":
            return P("Add {1} to the end of {0}", target, value)
        if op in ("+", "-", "*", "/", "??"):
            return P({"+": "Add {1} to {0}", "-": "Subtract {1} from {0}", "*": "Multiply {0} by {1}", "/": "Divide {0} by {1}",
                      "??": "If {0} is missing, set it to {1}"}[op], target, self.operand(right))
        if op in ("%", "**", "&", "|", "^", "<<", ">>"):
            return P("Set {0} to {1}", target, binary(op, target, self.operand(right)))
        return as_step(self.r.unknown(e))

    def step_expression_statement(self, n, steps):
        if n.start_byte in self.pages:
            text = self.pages[n.start_byte]
            if self.r.span(n)[0] == 1 and text.startswith("#!"):
                return steps.add("Prepare", P("Tells the system which program runs this file"), n)
            return steps.add("Action", P("Write this part of the page: {0}", code(text)), n)
        kids = self.kids(n)
        if not kids:
            return
        e = kids[0]
        if e.type == "throw_expression":
            return steps.add("Exit", self.raises(self.say(self.kids(e)[0]), steps), n)
        if e.type == "yield_expression":
            if not self.kids(e):
                return steps.add("Return", P("Pause here"), n)
            words = "Hand out everything in {0}" if self.text(e)[5:].lstrip().startswith("from") else "Hand out {0}"
            return steps.add("Return", P(words, self.handed(e)), n)
        if e.type == "variable_name":
            return steps.add("Prepare", P("Do nothing here"), n)
        text = self.done(e)
        leaves = isinstance(text, Phrase) and text.key.startswith("Stop the program")
        steps.add("Exit" if leaves else "Action", text, n)

    def step_echo_statement(self, n, steps):
        kid = self.kids(n)[0]
        values, stack = [], [kid]
        while stack:
            x = stack.pop()
            if x.type == "sequence_expression":
                stack += reversed(self.kids(x))
            else:
                values.append(x)
        steps.add("Action", P("Write out {0}", listed(self.value(v) for v in values)), n)

    def step_exit_statement(self, n, steps):
        kids = self.kids(n)
        steps.add("Exit", capital(self.stop(kids[0] if kids else None)), n)

    def step_return_statement(self, n, steps):
        values = self.kids(n)
        if values:
            return steps.add("Return", P("Return {0}", self.value(values[0])), n)
        steps.add("Return", P("Leave this function") if self.depth else P("Stop running this file here"), n)

    def step_unset_statement(self, n, steps):
        steps.add("Action", P("Remove {0}", listed(self.say(c) for c in self.kids(n))), n)

    def step_global_declaration(self, n, steps):
        steps.add("Prepare", P("Use the shared {0} from outside this function", listed(self.say(c) for c in self.kids(n))), n)

    def step_function_static_declaration(self, n, steps):
        for d in self.kids(n):
            name, value = self.text(self.part(d, "name")), self.part(d, "value")
            steps.add("Prepare", P("Once only, and kept between calls: {0}", set_to(name, self.value(value)) if value else name), n)

    def step_const_declaration(self, n, steps):
        self.labels(n, steps)
        items = [c for c in self.kids(n) if c.type == "const_element"]
        for c in items:
            name, value = self.kids(c)[0], self.kids(c)[-1]
            text = with_marks(P("The fixed value {0} is {1}", self.text(name), self.value(value)), [self.text(k) for k in n.children if k.type == "visibility_modifier"])
            steps.add("Prepare", text, c if len(items) > 1 else n)

    def step_php_tag(self, n, steps):
        pass  # it only says that code begins here

    def step_empty_statement(self, n, steps):
        self.r.cover(*self.r.span(n))

    def body(self, label, body, steps, kind=None):
        if body.type == "colon_block":  # the line with the ":" belongs to the words above
            line = self.r.span(body)[0]
            self.r.cover(line, line)
        super().body(label, body, steps, kind)

    def step_if_statement(self, n, steps):
        label = P("If {0}", self.test(self.bare_node(self.part(n, "condition"))))
        body = self.part(n, "body")
        steps.add("Check", label, n, body)
        self.body(label, body, steps)
        rest = list(n.children_by_field_name("alternative"))
        while rest:
            at = rest.pop(0)
            body = self.part(at, "body")
            if at.type == "else_clause" and body.type != "if_statement":
                label = P("Otherwise")
                steps.add("Else", label, at, body)
            else:
                if at.type == "else_clause":  # "else if"
                    rest = list(body.children_by_field_name("alternative")) + rest
                    body, condition = self.part(body, "body"), self.part(body, "condition")
                else:
                    condition = self.part(at, "condition")
                label = P("Otherwise, if {0}", self.test(self.bare_node(condition)))
                steps.add("Else", label, at, body, test=True)
            self.body(label, body, steps)

    def step_while_statement(self, n, steps):
        test, body = self.bare_node(self.part(n, "condition")), self.part(n, "body")
        label = P("Repeat forever") if self.fixed(test) == "true" or self.text(test) == "1" else P("Repeat while {0}", self.test(test))
        steps.add("Loop", label, n, body)
        self.body(label, body, steps, "loop")

    def step_do_statement(self, n, steps):
        body, test = self.part(n, "body"), self.bare_node(self.part(n, "condition"))
        label = P("Do the following, then repeat while {0}", self.test(test))
        steps.add("Loop", label, n, body)
        self.r.cover(self.r.span(body)[1], self.r.span(test)[1])
        self.body(label, body, steps, "loop")

    def each_of(self, n):
        if n is None:
            return []
        return [x for c in self.kids(n) for x in self.each_of(c)] if n.type == "sequence_expression" else [n]

    def step_for_statement(self, n, steps):
        start, after = self.each_of(self.part(n, "initialize")), self.each_of(self.part(n, "update"))
        first = [set_to(self.say(self.part(c, "left")), self.value(self.part(c, "right"))) if c.type == "assignment_expression" else self.say(c) for c in start]
        tests = self.each_of(self.part(n, "condition"))
        parts = [P("Start with {0}", listed(first)) if first else None, P("Repeat while {0}", self.test(tests[-1])) if tests else P("Repeat forever"),
                 P("After each round, {0}", listed(self.after_round(after))) if after else None]
        label = sentences(*parts)
        bodies = n.children_by_field_name("body")
        steps.add("Loop", label, n, bodies[0] if bodies else None)
        for body in bodies:
            self.body(label, body, steps, "loop")

    def step_foreach_statement(self, n, steps):
        body = self.part(n, "body")
        kids = [c for c in self.kids(n) if body is None or c.start_byte < body.start_byte]
        over, target = self.side(kids[0]), kids[1]
        name = lambda x: self.parts(x) if x.type == "list_literal" else self.say(x)
        if target.type == "pair":
            key, value = self.kids(target)
            value = P("the parts {0}", name(value)) if value.type == "list_literal" else self.say(value)
            label = P("For each key {0} and its value {1} in {2}", self.say(key), value, over)
        elif target.type == "list_literal":
            label = P("For each {0} in {1}", P("the parts {0}", name(target)), over)
        else:
            label = P("For each {0} in {1}", self.say(target), over)
        steps.add("Loop", label, n, body)
        if body is not None:
            self.body(label, body, steps, "loop")

    def step_break_statement(self, n, steps):
        self.jump(n, steps, "Leave this case" if self.places[-1:] == ["choice"] else "Leave the loop", "Leave {0} levels of loops and choices at once")

    def step_continue_statement(self, n, steps):
        self.jump(n, steps, "Leave this case" if self.places[-1:] == ["choice"] else "Skip to the next loop round", "Skip to the next round, {0} levels of loops and choices out")

    def jump(self, n, steps, one, more):
        levels = self.kids(n)
        if levels and self.text(levels[0]) != "1":
            return steps.add("Exit", P(more, self.text(levels[0])), n)
        steps.add("Exit", P(one), n)

    def step_switch_statement(self, n, steps):
        body = self.part(n, "body")
        self.choice(n, self.value(self.bare_node(self.part(n, "condition"))), body, steps)
        waiting, cases = [], [c for c in self.kids(body) if c.type in ("case_statement", "default_statement")]
        for other in self.kids(body):
            if other not in cases:
                self.step(other, steps)
        with steps.inside():
            for i, c in enumerate(cases):
                value = self.part(c, "value")
                waiting.append((c, self.value(value) if value else None))
                rest = [k for k in self.kids(c) if k != value]
                if not rest and i + 1 < len(cases):
                    continue
                values = [v for _, v in waiting if v is not None]
                if len(values) < len(waiting):
                    label = P("Case {0}, or if no case matches", self.either(values)) if values else P("If no case matches")
                else:
                    label = P("Case {0}", self.either(values))
                for empty, _ in waiting[:-1]:
                    self.r.cover(*self.r.span(empty))
                waiting = []
                steps.add("Case", label, c, rest[0] if rest else None)
                with steps.inside(label), self.place("choice"):
                    for s in rest:
                        self.step(s, steps)
                    if rest and i + 1 < len(cases) and not self.ends(rest[-1]):
                        steps.add("Exit", P("Go on into the next case"), (self.r.span(rest[-1])[1],) * 2)

    def ends(self, s):
        """Whether nothing can run on past this statement."""
        while s.type in self.BLOCKS and self.kids(s):
            s = self.kids(s)[-1]
        if s.type == "expression_statement" and self.kids(s):
            e = self.kids(s)[0]
            return e.type == "throw_expression" or self.text(e).split("(")[0].strip().lower() in ("exit", "die")
        if s.type == "if_statement":
            others = s.children_by_field_name("alternative")
            return any(a.type == "else_clause" for a in others) and all(self.ends(self.part(x, "body")) for x in [s, *others])
        return s.type in self.ENDS

    def step_try_statement(self, n, steps):
        handlers = [c for c in self.kids(n) if c.type == "catch_clause"]
        self.guarded(n, self.part(n, "body"), steps, handled=bool(handlers))
        for c in handlers:
            kinds = self.either(self.text(t).lstrip("\\") for t in self.kids(self.part(c, "type")))
            name = self.part(c, "name")
            self.caught(c, self.part(c, "body"), steps, kinds, self.text(name) if name else None)
        if last := self.first(n, "finally_clause"):
            self.finish(last, self.part(last, "body"), steps)

    def step_goto_statement(self, n, steps):
        steps.add("Exit", P("Continue at the part called {0}", self.text(self.kids(n)[0])), n)

    def step_named_label_statement(self, n, steps):
        steps.add("Prepare", P("The part below is called {0}", self.text(self.kids(n)[0])), n)

    def step_declare_statement(self, n, steps):
        rest = [c for c in self.kids(n) if c.type != "declare_directive"]
        for d in self.kids(n):
            if d.type != "declare_directive":
                continue
            name, value = self.text(d).split("=")[0].strip(), self.text(d).split("=", 1)[1].strip()
            steps.add("Prepare", P("Switch on the setting {0}", name) if value == "1" else P("Set the setting {0} to {1}", name, value), n, rest[0] if rest else None)
        for c in rest:
            self.block(c, steps)

    # ---- Files and names ----
    def step_namespace_definition(self, n, steps):
        name, body = self.part(n, "name"), self.part(n, "body")
        text = P("The code below belongs to {0}", self.text(name)) if name else P("The code below belongs to no namespace")
        steps.add("Prepare", text, n, body)
        if body:
            self.body(None, body, steps)

    def step_namespace_use_declaration(self, n, steps):
        group = self.part(n, "body")
        head = self.first(n, "namespace_name")
        clauses = self.kids(group) if group else [c for c in self.kids(n) if c.type == "namespace_use_clause"]
        whole = self.part(n, "type")
        for c in clauses:
            alias = self.part(c, "alias")
            target = next(k for k in self.kids(c) if k != alias and k.type in ("name", "qualified_name", "namespace_name"))
            full = self.text(target).lstrip("\\")
            if group and head:
                full = f"{self.text(head).lstrip(chr(92))}\\{full}"
            source, _, last = full.rpartition("\\")
            kind = self.text(self.part(c, "type") or whole)
            self.imports[self.text(alias) if alias else last] = full
            if alias:
                self.real[self.text(alias)] = last
            what = P("the function {0}", last) if kind == "function" else P("the fixed value {0}", last) if kind == "const" else last
            text = P("Use {0} from {1}", what, source) if source else P("Use {0}", what)
            if alias:
                text = P("{0} (called {1} here)", text, self.text(alias))
            steps.add("Prepare", text, c if len(clauses) > 1 else n)

    # ---- Definitions ----
    def labels(self, n, steps):
        """Attributes #[…] in front of a definition."""
        for group in self.kids(self.part(n, "attributes")) if self.part(n, "attributes") else []:
            for a in self.kids(group):
                name = self.text(self.kids(a)[0]).lstrip("\\")
                given = self.part(a, "parameters")
                values = [self.say(c) for c in self.kids(given)] if given else []
                steps.add("Prepare", P("Mark the definition below with {0}: {1}", name, listed(values)) if values else P("Mark the definition below with {0}", name), a)

    def params(self, n):
        out = []
        for c in self.kids(n) if n else []:
            name = self.part(c, "name")
            if name is None:
                out.append(self.r.unknown(c))
                continue
            text = self.text(name)
            if name.type == "by_ref":
                text = P("{0}, lent to be changed", self.text(self.kids(name)[0]))
            elif self.part(c, "reference_modifier"):
                text = P("{0}, lent to be changed", text)
            if c.type == "variadic_parameter":
                text = P("any further {0}", text)
            default = self.part(c, "default_value")
            if default:
                text = P("{0} (default {1})", text, self.value(default))
            out.append(text)
        return out

    def types(self, n):
        return {self.text(self.part(c, "name")): self.plain_name(self.text(self.part(c, "type"))) for c in self.kids(n) if self.part(c, "type") and self.part(c, "name")}

    def signature(self, n, body):
        start = next((c for c in n.children if c.type != "attribute_list"), n)
        end = body.start_byte if body is not None else n.end_byte
        return " ".join(self.r.data[start.start_byte : end].decode("utf-8", "replace").split()).rstrip(" ;")

    def define(self, n, steps, words, *values):
        self.labels(n, steps)
        name, body = self.part(n, "name"), self.part(n, "body")
        steps.add("Prepare", P(words, *values), (self.r.span(name)[0], self.r.span(n)[1]), body)
        given = self.part(n, "parameters")
        for c in self.kids(given):
            self.labels(c, steps)
            if c.type == "property_promotion_parameter":
                field = self.text(self.part(c, "name")).lstrip("&$")
                text = with_marks(P("Keep {0} in {1}", "$" + field, P("this object’s {0}", field)), [self.text(k) for k in c.children if k.type == "visibility_modifier"])
                steps.add("Prepare", P("{0}, which can only be read", text) if any(k.type == "readonly_modifier" for k in c.children) else text, c)
        self.depth += 1
        self.make(n, self.text(name), self.params(given), body, self.signature(n, body), types=self.types(given), header=body)
        self.depth -= 1

    def step_function_definition(self, n, steps):
        self.define(n, steps, "Define the function {0}", self.text(self.part(n, "name")))

    def step_method_declaration(self, n, steps):
        name, body = self.text(self.part(n, "name")), self.part(n, "body")
        if body is not None and name.lower() == "__construct" and self.owner_name == "class":
            return self.define(n, steps, "Define how this object is set up")
        if body is None:
            self.labels(n, steps)
            gives = self.part(n, "return_type")
            shown = f"{name}({', '.join(map(str, self.params(self.part(n, 'parameters'))))})"
            if gives is None or self.text(gives) == "void":
                text = P("Every {0} must offer the function {1}", self.owner_name or "", shown)
            else:
                text = P("Every {0} must offer the function {1}, giving {2}", self.owner_name or "", shown, self.text(gives))
            return steps.add("Prepare", text, n)
        if name.lower() == "__construct":
            return self.define(n, steps, "Define how a new {0} is set up", self.owner_name or "")
        if name in SPECIAL:
            return self.define(n, steps, SPECIAL[name], self.owner_name or "")
        self.define(n, steps, "Define the function {0}", name)

    def based_on(self, n):
        return [self.text(t).lstrip("\\") for part in ("base_clause", "class_interface_clause") if self.first(n, part) for t in self.kids(self.first(n, part))]

    def fields_of(self, body, name):
        fields = []
        for c in self.kids(body):
            if c.type == "property_declaration":
                kind = self.text(self.part(c, "type"))
                fields += [(self.text(self.part(e, "name")).lstrip("$"), kind, e) for e in self.kids(c) if e.type == "property_element"]
            elif c.type == "enum_case":
                fields.append((self.text(self.part(c, "name")), name, c))
            elif c.type == "method_declaration" and self.text(self.part(c, "name")) == "__construct":
                fields += [(self.text(self.part(p, "name")).lstrip("&$"), self.text(self.part(p, "type")), p)
                           for p in self.kids(self.part(c, "parameters")) if p.type == "property_promotion_parameter"]
        return fields

    def kind(self, n, steps):
        """A class, interface, trait or enum."""
        self.labels(n, steps)
        name, body = self.text(self.part(n, "name")), self.part(n, "body")
        bases = self.based_on(n)
        words = {"class_declaration": "Define the class {0}", "interface_declaration": "Define what a type must offer to count as {0}",
                 "trait_declaration": "Define {0}, a set of parts that classes can take in", "enum_declaration": "Define the set of choices {0}"}[n.type]
        text = P(words, name)
        if bases:
            text = P("{0}, based on {1}", text, listed(bases))
        kinds = [c.type for c in n.children]
        if "abstract_modifier" in kinds:
            text = P("{0} (only to build other classes on)", text)
        if "final_modifier" in kinds:
            text = P("{0} (no class may build on it)", text)
        if "readonly_modifier" in kinds:
            text = P("{0}, which can only be read", text)
        steps.add("Prepare", text, (self.r.span(self.part(n, "name"))[0], self.r.span(n)[1]), body)
        fields = self.fields_of(body, name)
        usr = self.r.type(name, n, fields, self.remark(n), [self.plain_name(b) for b in bases])
        self.fields[name] = {f: self.plain_name(t) if t else None for f, t, _ in fields}
        with steps.inside(), self.inside_class(name, usr, [self.plain_name(b) for b in bases]):
            self.members(body, steps)
        self.separate.add(n.id)

    step_class_declaration = step_interface_declaration = step_trait_declaration = step_enum_declaration = kind

    def members(self, body, steps):
        choices = [c for c in self.kids(body) if c.type == "enum_case"]
        together = len(choices) > 1 and self.r.span(choices[-1])[1] - self.r.span(choices[0])[0] < 2 and not any(self.part(c, "value", "attributes") for c in choices)
        if together:
            steps.add("Prepare", P("The choices are {0}", listed(self.text(self.part(c, "name")) for c in choices)),
                      (self.r.span(choices[0])[0], self.r.span(choices[-1])[1]))
        for c in self.kids(body):
            if not (together and c.type == "enum_case"):
                self.step(c, steps)

    def step_enum_case(self, n, steps):
        self.labels(n, steps)
        name, value = self.text(self.part(n, "name")), self.part(n, "value")
        steps.add("Prepare", P("The choice {0}, stored as {1}", name, self.say(value)) if value else P("The choice {0}", name), n)

    def step_property_declaration(self, n, steps):
        self.labels(n, steps)
        kinds = [c.type for c in n.children]
        kind, hooks = self.text(self.part(n, "type")), self.first(n, "property_hook_list")
        entries = [c for c in self.kids(n) if c.type == "property_element"]
        for e in entries:
            name, value = self.text(self.part(e, "name")).lstrip("$"), self.part(e, "default_value")
            if "static_modifier" in kinds:
                has = P("All objects of the class share {0} ({1})", name, kind) if kind else P("All objects of the class share {0}", name)
            else:
                has = P("Each object has {0} ({1})", name, kind) if kind else P("Each object has {0}", name)
            if "readonly_modifier" in kinds:
                has = P("{0}, which can only be read", has)
            if value:
                has = P("{0}, starting as {1}", has, self.value(value))
            has = with_marks(has, [self.text(c) for c in n.children if c.type == "visibility_modifier"])
            where = e if len(entries) > 1 else (self.r.span(n)[0], self.r.span(hooks or n)[0]) if hooks else n
            steps.add("Prepare", has, where)
        if hooks:
            with steps.inside():
                for h in self.kids(hooks):
                    self.hook(h, self.text(self.part(entries[0], "name")).lstrip("$"), steps)

    def hook(self, n, field, steps):
        which = self.text(self.first(n, "name"))
        body = self.part(n, "body")
        if which not in ("get", "set") or body is None:
            return steps.unknown(n)
        label = P("Define what reading {0} gives" if which == "get" else "Define what happens when {0} is changed", field)
        steps.add("Prepare", label, n, body)
        self.depth += 1
        with steps.inside(label):
            if body.type in self.BLOCKS:
                self.block(body, steps)
            elif which == "get":
                steps.add("Return", P("Return {0}", self.value(body)), body)
            else:
                steps.add("Action", P("Set {0} to {1}", P("this object’s {0}", field), self.value(body)), body)
        self.depth -= 1

    def step_use_declaration(self, n, steps):
        names = [self.text(c).lstrip("\\") for c in self.kids(n) if c.type != "use_list"]
        rules = self.first(n, "use_list")
        steps.add("Prepare", P("Take in everything from {0}", listed(names)), n, rules)
        with steps.inside():
            for c in self.kids(rules) if rules else []:
                kids = self.kids(c)
                if c.type == "use_instead_of_clause":
                    of, name = self.kids(kids[0])
                    steps.add("Prepare", P("Where both have {0}, use the one from {1}, not from {2}", self.text(name), self.text(of), listed(self.text(k) for k in kids[1:])), c)
                elif c.type == "use_as_clause":
                    old = self.text(kids[0]).replace("::", ".")
                    seen = next((self.text(k) for k in kids[1:] if k.type == "visibility_modifier"), None)
                    other = next((self.text(k) for k in kids[1:] if k.type == "name"), None)
                    text = P("{0} is another name for {1}", other, old) if other else P("Treat {0} as {1}", old, seen)
                    steps.add("Prepare", P("{0}, as {1}", text, seen) if other and seen else text, c)
                else:
                    steps.unknown(c)

    # ---- Links ----
    def wanted(self, n, env):
        if n.type in self.NEW:
            kinds = [c for c in self.kids(n) if c.type in ("name", "qualified_name")]
            kind = self.text(kinds[0]).split("\\")[-1] if kinds else None
            args = self.first(n, "arguments")
            return kind, [f"{kind}.__construct"] if kind else [], len(self.kids(args)) if args else 0
        on, name, args = self.called(n)
        name = self.text(name).lstrip("\\")
        if on is None:
            return name, [name], len(args)
        text = self.text(on)
        if text in ("$this", "self", "static"):
            kind = self.owner_name
        elif text == "parent":
            return name, [f"{b}.{name}" for b in self.bases], len(args)
        elif on.type in ("name", "qualified_name"):
            kind = text.split("\\")[-1]
        else:
            kind = self.type_of(on, env)
        return name, [f"{kind}.{name}"] if kind else [], len(args)

    def type_of(self, n, env):
        text = self.text(n)
        if text.startswith("$this->"):
            return self.fields.get(self.owner_name, {}).get(text[7:])
        return env.get(text)

    def declares(self, n):
        if n.type in ("simple_parameter", "property_promotion_parameter") and self.part(n, "type"):
            yield self.text(self.part(n, "name")), self.text(self.part(n, "type"))
        elif n.type == "assignment_expression" and self.part(n, "right").type in self.NEW:
            kinds = [c for c in self.kids(self.part(n, "right")) if c.type in ("name", "qualified_name")]
            if kinds:
                yield self.text(self.part(n, "left")), self.text(kinds[0])

    def own_fields(self, n):
        if n.type == "member_access_expression" and self.text(self.part(n, "object")) == "$this":
            name = self.text(self.part(n, "name"))
            if name in self.fields.get(self.owner_name, {}):
                yield name


def marked(reading, root):
    """The file with every page part turned into a marker statement, and "<?=" into "echo", on the same lines. Returns
    the new bytes, {place of a marker: the page text} and the lines the page parts fill."""
    data = reading.data
    regions, comments, stack = [], {}, [root]
    while stack:
        n = stack.pop()
        if n.type == "comment":
            comments[n.end_byte] = n.start_byte
        elif n.type == "text_interpolation":
            regions.append((n.start_byte, n.end_byte, 2))  # 2: it starts with "?>"
        elif n.type == "text" and n.parent.type == "program" and data[n.start_byte : n.end_byte].strip():
            tag = n.next_sibling
            regions.append((n.start_byte, tag.end_byte if tag is not None and tag.type == "php_tag" else n.end_byte, 0))
        elif n.type == "php_tag" and n.parent.type == "program" and data[n.start_byte : n.end_byte] == b"<?=" and not data[: n.start_byte].strip():
            regions.append((n.start_byte, n.end_byte, 0))  # the file begins with "<?="
        else:
            stack.extend(n.children)
    if not regions:
        return data, {}, set()
    out, pages, lines = bytearray(), {}, set()
    at, ends, counted, above = 0, sorted(comments), 0, 1  # line numbers are counted once, from region to region
    for start, end, lead in sorted(regions):
        out.extend(data[at:start])
        at = end
        whole = data[start:end]
        tag = re.search(rb"<\?(?:php|=)?$", whole, re.I)
        text = whole[lead : tag.start() if tag else len(whole)]
        if not lead:
            out.extend(b"<?php ")
        else:
            # What stands before "?>" ends there, as if a ";" followed.
            back = len(out)
            while back and out[back - 1 : back].isspace():
                back -= 1
            near = bisect(ends, start)
            comment = comments[ends[near - 1]] if near and not data[ends[near - 1] : start].strip() else None
            if comment is not None and data[comment : comment + 2] != b"/*":  # a comment to the end of its line
                length = len(data[comment:start].rstrip())
                del out[back - length : back]
                back -= length
                while back and out[back - 1 : back].isspace():
                    back -= 1
            if back and out[back - 1 : back] not in (b";", b"{", b"}", b":") and out[max(0, back - 5) : back] != b"<?php":
                out.extend(b";")
            out.extend(b" ")
        if text.strip():
            before = len(text) - len(text.lstrip())
            out.extend(b"\n" * text[:before].count(b"\n"))
            here = start + lead + before
            counted, above = here, above + data.count(b"\n", counted, here)
            pages[len(out)] = text.strip().decode("utf-8", "replace")
            lines.update(above + i for i, part in enumerate(text.strip().split(b"\n")) if part.strip())
            out.extend(b"_" + b"\n" * text.strip().count(b"\n") + b";")
            out.extend(b"\n" * text[before + len(text.strip()) :].count(b"\n"))
        else:
            out.extend(b"\n" * text.count(b"\n"))
        out.extend(b" echo " if tag and tag[0].endswith(b"=") else b" ")
    out.extend(data[at:])
    return bytes(out), pages, lines


def read(reading, root):
    data, pages, lines = marked(reading, root)
    if data != reading.data:
        from tree_sitter import Parser
        import grammars

        reading.data = data
        root = Parser(grammars.load("php")).parse(data).root_node
        reading.roots[:] = [(root, None)]
    # The tags "<?php" say nothing; the page parts count as lines of the file like any code.
    reading.pieces = [p for p in pieces(reading) if p[2].lower() not in ("<?php", "php", "<?", "<?=")]
    reading.spare += sorted(lines)
    keep = reading.keep
    reading.keep = lambda text: keep(tidy(text))
    php = Php(reading, pages)
    stack = [root]
    while stack:
        n = stack.pop()
        if n.type in ("function_definition", "method_declaration"):
            php.own_names.add(reading.text(php.part(n, "name")))
        stack.extend(n.named_children)
    runs = any(c.type not in DECLARED for c in php.kids(root))
    steps = Steps(reading, P("the program"))
    php.block_of_file(root, steps, runs, runs)
