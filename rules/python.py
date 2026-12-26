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
"""Python: from the parser's tree to everyday steps."""
import ast, re, warnings
from analyze_code import Steps
from phrases import P, THIS, as_step, assign, bare, binary, code, few, item, listed, member, q, sentences, set_to, unary
from rules.common import Common

# Calls everyone meets, by name: how many values they take, and the sentence. A capital marks something done.
KNOWN = {
    ("len", 1): "the number of items in {0}", ("str", 1): "{0} as text", ("int", 1): "the whole number in {0}", ("float", 1): "{0} as a number",
    ("max", None): "the largest of {0}", ("min", None): "the smallest of {0}", ("sum", 1): "the total of {0}", ("sorted", 1): "{0} in sorted order",
    ("isinstance", 2): "{0} is a kind of {1}", ("range", 1): "the numbers from 0 to just before {0}", ("range", 2): "the numbers from {0} to just before {1}",
    ("range", 3): "the numbers from {0} to just before {1}, in steps of {2}", ("enumerate", 1): "{0} with the position of each item",
    ("abs", 1): "{0} without its sign", ("pow", 2): "{0} to the power of {1}", ("type", 1): "the type of {0}", ("round", 1): "{0} rounded to a whole number", ("input", 1): "the text typed in after the question {0}", ("reversed", 1): "{0} in reverse order",
    ("list", 0): "an empty list", ("dict", 0): "an empty group", ("set", 0): "an empty set", ("print", 0): "Print an empty line", ("print", None): "Print {0}",
    ("super", 0): "the class this one is based on", ("sys.exit", 0): "Stop the program", ("sys.exit", 1): "Stop the program with the code {0}",
}
# The same for calls on something: {0} is what they are called on.
KNOWN_ON = {
    ("append", 1): "Add {1} to the end of {0}", ("extend", 1): "Add everything in {1} to the end of {0}", ("lower", 0): "{0} in lower case",
    ("upper", 0): "{0} in capitals", ("strip", 0): "{0} without spaces at the ends", ("startswith", 1): "{0} starts with {1}",
    ("endswith", 1): "{0} ends with {1}", ("join", 1): "the items of {1} joined with {0}", ("replace", 2): "{0} with {1} replaced by {2}",
    ("split", 1): "{0} split at each {1}", ("split", 0): "{0} split into words", ("keys", 0): "the keys of {0}", ("values", 0): "the values in {0}",
    ("items", 0): "the key and value pairs in {0}", ("get", 1): "the value stored under {1} in {0}",
    ("get", 2): "the value stored under {1} in {0} or, if that is missing, {2}", ("isdigit", 0): "{0} consists of digits only",
}

warnings.simplefilter("ignore", SyntaxWarning)  # odd escapes in the file being read are not ours to report


