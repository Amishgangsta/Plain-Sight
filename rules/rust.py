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
"""Rust: from the parser's tree to everyday steps. A block, an if and a match are values in Rust, so what a block ends
with is said as what it gives; the parser leaves the inside of a macro unread, so it is read a second time by itself."""
import re
import grammars
from analyze_code import Steps
from phrases import P, Act, Phrase, THIS, UNARY, as_step, assign, binary, capital, closed, code, fitted, grouped, inside, item, listed, member, new, q, set_to, unary, whether, marked, may_change
from rules.common import Common

# Calls of a function that belongs to a type or module, by their full name without "std::".
KNOWN = {
    ("String::new", 0): "an empty text", ("String::from", 1): "{0} as text", ("Vec::new", 0): "an empty list", ("Vec::with_capacity", 1): "an empty list with room for {0} entries",
    ("HashMap::new", 0): "an empty lookup table", ("BTreeMap::new", 0): "an empty lookup table", ("HashSet::new", 0): "an empty set", ("BTreeSet::new", 0): "an empty set",
    ("Box::new", 1): "{0}, stored separately", ("Rc::new", 1): "{0}, ready to be shared", ("Arc::new", 1): "{0}, ready to be shared",
    ("PathBuf::from", 1): "the path {0}", ("Path::new", 1): "the path {0}", ("fs::read_to_string", 1): "all text in the file {0}", ("fs::read", 1): "the bytes in the file {0}",
    ("fs::remove_file", 1): "Delete the file {0}", ("fs::create_dir_all", 1): "Make the folder {0}", ("File::open", 1): "the file {0}, opened for reading",
    ("File::create", 1): "the file {0}, created anew for writing", ("process::exit", 1): "Stop the program with the code {0}", ("thread::sleep", 1): "Wait for {0}",
    ("cmp::max", 2): "the largest of {0} and {1}", ("cmp::min", 2): "the smallest of {0} and {1}", ("env::var", 1): "the system setting {0}",
    ("env::args", 0): "the values the program was started with", ("io::stdin", 0): "the keyboard input", ("io::stdout", 0): "the screen output",
    ("io::stderr", 0): "the error output",
}
# Methods everyone uses. {0} is what they are called on. A capital marks something done.
KNOWN_ON = {
    ("len", 0): "the length of {0}", ("is_empty", 0): "{0} is empty", ("contains", 1): "{0} contains {1}", ("contains_key", 1): "{0} has {1}",
    ("starts_with", 1): "{0} starts with {1}", ("ends_with", 1): "{0} ends with {1}", ("to_string", 0): "{0} as text", ("to_owned", 0): "a copy of {0}",
    ("clone", 0): "a copy of {0}", ("to_vec", 0): "{0} as a list", ("into", 0): "{0} converted to the type needed here",
    ("trim", 0): "{0} without spaces at the ends", ("to_lowercase", 0): "{0} in lower case", ("to_uppercase", 0): "{0} in capitals",
    ("split", 1): "{0} split at each {1}", ("split_whitespace", 0): "{0} split into words", ("lines", 0): "the lines of {0}", ("chars", 0): "the characters of {0}",
    ("as_bytes", 0): "{0} as bytes", ("replace", 2): "{0} with {1} replaced by {2}",
    ("iter", 0): "each item of {0}", ("into_iter", 0): "each item of {0}", ("iter_mut", 0): "each item of {0}, to be changed",
    ("enumerate", 0): "{0} with the position of each item", ("rev", 0): "{0} in reverse order", ("collect", 0): "{0}, collected together",
    ("sum", 0): "the total of {0}", ("count", 0): "the number of items in {0}", ("zip", 1): "{0} paired up with {1}",
    ("keys", 0): "the keys of {0}", ("values", 0): "the values in {0}", ("max", 1): "the largest of {0} and {1}", ("min", 1): "the smallest of {0} and {1}",
    ("is_some", 0): "{0} is set", ("is_none", 0): "{0} is not set", ("is_ok", 0): "{0} succeeded", ("is_err", 0): "{0} did not succeed",
    ("ok", 0): "{0}, or nothing if that fails", ("ok_or", 1): "{0}, or the error {1} if it is missing",
    ("unwrap", 0): "{0}, stopping the program if that fails", ("expect", 1): "{0}, stopping the program with the message {1} if that fails",
    ("unwrap_or", 1): "{0} or, if there is no value, {1}", ("unwrap_or_default", 0): "{0} or, if there is no value, the empty value",
    ("unwrap_or_else", 1): "{0} or, if there is no value, what {1} gives", ("map_err", 1): "{0} with any error changed by {1}",
    ("and_then", 1): "{0} and then, if there is a value, {1}",
    ("push", 1): "Add {1} to the end of {0}", ("push_str", 1): "Add the text {1} to the end of {0}", ("clear", 0): "Empty {0}",
    ("insert", 1): "Put {1} into {0}", ("insert", 2): "Put {2} into {0} at {1}", ("extend", 1): "Put everything in {1} into {0}",
    ("extend_from_slice", 1): "Put everything in {1} into {0}", ("sort", 0): "Sort {0}", ("for_each", 1): "For each item of {0}, run {1}",
}
# These mean one thing on a series of items and another on a single value that may be missing.
SERIES = {("map", 1): "{0} with each item changed by {1}", ("filter", 1): "the items of {0} that pass {1}", ("any", 1): "whether any item of {0} passes {1}",
          ("all", 1): "whether every item of {0} passes {1}", ("find", 1): "the first item of {0} that passes {1}",
          ("position", 1): "the position of the first item of {0} that passes {1}", ("max", 0): "the largest of {0}", ("min", 0): "the smallest of {0}"}
SERIES_WORDS = ("each item of {0}", "{0} with each item changed by {1}", "the items of {0} that pass {1}", "the numbers from {0} to just before {1}", "the numbers from {0} to {1}")
IS_SERIES = re.compile(r"\.(?:iter|iter_mut|into_iter|chars|bytes|lines|split\w*|windows|chunks|keys|values|drain)(?:::<[^()]*>)?\(|^\([^()]*\.\.[^()]*(?:\([^()]*\))?\)")
# Yes-or-no wordings of Rust's own, which as a value need "whether" in front.
YES_NO = {"{0} is empty", "{0} succeeded", "{0} did not succeed", "{0} has a value"}
# What "?" does, by what the function around it gives back.
HANDS_ON = {"error": "{0}, handing any error on to the caller", "nothing": "{0}, leaving the function with nothing if it is missing",
            None: "{0}, leaving at once with the error or nothing if there is no value"}
STOPS = ("{0}, stopping the program if that fails", "{0}, stopping the program with the message {1} if that fails", *HANDS_ON.values())
# Words that need brackets when more words follow them.
HELD = (*STOPS, "{0}, lent", "{0}, lent to be changed", "{0}, or nothing if that fails", "{0}, or the error {1} if it is missing", "{0}, collected together", "{0}, collected into {1}",
        "{0} or, if there is no value, {1}", "{0} or, if there is no value, the empty value", "{0} converted to the type needed here")
FLOW = ("if_expression", "match_expression", "block", "unsafe_block", "loop_expression", "for_expression", "while_expression")
EFFECTS = ("println", "print", "eprintln", "eprint", "panic", "todo", "unreachable", "unimplemented", "assert", "assert_eq", "assert_ne", "debug_assert", "debug_assert_eq",
           "debug_assert_ne", "bail", "write", "writeln")
ITEMS = ("function_item", "struct_item", "enum_item", "impl_item", "trait_item", "mod_item", "union_item")
# Values that end in a list: words after them would seem to belong to its last entry.
LISTED = ("the list {0}", "a group with {0}", "a list that can grow, with {0}", "a new {0} using {1}", "{0}, holding {1}", "{0}, which keeps what it uses")
NUMBER = re.compile(r"[ui](?:8|16|32|64|128|size)|f(?:32|64)")
CAMEL = re.compile(r"[A-Z]\w*[a-z]\w*$|[A-Z]$")


def has_comma(text):
    if not isinstance(text, Phrase) or text.key == "({0})":
        return False
    return ", " in text.key and text.key != "{0}, {1}" or any(map(has_comma, text.parts))


def tidy(text):
    """A part with a comma in it gets brackets where more words follow, or it could not be told which words belong to it."""
    if not isinstance(text, Phrase):
        return text
    parts = []
    for i, part in enumerate(text.parts):
        part = tidy(part)
        after = text.key.partition("{%d}" % i)[2]
        if after and text.key != "({0})" and not after.startswith((". ", "; ", ": ", " (it may change later)")) and has_comma(part):
            part = P("({0})", part)
        parts.append(part)
    return type(text)(text.key, *parts) if any(a is not b for a, b in zip(parts, text.parts)) else text


