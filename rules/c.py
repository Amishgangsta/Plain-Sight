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
"""C: from the parser's tree to everyday steps. The lines for the compiler (#include, #define, #if …) are read by
switches.py, so the code on both sides of every build switch is explained, whatever this computer is."""
import re
from analyze_code import Steps
from phrases import P, Act, closed, code, item, listed, member, q, set_to, unary, stays, marked
from rules.common import Common
from rules.switches import Switches

KNOWN = {
    ("printf", 1): "Print {0}", ("puts", 1): "Print {0}", ("putchar", 1): "Print the character {0}", ("malloc", 1): "new memory, as many bytes as {0}",
    ("calloc", 2): "new memory for {0} entries, each as many bytes as {1}, all zero", ("realloc", 2): "the memory {0}, resized to as many bytes as {1}", ("free", 1): "Give back the memory of {0}",
    ("strlen", 1): "the number of characters in {0}", ("strcpy", 2): "Copy the text {1} into {0}", ("strncpy", 3): "Copy at most {2} characters of the text {1} into {0}",
    ("strcat", 2): "Add the text {1} to the end of {0}", ("memcpy", 3): "Copy {2} bytes from {1} to {0}", ("memmove", 3): "Copy {2} bytes from {1} to {0}",
    ("memset", 3): "Fill {2} bytes of {0} with {1}", ("strcmp", 2): "how the texts {0} and {1} compare (0 means equal)", ("memcmp", 3): "how the first {2} bytes of {0} and {1} compare (0 means equal)",
    ("strncmp", 3): "how the first {2} characters of {0} and {1} compare (0 means equal)", ("strchr", 2): "the place of the first {1} in {0}", ("strstr", 2): "the place of the text {1} in {0}",
    ("strdup", 1): "a copy of the text {0}", ("atoi", 1): "the whole number in {0}", ("atof", 1): "{0} as a number", ("exit", 1): "Stop the program with the code {0}", ("abort", 0): "Stop the program at once",
    ("fopen", 2): "the file {0}, opened with the mode {1}", ("fclose", 1): "Close {0}", ("fflush", 1): "Write out everything waiting for {0}", ("abs", 1): "{0} without its sign",
    ("sqrt", 1): "the square root of {0}", ("pow", 2): "{0} to the power of {1}", ("floor", 1): "{0} rounded down", ("ceil", 1): "{0} rounded up", ("getenv", 1): "the system setting {0}",
    ("toupper", 1): "{0} in capitals", ("tolower", 1): "{0} in lower case", ("offsetof", 2): "the position of {1} in {0}", ("fputs", 2): "Write {0} to {1}", ("time", 1): "the current time",
}
COMPARES = {"strcmp": "{0} equals {1}", "strcasecmp": "{0} equals {1}, ignoring capitals", "strncmp": "the first {2} characters of {0} and {1} are equal",
            "memcmp": "the first {2} bytes of {0} and {1} are equal"}

STEPS = ("expression_statement", "do_statement", "if_statement", "for_statement", "while_statement", "return_statement", "compound_statement", "switch_statement", "goto_statement")


