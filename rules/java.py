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
"""Java: from the parser's tree to everyday steps."""
import re
from analyze_code import Steps
from phrases import P, item, listed, member, new, q, set_to, marked, once, marked_kind
from rules.common import Common

# Calls everyone meets. {0} is the first value, or what it is called on in KNOWN_ON. A capital marks something done.
KNOWN = {
    ("System.out.println", 0): "Print an empty line", ("System.out.println", 1): "Print {0}", ("System.out.print", 1): "Print {0}",
    ("System.out.printf", None): "Print {0}", ("System.err.println", 1): "Print the error {0}", ("System.exit", 1): "Stop the program with the code {0}",
    ("Math.max", 2): "the largest of {0} and {1}", ("Math.min", 2): "the smallest of {0} and {1}", ("Math.abs", 1): "{0} without its sign",
    ("Math.sqrt", 1): "the square root of {0}", ("Math.pow", 2): "{0} to the power of {1}", ("Math.round", 1): "{0} rounded to a whole number",
    ("Math.floor", 1): "{0} rounded down", ("Math.ceil", 1): "{0} rounded up", ("Math.random", 0): "a random number from 0 up to 1",
    ("Integer.parseInt", 1): "the whole number in {0}", ("Long.parseLong", 1): "the whole number in {0}", ("Double.parseDouble", 1): "{0} as a number",
    ("String.valueOf", 1): "{0} as text", ("Integer.toString", 1): "{0} as text", ("Objects.equals", 2): "{0} has the same value as {1}",
    ("Objects.isNull", 1): "{0} is not set", ("Objects.nonNull", 1): "{0} is set", ("System.currentTimeMillis", 0): "the current time in milliseconds",
    ("Arrays.asList", None): "the list {0}", ("List.of", 0): "an empty list", ("List.of", None): "the list {0}", ("Set.of", None): "a set with {0}",
    ("Thread.sleep", 1): "Wait {0} milliseconds",
}
KNOWN_ON = {
    ("equals", 1): "{0} has the same value as {1}", ("equalsIgnoreCase", 1): "{0} equals {1}, ignoring capitals", ("isEmpty", 0): "{0} is empty", ("isBlank", 0): "{0} is empty",
    ("size", 0): "the number of items in {0}", ("length", 0): "the number of characters in {0}", ("charAt", 1): "the character at position {1} in {0}",
    ("contains", 1): "{0} contains {1}", ("containsKey", 1): "{0} has {1}", ("startsWith", 1): "{0} starts with {1}", ("endsWith", 1): "{0} ends with {1}",
    ("toLowerCase", 0): "{0} in lower case", ("toUpperCase", 0): "{0} in capitals", ("trim", 0): "{0} without spaces at the ends",
    ("strip", 0): "{0} without spaces at the ends", ("substring", 1): "the part of {0} from position {1} on",
    ("substring", 2): "the part of {0} from position {1} to just before {2}", ("split", 1): "{0} split at each {1}",
    ("replace", 2): "{0} with {1} replaced by {2}", ("indexOf", 1): "the position of {1} in {0}", ("toString", 0): "{0} as text",
    ("add", 1): "Put {1} into {0}", ("addAll", 1): "Put everything in {1} into {0}", ("put", 2): "Store {2} under {1} in {0}", ("remove", 1): "Remove {1} from {0}",
    ("clear", 0): "Empty {0}", ("getOrDefault", 2): "the value stored under {1} in {0} or, if that is missing, {2}", ("keySet", 0): "the keys of {0}",
    ("values", 0): "the values in {0}", ("entrySet", 0): "the key and value pairs in {0}", ("getMessage", 0): "the message of {0}", ("close", 0): "Close {0}",
}