class Python(Common):
    DEFINITIONS = ("function_definition", "class_definition", "decorated_definition")
    CALLS = ("call",)
    BLOCKS = ("block", "module")
    NOTHING = ("none",)
    TEXTS = ("string", "concatenated_string")
    PLAIN = ("identifier", "integer", "float", "true", "false", "none", "attribute")
    COMPOUND = ("boolean_operator", "binary_operator", "conditional_expression", "comparison_operator", "lambda", "named_expression", "not_operator")
    SIGNS = {"is": "same", "is not": "not same", "<>": "!="}
    TRUTH = "{0} is set"
    SCOPED = True
    CONSTRUCTOR = "__init__"
    KNOWN, KNOWN_ON = KNOWN, KNOWN_ON
    ENDS = ("return_statement", "raise_statement", "continue_statement", "break_statement")

    def say_identifier(self, n):
        return THIS if self.text(n) == "self" else self.text(n)

    say_integer = say_float = say_dotted_name = Common.plain
    say_none = lambda self, n: P("nothing (None)")
    say_ellipsis = lambda self, n: P("nothing yet (...)")

    def say_string(self, n):
        prefix = self.text(n.children[0]).lower() if n.children else ""
        if "f" in prefix or "t" in prefix.rstrip("\"'"):
            parts = []
            for c in n.children[1:-1]:
                if c.type == "interpolation":
                    parts.append(self.side(c.child_by_field_name("expression")))
                else:
                    parts.append(q(self.text(c).replace("{{", "{").replace("}}", "}")))
            return P("{0} as text", parts[0]) if len(parts) == 1 and n.children[1].type == "interpolation" else self.joined(parts)
        try:
            value = ast.literal_eval(self.text(n))
        except (ValueError, SyntaxError, MemoryError, RecursionError):
            return self.r.unknown(n)
        return P("the bytes {0}", q(value.decode("latin-1"))) if isinstance(value, bytes) else q(value)

    def say_concatenated_string(self, n):
        parts = [self.say(c) for c in self.kids(n)]
        return self.joined([p.parts[0] if getattr(p, "key", "") == "the text {0}" else p for p in parts])

    say_binary_operator = Common.say_binary_expression

    def say_boolean_operator(self, n):
        return binary(self.text(self.part(n, "operator")), self.side(self.part(n, "left")), self.side(self.part(n, "right")))

    def test(self, n, within=False):
        if n.type == "boolean_operator":
            return binary(self.text(self.part(n, "operator")), self.test(self.part(n, "left"), True), self.test(self.part(n, "right"), True))
        return super().test(n, within)

    def say_comparison_operator(self, n):
        values = self.kids(n)
        signs = [" ".join(self.text(c).split()) for c in n.children_by_field_name("operators")]
        parts = []
        for a, sign, b in zip(values, signs, values[1:]):
            if b.type == "none" and sign in ("is", "==", "is not", "!="):
                parts.append(P("{0} is set" if sign in ("is not", "!=") else "{0} is not set", self.side(a)))
            else:
                parts.append(binary(self.SIGNS.get(sign, sign), self.side(a), self.side(b)))
        text = parts[0]
        for p in parts[1:]:
            text = P("{0} and {1}", text, p)
        return text

    def say_not_operator(self, n):
        return unary("not", self.test(self.part(n, "argument")))

    def say_unary_operator(self, n):
        return unary(self.text(self.part(n, "operator")), self.side(self.part(n, "argument")))

    def say_await(self, n):
        return unary("await", self.say(self.kids(n)[0]))

    def say_attribute(self, n):
        return member(self.text(self.part(n, "attribute")), self.side(self.part(n, "object")))

    def say_subscript(self, n):
        of = self.side(self.part(n, "value"))
        keys = n.children_by_field_name("subscript")
        if len(keys) == 1 and keys[0].type == "slice":
            return self.part_of(keys[0], of)
        if len(keys) == 1:
            return item(self.say(keys[0]), of, keys[0].type == "integer")
        return item(listed(self.say(k) if k.type != "slice" else self.text(k) for k in keys), of)

    def part_of(self, n, of):
        found, at = [None, None, None], 0
        for c in n.children:
            if c.type == ":":
                at += 1
            elif c.type != "comment":
                found[at] = c
        from_end = [self.bracketed(self.part(c, "argument")) if c is not None and c.type == "unary_operator" and self.text(self.part(c, "operator")) == "-" else None for c in found[:2]]
        from_end = [P("({0})", bare(t)) if t and " " in t else t for t in from_end]
        start, stop, step = (c if c is None else self.bracketed(c) for c in found)
        if not step and from_end[0] and not stop:
            return P("the last item of {0}, as a list", of) if from_end[0] == "1" else P("the last {0} items of {1}", from_end[0], of)
        if not step and from_end[1] and not start:
            return P("{0} without its last item", of) if from_end[1] == "1" else P("{0} without its last {1} items", of, from_end[1])
        if start and stop:
            text = P("the part of {0} from position {1} to just before {2}", of, start, stop)
        elif start:
            text = P("the part of {0} from position {1} on", of, start)
        else:
            text = P("the part of {0} before position {1}", of, stop) if stop else P("all of {0}", of)
        return P("{0}, in steps of {1}", text, step) if step else text

    # Calls
    def called(self, n):
        f, given = self.part(n, "function"), self.part(n, "arguments")
        args = [given] if given.type == "generator_expression" else self.kids(given)
        return (self.part(f, "object"), self.part(f, "attribute"), args) if f.type == "attribute" else (None, f, args)

    def say_call(self, n):
        return self.call(n)

    def word(self, name):
        return self.text(name) if name.type == "identifier" else self.side(name)

    def unusual(self, a):
        return a.type in ("keyword_argument", "list_splat", "dictionary_splat")

    def creates(self, name):
        text = self.text(name)
        return text[:1].isupper() and text.isidentifier() and not (text.isupper() and len(text) > 1)

    def say_keyword_argument(self, n):
        return set_to(self.text(self.part(n, "name")), self.bracketed(self.part(n, "value")))

    def say_list_splat(self, n):
        return P("everything in {0}", self.say(self.kids(n)[0]))

    say_dictionary_splat = say_list_splat_pattern = say_dictionary_splat_pattern = say_list_splat

    # Groups
    def say_list(self, n):
        return self.group(n, "list", self.kids(n), self.value)

    say_tuple = say_tuple_expression = say_list

    def say_set(self, n):
        return self.group(n, "set", self.kids(n), self.value)

    def say_dictionary(self, n):
        return self.group(n, "group", self.kids(n), self.say)

    def say_pair(self, n):
        return set_to(self.say(self.part(n, "key")), self.value(self.part(n, "value")))

    def say_expression_list(self, n):
        return listed(self.say(c) for c in self.kids(n))

    say_pattern_list = say_tuple_pattern = say_list_pattern = say_expression_list

    def comprehension(self, n, kind):
        body, *rest = self.kids(n)
        text = P(kind, self.value(body))
        for c in rest:
            if c.type == "for_in_clause":
                text = P("{0}, for each {1} in {2}", text, self.say(self.part(c, "left")), listed(self.bracketed(x) for x in c.children_by_field_name("right")))
            else:
                text = P("{0}, only where {1}", text, self.test(self.kids(c)[0]))
        return text

    say_list_comprehension = lambda self, n: self.comprehension(n, "a list of {0}")
    say_set_comprehension = lambda self, n: self.comprehension(n, "a set of {0}")
    say_dictionary_comprehension = lambda self, n: self.comprehension(n, "a group of {0}")
    say_generator_expression = lambda self, n: self.comprehension(n, "a series of {0}")

    def say_conditional_expression(self, n):
        a, test, b = self.kids(n)
        return self.choose(test, a, b)

    def say_lambda(self, n):
        params = self.part(n, "parameters")
        given = listed(self.params(params)) if params else ""
        result = self.value(self.part(n, "body"))
        return P("a small function: given {0}, it gives {1}", given, result) if given else P("a small function that gives {0}", result)

    def say_named_expression(self, n):
        return P("{0} (now set to {1})", self.text(self.part(n, "name")), self.value(self.part(n, "value")))

    def given_out(self, n):
        values = self.kids(n)
        if not values:
            return P("nothing (None)")
        return P("each item of {0}", self.say(values[0])) if any(c.type == "from" for c in n.children) else self.value(values[0])

    def say_yield(self, n):
        return P("the answer after handing out {0}", self.given_out(n))

    # Definitions
    def params(self, n):
        out = []
        for c in self.kids(n):
            if c.type in ("identifier", "tuple_pattern"):
                out.append(self.text(c))
            elif c.type in ("default_parameter", "typed_default_parameter"):
                out.append(P("{0} (default {1})", self.text(self.part(c, "name")), self.say(self.part(c, "value"))))
            elif c.type == "typed_parameter":
                inner = self.kids(c)[0]
                out.append(self.params(c)[0] if inner.type != "identifier" else self.text(inner))
            elif c.type in ("list_splat_pattern", "dictionary_splat_pattern"):
                out.append(P("any further {0}", self.text(self.kids(c)[0])))
        return out

    def types(self, n):
        return {self.text(self.part(c, "name") or self.kids(c)[0]): self.plain_name(self.text(self.part(c, "type")).strip("\"'")) for c in self.kids(n) if self.part(c, "type")}

    def docstring(self, body):
        first = next(iter(self.kids(body)), None)
        text = self.kids(first)[0] if first and first.type == "expression_statement" and self.kids(first) else first
        if not text or text.type != "string":
            return None, None
        try:
            value = ast.literal_eval(self.text(text))
        except (ValueError, SyntaxError, MemoryError, RecursionError):
            return None, None
        return (first, " ".join(value.strip().split("\n\n")[0].split())) if isinstance(value, str) else (None, None)

    def remark(self, n):
        """The comment lines directly above a definition."""
        lines, at = [], n.prev_sibling
        row = n.start_point.row
        while at and at.type == "comment" and at.end_point.row == row - 1 and at.start_point.column == n.start_point.column:
            lines.insert(0, self.text(at).lstrip("#!: ").rstrip())
            row, at = at.start_point.row, at.prev_sibling
        text = " ".join(l for l in lines if l)
        return text if text and "Copyright" not in text and "coding" not in text else None

    def step_function_definition(self, n, steps, at=None):
        at = at or n
        name, body, given = self.text(self.part(n, "name")), self.part(n, "body"), self.part(n, "parameters")
        steps.add("Prepare", P("Define how a new {0} is set up", self.owner_name) if name == "__init__" and self.owner_name else P("Define the function {0}", name), at, body)
        full = f"{self.owner_name}.{name}" if self.owner_name else name
        inner = Steps(self.r, full, self.owner)
        first, comment = self.docstring(body)
        params = [p for p in self.params(given) if not (self.owner_name and p in ("self", "cls"))]
        if first:
            self.r.cover(*self.r.span(first))
        # A function inside this one belongs to it, not to the class around it.
        places, self.places, kept = self.places, [], (self.owner, self.owner_name)
        types, self.within = self.types(given), self.within + 1
        self.owner = self.owner_name = None
        self.of_self, before = kept if kept[1] else self.of_self, self.of_self
        self.block(body, inner, skip=first)
        self.places, (self.owner, self.owner_name), self.within = places, kept, self.within - 1
        prefix = "async " if n.children[0].type == "async" else ""
        record = self.r.function(full, at, inner, params, f"{prefix}{full}({', '.join(params)})", comment or self.remark(at), self.owner, body)
        self.separate.update((n.id, body.id))
        self.trace(body, record, types)
        self.of_self = before

    within, of_self = 0, (None, None)  # how many functions around this one; the class its "self" is of

    def step_class_definition(self, n, steps, at=None):
        at = at or n
        name, body = self.text(self.part(n, "name")), self.part(n, "body")
        first, comment = self.docstring(body)
        bases = self.kids(self.part(n, "superclasses")) if self.part(n, "superclasses") else []
        names = [self.plain_name(self.text(b)) for b in bases if b.type in ("identifier", "attribute", "subscript")]
        fields = self.fields_of(body)
        usr = self.r.type(name, at, fields, comment or self.remark(at), [b for b in names if b])
        if first:
            self.r.cover(*self.r.span(first))
        words = [self.say(c) for c in bases]
        steps.add("Prepare", P("Define the class {0}, based on {1}", name, listed(words)) if words else P("Define the class {0}", name), at, body)
        self.separate.add(n.id)
        with steps.inside(), self.inside_class(name, usr, [b for b in names if b]):
            self.block(body, steps, skip=first)

    def fields_of(self, body):
        """What the objects of a class hold: names set in the class itself, or on "self" in its functions."""
        found, kinds = {}, {}

        def field(node, c):
            label, value = self.text(self.part(node, "attribute") or node), self.part(c, "right")
            found.setdefault(label, (label, self.text(self.part(c, "type")), node))
            made = value and value.type == "call" and self.creates(self.part(value, "function"))
            kind = self.plain_name(self.text(self.part(c, "type"))) or (self.text(self.part(value, "function")) if made else None)
            if kind:
                kinds.setdefault(label, kind)

        for c in self.kids(body):
            c = self.kids(c)[0] if c.type == "expression_statement" and self.kids(c) else c
            if c.type == "assignment" and self.part(c, "left").type == "identifier":
                field(self.part(c, "left"), c)
        stack = [body]
        while stack:
            c = stack.pop()
            left = self.part(c, "left") if c.type == "assignment" else None
            for t in ([left] if left and left.type == "attribute" else self.kids(left) if left and left.type == "pattern_list" else []):
                if t.type == "attribute" and self.text(self.part(t, "object")) == "self":
                    field(t, c)
            if c.type != "class_definition":
                stack.extend(reversed(c.named_children))
        self.fields[self.text(self.part(body.parent, "name"))] = kinds
        return sorted(found.values(), key=lambda f: f[2].start_byte)

    def step_decorated_definition(self, n, steps):
        for c in self.kids(n):
            if c.type == "decorator":
                steps.add("Prepare", P("Apply {0} to the definition below", self.say(self.kids(c)[0])), c)
        inner = self.part(n, "definition")
        self.step_function_definition(inner, steps, n) if inner.type == "function_definition" else self.step_class_definition(inner, steps, n)

    # Links
    def type_of(self, n, env):
        text = self.text(n)
        mine = self.owner_name or self.of_self[1]
        if text in ("self", "cls") and mine:
            return mine
        if text.startswith("self.") and mine:
            return self.fields.get(mine, {}).get(text[5:])
        if n.type == "call" and self.creates(self.part(n, "function")):
            return self.text(self.part(n, "function"))
        return super().type_of(n, env) if text not in env else env[text]

    def wanted(self, n, env):
        on, name, args = self.called(n)
        if on is None and self.creates(name):
            return self.text(name), [f"{self.text(name)}.__init__", self.text(name)], len(args)
        shown, names, count = super().wanted(n, env)
        return shown, names, count

    def declares(self, n):
        if n.type == "assignment" and self.part(n, "left").type == "identifier":
            value, kind = self.part(n, "right"), self.part(n, "type")
            if kind:
                yield self.text(self.part(n, "left")), self.text(kind).strip("\"'")
            elif value and value.type == "call" and self.creates(self.part(value, "function")):
                yield self.text(self.part(n, "left")), self.text(self.part(value, "function"))

    def own_fields(self, n):
        if n.type == "attribute" and self.text(self.part(n, "object")) == "self":
            yield self.text(self.part(n, "attribute"))

    # Statements
    def step_expression_statement(self, n, steps):
        self.simple(n, self.kids(n), steps)

    def step_assignment(self, n, steps):
        self.simple(n, [n], steps)

    step_augmented_assignment = step_assignment

    def simple(self, n, values, steps):
        """A statement that is one value, assignment or call. Some parser versions wrap it, some do not."""
        e = values[0]
        if len(values) > 1:
            return steps.add("Action", as_step(listed(self.say(v) for v in values)), n)
        if e.type == "assignment":
            return self.assignment(e, steps)
        if e.type == "augmented_assignment":
            sign = self.text(self.part(e, "operator"))[:-1]
            return steps.add("Action", assign(sign, self.say(self.part(e, "left")), self.side(self.part(e, "right"))), n)
        if e.type == "yield":
            return steps.add("Action", P("Hand out {0}", self.given_out(e)), n)
        if e.type in ("string", "ellipsis"):
            return steps.add("Prepare", P("A note in the code, with no effect" if e.type == "string" else "Do nothing here"), n)
        steps.add("Action", self.done(e), n)

    def assignment(self, e, steps):
        targets = []
        while e.type == "assignment":
            targets.append(e)
            last, e = e, self.part(e, "right")
            if not e:
                return steps.add("Prepare", P("Create {0}, empty for now", self.say(self.part(last, "left"))), last)
        value = self.value(e)
        if self.part(targets[0], "left").type == "pattern_list" and len(self.kids(self.part(targets[0], "left"))) == 1:  # a, = found
            value = P("the only item of {0}", self.side(e))
        own = self.part(targets[0], "left").type in ("attribute", "subscript")
        steps.add("Action" if own else "Prepare", assign("=", listed(self.say(self.part(t, "left")) for t in targets), value), targets[0])

    def step_type_alias_statement(self, n, steps):
        name, value = self.kids(n)[0], self.kids(n)[-1]
        inner = self.kids(name)[0]
        if inner.type == "attribute":  # type(x).y = z only looks like it: the parser takes "type" for the statement
            on = P("the type of {0}", self.say(self.part(inner, "object")))
            return steps.add("Action", P("Set {0} to {1}", member(self.text(self.part(inner, "attribute")), on), self.say(self.kids(value)[0])), n)
        steps.add("Prepare", P("The name {0} stands for {1}", self.text(name), code(self.text(value))), n)

    def step_pass_statement(self, n, steps):
        steps.add("Prepare", P("Do nothing here"), n)

    def step_print_statement(self, n, steps):
        steps.add("Action", P("Print {0}", listed(self.say(c) for c in self.kids(n))), n)

    def step_exec_statement(self, n, steps):
        steps.add("Action", P("Run the code in {0}", self.say(self.kids(n)[0])), n)

    def step_raise_statement(self, n, steps):
        values = self.kids(n)
        steps.add("Exit", self.raises(self.say(values[0]), steps) if values else P("Rethrow the current exception"), n)

    def step_assert_statement(self, n, steps):
        test, *message = self.kids(n)
        steps.add("Guard", sentences(P("Stop with an error unless {0}", self.test(test)), message and P("The error says {0}", self.say(message[0]))), n)

    def step_delete_statement(self, n, steps):
        steps.add("Action", P("Remove {0}", self.say(self.kids(n)[0])), n)

    def step_global_statement(self, n, steps):
        steps.add("Prepare", P("Use the shared {0} from outside this function", listed(self.text(c) for c in self.kids(n))), n)

    step_nonlocal_statement = step_global_statement

    def named(self, c, module=None):
        name = self.text(self.part(c, "name") if c.type == "aliased_import" else c)
        alias = self.text(self.part(c, "alias")) if c.type == "aliased_import" else None
        self.imports[alias or name] = module or name
        if alias and module:
            self.real[alias] = name
        return P("{0} (called {1} here)", name, alias) if alias else name

    def step_import_statement(self, n, steps):
        steps.add("Prepare", P("Use the modules {0}" if len(self.kids(n)) > 1 else "Use the module {0}", listed(self.named(c) for c in self.kids(n))), n)

    def step_import_from_statement(self, n, steps):
        module = self.text(self.part(n, "module_name"))
        names = [self.named(c, module + "." + self.text(c) if not module.strip(".") else module) for c in n.children_by_field_name("name")]
        where = P("the folder this file is in") if module == "." else P("the folder above this one") if module == ".." else None
        if where:
            return steps.add("Prepare", P("Use {0} from {1}", few(names, 12), where) if names else P("Use everything from {0}", where), n)
        steps.add("Prepare", P("Use {0} from the module {1}", few(names, 12), module) if names else P("Use everything from the module {0}", module), n)

    def step_future_import_statement(self, n, steps):
        steps.add("Prepare", P("Use {0} from the module {1}", listed(self.named(c, "__future__") for c in n.children_by_field_name("name")), "__future__"), n)

    def is_start(self, n):
        """if __name__ == "__main__": what runs when the file itself is started."""
        return n.type == "if_statement" and " ".join(self.text(self.part(n, "condition")).replace("'", '"').split()).strip("()") in ('__name__ == "__main__"', '"__main__" == __name__')

    def step_if_statement(self, n, steps):
        label = P("If this file is started directly") if not self.within and self.is_start(n) else P("If {0}", self.test(self.part(n, "condition")))
        body = self.part(n, "consequence")
        steps.add("Check", label, n, body)
        self.body(label, body, steps)
        for c in n.children_by_field_name("alternative"):
            if c.type == "elif_clause":
                label, body = P("Otherwise, if {0}", self.test(self.part(c, "condition"))), self.part(c, "consequence")
                steps.add("Else", label, c, body, test=True)
            else:
                label, body = P("Otherwise"), self.part(c, "body")
                steps.add("Else", label, c, body)
            self.body(label, body, steps)

    def ending(self, n, steps, label):
        """The else part of a loop."""
        for c in self.kids(n):
            if c.type == "else_clause":
                self.else_part(c, steps, label)

    def else_part(self, c, steps, label):
        body = self.part(c, "body")
        steps.add("Check", label, c, body)
        self.body(label, body, steps)

    def step_for_statement(self, n, steps):
        words = "For each {0} in {1}, waiting for each one" if n.children[0].type == "async" else "For each {0} in {1}"
        self.each(n, self.say(self.part(n, "left")), self.part(n, "right"), self.part(n, "body"), steps, words)
        self.ending(n, steps, P("If the loop ran to its end"))

    def step_while_statement(self, n, steps):
        test, body = self.part(n, "condition"), self.part(n, "body")
        label = P("Repeat forever") if self.text(test).strip("() ") in ("True", "1") else P("Repeat while {0}", self.test(test))
        steps.add("Loop", label, n, body)
        self.body(label, body, steps, "loop")
        self.ending(n, steps, P("If the loop ran to its end"))

    def step_with_statement(self, n, steps):
        items = []
        for c in self.kids(self.kids(n)[0]):
            value = self.part(c, "value")
            if value.type == "as_pattern":
                source, name = self.kids(value)
                items.append(set_to(self.text(name), self.say(source)))
            else:
                items.append(self.say(value))
        body = self.part(n, "body")
        waits = n.children[0].type == "async"
        steps.add("Prepare", P("Use the following for the next steps, waiting for it to open and close: {0}" if waits else "Use the following for the next steps, then close it: {0}", listed(items)), n, body)
        self.body(None, body, steps)

    def step_try_statement(self, n, steps):
        self.guarded(n, self.part(n, "body"), steps, handled=self.first(n, "except_clause", "except_group_clause") is not None)
        for c in self.kids(n):
            if c.type in ("except_clause", "except_group_clause"):
                *values, body = self.kids(c)
                name, kinds = None, values[0] if values else None
                if kinds and kinds.type == "as_pattern":
                    kinds, name = self.kids(kinds)
                elif len(values) > 1:
                    name = values[1]
                error = self.either(self.say(k) for k in (self.kids(kinds) if kinds.type == "tuple" and self.kids(kinds) else [kinds])) if kinds else None
                self.caught(c, body, steps, error, self.text(name) if name else None)
            elif c.type == "finally_clause":
                self.finish(c, self.kids(c)[0], steps)
            elif c.type == "else_clause":
                self.else_part(c, steps, P("If there was no error"))

    def pattern(self, n):
        n = self.kids(n)[0] if n.type == "case_pattern" and self.kids(n) else n
        if n.type == "case_pattern":
            return P("anything")
        if n.type in ("integer", "float", "string", "true", "false", "none"):
            return self.say(n)
        if n.type == "union_pattern":
            return self.either(self.pattern(c) for c in self.kids(n))
        if n.type == "dotted_name":
            return self.text(n) if "." in self.text(n) else P("anything (called {0})", self.text(n))
        return P("the pattern {0}", code(self.text(n)))

    def step_match_statement(self, n, steps):
        body = self.part(n, "body")
        cases = [c for c in self.kids(body) if c.type == "case_clause"]
        self.choice(n, listed(self.say(c) for c in n.children_by_field_name("subject")), body, steps)
        with steps.inside():
            for c in cases:
                patterns = [p for p in self.kids(c) if p.type == "case_pattern"]
                guard = self.part(c, "guard")
                if len(patterns) == 1 and self.text(patterns[0]) == "_" and not guard:
                    label = P("If no case matches")
                elif guard:
                    label = P("Case {0}, if {1}", listed(map(self.pattern, patterns)), self.test(self.kids(guard)[0]))
                else:
                    label = P("Case {0}", listed(map(self.pattern, patterns)))
                inner = self.part(c, "consequence")
                steps.add("Case", label, c, inner)
                self.body(label, inner, steps)


def read(reading, root):
    py = Python(reading)
    stack = [root]
    while stack:
        n = stack.pop()
        if n.type == "function_definition":
            py.own_names.add(reading.text(py.part(n, "name")))
        stack.extend(n.named_children)
    steps = Steps(reading, P("the program"))
    first, _ = py.docstring(root)
    if first:
        reading.cover(*reading.span(first))
    py.block(root, steps, skip=first)
    if steps.rows:
        py.trace(root, reading.top(steps, start=any(map(py.is_start, py.kids(root)))), {})