class C(Common):
    DEFINITIONS = ("function_definition",)
    CALLS = ("call_expression",)
    BLOCKS = ("compound_statement",)
    NOTHING = ("null",)
    TEXTS = ("concatenated_string",)
    PLAIN = ("identifier", "number_literal", "char_literal", "true", "false", "null", "string_literal")
    COMPOUND = (*Common.COMPOUND, "cast_expression", "comma_expression")
    TRUTH = "{0} is set"
    KNOWN = KNOWN

    def __init__(self, reading):
        super().__init__(reading)
        self.taken = set()  # blocks that belong to a shortcut in front of them

    # ---- Values ----
    plain = Common.plain
    say_number_literal = say_field_identifier = say_statement_identifier = say_type_identifier = say_primitive_type = say_sized_type_specifier = plain
    say_char_literal = say_string_literal = lambda self, n: q(self.text(n)[self.text(n).find(self.text(n)[-1]) + 1 : -1])
    say_type_descriptor = say_struct_specifier = say_union_specifier = say_enum_specifier = say_macro_type_specifier = plain
    say_offsetof_expression = lambda self, n: P("the position of {1} in {0}", self.text(self.part(n, "type")), self.text(self.part(n, "member")))
    say_parenthesized_declarator = plain

    def say_concatenated_string(self, n):
        return self.joined([self.say(c) for c in self.kids(n)])

    def say_field_expression(self, n):
        on = self.part(n, "argument")
        if on.type == "parenthesized_expression" and (inner := self.kids(on)[0]).type == "pointer_expression" and self.text(inner)[0] == "*":
            on = self.part(inner, "argument")  # (*p).x is another way to write p->x
        return member(self.text(self.part(n, "field")), self.side(on))

    def say_subscript_expression(self, n):
        index = self.part(n, "index")
        return item(self.say(index), self.side(self.part(n, "argument")), index.type == "number_literal")

    def say_pointer_expression(self, n):
        value = self.part(n, "argument")
        return P("the address of {0}" if self.text(self.part(n, "operator")) == "&" else "what {0} points to", self.bracketed(value))

    def say_cast_expression(self, n):
        return self.cast(self.side(self.part(n, "value")), " ".join(self.text(self.part(n, "type")).split()))

    def say_sizeof_expression(self, n):
        of = self.part(n, "type", "value")
        return P("the size of {0}", self.text(of).strip("()"))

    say_alignof_expression = lambda self, n: P("the size of {0}", self.text(self.kids(n)[0]))

    def say_comma_expression(self, n):
        parts = self.commas(n)
        return P("{0}, after first working out {1}", self.say(parts[-1]), listed(self.say(c) for c in parts[:-1]))

    def commas(self, n):
        parts = []
        while n.type == "comma_expression":
            parts.append(self.part(n, "left"))
            n = self.part(n, "right")
        return [*parts, n]

    def say_initializer_list(self, n):
        entries = self.kids(n)
        if len(entries) == 1 and self.text(entries[0]) in ("0", "NULL"):
            return P("all zeros")
        return self.group(n, "group" if any(e.type == "initializer_pair" for e in entries) else "list", entries, self.say)

    def say_initializer_pair(self, n):
        where = "".join(self.text(c) for c in n.children_by_field_name("designator"))
        return set_to(where.lstrip("."), self.value(self.part(n, "value")))

    def say_compound_literal_expression(self, n):
        return P("a new {0} using {1}", self.text(self.part(n, "type")), self.say(self.part(n, "value")))

    def say_compound_statement(self, n):  # a GNU block that gives a value
        self.r.apart(n, lambda steps: self.body(None, n, steps))
        return P("the outcome of the steps below")

    def say_gnu_asm_expression(self, n):
        return P("machine instructions: {0}", code(self.text(n)))

    def say_generic_expression(self, n):
        return P("a value chosen by its type: {0}", code(self.text(n)))

    def say_declaration(self, n):
        """A declaration inside a condition: if ((x = f()))."""
        return code(self.text(n))

    def called(self, n):
        f, args = self.part(n, "function"), self.kids(self.part(n, "arguments"))
        while f.type == "parenthesized_expression" and self.kids(f) and self.kids(f)[0].type in ("identifier", "field_expression"):
            f = self.kids(f)[0]
        return (self.part(f, "argument"), self.part(f, "field"), args) if f.type == "field_expression" else (None, f, args)

    def word(self, name):
        return self.text(name) if name.type in ("identifier", "field_identifier") else self.side(name)

    def say_call_expression(self, n):
        return self.call(n)

    def call(self, n, effect=False):
        name, args = self.text(self.part(n, "function")), self.kids(self.part(n, "arguments"))
        if effect and name in ("printf", "fprintf", "sprintf", "snprintf") and name not in self.own_names:
            skip = {"printf": 0, "fprintf": 1, "sprintf": 1, "snprintf": 2}[name]
            if len(args) > skip:
                text, given = self.say(args[skip]), listed(self.values(args[skip + 1 :]))
                text = P("{0} filled in with {1}", text, given) if given else text
                if name == "printf":
                    return Act("print {0}", text)
                to = self.text(args[0])
                return Act("print the error {0}", text) if to == "stderr" else Act("write {0} to {1}", text, self.say(args[0]))
        return super().call(n, effect)

    def compared(self, n):
        """strcmp(a, b) with 0: whether they are equal."""
        while n.type == "parenthesized_expression" and self.kids(n):
            n = self.kids(n)[0]
        if n.type == "call_expression" and self.text(self.part(n, "function")) in COMPARES:
            args = self.kids(self.part(n, "arguments"))
            words = COMPARES[self.text(self.part(n, "function"))]
            return P(words, *map(self.bracketed, args)) if len(args) == words.count("{") else None
        return None

    def say_binary_expression(self, n):
        if self.text(self.part(n, "operator")) in ("==", "!=") and self.text(self.part(n, "right")) == "0" and (text := self.compared(self.part(n, "left"))):
            return text if self.text(self.part(n, "operator")) == "==" else self.no(text)
        a, op = self.part(n, "left"), self.text(self.part(n, "operator"))
        if op in ("-", "+", "&") and a.type == "parenthesized_expression" and self.kids(a) and self.kids(a)[0].type == "identifier":
            kind = self.text(self.kids(a)[0])  # (Size)-1: the parser takes a type it does not know for a value
            if re.fullmatch(r"\w+_t|[A-Z]\w+", kind):
                b = self.side(self.part(n, "right"))
                return self.cast(P("-{0}", b) if op == "-" and str(b).isdigit() else P("the address of {0}", b) if op == "&" else unary(op, b), kind)
        return super().say_binary_expression(n)

    def say_conditional_expression(self, n):
        a, b, c = (self.part(n, x) for x in ("condition", "consequence", "alternative"))
        if a is None or c is None:
            return self.r.unknown(n)
        if b is None:  # a ?: b
            return P("{0} or, if that is zero or nothing, {1}", closed(self.side(a)), self.side(c))
        return self.choose(a, b, c)

    def side(self, n):
        text = super().side(n)
        return P("({0})", text) if getattr(text, "key", "") == "{0} or, if that is zero or nothing, {1}" else text

    def no(self, text):
        return unary("not", text)

    def say_unary_expression(self, n):
        if self.text(self.part(n, "operator")) == "!" and (text := self.compared(self.part(n, "argument"))):
            return text
        return super().say_unary_expression(n)

    def test(self, n, within=False):
        text = self.compared(n)
        return self.no(text) if text else super().test(n, within)

    # ---- Names and types ----
    def named(self, d):
        """What a declarator introduces: (name node, stars, list sizes, parameters of a function, or None)."""
        stars, sizes, given = 0, [], None
        while d is not None and d.type not in ("identifier", "field_identifier", "type_identifier", "primitive_type"):
            if d.type in ("pointer_declarator", "abstract_pointer_declarator"):
                stars += given is None  # in int *(*f)(void) the second star says that f is a pointer to a function
            elif d.type in ("array_declarator", "abstract_array_declarator"):
                sizes.append(self.part(d, "size"))
            elif d.type in ("function_declarator", "abstract_function_declarator"):
                given = self.part(d, "parameters")
            d = self.part(d, "declarator") or next((c for c in self.kids(d) if "declarator" in c.type or "identifier" in c.type), None)
        return d, stars, sizes, given

    def direct(self, d):
        """Whether a declarator is a function itself, not a pointer to one."""
        while d is not None and d.type != "function_declarator":
            d = self.part(d, "declarator") if d.type in ("pointer_declarator", "attributed_declarator") else None
        return d if d is not None and self.part(d, "declarator") is not None and self.part(d, "declarator").type in ("identifier", "type_identifier", "field_identifier", "parenthesized_declarator") \
            and not re.match(r"\(\s*\*", self.text(self.part(d, "declarator"))) else None

    def kind_of(self, n, d=None):
        """The type in a declaration, as it is written."""
        kind = self.part(n, "type")
        marks = [self.text(c) for c in n.children if c.type == "type_qualifier" and (kind is None or c.start_byte < kind.start_byte)]
        text = self.text(kind)
        if kind is not None and self.part(kind, "body"):
            name = self.part(kind, "name")
            text = self.text(name) if name else {"struct_specifier": "structure", "union_specifier": "union", "enum_specifier": "choice"}.get(kind.type, "")
        stars = self.named(d)[1] if d is not None else 0
        return " ".join([*marks, " ".join(text.split())]) + (" " + "*" * stars if stars else "")

    def with_type(self, n, d):
        """The name a declarator introduces and the words for its type."""
        at, _, sizes, given = self.named(d)
        kind = self.kind_of(n, d)
        if given is not None:
            values = listed(self.params(given))
            if kind == "void":
                kind = P("a function given {0}", values) if values else P("a function")
            else:
                kind = P("a function given {0} that gives {1}", values, kind) if values else P("a function that gives {0}", kind)
        if sizes:
            size = [self.say(s) for s in sizes if s is not None]
            kind = P("a list of {0} {1}", P("{0} times {1}", *size[:2]) if len(size) > 1 else size[0], kind) if size else P("a list of {0}", kind)
        return self.text(at), kind

    def params(self, n):
        out = []
        for c in self.kids(n) if n else []:
            if c.type == "variadic_parameter":
                out.append(P("any further values"))
            elif c.type == "identifier":
                out.append(self.text(c))
            elif c.type == "parameter_declaration":
                at = self.named(self.part(c, "declarator"))[0] if self.part(c, "declarator") else None
                if at is not None:
                    out.append(self.text(at))
                elif self.text(c) != "void":
                    out.append(" ".join(self.text(c).split()))
        return out

    # ---- Definitions ----
    def step_function_definition(self, n, steps):
        d = self.part(n, "declarator")
        direct, body = self.direct(d), self.part(n, "body")
        at, _, _, given = self.named(direct if direct is not None else d)
        name = self.text(at) if at is not None else "function"
        steps.add("Prepare", P("Define the function {0}", name), n, body)
        fixed = any(self.text(c) == "static" for c in n.children)
        usr = f"c:{self.r.module.split(':', 1)[1].split('/')[-1]}.c@F@{name}" if fixed else f"c:@F@{name}"
        self.r.names[usr] = count = self.r.names.get(usr, 0) + 1
        sign = " ".join(self.r.data[n.start_byte : body.start_byte].decode("utf-8", "replace").split())
        record = self.make(n, name, self.params(given), body, sign, name == "main", None, usr=usr + (f"#{count}" if count > 1 else ""))
        if fixed:
            record["local"] = True

    def step_type_definition(self, n, steps):
        kind = self.part(n, "type")
        names = [self.with_type(n, d) for d in n.children_by_field_name("declarator")]
        if kind is not None and kind.type in ("struct_specifier", "union_specifier", "enum_specifier") and self.part(kind, "body"):
            return self.kind(kind, steps, n, names[0][0] if names else None)
        for name, words in names:
            steps.add("Prepare", P("The name {0} stands for {1}", name, words), n)

    def kind(self, n, steps, whole=None, called=None):
        """A struct, union or enum with its parts."""
        whole, body = whole if whole is not None else n, self.part(n, "body")
        name = called or self.text(self.part(n, "name"))
        what = {"struct_specifier": "structure", "union_specifier": "union", "enum_specifier": "enum"}[n.type]
        named = {"structure": "Define the structure {0}", "union": "Define {0}, which holds one of these at a time", "enum": "Define the set of choices {0}"}
        bare = {"structure": "Define a structure", "union": "Define something that holds one of these at a time", "enum": "Define a set of choices"}
        steps.add("Prepare", P(named[what], name) if name else P(bare[what]), whole, body)
        self.r.cover(self.r.span(body)[1], self.r.span(whole)[1])
        parts = self.kids(body)
        if what == "enum":
            entries = [c for c in parts if c.type == "enumerator"]
            if name:
                self.r.type(name, whole, [(self.text(self.part(c, "name")), name, c) for c in entries], self.remark(whole))
            if len(entries) > 1 and (self.lines(body) <= 2 or len(entries) > 12) and not any(self.part(c, "value") for c in entries):
                with steps.inside():
                    steps.add("Prepare", P("The choices are {0}", listed(self.text(self.part(c, "name")) for c in entries)), body)
                return
            with steps.inside():
                for c in parts:
                    value = self.part(c, "value")
                    if c.type != "enumerator":
                        self.step(c, steps)
                        continue
                    steps.add("Prepare", P("The choice {0}, stored as {1}", self.text(self.part(c, "name")), self.say(value)) if value else P("The choice {0}", self.text(self.part(c, "name"))), c)
            return
        fields = [(*self.with_type(c, d), c) for c in parts if c.type == "field_declaration" for d in c.children_by_field_name("declarator")]
        if name:
            self.r.type(name, whole, [(f, str(t), c) for f, t, c in fields], self.remark(whole))
        with steps.inside():
            for c in parts:
                self.field(c, steps) if c.type == "field_declaration" else self.step(c, steps)

    def step_struct_specifier(self, n, steps):
        if self.part(n, "body"):
            return self.kind(n, steps)
        steps.add("Prepare", P("There is something called {0}, described elsewhere", self.text(self.part(n, "name"))), n)

    step_union_specifier = step_enum_specifier = step_struct_specifier

    def field(self, n, steps):
        kind, names = self.part(n, "type"), n.children_by_field_name("declarator")
        if kind is not None and self.part(kind, "body"):
            words = [self.with_type(n, d)[0] for d in names]
            self.kind(kind, steps, n)
            if words:
                with steps.inside():
                    steps.add("Prepare", P("It is kept under the name {0}", listed(words)), (self.r.span(n)[1],) * 2)
            return
        bits = self.first(n, "bitfield_clause")
        for d in names:
            name, words = self.with_type(n, d)
            text = P("Each object has {0} ({1})", name, words)
            steps.add("Prepare", P("{0}, stored in {1} bits", text, self.say(self.kids(bits)[0])) if bits else text, n)
        if not names:
            steps.add("Prepare", P("Each object has {0}", self.text(kind)), n)

    # ---- Statements ----
    def fixed(self, n, d, text):
        """What const and volatile say about a variable that gets its value here."""
        marks, pointers, lists = {self.text(c) for c in n.children if c.type == "type_qualifier"}, [], False
        while d is not None and d.type in ("pointer_declarator", "array_declarator", "parenthesized_declarator"):
            if d.type == "pointer_declarator":
                pointers.append({self.text(c) for c in d.children if c.type == "type_qualifier"})
            lists |= d.type == "array_declarator"
            d = self.part(d, "declarator") or next((c for c in self.kids(d) if c.type.endswith("declarator")), None)
        if d is not None and d.type == "function_declarator":  # they are about what the function gives back
            return text
        if pointers:  # the words after the last * are about the variable itself, all others about what it leads to
            inner, some = marks.union(*pointers[:-1]), len(pointers) > 1 or lists
            if "const" in inner:
                text = P("{0} (some of the values it leads to are only read)" if some else "{0} (the values it leads to are only read)", text)
            if "volatile" in inner:
                text = P("{0} (something else may change some of the values it leads to at any time)" if some else "{0} (something else may change the values it leads to at any time)", text)
            marks = pointers[-1] | marks & {"constexpr"}
        if marks & {"const", "constexpr"}:
            text = stays(text)
        return P("{0} (something else may change it at any time)", text) if "volatile" in marks else text

    def step_declaration(self, n, steps):
        kind, names = self.part(n, "type"), n.children_by_field_name("declarator")
        marks = [self.text(c) for c in n.children if c.type == "storage_class_specifier"]
        if kind is not None and kind.type in ("struct_specifier", "union_specifier", "enum_specifier") and self.part(kind, "body"):
            self.kind(kind, steps, n)
        for d in names:
            if d.type == "init_declarator":
                name, words = self.with_type(n, self.part(d, "declarator"))
                value = self.value(self.part(d, "value"))
                text = self.fixed(n, self.part(d, "declarator"), P("Set {0} to {1}", name, value))
                text = marked(text, ["file"]) if "static" in marks and steps.name == "the program" else text
                steps.add("Prepare", P("Once only, and kept between calls: {0}", text) if "static" in marks and steps.name != "the program" else text, n if len(names) == 1 else d)
            elif (f := self.direct(d)) is not None:
                at, _, _, given = self.named(f)
                sign = f"{self.text(at)}({', '.join(self.params(given))})"
                gives = self.kind_of(n, d)
                steps.add("Prepare", P("There is a function {0}", sign) if gives == "void" else P("There is a function {0}, giving {1}", sign, gives), n)
            else:
                name, words = self.with_type(n, d)
                text = marked(P("Declare {0} as {1}", name, words), ["file"] if "static" in marks and steps.name == "the program" else [])
                text = P("Once only, and kept between calls: {0}", text) if "static" in marks and steps.name != "the program" else text
                steps.add("Prepare", P("Use {0} ({1}), which is kept in another file", name, words) if "extern" in marks else text, n if len(names) == 1 else d)
        if not names:
            self.r.cover(*self.r.span(n))
        elif len(names) > 1:
            self.r.cover(*[self.r.span(n)[0]] * 2)

    def step_linkage_specification(self, n, steps):
        body = self.part(n, "body")
        steps.add("Prepare", P("Let programs written in C use the following"), n, body)
        if body.type == "declaration_list":
            self.block_of(body, steps)
        else:
            self.step(body, steps)

    step_declaration_list = lambda self, n, steps: self.block_of(n, steps)
    step_attribute_specifier = lambda self, n, steps: steps.add("Prepare", P("An instruction for the compiler: {0}", code(self.text(n))), n)

    def step_attributed_statement(self, n, steps):
        self.step(self.kids(n)[-1], steps)

    def step_compound_statement(self, n, steps):
        if n.id not in self.taken:
            self.block(n, steps)

    def step_expression_statement(self, n, steps):
        kids = self.kids(n)
        if not kids:
            return self.r.cover(*self.r.span(n))
        e = kids[0]
        end, after = n.children[-1], n.next_named_sibling
        if end.is_missing and e.type == "call_expression" and after is not None and after.type == "compound_statement":
            # list_for_each(a, b) { … }: a shortcut that works like a loop or another block.
            self.r.fine.add(end.start_byte)
            self.taken.add(after.id)
            name, given = self.text(self.part(e, "function")), listed(self.values(self.kids(self.part(e, "arguments"))))
            label = P("For each round of the shortcut {0} with {1}" if re.search("for|each|loop", name, re.I) else "Within the shortcut {0} with {1}", name, given)
            steps.add("Loop" if label.key.startswith("For") else "Prepare", label, (self.r.span(n)[0], self.r.span(after)[1]), after)
            return self.body(label, after, steps, "loop")
        if e.type == "comma_expression":
            for part in self.commas(e):
                steps.add("Action", self.done(part), part)
            return self.r.cover(*self.r.span(n))
        if e.type == "call_expression" and self.text(self.part(e, "function")) == "assert" and len(self.kids(self.part(e, "arguments"))) == 1:
            return steps.add("Guard", P("Stop with an error unless {0}", self.test(self.kids(self.part(e, "arguments"))[0])), n)
        if e.type == "cast_expression" and self.text(self.part(e, "type")) == "void":
            inner = self.part(e, "value")
            return steps.add("Action", self.done(inner) if inner.type == "call_expression" else P("Leave {0} unused on purpose", self.say(inner)), n)
        if e.type == "identifier":  # a shortcut from #define standing alone
            return steps.add("Action", P("Use the shortcut {0}", self.text(e)), n)
        steps.add("Action", self.done(e), n)

    def done(self, e):
        if e.type == "conditional_expression" and self.part(e, "consequence") is None and self.part(e, "alternative") is not None:  # a ?: b
            return P("If {0}: {1}", self.no(self.test(self.part(e, "condition"))), self.done(self.part(e, "alternative")))
        if e.type == "conditional_expression":
            return P("If {0}: {1}. Otherwise: {2}", self.test(self.part(e, "condition")), self.done(self.part(e, "consequence")), self.done(self.part(e, "alternative")))
        if e.type == "binary_expression" and self.text(self.part(e, "operator")) == "&&":
            return P("If {0}: {1}", self.test(self.part(e, "left")), self.done(self.part(e, "right")))
        if e.type == "gnu_asm_expression":
            return P("Run machine instructions: {0}", code(self.text(e)))
        return super().done(e)

    def step_for_statement(self, n, steps):
        first, test, after = self.part(n, "initializer"), self.part(n, "condition"), self.part(n, "update")
        start = []
        if first is not None and first.type == "declaration":
            for d in first.children_by_field_name("declarator"):
                start.append(set_to(self.with_type(first, self.part(d, "declarator"))[0], self.value(self.part(d, "value"))) if d.type == "init_declarator" else self.with_type(first, d)[0])
        else:
            for e in self.commas(first) if first is not None else []:
                start.append(set_to(self.say(self.part(e, "left")), self.assigned(e)) if e.type == "assignment_expression" else self.say(e))
        self.loop(n, start, test, self.after_round(self.commas(after)) if after is not None else [], self.part(n, "body"), steps)

    def step_goto_statement(self, n, steps):
        steps.add("Exit", P("Continue at the part called {0}", self.text(self.part(n, "label") or self.kids(n)[0])), n)

    def step_labeled_statement(self, n, steps):
        steps.add("Prepare", P("The part below is called {0}", self.text(self.part(n, "label"))), n, self.part(n, "label"))
        self.r.cover(*[self.r.span(n)[0]] * 2)
        for c in self.kids(n):
            if c != self.part(n, "label"):
                self.block(c, steps)

    def step_switch_statement(self, n, steps):
        body = self.part(n, "body")
        self.choice(n, self.say(self.part(n, "condition")), body, steps)
        with steps.inside():
            self.cases(body, steps)

    def cases(self, body, steps):
        waiting, inner = [], self.kids(body)
        for i, c in enumerate(inner):
            if c.type != "case_statement":
                self.step(c, steps)  # a label or a declaration between the cases
                continue
            value = self.part(c, "value")
            statements = [k for k in self.kids(c) if k != value]
            waiting.append(self.say(value) if value is not None else None)
            if not statements and i + 1 < len(inner):
                self.r.cover(*self.r.span(c))
                continue
            names = [w for w in waiting if w is not None]
            label = P("If no case matches") if not names else P("Case {0}, or if no case matches", self.either(names)) if None in waiting else P("Case {0}", self.either(names))
            self.case(c, label, statements, steps, goes_on=i + 1 < len(inner))
            waiting = []

    def step_case_statement(self, n, steps):
        """A case that does not stand directly in its switch."""
        value = self.part(n, "value")
        statements = [k for k in self.kids(n) if k != value]
        self.case(n, P("Case {0}", self.say(value)) if value is not None else P("If no case matches"), statements, steps)

    step_seh_try_statement = lambda self, n, steps: self.guarded(n, self.part(n, "body"), steps)

    # ---- Links ----
    def wanted(self, n, env):
        on, name, args = self.called(n)
        return self.text(name), [] if on is not None or name.type != "identifier" else [self.text(name)], len(args)

    # ---- The lines for the compiler ----
    def describe(self, word, rest, line=0, last=0, start=0, end=0):
        if word == "include" or word == "include_next" or word == "import":
            return P("Use what {0} offers", rest.strip("<>\""))
        if word == "endif":
            return None
        if word == "define":
            return self.shortcut(rest, line, last, start, end)
        if word == "undef":
            return P("Forget the shortcut {0}", rest)
        if word == "pragma" and rest == "once":
            return P("Take this file in only once")
        if word in ("error", "warning"):
            return P("Stop building with the message {0}" if word == "error" else "Warn while building: {0}", q(rest.strip('"')))
        return P("An instruction for the compiler: {0}", code(f"{word} {rest}".strip()))

    def shortcut(self, rest, line, last, start, end):
        """#define: a fixed value, a name for something, or steps with a name."""
        found = re.match(r"(\w+)(\(([^)]*)\))?\s*(.*)", rest, re.S)
        if not found:
            return P("An instruction for the compiler: {0}", code("define " + rest))
        name, given, body = found[1], found[2], found[4].strip()
        if not body:
            return P("The shortcut {0} stands for nothing", name + given) if given else P("Switch on the build setting {0}", name)
        name += re.sub(r"\s*,\s*", ", ", given or "")
        if re.fullmatch(r"\(?[-+]?\d[\w.]*\)?|\"[^\"]*\"|'[^']*'", body):
            return P("The fixed value {0} is {1}", name, q(body[1:-1]) if body[0] in "\"'" else body.strip("()"))
        # The rest is read as code of its own: the lines joined, comments hidden, an end added where one is missing.
        head = re.match(rb"[ \t]*#[ \t]*define(?:[ \t]|\\\n)+\w+(?:\((?:[^)]|\\\n)*\))?", self.r.data[start:end])
        part = self.r.data[start:end]
        before = b"\n" * (line - 1 + part.count(b"\n", 0, head.end()))
        text = re.sub(rb"""("(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*')|/\*.*?(?:\*/|\Z)|(?<!:)//[^\n]*""", lambda m: m[1] or re.sub(rb"[^\n]", b" ", m[0]), part[head.end() :], flags=re.S).replace(b"\\\n", b" \n").rstrip()
        with self.r.instead(before + text + (b";" if text[-1:] not in (b";", b"}") else b"")) as data:
            root = self.r.switches.parser.parse(data).root_node
            words = None if root.has_error else self.meaning(name, self.kids(root), line, last)
            return words or P("The shortcut {0} stands for {1}", name, code(body))

    def meaning(self, name, kids, line, last):
        """The words for what a shortcut stands for, or nothing when they would not be clear."""
        if len(kids) == 1 and kids[0].type == "expression_statement" and self.kids(kids[0]):
            inner = self.kids(kids[0])[0]
            while inner.type == "parenthesized_expression":
                inner = self.kids(inner)[0]
            self.r.later, kept = [], self.r.later
            words = self.done(inner) if inner.type in ("assignment_expression", "update_expression") else self.value(inner)
            simple, self.r.later = not self.r.later, kept
            return P("The shortcut {0} stands for {1}", name, words) if simple else None
        if not kids or any(c.type not in STEPS for c in kids):
            return None
        steps = Steps(self.r, P("the program"))
        steps.add("Prepare", P("The shortcut {0} stands for the steps below", name), (line, last))
        with steps.inside():
            for c in kids:
                if c.type == "do_statement" and self.text(self.part(c, "condition")).strip("() ") == "0":  # the usual wrapping, runs once
                    self.block(self.part(c, "body"), steps)
                else:
                    self.step(c, steps)
        return steps.rows


def prepare(reading, grammar):
    reading.switches = Switches(reading, loose=True)
    return reading.switches.prepare(grammar)


def read(reading, root):
    c = C(reading)
    stack = [root]
    while stack:
        n = stack.pop()
        if n.type == "function_declarator":
            c.own_names.add(reading.text(c.named(n)[0]))
        elif n.type not in ("compound_statement",):
            stack.extend(n.named_children)
    steps = Steps(reading, P("the program"))
    c.block_of_file(root, steps, runs=False)
    reading.switches.explain(c, c.describe)