class Rust(Common):
    DEFINITIONS = ITEMS
    CALLS = ("call_expression",)
    BLOCKS = ("block",)
    NOTHING = ()
    TEXTS = ()
    PLAIN = ("identifier", "integer_literal", "float_literal", "boolean_literal", "char_literal", "scoped_identifier")
    COMPOUND = (*Common.COMPOUND, "type_cast_expression", "range_expression", "closure_expression", "if_expression", "match_expression", "compound_assignment_expr")
    SELF = ("self",)
    KNOWN, KNOWN_ON = KNOWN, KNOWN_ON

    def __init__(self, reading):
        super().__init__(reading)
        self.modules = set()  # modules this file declares
        self.mode = None  # what the last value of a block is: "return", "value", "case" or nothing
        self.parsed = {}  # macro -> the values read inside it
        self.trees = []  # kept so that their nodes stay different from each other
        self.turbo = {}  # method name node -> the types written with ::<…>
        self.types_here = set()  # structures and choices this file defines
        self.setting = False  # reading the pattern of a "let", where "_" is a part that is thrown away

    # ---- Values ----
    plain = Common.plain
    say_integer_literal = say_float_literal = say_field_identifier = say_type_identifier = say_primitive_type = say_shorthand_field_identifier = plain
    say_crate = say_super = say_metavariable = plain
    say_generic_type = say_scoped_type_identifier = say_reference_type = say_array_type = say_tuple_type = say_unit_type = say_pointer_type = plain
    say_self = lambda self, n: THIS
    say_boolean_literal = lambda self, n: P("true") if self.text(n) == "true" else P("false")
    say_negative_literal = plain
    say_unit_expression = lambda self, n: P("nothing")

    def say_identifier(self, n):
        text = self.text(n)
        if text == "_":  # only ever on the left of "=": (x, _) = …
            return P("a part that is not kept")
        return P("nothing (None)") if text == "None" else text

    def say_scoped_identifier(self, n):
        return re.sub(r"::<.*>", "", self.text(n), flags=re.S)

    def say_generic_function(self, n):
        if self.text(self.part(n, "function")) == "None":
            return P("nothing (None)")
        return self.text(n)

    def quoted(self, n):
        """(the text between the quotation marks, what stands before them)."""
        found = re.match(r'([bcr]*)(#*)"(.*)"\2$', self.text(n), re.S)
        return (found[3], found[1]) if found else (self.text(n), "")

    def say_string_literal(self, n):
        text, before = self.quoted(n)
        if "\n" in text:
            text = re.sub(r"\\\n\s*", "", text)
        return P("the bytes {0}", q(text)) if "b" in before else q(text)

    say_raw_string_literal = say_string_literal

    def say_char_literal(self, n):
        text = self.text(n)
        return P("the byte {0}", q(text[2:-1])) if text.startswith("b") else q(text[1:-1])

    def side(self, n):
        text = super().side(n)
        return P("({0})", text) if getattr(text, "key", "") in HELD else text

    def bracketed(self, n):
        text = super().bracketed(n)
        return P("({0})", text) if getattr(text, "key", "") in HELD else text

    def value(self, n):
        text = super().value(n)
        asks = n.type == "macro_invocation" and self.text(self.part(n, "macro")) in ("cfg", "matches") and getattr(text, "key", "") != "the code {0}"
        if asks:
            return P("whether {0}", text)
        return text if getattr(text, "key", "") == "whether {0}" else whether(text, YES_NO)

    def whole(self, n):
        """A value that words follow, such as ", lent"."""
        text = self.bracketed(n)
        return P("({0})", text) if getattr(text, "key", "") in LISTED else text

    def say_field_expression(self, n):
        on, field = self.part(n, "value"), self.part(n, "field")
        if field.type == "integer_literal":
            return P("the part {0} of {1}", self.text(field), self.side(on))
        return member(self.text(field), self.side(on))

    def say_index_expression(self, n):
        kids = self.kids(n)
        if len(kids) != 2:
            return self.r.unknown(n)
        on, index = kids
        if index.type == "assignment_expression" and self.text(self.part(index, "left")) == "..":
            # a[..=b]: the parser reads "..=b" as ".." being set to b.
            return P("the part of {0} up to position {1}", self.side(on), self.side(self.part(index, "right")))
        if index.type == "range_expression":
            start, end, last = self.ends(index)
            of = self.side(on)
            if start and end:
                return P("the part of {0} from position {1} to {2}" if last else "the part of {0} from position {1} to just before {2}", of, self.side(start), self.side(end))
            if start:
                return P("the part of {0} from position {1} on", of, self.side(start))
            if end:
                return P("the part of {0} up to position {1}" if last else "the part of {0} before position {1}", of, self.side(end))
            return P("all of {0}", of)
        return item(self.say(index), self.side(on), index.type == "integer_literal")

    def ends(self, n):
        """(first, last, whether the last one is included) of a..b."""
        at = next(i for i, c in enumerate(n.children) if c.type in ("..", "..=", "..."))
        before, after = n.children[:at], n.children[at + 1 :]
        return before[0] if before else None, after[0] if after else None, n.children[at].type != ".."

    def say_range_expression(self, n):
        start, end, last = self.ends(n)
        if start and end:
            return P("the numbers from {0} to {1}" if last else "the numbers from {0} to just before {1}", self.side(start), self.side(end))
        if start:
            return P("from position {0} on", self.side(start))
        if end:
            return P("up to position {0}" if last else "before position {0}", self.side(end))
        return P("from start to end")

    def say_reference_expression(self, n):
        value = self.part(n, "value")
        words = "{0}, lent to be changed" if any(c.type == "mutable_specifier" for c in n.children) else "{0}, lent"
        held = value
        while held.type == "unary_expression" and self.text(held.children[0]) == "*":
            held = self.kids(held)[-1]
        if held is not value:
            return P(words, P("what {0} points to", self.bracketed(held)))
        return P(words, self.whole(value))

    def say_unary_expression(self, n):
        op, value = self.text(n.children[0]), self.kids(n)[-1]
        if op == "*":
            return P("what {0} points to", self.bracketed(value))
        if op == "!":
            kind = self.certain(value)
            if kind == "bool":
                return unary("not", self.test(value))
            if kind == "number" or n.parent is not None and n.parent.type == "binary_expression" and self.text(self.part(n.parent, "operator")) in ("+", "-", "*", "/", "%", "<<", ">>"):
                return unary("~", self.side(value))
            return P("the opposite of {0}", self.side(value))
        return unary(op, self.side(value))

    def certain(self, n):
        """"bool" or "number" when the value is certainly one; otherwise None."""
        while n.type == "parenthesized_expression" and self.kids(n):
            n = self.kids(n)[0]
        kind = n.type
        if kind == "boolean_literal":
            return "bool"
        if kind == "integer_literal":
            return "number"
        if kind == "binary_expression":
            op = self.text(self.part(n, "operator"))
            return "bool" if op in ("==", "!=", "<", ">", "<=", ">=", "&&", "||") else "number" if op in ("+", "-", "*", "/", "%", "<<", ">>") else None
        if kind == "unary_expression" and self.text(n.children[0]) == "!":
            return self.certain(self.kids(n)[-1])
        if kind == "type_cast_expression":
            return "number" if NUMBER.fullmatch(self.text(self.part(n, "type"))) else None
        if kind == "macro_invocation":
            return "bool" if self.text(self.part(n, "macro")) == "matches" else None
        if kind == "call_expression":
            f = self.part(n, "function")
            f = self.part(f, "function") if f.type == "generic_function" else f
            word = self.text(self.part(f, "field")) if f.type == "field_expression" else self.text(f).split("::")[-1]
            return "bool" if re.match(r"(?:is|has)_|contains|starts_with|ends_with", word) else None
        if kind == "field_expression" and self.part(n, "value").type == "self":
            return self.kind_of_type(self.fields.get(self.owner_name, {}).get(self.text(self.part(n, "field"))))
        if kind == "identifier":
            return self.declared(n)
        return None

    def kind_of_type(self, text):
        return "bool" if text == "bool" else "number" if text and NUMBER.fullmatch(text) else None

    def declared(self, n):
        """The kind of a name, when every place in this function that gives the name a value says the same."""
        name, around = self.text(n), n.parent
        while around is not None and around.type != "function_item":
            around = around.parent
        found, stack = set(), [around] if around is not None else []
        while stack:
            at = stack.pop()
            stack.extend(at.named_children)
            if at.type == "closure_parameters":
                found.update(None for c in at.named_children if c.type != "parameter" and name in self.bindings(c))
                continue
            pattern = at.child_by_field_name("pattern")
            if pattern is None or at.type == "match_pattern" or name not in self.bindings(pattern):
                continue
            kind, value = at.child_by_field_name("type"), at.child_by_field_name("value")
            plain = pattern.type in ("identifier", "mut_pattern")
            if plain and kind is not None:
                found.add(self.kind_of_type(self.text(kind)))
            else:
                found.add("bool" if plain and at.type == "let_declaration" and value is not None and value.type == "boolean_literal" else None)
        return found.pop() if len(found) == 1 else None

    def bindings(self, pattern):
        stack, names = [pattern], set()
        while stack:
            at = stack.pop()
            if at.type in ("identifier", "shorthand_field_identifier"):
                names.add(self.text(at))
            stack.extend(at.named_children)
        return names

    def test(self, n, within=False):
        if n.type == "unary_expression" and self.text(n.children[0]) == "!":
            return unary("not", self.test(self.kids(n)[-1]))  # in a test "!" can only mean "not"
        text = super().test(n, within)
        matched = n.type == "macro_invocation" and self.text(self.part(n, "macro")) == "matches"
        return P("({0})", text) if within and matched else text

    def say_binary_expression(self, n):
        a, op, b = self.part(n, "left"), self.text(self.part(n, "operator")), self.part(n, "right")
        if op in ("==", "!=") and "None" in (self.text(a), self.text(b)):
            return P("{0} is not set" if op == "==" else "{0} is set", self.side(a if self.text(b) == "None" else b))
        return super().say_binary_expression(n)

    def say_type_cast_expression(self, n):
        return self.cast(self.side(self.part(n, "value")), self.text(self.part(n, "type")))

    def gives_up(self, n):
        """Whether "?" here leaves with an error, with nothing, or with one of the two (None: the type is not written)."""
        at = n.parent
        while at is not None and at.type not in ("function_item", "closure_expression", "async_block", "try_block"):
            at = at.parent
        kind = self.part(at, "return_type") if at is not None and at.type in ("function_item", "closure_expression") else None
        name = re.sub(r"<.*", "", self.text(kind), flags=re.S).split("::")[-1].strip() if kind is not None else ""
        return "nothing" if name == "Option" else "error" if name.endswith("Result") else None

    def say_try_expression(self, n):
        return P(HANDS_ON[self.gives_up(n)], self.whole(self.kids(n)[0]))

    def say_await_expression(self, n):
        return P(UNARY["await"], self.side(self.kids(n)[0]))

    def say_assignment_expression(self, n):
        return P("{0} (now set to {1})", self.say(self.part(n, "left")), self.assigned(n))

    say_compound_assignment_expr = say_assignment_expression

    def say_tuple_expression(self, n):
        return grouped("group", [self.bracketed(c) for c in self.kids(n)])

    def say_array_expression(self, n):
        entries, length = [c for c in self.kids(n) if c.type != "attribute_item"], self.part(n, "length")
        if length:
            return P("a list of {0} entries, each {1}", self.side(length), self.bracketed(entries[0]))
        if len(entries) < len(self.kids(n)):
            return self.labelled(n, entries, self.say)
        return self.group(n, "list", entries, self.value)

    def labelled(self, n, entries, say):
        """A list or object with #[cfg(…)] on some entries: each gets a row, so no condition is lost."""
        def rows(steps):
            with steps.inside():
                for c in self.kids(n):
                    if c.type == "attribute_item":
                        self.step(c, steps)
                    else:
                        steps.add("Prepare", P("Entry: {0}", say(c)), c)

        self.r.apart(n, rows)
        return P("a list of {0} entries, listed below", len(entries))

    def type_name(self, text):
        name = self.plain_name(re.sub(r"'\w+\s*|&|\bmut\b|\bdyn\b|::(?=<)", "", text))
        return self.owner_name if name == "Self" and self.owner_name else name

    def say_struct_expression(self, n):
        name = re.sub(r"::<.*>", "", self.text(self.part(n, "name")))
        name = self.owner_name if name == "Self" and self.owner_name else name
        body = self.part(n, "body")
        entries = [c for c in self.kids(body) if c.type in ("field_initializer", "shorthand_field_initializer")]
        rest = self.first(body, "base_field_initializer")
        labelled = any(c.type == "attribute_item" for e in (body, *self.kids(body)) for c in e.named_children)
        if labelled or len(entries) > 1 and self.lines(body) >= 3 and (len(entries) > 4 or any(self.lines(e) > 1 for e in entries)):
            self.listed_fields(body, entries)  # "..rest" gets a row there too
            return P("a new {0} using {1}", name, P("the values listed below"))
        else:
            made = new(name, [self.say(e) for e in entries])
        return P("{0}, with the rest taken from {1}", made, self.side(self.kids(rest)[0])) if rest else made

    def listed_fields(self, body, entries):
        """The parts of a new object, a row for each, with what says in which builds it is there."""
        def rows(steps):
            with steps.inside():
                for c in body.named_children:
                    for label in [c] if c.type == "attribute_item" else [a for a in c.named_children if a.type == "attribute_item"]:
                        self.step(label, steps)
                    if c.type == "shorthand_field_initializer":
                        steps.add("Prepare", set_to(self.say(c), self.say(c)), c)
                    elif c in entries:
                        steps.add("Prepare", self.say(c), c)
                    elif c.type == "base_field_initializer":
                        steps.add("Prepare", P("The rest is taken from {0}", self.say(self.kids(c)[-1])), c)

        self.r.apart(body, rows)

    def say_field_initializer(self, n):
        return set_to(self.text(self.part(n, "field") or self.part(n, "name")), self.value(self.part(n, "value")))

    def say_shorthand_field_initializer(self, n):
        return self.text(self.kids(n)[-1])

    def say_closure_expression(self, n):
        given, body = self.part(n, "parameters"), self.part(n, "body")
        names = [self.named(self.part(c, "pattern") if c.type == "parameter" else c) for c in self.kids(given)]
        names += [P("anything") for c in given.children if c.type == "_"]
        if body.type == "unit_expression":
            made = P("a function that does nothing")
        else:
            value = body
            if body.type == "block" and len(self.kids(body)) == 1 and self.tail_of(body) is not None and self.tail_of(body).type not in FLOW:
                value = self.tail_of(body)
            if self.is_action(value):  # it is run for what it does, not for what it gives
                done = inside(self.done(value))
                made = P("a small function: given {0}, it does this: {1}", listed(names), done) if names else P("a small function that does this: {0}", done)
            else:
                made = self.small(n, names, value)
        if body.type == "closure_expression":
            made = P("a small function: given {0}, it gives {1}", listed(names), P("({0})", self.say(body))) if names else P("a small function that gives {0}", P("({0})", self.say(body)))
        return P("{0}, which keeps what it uses", made) if any(c.type == "move" for c in n.children) else made

    def is_action(self, e):
        """Whether a value is only something done: println!, x += 1, list.push(y)."""
        if e.type in ("assignment_expression", "compound_assignment_expr"):
            return True
        if e.type == "macro_invocation":
            return self.text(self.part(e, "macro")).split("::")[-1] in EFFECTS
        if e.type != "call_expression":
            return False
        f = self.part(e, "function")
        if f.type != "field_expression" or self.text(self.part(f, "field")) in self.own_names:
            return False
        return KNOWN_ON.get((self.text(self.part(f, "field")), len(self.kids(self.part(e, "arguments")))), "")[:1].isupper()

    def inline(self, n, given, body, steps):
        mode, self.mode = self.mode, "return"
        super().inline(n, given, body, steps)
        self.mode = mode

    def say_block(self, n):
        value = self.tail_of(n)
        if value is not None and len(self.kids(n)) == 1 and value.type not in FLOW:
            return self.say(value)
        self.r.apart(n, lambda steps: self.within("value", n, steps))
        return P("the outcome of the steps below")

    def say_unsafe_block(self, n):
        return P("{0}, without the compiler’s safety checks", self.bracketed(self.first(n, "block")))

    def say_async_block(self, n):
        body = self.first(n, "block")
        self.r.apart(body, lambda steps: self.within("return", body, steps))
        return P("a task made of the steps below, run only when waited for")

    def say_const_block(self, n):
        return self.say(self.part(n, "body"))

    def say_loop_expression(self, n):
        self.r.apart(n, lambda steps: self.step_loop_expression(n, steps))
        return P("the outcome of the steps below")

    def within(self, mode, block, steps):
        kept, self.mode = self.mode, mode
        with steps.inside():
            self.block(block, steps)
        self.mode = kept

    def simple_value(self, n):
        """A branch that is one plain value."""
        if n is None or n.type != "block" or len(self.kids(n)) != 1:
            return None
        value = self.tail_of(n)
        return value if value is not None and value.type not in (*FLOW, "return_expression", "break_expression", "continue_expression", "macro_invocation") else None

    def say_if_expression(self, n):
        other = self.part(n, "alternative")
        a, b = self.simple_value(self.part(n, "consequence")), self.simple_value(self.kids(other)[0]) if other else None
        if a is not None and b is not None and self.part(n, "condition").type not in ("let_condition", "let_chain"):
            return self.choose(self.part(n, "condition"), a, b)
        self.r.apart(self.part(n, "consequence"), lambda steps: self.branches(n, "value", steps))
        return P("the outcome of the steps below")

    def branches(self, n, mode, steps):
        kept, self.mode = self.mode, mode
        with steps.inside():
            self.step_if_expression(n, steps)
        self.mode = kept

    def say_match_expression(self, n):
        body = self.part(n, "body")
        self.r.apart(body, lambda steps: self.arms(body, "case", steps))
        return P("the outcome of the case chosen below using {0}", self.say(self.part(n, "value")))

    def say_return_expression(self, n):
        values = self.kids(n)
        return P("leaving the function with {0}", self.value(values[0])) if values else P("leaving the function")

    # ---- Patterns ----
    def named(self, n):
        """The name or names a pattern gives."""
        while n.type in ("mut_pattern", "ref_pattern", "reference_pattern") and self.kids(n):
            n = self.kids(n)[-1]
        if n.type in ("identifier", "self", "shorthand_field_identifier"):
            return self.text(n)
        if n.type == "_":
            return P("anything")
        if n.type in ("tuple_pattern", "slice_pattern"):
            return P("the parts {0}", listed(self.part_named(c) for c in self.parts_of(n)))
        if n.type == "struct_pattern":
            return P("the parts {0}", listed(self.part_named(self.part(c, "pattern") or self.part(c, "name")) for c in self.kids(n) if c.type == "field_pattern"))
        return code(self.text(n))

    def part_named(self, n):
        return P("a part that is not kept") if n.type == "_" else self.named(n)

    def parts_of(self, n):
        """The patterns inside a tuple, list or choice, with every "_", which the parser leaves without a name."""
        kind = self.part(n, "type")
        inside = False
        for c in n.children:
            if c.type in ("(", "["):
                inside = True
            elif inside and c != kind and (c.is_named and "comment" not in c.type or c.type == "_"):
                yield c

    def pattern(self, n):
        kind = n.type
        if kind == "_":
            return P("a part that is not kept" if self.setting else "anything")
        if kind == "identifier":
            text = self.text(n)
            return P("nothing (None)") if text == "None" else text if text[:1].isupper() else P("anything (called {0})", text)
        if kind in ("integer_literal", "float_literal", "negative_literal", "scoped_identifier", "scoped_type_identifier"):
            return self.text(n)
        if kind in ("string_literal", "raw_string_literal", "char_literal", "boolean_literal"):
            return self.say(n)
        if kind in ("mut_pattern", "ref_pattern", "reference_pattern"):
            return self.pattern(self.kids(n)[-1])
        if kind == "or_pattern":
            flat, stack = [], [n]
            while stack:
                c = stack.pop()
                if c.type == "or_pattern":
                    stack.extend(reversed([x for x in c.children if x.type != "|"]))
                else:
                    flat.append(c)
            return self.either([self.pattern(c) for c in flat])
        if kind == "range_pattern":
            start, end, last = self.ends(n)
            if start and end:
                return P("the numbers from {0} to {1}" if last else "the numbers from {0} to just before {1}", self.text(start), self.text(end))
            if start:
                return P("at least {0}", self.text(start))
            return P("at most {0}" if last else "less than {0}", self.text(end))
        if kind == "captured_pattern":
            name, _, inner = n.children
            what = self.pattern(inner)  # a list is named as a whole, not only its last part; a number or a case is one value
            return P("{0} (called {1} here)", P("all of {0}", what) if inner.type == "slice_pattern" else what, self.text(name))
        if kind == "remaining_field_pattern":
            return P("any further values")
        if kind == "tuple_pattern":
            return P("a group with {0}", listed(self.pattern(c) for c in self.parts_of(n))) if list(self.parts_of(n)) else P("nothing")
        if kind == "slice_pattern":
            nodes = list(self.parts_of(n))
            parts = [self.pattern(c) for c in nodes]
            if len(parts) == 1 and "remaining_field_pattern" not in (nodes[0].type, nodes[0].children[-1].type if nodes[0].type == "captured_pattern" else ""):
                return P("a list of just {0}", parts[0])
            return P("a list with {0}", listed(parts)) if parts else P("an empty list")
        if kind == "tuple_struct_pattern":
            name, parts = re.sub(r"::<.*>", "", self.text(self.part(n, "type"))), list(self.parts_of(n))
            if name in ("Some", "Ok", "Err") and len(parts) == 1:
                inner = parts[0]
                inner = self.unmarked(inner)
                if inner.type in ("_", "remaining_field_pattern"):
                    return {"Some": P("any value"), "Ok": P("success"), "Err": P("an error")}[name]
                if inner.type == "identifier" and not self.text(inner)[:1].isupper():
                    words = {"Some": "a value (called {0})", "Ok": "success (called {0})", "Err": "an error (called {0})"}[name]
                    return P(words, self.text(inner))
                if name != "Some":  # Some(0) is said like any other case: "the value 0" would hide that a value must be there
                    return P({"Ok": "success with {0}", "Err": "the error {0}"}[name], closed(self.pattern(inner)))
            return P("{0}, holding {1}", name, listed(self.bound(c) for c in parts))
        if kind == "struct_pattern":
            name = self.text(self.part(n, "type"))
            fields = [c for c in self.kids(n) if c.type == "field_pattern"]
            parts = []
            for c in fields:
                inner = self.part(c, "pattern")
                label = self.text(self.part(c, "name"))
                parts.append(P("{0} matching {1}", label, self.pattern(inner)) if inner else label)
            return P("{0} with {1}", name, listed(parts)) if parts else name
        if kind == "const_block":
            return self.say(n)
        return self.r.unknown(n)

    def unmarked(self, n):
        """A pattern without "ref", "mut" or "&" in front."""
        while n.type in ("mut_pattern", "ref_pattern", "reference_pattern") and self.kids(n):
            n = self.kids(n)[-1]
        return n

    def bound(self, n):
        """What one place inside a choice holds: a new name is just said."""
        n = self.unmarked(n)
        if n.type == "identifier" and not self.text(n)[:1].isupper() and self.text(n) != "None":
            return self.text(n)
        return self.pattern(n)

    def condition(self, n, within=False):
        """The test of if and while, which may also take a value apart (if let)."""
        if n.type == "let_chain":
            parts = [self.condition(c, True) for c in self.kids(n)]
            text = parts[0]
            for p in parts[1:]:
                text = P("{0} and {1}", text, p)
            return text
        if n.type != "let_condition":
            return self.test(n, within)
        return self.fits(self.part(n, "pattern"), self.part(n, "value"))

    def fits(self, pattern, value):
        of = self.side(value)
        if pattern.type == "tuple_struct_pattern":
            name, parts = self.text(self.part(pattern, "type")), list(self.parts_of(pattern))
            if name in ("Some", "Ok", "Err") and len(parts) == 1:
                inner = parts[0]
                inner = self.unmarked(inner)
                if inner.type in ("_", "remaining_field_pattern"):
                    return P({"Some": "{0} has a value", "Ok": "{0} succeeded", "Err": "{0} did not succeed"}[name], of)
                if inner.type == "identifier" and not self.text(inner)[:1].isupper() or inner.type == "tuple_pattern" and all(c.type == "identifier" for c in self.parts_of(inner)):
                    words = {"Some": "{0} has a value, called {1} from here on", "Ok": "{0} succeeded, with the result called {1} from here on",
                             "Err": "{0} failed, with the error called {1} from here on"}[name]
                    return P(words, of, self.named(inner))
        if pattern.type == "identifier" and self.text(pattern) == "None":
            return P("{0} is not set", of)
        return P("{0} fits the pattern {1}", of, closed(self.pattern(pattern)))

    # ---- Macros ----
    def inner(self, n):
        """The values written inside a macro, read as Rust a second time; None when they cannot be read that way."""
        if n.id in self.parsed:
            return self.parsed[n.id]
        from tree_sitter import Parser, Range

        name, tree = self.part(n, "macro"), n.named_children[-1]
        ranges = [Range(tree.start_point, tree.end_point, tree.start_byte, tree.end_byte)]
        round_ = self.r.data[tree.start_byte : tree.start_byte + 1] == b"("
        if round_:  # name(…) is read as a call, with the "!" left out
            ranges.insert(0, Range(name.start_point, name.end_point, name.start_byte, name.end_byte))
        parsed = Parser(grammars.load("rust"), included_ranges=ranges).parse(self.r.data)
        self.trees.append(parsed)
        stack, found = [parsed.root_node], None
        while stack and found is None:
            c = stack.pop(0)
            if c.type == ("call_expression" if round_ else "array_expression") and c.end_byte == tree.end_byte:
                found = c
            stack.extend(c.named_children)
        if found is None or found.has_error:
            values = [] if not self.kids(tree) and not any(c.type == "_" for c in tree.children) else None
        elif round_:
            values = self.kids(self.part(found, "arguments"))
        else:
            values = [found]
        self.parsed[n.id] = values
        return values

    def json(self, tree):
        """The data written inside json!( … ) in words; None when it has another shape."""
        from tree_sitter import Parser, Range

        data, groups = bytearray(self.r.data), set()

        def mark(n):
            """Writes { "a": x } as [ "a", x ], which is Rust, in the same place."""
            inside = n.children[1:-1]
            if n.children[0].type == "{":
                groups.add(n.start_byte)
                data[n.start_byte], data[n.end_byte - 1] = b"[]"
                key = True
                for i, c in enumerate(inside):
                    if c.type == ":" and key:
                        data[c.start_byte], key = ord(","), False
                    elif c.type == ",":
                        key = True
            for before, c in zip([None, *inside], inside):
                if c.type == "token_tree" and (before is None or before.type in (":", ",")) and c.children[0].type in ("{", "["):
                    mark(c)

        whole = tree if tree.children[0].type != "(" else next(iter(self.kids(tree)), None)
        if whole is None or whole.type != "token_tree" or whole.children[0].type not in ("{", "[") or len(tree.children) != 3 and whole is not tree:
            return None
        mark(whole)
        parsed = Parser(grammars.load("rust"), included_ranges=[Range(whole.start_point, whole.end_point, whole.start_byte, whole.end_byte)]).parse(bytes(data))
        self.trees.append(parsed)
        stack = [parsed.root_node]
        while stack and stack[0].type != "array_expression":
            stack = [*stack[1:], *stack[0].named_children]
        if not stack or stack[0].has_error or stack[0].end_byte != whole.end_byte:
            return None
        checked = [stack[0]]
        while checked:
            n = checked.pop()
            values = self.kids(n)
            if n.start_byte in groups and len(values) % 2:
                return None
            checked += [v for v in values if v.type == "array_expression"]

        def said(n):
            if n.type != "array_expression":
                return P("nothing (null)") if self.text(n) == "null" else self.value(n)
            values = self.kids(n)
            if n.start_byte not in groups:
                return self.group(n, "list", values, said)
            keys = {v.id: k for k, v in zip(values[::2], values[1::2])}
            return self.group(n, "group", values[1::2], lambda v: set_to(self.say(keys[v.id]), said(v)))
        return said(stack[0])

    def filled(self, args):
        """The text a format string with its values makes."""
        if not args:
            return None
        if args[0].type not in ("string_literal", "raw_string_literal"):
            return None
        text = re.sub(r"\\\n\s*", "", self.quoted(args[0])[0])
        named, plain = {}, []
        for a in args[1:]:
            if a.type == "assignment_expression":
                named[self.text(self.part(a, "left"))] = self.part(a, "right")
            else:
                plain.append(a)
        parts, at, turn, used = [], 0, 0, set()
        for found in re.finditer(r"\{\{|\}\}|\{([^{}]*)\}", text):
            before = text[at : found.start()]
            at = found.end()
            if found[1] is None:
                at = found.start() + 1
                before += found[0][0]
                at += 1
            if before:
                if parts and isinstance(parts[-1], list):
                    parts[-1][0] += before
                else:
                    parts.append([before])
            if found[1] is None:
                continue
            key, _, spec = found[1].partition(":")
            if key == "" or key.isdigit():
                index = int(key) if key else turn
                turn += not key
                if index >= len(plain):
                    return None
                used.add(index)
                value = self.side(plain[index])
            elif key in named:
                value = self.side(named[key])
            else:
                value = key
            if spec == "?":
                value = P("{0} shown in detail", closed(value))
            elif spec:
                value = P("{0} shown in the style {1}", closed(value), q(spec))
            parts.append(value)
        if at < len(text):
            if parts and isinstance(parts[-1], list):
                parts[-1][0] += text[at:]
            else:
                parts.append([text[at:]])
        if len(used) < len(plain):
            return None
        parts = [q(p[0]) if isinstance(p, list) else p for p in parts]
        if not parts:
            return q("")
        return self.joined(parts)

    def message(self, args):
        """What a macro that takes a format string says, where the words "message" or "error" already stand before it."""
        text = self.formatted(args)
        return text.parts[0] if getattr(text, "key", "") == "the text {0}" else text

    def formatted(self, args):
        """What a macro that takes a format string says."""
        text = self.filled(args)
        if text is None:
            text = P("{0} filled in with {1}", self.say(args[0]), listed(self.values(args[1:]))) if len(args) > 1 else self.value(args[0])
        return text

    def say_macro_invocation(self, n, effect=False):
        name = re.sub(r"^(?:::)?(?:std|core|alloc)::", "", self.text(self.part(n, "macro")))
        tree = n.named_children[-1]
        short = name.split("::")[-1]
        if short == "select" and name not in self.own_names:
            found = self.select(n, tree, effect)
            return found if found is not None else self.r.unknown(n)
        args = self.inner(n)
        if name == "matches":
            found = self.matching(tree)
            if found is not None:
                return found
        elif args is not None and name not in self.own_names:
            if name == "vec":
                if not args:
                    return P("an empty list that can grow")
                if len(args) != 1 or args[0].type != "array_expression":
                    return self.r.unknown(n)
                text = self.say(args[0])  # unlike a list in [ ], this one can grow
                if getattr(text, "key", "") == "an empty list":
                    return P("an empty list that can grow")
                return P("a list that can grow, with {0}", text.parts[0]) if getattr(text, "key", "") == "the list {0}" else \
                    P("a list that can grow: {0}", text)
            if name in ("println", "print", "eprintln", "eprint"):
                error = name.startswith("e")
                if not args:
                    return Act("print an empty line")
                return Act("print the error {0}", self.message(args)) if error else Act("print {0}", self.formatted(args))
            if name == "format" and args:
                text = self.formatted(args)
                # format!("{}", x) makes a text of x, which the value alone would not say.
                only = args[0].type == "string_literal" and re.fullmatch(r"\{\w*\}", self.quoted(args[0])[0])
                return P("{0} as text", closed(text)) if only else text
            if name in ("write", "writeln") and args:
                to = self.bare_value(args[0])
                if len(args) == 1:
                    return Act("write a line break to {0}", to)
                return Act("write the line {0} to {1}" if name == "writeln" else "write {0} to {1}", self.formatted(args[1:]), to)
            if name in ("assert", "assert_eq", "assert_ne", "debug_assert", "debug_assert_eq", "debug_assert_ne"):
                count = 1 if short.endswith("assert") else 2
                if len(args) >= count:
                    if count == 1:
                        test = self.test(args[0])
                    else:
                        test = binary("!=" if name.endswith("_ne") else "==", self.side(args[0]), self.side(args[1]))
                    text = Act("while testing, stop with an error unless {0}" if name.startswith("debug") else "stop with an error unless {0}", test)
                    return Act("{0}. {1}", capital(text), P("The error says {0}", self.message(args[count:]))) if len(args) > count else text
            if name == "panic":
                return Act("stop the program with the message {0}", self.message(args)) if args else Act("stop the program")
            if name in ("todo", "unimplemented", "unreachable"):
                text = Act("stop the program: this point should never be reached" if name == "unreachable" else "stop the program: this part is not written yet")
                return Act("{0}. {1}", capital(text), P("The error says {0}", self.message(args))) if args else text
            if short == "bail" and args:
                return Act("leave this function with an error saying {0}", self.message(args))
            if name in ("anyhow", "anyhow::anyhow") and args:
                return P("an error saying {0}", self.message(args))
            if re.fullmatch(r"(?:log::|tracing::)?(?:trace|debug|info)", name) and args and args[0].type == "string_literal":
                return Act("note in the log: {0}", self.message(args))
            if re.fullmatch(r"(?:log::|tracing::)?(?:warn|error)", name) and args and args[0].type == "string_literal":
                return Act("note a warning in the log: {0}" if short == "warn" else "note an error in the log: {0}", self.message(args))
            if name == "dbg" and len(args) == 1:
                return P("{0}, also printed to help find faults", self.whole(args[0]))
            if name == "include_str" and len(args) == 1:
                return P("the text of the file {0}, taken in when the program is built", self.say(args[0]))
            if name == "env" and len(args) == 1:
                return P("the system setting {0} at the time the program was built", self.say(args[0]))
            if name == "concat" and args:
                return self.joined([self.say(a) for a in args])
            if name == "cfg" and len(args) >= 1:
                found = self.built(self.text(tree)[1:-1])
                if found:
                    return P("the program is built without {0}" if found[1] else "the program is built with {0}", found[0])
                return P("this holds while the program is built: {0}", code(self.text(tree)[1:-1]))
        # Any other macro: what it is given is said, what it does with that is not known.
        written = self.text(tree)[1:-1].strip()
        if args:
            given = listed(self.values(args))
        elif not written:
            return Act("use the macro {0}", name) if effect else P("what the macro {0} gives", name)
        elif (made := self.json(tree) if short == "json" else None) is not None:
            given = made
        elif "\n" in written:
            return self.r.unknown(n)
        else:
            given = code(written)
        return Act("use the macro {0} with {1}", name, given) if effect else P("what the macro {0} makes of {1}", name, given)

    def bare_value(self, n):
        """What is written to: "&mut out" is out."""
        while n.type == "reference_expression":
            n = self.part(n, "value")
        return self.side(n)

    def matching(self, tree):
        """matches!(value, pattern): the two are read on their own."""
        commas = [c for c in tree.children if c.type == ","]
        if not commas:
            return None
        from tree_sitter import Parser

        first, comma = tree.children[0], commas[0]
        value = self.r.data[first.end_byte : comma.start_byte]
        rest = self.r.data[comma.end_byte : tree.end_byte - 1].strip().rstrip(b",")
        before = b"\n" * first.start_point.row
        data = before + b"fn f(){match (" + value + b"){" + rest + b"=>0}}"
        parsed = Parser(grammars.load("rust")).parse(data)
        if parsed.root_node.has_error:
            return None
        self.trees.append(parsed)
        stack = [parsed.root_node]
        while stack and stack[-1].type != "match_expression":
            c = stack.pop()
            stack.extend(c.named_children)
        if not stack:
            return None
        match = stack[-1]
        arms = self.kids(self.part(match, "body"))
        if len(arms) != 1:
            return None
        with self.r.instead(data):
            of = self.kids(self.part(match, "value"))[0]
            label = self.part(arms[0], "pattern")
            only = self.part(label, "condition")
            text = P("{0} fits the pattern {1}", self.side(of), closed(self.pattern(label.children[0])))
            return P("{0}, if {1}", text, self.condition(only)) if only else text

    # ---- select! ----
    def piece(self, tokens):
        """The Rust written from the first to the last of these words of a macro, or None."""
        from tree_sitter import Parser, Range

        first, last = tokens[0], tokens[-1]
        # What follows is replaced by ";": without it the parser cannot read a test such as "a && !b" on its own.
        data = self.r.data[: last.end_byte] + b";" + self.r.data[last.end_byte + 1 :]
        end = (last.end_point.row, last.end_point.column + 1)
        parsed = Parser(grammars.load("rust"), included_ranges=[Range(first.start_point, end, first.start_byte, last.end_byte + 1)]).parse(data)
        self.trees.append(parsed)
        stack = [parsed.root_node]
        while stack:
            c = stack.pop(0)
            if c.is_named and c.type not in ("source_file", "expression_statement", "ERROR") and (c.start_byte, c.end_byte) == (first.start_byte, last.end_byte):
                return None if c.has_error else c
            stack.extend(c.named_children)
        return None

    def pattern_words(self, tokens):
        """(kind, words) of the pattern these words spell, or None."""
        from tree_sitter import Parser

        text = self.r.data[tokens[0].start_byte : tokens[-1].end_byte]
        data = b"\n" * tokens[0].start_point.row + b"fn f(){match x{" + text + b"=>0}}"
        parsed = Parser(grammars.load("rust")).parse(data)
        if parsed.root_node.has_error:
            return None
        self.trees.append(parsed)
        stack = [parsed.root_node]
        while stack:
            c = stack.pop()
            if c.type == "match_pattern":
                with self.r.instead(data):
                    inner = c.children[0]
                    return inner.type, self.pattern(inner)
            stack.extend(c.named_children)
        return None

    def branches_of(self, tree):
        """select! has a fixed form: "pattern = future [, if test] => step", "else => step", and "biased;" in front.
        Gives (biased, [(pattern, future, test, step, first line, last line)]), or None when it is not so."""
        tokens = [c for c in tree.children[1:-1] if "comment" not in c.type]
        words, found, i = [self.text(c) for c in tokens], [], 0
        biased = words[:2] == ["biased", ";"]
        i = 2 if biased else 0
        while i < len(tokens):
            start, pattern, future, test = i, None, None, None
            if words[i] == "else" and words[i + 1 : i + 2] == ["=>"]:
                i += 2
            else:
                if "=" not in words[i:] or "=>" not in words[i:]:
                    return None
                equals, arrow = words.index("=", i), words.index("=>", i)
                if not i < equals < arrow - 1:
                    return None
                end = next((j for j in range(equals + 1, arrow - 1) if words[j] == "," and words[j + 1] == "if"), arrow)
                pattern, future = self.pattern_words(tokens[i:equals]), self.piece(tokens[equals + 1 : end])
                if end < arrow:
                    rest = tokens[end + 2 : arrow - (words[arrow - 1] == ",")]
                    test = self.piece(rest) if rest else None
                    if test is None:
                        return None
                if pattern is None or future is None:
                    return None
                i = arrow + 1
            if i >= len(tokens):
                return None
            if words[i].startswith("{"):
                end = i + 1
            else:
                end = words.index(",", i) if "," in words[i:] else len(tokens)
            step = self.piece(tokens[i:end])
            if step is None:
                return None
            found.append((pattern, future, test, step, tokens[start].start_point.row + 1, tokens[end - 1].end_point.row + 1))
            i = end + (words[end : end + 1] == [","])
        return (biased, found) if found else None

    def select(self, n, tree, effect):
        read = self.branches_of(tree)
        if read is None:
            return None
        biased, found = read
        self.parsed[n.id] = [part for branch in found for part in branch[1:4] if part is not None]
        mode = None if effect else "value"
        self.r.apart(tree, lambda steps: self.choices(biased, found, mode, tree, steps))
        return P("Wait until one of these can happen, then do it") if effect else P("what the step that is chosen below gives")

    def choices(self, biased, found, mode, tree, steps):
        kept = self.mode
        with steps.inside():
            if biased:
                steps.add("Prepare", P("When several can happen, the one written first is taken"), (self.r.span(tree)[0] + 1,) * 2)
            for pattern, future, test, step, first, last in found:
                if future is None:
                    label = P("If none of these can happen")
                else:
                    if future.type in ("call_expression", "macro_invocation", "try_expression", "await_expression"):
                        label = P("Once this is done: {0}", self.done(future))
                    else:
                        label = P("Once {0} has finished", self.say(future))
                    kind, words = pattern
                    if kind == "identifier":
                        label = P("{0}, with the result called {1}", label, words.parts[0] if getattr(words, "key", "") == "anything (called {0})" else words)
                    elif kind != "_":
                        label = P("{0}, if the result fits the pattern {1}", label, words)
                    if test is not None:
                        label = P("Only considered if {0}: {1}", self.test(test), label)
                steps.add("Case", label, (first, last), step)
                self.mode = mode
                with steps.inside(label):
                    if step.type == "block" and not self.kids(step) or step.type == "unit_expression":
                        steps.add("Prepare", P("Do nothing here"), step)
                    elif step.type == "block":
                        self.block(step, steps)
                    elif mode:
                        self.tail(step, steps, mode)
                    else:
                        self.statement(step, steps)
        self.mode = kept

    # ---- Calls ----
    def unturbo(self, f):
        """What is called, without the types in ::<…> behind it."""
        return self.part(f, "function") if f is not None and f.type == "generic_function" else f

    def called(self, n):
        f, args = self.part(n, "function"), self.kids(self.part(n, "arguments"))
        args = [a for a in args if a.type != "attribute_item"]
        turbo = None
        if f.type == "generic_function":
            turbo, f = self.part(f, "type_arguments"), self.part(f, "function")
        while f.type == "parenthesized_expression" and self.kids(f) and self.kids(f)[0].type == "field_expression":
            f = self.kids(f)[0]
        if f.type == "field_expression":
            name = self.part(f, "field")
            if turbo:
                self.turbo[name.id] = self.text(turbo)[1:-1]
            return self.part(f, "value"), name, args
        return None, self.part(n, "function"), args

    def word(self, name):
        if name.type in ("identifier", "scoped_identifier", "generic_function", "integer_literal"):
            return self.text(name)
        if name.type == "field_identifier":
            turbo = self.turbo.get(name.id)
            return f"{self.text(name)}::<{turbo}>" if turbo else self.text(name)
        return self.side(name)

    def creates(self, name):
        return False

    def marked(self, args):
        """Whether some value of this call has a label such as #[cfg(…)] in front."""
        return bool(args) and any(c.type == "attribute_item" for c in args[0].parent.named_children)

    def values(self, args):
        if not self.marked(args):
            return super().values(args)
        node = args[0].parent

        def rows(steps):
            with steps.inside():
                for c in self.kids(node):
                    if c.type == "attribute_item":
                        self.step(c, steps)
                    else:
                        steps.add("Prepare", P("Entry: {0}", self.value(c)), c)

        self.r.apart(node, rows)
        return [P("the values listed below")]

    def method(self, on, name, args, effect):
        """The everyday sentence for a method everyone knows, if this is one."""
        word = self.text(name)
        if self.marked(args):
            return None
        if getattr(on, "key", "") in HELD or word in ("unwrap", "expect") and getattr(on, "key", "") in LISTED:
            on = P("({0})", on)
        if word in self.own_names:
            return None
        key = (word, len(args))
        if key == ("find", 1) and args[0].type in ("char_literal", "string_literal", "raw_string_literal"):
            return P("the position of {1} in {0}", *fitted("the position of {1} in {0}", (on, self.say(args[0]))))
        if word in ("parse", "collect") and not args:
            turbo = self.turbo.get(name.id)
            if word == "parse":
                words = "{0} read as {1}" if turbo else "{0} read as a value"
            else:
                words = "{0}, collected into {1}" if turbo else "{0}, collected together"
            return P(words, *fitted(words, [on, turbo] if turbo else [on]))
        words = SERIES.get(key)
        if words:
            series = IS_SERIES.search(self.text(self.part(name.parent, "value"))) or isinstance(on, Phrase) and on.key in SERIES_WORDS
            if not (series or args and self.series_after(args[0])):
                words = "{0} with its content changed by {1}" if key == ("map", 1) else None
        words = words or KNOWN_ON.get(key)
        if not words or words[0].isupper() and not effect:
            return None
        values = fitted(words, [on, *self.values(args)])
        return Act(words[0].lower() + words[1:], *values) if words[0].isupper() else P(words, *values)

    def known(self, on, dotted, name, args, effect):
        """A function of a type or module everyone knows, called by its full name."""
        plain = re.sub(r"^(?:::)?std::", "", dotted or "")
        words = KNOWN.get((plain, len(args)))
        if self.marked(args) or not words or words[0].isupper() and not effect:
            return None
        values = fitted(words, self.values(args))
        return Act(words[0].lower() + words[1:], *values) if words[0].isupper() else P(words, *values)

    def series_after(self, arg):
        """Whether the call this value is handed to works on a series: then .iter() and such stand before it."""
        call = arg.parent.parent
        f = self.unturbo(self.part(call, "function")) if call is not None and call.type == "call_expression" else None
        return bool(f is not None and f.type == "field_expression" and IS_SERIES.search(self.text(self.part(f, "value"))))

    def call(self, n, effect=False):
        f = self.part(n, "function")
        args = [a for a in self.kids(self.part(n, "arguments")) if a.type != "attribute_item"]
        plain = re.sub(r"::<.*>", "", self.text(f), flags=re.S) if self.unturbo(f).type in ("identifier", "scoped_identifier") else None
        if plain:
            last = plain.split("::")[-1]
            if plain in ("Some", "Ok", "Err") and len(args) == 1 and not self.marked(args):
                if plain == "Ok" and args[0].type == "unit_expression":
                    return P("success")
                return P({"Some": "the value {0}", "Ok": "success with {0}", "Err": "the error {0}"}[plain], self.bracketed(args[0]))
            if plain in ("thread::spawn", "std::thread::spawn", "tokio::spawn", "task::spawn", "tokio::task::spawn") and len(args) == 1:
                return Act("start this at the same time, without waiting for it: {0}", self.value(args[0]))
            if plain in ("fs::write", "std::fs::write") and len(args) == 2:
                if effect:
                    return Act("write {0} to {1}", self.bracketed(args[1]), self.value(args[0]))
            if CAMEL.match(last) and last != "Self" or plain == "Self":
                name = self.owner_name if plain == "Self" and self.owner_name else plain
                return P("{0}, holding {1}", name, listed(self.values(args))) if args else new(name)
            found = self.known(None, plain, last, args, effect)
            if found is not None:
                return found
            return self.generic(self.text(f), None, args)
        return self.chain(n, effect)

    def generic(self, word, on, args):
        values = self.values(args)
        if isinstance(on, Phrase) and "calling" in getattr(on, "key", ""):
            on = P("({0})", on)  # a chained call is not another argument of the call it stands on
        if on is None:
            return P("the result of calling {0} with {1}", word, listed(values)) if values else P("the result of calling {0}", word)
        return P("the result of calling {0} on {1} with {2}", word, on, listed(values)) if values else P("the result of calling {0} on {1}", word, on)

    def chain(self, n, effect):
        """Calls on what calls gave: a.b().c(). A long one over several lines gets a row for each call."""
        links, at = [], n
        while at is not None and at.type == "call_expression":
            on, name, args = self.called(at)
            if on is None:
                break
            links.append((name, args))
            at = on
        links.reverse()
        # "v.iter().map(f)" is said as "v with each item changed by f": the step through the items is meant by what follows.
        through = {i for i, ((name, args), (after, _)) in enumerate(zip(links, links[1:])) if self.text(name) in ("iter", "into_iter") and not args
                   and self.text(after) in ("map", "filter", "any", "all", "find", "position", "max", "min", "enumerate", "rev", "sum", "count", "collect", "for_each", "zip")}
        links = [link for i, link in enumerate(links) if i not in through]
        if not links:
            on, name, args = self.called(n)
            return self.generic(self.word(name), None, args)
        text = self.side(at)
        first = self.method(text, *links[0], effect and len(links) == 1)
        i = 0
        while first is not None:
            text, i = first, i + 1
            first = self.method(text, *links[i], effect and i == len(links) - 1) if i < len(links) else None
        left = links[i:]
        if not left:
            return text
        if len(left) > 2 and self.r.span(left[-1][0])[0] - self.r.span(left[0][0])[0] > 2:
            self.r.apart((self.r.span(left[0][0])[0] - 1, self.r.span(n)[1] + 1), lambda steps: self.links(left, steps))
            words = "the result of {0} calls in a row on {1}, listed below"
            return Act("make {0} calls in a row on {1}, listed below", len(left), text) if effect else P(words, len(left), text)
        name, args = left[0]
        text = self.generic(self.word(name), text, args)
        for j, (name, args) in enumerate(left[1:], i + 1):
            found = self.method(text, name, args, effect and j == len(links) - 1)
            text = found if found is not None else self.follow(text, name, args)
        return text

    def say_call_expression(self, n):
        return self.call(n)

    # ---- Blocks and what they give ----
    def tail_of(self, block):
        """The value a block ends with, without ";"."""
        kids = self.kids(block)
        if not kids:
            return None
        last = kids[-1]
        if last.type == "expression_statement":
            return self.kids(last)[0] if not any(c.type == ";" for c in last.children) and self.kids(last) else None
        if last.type.endswith(("_item", "_declaration", "_statement", "_definition")) or last.type in ("label", "attribute_item"):
            return None
        return last

    def block(self, n, steps, skip=None):
        if n.is_error:
            return self.salvage(n, steps)
        if n.type != "block":
            return self.statement(n, steps)
        kids, mode, value = [c for c in self.kids(n) if c.type != "label"], self.mode, self.tail_of(n)
        for i, c in enumerate(kids):
            if i == len(kids) - 1 and value is not None:
                self.tail(value, steps, mode)
            else:
                # #[cfg(…)] { … }: in the builds that have it, this block is what the function gives.
                chosen = i and kids[i - 1].type == "attribute_item" and "cfg" in self.text(kids[i - 1]) and c.type == "expression_statement" \
                    and self.kids(c) and self.kids(c)[0].type == "block" and c.children[-1].type != ";"
                self.mode = mode if chosen else None
                self.step(c, steps)
        self.mode = mode

    def tail(self, e, steps, mode):
        """The last value of a block: what it gives, if anything takes it."""
        self.mode = mode
        written = e.type == "macro_invocation" and self.text(self.part(e, "macro")).split("::")[-1] in ("write", "writeln")
        if not mode or e.type in FLOW or e.type in ("return_expression", "break_expression", "continue_expression") or self.is_action(e) and not written:
            return self.statement(e, steps)
        if written:  # what was written, and then whether it worked is given back
            steps.add("Return", Act("{0}; the result says whether that worked", as_step(self.say_macro_invocation(e, True))), e)
            return
        self.mode = None
        words = {"return": "Return {0}", "value": "The value is {0}", "case": "The outcome of this case is {0}"}[mode]
        steps.add({"return": "Return", "value": "Return", "case": "Action"}[mode], P(words, self.value(e)), e)
        self.r.later = []
        self.mode = mode

    def statement(self, e, steps):
        """An expression that stands where a statement does."""
        if e.type == "block":
            label = P("Do the steps below as one group")
            steps.add("Prepare", label, e, e)
            return self.body(None, e, steps)
        method = getattr(self, "step_" + e.type, None)
        if method:
            return method(e, steps)
        if not hasattr(self, "say_" + e.type):
            return steps.unknown(e)
        steps.add("Action", self.done(e), e)

    def step_expression_statement(self, n, steps):
        kids = [c for c in self.kids(n) if c.type != "attribute_item"]
        mode, self.mode = self.mode, self.mode if not any(c.type == ";" for c in n.children) else None
        if kids:
            self.statement(kids[0], steps)
        self.mode = mode

    def done(self, e):
        kind = e.type
        if kind == "macro_invocation":
            return as_step(self.say_macro_invocation(e, True))
        if kind == "try_expression":
            inner = self.kids(e)[0]
            how = self.gives_up(e)
            if inner.type in ("identifier", "field_expression"):
                return P("Hand any error in {0} on to the caller", self.say(inner)) if how == "error" else P(HANDS_ON[how], as_step(self.say(inner)))
            return P(HANDS_ON[how], self.done(inner))
        if kind == "await_expression":
            return P("Wait for: {0}", self.side(self.kids(e)[0]))
        if kind == "compound_assignment_expr":
            return self.change(e)
        if kind == "call_expression":
            f = self.part(e, "function")
            if f.type == "field_expression":
                word, args = self.text(self.part(f, "field")), self.kids(self.part(e, "arguments"))
                if word == "unwrap" and not args or word == "expect" and len(args) == 1:
                    before = self.part(f, "value")
                    first = self.done(before) if before.type in ("call_expression", "try_expression", "await_expression", "macro_invocation") else as_step(self.say(before))
                    return P(KNOWN_ON[(word, len(args))], first, *self.values(args))
            return as_step(self.chained(self.call(e, True)))
        if kind == "unit_expression":
            return P("Do nothing here")
        return super().done(e)

    def chained(self, text):
        """What a chain that is run for its effect does, also when something is added after the call."""
        key = getattr(text, "key", "")
        if key == "({0})":
            return self.chained(text.parts[0])
        if key in STOPS:
            return Act(key, as_step(self.chained(text.parts[0])), *text.parts[1:])
        return super().chained(text)

    def assigned(self, n):
        value = self.value(self.part(n, "right"))
        if n.type == "compound_assignment_expr":
            return binary(self.text(self.part(n, "operator"))[:-1], self.say(self.part(n, "left")), value)
        return value

    def change(self, e):
        left, right = self.part(e, "left"), self.part(e, "right")
        if e.type == "compound_assignment_expr":
            op = self.text(self.part(e, "operator"))[:-1]
            return assign(op, self.say(left), self.side(right))
        if left.type == "identifier" and self.text(left) == "_":
            return P("{0}, ignoring the outcome", self.done(right))
        return assign("=", self.say(left), self.value(right))

    # ---- Statements ----
    def step_empty_statement(self, n, steps):
        self.r.cover(*self.r.span(n))

    def step_let_declaration(self, n, steps):
        pattern, value, kind, other = (self.part(n, x) for x in ("pattern", "value", "type", "alternative"))
        if other is not None:
            label = P("Unless {0}", self.fits(pattern, value))
            steps.add("Guard", label, n, other)
            mode, self.mode = self.mode, None
            self.body(label, other, steps)
            self.mode = mode
            return
        if value is None:
            name = self.named(pattern)
            return steps.add("Prepare", P("Declare {0} as {1}", name, self.text(kind)) if kind else P("Declare {0}", name), n)
        if pattern.type == "_":
            return steps.add("Action", P("{0}, ignoring the outcome", self.done(value)), n)
        if pattern.type in ("identifier", "mut_pattern", "tuple_pattern", "ref_pattern", "reference_pattern", "struct_pattern", "slice_pattern"):
            name = self.named(pattern)
        else:
            self.setting = True
            name = P("the parts {0}", self.pattern(pattern))
            self.setting = False
        text = P("Set {0} to {1}", name, self.value(value))
        steps.add("Prepare", may_change(text) if self.first(n, "mutable_specifier") or pattern.type == "mut_pattern" else text, n)

    def step_return_expression(self, n, steps):
        values = self.kids(n)
        if values and values[0].type in ("match_expression", "if_expression"):
            mode, self.mode = self.mode, "return"
            self.statement(values[0], steps)
            self.mode = mode
            return
        steps.add("Return", P("Return {0}", self.value(values[0])) if values else P("Leave this function"), n)

    def step_break_expression(self, n, steps):
        label, value = self.first(n, "label"), next((c for c in self.kids(n) if c.type != "label"), None)
        if value is not None and label:
            text = P("Leave the {0} loop, giving {1}", self.text(label), self.value(value))
        elif value is not None:
            text = P("Leave the loop, giving {0}", self.value(value))
        else:
            text = P("Leave the {0} loop", self.text(label)) if label else P("Leave the loop")
        steps.add("Exit", text, n)

    def step_continue_expression(self, n, steps):
        label = self.first(n, "label")
        steps.add("Exit", P("Skip to the next round of the {0} loop", self.text(label)) if label else P("Skip to the next loop round"), n)

    def step_yield_expression(self, n, steps):
        values = self.kids(n)
        steps.add("Return", P("Hand out {0}", self.value(values[0])) if values else P("Pause here"), n)

    def step_if_expression(self, n, steps):
        label = P("If {0}", self.condition(self.part(n, "condition")))
        body = self.part(n, "consequence")
        steps.add("Check", label, n, body)
        self.body(label, body, steps)
        other = self.part(n, "alternative")
        while other is not None:
            inner = self.kids(other)[0]
            if inner.type == "if_expression":
                label = P("Otherwise, if {0}", self.condition(self.part(inner, "condition")))
                body = self.part(inner, "consequence")
                steps.add("Else", label, other, body, test=True)
                self.body(label, body, steps)
                other = self.part(inner, "alternative")
            else:
                label = P("Otherwise")
                steps.add("Else", label, other, inner)
                return self.body(label, inner, steps)

    def step_match_expression(self, n, steps):
        body = self.part(n, "body")
        self.choice(n, self.say(self.part(n, "value")), body, steps)
        with steps.inside():
            self.arms(body, self.mode, steps)

    def arms(self, body, mode, steps):
        kept = self.mode
        for arm in self.kids(body):
            if arm.type != "match_arm":
                self.mode = None
                self.step(arm, steps)
                continue
            pattern, value = self.part(arm, "pattern"), self.part(arm, "value")
            only = self.part(pattern, "condition")
            inner = next(c for c in pattern.children if (c.is_named or c.type == "_") and "comment" not in c.type)
            if inner.type == "_" and not only:
                label = P("If no case matches")
            else:
                label = P("Case {0}", self.pattern(inner))
                if only:
                    label = P("{0}, if {1}", label, self.condition(only))
            for a in (c for c in self.kids(arm) if c.type == "attribute_item"):
                self.step(a, steps)
            steps.add("Case", label, arm, value)
            self.mode = mode
            with steps.inside(label):
                if value.type == "unit_expression" or value.type == "block" and not self.kids(value):
                    steps.add("Prepare", P("Do nothing here"), value)
                elif value.type == "block":
                    self.block(value, steps)
                else:
                    self.tail(value, steps, mode)
        self.mode = kept

    def looping(self, n, label, body, steps):
        mark = self.first(n, "label")
        if mark:
            steps.add("Prepare", P("The part below is called {0}", self.text(mark)), mark)
        steps.add("Loop", label, n, body)
        mode, self.mode = self.mode, None
        self.body(label, body, steps, "loop")
        self.mode = mode

    def step_loop_expression(self, n, steps):
        self.looping(n, P("Repeat forever"), self.part(n, "body"), steps)

    def step_while_expression(self, n, steps):
        test = self.part(n, "condition")
        label = P("Repeat forever") if self.text(test) == "true" else P("Repeat while {0}", self.condition(test))
        self.looping(n, label, self.part(n, "body"), steps)

    def step_for_expression(self, n, steps):
        value = self.part(n, "value")
        pattern = self.part(n, "pattern")
        label = P("Once for each of {0}", self.say(value)) if pattern.type == "_" else P("For each {0} in {1}", self.named(pattern), self.say(value))
        self.looping(n, label, self.part(n, "body"), steps)

    def step_unsafe_block(self, n, steps):
        body = self.first(n, "block")
        label = P("Do the following without the compiler’s safety checks")
        steps.add("Prepare", label, n, body)
        self.body(None, body, steps)

    def step_macro_invocation(self, n, steps):
        text = self.done(n)
        if getattr(text, "key", "") == "Work out {0}" and getattr(text.parts[0], "key", "") == "the code {0}":  # nothing is known of it
            self.r.later = []
            return steps.unknown(n)
        short = self.text(self.part(n, "macro")).split("::")[-1]
        tag = "Branch" if short == "select" else "Guard" if "assert" in short else "Exit" if short in ("panic", "todo", "unimplemented", "unreachable", "bail") else "Action"
        steps.add(tag, text, n)

    # ---- Definitions ----
    def remark(self, n):
        """The documentation comment above a definition, its first paragraph; labels may stand in between."""
        lines, at, row = [], n.prev_sibling, n.start_point.row
        while at is not None and at.type in ("line_comment", "block_comment", "attribute_item"):
            if at.type != "attribute_item":
                if at.end_point.row - (0 if at.end_point.column else 1) < row - 1 or self.text(at).startswith(("//!", "/*!")):
                    break
                before = at.prev_sibling
                if before is not None and before.end_point.row == at.start_point.row and before.end_point.column:
                    break
                lines.insert(0, self.text(at).strip())
            row, at = at.start_point.row, at.prev_sibling
        kept = []
        for line in lines:
            if kept and re.fullmatch(r"//[/!]?|\*", line.strip()):
                break
            kept.append(line)
        text = self.clean("\n".join(kept))
        return re.sub(r"\[`?([^\]]*?)`?\](?:\([^)]*\)|\[[^\]]*\])?", r"\1", text).replace("`", "") if text else None

    def params(self, n):
        return [self.named(self.part(c, "pattern")) if c.type == "parameter" else self.named(c) for c in self.kids(n) if c.type == "parameter"]

    def step_function_item(self, n, steps):
        name, body, params = self.text(self.part(n, "name")), self.part(n, "body"), self.part(n, "parameters")
        later = any("async" in self.text(c) for c in n.children if c.type == "function_modifiers")
        label = P("Define the function {0}, which runs only when waited for" if later else "Define the function {0}", name)
        steps.add("Prepare", label, (self.r.span(self.part(n, "name"))[0], self.r.span(n)[1]), body)
        first = self.r.span(n)[0]
        self.r.cover(first, self.r.span(self.part(n, "name"))[0])
        gives = self.part(n, "return_type")
        kept, self.mode = self.mode, "return" if gives is not None and self.text(gives) not in ("()", "!") else None
        sign = " ".join(self.r.data[n.start_byte : body.start_byte].decode("utf-8", "replace").split())
        types = {self.text(self.part(c, "pattern")): self.type_name(self.text(self.part(c, "type"))) for c in self.kids(params) if c.type == "parameter"}
        places, self.places = self.places, []
        self.make(n, name, self.params(params), body, sign, name == "main" and not self.owner_name, types)
        self.mode, self.places = kept, places

    def step_function_signature_item(self, n, steps):
        name, params, gives = self.text(self.part(n, "name")), self.part(n, "parameters"), self.part(n, "return_type")
        sign = f"{name}({', '.join(map(str, self.params(params)))})"
        if self.owner_name:
            text = P("Every {0} must offer the function {1}, giving {2}", self.owner_name, sign, self.text(gives)) if gives else P("Every {0} must offer the function {1}", self.owner_name, sign)
        else:
            text = P("There is a function {0}, giving {1}", sign, self.text(gives)) if gives else P("There is a function {0}", sign)
        steps.add("Prepare", text, n)

    def defined(self, n, label, body, steps):
        first = self.r.span(self.part(n, "name") or n)[0]
        steps.add("Prepare", label, (first, self.r.span(n)[1]), body)
        self.r.cover(self.r.span(n)[0], first)

    def seen(self, n):
        """Who may use it: "pub" or "pub(crate)" in front."""
        found = self.first(n, "visibility_modifier")
        if found is None:
            return []
        words = "".join(self.text(found).split())
        return ["public" if words == "pub" else "internal" if words in ("pub(crate)", "crate") else P("only for a part of this program or library")]

    def step_struct_item(self, n, steps):
        name, body = self.text(self.part(n, "name")), self.part(n, "body")
        union = n.type == "union_item"
        label = P("Define {0}, which holds one of these at a time" if union else "Define the structure {0}", name)
        label = marked(label, self.seen(n))
        if body is None:
            self.r.type(name, n, (), self.remark(n))
            return steps.add("Prepare", label, n)
        self.defined(n, label, body, steps)
        if body.type == "ordered_field_declaration_list":
            self.r.cover(*self.r.span(n))  # a "where" line may follow the brackets
            kinds = [self.text(c) for c in body.children_by_field_name("type")]
            self.r.type(name, n, [(str(i), k, body) for i, k in enumerate(kinds)], self.remark(n))
            if kinds:
                with steps.inside():
                    steps.add("Prepare", P("Each object holds {0}", listed(kinds)), body)
            return
        fields = [(self.text(self.part(c, "name")), self.text(self.part(c, "type")), c) for c in self.kids(body) if c.type == "field_declaration"]
        self.r.type(name, n, fields, self.remark(n))
        with steps.inside():
            for c in self.kids(body):
                if c.type == "field_declaration":
                    steps.add("Prepare", marked(P("Each object has {0} ({1})", self.text(self.part(c, "name")), self.text(self.part(c, "type"))),
                                                    self.seen(c)), c)
                else:
                    self.step(c, steps)

    step_union_item = step_struct_item

    def step_enum_item(self, n, steps):
        name, body = self.text(self.part(n, "name")), self.part(n, "body")
        self.defined(n, P("Define the set of choices {0}", name), body, steps)
        choices = [c for c in self.kids(body) if c.type == "enum_variant"]
        self.r.type(name, n, [(self.text(self.part(c, "name")), name, c) for c in choices], self.remark(n))
        with steps.inside():
            plain = not any(self.part(c, "body") or self.part(c, "value") for c in choices) and all(c.type == "enum_variant" for c in self.kids(body))
            if plain and len(choices) > 1 and self.lines(body) <= 4:
                return steps.add("Prepare", P("The choices are {0}", listed(self.text(self.part(c, "name")) for c in choices)), body)
            for c in self.kids(body):
                if c.type != "enum_variant":
                    self.step(c, steps)
                    continue
                choice, data, value = self.text(self.part(c, "name")), self.part(c, "body"), self.part(c, "value")
                if value is not None:
                    text = P("The choice {0}, stored as {1}", choice, self.say(value))
                elif data is not None and data.type == "ordered_field_declaration_list":
                    text = P("The choice {0}, holding {1}", choice, listed(self.text(t) for t in data.children_by_field_name("type")))
                elif data is not None:
                    text = P("The choice {0}, holding {1}", choice, listed(P("{0} ({1})", self.text(self.part(f, "name")), self.text(self.part(f, "type")))
                                                                           for f in self.kids(data) if f.type == "field_declaration"))
                else:
                    text = P("The choice {0}", choice)
                steps.add("Prepare", text, c)

    def items(self, body, steps):
        mode, self.mode = self.mode, None
        with steps.inside():
            for c in self.kids(body):
                self.step(c, steps)
        self.mode = mode

    def step_impl_item(self, n, steps):
        kind, trait, body = self.part(n, "type"), self.part(n, "trait"), self.part(n, "body")
        written = self.text(kind)
        name = self.type_name(written) or written
        if trait is not None:
            not_ = any(c.type == "!" for c in n.children)
            label = P("The type {0} does not offer what {1} asks for" if not_ else "Give the type {0} what {1} asks for", written, self.text(trait))
        else:
            label = P("Add to the type {0}", written)
        if body is None:
            return steps.add("Prepare", label, n)
        steps.add("Prepare", label, n, body)
        usr = f"{self.r.module}:{name}" if name in self.types_here else None
        with self.inside_class(name, usr, [self.type_name(self.text(trait))] if trait is not None else []):
            self.items(body, steps)

    def step_trait_item(self, n, steps):
        name, body, bounds = self.text(self.part(n, "name")), self.part(n, "body"), self.part(n, "bounds")
        label = P("Define what a type must offer to count as {0}", name)
        if bounds is not None:
            label = P("{0}, based on {1}", label, listed(self.text(c) for c in self.kids(bounds)))
        self.defined(n, label, body, steps)
        usr = self.r.type(name, n, (), self.remark(n))
        with self.inside_class(name, usr, []):
            self.items(body, steps)

    def step_associated_type(self, n, steps):
        steps.add("Prepare", P("Every {0} must name a type called {1}", self.owner_name or "", self.text(self.part(n, "name"))), n)

    def step_type_item(self, n, steps):
        steps.add("Prepare", P("The name {0} stands for {1}", self.text(self.part(n, "name")), self.text(self.part(n, "type"))), n)

    def step_const_item(self, n, steps):
        name, value, kind = self.text(self.part(n, "name")), self.part(n, "value"), self.text(self.part(n, "type"))
        changes = any(c.type == "mutable_specifier" for c in n.children)
        if value is None:
            if self.owner_name and n.type == "const_item":
                return steps.add("Prepare", P("Every {0} must set the fixed value {1}", self.owner_name, name), n)
            return steps.add("Prepare", P("Use {0} ({1}), which is kept in another file", name, kind), n)
        words = "The value {0} is shared by the whole program, can be changed and starts as {1}" if changes else "The fixed value {0} is {1}"
        steps.add("Prepare", marked(P(words, name, self.value(value)), self.seen(n)), n)

    step_static_item = step_const_item

    def step_mod_item(self, n, steps):
        name, body = self.text(self.part(n, "name")), self.part(n, "body")
        if body is None:
            return steps.add("Prepare", P("Bring in the module {0}, kept in another file", name), n)
        steps.add("Prepare", P("Define the module {0}", name), n, body)
        with self.inside_class(None, None, []):
            around, self.around = self.around, []
            self.items(body, steps)
            self.around = around

    def step_foreign_mod_item(self, n, steps):
        body = self.part(n, "body")
        language = self.first(self.first(n, "extern_modifier"), "string_literal")
        steps.add("Prepare", P("Use the following, written in {0}", self.quoted(language)[0] if language else "C"), n, body)
        if body is not None:
            self.items(body, steps)

    def step_extern_crate_declaration(self, n, steps):
        name, alias = self.text(self.part(n, "name")), self.part(n, "alias")
        steps.add("Prepare", P("Use {0} (called {1} here)", name, self.text(alias)) if alias else P("Load {0}", name), n)

    def step_macro_definition(self, n, steps):
        name, rules = self.text(self.part(n, "name")), [c for c in self.kids(n) if c.type == "macro_rule"]
        steps.add("Prepare", P("Define the macro {0}", name), (self.r.span(n)[0],) * 2)
        with steps.inside():
            for rule in rules:
                steps.unknown(rule)

    def paths(self, n, before, out):
        """(where from, what, other name) for everything one "use" brings in."""
        join = lambda a, b: f"{a}::{b}" if a else b
        if n.type == "scoped_use_list":
            path = self.part(n, "path")
            self.paths(self.part(n, "list"), join(before, self.text(path)) if path else before, out)
        elif n.type == "use_list":
            for c in self.kids(n):
                self.paths(c, before, out)
        elif n.type == "use_wildcard":
            inner = self.kids(n)
            out.append((join(before, self.text(inner[0])) if inner else before, None, None))
        elif n.type == "use_as_clause":
            out.append((*self.split(join(before, self.text(self.part(n, "path")))), self.text(self.part(n, "alias"))))
        else:
            full = before if n.type == "self" and before else join(before, self.text(n))
            out.append((*self.split(full), None))

    def split(self, path):
        source, _, last = path.rpartition("::")
        return source, last

    def step_use_declaration(self, n, steps):
        found = []
        self.paths(self.part(n, "argument"), "", found)
        passed = any(c.type == "visibility_modifier" for c in n.children)
        groups, parts = {}, []
        for source, name, alias in found:
            if name is None:
                parts.append(P("Pass on everything from {0}" if passed else "Use everything from {0}", source))
                continue
            full = f"{source}::{name}" if source else name
            self.imports[alias or name] = full
            if alias == "_":
                groups.setdefault(source, []).append(name)
            elif alias:
                self.real[alias] = name
                parts.append(P("Pass on {0} (called {1} there)" if passed else "Use {0} (called {1} here)", full, alias))
            else:
                groups.setdefault(source, []).append(name)
        for source, names in groups.items():
            if not source:
                parts.append(P("Pass on {0}" if passed else "Use {0}", listed(names)))
            else:
                parts.append(P("Pass on {0} from {1}" if passed else "Use {0} from {1}", listed(names), source))
        if not parts:
            return steps.unknown(n)
        text = parts[0]
        for p in parts[1:]:
            text = P("{0}. {1}", text, p)
        steps.add("Prepare", text, n)

    # ---- Labels: #[…] ----
    def built(self, n):
        """The words for one condition of #[cfg(…)]: (words, whether it is turned round), or None."""
        found = re.fullmatch(r'\s*(\w+)\s*(?:=\s*"([^"]*)"\s*)?', n)
        if found:
            key, value = found[1], found[2]
            if value is None:
                return P("testing") if key == "test" else key, False
            return (P("the feature {0}", q(value)) if key == "feature" else P("{0} set to {1}", key, q(value))), False
        found = re.fullmatch(r"\s*not\s*\((.*)\)\s*", n, re.S)
        if found:
            inner = self.built(found[1])
            return (inner[0], True) if inner and not inner[1] else None
        return None

    def split_list(self, text):
        parts, depth, at, quoted = [], 0, 0, False
        for i, c in enumerate(text):
            if c == '"':
                quoted = not quoted
            elif not quoted:
                depth += (c == "(") - (c == ")")
                if c == "," and not depth:
                    parts.append(text[at:i])
                    at = i + 1
        parts.append(text[at:])
        return [p for p in parts if p.strip()]

    def only_when(self, text):
        found = self.built(text)
        below = P("what follows")
        if found:
            return P("Only when the program is built without {0}: {1}" if found[1] else "Only when the program is built with {0}: {1}", found[0], below)
        many = re.fullmatch(r"\s*(all|any)\s*\((.*)\)\s*", text, re.S)
        parts = [self.built(p) for p in self.split_list(many[2])] if many else []
        if parts and all(p and not p[1] for p in parts):
            words = parts[0][0]
            for p in parts[1:]:
                words = P("{0} and {1}" if many[1] == "all" else "{0} or {1}", words, p[0])
            return P("Only when the program is built with {0}: {1}", words, below)
        return P("Only when this holds while the program is built, {0}: {1}", code(text), below)

    def step_attribute_item(self, n, steps):
        attribute = self.first(n, "attribute")
        name = self.text(self.kids(attribute)[0])
        given = self.part(attribute, "arguments")
        inner = self.text(given)[1:-1] if given is not None else ""
        whole = n.type == "inner_attribute_item"
        if name == "test" and not inner:
            text = P("The function below is a test")
        elif name == "derive" and inner:
            text = P("Let the compiler write {0} for the definition below", listed(p.strip() for p in self.split_list(inner)))
        elif name == "cfg" and inner and not whole:
            text = self.only_when(inner)
        elif name == "should_panic":
            text = P("The test below passes only if the program stops with an error")
        else:
            written = code(self.text(attribute))
            text = P("An instruction for the compiler, for this whole part: {0}" if whole else "An instruction for the compiler: {0}", written)
        steps.add("Prepare", text, n)

    step_inner_attribute_item = step_attribute_item

    def step_shebang(self, n, steps):
        steps.add("Prepare", P("Tells the system which program runs this file"), n)

    # ---- Links ----
    def wanted(self, n, env):
        on, name, args = self.called(n)
        if on is not None:
            word = self.text(name)
            kind = self.type_of(on, env)
            return word, [f"{kind}.{word}"] if kind else [], len(args)
        if name.type == "generic_function":
            name = self.part(name, "function")
        if name.type not in ("identifier", "scoped_identifier"):
            return None, [], 0
        parts = re.sub(r"::<.*?>", "", self.text(name)).split("::")
        word = parts[-1]
        if len(parts) == 1:
            return word, [word], len(args)
        before = parts[-2]
        if before == "Self":
            before = self.owner_name
        if before and before[:1].isupper():
            return word, [f"{before}.{word}"], len(args)
        return word, [word] if before in ("self", "crate", "super") or parts[0] in self.imports or before in self.modules else [], len(args)

    def type_of(self, n, env):
        if n.type == "self":
            return self.owner_name
        if n.type in ("reference_expression", "try_expression") and self.kids(n):
            return self.type_of(self.kids(n)[-1], env)
        if n.type == "field_expression" and self.part(n, "value").type == "self":
            return self.fields.get(self.owner_name, {}).get(self.text(self.part(n, "field")))
        if n.type == "identifier":
            return env.get(self.text(n))
        return None

    def declares(self, n):
        if n.type != "let_declaration":
            return
        pattern, kind, value = self.part(n, "pattern"), self.part(n, "type"), self.part(n, "value")
        if pattern.type != "identifier":
            return
        if kind is not None:
            yield self.text(pattern), self.type_name(self.text(kind))
            return
        while value is not None and value.type in ("try_expression",):
            value = self.kids(value)[0]
        if value is not None and value.type == "struct_expression":
            yield self.text(pattern), self.type_name(self.text(self.part(value, "name")))
        elif value is not None and value.type == "call_expression":
            f = self.text(self.part(value, "function"))
            if re.search(r"(?:^|::)[A-Z]\w*::(?:new|default|with_\w+|from\w*)$", f):
                yield self.text(pattern), self.type_name(f.rsplit("::", 1)[0])

    def own_fields(self, n):
        if n.type == "field_expression" and self.part(n, "value").type == "self" and self.text(self.part(n, "field")) in self.fields.get(self.owner_name, {}):
            if not (n.parent is not None and n.parent.type == "call_expression" and self.part(n.parent, "function") == n):
                yield self.text(self.part(n, "field"))

    def trace(self, body, record, env):
        super().trace(body, record, env)
        # Calls written inside macros such as println! are calls too.
        stack, fields = [body], set(record["fieldRefs"])
        while stack:
            n = stack.pop()
            if n.id in self.separate and n != body:
                continue
            if n.type == "macro_invocation":
                for value in self.parsed.get(n.id) or ():
                    super().trace(value, record, env)
                    fields |= set(record["fieldRefs"])
                    stack.append(value)
            stack.extend(reversed(n.named_children))
        record["fieldRefs"] = sorted(fields)


def read(reading, root):
    rust = Rust(reading)
    keep = reading.keep
    reading.keep = lambda text: keep(tidy(text))
    stack = [root]
    while stack:
        n = stack.pop()
        if n.type == "function_item":
            name = reading.text(rust.part(n, "name"))
            rust.own_names.add(name)
        elif n.type == "macro_definition":
            rust.own_names.add(reading.text(rust.part(n, "name")))
        elif n.type in ("struct_item", "enum_item", "union_item"):
            name = reading.text(rust.part(n, "name"))
            rust.types_here.add(name)
            body = rust.part(n, "body")
            if body is not None and body.type == "field_declaration_list":
                rust.fields[name] = {reading.text(rust.part(c, "name")): rust.type_name(reading.text(rust.part(c, "type"))) for c in body.named_children if c.type == "field_declaration"}
        elif n.type == "mod_item":
            rust.modules.add(reading.text(rust.part(n, "name")))
        stack.extend(n.named_children)
    steps = Steps(reading, P("the program"))
    rust.block_of_file(root, steps)
