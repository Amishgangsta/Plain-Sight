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
"""TypeScript, also with elements written in the code (.tsx): from the parser's tree to everyday steps. The scripts in
web pages are read with these rules too."""
import re
from analyze_code import Steps
from phrases import P, Act, Phrase, as_step, call, capital, code, few, grouped, item, listed, member, new, q, sentences, set_to, unary, fitted, marked, may_change, marked_kind
from rules.common import Common

KNOWN = {
    ("console.log", None): "Print {0}", ("console.info", None): "Print {0}", ("console.debug", None): "Print {0}", ("console.warn", None): "Print the warning {0}",
    ("console.error", None): "Print the error {0}", ("JSON.parse", 1): "the data in the text {0}", ("JSON.stringify", 1): "{0} as text", ("String", 1): "{0} as text",
    ("Number", 1): "{0} as a number", ("Boolean", 1): "whether {0} is set", ("parseInt", 1): "the whole number in {0}", ("parseInt", 2): "the whole number in {0}, read in base {1}",
    ("parseFloat", 1): "{0} as a number", ("isNaN", 1): "{0} is not a number", ("Number.isNaN", 1): "{0} is not a number", ("Math.max", 2): "the largest of {0} and {1}",
    ("Math.min", 2): "the smallest of {0} and {1}", ("Math.max", None): "the largest of {0}", ("Math.min", None): "the smallest of {0}", ("Math.abs", 1): "{0} without its sign",
    ("Math.round", 1): "{0} rounded to a whole number", ("Math.floor", 1): "{0} rounded down", ("Math.ceil", 1): "{0} rounded up", ("Math.sqrt", 1): "the square root of {0}",
    ("Math.pow", 2): "{0} to the power of {1}", ("Math.random", 0): "a random number from 0 up to 1", ("Object.keys", 1): "the keys of {0}",
    ("Object.values", 1): "the values in {0}", ("Object.entries", 1): "the key and value pairs in {0}", ("Array.isArray", 1): "{0} is a list",
    ("Object.freeze", 1): "{0}, protected from changes", ("Date.now", 0): "the current time in milliseconds", ("setTimeout", 2): "Run {0} after {1} milliseconds",
    ("setInterval", 2): "Run {0} every {1} milliseconds", ("clearTimeout", 1): "Stop the timer {0}", ("clearInterval", 1): "Stop the timer {0}", ("alert", 1): "Show the message {0}",
    ("document.getElementById", 1): "the page element with the id {0}", ("document.querySelector", 1): "the first page element matching {0}",
    ("document.querySelectorAll", 1): "the page elements matching {0}", ("document.createElement", 1): "a new page element {0}", ("Promise.all", 1): "the results once all of {0} finish",
    ("fetch", 1): "what the address {0} answers", ("fetch", 2): "what the address {0} answers to the request {1}",
}
KNOWN_ON = {
    ("then", 1): "When {0} is done, run {1}", ("catch", 1): "If {0} fails, run {1}", ("finally", 1): "When {0} is over, run {1}",
    ("push", 1): "Add {1} to the end of {0}", ("push", None): "Add {1} to the end of {0}", ("pop", 0): "the last item of {0}, taken out", ("shift", 0): "the first item of {0}, taken out",
    ("unshift", 1): "Put {1} at the start of {0}", ("includes", 1): "{0} contains {1}", ("startsWith", 1): "{0} starts with {1}", ("endsWith", 1): "{0} ends with {1}",
    ("indexOf", 1): "the position of {1} in {0}", ("toLowerCase", 0): "{0} in lower case", ("toUpperCase", 0): "{0} in capitals", ("trim", 0): "{0} without spaces at the ends",
    ("split", 1): "{0} split at each {1}", ("join", 1): "the items of {0} joined with {1}", ("replace", 2): "{0} with {1} replaced by {2}", ("toString", 0): "{0} as text",
    ("slice", 1): "the part of {0} from position {1} on", ("slice", 2): "the part of {0} from position {1} to just before {2}", ("slice", 0): "a copy of {0}",
    ("concat", 1): "{0} followed by {1}", ("reverse", 0): "{0} in reverse order", ("map", 1): "{0} with each item changed by {1}", ("filter", 1): "the items of {0} that pass {1}",
    ("find", 1): "the first item of {0} that passes {1}", ("some", 1): "whether any item of {0} passes {1}", ("every", 1): "whether every item of {0} passes {1}",
    ("forEach", 1): "For each item of {0}, run {1}", ("has", 1): "{0} has {1}", ("addEventListener", 2): "When {1} happens on {0}, run {2}",
    ("addEventListener", 3): "When {1} happens on {0}, run {2} (options: {3})", ("removeEventListener", 2): "When {1} happens on {0}, no longer run {2}",
    ("preventDefault", 0): "Stop the usual reaction to {0}", ("stopPropagation", 0): "Keep {0} from reaching the elements around it", ("test", 1): "{1} fits {0}",
}
FUNCTIONS = ("arrow_function", "function_expression", "generator_function")
ELEMENTS = ("jsx_element", "jsx_self_closing_element", "jsx_fragment")
NAMES = {"string": "text", "number": "a number", "boolean": "true or false", "any": "anything", "unknown": "something unknown", "void": "nothing", "never": "nothing, ever",
         "object": "an object", "symbol": "a symbol", "bigint": "a large whole number"}