class Java(Common):
    DEFINITIONS = ("class_declaration", "interface_declaration", "enum_declaration", "record_declaration", "annotation_type_declaration", "method_declaration", "constructor_declaration")
    CALLS = ("method_invocation",)
    NEW = ("object_creation_expression",)
    BLOCKS = ("block", "constructor_body")
    COMPOUND = (*Common.COMPOUND, "instanceof_expression", "cast_expression", "lambda_expression", "switch_expression")
    PLAIN = ("identifier", "decimal_integer_literal", "hex_integer_literal", "binary_integer_literal", "octal_integer_literal", "decimal_floating_point_literal",
             "hex_floating_point_literal", "character_literal", "true", "false", "null_literal", "field_access")
    KNOWN, KNOWN_ON = KNOWN, KNOWN_ON
    NAMES = {"class": "Define the class {0}", "interface": "Define the interface {0}", "enum": "Define the set of choices {0}", "record": "Define the record {0}",
             "annotation": "Define the label {0}, to mark other code with"}

    # Values
    plain = Common.plain
    say_decimal_integer_literal = say_hex_integer_literal = say_binary_integer_literal = say_octal_integer_literal = plain
    say_decimal_floating_point_literal = say_hex_floating_point_literal = plain
    say_scoped_identifier = say_scoped_type_identifier = say_generic_type = say_array_type = say_integral_type = say_floating_point_type = plain
    say_boolean_type = say_void_type = say_type_identifier = say_annotated_type = plain
    say_character_literal = Common.raw_text
    say_super = lambda self, n: P("the class this one is based on")
    say_class_literal = lambda self, n: P("the type {0}", self.text(self.kids(n)[0]))
    say_method_reference = lambda self, n: P("the function {0}", self.text(n))
    say_underscore_pattern = lambda self, n: P("anything")

    def say_string_literal(self, n):
        text = self.text(n)
        return q("\n".join(l.strip() for l in text[3:-3].strip().split("\n"))) if text.startswith('"""') else q(text[1:-1])

    def say_field_access(self, n):
        on, name = self.part(n, "object"), self.text(self.part(n, "field"))
        if name == "length" and on.type != "this":
            return P("the number of items in {0}", self.side(on))
        text = self.text(n)
        return text if re.fullmatch(r"[A-Z]\w*(?:\.\w+)+", text) else member(name, self.side(on))

    def say_array_access(self, n):
        index = self.part(n, "index")
        return item(self.say(index), self.side(self.part(n, "array")), index.type == "decimal_integer_literal")

    def called(self, n):
        return self.part(n, "object"), self.part(n, "name"), self.kids(self.part(n, "arguments"))

    def say_method_invocation(self, n):
        return self.call(n)

    def say_object_creation_expression(self, n):
        name, body = self.text(self.part(n, "type")), self.first(n, "class_body")
        made = new(name, self.values(self.kids(self.part(n, "arguments"))))
        if not body:
            return made
        self.r.apart(body, lambda steps: self.own_class(n, name, body, steps))
        return P("{0} with functions of its own, shown below", made)

    def own_class(self, n, name, body, steps):
        """new X() { … }: a class without a name, made for this one object."""
        bare = self.plain_name(name)
        with steps.inside(), self.inside_class(bare, self.owner, [bare]):
            self.members(body, steps)

    def say_array_creation_expression(self, n):
        value = self.part(n, "value")
        if value:
            return self.value(value)
        sizes = [self.say(self.kids(d)[0]) for d in n.children_by_field_name("dimensions") if self.kids(d)]
        kind = self.text(self.part(n, "type"))
        return P("a new list with room for {0} {1}", P("{0} times {1}", *sizes[:2]) if len(sizes) > 1 else sizes[0], kind) if sizes else P("an empty list")

    def say_array_initializer(self, n):
        return self.group(n, "list", self.kids(n), self.say)

    say_element_value_array_initializer = say_array_initializer

    def say_cast_expression(self, n):
        return self.cast(self.side(self.part(n, "value")), self.text(self.part(n, "type")))

    def say_instanceof_expression(self, n):
        kind, name = self.part(n, "right", "pattern"), self.part(n, "name")
        text = P("{0} is a kind of {1}", self.side(self.part(n, "left")), self.pattern(kind) if "pattern" in kind.type else self.text(kind))
        return P("{0} (called {1} here)", text, self.text(name)) if name else text

    def say_lambda_expression(self, n):
        given, body = self.part(n, "parameters"), self.part(n, "body")
        return self.small(n, [self.text(given)] if given.type == "identifier" else self.params(given), body)

    def say_template_expression(self, n):
        return P("the text {0}", self.text(n))

    def say_switch_expression(self, n):
        body = self.part(n, "body")
        self.r.apart(body, lambda steps: self.cases(body, steps))
        return P("the outcome of the case chosen below using {0}", self.say(self.part(n, "condition")))

    # Definitions
    def params(self, n):
        out = []
        for c in self.kids(n):
            if c.type == "identifier":
                out.append(self.text(c))
            elif c.type == "formal_parameter":
                out.append(self.text(self.part(c, "name")))
            elif c.type == "spread_parameter":
                out.append(P("any further {0}", self.text(self.part(self.first(c, "variable_declarator"), "name"))))
        return out

    def types(self, n):
        return {self.text(self.part(c, "name")): self.plain_name(self.text(self.part(c, "type"))) for c in self.kids(n) if c.type == "formal_parameter"}

    def labels(self, n, steps):
        """Annotations in front of a definition."""
        for a in self.kids(self.first(n, "modifiers") or n):
            if a.type in ("marker_annotation", "annotation"):
                name = self.text(self.part(a, "name"))
                if name == "Override":
                    steps.add("Prepare", P("The function below replaces the one of the class or interface this is based on"), a)
                    continue
                given = self.part(a, "arguments")
                steps.add("Prepare", P("Mark the definition below with {0}: {1}", name, listed(self.say(c) for c in self.kids(given)))
                          if given and self.kids(given) else P("Mark the definition below with {0}", name), a)

    def say_element_value_pair(self, n):
        return set_to(self.text(self.part(n, "key")), self.value(self.part(n, "value")))

    def say_annotation(self, n):
        given = self.part(n, "arguments")
        return P("{0} with {1}", self.text(self.part(n, "name")), listed(self.say(c) for c in self.kids(given))) if given and self.kids(given) else self.text(self.part(n, "name"))

    say_marker_annotation = say_annotation

    def modifiers(self, n):
        found = self.first(n, "modifiers")
        return [self.text(c) for c in found.children if not c.is_named] if found else []

    def is_static(self, n):
        return re.search(r"\bstatic\b", self.text(self.first(n, "modifiers"))) is not None

    def head(self, n, name):
        """How a function is introduced in the source, without its labels and body."""
        kept = [self.text(c) for c in (self.first(n, "modifiers").children if self.first(n, "modifiers") else []) if not c.is_named]
        return " ".join([*kept, *(filter(None, [self.text(self.part(n, "type"))])), name + self.text(self.part(n, "parameters"))])

    def step_method_declaration(self, n, steps):
        self.labels(n, steps)
        name, body, params = self.text(self.part(n, "name")), self.part(n, "body"), self.part(n, "parameters")
        at = self.part(n, "name")
        if not body:
            wording = "Every {0} must offer the function {1}, giving {2}" if self.text(self.part(n, "type")) != "void" else "Every {0} must offer the function {1}"
            return steps.add("Prepare", P(wording, self.owner_name or "", f"{name}({', '.join(self.params(params))})", *([self.text(self.part(n, "type"))] if "{2}" in wording else [])),
                             (self.r.span(at)[0], self.r.span(n)[1]))
        steps.add("Prepare", P("Define the function {0}", name), (self.r.span(at)[0], self.r.span(n)[1]), body)
        given = self.params(params)
        start = name == "main" and (self.is_static(n) or not given) and (not given or "String" in self.text(params))
        self.make(n, name, given, body, self.head(n, name), start, self.types(params))

    def step_constructor_declaration(self, n, steps):
        self.labels(n, steps)
        name, body, params = self.text(self.part(n, "name")), self.part(n, "body"), self.part(n, "parameters")
        steps.add("Prepare", P("Define how a new {0} is set up", name), (self.r.span(self.part(n, "name"))[0], self.r.span(n)[1]), body)
        self.make(n, name, self.params(params) if params else [], body, self.head(n, name), types=self.types(params) if params else None)

    step_compact_constructor_declaration = step_constructor_declaration

    def step_static_initializer(self, n, steps):
        label = P("Once, when the class is first used")
        steps.add("Prepare", label, n, self.kids(n)[0])
        self.body(label, self.kids(n)[0], steps)

    def step_explicit_constructor_invocation(self, n, steps):
        which = P("Start with the setup of the class this one is based on") if self.text(self.part(n, "constructor")) == "super" else P("Start with another setup of this class")
        values = self.values(self.kids(self.part(n, "arguments")))
        steps.add("Action", P("{0}, using {1}", which, listed(values)) if values else which, n)

    def step_field_declaration(self, n, steps):
        self.labels(n, steps)
        kind, shared = self.text(self.part(n, "type")), self.is_static(n) or n.type == "constant_declaration"
        for d in n.children_by_field_name("declarator"):
            name, value = self.text(self.part(d, "name")), self.part(d, "value")
            has = P("All objects of the class share {0} ({1})" if shared else "Each object has {0} ({1})", name, kind)
            text = marked(P("{0}, starting as {1}", has, self.value(value)) if value else has, self.modifiers(n), protected=P("for its package and the classes based on it"))
            steps.add("Prepare", text, (self.r.span(self.part(n, "type"))[0], self.r.span(n)[1]))

    step_constant_declaration = step_field_declaration

    def based_on(self, n):
        names = []
        for part in ("superclass", "super_interfaces", "extends_interfaces"):
            for c in self.kids(self.first(n, part)) if self.first(n, part) else []:
                names += [self.text(t) for t in (self.kids(c) if c.type == "type_list" else [c])]
        return names

    def kind(self, n, steps):
        """A class, interface, enum, record or annotation."""
        self.labels(n, steps)
        what, name, body = n.type.split("_")[0], self.text(self.part(n, "name")), self.part(n, "body")
        bases = self.based_on(n)
        text = P(self.NAMES[what], name)
        text = marked_kind(P("{0}, based on {1}", text, listed(bases)) if bases else text, [m for m in self.modifiers(n) if m != "sealed"], protected=P("for its package and the classes based on it"))
        steps.add("Prepare", text, (self.r.span(self.part(n, "name"))[0], self.r.span(n)[1]), body)
        params = self.part(n, "parameters")
        fields = [(self.text(self.part(c, "name")), self.text(self.part(c, "type")), c) for c in (self.kids(params) if params else []) if c.type == "formal_parameter"]
        for c in self.kids(body):
            if c.type in ("field_declaration", "constant_declaration"):
                fields += [(self.text(self.part(d, "name")), self.text(self.part(c, "type")), d) for d in c.children_by_field_name("declarator")]
            elif c.type == "enum_constant":
                fields.append((self.text(self.part(c, "name")), name, c))
        usr = self.r.type(name, n, fields, self.remark(n), [self.plain_name(b) for b in bases])
        self.fields[name] = {f: self.plain_name(t) for f, t, _ in fields}
        with steps.inside(), self.inside_class(name, usr, [self.plain_name(b) for b in bases]):
            if params and self.kids(params):
                steps.add("Prepare", P("Each object holds {0}", listed(self.params(params))), params)
            self.members(body, steps)
        self.separate.add(n.id)

    step_class_declaration = step_interface_declaration = step_enum_declaration = step_record_declaration = step_annotation_type_declaration = kind

    def members(self, body, steps):
        choices = [c for c in self.kids(body) if c.type == "enum_constant"]
        if len(choices) > 1 and self.lines((self.r.span(choices[0])[0], self.r.span(choices[-1])[1])) <= 2 and not any(self.part(c, "body", "arguments") for c in choices):
            steps.add("Prepare", P("The choices are {0}", listed(self.text(self.part(c, "name")) for c in choices)), (self.r.span(choices[0])[0], self.r.span(choices[-1])[1]))
            choices = []
        for c in self.kids(body):
            if c.type == "enum_constant":
                self.enum_constant(c, steps) if choices else None
            elif c.type == "enum_body_declarations":
                self.members(c, steps)
            else:
                self.step(c, steps)

    def enum_constant(self, n, steps):
        self.labels(n, steps)
        name, given, body = self.text(self.part(n, "name")), self.part(n, "arguments"), self.part(n, "body")
        text = P("The choice {0}, set up with {1}", name, listed(self.values(self.kids(given)))) if given and self.kids(given) else P("The choice {0}", name)
        steps.add("Prepare", text, (self.r.span(self.part(n, "name"))[0], self.r.span(n)[1]), body)
        if body:
            with steps.inside(), self.inside_class(name, self.owner, [self.owner_name]):
                self.members(body, steps)

    def step_annotation_type_element_declaration(self, n, steps):
        value = self.part(n, "value")
        text = P("Each object has {0} ({1})", self.text(self.part(n, "name")), self.text(self.part(n, "type")))
        steps.add("Prepare", P("{0}, starting as {1}", text, self.value(value)) if value else text, n)

    def step_package_declaration(self, n, steps):
        steps.add("Prepare", P("The code below belongs to {0}", self.text(self.first(n, "scoped_identifier", "identifier"))), n)

    def step_import_declaration(self, n, steps):
        name = self.text(self.kids(n)[0])
        if self.first(n, "asterisk"):
            return steps.add("Prepare", P("Use everything from {0}", name), n)
        source, _, last = name.rpartition(".")
        self.imports[last] = source if any(c.type == "static" for c in n.children) else name
        steps.add("Prepare", P("Use {0} from {1}", last, source), n)

    def step_module_declaration(self, n, steps):
        steps.add("Prepare", P("Define the module {0}", self.text(self.part(n, "name"))), n, self.part(n, "body"))
        with steps.inside():
            for c in self.kids(self.part(n, "body")):
                self.step(c, steps)

    def step_requires_module_directive(self, n, steps):
        steps.add("Prepare", P("Needs the module {0}", self.text(self.part(n, "module"))), n)

    def step_exports_module_directive(self, n, steps):
        steps.add("Prepare", P("Share {0} with other modules", self.text(self.part(n, "package"))), n)

    step_opens_module_directive = step_exports_module_directive

    def step_uses_module_directive(self, n, steps):
        steps.add("Prepare", P("Looks for providers of {0}", self.text(self.part(n, "type"))), n)

    def step_provides_module_directive(self, n, steps):
        steps.add("Prepare", P("Provides {0}, made by {1}", self.text(self.part(n, "provided")), listed(self.text(c) for c in n.children_by_field_name("provider"))), n)

    # Statements
    def step_local_variable_declaration(self, n, steps):
        self.labels(n, steps)
        for d in n.children_by_field_name("declarator"):
            name, value = self.text(self.part(d, "name")), self.part(d, "value")
            text = P("Set {0} to {1}", name, self.value(value)) if value else P("Declare {0} as {1}", name, self.text(self.part(n, "type")))
            steps.add("Prepare", once(text) if "final" in self.modifiers(n) else text,
                      n if len(n.children_by_field_name("declarator")) < 2 else d)

    def step_for_statement(self, n, steps):
        start = []
        for c in n.children_by_field_name("init"):
            if c.type == "local_variable_declaration":
                start += [set_to(self.text(self.part(d, "name")), self.value(self.part(d, "value"))) for d in c.children_by_field_name("declarator") if self.part(d, "value")]
            else:
                start.append(self.say_assignment(c))
        self.loop(n, start, self.part(n, "condition"), self.after_round(n.children_by_field_name("update")), self.part(n, "body"), steps)

    def say_assignment(self, n):
        return set_to(self.say(self.part(n, "left")), self.assigned(n)) if n.type == "assignment_expression" else self.say(n)

    def step_enhanced_for_statement(self, n, steps):
        self.each(n, self.text(self.part(n, "name")), self.part(n, "value"), self.part(n, "body"), steps)

    def step_try_statement(self, n, steps):
        opened = []
        for c in self.kids(self.part(n, "resources")) if self.part(n, "resources") else []:
            opened.append(set_to(self.text(self.part(c, "name")), self.say(self.part(c, "value"))) if self.part(c, "name") else self.say(self.kids(c)[0]))
        handlers = [c for c in self.kids(n) if c.type == "catch_clause"]
        self.guarded(n, self.part(n, "body"), steps, opened, bool(handlers))
        for c in handlers:
            given = self.first(c, "catch_formal_parameter")
            kinds = self.either(self.text(t) for t in self.kids(self.first(given, "catch_type")))
            self.caught(c, self.part(c, "body"), steps, kinds, self.text(self.part(given, "name")))
        if last := self.first(n, "finally_clause"):
            self.finish(last, self.kids(last)[0], steps)

    step_try_with_resources_statement = step_try_statement

    def step_synchronized_statement(self, n, steps):
        steps.add("Prepare", P("Let only one thread at a time do the following, using the lock {0}", self.say(self.kids(n)[0])), n, self.part(n, "body"))
        self.body(None, self.part(n, "body"), steps)

    def step_assert_statement(self, n, steps):
        test, *message = self.kids(n)
        text = P("Stop with an error unless {0}", self.test(test))
        steps.add("Guard", P("{0}. {1}", text, P("The error says {0}", self.say(message[0]))) if message else text, n)

    def step_yield_statement(self, n, steps):
        steps.add("Return", P("The outcome of this case is {0}", self.say(self.kids(n)[0])), n)

    def step_switch_expression(self, n, steps):
        body = self.part(n, "body")
        self.choice(n, self.say(self.part(n, "condition")), body, steps)
        with steps.inside():
            self.cases(body, steps)

    def pattern(self, n):
        if n.type in ("pattern", "type_pattern", "record_pattern") and n.type == "pattern":
            n = self.kids(n)[0]
        if n.type == "type_pattern":
            *kind, name = self.kids(n)
            return P("a {0} (called {1})", self.text(kind[-1]) if kind else "", self.text(name))
        if n.type == "record_pattern":
            return P("the pattern {0}", self.text(n))
        return self.say(n)

    def case_label(self, labels):
        """The words of `case a, b when c` or `default`."""
        kinds, only, other = [], None, False
        for label in labels:
            for c in self.kids(label):
                if c.type == "guard":
                    only = self.test(self.kids(c)[0])
                else:
                    kinds.append(self.pattern(c))
            other |= not self.kids(label)
        if other:
            return P("If no case matches")
        text = P("Case {0}", self.either(kinds))
        return P("{0}, if {1}", text, only) if only else text

    def cases(self, body, steps):
        waiting = []
        for c in self.kids(body):
            labels = [k for k in self.kids(c) if k.type == "switch_label"]
            rest = [k for k in self.kids(c) if k.type != "switch_label"]
            if c.type == "switch_rule":
                label, inner = self.case_label(labels), rest[0]
                steps.add("Case", label, c, inner)
                with steps.inside(label), self.place("choice"):
                    if inner.type == "expression_statement" and self.kids(inner)[0].type not in (*self.CALLS, "assignment_expression", "update_expression"):
                        steps.add("Return", P("The outcome of this case is {0}", self.say(self.kids(inner)[0])), inner)
                    else:
                        self.block(inner, steps)
                continue
            waiting += labels
            if rest:
                self.case(c, self.case_label(waiting), rest, steps, goes_on=c.next_named_sibling is not None)
                waiting = []
            else:
                self.r.cover(*self.r.span(c))
        if waiting:
            steps.add("Case", self.case_label(waiting), waiting[-1])

    # Links
    def declares(self, n):
        if n.type == "local_variable_declaration":
            kind = self.text(self.part(n, "type"))
            for d in n.children_by_field_name("declarator"):
                value = self.part(d, "value")
                yield self.text(self.part(d, "name")), self.text(self.part(value, "type")) if kind == "var" and value and value.type in self.NEW else kind
        elif n.type in ("enhanced_for_statement", "resource", "instanceof_expression") and self.part(n, "name"):
            yield self.text(self.part(n, "name")), self.text(self.part(n, "type", "right"))

    def own_fields(self, n):
        mine = self.fields.get(self.owner_name, {})
        if n.type == "field_access" and self.text(self.part(n, "object")) == "this":
            yield self.text(self.part(n, "field"))
        elif n.type == "identifier" and self.text(n) in mine and n.parent.type not in ("field_access", "method_invocation", "variable_declarator", "formal_parameter"):
            yield self.text(n)
        elif n.type == "identifier" and self.text(n) in mine and self.part(n.parent, "object") == n:
            yield self.text(n)


def read(reading, root):
    java = Java(reading)
    stack = [root]
    while stack:
        n = stack.pop()
        if n.type == "method_declaration":
            name = reading.text(java.part(n, "name"))
            java.own_names.add(name)
            java.returns[name] = java.plain_name(reading.text(java.part(n, "type")))
        stack.extend(n.named_children)
    steps = Steps(reading, P("the program"))
    java.block_of_file(root, steps)
