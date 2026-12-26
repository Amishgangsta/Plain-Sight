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
"""Ruby: from the parser's tree to everyday steps.

What is special: the last value of a method is what it gives back, a name alone may be a value or a call, and most loops
and choices are calls that are handed a block."""
import re
from analyze_code import Steps
from phrases import CALLS, FUNCTIONS, Act, P, Phrase, THIS, as_step, assign, binary, call, closed, code, fitted, item, listed, member, new, q, sentences, set_to, unary, whether
from rules.common import NAMING, Common

# Calls written without anything before them: how many values, and the sentence. A capital marks something done.
KNOWN = {
    ("puts", 0): "Print an empty line", ("puts", None): "Print {0}", ("p", None): "Print {0}", ("pp", None): "Print {0}",
    ("print", None): "Write {0} without starting a new line", ("warn", None): "Write to the error stream {0}",
    ("gets", 0): "the line typed in", ("sleep", 1): "Wait {0} seconds",
    ("rand", 0): "a random number from 0 up to 1",
    ("exit", 0): "Stop the program", ("exit", 1): "Stop the program with the code {0}",
    ("abort", 0): "Stop the program", ("abort", 1): "Stop the program with the message {0}",
    ("format", None): "the text made from the pattern and values {0}", ("sprintf", None): "the text made from the pattern and values {0}",
    ("Integer", 1): "{0} as a whole number", ("Float", 1): "{0} as a number", ("String", 1): "{0} as text", ("Array", 1): "{0} as a list",
    ("system", 1): "Run the command {0}", ("block_given?", 0): "a function was handed over", ("__dir__", 0): "the folder this file is in",
}
# Calls on something: {0} is what they are called on.
KNOWN_ON = {
    ("length", 0): "the number of items in {0}", ("size", 0): "the number of items in {0}", ("count", 0): "the number of items in {0}",
    ("count", 1): "the number of items in {0} that equal {1}",
    ("upcase", 0): "{0} in capitals", ("downcase", 0): "{0} in lower case", ("capitalize", 0): "{0} with a capital first letter",
    ("strip", 0): "{0} without spaces at the ends", ("lstrip", 0): "{0} without spaces in front", ("rstrip", 0): "{0} without spaces behind",
    ("chomp", 0): "{0} without its line end",
    ("to_s", 0): "{0} as text", ("to_i", 0): "the whole number in {0}", ("to_f", 0): "{0} as a number", ("to_a", 0): "{0} as a list",
    ("to_sym", 0): "{0} as a symbol", ("to_json", 0): "{0} written as JSON text",
    ("reverse", 0): "{0} in reverse order", ("sort", 0): "{0} in sorted order", ("uniq", 0): "{0} without repeats",
    ("sum", 0): "the total of {0}", ("min", 0): "the smallest of {0}", ("max", 0): "the largest of {0}",
    ("first", 0): "the first item of {0}", ("last", 0): "the last item of {0}", ("first", 1): "the first {1} items of {0}", ("last", 1): "the last {1} items of {0}",
    ("empty?", 0): "{0} is empty", ("include?", 1): "{0} contains {1}", ("key?", 1): "{1} is a key in {0}", ("has_key?", 1): "{1} is a key in {0}",
    ("start_with?", 1): "{0} starts with {1}", ("end_with?", 1): "{0} ends with {1}", ("is_a?", 1): "{0} is a kind of {1}", ("kind_of?", 1): "{0} is a kind of {1}",
    ("instance_of?", 1): "{0} is made by exactly the class {1}", ("respond_to?", 1): "{0} has a function called {1}",
    ("even?", 0): "{0} is even", ("odd?", 0): "{0} is odd",
    ("join", 0): "the items of {0} joined together", ("join", 1): "the items of {0} joined with {1}",
    ("split", 0): "{0} split into words", ("split", 1): "{0} split at each {1}", ("split", 2): "{0} split at each {1}, into at most {2} parts",
    ("keys", 0): "the keys of {0}", ("values", 0): "the values of {0}", ("dup", 0): "a copy of {0}", ("freeze", 0): "{0}, which cannot be changed",
    ("abs", 0): "{0} without its sign", ("round", 0): "{0} rounded to a whole number", ("floor", 0): "{0} rounded down", ("ceil", 0): "{0} rounded up",
    ("fetch", 1): "the value stored under {1} in {0}, stopping with an error if it is missing",
    ("dig", 1): "the value stored under {1} in {0}",
    ("push", 1): "Add {1} to the end of {0}", ("append", 1): "Add {1} to the end of {0}", ("unshift", 1): "Add {1} to the start of {0}",
    ("concat", 1): "Add the items of {1} to the end of {0}", ("delete", 1): "Remove {1} from {0}", ("clear", 0): "Empty {0}",
    ("merge!", 1): "Add the entries of {1} to {0}", ("merge", 1): "{0} with the entries of {1} added",
    ("sort!", 0): "Sort {0}", ("reverse!", 0): "Reverse the order of {0}",
}
# Calls on a named part of the language, by the whole name.
KNOWN_NAMED = {
    ("File.read", 1): "all text in the file {0}", ("File.write", 2): "Write {1} to the file {0}", ("File.exist?", 1): "the file {0} exists", ("File.directory?", 1): "{0} is a folder", ("Dir.exist?", 1): "{0} is a folder",
    ("File.delete", 1): "Delete the file {0}", ("File.join", None): "the file path made of {0}",
    ("File.readlines", 1): "the lines of the file {0}", ("Dir.glob", 1): "the files matching {0}",
    ("JSON.parse", 1): "the data read from the JSON text {0}", ("Time.now", 0): "the current date and time", ("Date.today", 0): "the current date",
    ("Math.sqrt", 1): "the square root of {0}", ("STDIN.gets", 0): "the line typed in", ("$stdin.gets", 0): "the line typed in",
    ("$stdout.puts", None): "Print {0}", ("STDOUT.puts", None): "Print {0}",
    ("$stderr.puts", None): "Write to the error stream {0}", ("STDERR.puts", None): "Write to the error stream {0}",
    ("Kernel.exit", 0): "Stop the program",
}
# Blocks that choose or change items: the value they give matters. {0} is what is gone through, {1} the small function.
BLOCK_VALUES = {
    "map": "a new list made from {0} by {1}", "collect": "a new list made from {0} by {1}", "flat_map": "one flat list made from {0} by {1}",
    "select": "the items of {0} that pass {1}", "filter": "the items of {0} that pass {1}", "reject": "the items of {0} that do not pass {1}",
    "find": "the first item of {0} that passes {1}", "detect": "the first item of {0} that passes {1}",
    "count": "the number of items of {0} that pass {1}",
    "any?": "any item of {0} passes {1}", "all?": "every item of {0} passes {1}", "none?": "no item of {0} passes {1}",
    "sum": "the total over {0} of what is given by {1}", "sort_by": "{0}, sorted by {1}", "group_by": "{0} grouped by {1}",
    "min_by": "the item of {0} with the smallest result of {1}", "max_by": "the item of {0} with the largest result of {1}",
    "sort": "{0}, sorted using {1} to compare",
}
# Calls whose block is gone through again and again: nothing they give back is used.
EACH = {"each", "each_with_index", "each_with_object", "each_key", "each_value", "each_pair", "times", "upto", "downto", "loop", "each_line", "each_entry", "reverse_each"}
OWN = ("this object’s {0}", "{0}’s {1}", "the shared value {0}")
YES = "{0} is true"
MORE_TESTS = {"a function was handed over", "{0} is even", "{0} is odd", "{0} has a function called {1}", "{0} is made by exactly the class {1}", "the file {0} exists",
              "{0} matches the pattern {1}", "{0} does not match the pattern {1}", "{0} fits the case {1}", "any item of {0} passes {1}",
              "every item of {0} passes {1}", "no item of {0} passes {1}", "{0} has been defined", "{0} fits the pattern {1}", "{0} is a folder", "{1} is a key in {0}", "{0} is nothing (nil)", "{0} is not nothing (nil)",
              "{0} contains {1}", "{0} does not contain {1}", "{0} is a key in {1}", "{0} starts with {1}", "{0} does not start with {1}",
              "{0} ends with {1}", "{0} does not end with {1}", "{0} is a kind of {1}", "{0} is not a kind of {1}", "{0} is empty", "{0} is not empty"}
SPECIAL = {"$!": "the error raised last", "$~": "the last match of a pattern", "$&": "the text the last pattern matched",
           "$'": "the text after the last match of a pattern", "$`": "the text before the last match of a pattern", "$_": "the line read last",
           "$$": "the number of the running program", "$:": "the folders searched for modules", "$LOAD_PATH": "the folders searched for modules"}
# Values that end in a second choice: words after them would seem to belong to that choice.
OPEN = {"{0}, using the version in the class this one is based on", "{0}, after first working out {1}", "the value stored under {0} in {1} or, if that is missing, {2}", "{0} if {1}, otherwise {2}", "{0} or, if that is missing or false, {1}",
        "{0} if that is missing or false, otherwise {1}", "{0}, or {1} if that raises an error"}
# Statements that are values when they stand last.
PLAIN_VALUES = {"identifier", "constant", "instance_variable", "class_variable", "global_variable", "integer", "float", "rational", "complex",
                "string", "chained_string", "string_array", "symbol_array", "simple_symbol", "delimited_symbol", "character", "regex", "array",
                "hash", "binary", "unary", "conditional", "element_reference", "range", "scope_resolution", "self", "nil", "true", "false",
                "lambda", "heredoc_beginning", "subshell", "super", "yield", "test_pattern"}
SCOPES = ("method", "singleton_method", "class", "module", "singleton_class")
# What each part of the parsed file is read as.
BODIES = ("program", "body_statement", "block_body", "then", "else", "do", "parenthesized_statements", "begin", "ensure")


def negated_test(test):
    """The opposite of a test."""
    if getattr(test, "key", "") == "{0} is nothing (nil)":
        return P("{0} is not nothing (nil)", *test.parts)
    return unary("not", test)


# These end in a question mark but give a number, a text or an object when there is one, and nothing (nil) otherwise.
GIVES_A_VALUE = {"size?", "nonzero?", "infinite?", "world_readable?", "world_writable?", "autoload?", "compatible?", "add?", "delete?"}


