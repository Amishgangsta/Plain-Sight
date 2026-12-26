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
"""C#: from the parser's tree to everyday steps."""
import re
from analyze_code import Steps
from phrases import P, Act, Phrase, as_step, binary, code, item, listed, member, new, q, set_to, unary, whether, say_marks, marked, stays, marked_kind
from rules.common import Common
from rules.switches import Switches

KNOWN = {
    ("Console.WriteLine", 0): "Print an empty line", ("Console.WriteLine", 1): "Print {0}", ("Console.Write", 1): "Print {0}", ("Console.WriteLine", None): "Print {0}",
    ("Console.Error.WriteLine", 1): "Print the error {0}", ("Console.ReadLine", 0): "the line typed in", ("Environment.Exit", 1): "Stop the program with the code {0}",
    ("Math.Max", 2): "the largest of {0} and {1}", ("Math.Min", 2): "the smallest of {0} and {1}", ("Math.Abs", 1): "{0} without its sign",
    ("Math.Sqrt", 1): "the square root of {0}", ("Math.Pow", 2): "{0} to the power of {1}", ("Math.Round", 1): "{0} rounded to a whole number",
    ("Math.Floor", 1): "{0} rounded down", ("Math.Ceiling", 1): "{0} rounded up", ("int.Parse", 1): "the whole number in {0}", ("nameof", 1): "the name {0}",
    ("string.IsNullOrEmpty", 1): "{0} is missing or empty", ("string.IsNullOrWhiteSpace", 1): "{0} is missing or empty",
    ("String.IsNullOrEmpty", 1): "{0} is missing or empty", ("String.IsNullOrWhiteSpace", 1): "{0} is missing or empty",
    ("string.Join", 2): "the items of {1} joined with {0}", ("Task.Delay", 1): "a wait of {0} milliseconds", ("Task.WhenAll", None): "the results once all of {0} finish",
    ("ReferenceEquals", 2): "{0} is the same object as {1}", ("File.ReadAllText", 1): "all text in the file {0}", ("File.Exists", 1): "the file {0} exists",
}
KNOWN_ON = {
    ("Equals", 1): "{0} equals {1}", ("Contains", 1): "{0} contains {1}", ("ContainsKey", 1): "{0} has {1}", ("StartsWith", 1): "{0} starts with {1}",
    ("EndsWith", 1): "{0} ends with {1}", ("ToLower", 0): "{0} in lower case", ("ToLowerInvariant", 0): "{0} in lower case", ("ToUpper", 0): "{0} in capitals",
    ("ToUpperInvariant", 0): "{0} in capitals", ("Trim", 0): "{0} without spaces at the ends", ("Substring", 1): "the part of {0} from position {1} on",
    ("Split", 1): "{0} split at each {1}", ("Replace", 2): "{0} with {1} replaced by {2}", ("IndexOf", 1): "the position of {1} in {0}", ("ToString", 0): "{0} as text",
    ("Add", 1): "Put {1} into {0}", ("AddRange", 1): "Put everything in {1} into {0}", ("Add", 2): "Store {2} under {1} in {0}", ("Remove", 1): "Remove {1} from {0}",
    ("Clear", 0): "Empty {0}", ("Dispose", 0): "Close {0}", ("Close", 0): "Close {0}", ("Count", 0): "the number of items in {0}", ("Any", 0): "{0} has any items",
    ("Where", 1): "the items of {0} that pass {1}", ("Select", 1): "{0} with each item changed by {1}", ("ToList", 0): "{0} as a list", ("ToArray", 0): "{0} as a list",
    ("First", 0): "the first item of {0}", ("FirstOrDefault", 0): "the first item of {0}, if there is one", ("Last", 0): "the last item of {0}",
    ("OrderBy", 1): "{0} sorted by {1}", ("GetType", 0): "the type of {0}", ("ConfigureAwait", 1): "{0}",
}