class TypeScript(Common):
    DEFINITIONS = ("function_declaration", "class_declaration", "method_definition", "interface_declaration", "export_statement", "lexical_declaration", "abstract_class_declaration")
    CALLS = ("call_expression",)
    NEW = ("new_expression",)
    BLOCKS = ("statement_block",)
    NOTHING = ("null", "undefined")
    PLAIN = ("identifier", "number", "true", "false", "null", "undefined")
    COMPOUND = (*Common.COMPOUND, "as_expression", "satisfies_expression", "arrow_function", "sequence_expression")
    TRUTH = "{0} is set"
    SCOPED = True
    KNOWN, KNOWN_ON = KNOWN, KNOWN_ON

    def __init__(self, reading):
        super().__init__(reading)
        self.deep = 0  # how many functions the current code is inside of
        self.objects = set()  # names of groups with functions of their own

    def learn(self, root):
        """Which functions a file has, and what they give back, before any of it is put into words."""
        stack = [root]
        while stack:
            n = stack.pop()
            if n.type in ("function_declaration", "method_definition"):
                name = self.text(self.part(n, "name"))
                self.own_names.add(name)
                if self.part(n, "return_type"):
                    self.returns[name] = self.plain_name(self.text(self.part(n, "return_type")).lstrip(": "))
            stack.extend(n.named_children)

    # ---- Values ----
    plain = Common.plain
    say_property_identifier = say_private_property_identifier = say_statement_identifier = say_shorthand_property_identifier = plain
    say_shorthand_property_identifier_pattern = say_meta_property = say_nested_identifier = say_type_identifier = say_import = plain
    say_undefined = lambda self, n: P("nothing (undefined)")
    say_super = lambda self, n: P("the class this one is based on")
    say_regex = lambda self, n: P("the pattern {0}", code(self.text(n)))
    say_non_null_expression = say_instantiation_expression = lambda self, n: self.say(self.kids(n)[0])
    say_computed_property_name = lambda self, n: self.say(self.kids(n)[0])

    def is_text(self, n):
        return n.type in self.TEXTS

    def say_template_string(self, n):
        parts, at = [], n.start_byte + 1
        for c in [*n.named_children, None]:  # the plain text stands between the filled in values
            if c is not None and c.type != "template_substitution":
                continue
            end = c.start_byte if c is not None else n.end_byte - 1
            if end > at:
                text = self.r.data[at:end].decode("utf-8", "replace")
                parts.append(q("\n".join(l.strip() for l in text.split("\n")) if text.strip() else text))
            if c is not None:
                parts.append(self.side(self.kids(c)[0]))
                at = c.end_byte
        return P("{0} as text", parts[0]) if len(parts) == 1 and n.named_children and n.named_children[0].type == "template_substitution" else self.joined(parts)

    def say_member_expression(self, n):
        on, name = self.part(n, "object"), self.text(self.part(n, "property"))
        if re.fullmatch(r"[A-Z]\w*(?:\.[A-Z]\w*)+", self.text(n)):
            return self.text(n)
        length = name == "length" and on.type != "this"
        return self.available(self.part(n, "optional_chain"), lambda on: P("the number of items in {0}", on) if length else member(name, on), self.side(on))

    def say_subscript_expression(self, n):
        index = self.part(n, "index")
        key = self.say(index)
        return self.available(self.part(n, "optional_chain"), lambda on: item(key, on, index.type == "number"), self.side(self.part(n, "object")))

    def called(self, n):
        f, given = self.part(n, "function"), self.part(n, "arguments")
        args = [given] if given.type == "template_string" else self.kids(given)
        while f.type in ("non_null_expression", "instantiation_expression") or f.type == "parenthesized_expression" and self.kids(f) and self.kids(f)[0].type in ("member_expression", "identifier"):
            f = self.kids(f)[0]
        if f.type == "member_expression":
            return self.part(f, "object"), self.part(f, "property"), args
        return None, f, args

    # What a promise does next: load().then(show).catch(report)
    LATER = {"then": ("{0}; when that is done, run {1}", "When that is done, run {0}"), "catch": ("{0}; if that fails, run {1}", "If that fails, run {0}"),
             "finally": ("{0}; whatever happens, run {1} at the end", "Whatever happens, run {0} at the end")}
    AFTER = tuple(words for words, _ in LATER.values())

    def follow(self, text, name, args):
        later = self.LATER.get(self.text(name))
        return P(later[0], text, self.bracketed(args[0])) if later and len(args) == 1 else super().follow(text, name, args)

    def link_step(self, i, name, args):
        later = self.LATER.get(self.text(name))
        return P(later[1], self.bracketed(args[0])) if later and len(args) == 1 else super().link_step(i, name, args)

    def word(self, name):
        return self.text(name) if name.type in ("identifier", "property_identifier", "private_property_identifier", "import") else self.side(name)

    def unusual(self, a):
        return a.type == "spread_element"

    def say_call_expression(self, n):
        f = self.part(n, "function")
        if f.type == "super":
            return P("the setup of the class this one is based on, using {0}", listed(self.values(self.kids(self.part(n, "arguments"))))) if self.kids(self.part(n, "arguments")) \
                else P("the setup of the class this one is based on")
        if f.type == "import":
            return P("the module {0}, loaded when needed", self.say(self.kids(self.part(n, "arguments"))[0]))
        if f.type in (*FUNCTIONS, "parenthesized_expression") and (at := self.unwrapped(f)).type in FUNCTIONS and not self.kids(self.part(n, "arguments")):
            return P("the outcome of {0}", self.say(at))  # a function that is run on the spot
        return self.call(n)

    def unwrapped(self, n):
        while n.type in ("parenthesized_expression", "as_expression", "satisfies_expression", "non_null_expression") and self.kids(n):
            n = self.kids(n)[0]
        return n

    def say_new_expression(self, n):
        made, given = self.part(n, "constructor"), self.part(n, "arguments")
        return new(self.text(made) if made.type in ("identifier", "member_expression") else self.say(made), self.values(self.kids(given)) if given else [])

    def say_object(self, n):
        return self.group(n, "group", self.kids(n), self.entry)

    def entry(self, n):
        """One part of { … }."""
        if n.type == "pair":
            return set_to(self.key(self.part(n, "key")), self.value(self.part(n, "value")))
        if n.type == "method_definition":
            given = listed(self.params(self.part(n, "parameters")))
            self.r.apart(self.part(n, "body"), lambda steps: self.inline(n, given, self.part(n, "body"), steps))
            name = self.key(self.part(n, "name"))
            return P("the function {0}, given {1}, shown below", name, given) if given else P("the function {0}, shown below", name)
        return self.say(n)

    say_pair = say_method_definition = entry

    def key(self, n):
        return self.text(n)[1:-1] if n.type == "string" else P("the value of {0}", self.say(n)) if n.type == "computed_property_name" else self.text(n)

    def entries(self, entries, say, steps, kind):
        """At the top of a file the functions kept in a group are functions of their own, not steps."""
        with steps.inside():
            for e in entries:
                body = self.part(e, "value") if e.type == "pair" else e
                body = self.unwrapped(body) if body else e
                if not self.deep and body.type in (*FUNCTIONS, "method_definition") and self.part(body, "body").type in self.BLOCKS:
                    name = self.text(self.part(e, "key", "name")).strip("\"'")
                    steps.add("Prepare", P("Define the function {0}", name), e, self.part(body, "body"))
                    owner, self.owner_name = self.owner_name, self.group_name
                    self.function(e, name, body)
                    self.owner_name = owner
                else:
                    text = say(e)
                    steps.add("Prepare", text if kind == "group" else P("Entry: {0}", text), e)

    group_name = None

    def say_array(self, n):
        return self.group(n, "list", self.kids(n), self.value)

    def say_spread_element(self, n):
        return P("everything in {0}", self.say(self.kids(n)[0]))

    def say_as_expression(self, n):
        kids = self.kids(n)
        return P("{0} treated as {1}", *fitted("{0} treated as {1}", (self.side(kids[0]), self.kind_of(kids[1])))) if len(kids) > 1 else self.say(kids[0])

    say_satisfies_expression = lambda self, n: self.say(self.kids(n)[0])

    def say_type_assertion(self, n):
        kinds, value = self.kids(n)[0], self.kids(n)[-1]
        return P("{0} treated as {1}", *fitted("{0} treated as {1}", (self.side(value), self.kind_of(self.kids(kinds)[0]))))

    def say_unary_expression(self, n):
        op = self.text(self.part(n, "operator"))
        value = self.part(n, "argument")
        if op in ("typeof", "delete", "void"):
            return P({"typeof": "the type of {0}", "delete": "{0} being removed", "void": "nothing, after working out {0}"}[op], self.side(value))
        return super().say_unary_expression(n)

    def say_await_expression(self, n):
        return unary("await", self.say(self.kids(n)[0]))

    def say_yield_expression(self, n):
        return P("what comes back after handing out {0}", self.value(self.kids(n)[0])) if self.kids(n) else P("what comes back after pausing")

    def say_sequence_expression(self, n):
        return P("{0}, after first working out {1}", self.say(self.kids(n)[-1]), listed(self.say(c) for c in self.kids(n)[:-1]))

    def say_arrow_function(self, n):
        one = self.part(n, "parameter")
        return self.small(n, [self.text(one)] if one else self.params(self.part(n, "parameters")), self.part(n, "body"))

    say_function_expression = say_generator_function = say_arrow_function

    def small(self, n, params, body):
        if body.type not in self.BLOCKS and self.unwrapped(body).type in ELEMENTS:
            given = listed(params)
            self.r.apart(body, lambda steps: self.show_below(P("The function given {0}", given) if given else P("The function used here"), body, steps))
            return P("a function given {0}, shown below", given) if given else P("a function, shown below")
        return super().small(n, params, body)

    def show_below(self, label, body, steps):
        steps.add("Function", label, body, body)
        with steps.inside(label):
            self.show(self.unwrapped(body), steps)

    def say_class(self, n):
        bases = self.based_on(n)
        self.r.apart(self.part(n, "body"), lambda steps: self.nameless(n, bases, steps))
        return P("a class without a name, based on {0}, shown below", listed(bases)) if bases else P("a class without a name, shown below")

    def nameless(self, n, bases, steps):
        name = self.text(self.part(n, "name")) or "class"
        with steps.inside(), self.inside_class(name, self.owner, [self.plain_name(b) for b in bases]):
            self.members(self.part(n, "body"), steps)

    # ---- Types in everyday words ----
    def kind_of(self, n):
        """The words for a type."""
        while n.type in ("type_annotation", "opting_type_annotation", "parenthesized_type", "constraint", "default_type", "type_predicate_annotation", "asserts_annotation") and self.kids(n):
            n = self.kids(n)[0]
        if n.type in ("predefined_type", "type_identifier", "this_type", "identifier"):
            text = self.text(n)
            return P(NAMES[text]) if text in NAMES else P("the same object") if text == "this" else text
        kids = self.kids(n)
        if n.type == "array_type":
            return P("a list of {0}", self.kind_of(kids[0]))
        if n.type == "readonly_type":
            return P("{0} that never changes", self.kind_of(kids[0]))
        if n.type == "generic_type":
            name, given = self.text(self.part(n, "name")), [self.kind_of(k) for k in self.kids(self.part(n, "type_arguments"))]
            words = {("Array", 1): "a list of {0}", ("ReadonlyArray", 1): "a list of {0}", ("Promise", 1): "{0}, available later", ("Record", 2): "a group storing {1} under {0}",
                     ("Map", 2): "a group storing {1} under {0}", ("Set", 1): "a set of {0}", ("Partial", 1): "any parts of {0}", ("Readonly", 1): "{0} that never changes"}.get((name, len(given)))
            return P(words, *given) if words else P("{0} of {1}", name, listed(given))
        if n.type == "union_type":
            parts = self.union(n)
            return self.either(self.kind_of(p) for p in parts) if len(parts) <= 8 else P("{0} and {1} more", listed(self.kind_of(p) for p in parts[:6]), len(parts) - 6)
        if n.type == "intersection_type":
            return P("{0} together with {1}", self.kind_of(kids[0]), self.kind_of(kids[1])) if len(kids) > 1 else self.kind_of(kids[0])
        if n.type == "literal_type":
            return P("nothing (undefined)") if self.text(n) == "undefined" else self.say(kids[0]) if kids else self.text(n)
        if n.type == "function_type":
            given, gives = listed(self.params(self.part(n, "parameters"))), self.kind_of(self.part(n, "return_type"))
            return P("a function given {0} that gives {1}", given, gives) if given else P("a function that gives {0}", gives)
        if n.type == "object_type":
            if len(kids) > 1 and self.lines(n) >= 3:
                self.r.apart(n, lambda steps: self.shape(n, steps))
                return P("an object with {0} parts, listed below", len(kids))
            plain = [c for c in kids if c.type == "property_signature"]
            return P("an object with {0}", few(self.part_of(c) for c in kids)) if len(plain) == len(kids) and kids else P("an object") if not kids else P("the type {0}", code(self.text(n)))
        if n.type == "tuple_type":
            return P("the list {0}", listed(self.kind_of(k) for k in kids)) if kids and all(k.type not in ("required_parameter", "optional_parameter", "rest_type", "optional_type") for k in kids) \
                else P("the type {0}", code(self.text(n)))
        if n.type == "type_query":
            return P("the type of {0}", self.text(kids[0]))
        if n.type == "index_type_query":
            return P("a key of {0}", self.kind_of(kids[0]))
        if n.type == "type_predicate":
            return P("whether {0} is {1}", self.text(self.part(n, "name")), self.kind_of(self.part(n, "type")))
        if n.type == "nested_type_identifier":
            return self.text(n)
        return P("the type {0}", code(self.text(n)))

    def union(self, n):
        out, stack = [], [n]
        while stack:
            n = stack.pop()
            if n.type == "union_type":
                stack.extend(reversed(self.kids(n)))
            else:
                out.append(n)
        return out

    def part_of(self, n):
        kind = self.part(n, "type")
        name = self.key(self.part(n, "name"))
        return P("{0} ({1})", name, self.kind_of(kind)) if kind else name

    def shape(self, n, steps, owner=None):
        """The parts of an interface or of an object type, one row each."""
        with steps.inside():
            for c in self.kids(n):
                self.shape_part(c, steps, owner)

    def shape_part(self, c, steps, owner=None):
        optional = any(self.text(k) == "?" for k in c.children)
        if c.type in ("property_signature", "public_field_definition"):
            kind, name = self.part(c, "type"), self.key(self.part(c, "name"))
            if kind and self.unwrapped_type(kind).type == "function_type":
                return self.offers(c, name, self.unwrapped_type(kind), steps, optional)
            text = P("It may have {0}" if optional else "It has {0}", name)
            steps.add("Prepare", P("{0} ({1})", text, self.kind_of(kind)) if kind else text, c)
        elif c.type in ("method_signature", "abstract_method_signature"):
            self.offers(c, self.key(self.part(c, "name")), c, steps, optional)
        elif c.type == "call_signature":
            given = listed(self.params(self.part(c, "parameters")))
            gives = self.kind_of(self.part(c, "return_type")) if self.part(c, "return_type") else P("anything")
            steps.add("Prepare", P("It can be called with {0} and gives {1}", given, gives) if given else P("It can be called and gives {0}", gives), c)
        elif c.type == "construct_signature":
            given, gives = listed(self.params(self.part(c, "parameters"))), self.part(c, "type", "return_type")
            steps.add("Prepare", P("It can make a new object: {0}", self.kind_of(gives) if gives else given), c)
        elif c.type == "index_signature":
            inner = self.first(c, "mapped_type_clause")
            kind = self.part(c, "type")
            key = self.text(inner) if inner else self.text(self.part(c, "index_type"))
            steps.add("Prepare", P("For every key ({0}) it has {1}", code(key), self.kind_of(kind)) if kind else P("It has every key {0}", code(key)), c)
        else:
            steps.unknown(c)

    def unwrapped_type(self, n):
        while n.type in ("type_annotation", "opting_type_annotation", "parenthesized_type") and self.kids(n):
            n = self.kids(n)[0]
        return n

    def offers(self, c, name, f, steps, optional):
        given, gives = listed(self.params(self.part(f, "parameters"))), self.part(f, "return_type")
        text = P("It may offer the function {0}" if optional else "It offers the function {0}", name)
        text = P("{0}, given {1}", text, given) if given else text
        steps.add("Prepare", P("{0}, giving {1}", text, self.kind_of(gives)) if gives and self.text(gives).strip(": ") != "void" else text, c)

    def step_interface_declaration(self, n, steps):
        name, body = self.text(self.part(n, "name")), self.part(n, "body")
        bases = [self.text(c) for part in self.kids(n) if part.type == "extends_type_clause" for c in self.kids(part)]
        text = P("Describe the objects called {0}", name)
        steps.add("Prepare", P("{0}, which also have all of {1}", text, listed(bases)) if bases else text, n, body)
        self.keep_type(n, name, body, bases)
        self.shape(body, steps, name)

    def keep_type(self, n, name, body, bases=()):
        fields = [(self.key(self.part(c, "name")), " ".join(self.text(self.part(c, "type")).lstrip("?: ").split())[:60], c) for c in self.kids(body)
                  if c.type in ("property_signature", "public_field_definition") and self.part(c, "name")]
        self.fields[name] = {str(f): self.plain_name(t) for f, t, _ in fields}
        return self.r.type(name, n, [(str(f), t, c) for f, t, c in fields], self.remark(self.outer(n)), [self.plain_name(b) for b in bases])

    def outer(self, n):
        return n.parent if n.parent and n.parent.type in ("export_statement", "ambient_declaration") else n

    def step_type_alias_declaration(self, n, steps):
        name, value = self.text(self.part(n, "name")), self.part(n, "value")
        if value.type == "object_type" and self.kids(value):
            steps.add("Prepare", P("Describe the objects called {0}", name), n, value)
            self.keep_type(n, name, value)
            return self.shape(value, steps, name)
        parts = self.union(value)
        if len(parts) > 3 and self.lines(value) > 3 or len(parts) > 8:
            self.r.apart(value, lambda steps: self.choices(parts, steps))
            return steps.add("Prepare", P("The name {0} stands for one of the {1} kinds listed below", name, len(parts)), n)
        steps.add("Prepare", P("The name {0} stands for {1}", name, self.kind_of(value)), n)

    def choices(self, parts, steps):
        with steps.inside():
            for p in parts:
                steps.add("Prepare", P("Possible: {0}", self.kind_of(p)), p)

    def step_enum_declaration(self, n, steps):
        name, body = self.text(self.part(n, "name")), self.part(n, "body")
        steps.add("Prepare", P("Define the set of choices {0}", name), n, body)
        self.r.type(name, n, [(self.text(self.part(c, "name") or c), name, c) for c in self.kids(body)], self.remark(self.outer(n)))
        with steps.inside():
            for c in self.kids(body):
                value = self.part(c, "value")
                steps.add("Prepare", P("The choice {0}, stored as {1}", self.text(self.part(c, "name")), self.say(value)) if value else P("The choice {0}", self.text(c)), c)

    def step_function_signature(self, n, steps):
        """A function described without its body: one of several ways to call it, or one that exists elsewhere."""
        given, gives = listed(self.params(self.part(n, "parameters"))), self.part(n, "return_type")
        text = P("A way to call {0}", self.text(self.part(n, "name")))
        text = P("{0}, given {1}", text, given) if given else text
        steps.add("Prepare", P("{0}, giving {1}", text, self.kind_of(gives)) if gives and self.text(gives).strip(": ") != "void" else text, n)

    def step_ambient_declaration(self, n, steps):
        for c in self.kids(n):
            if c.type == "statement_block":
                steps.add("Prepare", P("Describe what exists everywhere in the program"), n, c)
                with steps.inside():
                    self.block(c, steps)
            else:
                self.step(c, steps)

    def step_internal_module(self, n, steps):
        name, body = self.part(n, "name"), self.part(n, "body")
        steps.add("Prepare", P("The code below belongs to {0}", self.text(name).strip("\"'")), n, body)
        if body:
            with steps.inside():
                self.block(body, steps)

    step_module = step_internal_module

    # ---- Taking things apart ----
    def names_in(self, n):
        """What a pattern such as { a, b: c = 1, ...rest } takes out, in words."""
        out = []
        for c in self.kids(n):
            if c.type == "pair_pattern":
                out.append(P("{0} (called {1} here)", self.key(self.part(c, "key")), self.target(self.part(c, "value"))))
            elif c.type in ("object_assignment_pattern", "assignment_pattern"):
                out.append(P("{0} (default {1})", self.target(self.part(c, "left")), self.value(self.part(c, "right"))))
            else:
                out.append(self.target(c))
        return out

    def target(self, n):
        if n.type in ("object_pattern", "array_pattern"):
            return P("the parts {0}", listed(self.names_in(n))) if self.kids(n) else P("nothing")
        if n.type == "rest_pattern":
            return P("the rest (called {0} here)", self.target(self.kids(n)[0]))
        if n.type == "assignment_pattern":
            return P("{0} (default {1})", self.target(self.part(n, "left")), self.value(self.part(n, "right")))
        return self.say(n)

    say_object_pattern = say_array_pattern = say_rest_pattern = say_assignment_pattern = target

    def params(self, n):
        out = []
        for c in self.kids(n) if n else []:
            if c.type not in ("required_parameter", "optional_parameter"):
                out.append(self.target(c)) if c.type in ("identifier", "object_pattern", "array_pattern", "rest_pattern", "assignment_pattern") else None
                continue
            at, value = self.part(c, "pattern", "name"), self.part(c, "value")
            if at is None or at.type == "this":
                continue
            name = P("any further {0}", self.target(self.kids(at)[0])) if at.type == "rest_pattern" else self.target(at)
            out.append(P("{0} (default {1})", name, self.value(value)) if value else P("{0} (optional)", name) if c.type == "optional_parameter" else name)
        return out

    def types(self, n):
        return {self.text(self.part(c, "pattern")): self.plain_name(self.text(self.part(c, "type")).lstrip(":? ")) for c in self.kids(n) if self.part(c, "pattern") and self.part(c, "type")} if n else {}

    # ---- Definitions ----
    def function(self, n, name, f, start=False):
        """A function with a record of its own. `n` is the whole definition, `f` the function itself."""
        body, given = self.part(f, "body"), self.part(f, "parameters")
        one = self.part(f, "parameter")
        params = [self.text(one)] if one else self.params(given)
        gives = self.part(f, "return_type")
        sign = "".join(m + " " for m in self.modifiers(f)) + ("async " if any(c.type == "async" for c in f.children) else "") + name + (f"({self.text(one)})" if one else self.text(given)) + self.text(gives)
        self.deep += 1
        try:
            record = self.make(self.outer(n), name, params, body, sign, start, self.types(given), body)
        finally:
            self.deep -= 1
        self.separate.add(f.id)
        if body.type not in self.BLOCKS and self.unwrapped(body).type in ELEMENTS:
            record["rows"].clear()
            steps = Steps(self.r, name)
            steps.add("Return", P("Give back what to show, listed below"), body, body)
            with steps.inside():
                self.show(self.unwrapped(body), steps)
            record["rows"] += steps.rows
        return record

    def step_function_declaration(self, n, steps):
        name = self.text(self.part(n, "name")) or "function"
        if self.deep and steps.depth:
            self.r.cover(*[self.r.span(n)[0]] * 2)
        steps.add("Prepare", P("Define the function {0}", name), n, self.part(n, "body"))
        owner, self.owner_name = self.owner_name, None
        self.function(n, name, n)
        self.owner_name = owner

    step_generator_function_declaration = step_function_declaration

    def based_on(self, n):
        return [self.text(c) for part in self.kids(n) if part.type == "class_heritage" for clause in (self.kids(part) if self.first(part, "extends_clause", "implements_clause") else [part])
                for c in self.kids(clause) if c.type != "type_arguments"]

    def step_class_declaration(self, n, steps):
        self.labels(self.outer(n), steps) if self.outer(n) != n else None
        self.labels(n, steps)
        name, body, bases = self.text(self.part(n, "name")), self.part(n, "body"), self.based_on(n)
        text = P("Define the class {0}", name)
        text = marked_kind(P("{0}, based on {1}", text, listed(bases)) if bases else text, [c.type for c in n.children[:3]])
        steps.add("Prepare", text, (self.r.span(self.part(n, "name") or n)[0], self.r.span(n)[1]), body)
        usr = self.keep_type(n, name, body, bases)
        self.separate.add(n.id)
        with steps.inside(), self.inside_class(name, usr, [self.plain_name(b) for b in bases]):
            self.members(body, steps)

    step_abstract_class_declaration = step_class_declaration

    def labels(self, n, steps):
        for c in self.kids(n):
            if c.type == "decorator":
                steps.add("Prepare", P("Mark the definition below with {0}", self.say(self.kids(c)[0])), c)

    step_decorator = lambda self, n, steps: steps.add("Prepare", P("Mark the definition below with {0}", self.say(self.kids(n)[0])), n)

    def members(self, body, steps):
        for c in self.kids(body):
            if c.type == "method_definition":
                self.method(c, steps)
            elif c.type == "public_field_definition" or c.type == "field_definition":
                self.field(c, steps)
            elif c.type in ("method_signature", "abstract_method_signature"):
                self.offers(c, self.key(self.part(c, "name")), c, steps, False)
            elif c.type == "class_static_block":
                label = P("Once, when the class is first used")
                steps.add("Prepare", label, c, self.part(c, "body"))
                self.body(label, self.part(c, "body"), steps)
            elif c.type == "index_signature":
                self.shape_part(c, steps)
            else:
                self.step(c, steps)

    def method(self, n, steps):
        name, body, given = str(self.key(self.part(n, "name"))), self.part(n, "body"), self.part(n, "parameters")
        marks = {c.type for c in n.children}
        self.labels(n, steps)
        words = "Define what reading {0} gives" if "get" in marks else "Define what happens when {0} is changed" if "set" in marks else "Define how a new {0} is set up" if name == "constructor" else "Define the function {0}"
        steps.add("Prepare", P(words, self.owner_name if name == "constructor" else name), (self.r.span(self.part(n, "name"))[0], self.r.span(n)[1]), body)
        for c in self.kids(given) if name == "constructor" else []:
            if self.first(c, "accessibility_modifier") or any(k.type == "readonly" for k in c.children):
                kind = self.part(c, "type")
                text = P("Each object has {0}", self.text(self.part(c, "pattern")))
                with steps.inside():
                    steps.add("Prepare", marked(P("{0} ({1})", text, self.kind_of(kind)) if kind else text, self.modifiers(c)), c)
        self.function(n, name, n)

    def field(self, n, steps):
        self.labels(n, steps)
        name, kind, value = self.key(self.part(n, "name", "property")), self.part(n, "type"), self.part(n, "value")
        inner = self.unwrapped(value) if value else None
        if inner is not None and inner.type in FUNCTIONS:
            steps.add("Prepare", P("Define the function {0}", name), n, self.part(inner, "body"))
            return self.function(n, str(name), inner)
        text = P("All objects of the class share {0}" if any(c.type == "static" for c in n.children) else "Each object has {0}", name)
        text = P("{0} ({1})", text, self.kind_of(kind)) if kind else text
        steps.add("Prepare", marked(P("{0}, starting as {1}", text, self.value(value)) if value else text, self.modifiers(n)), n)

    def modifiers(self, n):
        return [self.text(c) for c in n.children if c.type in ("accessibility_modifier", "readonly", "static")]

    def step_import_statement(self, n, steps):
        source, clause = self.part(n, "source"), self.first(n, "import_clause")
        required = self.first(n, "import_require_clause")
        if required:
            return steps.add("Prepare", P("Use everything from {0} (called {1} here)", self.say(self.part(required, "source")), self.text(self.kids(required)[0])), n)
        module = self.text(source)[1:-1]
        if not clause:
            return steps.add("Prepare", P("Load {0}", module), n)
        names, whole = [], None
        for c in self.kids(clause):
            if c.type == "namespace_import":
                whole = self.text(self.kids(c)[0])
                self.imports[whole] = module
            elif c.type == "named_imports":
                for s in self.kids(c):
                    name, alias = self.text(self.part(s, "name")), self.part(s, "alias")
                    self.imports[self.text(alias) if alias else name] = module
                    if alias:
                        self.real[self.text(alias)] = name
                    names.append(P("{0} (called {1} here)", name, self.text(alias)) if alias else name)
            else:
                names.append(self.text(c))
                self.imports[self.text(c)] = module
        if whole:
            steps.add("Prepare", P("Use everything from {0} (called {1} here)", module, whole), n)
        if names or not whole:
            steps.add("Prepare", P("Use {0} from {1}", few(names, 12), module) if names else P("Load {0}", module), n)

    def step_export_statement(self, n, steps):
        inner = self.part(n, "declaration")
        if inner:
            self.r.cover(*[self.r.span(n)[0]] * 2)
            return self.step(inner, steps)
        value, source = self.part(n, "value"), self.part(n, "source")
        module = self.text(source)[1:-1] if source else None
        if value:
            f = self.unwrapped(value)
            if f.type in FUNCTIONS:
                steps.add("Prepare", P("Define the main thing this file shares, a function"), n, self.part(f, "body"))
                return self.function(n, self.text(self.part(f, "name")) or "default", f)
            self.group_name = "default"
            return steps.add("Prepare", P("The main thing this file shares is {0}", self.value(value)), n)
        clause = self.first(n, "export_clause")
        if clause:
            names = [P("{0} (called {1} there)", self.text(self.part(s, "name")), self.text(self.part(s, "alias"))) if self.part(s, "alias") else self.text(self.part(s, "name")) for s in self.kids(clause)]
            return steps.add("Prepare", P("Pass on {0} from {1}", few(names, 12), module) if module else P("Share {0} with other files", few(names, 12)) if names else P("Share nothing with other files"), n)
        whole = self.first(n, "namespace_export")
        if module:
            return steps.add("Prepare", P("Pass on everything from {0}, together called {1}", module, self.text(self.kids(whole)[0])) if whole else P("Pass on everything from {0}", module), n)
        for c in self.kids(n):
            self.step(c, steps)
        if not self.kids(n) or all(c.type == "identifier" for c in self.kids(n)):
            self.r.cover(*self.r.span(n))

    # ---- Statements ----
    def step_lexical_declaration(self, n, steps):
        found = [c for c in self.kids(n) if c.type == "variable_declarator"]
        for d in found:
            self.declared(d, n if len(found) == 1 else d, steps, n.children[0].type)

    step_variable_declaration = step_lexical_declaration

    def reach(self, text, n, changes=False):
        """What is made with var is known beyond the block it stands in, unlike what is made with let."""
        everywhere = False
        while n is not None and n.type not in (*FUNCTIONS, "function_declaration", "generator_function_declaration", "method_definition", "class_static_block", "internal_module", "module"):
            everywhere |= n.type == "statement_block" and n.parent is not None and n.parent.type == "ambient_declaration"  # declare global { … }
            if n.parent is None:  # without import or export a file shares its names with all others
                everywhere |= not any(c.type in ("import_statement", "export_statement") for c in n.children)
            n = n.parent
        if n is None and everywhere:
            return P("{0} (it may change later, and is known everywhere in the program)" if changes else "{0} (known everywhere in the program)", text)
        if n is None:
            return P("{0} (it may change later, and is known in the whole file)" if changes else "{0} (known in the whole file)", text)
        if n.type in ("internal_module", "module"):
            return P("{0} (it may change later, and is known in all of {1})" if changes else "{0} (known in all of {1})", text, self.text(self.part(n, "name")).strip("\"'"))
        if n.type == "class_static_block":
            return may_change(text) if changes else text
        return P("{0} (it may change later, and is known in the whole function)" if changes else "{0} (known in the whole function)", text)

    def declared(self, d, n, steps, word="const"):
        at, value, kind = self.part(d, "name"), self.part(d, "value"), self.part(d, "type")
        name = self.text(at)
        kept = {"let": may_change, "var": lambda text: self.reach(text, d, True)}.get(word, lambda text: text)
        made = (lambda text: self.reach(text, d)) if word == "var" else lambda text: text
        if value is None:
            return steps.add("Prepare", kept(P("Declare {0} as {1}", name, self.kind_of(kind)) if kind else P("Declare {0}", name)), n)
        inner = self.unwrapped(value)
        if at.type == "array_pattern" and inner.type == "call_expression" and self.text(self.part(inner, "function")).split(".")[-1] == "useState" and len(self.kids(at)) == 2:
            start = self.kids(self.part(inner, "arguments"))
            keep, change = (self.text(c) for c in self.kids(at))
            text = P("Remember {0}, which {1} changes", keep, change)
            return steps.add("Prepare", made(P("{0}, starting as {1}", text, self.value(start[0])) if start else text), n)
        if at.type == "object_pattern":
            return steps.add("Prepare", kept(P("Take {0} from {1}", few(self.names_in(at), 12), self.value(value))), n)
        if at.type == "array_pattern":
            return steps.add("Prepare", kept(P("Take the items {0}, in this order, from {1}", listed(self.names_in(at)), self.value(value))), n)
        if inner.type in FUNCTIONS and (not self.deep or self.part(inner, "body").type in self.BLOCKS):
            steps.add("Prepare", made(P("Define the function {0}", name)), n, self.part(inner, "body"))
            owner, self.owner_name = self.owner_name, None
            self.function(n, name, inner)
            self.owner_name = owner
            return self.r.cover(self.r.span(inner)[1], self.r.span(n)[1])
        if not self.deep and inner.type == "call_expression":  # memo(function …), forwardRef((props) => …)
            given = [self.unwrapped(a) for a in self.values_of(inner)]
            held = [a for a in given if a.type in FUNCTIONS and self.part(a, "body").type in self.BLOCKS]
            f = self.part(inner, "function")
            if len(held) == 1 and f.type in ("identifier", "member_expression") and self.lines(held[0]) > 2:
                others = [self.value(a) for a in given if a != held[0]]
                text = P("Define the function {0}, handed to {1}", name, self.text(f))
                steps.add("Prepare", made(P("{0} with {1}", text, listed(others)) if others else text), n, self.part(held[0], "body"))
                self.r.cover(self.r.span(held[0])[1], self.r.span(n)[1])
                self.function(n, name, held[0])
                return
        self.group_name = name if not self.deep else None
        self.objects.add(name) if inner.type == "object" else None
        steps.add("Prepare", kept(P("Set {0} to {1}", name, self.value(value))), n)

    def values_of(self, call):
        given = self.part(call, "arguments")
        return self.kids(given) if given and given.type == "arguments" else []

    def step_expression_statement(self, n, steps):
        kids = self.kids(n)
        if kids and kids[0].type in ("internal_module", "module"):  # namespace X { … }
            return self.step(kids[0], steps)
        if kids and kids[0].type == "string" and len(kids) == 1:
            return steps.add("Prepare", P("A setting for the code below: {0}", self.say(kids[0])), n)
        super().step_expression_statement(n, steps)

    def done(self, e):
        if e.type == "sequence_expression":
            return listed(self.done(c) for c in self.kids(e)) if len(self.kids(e)) < 2 else sentences(*(self.done(c) for c in self.kids(e)))
        if e.type == "unary_expression" and self.text(self.part(e, "operator")) in ("delete", "void", "!"):
            inner = self.part(e, "argument")
            return P("Remove {0}", self.say(inner)) if self.text(self.part(e, "operator")) == "delete" else self.done(inner)
        if e.type == "yield_expression":
            given = self.kids(e)
            every = any(c.type == "*" for c in e.children)
            return P("Hand out everything in {0}" if every else "Hand out {0}", self.value(given[0])) if given else P("Pause here")
        if e.type == "binary_expression" and self.text(self.part(e, "operator")) == "&&":
            return P("If {0}: {1}", self.test(self.part(e, "left")), self.done(self.part(e, "right")))
        if e.type == "ternary_expression":
            return P("If {0}: {1}. Otherwise: {2}", self.test(self.part(e, "condition")), self.done(self.part(e, "consequence")), self.done(self.part(e, "alternative")))
        if e.type == "call_expression" and self.part(e, "function").type == "super":
            given = self.values(self.values_of(e))
            text = P("Start with the setup of the class this one is based on")
            return P("{0}, using {1}", text, listed(given)) if given else text
        if e.type == "call_expression" and (f := self.unwrapped(self.part(e, "function"))).type in FUNCTIONS and not self.values_of(e):
            return P("Run this at once: {0}", self.say(f))
        if e.type == "object":
            return P("Work out {0}", self.say(e))
        return super().done(e)

    def change(self, e):
        left, right, op = self.part(e, "left"), self.part(e, "right"), self.text(self.part(e, "operator"))
        if left.type == "object_pattern":
            return P("Take {0} from {1}", listed(self.names_in(left)), self.value(right))
        if left.type == "array_pattern":
            return P("Take the items {0}, in this order, from {1}", listed(self.names_in(left)), self.value(right))
        return super().change(e)

    def step_for_statement(self, n, steps):
        first, test, after = self.part(n, "initializer"), self.part(n, "condition"), self.part(n, "increment")
        start = []
        if first is not None and first.type in ("lexical_declaration", "variable_declaration"):
            start = [set_to(self.say(self.part(d, "name")), self.value(self.part(d, "value"))) if self.part(d, "value") else self.say(self.part(d, "name")) for d in self.kids(first) if d.type == "variable_declarator"]
            start = [self.reach(listed(start), n)] if first.children[0].type == "var" and start else start
        elif first is not None and first.type != "empty_statement":
            first = self.kids(first)[0] if first.type == "expression_statement" else first
            start = [set_to(self.say(self.part(first, "left")), self.assigned(first)) if first.type == "assignment_expression" else self.say(first)]
        if test is not None and test.type == "expression_statement":
            test = self.kids(test)[0]
        test = None if test is None or test.type in (";", "empty_statement") else test
        parts = self.kids(after) if after is not None and after.type == "sequence_expression" else [after] if after is not None else []
        self.loop(n, start, test, self.after_round(parts), self.part(n, "body"), steps)

    def step_for_in_statement(self, n, steps):
        words = "For each {0} in {1}" if self.text(self.part(n, "operator")) == "of" else "For each key {0} of {1}"
        words = "For each {0} in {1}, waiting for each one" if any(c.type == "await" for c in n.children) else words
        target = self.target(self.part(n, "left"))
        self.each(n, self.reach(target, n) if any(c.type == "var" for c in n.children) else target, self.part(n, "right"), self.part(n, "body"), steps, words)

    def step_try_statement(self, n, steps):
        handler, last = self.part(n, "handler"), self.part(n, "finalizer")
        self.guarded(n, self.part(n, "body"), steps, handled=handler is not None)
        if handler:
            name = self.part(handler, "parameter")
            self.caught(handler, self.part(handler, "body"), steps, None, self.target(name) if name else None)
        if last:
            self.finish(last, self.part(last, "body"), steps)

    def step_switch_statement(self, n, steps):
        body = self.part(n, "body")
        self.choice(n, self.say(self.part(n, "value")), body, steps)
        cases, waiting = self.kids(body), []
        with steps.inside():
            for i, c in enumerate(cases):
                other, statements = c.type == "switch_default", [k for k in c.children_by_field_name("body") if k.is_named and "comment" not in k.type]
                waiting.append(None if other else self.say(self.part(c, "value")))
                if not statements and i + 1 < len(cases):
                    self.r.cover(*self.r.span(c))
                    continue
                names = [w for w in waiting if w is not None]
                label = P("If no case matches") if not names else P("Case {0}, or if no case matches", self.either(names)) if None in waiting else P("Case {0}", self.either(names))
                self.case(c, label, statements, steps, goes_on=i + 1 < len(cases))
                waiting = []

    def step_statement_block(self, n, steps):
        self.block(n, steps)

    def step_debugger_statement(self, n, steps):
        steps.add("Exit", P("Pause here while someone is watching with a debugger"), n)

    def step_hash_bang_line(self, n, steps):
        steps.add("Prepare", P("Tells the system which program runs this file"), n)

    # ---- Elements to show ----
    def step_return_statement(self, n, steps):
        values = self.kids(n)
        inner = self.unwrapped(values[0]) if values else None
        if inner is not None and inner.type in ELEMENTS and (self.lines(inner) > 1 or self.inner_parts(inner)):
            steps.add("Return", P("Give back what to show, listed below"), n, inner)
            self.r.cover(*[self.r.span(n)[0]] * 2)
            with steps.inside():
                self.show(inner, steps)
            return self.r.cover(*[self.r.span(n)[1]] * 2)
        super().step_return_statement(n, steps)

    def inner_parts(self, n):
        """What stands inside an element: text, elements and values."""
        return [c for c in self.kids(n) if c != self.part(n, "open_tag") and c != self.part(n, "close_tag") and not (c.type == "jsx_text" and not self.text(c).strip())
                and not (c.type == "jsx_expression" and not self.kids(c)) and c.type not in ("jsx_attribute", "identifier", "member_expression", "nested_identifier", "type_arguments")] if n.type != "jsx_self_closing_element" else []

    def element(self, n):
        """An element and its settings, in words."""
        tag = self.part(n, "open_tag") or n
        name = self.part(tag, "name")
        parts = []
        for a in tag.children_by_field_name("attribute"):
            if a.type == "jsx_expression":
                parts.append(self.say(self.kids(a)[0]))
                continue
            key, *value = self.kids(a)
            parts.append(set_to(self.text(key), self.setting(value[0])) if value else self.text(key))
        if name is None:
            return P("a group of elements")
        return P("the element {0} with {1}", self.text(name), listed(parts)) if parts else P("the element {0}", self.text(name))

    def setting(self, n):
        if n.type == "jsx_expression":
            return self.value(self.kids(n)[0]) if self.kids(n) else P("nothing")
        return self.say(n)

    def say_jsx_element(self, n):
        inside = self.inner_parts(n)
        if not inside:
            return self.element(n)
        if self.lines(n) == 1 and all(c.type in ("jsx_text", "html_character_reference") for c in inside):
            return P("{0}, containing {1}", self.element(n), q(" ".join(" ".join(self.text(c) for c in inside).split())))
        text = self.element(n)
        opened = self.part(n, "open_tag")
        self.r.apart((self.r.span(opened)[1] if opened is not None else self.r.span(n)[0], self.r.span(n)[1]), lambda steps: self.contents(n, steps))
        return P("{0}, containing what is listed below", text)

    say_jsx_self_closing_element = say_jsx_fragment = say_jsx_element

    def say_jsx_expression(self, n):
        return self.value(self.kids(n)[0]) if self.kids(n) else P("nothing")

    def say_jsx_text(self, n):
        return P("the text {0}", q(" ".join(self.text(n).split())))

    say_html_character_reference = say_jsx_text

    def contents(self, n, steps):
        with steps.inside():
            for c in self.inner_parts(n):
                self.show(c, steps)

    def show(self, n, steps):
        """Rows for something to show on the page."""
        if n.type == "jsx_expression":
            inner = self.unwrapped(self.kids(n)[0])
            return self.show(inner, steps) if inner.type in (*ELEMENTS, "binary_expression", "ternary_expression", "call_expression") else steps.add("Prepare", P("Show {0}", self.value(inner)), n)
        if n.type in ELEMENTS:
            inside = self.inner_parts(n)
            if inside and self.lines(n) == 1 and all(c.type in ("jsx_text", "html_character_reference") for c in inside):
                return steps.add("Prepare", P("Show {0}", self.say(n)), n)
            opened = self.part(n, "open_tag")
            first = self.r.span(n)[0], self.r.span(opened if opened is not None else n)[1]
            if inside:  # the row spans the whole element, its contents follow
                text = P("Show {0}", self.element(n))
                apart, self.r.later = self.r.later, []
                steps.add("Prepare", text, n, (first[1] + 1, first[1] + 1))
                steps.fill(apart)
                self.r.cover(*first)
                self.contents(n, steps)
                return self.r.cover(*[self.r.span(n)[1]] * 2)
            return steps.add("Prepare", P("Show {0}", self.element(n)), n)
        if n.type == "binary_expression" and self.text(self.part(n, "operator")) == "&&":
            right = self.unwrapped(self.part(n, "right"))
            label = P("If {0}", self.test(self.part(n, "left")))
            steps.add("Check", label, n, right)
            self.r.cover(*self.r.span(self.part(n, "left")))
            with steps.inside(label):
                return self.show(right, steps)
        if n.type == "ternary_expression":
            label, a, b = P("If {0}", self.test(self.part(n, "condition"))), self.unwrapped(self.part(n, "consequence")), self.unwrapped(self.part(n, "alternative"))
            steps.add("Check", label, (self.r.span(n)[0], self.r.span(a)[1]), a)
            self.r.cover(*self.r.span(self.part(n, "condition")))
            with steps.inside(label):
                self.show(a, steps)
            steps.add("Else", P("Otherwise"), b, b)
            self.r.cover(*[self.r.span(b)[0]] * 2)
            with steps.inside(P("Otherwise")):
                return self.show(b, steps)
        if n.type == "call_expression":
            on, name, args = self.called(n)
            f = self.unwrapped(args[0]) if len(args) == 1 else None
            if on is not None and self.text(name) == "map" and f is not None and f.type in FUNCTIONS and self.unwrapped(self.part(f, "body")).type in ELEMENTS:
                one = self.part(f, "parameter")
                label = P("For each {0} in {1}", listed([self.text(one)] if one else self.params(self.part(f, "parameters"))), self.say(on))
                steps.add("Loop", label, n, self.part(f, "body"))
                self.r.cover(self.r.span(n)[0], self.r.span(self.part(f, "body"))[0])
                with steps.inside(label):
                    return self.show(self.unwrapped(self.part(f, "body")), steps)
        if n.type in self.NOTHING or n.type == "false":
            return steps.add("Prepare", P("Show nothing"), n)
        steps.add("Prepare", P("Show {0}", self.value(n)), n)

    # ---- Links ----
    def type_of(self, n, env):
        text = self.text(n)
        return text if n.type == "identifier" and text in self.objects and text not in env else super().type_of(n, env)

    def declares(self, n):
        if n.type == "variable_declarator" and self.part(n, "name").type == "identifier":
            value, kind = self.part(n, "value"), self.part(n, "type")
            if kind:
                yield self.text(self.part(n, "name")), self.text(kind).lstrip(": ")
            elif value is not None and value.type in self.NEW:
                yield self.text(self.part(n, "name")), self.text(self.part(value, "constructor"))

    def own_fields(self, n):
        if n.type == "member_expression" and self.part(n, "object").type == "this" and self.text(self.part(n, "property")) in self.fields.get(self.owner_name, {}):
            yield self.text(self.part(n, "property"))