class Ruby(Common):
    DEFINITIONS = ("method", "singleton_method", "class", "module")
    CALLS = ("call",)
    BLOCKS = BODIES
    NOTHING = ("nil",)
    TEXTS = ("string",)
    PLAIN = ("identifier", "constant", "integer", "float", "true", "false", "nil", "simple_symbol", "instance_variable")
    COMPOUND = ("binary", "conditional", "assignment", "operator_assignment", "lambda", "range", "if_modifier", "unless_modifier", "rescue_modifier")
    SELF = ("self",)
    TRUTH = "{0} is set"

    def __init__(self, reading):
        super().__init__(reading)
        self.locals = {}  # name -> [(from, to)]: where a name in the current function is a value, not a call
        self.attrs = {}  # class -> names it lets others read
        self.classes = {}  # full name -> identity
        self.heredocs = {}  # where a long text begins -> its body
        self.used = []  # long texts that were put into words
        self.broken = set()  # lines where the parser gave up: what it made of the rest of such a line is not trusted
        self.cls = None  # the class or module being read
        self.kind = None  # "class", "module" or "singleton"
        self.given = None  # what the current function hands to a bare "super"

    def failed(self, n, error):
        if not n.has_error:  # damaged code has parts missing; it is shown as not explained
            super().failed(n, error)

    # ---- Names ----
    def scope(self, node):
        """Where each name of this function (or of the top of the file) is a value."""
        found, stack, far = {}, list(node.named_children), 1 << 60

        def add(x, start, end=far):
            todo = [x]
            while todo:
                c = todo.pop()
                if c.type == "identifier":
                    found.setdefault(self.text(c), []).append((start, end))
                elif c.type in ("left_assignment_list", "destructured_left_assignment", "rest_assignment", "destructured_parameter", "exception_variable"):
                    todo.extend(c.named_children)
                elif c.type.endswith("_parameter"):
                    name = c.child_by_field_name("name")
                    if name is not None:
                        todo.append(name)

        while stack:
            n = stack.pop()
            kind = n.type
            if kind in SCOPES:
                continue
            if kind in ("assignment", "operator_assignment"):
                left = n.child_by_field_name("left")
                if left is not None:
                    add(left, left.start_byte)
            elif kind in ("method_parameters", "lambda_parameters", "block_parameters"):
                owner = n.parent
                for c in n.named_children:
                    add(c, c.start_byte, owner.end_byte if kind != "method_parameters" else far)
            elif kind == "exception_variable":
                add(n, n.start_byte)
            elif kind == "for":
                add(n.child_by_field_name("pattern") or n, n.start_byte)
            elif kind in ("in_clause", "test_pattern", "match_pattern"):
                pattern, todo = n.child_by_field_name("pattern"), []
                todo = [pattern] if pattern is not None else []
                while todo:
                    c = todo.pop()
                    if c.type == "identifier":
                        add(c, c.start_byte)
                    elif c.type == "keyword_pattern" and c.child_by_field_name("value") is None:
                        key = c.child_by_field_name("key")
                        if key is not None:
                            found.setdefault(self.text(key), []).append((c.start_byte, far))
                    todo.extend(c.named_children)
            elif kind in ("block", "do_block") and n.child_by_field_name("parameters") is None:
                for name in ("it", "_1", "_2", "_3"):
                    found.setdefault(name, []).append((n.start_byte, n.end_byte))
            stack.extend(n.named_children)
        return found

    def is_local(self, n):
        return any(a <= n.start_byte < b for a, b in self.locals.get(self.text(n), ()))

    def bare_call(self, name):
        """A name alone that is not a value of this function: a method is called."""
        if name in self.attrs.get(self.cls, ()) and self.kind == "class":
            return member(name, THIS)
        words = KNOWN.get((name, 0))
        if words and name not in self.own_names:
            return Act(words[0].lower() + words[1:]) if words[0].isupper() else P(words)
        return call(name)

    def say_identifier(self, n):
        text = self.text(n)
        if self.is_local(n):
            return text
        if text == "__dir__":
            return P("the folder this file is in")
        if text == "__FILE__":
            return P("the path of this file")
        if text == "__LINE__":
            return P("the number of this line")
        if text == "__method__":
            return P("the name of this function")
        return self.bare_call(text)

    say_constant = Common.plain

    def say_instance_variable(self, n):
        return member(self.text(n)[1:], THIS)

    def say_class_variable(self, n):
        return P("the shared value {0}", self.text(n))

    def say_global_variable(self, n):
        text = self.text(n)
        if text in ("$0", "$PROGRAM_NAME"):
            return P("the name of the started program")
        if re.fullmatch(r"\$[1-9]", text):
            return P("part {0} of the last match of a pattern", text[1])
        if text in SPECIAL:
            return P(SPECIAL[text])
        if text == "$stderr":
            return P("the error stream")
        if re.fullmatch(r"\$\w+", text) and text != "$_":
            return P("the shared value {0}", text)
        return self.r.unknown(n)

    def say_scope_resolution(self, n):
        scope, name = self.part(n, "scope"), self.part(n, "name")
        if scope is not None and scope.type not in ("constant", "scope_resolution"):
            return P("{1} of {0}", self.side(scope), self.text(name))
        return "".join(self.text(n).split())

    say_self = lambda self, n: THIS
    say_nil = lambda self, n: P("nothing (nil)")
    say_super = lambda self, n: self.super_call(None)

    def say_file(self, n):
        return P("the path of this file")

    def say_line(self, n):
        return P("the number of this line")

    def plain_number(self, n):
        return self.text(n)

    say_integer = say_float = say_rational = say_complex = plain_number

    def say_simple_symbol(self, n):
        return self.text(n)

    def say_delimited_symbol(self, n):
        if any(c.type == "interpolation" for c in n.named_children):
            return P("{0} as a symbol", self.text_of(n))
        return self.text(n)

    def say_character(self, n):
        return q(self.text(n)[1:])

    # ---- Texts ----
    def text_of(self, n, strip="", long=False):
        """A text with what is filled into it."""
        parts, piece = [], ""
        for c in n.named_children:
            if c.type == "interpolation":
                inner = self.kids(c)
                if piece:
                    parts.append(q(piece))
                    piece = ""
                if len(inner) == 1:
                    parts.append(self.side(inner[0]) if inner[0].type != "conditional" else P("({0})", self.say(inner[0])))
                elif inner:
                    parts.append(self.r.unknown(c))
            elif c.type == "escape_sequence" and self.text(c) in ("\\\n", "\\\r\n"):
                continue  # a line continued inside a text adds nothing
            elif c.type in ("string_content", "escape_sequence", "heredoc_content"):
                text = self.text(c)
                if long:  # the line breaks around a long text are not part of it
                    if strip:
                        text = re.sub(r"\n" + strip, "\n", text)
                    if not parts and not piece:
                        text = text.removeprefix("\n")
                piece += text
        if long:
            piece = re.sub(r"\n[ \t]*$", "", piece)
        if piece:
            parts.append(q(piece))
        if not parts:
            return '""'
        if len(parts) == 1 and not any(c.type == "interpolation" for c in n.named_children):
            return parts[0]
        if len(parts) == 1:
            return P("the text {0}", parts[0])
        return self.joined(parts)

    say_string = say_bare_string = text_of

    def say_chained_string(self, n):
        parts = []
        for c in self.kids(n):
            said = self.say(c)
            while getattr(said, "key", "") == "the text {0}":
                said = said.parts[0]
            stack = [said]
            while stack:
                x = stack.pop()
                if getattr(x, "key", "") == "{0} then {1}":
                    stack.extend(reversed(x.parts))
                else:
                    parts.append(x)
        return self.joined(parts)

    def say_heredoc_beginning(self, n):
        body = self.heredocs.get(n.start_byte)
        if body is None:
            return self.r.unknown(n)
        self.used.append((n, body))
        lines = self.text(body).split("\n")[1:-1]
        cut = ""
        if self.text(n).startswith("<<~"):
            widths = [len(l) - len(l.lstrip()) for l in lines if l.strip()]
            cut = " " * min(widths, default=0)
        if any(c.type == "interpolation" for c in body.named_children):
            return self.text_of(body, cut, True)
        return q("\n".join(l[len(cut):] if l.startswith(cut) else l for l in lines))

    def say_subshell(self, n):
        return P("what the system command {0} gives back", self.text_of(n))

    def say_regex(self, n):
        return P("the pattern {0}", code(self.text(n)))

    # ---- Groups ----
    def say_array(self, n):
        entries = self.kids(n)
        return self.group(n, "list", entries, self.value) if entries else P("an empty list")

    def say_string_array(self, n):
        entries = self.kids(n)
        return self.group(n, "list", entries, self.say) if entries else P("an empty list")

    def say_symbol_array(self, n):
        entries = self.kids(n)
        return self.group(n, "list", entries, lambda c: ":" + self.text(c)) if entries else P("an empty list")

    def say_hash(self, n):
        entries = self.kids(n)
        if not entries:
            return P("an empty group")
        return self.group(n, "group", entries, self.say)

    def key_of(self, key):
        if key.type in ("hash_key_symbol",):
            return self.text(key)
        if key.type == "simple_symbol":
            return self.text(key)[1:]
        if key.type == "string":
            return self.say(key)
        return P("the entry at {0}", self.side(key))

    def say_pair(self, n):
        key, value = self.part(n, "key"), self.part(n, "value")
        name = self.key_of(key)
        if value is None:  # { x: } takes the value of the same name
            return set_to(name, self.text(key) if self.text(key) in self.locals else call(self.text(key)))
        text = self.bracketed(value)
        if value.type == "hash" and self.kids(value):
            text = P("({0})", text)
        return set_to(name, text)

    def say_splat_argument(self, n):
        inner = self.kids(n)
        return P("the items of {0} as separate values", self.side(inner[0])) if inner else P("any further values")

    def say_hash_splat_argument(self, n):
        inner = self.kids(n)
        return P("every entry of {0}", self.side(inner[0])) if inner else P("any further named values")

    def say_block_argument(self, n):
        inner = self.kids(n)
        if not inner:
            return P("the function handed to this one")
        if inner[0].type == "simple_symbol":
            return P("a small function that calls {0} on what it is given", self.text(inner[0])[1:])
        return P("{0} as the function to run", self.side(inner[0]))

    def number_like(self, n):
        return n is not None and (n.type in ("integer", "float") or n.type == "binary" and self.op(n) in ("-", "+", "*") and self.number_like(self.part(n, "left"))
                                  or n.type == "call" and n.child_by_field_name("method") is not None and self.text(n.child_by_field_name("method")) in ("length", "size", "count"))

    def say_range(self, n):
        a, b = self.part(n, "begin"), self.part(n, "end")
        short = any(c.type == "..." for c in n.children)
        if a is None:
            return P("the values up to just before {0}" if short else "the values up to {0}", self.side(b))
        if b is None:
            return P("the values from {0} on", self.side(a))
        numbers = self.number_like(a) or self.number_like(b)
        words = (("the numbers from {0} to just before {1}" if short else "the numbers from {0} to {1}") if numbers
                 else ("the range from {0} to just before {1}" if short else "the range from {0} to {1}"))
        return P(words, *fitted(words, (self.side(a), self.side(b))))

    def say_element_reference(self, n):
        of_node = self.part(n, "object")
        keys = [c for c in self.kids(n) if c != of_node]
        of = self.side(of_node)
        name = self.text(of_node)
        if name == "ENV" and len(keys) == 1:
            return P("the system setting {0}", self.say(keys[0]))
        if not keys:
            return call("[]", of)
        if name == "Set" or name == "Hash" and len(keys) > 1:
            return new(name, self.values(keys))
        if len(keys) == 1:
            key = keys[0]
            if key.type == "range":
                start, end = self.part(key, "begin"), self.part(key, "end")
                if start is not None and (end is None or self.text(end) == "-1" and not any(c.type == "..." for c in key.children)):
                    return P("the part of {0} from position {1} on", of, self.bracketed(start))
                return P("the part of {0} picked by {1}", of, self.say(key))
            if key.type == "unary" and self.text(key) == "-1":
                return P("the last item of {0}", of)
            return item(self.say(key), of, key.type == "integer")
        if len(keys) == 2 and keys[0].type in ("integer", "identifier", "unary"):
            return P("the part of {0} that starts at position {1} and is {2} long", of, self.bracketed(keys[0]), self.bracketed(keys[1]))
        return item(listed(self.values(keys)), of)

    # ---- Operators ----
    def op(self, n):
        found = n.child_by_field_name("operator")
        return self.text(found) if found is not None else next((self.text(c) for c in n.children if not c.is_named), "")

    def bare_node(self, n):
        while n.type == "parenthesized_statements" and len(self.kids(n)) == 1:
            n = self.kids(n)[0]
        return n

    def say_parenthesized_statements(self, n):
        inner = self.kids(n)
        if len(inner) == 1:
            return self.say(inner[0])
        if not inner:
            return P("nothing (nil)")
        # "(x = size; show(x))": the last is the value, the others happen first.
        return P("{0}, after first working out {1}", self.bracketed(inner[-1]), listed(self.values(inner[:-1])))

    def say_singleton_class(self, n):
        of, body = self.part(n, "value"), self.part(n, "body")
        if of is None or body is None or [c.type for c in self.kids(body)] != ["self"]:
            return self.r.unknown(n)
        return P("the class that belongs to {0} alone", self.side(of))

    def side(self, n):
        text = self.say(n)
        inner = self.bare_node(n)
        if getattr(text, "key", "") in OPEN and n.type != "conditional" or (n is not inner or n.type == "conditional") and inner.type in self.COMPOUND and getattr(text, "key", "") != "({0})":
            return P("({0})", text)
        return text

    def operand(self, n):
        text = self.side(n)
        inner = self.bare_node(n)
        if getattr(text, "key", "") in (*BLOCK_VALUES.values(), *FUNCTIONS, *OPEN):
            return P("({0})", text)  # it ends in a small function: more words would seem to belong to that
        if inner.type == "unary" and self.op(inner) in ("not", "!", "defined?") and (n.type == "unary" or n is not inner) and getattr(text, "key", "") != "({0})":
            return P("({0})", text)
        return text

    def boolish(self, n):
        """A test, a call whose name promises yes or no, or such things joined."""
        n = self.bare_node(n)
        if n.type in ("true", "false", "test_pattern"):
            return True
        if n.type == "unary":
            return self.op(n) in ("not", "!", "defined?")
        if n.type == "binary":
            op = self.op(n)
            if op in ("==", "!=", "<", ">", "<=", ">=", "=~", "!~", "==="):
                return True
            return op in ("&&", "||", "and", "or") and all(map(self.boolish, (self.part(n, "left"), self.part(n, "right"))))
        name = self.part(n, "method") if n.type == "call" else n if n.type == "identifier" else None
        return name is not None and self.text(name).endswith("?") and self.text(name) not in GIVES_A_VALUE

    def joined_value(self, n):
        """One side of "a or b" used as a value; another "and" or "or" inside it keeps to itself."""
        text = whether(self.operand(n), MORE_TESTS)
        return P("({0})", text) if n.type == "binary" and self.op(n) in ("and", "&&", "or", "||") and text.key != "({0})" else text

    def say_binary(self, n):
        a, b, op = self.part(n, "left"), self.part(n, "right"), self.op(n)
        if b is None or a is None:
            return self.r.unknown(n)
        if op in ("==", "!=") and "nil" in (a.type, b.type):
            return binary(op, self.operand(a), self.operand(b)) if a.type == b.type else P("{0} is nothing (nil)" if op == "==" else "{0} is not nothing (nil)", self.operand(b if a.type == "nil" else a))
        if op in ("and", "&&", "or", "||"):
            word = "and" if op in ("and", "&&") else "or"
            if self.boolish(n):
                return binary(word, self.test(a, True), self.test(b, True))
            words = "{0} or, if that is missing or false, {1}" if word == "or" else "{0} if that is missing or false, otherwise {1}"
            chain, x = [b], a
            while x.type == "binary" and self.op(x) in (("and", "&&") if word == "and" else ("or", "||")) and self.part(x, "left") is not None and self.part(x, "right") is not None:
                chain.insert(0, self.part(x, "right"))
                x = self.part(x, "left")
            chain.insert(0, x)
            tests = []
            while self.boolish(chain[0]):  # "!a && b" is b or false, "!a || b" is true or b
                tests.append(self.test(chain.pop(0), True))
            if not tests and len(chain) > 2:
                return P("the first of {0} that is missing or false, or the last one if none is" if word == "and" else "the first of {0} that is neither missing nor false, or the last one if there is none",
                         listed(self.joined_value(x) for x in chain))
            if not tests:
                return P(words, *(self.joined_value(x) for x in (a, b)))
            test, value = tests[0], self.joined_value(chain[0])
            for t in tests[1:]:
                test = binary(word, test, t)
            for x in chain[1:]:
                value = P("({0})", P(words, value, self.joined_value(x)))
            return P("{0} if {1}, otherwise {2}", *((value, test, P("false")) if word == "and" else (P("true"), test, value)))
        if op == "+":
            parts, x = [], n
            while x.type == "binary" and self.op(x) == "+":
                parts.append(self.part(x, "right"))
                x = self.part(x, "left")
            parts = [x, *reversed(parts)]
            if any(p.type in ("string", "chained_string") for p in parts):
                return self.joined([self.side(p) for p in parts])
        x, y = self.operand(a), self.operand(b)
        if op in ("=~", "!~"):
            if a.type == "regex":
                x, y = y, x
            if "regex" in (a.type, b.type):
                pattern = y.parts[0] if getattr(y, "key", "") == "the pattern {0}" else y
                return P("{0} matches the pattern {1}" if op == "=~" else "{0} does not match the pattern {1}", closed(x), pattern)
            return P("{0} matches the pattern {1}" if op == "=~" else "{0} does not match the pattern {1}", closed(x), y)
        if op == "===":
            return P("{0} fits the case {1}", closed(y), x)
        if op == "<=>":
            return P("the order of {0} compared with {1} (-1, 0 or 1)", closed(x), y)
        if op == "<<":
            if a.type == "integer" and b.type == "integer":
                return binary("<<", x, y)
            return P("{0} after adding {1} to its end", closed(x), y)
        if op == "**" and isinstance(x, str) and x.startswith("-"):
            x = P("({0})", x)  # "(-2) ** 2" is not "-2 ** 2"
        if op in ("==", "!=", ">", "<", ">=", "<=", "+", "-", "*", "/", "%", "**", "&", "|", "^", ">>"):
            return binary(op, x, y)
        return self.r.unknown(n)

    def say_unary(self, n):
        op, value = self.op(n), self.part(n, "operand")
        if value is None:
            return self.r.unknown(n)
        if op in ("not", "!"):
            return negated_test(self.test(value))
        if op == "defined?":
            return P("{0} has been defined", self.side(value))
        if op == "-" and value.type in ("integer", "float"):
            return "-" + self.text(value)
        inner = self.side(value)
        if value.type == "binary":
            inner = P("({0})", inner)
        if op == "~":
            inner = P("({0})", inner) if " " in inner and inner.key != "({0})" else inner
        if op == "&":
            return P("{0} as the function to run", inner)
        # "negative the number of items in a" and "a without its sign": the sign belongs to all of it, or only to what is in it.
        if value.type == "call" and getattr(inner, "key", "") not in (*CALLS, *OWN, "({0})", ""):
            inner = P("({0})", inner)
        return unary(op, inner) if op in ("-", "+", "~") else self.r.unknown(n)

    def say_conditional(self, n):
        return self.choose(self.part(n, "condition"), self.part(n, "consequence"), self.part(n, "alternative"))

    def value(self, n):
        text = self.say(n)
        if isinstance(text, Phrase) and text.key in ("{0} and {1}", "{0} or {1}") and self.holds_test(text):
            return P("whether {0}", text)
        return whether(text, MORE_TESTS)

    def asks(self, n):
        """Whether the name of a call ends in a question mark."""
        if n.type == "call":
            name = self.part(n, "method")
            return name is not None and self.text(name).endswith("?")
        return n.type == "identifier" and not self.is_local(n) and self.text(n).endswith("?")

    def test(self, n, within=False):
        if n.type == "parenthesized_statements" and len(self.kids(n)) == 1:
            inner = self.kids(n)[0]
            text = self.test(inner)
            return P("({0})", text) if within and inner.type in self.COMPOUND else text
        if n.type == "binary" and self.op(n) in ("and", "&&", "or", "||"):
            a, b = self.part(n, "left"), self.part(n, "right")
            word = "and" if self.op(n) in ("and", "&&") else "or"
            left, right = self.test(a, True), self.test(b, True)
            # "a or b and c" in words needs the brackets the code has by its rules.
            if a.type == "binary" and self.op(a) in ("and", "&&", "or", "||") and self.op(a) != self.op(n):
                left = P("({0})", left)
            if b.type == "binary" and self.op(b) in ("and", "&&", "or", "||"):
                right = P("({0})", right)
            return binary(word, left, right)
        text = self.say(n)
        if isinstance(text, Phrase) and (text.key in MORE_TESTS or text.key == "whether {0}"):
            return text
        if self.asks(n):
            return P(YES, text)
        if n.type in ("true", "false"):
            return text
        if not isinstance(text, Phrase) or text.key in NAMING or text.key in OWN or text.key == "{0}, if available":
            return P(self.TRUTH, text)
        return text

    # ---- Calls ----
    def arguments(self, n):
        given = n.child_by_field_name("arguments")
        return self.kids(given) if given is not None else []

    def called(self, n):
        return n.child_by_field_name("receiver"), n.child_by_field_name("method"), self.arguments(n)

    def bracketed(self, n):
        inner, text = self.bare_node(n), self.value(n)
        key = getattr(text, "key", "")
        return P("({0})", text) if key != "({0})" and (inner.type in self.COMPOUND and " " in text or key.startswith("{0}, then ") or key in OPEN) else text

    def values(self, args):
        """Values of a call. Names with values written without braces belong to one group, said one after the other."""
        texts = [self.bracketed(a) for a in args]
        inner = texts[0].parts[0] if len(texts) == 1 and getattr(texts[0], "key", "") == "({0})" else None
        return [inner] if getattr(inner, "key", "") in (*FUNCTIONS, "the text {0}") else texts

    def block_parameters(self, block):
        given = self.part(block, "parameters")
        if given is not None:
            return self.params(given)
        found, stack = set(), [block]
        while stack:
            c = stack.pop()
            if c.type == "identifier" and self.text(c) in ("it", "_1", "_2", "_3") and not (c.parent.type == "call" and c.parent.child_by_field_name("method") == c):
                found.add(self.text(c))
            elif c == block or c.type not in ("block", "do_block"):
                stack.extend(c.named_children)
        return sorted(found)

    def block_body(self, block):
        """The part of a block that holds its statements."""
        return self.part(block, "body")

    def leaves_early(self, n):
        """"a ? b : next": not a plain value, one side leaves."""
        return n.type == "conditional" and any(self.part(n, x).type in ("next", "break", "redo", "retry", "return") for x in ("consequence", "alternative"))

    def function(self, n, block, name):
        """A block or lambda as a value."""
        params = self.block_parameters(block)
        body = self.block_body(block)
        if body is None:
            return P("a function that does nothing")
        statements = self.kids(body)
        given = listed(params)
        if len(statements) == 1 and self.lines(statements[0]) == 1:
            s = statements[0]
            if s.type in PLAIN_VALUES and not self.leaves_early(s) or s.type == "call" and s.child_by_field_name("block") is None and not self.effect_only(s):
                result = self.value(s)
                return P("a small function: given {0}, it gives {1}", given, result) if given else P("a small function that gives {0}", result)
        if not statements:
            return P("a function that does nothing")
        self.r.apart(body, lambda steps: self.inline(given, body, steps, name))
        return P("a function given {0}, shown below", given) if given else P("a function, shown below")

    def inline(self, given, body, steps, name):
        label = P("The function given {0}", given) if given else P("The function used here")
        steps.add("Function", label, (self.r.span(body)[0], self.r.span(body)[1]), body)
        owner, steps.name, places = steps.name, P("this function"), self.places
        self.places = [("block", name)]
        with steps.inside(label):
            self.rescuing(body, steps, ("give", name))
        steps.name, self.places = owner, places

    def effect_only(self, n):
        """A call that is made for what it does: its wording is a command."""
        on, name, args = self.called(n)
        if name is None:
            return False
        word = self.text(name)
        table = KNOWN if on is None else KNOWN_ON
        words = table.get((word, len(args))) or table.get((word, None))
        if on is not None and on.type in ("constant", "global_variable"):
            words = KNOWN_NAMED.get((f"{self.text(on)}.{word}", len(args))) or KNOWN_NAMED.get((f"{self.text(on)}.{word}", None)) or words
        return bool(words and words[0].isupper()) or on is None and word in ("raise", "require", "require_relative")

    def super_call(self, args):
        name = self.given[0] if self.given else None
        if args is None:
            text = call(name, None, [P("the same values as this function was given")] if self.given[1] else []) if name else P("the result of calling {0}", "super")
        else:
            text = call(name or "super", None, args)
        return P("{0}, using the version in the class this one is based on", text)

    def super_step(self, args):
        name = self.given[0] if self.given else "super"
        if args is None:
            given = [P("the same values as this function was given")] if self.given and self.given[1] else []
        else:
            given = args
        if given:
            return P("Call {0} with {1}, using the version in the class this one is based on", name, listed(given))
        return P("Call {0}, using the version in the class this one is based on", name)

    def say_retry(self, n):
        return P("going back to try the steps again")

    def step_conditional(self, n, steps):
        """a ? b : c on a line of its own, where b or c does something, is an "if"."""
        condition, a, b = (self.part(n, x) for x in ("condition", "consequence", "alternative"))
        leaving = ("retry", "next", "break", "redo", "return", "assignment", "operator_assignment")
        acts = any(x.type in leaving or x.type == "call" and (self.effect_only(x) or self.text(x).startswith(("raise", "puts"))) for x in (a, b))
        if not acts:
            if self.tail:
                return self.give(n, self.value(n), steps)
            return steps.add("Action", as_step(self.say(n)), n)
        label = P("If {0}", self.test(condition))
        steps.add("Check", label, n)
        with steps.inside(label):
            self.step(a, steps, self.tail)
        label = P("Otherwise")
        steps.add("Else", label, b)
        with steps.inside(label):
            self.step(b, steps, self.tail)

    def say_yield(self, n):
        inner = self.kids(n)
        args = self.kids(inner[0]) if inner and inner[0].type == "argument_list" else inner
        given = listed(self.values(args))
        return P("what the function handed over gives for {0}", given) if given else P("what the function handed over gives")

    def say_lambda(self, n):
        body = self.part(n, "body")
        params = self.part(n, "parameters")
        if body is None:
            return P("a function that does nothing")
        given = listed(self.params(params)) if params is not None else ""
        statements = self.kids(body.child_by_field_name("body")) if body.child_by_field_name("body") is not None else []
        if len(statements) == 1 and self.lines(statements[0]) == 1 and statements[0].type in (*PLAIN_VALUES, "call") and not self.leaves_early(statements[0]) and not (statements[0].type == "call" and self.effect_only(statements[0])):
            result = self.value(statements[0])
            return P("a small function: given {0}, it gives {1}", given, result) if given else P("a small function that gives {0}", result)
        inner = body.child_by_field_name("body")
        if inner is None:
            return P("a function that does nothing")
        self.r.apart(inner, lambda steps: self.inline(given, inner, steps, "lambda"))
        return P("a function given {0}, shown below", given) if given else P("a function, shown below")

    def say_call(self, n):
        return self.call(n)

    def chain_call(self, on_node, on, name, values):
        """A call with what it is made on; a call on what another call gave reads "…, then …"."""
        if on is not None and on_node.type == "call" and isinstance(on, Phrase) and (on.key in CALLS or on.key == "{0}, then {1}"):
            link = P("{0} with {1}", name, listed(values)) if values else name
            return P("{0}, then {1}", closed(on, FUNCTIONS), link)
        return call(name, on, values)

    def receiver(self, on):
        text = self.side(on)
        if getattr(text, "key", "") in BLOCK_VALUES.values():  # more words would seem to belong to the small function
            return P("({0})", text)
        if on.type == "range" and getattr(text, "key", "") != "({0})":
            text = P("({0})", text)
        return text

    def call(self, n, effect=False):
        on_node, name, args = self.called(n)
        block = self.part(n, "block")
        safe = self.op(n) == "&." if on_node is not None and n.child_by_field_name("operator") is not None else False
        word = self.text(name) if name is not None else "call"
        if name is not None and name.type == "super":
            return self.super_call(self.values(args) if n.child_by_field_name("arguments") is not None else None)
        if block is None:
            block_given = next((a for a in args if a.type == "block_argument"), None)
        else:
            block_given = None
        if on_node is None:
            found = self.plain_call(n, word, args, block, effect)
            if found is not None:
                return found
            values = self.values(args)
            if block is not None:
                values = [*values, self.function(n, block, word)]
            return call(word, None, values)
        on = self.receiver(on_node)
        found = None if safe and effect else self.method_call(on_node, on, word, args, block, block_given, effect)
        if found is None:
            if not args and block is None and word in self.attrs.get(self.type_of(on_node, {}), ()):
                found = member(word, on)
            else:
                values = self.values(args)
                if block is not None:
                    values = [*values, self.function(n, block, word)]
                if on_node.type == "constant" or on_node.type == "scope_resolution":
                    if word == "new" and block is None:
                        return new(self.text(on_node), values)
                found = self.chain_call(on_node, on, word, values)
        return P("{0}, if available", found) if safe else found

    def alone(self, on):
        """What a block goes through: one that was itself picked or changed by a block keeps to itself."""
        return P("({0})", on) if isinstance(on, Phrase) and on.key in BLOCK_VALUES.values() else closed(on)

    def method_call(self, on_node, on, word, args, block, block_given, effect):
        """The calls on something whose meaning is known."""
        if word in BLOCK_VALUES and word not in self.own_names and (block is not None or block_given is not None) and len(args) == (block_given is not None):
            function = self.function(None, block, word) if block is not None else self.say(block_given)
            return P(BLOCK_VALUES[word], self.alone(on), function)
        if word in ("reduce", "inject") and word not in self.own_names and block is not None and len(args) <= 1:
            function = self.function(None, block, word)
            if args:
                return P("the result of combining the items of {0} with {1}, starting with {2}", self.alone(on), P("({0})", function), self.bracketed(args[0]))
            return P("the result of combining the items of {0} with {1}", self.alone(on), function)
        if block is not None:
            return None
        if word == "call" and on_node.type in ("identifier", "instance_variable"):
            return call(on, None, self.values(args)) if self.is_local(on_node) else None
        if word == "class" and not args:
            return P("the class of {0}", on)
        if word == "name" and not args and on_node.type == "call" and self.part(on_node, "method") is not None and self.text(self.part(on_node, "method")) == "class":
            return member("name", on)
        if word == "nil?" and not args:
            return P("{0} is nothing (nil)", closed(on))
        if word == "!" and not args:
            return negated_test(self.test(on_node))
        if word in ("zero?", "positive?", "negative?") and not args:
            return binary({"zero?": "==", "positive?": ">", "negative?": "<"}[word], on, "0")
        if word == "fetch" and len(args) == 2:
            return P("the value stored under {0} in {1} or, if that is missing, {2}", self.bracketed(args[0]), on, self.bracketed(args[1]))
        if word == "pop" and not args:
            return Act("take the last item out of {0}", on) if effect else P("the last item of {0}, taken out", on)
        if word == "shift" and not args:
            return Act("take the first item out of {0}", on) if effect else P("the first item of {0}, taken out", on)
        if word == "new" and on_node.type in ("constant", "scope_resolution"):
            name = self.text(on_node)
            if name == "Array" and len(args) in (1, 2):
                if len(args) == 1:
                    return P("a new list of {0} empty values ({1})", self.bracketed(args[0]), P("nothing (nil)"))
                return P("a new list of {0} entries, each {1}", self.bracketed(args[0]), self.bracketed(args[1]))
            return new(name, self.values(args))
        dotted = f"{self.text(on_node)}.{word}" if on_node.type in ("constant", "global_variable") else None
        if dotted:
            found = self.sentence(KNOWN_NAMED, dotted, [], args, effect)
            if found is not None:
                return found
        if word in self.own_names or on_node.type in ("constant", "scope_resolution") and word not in ("freeze", "to_s", "keys", "values", "length", "size", "key?", "include?", "fetch", "sum", "join", "first", "last"):
            return None
        return self.sentence(KNOWN_ON, word, [on], args, effect)

    def sentence(self, table, key, first, args, effect):
        if any(a.type in ("block_argument", "splat_argument", "hash_splat_argument", "pair", "forward_argument") for a in args):
            return None
        words = table.get((key, len(args)))
        count = len(args)
        if words is None:
            words, count = table.get((key, None)), None
            if not args:
                return None
        if not words or words[0].isupper() and not effect:
            return None
        values = [self.value(args[0])] if words[0].isupper() and len(args) == 1 else self.values(args)
        values = fitted(words, [*first, *(values if count is not None else [listed(values)])])
        return Act(words[0].lower() + words[1:], *values) if words[0].isupper() else P(words, *values)

    def plain_call(self, n, word, args, block, effect):
        """Calls with nothing before them."""
        if word in ("lambda", "proc") and block is not None and not args:
            return self.function(n, block, word)
        if word == "loop" or word in self.own_names or block is not None:
            return None
        if word == "raise":
            return P("an error is raised: {0}", self.error(args)) if args else P("an error is raised: {0}", P("the current one"))
        if word == "require" and len(args) == 1:
            return P("the module {0}, loaded when needed", self.say(args[0]))
        if word == "rand" and len(args) == 1:
            if args[0].type == "range":
                return P("a random value from {0}", self.say(args[0]))
            return P("a random number from 0 up to just before {0}", self.bracketed(args[0]))
        if word == "system" and len(args) > 1:
            return Act("run the program {0} with {1}", self.bracketed(args[0]), listed(self.values(args[1:])))
        return self.sentence(KNOWN, word, [], args, True)

    def error(self, args):
        """What raise is given: a kind of error, a kind and its message, or a message."""
        first = args[0]
        if first.type in ("constant", "scope_resolution"):
            name = "".join(self.text(first).split())
            return new(name, self.values(args[1:])) if len(args) > 1 else name
        return self.value(first) if len(args) == 1 else listed(self.values(args))

    def done(self, e):
        if e.type == "call":
            return as_step(self.chained(self.call(e, True)))
        if e.type in ("assignment", "operator_assignment"):
            return self.change(e)
        return as_step(self.say(e))

    def chained(self, text):
        if isinstance(text, Phrase) and text.key == "{0}, then {1}":
            return Act(text.key, as_step(self.chained(text.parts[0])), text.parts[1])
        return text

    # ---- Assignments ----
    def target(self, n):
        if n.type == "identifier":
            return self.text(n)
        if n.type == "call":
            on, name = self.part(n, "receiver"), self.part(n, "method")
            if on is not None and name is not None and not self.arguments(n):
                return member(self.text(name), self.side(on))
        if n.type == "rest_assignment":
            inner = self.kids(n)
            return P("{0} (all the values left over)", self.target(inner[0])) if inner else P("the values left over")
        if n.type in ("destructured_left_assignment", "left_assignment_list"):
            return P("({0})", listed(self.target(c) for c in self.kids(n)))
        if n.type == "element_reference":
            of = self.part(n, "object")
            keys = [c for c in self.kids(n) if c != of]
            if len(keys) == 1 and self.text(of) != "ENV":
                return item(self.say(keys[0]), self.side(of), keys[0].type == "integer")
        return self.say(n)

    def assigned(self, n):
        right = self.part(n, "right")
        if right.type == "right_assignment_list":
            return listed(self.values(self.kids(right)))
        return self.value(right)

    def change(self, n):
        """The sentence for an assignment."""
        left, right = self.part(n, "left"), self.part(n, "right")
        if left is None or right is None:
            return self.r.unknown(n)
        if n.type == "operator_assignment":
            sign = self.op(n)[:-1]
            target = self.target(left)
            if sign in ("||", "&&"):
                return P("If {0} is not set, set it to {1}" if sign == "||" else "If {0} is set, set it to {1}", target, self.value(right))
            if sign == "<<":
                return assign("<<", target, self.side(right))
            if sign not in ("+", "-", "*", "/", "%", "**", "&", "|", "^", ">>"):
                return self.r.unknown(n)
            return assign(sign, target, self.operand(right))
        if left.type == "left_assignment_list":
            names = listed(self.target(c) for c in self.kids(left))
            if right.type == "right_assignment_list":
                return P("Set {0} to {1}, all at once", names, self.assigned(n))
            if right.type == "splat_argument" and self.kids(right):
                right = self.kids(right)[0]
            return P("Set {0} to the items of {1}, one each", names, self.value(right))
        if right.type == "right_assignment_list":
            return P("Set {0} to {1}", self.target(left), P("the list {0}", listed(self.values(self.kids(right)))))
        targets = [self.target(left)]
        while right.type == "assignment" and self.part(right, "left") is not None and self.part(right, "right") is not None:
            targets.append(self.target(self.part(right, "left")))
            right = self.part(right, "right")
        return P("Set {0} to {1}", listed(targets), self.value(right))

    def say_assignment(self, n):
        left = self.part(n, "left")
        if n.type == "operator_assignment":
            sign = self.op(n)[:-1]
            target = self.target(left)
            if sign == "||":
                return P("{0}, first set to {1} if it was not set", target, self.value(self.part(n, "right")))
            if sign == "&&":
                return P("{0}, first set to {1} if it was set", target, self.value(self.part(n, "right")))
            right = self.operand(self.part(n, "right"))
            return P("{0} (now set to {1})", target, binary(sign, target, right)) if sign in ("+", "-", "*", "/", "%", "**", "&", "|", "^", "<<", ">>") else self.r.unknown(n)
        return P("{0} (now set to {1})", self.target(left), self.assigned(n))

    say_operator_assignment = say_assignment

    def say_test_pattern(self, n):
        return P("{0} fits the pattern {1}", self.side(self.part(n, "value")), code(self.text(self.part(n, "pattern"))))

    # ---- Statements ----
    def statements(self, nodes, steps, tail=None):
        for i, c in enumerate(nodes):
            self.step(c, steps, tail if i == len(nodes) - 1 else None)

    def damaged(self, n):
        """Something in the statement itself, outside the bodies inside it, could not be read."""
        stack = [n]
        while stack:
            x = stack.pop()
            for c in x.children:
                if (c.is_missing or c.is_error) and x.type not in BODIES:
                    return True
                if c.has_error and c.type not in BODIES:
                    stack.append(c)
        return False

    tail = None
    hidden = False  # a bare "private" stands above in this class

    def step(self, n, steps, tail=None):
        if n.is_error:
            return self.salvage(n, steps)
        if n.has_error and self.damaged(n) or n.start_point.row in self.broken and n.type not in (*SCOPES, "if", "unless", "case", "begin"):
            return steps.unknown(n)
        kept, self.tail = self.tail, tail
        before = len(steps.rows)
        try:
            method = getattr(self, "step_" + n.type, None)
            if method:
                method(n, steps)
            elif tail and n.type in PLAIN_VALUES:
                self.give(n, self.value(n), steps)
            elif hasattr(self, "say_" + n.type):
                steps.add("Action", as_step(self.say(n)), n)
            else:
                steps.unknown(n)
        except self.FAILURES as e:
            self.failed(n, e)
            del steps.rows[before:]
            steps.unknown(n)
        finally:
            self.tail = kept
        self.r.later = []

    def value_used(self):
        """Whether what the last line gives is certainly used: a method's, a choice's, or a block's that picks or changes items."""
        tail = self.tail
        return bool(tail) and (not isinstance(tail, tuple) or tail[1] in (*BLOCK_VALUES, "reduce", "inject", "lambda", "proc", "define_method"))

    def give(self, n, value, steps, tail=None):
        """The row for what the last line of a function or block gives."""
        tail = tail or self.tail
        steps.add("Return", self.given_words(value, tail), n)

    def given_words(self, value, tail):
        if tail == "return":
            return P("Return {0}", value)
        if tail == "outcome":
            return P("The outcome of this case is {0}", value)
        return P("Give back {0} from the function handed to {1}", value, tail[1])

    def step_regex(self, n, steps):
        if self.tail:
            return self.give(n, self.value(n), steps)
        steps.unknown(n)  # a pattern on a line of its own does nothing: often text of another language

    def step_comment(self, n, steps):
        self.r.cover(*self.r.span(n))

    def step_empty_statement(self, n, steps):
        self.r.cover(*self.r.span(n))

    def step_heredoc_body(self, n, steps):
        pass  # said where the text begins

    def step_binary(self, n, steps):
        a, b, op = self.part(n, "left"), self.part(n, "right"), self.op(n)
        if a is None or b is None:
            return steps.unknown(n)
        acts = ("call", "return", "assignment", "operator_assignment", "next", "break", "yield")
        right = self.bare_node(b)
        if op in ("and", "or", "&&", "||") and (right.type in acts and not (right.type == "call" and (self.asks(right) or not self.does(right))) or a.type in ("assignment", "operator_assignment")):
            # "a or b" on its own line: b is only run depending on a.
            either = op in ("or", "||")
            if a.type in ("assignment", "operator_assignment"):
                self.step(a, steps)
                test = self.target(self.part(a, "left"))
                label = P("If {0} is not set" if either else "If {0} is set", test)
            else:
                label = P("If {0}", negated_test(self.test(a)) if either else self.test(a))
            steps.add("Check", label, n, b)
            with steps.inside(label):
                return self.step(b, steps, self.tail if self.tail == "return" else None)
        if op == "<<":
            if a.type == "global_variable" and self.text(a) in ("$stdout", "$stderr"):
                words = "Write {0} without starting a new line" if self.text(a) == "$stdout" else "Write to the error stream {0}"
                return steps.add("Action", P(words, self.value(b)), n)
            x = a
            parts = [b]
            while x.type == "binary" and self.op(x) == "<<":
                parts.append(self.part(x, "right"))
                x = self.part(x, "left")
            of = self.side(x)
            steps.add("Action", P("Add {1} to the end of {0}", of, listed(self.values(parts[::-1]))), n)
            if self.value_used():  # "<<" gives back what was added to
                steps.add("Return", self.given_words(of, self.tail), n)
            return
        if self.tail:
            return self.give(n, self.value(n), steps)
        steps.add("Action", as_step(self.say(n)), n)

    def does(self, n):
        """Whether a call on the right of "or" is something done, not just a value."""
        if n.type != "call":
            return True
        on, name, args = self.called(n)
        word = self.text(name) if name is not None else ""
        return on is None and (bool(args) or word.endswith("!")) or word.endswith("!") or self.effect_only(n)

    def step_identifier(self, n, steps):
        word = self.text(n)
        if not self.is_local(n) and word not in self.own_names and self.declaration(n, word, [], None, steps):
            return
        said = self.say(n)
        if self.tail and not isinstance(said, Act):
            return self.give(n, self.value(n), steps)
        steps.add("Action", as_step(said), n)

    def step_super(self, n, steps):
        if self.tail:
            return self.give(n, self.super_call(None), steps)
        steps.add("Action", self.super_step(None), n)

    def step_yield(self, n, steps):
        if self.tail:
            return self.give(n, self.value(n), steps)
        inner = self.kids(n)
        args = self.kids(inner[0]) if inner and inner[0].type == "argument_list" else inner
        given = listed(self.values(args))
        steps.add("Action", P("Run the function handed over, giving it {0}", given) if given else P("Run the function handed over"), n)

    def step_assignment(self, n, steps):
        left, right = self.part(n, "left"), self.part(n, "right")
        if left is None or right is None:
            return steps.unknown(n)
        own = left.type != "identifier" and left.type != "left_assignment_list"
        tag = "Action" if own else "Prepare"
        if n.type == "assignment" and left.type in ("constant", "scope_resolution") and self.struct(n, steps):
            return
        if right.type in ("if", "unless", "case", "case_match", "begin") and (n.type == "assignment" or self.op(n) == "||="):
            chosen = right.type in ("case", "case_match")
            subject = self.part(right, "value") if chosen else None
            words = P("the outcome of the case chosen below using {0}", self.side(subject)) if subject is not None else P("the outcome of the steps below")
            words = P("Set {0} to {1}" if n.type == "assignment" else "If {0} is not set, set it to {1}", self.target(left), words)
            steps.add(tag, words, n, right)
            with steps.inside():
                self.step(right, steps, "outcome")
        elif n.type == "assignment" and right.type == "lambda" and self.lines(right) > 1:
            steps.add(tag, P("Set {0} to {1}", self.target(left), self.value(right)), n)
        else:
            steps.add(tag, self.change(n), n)
        # The last line of a method also gives back what was stored.
        if self.tail == "return":
            target = self.target(left) if left.type != "left_assignment_list" else listed(self.target(c) for c in self.kids(left))
            steps.add("Return", P("Return {0}", target), n)
        elif self.tail:
            steps.add("Return", self.given_words(self.target(left), self.tail), n)

    step_operator_assignment = step_assignment

    def struct(self, n, steps):
        """Point = Struct.new(:x, :y): a class made in one line."""
        left, right = self.part(n, "left"), self.part(n, "right")
        if right.type != "call":
            return False
        on, name, args = self.called(right)
        if on is None or name is None or self.text(on) != "Struct" or self.text(name) != "new":
            return False
        fields = [a for a in args if a.type == "simple_symbol"]
        extra = [a for a in args if a.type != "simple_symbol"]
        if not fields or any(a.type != "pair" or self.text(self.part(a, "key")) != "keyword_init" for a in extra):
            return False
        full = self.text(left)
        names = [self.text(a)[1:] for a in fields]
        usr = self.r.type(full, n, [(f, "", a) for f, a in zip(names, fields)], self.remark(n))
        self.classes[full] = usr
        self.attrs[full] = set(names)
        block = self.part(right, "block")
        body = self.block_body(block) if block is not None else None
        steps.add("Prepare", P("Define {0}, a class whose objects hold {1}", full, listed(names)), n, self.lead(body))
        if body is not None:
            with steps.inside(), self.inside_class(full, usr, []):
                kept = self.cls, self.kind
                self.cls, self.kind = full, "class"
                self.statements(self.kids(body), steps)
                self.cls, self.kind = kept
        return True

    def step_call(self, n, steps):
        on, name, args = self.called(n)
        block = self.part(n, "block")
        word = self.text(name) if name is not None else "call"
        safe = on is not None and n.child_by_field_name("operator") is not None and self.op(n) == "&."
        mine = word in self.own_names
        if name is not None and name.type == "super" and block is None:
            if self.tail:
                return self.give(n, self.call(n), steps)
            given = self.values(args) if n.child_by_field_name("arguments") is not None else None
            return steps.add("Action", self.super_step(given), n)
        if on is None and not mine and self.declaration(n, word, args, block, steps):
            return
        if block is not None and on is None and word in ("lambda", "proc") and not mine and not args and self.value_used():
            return self.give(n, self.value(n), steps)
        if block is not None and self.block_statement(n, on, word, args, block, steps):
            return
        if on is not None and word == "freeze" and not args and not mine and not self.tail:
            return steps.add("Action", P("Make {0} impossible to change", self.receiver(on)), n)
        if safe:
            label = P("If {0} is set", self.side(on))
            steps.add("Check", label, n)
            with steps.inside(label):
                plain = self.method_call(on, self.side(on), word, args, None, None, True)
                return steps.add("Action", as_step(plain if plain is not None else call(word, self.side(on), self.values(args))), n)
        if on is None and not mine and block is None:
            if word == "raise":
                text = self.raises(self.error(args), steps) if args else P("Rethrow the current exception")
                return steps.add("Exit", text, n)
            if word == "require" and len(args) == 1:
                return steps.add("Prepare", P("Use the module {0}", self.say(args[0])), n)
            if word == "require_relative" and len(args) == 1:
                return steps.add("Prepare", P("Bring in the module {0}, kept in another file", self.say(args[0])), n)
            if word == "autoload" and len(args) == 2:
                return steps.add("Prepare", P("Load {0} from the file {1} when it is first needed", self.say(args[0]), self.say(args[1])), n)
            if word == "throw" and args:
                return steps.add("Exit", P("Jump to the end of the part that catches {0}", listed(self.values(args))), n)
        # A block whose value nobody is known to use: only a plain value is said to be given back, not a call.
        used = self.value_used()
        if used and block is None and not self.effect_only(n):
            return self.give(n, self.value(n), steps)
        if used and block is not None and on is not None and word in (*BLOCK_VALUES, "reduce", "inject", "new"):
            return self.give(n, self.value(n), steps)
        if on is not None and block is None and word in ("map!", "select!", "reject!") and args and args[0].type == "block_argument":
            words = {"map!": "Replace each item of {0} by what {1} gives for it", "select!": "Keep in {0} only the items that pass {1}", "reject!": "Remove from {0} the items that pass {1}"}[word]
            return steps.add("Action", P(words, self.side(on), self.say(args[0])), n)
        steps.add("Action", self.done(n), n)

    def declaration(self, n, word, args, block, steps):
        """The calls that say something about the class itself."""
        if block is not None:
            return False
        symbols = bool(args) and all(a.type in ("simple_symbol", "string") for a in args)
        names = [self.say(a)[1:] if a.type == "simple_symbol" else self.say(a) for a in args] if symbols else []
        if word in ("attr_reader", "attr_writer", "attr_accessor") and symbols and self.cls:
            words = {"attr_reader": "Let other code read {0}", "attr_writer": "Let other code change {0}", "attr_accessor": "Let other code read and change {0}"}[word]
            steps.add("Prepare", P(words, listed(names)), n)
            return True
        if word in ("private", "protected", "public", "module_function"):
            alone = {"private": "The functions below are only for use inside this class", "protected": "The functions below are only for this class and the classes based on it",
                     "public": "The functions below can be used from anywhere", "module_function": "The functions below can also be called on the module itself"}
            with_names = {"private": "Let only this class use {0}", "protected": "Let only this class and the classes based on it use {0}",
                          "public": "Let all code use {0}", "module_function": "Let {0} also be called on the module itself"}
            if not args:
                self.hidden = word in ("private", "protected")
                steps.add("Prepare", P(alone[word]), n)
                return True
            if symbols:
                steps.add("Prepare", P(with_names[word], listed(names)), n)
                return True
            if len(args) == 1 and args[0].type in ("method", "singleton_method"):
                steps.add("Prepare", P(with_names[word], P("the function defined here")), n, args[0])
                with steps.inside():
                    self.step(args[0], steps)
                return True
            return False
        if word == "alias_method" and len(args) == 2 and symbols:
            steps.add("Prepare", P("Give the function {1} the second name {0}", *(self.text(a).strip(":\"'") for a in args)), n)
            return True
        if word == "extend" and len(args) == 1 and args[0].type == "self":
            steps.add("Prepare", P("The functions below can also be called on the module itself"), n)
            return True
        if word in ("include", "extend", "prepend") and args and all(a.type in ("constant", "scope_resolution", "self") for a in args):
            what = listed(self.say(a) for a in args)
            words = {"include": "Include what the module {0} offers", "extend": "Add what the module {0} offers to this object itself",
                     "prepend": "Include what the module {0} offers, ahead of this class’s own functions"}[word]
            steps.add("Prepare", P(words, what), n)
            return True
        return False

    def block_statement(self, n, on, word, args, block, steps):
        """A call that is handed a block, as a step of its own."""
        body = self.block_body(block)
        params = self.block_parameters(block)
        name = listed(params)
        loop = label = None
        kept = len(self.r.later)
        mine = word in self.own_names
        of = self.receiver(on) if on is not None else None
        first = params[0] if params else P("each item")
        if on is None and word == "loop" and not args and not mine:
            loop = P("Repeat forever")
        elif on is not None and not mine and word == "times" and not args:
            loop = P("Repeat {0} times, counting with {1} from 0", closed(of), name) if params else P("Repeat {0} times", closed(of))
        elif on is not None and not mine and word in ("each", "each_entry", "each_line") and not args:
            if word == "each_line":
                loop = P("For each line {0} of {1}", first, of)
            else:
                loop = P("For each {0} in {1}", name or P("item"), of)
        elif on is not None and not mine and word == "reverse_each" and not args:
            loop = P("For each {0} in {1}, from last to first", name or P("item"), of)
        elif on is not None and not mine and word == "each_with_index" and not args and len(params) == 2:
            loop = P("For each {1} in {2}, in order, with its position {0}", params[1], params[0], of)
        elif on is not None and not mine and word == "each_with_object" and len(args) == 1 and len(params) == 2:
            loop = P("For each {0} in {1}, collecting into {2}, which starts as {3}", params[0], of, params[1], self.bracketed(args[0]))
        elif on is not None and not mine and word == "each_pair" and len(params) == 2 and not args:
            loop = P("For each key {0} of {2}, with its value {1}", params[0], params[1], of)
        elif on is not None and not mine and word == "each_key" and not args:
            loop = P("For each key {0} of {1}", first, of)
        elif on is not None and not mine and word == "each_value" and not args:
            loop = P("For each {0} in {1}", name or P("value"), of)
        elif on is not None and not mine and word in ("upto", "downto") and len(args) == 1:
            words = "For each {0} from {1} to {2}" if word == "upto" else "For each {0} from {1} down to {2}"
            loop = P(words, name or P("number"), closed(of), self.bracketed(args[0]))
        if loop is not None:
            steps.add("Loop", loop, n, self.lead(body))
            self.block_rows(body, steps, loop, "loop", None)
            if word == "each_with_object" and self.value_used():  # it gives back what was collected into
                steps.add("Return", self.given_words(params[1], self.tail), (self.r.span(n)[1],) * 2)
            return True
        value_block = word in BLOCK_VALUES or word in ("reduce", "inject", "lambda", "proc", "new", "define_method")
        if on is None and word == "define_method" and len(args) == 1 and self.cls:
            called = self.text(args[0])[1:] if args[0].type == "simple_symbol" else None
            label = P("Define the function {0}", called) if called else P("Define a function named by {0}", self.say(args[0]))
            steps.add("Prepare", label, n, self.lead(body))
            self.block_rows(body, steps, label, None, "return", name)
            return True
        if on is None and word == "catch" and len(args) <= 1 and not mine:
            label = P("Do the steps below; a jump to {0} ends them", self.say(args[0])) if args else P("Do the steps below as one group")
            steps.add("Try", label, n, self.lead(body))
            self.block_rows(body, steps, label, None, None)
            return True
        if value_block or body is None or self.lines(block) == 1 and len(self.kids(body)) < 2 and not args and on is not None:
            del self.r.later[kept:]  # it is put into words once more, as a value
            return False
        # Any other block: the call is made, and is handed the steps below to run when it chooses.
        values = self.values(args)
        what = call(word, self.receiver(on) if on is not None else None, values)
        step = P("Return {0}", what) if self.tail == "return" else P(CALLS[what.key], *what.parts)
        label = P("{0}, handing it the steps below, which are given {1}", step, name) if params else P("{0}, handing it the steps below", step)
        steps.add("Return" if self.tail == "return" else "Action", label, n, self.lead(body))
        self.block_rows(body, steps, P("The function handed to {0}", word), None, ("give", word))
        return True

    def lead(self, body):
        """Where the steps under a label begin. The part that holds them may start on the line of the label itself."""
        if body is None or body.type not in BODIES or body.type in ("parenthesized_statements", "begin"):
            return body
        return next(iter(self.kids(body)), body)

    def block_rows(self, body, steps, label, kind, tail, given=None):
        if body is None:
            return
        with steps.inside(label):
            if not self.kids(body):
                return steps.add("Prepare", P("Do nothing here"), body)
            places = self.places
            self.places = [*places, "loop"] if kind == "loop" else [("block", tail[1] if isinstance(tail, tuple) else None)]
            if given:
                steps.add("Prepare", P("It is given {0}", given), body)
            self.rescuing(body, steps, tail)
            self.places = places

    # ---- Choices and loops ----
    def nested(self, label, body, steps, kind=None):
        """The steps under a label; `body` may be missing."""
        with steps.inside(label):
            nodes = self.kids(body) if body is not None else []
            if not nodes:
                if body is not None:
                    steps.add("Prepare", P("Do nothing here"), body)
                return
            if kind:
                with self.place(kind):
                    self.statements(nodes, steps, self.tail if kind != "loop" else None)
            else:
                self.statements(nodes, steps, self.tail)

    def is_start(self, n):
        """__FILE__ == $0: what runs only when the file itself is started."""
        text = " ".join(self.text(n).split())
        return text in ("__FILE__ == $0", "__FILE__ == $PROGRAM_NAME", "$0 == __FILE__", "$PROGRAM_NAME == __FILE__")

    def step_if(self, n, steps, negated=False):
        condition = self.part(n, "condition")
        if not negated and self.is_start(condition):
            label = P("If this file is started directly")
        else:
            label = P("If {0}", negated_test(self.test(condition)) if negated else self.test(condition))
        body = self.part(n, "consequence")
        steps.add("Check", label, n, self.lead(body))
        self.nested(label, body, steps)
        at = self.part(n, "alternative")
        while at is not None:
            if at.type == "elsif":
                label = P("Otherwise, if {0}", self.test(self.part(at, "condition")))
                body = self.part(at, "consequence")
                steps.add("Else", label, at, self.lead(body), test=True)
                self.nested(label, body, steps)
                at = self.part(at, "alternative")
            else:
                label = P("Otherwise")
                steps.add("Else", label, at, self.lead(self.kids(at)[0] if self.kids(at) else None))
                self.nested(label, at, steps)
                at = None

    def step_unless(self, n, steps):
        self.step_if(n, steps, True)

    def modifier(self, n, steps, negated=False):
        condition, body = self.part(n, "condition"), self.part(n, "body")
        if condition is None or body is None:
            return steps.unknown(n)
        if not negated and self.is_start(condition):
            label = P("If this file is started directly")
        else:
            label = P("If {0}", negated_test(self.test(condition)) if negated else self.test(condition))
        steps.add("Check", label, n)
        with steps.inside(label):
            self.step(body, steps, self.tail)

    step_if_modifier = modifier

    def step_unless_modifier(self, n, steps):
        self.modifier(n, steps, True)

    def step_while(self, n, steps, until=False):
        test, body = self.part(n, "condition"), self.part(n, "body")
        if test.type == "true" and not until:
            label = P("Repeat forever")
        else:
            label = P("Repeat until {0}" if until else "Repeat while {0}", self.test(test))
        steps.add("Loop", label, n, self.lead(body))
        self.nested(label, body, steps, "loop")

    def step_until(self, n, steps):
        self.step_while(n, steps, True)

    def step_while_modifier(self, n, steps, until=False):
        test, body = self.part(n, "condition"), self.part(n, "body")
        if test is None or body is None:
            return steps.unknown(n)
        if body.type == "begin":  # begin … end while: the steps run once before the test
            label = P("Do the following, then repeat until {0}" if until else "Do the following, then repeat while {0}", self.test(test))
            steps.add("Loop", label, n, self.lead(body))
            self.r.cover(self.r.span(body)[1], self.r.span(test)[1])
            with steps.inside(label), self.place("loop"):
                self.rescuing(body, steps, None)
            return
        label = P("Repeat until {0}" if until else "Repeat while {0}", self.test(test))
        steps.add("Loop", label, n)
        with steps.inside(label), self.place("loop"):
            self.step(body, steps)

    def step_until_modifier(self, n, steps):
        self.step_while_modifier(n, steps, True)

    def step_for(self, n, steps):
        pattern, value, body = self.part(n, "pattern"), self.part(n, "value"), self.part(n, "body")
        of = self.kids(value)[0]
        names = listed(self.text(c) for c in self.kids(pattern)) if pattern.type == "left_assignment_list" else self.text(pattern)
        label = P("For each {0} in {1}", names, self.side(of))
        steps.add("Loop", label, n, self.lead(body))
        self.nested(label, body, steps, "loop")

    def is_class(self, n):
        """A name written like a class (Array, Errno::ENOENT is not told apart from a fixed value)."""
        if n.type not in ("constant", "scope_resolution"):
            return False
        last = self.text(n).split("::")[-1]
        return last[:1].isupper() and any(c.islower() for c in last)

    def step_case(self, n, steps):
        subject = self.part(n, "value")
        whens = [c for c in self.kids(n) if c.type == "when"]
        first = whens[0] if whens else None
        steps.add("Branch", P("Choose a case using {0}", self.side(subject)) if subject is not None else P("Choose the first case that holds"), n, self.lead(first))
        with steps.inside():
            for c in self.kids(n):
                if c.type == "when":
                    patterns = [self.kids(p)[0] for p in c.children_by_field_name("pattern")]
                    body = self.part(c, "body")
                    said = []
                    kinds = [p for p in patterns if subject is not None and self.is_class(p)]
                    if kinds:
                        of = self.side(subject)
                        said.append(P("{0} is a kind of {1}", of, self.either(self.value(p) for p in kinds)))
                        for p in patterns:
                            if p in kinds:
                                continue
                            if p.type == "nil":
                                said.append(P("{0} is nothing (nil)", of))
                            elif p.type == "splat_argument":
                                said.append(P("{0} fits the case {1}", of, P("any of {0}", self.side(self.kids(p)[0]))))
                            else:
                                said.append(P("{0} fits the case {1}", of, self.value(p)))
                        patterns = []
                    for p in patterns:
                        if subject is None:
                            said.append(self.test(p, True))
                        elif p.type == "splat_argument":
                            said.append(P("any of {0}", self.side(self.kids(p)[0])))
                        else:
                            said.append(self.value(p))
                    label = P("Case {0}", self.either(said))
                    steps.add("Case", label, c, self.lead(body))
                    self.case_body(label, body, steps)
                elif c.type == "else":
                    label = P("If no case matches")
                    steps.add("Case", label, c, self.lead(self.kids(c)[0] if self.kids(c) else None))
                    self.case_body(label, c, steps)
                elif c != subject:
                    steps.unknown(c)

    def case_body(self, label, body, steps):
        if body is None:
            return
        with steps.inside(label):
            self.statements(self.kids(body), steps, self.tail)

    def step_case_match(self, n, steps):
        subject = self.part(n, "value")
        clauses = [c for c in self.kids(n) if c != subject]
        steps.add("Branch", P("Choose a case using {0}", self.side(subject)), n, self.lead(clauses[0] if clauses else None))
        with steps.inside():
            for c in clauses:
                if c.type == "in_clause":
                    pattern, guard, body = self.part(c, "pattern"), self.part(c, "guard"), self.part(c, "body")
                    text = self.value(pattern) if pattern.type in ("integer", "float", "string", "nil", "true", "false", "simple_symbol", "constant") else P("the pattern {0}", code(self.text(pattern)))
                    if guard is not None:
                        test = self.test(self.part(guard, "condition"))
                        label = P("Case {0}, if {1}", text, negated_test(test) if guard.type == "unless_guard" else test)
                    else:
                        label = P("Case {0}", text)
                    steps.add("Case", label, c, self.lead(body))
                    self.case_body(label, body, steps)
                elif c.type == "else":
                    label = P("If no case matches")
                    steps.add("Case", label, c, self.lead(self.kids(c)[0] if self.kids(c) else None))
                    self.case_body(label, c, steps)
                else:
                    steps.unknown(c)

    def step_match_pattern(self, n, steps):
        pattern = self.part(n, "pattern")
        steps.add("Prepare", P("Take {0} apart by the pattern {1}, raising an error if it does not fit", self.side(self.part(n, "value")), code(self.text(pattern))), n)

    # ---- Errors ----
    def rescuing(self, n, steps, tail=None):
        """A body that may end in rescue, else and ensure parts."""
        kids = self.kids(n)
        handlers = [c for c in kids if c.type in ("rescue", "else", "ensure")]
        if n.type == "else" or not any(c.type in ("rescue", "ensure") for c in handlers):
            return self.statements(kids, steps, tail)
        main = kids[: kids.index(handlers[0])]
        rescued = any(c.type == "rescue" for c in handlers)
        has_else = any(c.type == "else" for c in handlers)
        if main:
            steps.add("Try", P("Try the following steps"), n if n.type == "begin" else main[0], main[0])
            with steps.inside():
                if rescued:
                    with self.place("try"):
                        self.statements(main, steps, None if has_else else tail)
                else:
                    self.statements(main, steps, tail)
        else:
            steps.add("Try", P("Try the following steps"), n if n.type == "begin" else handlers[0], handlers[0])
        for c in handlers:
            body = self.part(c, "body") if c.type == "rescue" else c
            if c.type == "rescue":
                kinds = self.part(c, "exceptions")
                error = self.either([self.say(k) for k in self.kids(kinds)]) if kinds is not None else None
                variable = self.part(c, "variable")
                name = self.text(self.kids(variable)[0]) if variable is not None and self.kids(variable) else None
                what = error or P("an error")
                label = (P("If the preceding steps raise {0} (called {1}), handle it here", what, name) if name
                         else P("If the preceding steps raise {0}, handle it here", what))
                steps.add("Catch", label, c, self.lead(body))
                self.nested_tail(label, body, steps, tail)
            elif c.type == "else":
                label = P("If there was no error")
                steps.add("Check", label, c, self.lead(self.kids(c)[0] if self.kids(c) else None))
                self.nested_tail(label, c, steps, tail)
            else:
                steps.add("Prepare", P("Whatever happened above, finish with these steps"), c, self.lead(self.kids(c)[0] if self.kids(c) else None))
                with steps.inside():
                    self.statements(self.kids(c), steps)

    def nested_tail(self, label, body, steps, tail):
        with steps.inside(label):
            nodes = self.kids(body) if body is not None else []
            if not nodes:
                if tail == "return":
                    steps.add("Return", P("Return {0}", P("nothing (nil)")), body if body is not None else (steps.rows[-1]["line"],) * 2)
                return
            self.statements(nodes, steps, tail)

    def step_begin(self, n, steps):
        if any(c.type in ("rescue", "ensure") for c in self.kids(n)):
            return self.rescuing(n, steps, self.tail)
        kids = self.kids(n)
        steps.add("Prepare", P("Do the steps below as one group"), n, self.lead(kids[0] if kids else None))
        with steps.inside():
            self.statements(kids, steps, self.tail)

    def step_parenthesized_statements(self, n, steps):
        kids = self.kids(n)
        if len(kids) == 1:
            return self.step(kids[0], steps, self.tail)
        self.statements(kids, steps, self.tail)

    def step_rescue_modifier(self, n, steps):
        body, handler = self.part(n, "body"), self.part(n, "handler")
        if body is None or handler is None:
            return steps.unknown(n)
        steps.add("Try", P("Try the following steps"), n)
        with steps.inside(), self.place("try"):
            self.step(body, steps, self.tail)
        label = P("If the preceding steps raise {0}, handle it here", P("an error"))
        steps.add("Catch", label, n)
        with steps.inside(label):
            self.step(handler, steps, self.tail)

    def say_rescue_modifier(self, n):
        body, handler = self.part(n, "body"), self.part(n, "handler")
        return P("{0}, or {1} if that raises an error", self.bracketed(body), self.bracketed(handler))

    # ---- A choice or a guarded group used as a value ----
    def only_value(self, body):
        """The one plain value a branch holds, or None."""
        nodes = self.kids(body) if body is not None else []
        if len(nodes) != 1 or self.lines(nodes[0]) != 1:
            return None
        n = nodes[0]
        return n if n.type in PLAIN_VALUES or n.type == "call" and n.child_by_field_name("block") is None and not self.effect_only(n) else None

    def later_steps(self, n):
        self.r.apart(n, lambda steps: self.shown(n, steps))
        return P("the outcome of the steps below")

    def shown(self, n, steps):
        places, self.places = self.places, []
        with steps.inside():
            self.step(n, steps, "outcome")
        self.places = places

    def say_if(self, n):
        other = self.part(n, "alternative")
        a = self.only_value(self.part(n, "consequence"))
        b = self.only_value(other) if other is not None and other.type == "else" else None
        if a is None or b is None:
            return self.later_steps(n)
        if n.type == "unless":
            a, b = b, a
        return self.choose(self.part(n, "condition"), a, b)

    say_unless = say_if

    def say_case(self, n):
        return self.later_steps(n)

    say_case_match = say_begin = say_case

    def say_if_modifier(self, n):
        condition, body = self.part(n, "condition"), self.part(n, "body")
        test = self.test(condition)
        if n.type == "unless_modifier":
            test = negated_test(test)
        return P("{0} if {1}, otherwise {2}", closed(whether(self.side(body), MORE_TESTS)), test, P("nothing (nil)"))

    say_unless_modifier = say_if_modifier

    # ---- Leaving ----
    def returned(self, n):
        inner = self.kids(n)
        values = self.kids(inner[0]) if inner and inner[0].type == "argument_list" else inner
        if not values:
            return None
        return self.value(values[0]) if len(values) == 1 else listed(self.values(values))

    def step_return(self, n, steps):
        value = self.returned(n)
        if isinstance(value, Act):  # "return warn(...)": it is done, then the function is left
            steps.add("Action", as_step(value), n)
            value = None
        steps.add("Return", P("Return {0}", value) if value else P("Leave this function"), n)

    def step_next(self, n, steps):
        value = self.returned(n)
        place = self.places[-1] if self.places else None
        if isinstance(place, tuple):
            if value:
                return steps.add("Exit", P("Give back {0} from the function handed to {1}", value, place[1] or "it"), n)
            return steps.add("Exit", P("Leave the function handed to {0}", place[1] or "it"), n)
        if value:
            return steps.add("Exit", P("Skip to the next loop round, giving {0}", value), n)
        steps.add("Exit", P("Skip to the next loop round"), n)

    def step_break(self, n, steps):
        value = self.returned(n)
        place = self.places[-1] if self.places else None
        if isinstance(place, tuple):
            name = place[1] or "it"
            return steps.add("Exit", P("Leave the call of {0}, which gives {1}", name, value) if value else P("Leave the call of {0}", name), n)
        steps.add("Exit", P("Leave the loop, giving {0}", value) if value else P("Leave the loop"), n)

    def step_redo(self, n, steps):
        steps.add("Exit", P("Start this loop round again"), n)

    def step_retry(self, n, steps):
        steps.add("Exit", P("Go back and try the steps again"), n)

    def step_alias(self, n, steps):
        new_name, old = self.part(n, "name"), self.part(n, "alias")
        steps.add("Prepare", P("Give the function {1} the second name {0}", self.text(new_name).lstrip(":"), self.text(old).lstrip(":")), n)

    def step_undef(self, n, steps):
        steps.add("Prepare", P("Remove the function {0}", listed(self.text(c).lstrip(":") for c in self.kids(n))), n)

    def step_begin_block(self, n, steps):
        self.wrapped(n, steps, P("Before anything else, do these steps"))

    def step_end_block(self, n, steps):
        self.wrapped(n, steps, P("When the program ends, do these steps"))

    def wrapped(self, n, steps, label):
        kids = self.kids(n)
        steps.add("Prepare", label, n, self.lead(kids[0] if kids else None))
        with steps.inside(label):
            self.statements(kids, steps)

    def step_uninterpreted(self, n, steps):
        steps.add("Prepare", P("What follows is not code; the program can read it as data"), n)

    # ---- Definitions ----
    def params(self, n):
        out = []
        for c in self.kids(n):
            name = c.child_by_field_name("name")
            kind = c.type
            if kind == "identifier":
                out.append(self.text(c))
            elif kind == "optional_parameter":
                out.append(P("{0} (default {1})", self.text(name), self.value(self.part(c, "value"))))
            elif kind == "splat_parameter":
                out.append(P("any further {0}", self.text(name)) if name is not None else P("any further values"))
            elif kind == "hash_splat_parameter":
                out.append(P("any further named values {0}", self.text(name)) if name is not None else P("any further named values"))
            elif kind == "keyword_parameter":
                value = self.part(c, "value")
                out.append(P("{0} (given by name, default {1})", self.text(name), self.value(value)) if value is not None else P("{0} (given by name)", self.text(name)))
            elif kind == "block_parameter":
                out.append(P("a function (called {0})", self.text(name)) if name is not None else P("a function"))
            elif kind == "destructured_parameter":
                out.append(P("({0})", listed(self.params(c))))
            elif kind == "forward_parameter":
                out.append(P("any further values"))
            elif kind == "hash_splat_nil":
                out.append(P("no named values"))
            else:
                out.append(self.r.unknown(c))
        return out

    def say_forward_argument(self, n):
        return P("any further values")

    def remark(self, n):
        at = n.prev_sibling
        if at is None and n.parent is not None and n.parent.type == "body_statement":
            at = n.parent.prev_sibling
        parts, row = [], n.start_point.row
        while at is not None and at.type == "comment" and at.end_point.row >= row - 1:
            before = at.prev_sibling
            if before is not None and before.end_point.row == at.start_point.row and before.type != "comment":
                break
            text = self.text(at)
            if re.match(r"#!|#\s*(?:frozen_string_literal|encoding|warn_indent|shareable_constant_value|-\*-|rubocop:|:nodoc:|typed:)|=begin", text):
                break
            parts.insert(0, text)
            row, at = at.start_point.row, before
        return self.clean("\n".join(parts))

    def full(self, name):
        return f"{self.cls}.{name}" if self.cls else name

    def define(self, n, steps, at_name, own):
        """A method: a step where it is defined, and a record with its own steps."""
        body = self.part(n, "body")
        given = self.part(n, "parameters")
        if at_name == "initialize" and self.cls and not own:
            label = P("Define how a new {0} is set up", self.cls)
        elif own and self.hidden and n.type == "singleton_method":
            label = P("Define the function {0} of {1} itself, which all code can use", at_name, own)
        elif own:
            label = P("Define the function {0} of {1} itself", at_name, own)
        else:
            label = P("Define the function {0}", at_name)
        steps.add("Prepare", label, n, self.lead(body))
        full = f"{own}.{at_name}" if own else self.full(at_name)
        owner = self.classes.get(own or self.cls)
        inner = Steps(self.r, full, owner)
        kept = self.locals, self.places, self.given, self.owner, self.owner_name, self.tail, self.kind
        self.locals, self.places, self.owner, self.owner_name = self.scope(n), [], owner, (own or self.cls) if owner else None
        if own:
            self.kind = "own"  # inside it "self" is the class; a method defined in here is not the class's own
        params = self.params(given) if given is not None else []
        self.given = (at_name, bool(params))
        ignored = at_name == "initialize" or at_name.endswith("=") and at_name not in ("==", "<=", ">=", "===", "!=")
        tail = None if ignored else "return"
        endless = body is not None and body.type != "body_statement" and any(c.type == "=" for c in n.children)
        if body is not None:
            if endless:
                self.step(body, inner, tail)
            elif body.type == "body_statement":
                self.rescuing(body, inner, tail)
            else:
                self.step(body, inner, tail)
        record = self.r.function(full, n, inner, params, f"{full}({', '.join(params)})", self.remark(n), owner, body)
        self.separate.add(n.id)
        if body is not None:
            self.separate.add(body.id)
            self.trace(body, record, {})
        self.locals, self.places, self.given, self.owner, self.owner_name, self.tail, self.kind = kept

    def step_method(self, n, steps):
        name = self.part(n, "name")
        self.define(n, steps, self.text(name), self.cls if self.kind == "singleton" else None)

    def step_singleton_method(self, n, steps):
        name, of = self.part(n, "name"), self.part(n, "object")
        own = self.cls if of.type == "self" else "".join(self.text(of).split())
        if not own:
            own = "self"
        self.define(n, steps, self.text(name), own)

    def fields_of(self, body):
        """What the objects of a class hold: what attr_* names, and what "initialize" stores."""
        found = {}
        for c in self.kids(body) if body is not None else ():
            if c.type == "call" and c.child_by_field_name("receiver") is None:
                name = c.child_by_field_name("method")
                if name is not None and self.text(name) in ("attr_reader", "attr_writer", "attr_accessor"):
                    for a in self.arguments(c):
                        if a.type == "simple_symbol":
                            found.setdefault(self.text(a)[1:], a)
            elif c.type == "method" and c.child_by_field_name("name") is not None and self.text(c.child_by_field_name("name")) == "initialize":
                stack = [c]
                while stack:
                    x = stack.pop()
                    if x.type in ("assignment", "operator_assignment"):
                        left = x.child_by_field_name("left")
                        targets = left.named_children if left is not None and left.type == "left_assignment_list" else [left] if left is not None else []
                        for t in targets:
                            if t.type == "instance_variable":
                                found.setdefault(self.text(t)[1:], t)
                    stack.extend(x.named_children)
        return sorted(((name, "", node) for name, node in found.items()), key=lambda f: f[2].start_byte)

    def step_class(self, n, steps, module=False):
        name_node, body = self.part(n, "name"), self.part(n, "body")
        name = "".join(self.text(name_node).split())
        full = f"{self.cls}.{name}" if self.cls else name
        superclass = self.part(n, "superclass")
        base = self.kids(superclass)[0] if superclass is not None and self.kids(superclass) else None
        bases = [re.split(r"::", self.text(base))[-1]] if base is not None and base.type in ("constant", "scope_resolution") else []
        again = full in self.classes
        if not again:
            self.classes[full] = self.r.type(full, n, self.fields_of(body), self.remark(n), bases)
        usr = self.classes[full]
        if again:
            label = P("Add to the module {0}", name) if module else P("Add to the class {0}", name)
        elif module:
            label = P("Define the module {0}", name)
        else:
            label = P("Define the class {0}, based on {1}", name, self.say(base)) if base is not None else P("Define the class {0}", name)
        steps.add("Prepare", label, n, self.lead(body))
        self.separate.add(n.id)
        if body is None:
            return
        kept, hidden, self.hidden = (self.cls, self.kind, self.locals, self.places), self.hidden, False
        self.cls, self.kind, self.locals, self.places = full, "module" if module else "class", self.scope(n), []
        with steps.inside(), self.inside_class(full, usr, bases):
            self.rescuing(body, steps)
        self.cls, self.kind, self.locals, self.places = kept
        self.hidden = hidden

    def step_module(self, n, steps):
        self.step_class(n, steps, True)

    def step_singleton_class(self, n, steps):
        of, body = self.part(n, "value"), self.part(n, "body")
        if of.type != "self" or not self.cls:
            label = P("The following adds to {0} itself", self.side(of))
        else:
            label = P("The following belongs to the class {0} itself, not to each object", self.cls)
        steps.add("Prepare", label, n, self.lead(body))
        if body is None:
            return
        kept = self.kind
        self.kind = "singleton" if of.type == "self" and self.cls else self.kind
        with steps.inside():
            self.rescuing(body, steps)
        self.kind = kept

    # ---- Links ----
    def type_of(self, n, env):
        if n.type == "self":
            return self.owner_name
        if n.type in ("constant", "scope_resolution"):
            return "".join(self.text(n).split()).replace("::", ".")
        if n.type == "call":
            on, name = n.child_by_field_name("receiver"), n.child_by_field_name("method")
            if on is not None and name is not None and self.text(name) == "new" and on.type in ("constant", "scope_resolution"):
                return self.type_of(on, env)
            return None
        return env.get(self.text(n))

    def declares(self, n):
        if n.type != "assignment":
            return
        left, right = n.child_by_field_name("left"), n.child_by_field_name("right")
        if left is not None and right is not None and left.type in ("identifier", "instance_variable") and right.type == "call":
            kind = self.type_of(right, {})
            if kind:
                yield self.text(left), kind

    def wanted(self, n, env):
        if n.type == "identifier":
            name = self.text(n)
            return name, [f"{self.owner_name}.{name}", name] if self.owner_name else [name], 0
        on, name, args = self.called(n)
        if name is None:
            return None, [], 0
        word = self.text(name)
        if name.type == "super":
            return None, [], 0
        if on is None:
            return word, [f"{self.owner_name}.{word}", word] if self.owner_name else [word], len(args)
        if on.type == "self" and self.owner_name:
            return word, [f"{self.owner_name}.{word}"], len(args)
        kind = self.type_of(on, env)
        if not kind:
            return word, [], len(args)
        if word == "new":
            return kind, [f"{kind}.initialize"], len(args)
        return word, [f"{kind}.{word}"], len(args)

    def own_fields(self, n):
        if n.type == "instance_variable":
            yield self.text(n)[1:]

    def trace(self, body, record, env):
        """As in Common, but names may end in ? ! or =, and a name alone can be a call."""
        stack, calls, used = [body], [], set()
        while stack:
            n = stack.pop()
            if n.id in self.separate and n != body:
                continue
            if n.type == "call":
                calls.append(n)
            elif n.type == "identifier" and self.text(n) in self.own_names and not self.is_local(n) and n.parent.type not in ("call", "method", "singleton_method", "alias", "undef"):
                calls.append(n)
            for name, kind in self.declares(n):
                env.setdefault(name, kind)
            used.update(self.own_fields(n))
            stack.extend(reversed(n.named_children))
        seen = set()
        for n in calls:
            name, names, count = self.wanted(n, env)
            line = self.r.span(n)[0]
            if not name or not re.fullmatch(r"[\w.]+[?!=]?", name) or (name, line) in seen:
                continue
            seen.add((name, line))
            record["calls"].append(dict(name=name, line=line, usr=None, wanted=names, args=count))
        if record["owner"]:
            record["fieldRefs"] = sorted(f"{record['owner']}.{f}" for f in used)

    # ---- The file ----
    def survey(self, root):
        """One pass in the order of the file: the methods it defines, what classes let others read, and long texts."""
        begins, bodies, stack = [], [], [(root, None)]
        while stack:
            n, cls = stack.pop()
            kind = n.type
            if n.is_error or n.is_missing:
                self.broken.add(n.start_point.row)
            if kind in ("method", "singleton_method"):
                name = n.child_by_field_name("name")
                if name is not None:
                    self.own_names.add(self.text(name))
            elif kind in ("class", "module"):
                name = n.child_by_field_name("name")
                if name is not None:
                    own = "".join(self.text(name).split())
                    cls = f"{cls}.{own}" if cls else own
            elif kind == "heredoc_beginning":
                begins.append(n)
            elif kind == "heredoc_body":
                bodies.append(n)
            elif kind == "call" and n.child_by_field_name("receiver") is None and cls:
                name = n.child_by_field_name("method")
                if name is not None and self.text(name) in ("attr_reader", "attr_accessor"):
                    self.attrs.setdefault(cls, set()).update(self.text(a)[1:] for a in self.arguments(n) if a.type == "simple_symbol")
            if kind == "call" and n.child_by_field_name("method") is not None and self.text(n.child_by_field_name("method")).startswith("attr_"):
                self.own_names.update(self.text(a)[1:] for a in self.arguments(n) if a.type == "simple_symbol")
            stack.extend((c, cls) for c in reversed(n.children))
        if len(begins) == len(bodies):
            self.heredocs = {a.start_byte: b for a, b in zip(sorted(begins, key=lambda x: x.start_byte), sorted(bodies, key=lambda x: x.start_byte))}

    def long_texts(self):
        """The lines of a long text belong to the step where it begins."""
        ends = {}
        for start, body in self.used:
            line, last = start.start_point.row + 1, body.end_point.row + 1
            self.r.cover(body.start_point.row + 1, last)
            ends[line] = max(last, ends.get(line, 0))
        if not ends:
            return
        for f in self.r.functions:
            for row in f["rows"]:
                for line, last in ends.items():
                    if row["line"] <= line <= row["end"] < last:
                        row["end"] = last
                        f["end"] = max(f["end"], last)


def read(reading, root):
    ruby = Ruby(reading)
    ruby.survey(root)
    ruby.locals = ruby.scope(root)
    steps = Steps(reading, P("the program"))
    first = reading.code[0] if reading.code else ""
    shebang = first.startswith("#!")
    if shebang:
        steps.add("Prepare", P("Tells the system which program runs this file"), (1, 1))
    ruby.rescuing(root, steps)
    if steps.rows:
        start = shebang or bool(re.search(r"^\s*(?:if|unless)\s+(?:__FILE__\s*==\s*\$(?:0|PROGRAM_NAME)|\$(?:0|PROGRAM_NAME)\s*==\s*__FILE__)", "\n".join(reading.code), re.M))
        record = reading.top(steps, True, start)
        ruby.trace(root, record, {})
    ruby.long_texts()