class CSharp(Common):
    DEFINITIONS = ("namespace_declaration", "class_declaration", "interface_declaration", "struct_declaration", "enum_declaration", "record_declaration",
                   "method_declaration", "constructor_declaration", "property_declaration", "local_function_statement")
    CALLS = ("invocation_expression",)
    NEW = ("object_creation_expression",)
    COMPOUND = (*Common.COMPOUND, "is_expression", "as_expression", "cast_expression", "is_pattern_expression", "switch_expression", "lambda_expression")
    TEXTS = ("string_literal", "verbatim_string_literal", "raw_string_literal", "interpolated_string_expression")
    PLAIN = ("identifier", "integer_literal", "real_literal", "character_literal", "boolean_literal", "null_literal", "member_access_expression")
    KNOWN, KNOWN_ON = KNOWN, KNOWN_ON
    NAMES = {"class": "Define the class {0}", "interface": "Define the interface {0}", "enum": "Define the set of choices {0}", "record": "Define the record {0}",
             "struct": "Define the structure {0}"}
    ENDS = (*Common.ENDS, "goto_statement")

    def bare(self, n):
        """The value inside an argument, an element or brackets of the parser's own."""
        while n.type in ("argument", "expression_element", "collection_element", "attribute_argument", "arrow_expression_clause"):
            n = (self.kids(n) or n.children)[-1]  # "this" and "base" are words of the grammar, not named parts
        return n

    # Values
    plain = Common.plain
    say_integer_literal = say_real_literal = say_boolean_literal = say_predefined_type = say_generic_name = say_qualified_name = say_alias_qualified_name = plain
    say_array_type = say_nullable_type = say_implicit_type = say_pointer_type = say_tuple_type = say_ref_type = say_function_pointer_type = plain
    say_character_literal = Common.raw_text
    say_base = lambda self, n: P("the class this one is based on")
    say_typeof_expression = lambda self, n: P("the type {0}", self.text(self.part(n, "type")))
    say_sizeof_expression = lambda self, n: P("the size of {0}", self.text(self.part(n, "type")))
    say_discard = lambda self, n: P("anything")

    def say_boolean_literal(self, n):
        return P("true") if self.text(n) == "true" else P("false")

    def say_default_expression(self, n):
        kind = self.part(n, "type")
        return P("the empty value of {0}", self.text(kind)) if kind else P("the empty value")

    def say_string_literal(self, n):
        return q(self.text(n)[1:].rstrip("u8")[:-1] if self.text(n).endswith("u8") else self.text(n)[1:-1])

    def say_verbatim_string_literal(self, n):
        return q(self.text(n)[2:-1].replace('""', '"'))

    def say_raw_string_literal(self, n):
        return q(" ".join(self.text(n).strip('"').split()))

    def say_interpolated_string_expression(self, n):
        parts = []
        for c in n.named_children:
            if c.type == "interpolation":
                inner = [k for k in self.kids(c) if k.type not in ("interpolation_brace", "interpolation_format_clause", "interpolation_alignment_clause")]
                parts.append(self.side(inner[0]))
            elif c.type in ("string_content", "escape_sequence"):
                text = q(self.text(c))
                parts[-1:] = [q(self.text(before) + self.text(c))] if parts and (before := c.prev_named_sibling) and before.type in ("string_content", "escape_sequence") and not isinstance(parts[-1], Phrase) else [*parts[-1:], text]
        return self.joined(parts)

    def say_argument(self, n):
        name, inner = self.part(n, "name"), self.bare(n)
        text = self.value(inner)
        if inner.type != "declaration_expression" and any(self.text(c) == "out" for c in n.children):
            text = P("{0} (to be filled in)", text)
        return set_to(self.text(name), text) if name and name != inner else text

    say_expression_element = say_collection_element = lambda self, n: self.say(self.bare(n))
    say_attribute_argument = say_argument

    def unusual(self, a):
        return a.type == "argument" and (self.part(a, "name") is not None or any(self.text(c) in ("out", "ref") for c in a.children))

    def say_declaration_expression(self, n):
        name = self.part(n, "name") or self.kids(n)[-1]
        return P("{0} (to be filled in)", self.say(name))

    def say_parenthesized_variable_designation(self, n):
        return listed(self.say(c) for c in self.kids(n))

    def say_member_access_expression(self, n):
        on, name = self.part(n, "expression"), self.text(self.part(n, "name"))
        if name in ("Length", "Count"):
            return P("the number of items in {0}", self.side(on))
        # DateTimeKind.Utc is a name of its own; Reader.Value, with Reader kept in the object, is not.
        fixed = on.type == "identifier" and self.text(on)[:1].isupper() and self.text(on) not in self.fields.get(self.owner_name, {})
        return self.text(n) if fixed or on.type in ("predefined_type", "alias_qualified_name") else member(name, self.side(on))

    def bound(self, n):
        """What stands before the ?. this part belongs to; nothing when it is an entry in { [key] = value }."""
        at = n
        while at.parent and at.parent.type != "initializer_expression" and at.parent.type != "conditional_access_expression" or self.part(at.parent, "condition") == at:
            at = at.parent
        return self.part(at.parent, "condition") if at.parent and at.parent.type != "initializer_expression" else None

    def say_member_binding_expression(self, n):
        name = self.text(self.part(n, "name"))
        return P("the number of items in {0}", self.side(self.bound(n))) if name in ("Length", "Count") else member(name, self.side(self.bound(n)))

    def say_element_binding_expression(self, n):
        on = self.bound(n)
        keys = listed(self.values(self.kids(n)))
        return item(keys, self.side(on)) if on else P("the entry at {0}", keys)

    def say_conditional_access_expression(self, n):
        return P("{0}, if available", self.say(self.kids(n)[-1]))

    def say_element_access_expression(self, n):
        keys = self.kids(self.part(n, "subscript"))
        inner = self.bare(keys[0])
        on = self.side(self.part(n, "expression"))
        if len(keys) == 1 and inner.type == "range_expression":
            return P("the part {0} of {1}", self.say(inner), on)
        return item(listed(self.values(keys)), on, len(keys) == 1 and inner.type == "integer_literal")

    def say_range_expression(self, n):
        ends = {"start": None, "end": None}
        for c in self.kids(n):
            ends["end" if any(b.type == ".." and b.start_byte < c.start_byte for b in n.children) else "start"] = self.say(c)
        a, b = ends.values()
        if a and b:
            return P("from position {0} to just before {1}", a, b)
        return P("from position {0} on", a) if a else P("before position {0}", b) if b else P("from start to end")

    def called(self, n):
        f, args = self.part(n, "function"), self.kids(self.part(n, "arguments"))
        if f.type == "member_access_expression":
            return self.part(f, "expression"), self.part(f, "name"), args
        if f.type == "member_binding_expression":
            return self.bound(f), self.part(f, "name"), args
        return None, f, args

    def say_invocation_expression(self, n):
        return self.call(n)

    def say_initializer_expression(self, n):
        named = any(c.type == "assignment_expression" for c in self.kids(n))
        return self.group(n, "group" if named else "list", self.kids(n), self.initial)

    def initial(self, n):
        if n.type == "assignment_expression":
            return set_to(self.say(self.part(n, "left")), self.value(self.part(n, "right")))
        return self.value(self.bare(n))

    def say_object_creation_expression(self, n):
        given, start = self.part(n, "arguments"), self.part(n, "initializer")
        made = new(self.text(self.part(n, "type")), self.values(self.kids(given)) if given else [])
        return P("{0}, holding {1}", made, self.say(start)) if start and self.kids(start) else made

    def say_implicit_object_creation_expression(self, n):
        given, start = self.first(n, "argument_list"), self.first(n, "initializer_expression")
        values = self.values(self.kids(given)) if given else []
        made = P("a new object of that type using {0}", listed(values)) if values else P("a new object of that type")
        return P("{0}, holding {1}", made, self.say(start)) if start and self.kids(start) else made

    def say_anonymous_object_creation_expression(self, n):
        pairs, at = [], None
        for i, c in enumerate(n.children):  # name = value, or a value that keeps its own name
            if c.type == "=":
                at = n.children[i - 1]
            elif c.is_named and "comment" not in c.type and not (i + 1 < len(n.children) and n.children[i + 1].type == "="):
                pairs.append((at, c))
                at = None
        texts = {c.id: set_to(self.text(name), self.value(c)) if name else self.value(c) for name, c in pairs} if self.lines(n) < 3 else None
        by = {c.id: name for name, c in pairs}
        say = lambda c: texts[c.id] if texts else set_to(self.text(by[c.id]), self.value(c)) if by[c.id] else self.value(c)

        def rows(steps):
            with steps.inside():
                for name, c in pairs:
                    steps.add("Prepare", say(c), (self.r.span(name or c)[0], self.r.span(c)[1]))

        return self.group(n, "group", [c for _, c in pairs], say, rows)

    def say_implicit_array_creation_expression(self, n):
        return self.say(self.first(n, "initializer_expression"))

    def say_array_creation_expression(self, n):
        start = self.first(n, "initializer_expression")
        if start:
            return self.say(start)
        kind = self.part(n, "type")
        sizes = [self.say(c) for r in kind.children_by_field_name("rank") for c in self.kids(r)]
        name = self.text(self.part(kind, "type"))
        return P("a new list with room for {0} {1}", P("{0} times {1}", *sizes[:2]) if len(sizes) > 1 else sizes[0], name) if sizes else P("an empty list")

    say_stackalloc_expression = say_array_creation_expression
    say_implicit_stackalloc_expression = say_implicit_array_creation_expression

    def say_collection_expression(self, n):
        return self.group(n, "list", [self.bare(c) for c in self.kids(n)], self.value)

    def say_spread_element(self, n):
        return P("everything in {0}", self.say(self.kids(n)[0]))

    def say_tuple_expression(self, n):
        return self.group(n, "list", self.kids(n), self.say)

    def say_cast_expression(self, n):
        return self.cast(self.side(self.part(n, "value")), self.text(self.part(n, "type")))

    def say_as_expression(self, n):
        return P("{0} as a {1}, or nothing if it is something else", self.side(self.part(n, "left")), self.text(self.part(n, "right")))

    def say_is_expression(self, n):
        return P("{0} is a kind of {1}", self.side(self.part(n, "left")), self.text(self.part(n, "right")))

    def say_prefix_unary_expression(self, n):
        op, value = self.text(n.children[0]), self.kids(n)[0]
        if op in ("++", "--"):
            return self.say_update_expression(n)
        if op == "!":
            return unary("not", self.test(value))
        words = {"^": "position {0} from the end", "&": "the address of {0}", "*": "what {0} points to"}
        return P(words[op], self.side(value)) if op in words else unary(op, self.side(value))

    def say_postfix_unary_expression(self, n):
        return self.say(self.kids(n)[0]) if self.text(n.children[-1]) == "!" else self.say_update_expression(n)

    say_unary_expression = say_prefix_unary_expression

    def say_await_expression(self, n):
        return unary("await", self.say(self.kids(n)[0]))

    def say_throw_expression(self, n):
        return P("an error is raised: {0}", self.say(self.kids(n)[0]))

    def say_checked_expression(self, n):
        return self.say(self.kids(n)[0])

    def say_ref_expression(self, n):
        return P("the place of {0} itself", self.say(self.kids(n)[0]))

    def say_with_expression(self, n):
        value, *changed = self.kids(n)
        return P("a copy of {0} with {1}", self.side(value), listed(self.with_part(c) for c in changed))

    def with_part(self, n):
        a, b = (self.part(n, "left") or self.kids(n)[0]), (self.part(n, "right") or self.kids(n)[-1])
        return set_to(self.say(a), self.value(b))

    def say_lambda_expression(self, n):
        given, body = self.part(n, "parameters"), self.part(n, "body")
        return self.small(n, self.params(given) if given.type == "parameter_list" else [self.text(given)], body)

    def say_anonymous_method_expression(self, n):
        given = self.part(n, "parameters")
        return self.small(n, self.params(given) if given else [], self.first(n, "block"))

    def say_query_expression(self, n):
        """from x in y where … orderby … select …"""
        parts, result = [], None
        for c in self.kids(n):
            kids = self.kids(c)
            if c.type == "from_clause":
                parts.append(("{0}, for each {1} in {2}", self.text(self.part(c, "name")), self.say(kids[-1])))
            elif c.type == "where_clause":
                parts.append(("{0}, only where {1}", self.test(kids[0])))
            elif c.type == "order_by_clause":
                parts.append(("{0}, sorted by {1}", listed(self.say(k) for k in kids)))
            elif c.type == "let_clause":
                parts.append(("{0}, with {1}", set_to(self.text(self.part(c, "name")), self.value(kids[-1]))))
            elif c.type == "join_clause":
                parts.append(("{0}, matched with {1}", P("the code {0}", code(self.text(c)))))
            elif c.type == "group_clause":
                result = P("{0} grouped by {1}", self.say(kids[0]), self.say(kids[-1]))
            elif c.type == "select_clause":
                result = self.value(kids[0])
            else:
                parts.append(("{0}, with {1}", self.text(c)))
        text = P("a series of {0}", result)
        for words, *values in parts:
            text = P(words, text, *values)
        return text

    # Patterns
    def fits(self, on, n):
        """x is <pattern>, as a test about x."""
        kids = self.kids(n)
        if n.type == "constant_pattern":
            return P("{0} is not set", on) if kids[0].type == "null_literal" else binary("==", on, self.say(kids[0]))
        if n.type == "negated_pattern":
            return unary("not", self.fits(on, kids[0]))
        if n.type == "relational_pattern":
            return binary(self.text(n.children[0]), on, self.say(kids[0]))
        if n.type in ("or_pattern", "and_pattern"):
            return binary("or" if n.type == "or_pattern" else "and", self.fits(on, self.part(n, "left")), self.fits(on, self.part(n, "right")))
        if n.type == "parenthesized_pattern":
            return P("({0})", self.fits(on, kids[0]))
        if n.type == "type_pattern":
            return P("{0} is a kind of {1}", on, self.text(n))
        if n.type == "declaration_pattern":
            return P("{0} (called {1} here)", P("{0} is a kind of {1}", on, self.text(self.part(n, "type"))), self.say(self.part(n, "name") or kids[-1]))
        if n.type == "var_pattern":
            return P("{0} (called {1} here)", on, self.say(kids[-1]))
        if n.type == "recursive_pattern" and self.text(n).replace(" ", "") == "{}":
            return P("{0} is set", on)
        return P("{0} fits the pattern {1}", on, code(self.text(n)))

    def pattern(self, n):
        """A pattern by itself, as in a case."""
        kids = self.kids(n)
        if n.type == "constant_pattern":
            return self.say(kids[0])
        if n.type == "negated_pattern":
            return P("anything but {0}", self.pattern(kids[0]))
        if n.type == "relational_pattern":
            return P({">": "more than {0}", "<": "less than {0}", ">=": "at least {0}", "<=": "at most {0}"}[self.text(n.children[0])], self.say(kids[0]))
        if n.type in ("or_pattern", "and_pattern"):
            return binary("or" if n.type == "or_pattern" else "and", self.pattern(self.part(n, "left")), self.pattern(self.part(n, "right")))
        if n.type == "parenthesized_pattern":
            return P("({0})", self.pattern(kids[0]))
        if n.type == "declaration_pattern":
            return P("a {0} (called {1})", self.text(self.part(n, "type")), self.say(self.part(n, "name") or kids[-1]))
        if n.type == "var_pattern":
            return P("anything (called {0})", self.say(kids[-1]))
        if n.type == "discard":
            return P("anything")
        if n.type in ("type_pattern", "identifier", "qualified_name", "generic_name", "predefined_type"):
            return self.text(n)
        return P("the pattern {0}", code(self.text(n)))

    def say_is_pattern_expression(self, n):
        return self.fits(self.side(self.part(n, "expression")), self.part(n, "pattern"))

    def arms(self, n):
        return [c for c in self.kids(n) if c.type == "switch_expression_arm"]

    def say_switch_expression(self, n):
        arms, on = self.arms(n), self.say(self.kids(n)[0])

        def rows(steps):
            with steps.inside():
                for a in arms:
                    pattern, *more = self.kids(a)
                    only = next((c for c in more if c.type == "when_clause"), None)
                    label = P("If no case matches") if pattern.type == "discard" and not only else P("Case {0}", self.pattern(pattern))
                    label = P("{0}, if {1}", label, self.test(self.kids(only)[0])) if only else label
                    steps.add("Case", label, a, more[-1])
                    with steps.inside(label):
                        steps.add("Return", P("The outcome of this case is {0}", self.value(more[-1])), more[-1])

        self.r.apart((self.r.span(arms[0])[0] - 1, self.r.span(arms[-1])[1] + 1) if arms else n, rows)
        return P("the outcome of the case chosen below using {0}", on)

    # Definitions
    def params(self, n):
        out = []
        for c in self.kids(n):
            if c.type == "identifier" and self.part(n, "name") == c:
                out.append(P("any further {0}", self.text(c)))
            if c.type != "parameter":
                continue
            name = self.text(self.part(c, "name"))
            start = next((k for i, k in enumerate(c.children) if i and c.children[i - 1].type == "="), None)
            out.append(P("{0} (default {1})", name, self.say(start)) if start else P("any further {0}", name) if re.match(r"(?:\[[^\]]*\]\s*)?params\b", self.text(c)) else name)
        return out

    def types(self, n):
        return {self.text(self.part(c, "name")): self.plain_name(self.text(self.part(c, "type"))) for c in self.kids(n) if c.type == "parameter" and self.part(c, "type")}

    def labels(self, n, steps):
        for part in self.kids(n):
            for a in self.kids(part) if part.type == "attribute_list" else []:
                if a.type != "attribute":
                    continue
                name, given = self.text(self.part(a, "name")), self.first(a, "attribute_argument_list")
                values = [set_to(self.text(self.part(c, "name")), self.say(self.kids(c)[-1])) if self.part(c, "name") else self.say(self.kids(c)[-1]) for c in self.kids(given)] if given else []
                steps.add("Prepare", P("Mark the definition below with {0}: {1}", name, listed(values)) if values else P("Mark the definition below with {0}", name), a)

    def modifiers(self, n):
        return [self.text(c) for c in n.children if c.type == "modifier"]

    def introduce(self, n, steps):
        self.labels(n, steps)
        if "override" in self.modifiers(n):
            at = next(c for c in n.children if self.text(c) == "override")
            steps.add("Prepare", P("The function below replaces the one of the class or interface this is based on"), at)

    def head(self, n, name, params):
        kind = self.part(n, "returns", "type")
        return " ".join([*self.modifiers(n), *([self.text(kind)] if kind else []), name + params])

    def from_name(self, n):
        """From the line of the name on: what stands above it, such as attributes, has steps of its own."""
        return self.r.span(self.part(n, "name") or n)[0], self.r.span(n)[1]

    def function(self, n, steps, name, words, params=None, start=False):
        self.introduce(n, steps)
        body = self.part(n, "body") or self.first(n, "block", "arrow_expression_clause")
        given = self.params(params) if params else []
        if not body:
            kind = self.text(self.part(n, "returns", "type"))
            text = f"{name}({', '.join(given)})"
            return steps.add("Prepare", P("Every {0} must offer the function {1}, giving {2}", self.owner_name or "", text, kind) if kind not in ("", "void")
                             else P("Every {0} must offer the function {1}", self.owner_name or "", text), self.from_name(n))
        steps.add("Prepare", P(words, name), self.from_name(n), body)
        self.make(n, name, given, self.bare(body), self.head(n, name, self.text(params) if params else ""), start, self.types(params) if params else None, body,
                  gives=n.type not in ("constructor_declaration", "destructor_declaration") and self.text(self.part(n, "returns", "type")) not in ("void", "Task", "ValueTask"))

    def step_method_declaration(self, n, steps):
        name = self.text(self.part(n, "name"))
        self.function(n, steps, name, "Define the function {0}", self.part(n, "parameters"), name == "Main" and "static" in self.modifiers(n))

    def step_local_function_statement(self, n, steps):
        self.function(n, steps, self.text(self.part(n, "name")), "Define the function {0}", self.part(n, "parameters"))

    def step_constructor_declaration(self, n, steps):
        self.function(n, steps, self.text(self.part(n, "name")), "Define how a new {0} is set up", self.part(n, "parameters"))
        start = self.first(n, "constructor_initializer")
        if start and self.r.functions:
            which = P("Start with the setup of the class this one is based on") if any(c.type == "base" for c in start.children) else P("Start with another setup of this class")
            values = self.values(self.kids(self.first(start, "argument_list")))
            inner = Steps(self.r, "")
            inner.add("Action", P("{0}, using {1}", which, listed(values)) if values else which, start)
            next(f for f in self.r.functions if f["line"] == self.r.span(n)[0])["rows"][:0] = inner.rows

    def step_destructor_declaration(self, n, steps):
        self.function(n, steps, "~" + self.text(self.part(n, "name")), "Define what happens when an object is cleared away: {0}", self.part(n, "parameters"))

    def step_operator_declaration(self, n, steps):
        self.function(n, steps, "operator " + self.text(self.part(n, "operator")), "Define what {0} does with these objects", self.part(n, "parameters"))

    def step_conversion_operator_declaration(self, n, steps):
        self.function(n, steps, "operator " + self.text(self.part(n, "type")), "Define what {0} does with these objects", self.part(n, "parameters"))

    def step_delegate_declaration(self, n, steps):
        self.labels(n, steps)
        given = listed(self.params(self.part(n, "parameters")))
        text = P("Name a kind of function {0}", self.text(self.part(n, "name")))
        steps.add("Prepare", P("{0}, given {1}", text, given) if given else text, self.from_name(n))

    def step_property_declaration(self, n, steps):
        self.introduce(n, steps)
        name = "this[]" if n.type == "indexer_declaration" else self.text(self.part(n, "name"))
        kind, access, value = self.text(self.part(n, "type")), self.part(n, "accessors"), self.part(n, "value")
        at = self.from_name(n)
        if value and value.type == "arrow_expression_clause":
            steps.add("Prepare", P("Define what reading {0} gives", name), at, value)
            return self.make(n, name, self.params(self.part(n, "parameters")) if self.part(n, "parameters") else [], self.bare(value), self.head(n, name, ""), header=value)
        parts = [c for c in self.kids(access) if c.type == "accessor_declaration"] if access else []
        has = P("All objects of the class share {0} ({1})" if "static" in self.modifiers(n) else "Each object has {0} ({1})", name, kind)
        if parts and not any(self.text(self.part(c, "name")) in ("set", "init", "add") for c in parts):
            has = P("{0}, which can only be read", has)
        has = marked(P("{0}, starting as {1}", has, self.value(value)) if value else has, self.modifiers(n))
        for c in parts:
            own = say_marks(self.modifiers(c))
            if own:
                has = P("{0}. {1}", has, P("Reading it is marked as: {0}" if self.text(self.part(c, "name")) == "get" else "Changing it is marked as: {0}", own))
            if self.text(self.part(c, "name")) == "init":
                has = P("{0}. {1}", has, P("It can only be set while the object is made"))
        steps.add("Prepare", has, at, next((c for c in parts if self.part(c, "body")), None))
        for c in parts:
            body, what = self.part(c, "body"), self.text(self.part(c, "name"))
            if not body:
                self.r.cover(*self.r.span(c))
                continue
            words = {"get": "Define what reading {0} gives", "add": "Define what happens when someone starts listening to {0}", "remove": "Define what happens when someone stops listening to {0}"}
            with steps.inside():
                steps.add("Prepare", P(words.get(what, "Define what happens when {0} is changed"), name), c, body)
            self.make(c, f"{name}.{what}", [] if what == "get" else ["value"], self.bare(body), header=body, gives=what == "get")

    step_indexer_declaration = step_property_declaration

    def step_event_declaration(self, n, steps):
        self.step_property_declaration(n, steps)

    def step_field_declaration(self, n, steps):
        self.labels(n, steps)
        inner = self.first(n, "variable_declaration")
        kind, marks = self.text(self.part(inner, "type")), self.modifiers(n)
        event = n.type == "event_field_declaration"
        for d in self.kids(inner):
            if d.type != "variable_declarator":
                continue
            name, value = self.text(self.part(d, "name")), self.initial_value(d)
            words = ("Each object can announce {0} ({1})" if event else "The fixed value {0} is {1}" if "const" in marks and value
                     else "All objects of the class share {0} ({1})" if "static" in marks or "const" in marks else "Each object has {0} ({1})")
            if words.startswith("The fixed"):
                text = P(words, name, self.value(value))
            else:
                text = P("{0}, starting as {1}", P(words, name, kind), self.value(value)) if value else P(words, name, kind)
            steps.add("Prepare", marked(text, marks), (self.r.span(self.part(inner, "type"))[0], self.r.span(n)[1]))

    step_event_field_declaration = step_field_declaration

    def initial_value(self, d):
        """The value a variable starts with."""
        return next((c for i, c in enumerate(d.children) if i and d.children[i - 1].type == "=" and c.is_named), None)

    def fields_of(self, body, params, name):
        fields = [(self.text(self.part(c, "name")), self.text(self.part(c, "type")), c) for c in (self.kids(params) if params else []) if c.type == "parameter"]
        for c in self.kids(body) if body else []:
            if c.type in ("field_declaration", "event_field_declaration"):
                inner = self.first(c, "variable_declaration")
                fields += [(self.text(self.part(d, "name")), self.text(self.part(inner, "type")), d) for d in self.kids(inner) if d.type == "variable_declarator"]
            elif c.type == "property_declaration" and self.part(c, "accessors"):
                fields.append((self.text(self.part(c, "name")), self.text(self.part(c, "type")), c))
            elif c.type == "enum_member_declaration":
                fields.append((self.text(self.part(c, "name")), name, c))
        return fields

    def kind(self, n, steps):
        """A class, interface, structure, enum or record."""
        self.labels(n, steps)
        name, body, params = self.text(self.part(n, "name")), self.part(n, "body"), self.first(n, "parameter_list")
        bases = [self.text(c.child_by_field_name("type") if c.type == "primary_constructor_base_type" else c) for c in self.kids(self.first(n, "base_list")) if c.type != "argument_list"] if self.first(n, "base_list") else []
        text = P(self.NAMES[n.type.split("_")[0]], name)
        text = marked_kind(P("{0}, based on {1}", text, listed(bases)) if bases else text, self.modifiers(n))
        text = P("{0} (no objects are made of it)", text) if "static" in self.modifiers(n) else text
        steps.add("Prepare", text, self.from_name(n), body)
        fields = self.fields_of(body, params, name)
        names = [self.plain_name(b) for b in bases]
        usr = self.r.type(name, n, fields, self.remark(n), names)
        self.fields[name] = {**self.fields.get(name, {}), **{f: self.plain_name(t) for f, t, _ in fields}}
        self.separate.add(n.id)
        with steps.inside(), self.inside_class(name, usr, names):
            if params and self.kids(params):
                steps.add("Prepare", P("Each object holds {0}", listed(self.params(params))), params)
            members = self.kids(body) if body else []
            choices = [c for c in members if c.type == "enum_member_declaration"]
            if len(choices) > 1 and self.lines(body) <= 2 and not any(self.part(c, "value") for c in choices):
                return steps.add("Prepare", P("The choices are {0}", listed(self.text(self.part(c, "name")) for c in choices)), body)
            for c in members:
                self.step(c, steps)

    step_class_declaration = step_interface_declaration = step_struct_declaration = step_enum_declaration = step_record_declaration = kind

    def step_enum_member_declaration(self, n, steps):
        self.labels(n, steps)
        name, value = self.text(self.part(n, "name")), self.part(n, "value")
        steps.add("Prepare", P("The choice {0}, stored as {1}", name, self.say(value)) if value else P("The choice {0}", name), self.from_name(n))

    def step_namespace_declaration(self, n, steps):
        body = self.part(n, "body")
        text = P("The code below belongs to {0}", self.text(self.part(n, "name")))
        if body:
            steps.add("Prepare", text, n, body)
            return self.block_of(body, steps)
        rest = [c for c in self.kids(n) if c != self.part(n, "name")]
        steps.add("Prepare", text, (self.r.span(n)[0],) * 2)
        for c in rest:
            self.step(c, steps)

    step_file_scoped_namespace_declaration = step_namespace_declaration

    def step_declaration_list(self, n, steps):
        self.block_of(n, steps)

    def step_using_directive(self, n, steps):
        kids, alias = self.kids(n), self.part(n, "name")
        if alias:
            return steps.add("Prepare", P("Use {0} (called {1} here)", self.text(kids[-1]), self.text(alias)), n)
        steps.add("Prepare", P("Use everything from {0}", self.text(kids[-1])), n)

    def step_extern_alias_directive(self, n, steps):
        steps.add("Prepare", P("Use everything from {0}", self.text(self.kids(n)[0])), n)

    def step_global_attribute(self, n, steps):
        for a in self.kids(n):
            if a.type == "attribute":
                given = self.first(a, "attribute_argument_list")
                name = self.text(self.part(a, "name"))
                steps.add("Prepare", P("Mark the whole program with {0}: {1}", name, listed(self.say(self.kids(c)[-1]) for c in self.kids(given))) if given and self.kids(given)
                          else P("Mark the whole program with {0}", name), n)

    def step_global_statement(self, n, steps):
        self.step(self.kids(n)[0], steps)

    # Statements
    def done(self, e):
        if e.type in ("prefix_unary_expression", "postfix_unary_expression") and "+-" and self.text(e)[:2] in ("++", "--") or self.text(e)[-2:] in ("++", "--") and e.type == "postfix_unary_expression":
            act = self.step_of_change(e)[0]
            return P(act.key[0].upper() + act.key[1:], *act.parts)
        if e.type == "conditional_access_expression":
            return P("If {0} is set: {1}", self.say(self.part(e, "condition")), self.done(self.kids(e)[-1]))
        if e.type == "await_expression":
            return P("Wait for: {0}", self.waited(self.kids(e)[0]))
        return super().done(e)

    def waited(self, e):
        return self.say(e)

    def change(self, e):
        left, right, op = self.part(e, "left"), self.part(e, "right"), self.text(self.part(e, "operator"))
        if op in ("+=", "-=") and (right.type in ("lambda_expression", "anonymous_method_expression") or right.type == "identifier" and self.text(right) in self.own_names):
            words = "Whenever {0} happens, run {1}" if op == "+=" else "When {0} happens, no longer run {1}"
            return P(words, self.say(left), self.say(right))
        if op == "??=":
            return P("If {0} is missing, set it to {1}", self.say(left), self.value(right))
        if left.type == "tuple_expression":
            return P("Set {0} to the parts of {1}", listed(self.say(c) for c in self.kids(left)), self.value(right))
        return super().change(e)

    def assigned(self, n):
        return self.value(self.part(n, "right")) if self.text(self.part(n, "operator")) == "=" else super().assigned(n)

    def step_local_declaration_statement(self, n, steps):
        inner = self.first(n, "variable_declaration")
        closes = any(c.type == "using" for c in n.children)
        for d in self.kids(inner):
            if d.type != "variable_declarator":
                continue
            value = self.initial_value(d)
            name = self.part(d, "name")
            name = self.text(name) if name else self.say(self.kids(d)[0])
            text = P("Set {0} to {1}", name, self.value(value)) if value else P("Declare {0} as {1}", name, self.text(self.part(inner, "type")))
            text = stays(text) if "const" in self.modifiers(n) else text
            steps.add("Prepare", P("{0}. It is closed at the end of this block", text) if closes else text, n)

    def step_for_statement(self, n, steps):
        start = []
        for c in n.children_by_field_name("initializer"):
            if c.type == "variable_declaration":
                start += [set_to(self.text(self.part(d, "name")), self.value(self.initial_value(d))) for d in self.kids(c) if d.type == "variable_declarator" and self.initial_value(d)]
            else:
                start.append(set_to(self.say(self.part(c, "left")), self.assigned(c)) if c.type == "assignment_expression" else self.say(c))
        after = self.after_round([c for c in n.children_by_field_name("update") if c.is_named])
        self.loop(n, start, self.part(n, "condition"), after, self.part(n, "body"), steps)

    def step_foreach_statement(self, n, steps):
        words = "For each {0} in {1}, waiting for each one" if any(c.type == "await" for c in n.children) else "For each {0} in {1}"
        left = self.part(n, "left")
        name = listed(self.say(c) for c in self.kids(self.first(left, "parenthesized_variable_designation") or left)) if left.type == "declaration_expression" else self.say(left)
        self.each(n, name, self.part(n, "right"), self.part(n, "body"), steps, words)

    def opened(self, n):
        out = []
        for c in self.kids(n):
            if c.type == "variable_declaration":
                out += [set_to(self.text(self.part(d, "name")), self.value(self.initial_value(d))) for d in self.kids(c) if d.type == "variable_declarator" and self.initial_value(d)]
            elif c != self.part(n, "body"):
                out.append(self.say(c))
        return listed(out)

    def step_using_statement(self, n, steps):
        body = self.part(n, "body")
        steps.add("Prepare", P("Use the following for the next steps, then close it: {0}", self.opened(n)), n, body)
        self.body(None, body, steps)

    def step_fixed_statement(self, n, steps):
        body = self.kids(n)[-1]
        steps.add("Prepare", P("Keep this in place in memory for the next steps: {0}", self.opened(n) if self.part(n, "body") else code(self.text(self.kids(n)[0]))), n, body)
        self.body(None, body, steps)

    def step_lock_statement(self, n, steps):
        on, body = self.kids(n)[0], self.kids(n)[-1]
        steps.add("Prepare", P("Let only one thread at a time do the following, using the lock {0}", self.say(on)), n, body)
        self.body(None, body, steps)

    def step_checked_statement(self, n, steps):
        body = self.first(n, "block")
        on = n.children[0].type == "checked"
        steps.add("Prepare", P("Raise an error if a number below grows too large") if on else P("Let numbers below wrap around when they grow too large"), n, body)
        self.body(None, body, steps)

    def step_unsafe_statement(self, n, steps):
        self.block(self.first(n, "block"), steps)
        self.r.cover(self.r.span(n)[0], self.r.span(n)[0])

    def step_try_statement(self, n, steps):
        handlers = [c for c in self.kids(n) if c.type == "catch_clause"]
        self.guarded(n, self.part(n, "body"), steps, handled=bool(handlers))
        for c in handlers:
            given, only = self.first(c, "catch_declaration"), self.first(c, "catch_filter_clause")
            kind = self.text(self.part(given, "type")) if given else None
            name = self.part(given, "name") if given else None
            self.caught(c, self.part(c, "body"), steps, kind, self.text(name) if name else None, self.test(self.kids(only)[0]) if only else None)
        if last := self.first(n, "finally_clause"):
            self.finish(last, self.first(last, "block"), steps)

    def step_yield_statement(self, n, steps):
        kids = self.kids(n)
        steps.add("Action" if kids else "Exit", P("Hand out {0}", self.value(kids[0])) if kids else P("Stop handing out values"), n)

    def step_goto_statement(self, n, steps):
        kids = self.kids(n)
        to_case = any(c.type == "case" for c in n.children)
        steps.add("Exit", P("Continue with case {0}", self.say(kids[0])) if to_case else P("Continue at the part called {0}", self.text(kids[0])) if kids else P("Continue with the case for everything else"), n)

    def step_switch_statement(self, n, steps):
        body = self.part(n, "body")
        self.choice(n, self.say(self.part(n, "value")), body, steps)
        with steps.inside():
            for c in self.kids(body):
                labels, other, only, statements = [], False, None, []
                kids = self.kids(c)
                for k in c.children:
                    if k.type == "default":
                        other = True
                for k in kids:
                    if k.type.endswith("_statement") or k.type in ("block",):
                        statements.append(k)
                    elif k.type == "when_clause":
                        only = self.test(self.kids(k)[0])
                    elif not statements:
                        labels.append(self.pattern(k) if "pattern" in k.type or k.type in ("discard", "identifier", "predefined_type") else self.say(k))
                label = P("If no case matches") if other else P("Case {0}", self.either(labels))
                self.case(c, P("{0}, if {1}", label, only) if only else label, statements, steps)

    # Links
    def declares(self, n):
        if n.type == "variable_declaration":
            kind = self.text(self.part(n, "type"))
            for d in self.kids(n):
                if d.type == "variable_declarator" and self.part(d, "name"):
                    value = self.initial_value(d)
                    yield self.text(self.part(d, "name")), (self.text(self.part(value, "type")) if value is not None and value.type in self.NEW else "") if kind == "var" else kind
        elif n.type in ("foreach_statement", "declaration_pattern", "declaration_expression"):
            name = self.part(n, "left", "name")
            if name and self.part(n, "type") and self.text(self.part(n, "type")) != "var":
                yield self.text(name), self.text(self.part(n, "type"))

    def own_fields(self, n):
        mine = self.fields.get(self.owner_name, {})
        if n.type == "member_access_expression" and self.text(self.part(n, "expression")) == "this":
            yield self.text(self.part(n, "name"))
        elif n.type == "identifier" and self.text(n) in mine and not (n.parent.type in ("member_access_expression", "argument", "member_binding_expression") and self.part(n.parent, "name") == n):
            yield self.text(n)


def describe(word, rest, *_):
    """The words of a line for the compiler."""
    if word == "region":
        return P("Section: {0}", rest) if rest else None
    if word in ("endif", "endregion"):
        return None
    if word == "define":
        return P("Switch on the build setting {0}", rest)
    return P("An instruction for the compiler: {0}", code(f"{word} {rest}".strip()))


def prepare(reading, grammar):
    reading.switches = Switches(reading)
    return reading.switches.prepare(grammar)


def read(reading, root):
    cs = CSharp(reading)
    stack = [root]
    while stack:
        n = stack.pop()
        if n.type in ("method_declaration", "local_function_statement"):
            name = reading.text(cs.part(n, "name"))
            cs.own_names.add(name)
            cs.returns[name] = cs.plain_name(reading.text(cs.part(n, "returns", "type")))
        stack.extend(n.named_children)
    steps = Steps(reading, P("the program"))
    runs = any(c.type == "global_statement" for c in root.named_children)
    cs.block_of_file(root, steps, runs, start=runs)
    reading.switches.explain(cs, describe)