def grammar(name, reading):
    """Files with elements in the code (<div>…</div>) need the grammar that knows them; a cast like <T>x needs the other."""
    import grammars
    from tree_sitter import Parser

    if not re.search(rb"</|/>", reading.data):
        return "typescript"
    wrong = {}
    for kind in ("typescript", "tsx"):
        root = Parser(grammars.load(kind)).parse(reading.data).root_node
        if not root.has_error:
            return kind
        stack, wrong[kind] = [root], 0
        while stack:
            n = stack.pop()
            if n.is_error or n.is_missing:
                wrong[kind] += n.end_byte - n.start_byte + 1
            elif n.has_error:
                stack.extend(n.children)
    return min(wrong, key=wrong.get)


def prepare(reading, grammar):
    """An interface that can be called in several ways: the parser needs an end between two of them where one begins with <."""
    from tree_sitter import Parser

    data = reading.data
    end = re.compile(rb"(?<=[\w>)\]}'\"])([ \t]*(?://[^\n]*)?\n(?:[ \t]*\n)*[ \t]*)[ \t](?=<\s*(?:const\s+)?\w+(?:\s+extends\b|\s*[,=]|>\())")
    if not end.search(data) or not Parser(grammar).parse(data).root_node.has_error:
        return data
    return end.sub(rb"\1;", data)


def read(reading, root):
    ts = TypeScript(reading)
    ts.learn(root)
    steps = Steps(reading, P("the program"))
    ts.block_of_file(root, steps, runs=any(c.type not in ("import_statement", "comment", "interface_declaration", "type_alias_declaration", "function_declaration", "class_declaration") for c in root.named_children))
