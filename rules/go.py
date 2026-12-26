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
"""Go: from the parser's tree to everyday steps."""
import re
from analyze_code import Steps
from phrases import P, Act, Phrase, THIS, as_step, assign, binary, capital, closed, inside, item, listed, member, new, q, sentences, set_to, unary, whether
from rules.common import Common, lower

# Calls everyone meets, by package. {0} is the first value. A capital marks something done.
KNOWN = {
    ("strings.Contains", 2): "{0} contains {1}", ("strings.HasPrefix", 2): "{0} starts with {1}", ("strings.HasSuffix", 2): "{0} ends with {1}",
    ("strings.ToLower", 1): "{0} in lower case", ("strings.ToUpper", 1): "{0} in capitals", ("strings.TrimSpace", 1): "{0} without spaces at the ends",
    ("strings.Split", 2): "{0} split at each {1}", ("strings.Fields", 1): "{0} split into words", ("strings.Join", 2): "the items of {0} joined with {1}",
    ("strings.ReplaceAll", 2 + 1): "{0} with {1} replaced by {2}", ("strings.Index", 2): "the position of {1} in {0}", ("strings.IndexByte", 2): "the position of {1} in {0}", ("strings.IndexRune", 2): "the position of {1} in {0}", ("strings.EqualFold", 2): "{0} equals {1}, ignoring capitals",
    ("strings.Repeat", 2): "{0} repeated {1} times", ("strings.TrimPrefix", 2): "{0} without {1} at the start", ("strings.TrimSuffix", 2): "{0} without {1} at the end",
    ("strings.Trim", 2): "{0} with any of the characters in {1} removed from both ends", ("strings.TrimLeft", 2): "{0} with any of the characters in {1} removed from the start",
    ("strings.TrimRight", 2): "{0} with any of the characters in {1} removed from the end",
    ("strconv.Atoi", 1): "the whole number in {0}", ("strconv.Itoa", 1): "{0} as text", ("strconv.ParseFloat", 2): "{0} as a number",
    ("strconv.ParseBool", 1): "the true or false value in {0}", ("strconv.Quote", 1): "{0} in quotation marks",
    ("os.Exit", 1): "Stop the program with the code {0}", ("os.ReadFile", 1): "all text in the file {0}", ("os.Getenv", 1): "the system setting {0}",
    ("os.Open", 1): "the file {0}, opened for reading", ("os.Create", 1): "the file {0}, created empty for writing", ("os.Remove", 1): "Delete {0} from the disk",
    ("os.RemoveAll", 1): "Delete {0} from the disk, with everything inside it", ("os.MkdirAll", 2): "Make the folder {0} and any folders above it, with the permissions {1}",
    ("os.Mkdir", 2): "Make the folder {0}, with the permissions {1}", ("os.WriteFile", 3): "Write {1} to the file {0}, with the permissions {2}",
    ("time.Now", 0): "the current date and time", ("time.Sleep", 1): "Wait for {0}", ("time.Since", 1): "the time passed since {0}", ("time.Duration", 1): "{0} converted to a span of time",
    ("sort.Strings", 1): "Sort {0}", ("sort.Ints", 1): "Sort {0}", ("slices.Sort", 1): "Sort {0}", ("sort.Slice", 2): "Sort {0}, using {1} to compare",
    ("slices.Contains", 2): "{0} contains {1}",
    ("errors.Is", 2): "{0} is {1}, or has {1} kept inside it", ("errors.As", 2): "an error inside {0} fits {1} and is stored there", ("errors.Unwrap", 1): "the error kept inside {0}",
    ("json.Marshal", 1): "{0} written out as JSON text", ("json.Unmarshal", 2): "Read the JSON text {0} into {1}",
    ("math.Max", 2): "the largest of {0} and {1}", ("math.Min", 2): "the smallest of {0} and {1}", ("math.Abs", 1): "{0} without its sign",
    ("math.Sqrt", 1): "the square root of {0}", ("math.Pow", 2): "{0} to the power of {1}", ("math.Floor", 1): "{0} rounded down", ("math.Ceil", 1): "{0} rounded up",
    ("math.Round", 1): "{0} rounded to a whole number",
    ("http.Get", 1): "what the address {0} answers", ("http.HandleFunc", 2): "When a web request for {0} arrives, run {1}",
    ("http.ListenAndServe", 2): "Answer web requests on {0} using {1}", ("http.Error", 3): "Answer {0} with the error {1} and the code {2}",
}
KNOWN_ON = {
    ("Lock", 0): "Lock {0}, waiting until it is free", ("Unlock", 0): "Unlock {0}", ("RLock", 0): "Lock {0} for reading, waiting until it is free",
    ("RUnlock", 0): "Stop reading under the lock {0}", ("Close", 0): "Close {0}", ("Error", 0): "the message of {0}", ("String", 0): "{0} as text",
}
WAITING = {("Add", 1): "Add {1} to the number of tasks {0} waits for", ("Done", 0): "Tell {0} that one task is finished", ("Wait", 0): "Wait until every task of {0} is finished"}
STANDARD = set("bufio bytes cmp context crypto csv database debug embed encoding errors exec filepath flag fmt fs hex html http io ioutil json log maps math net os path rand reflect regexp runtime signal slices slog sort sql strconv strings sync template testing time unicode url utf8 utf16 xml".split())
BASIC = set("bool byte rune string int int8 int16 int32 int64 uint uint8 uint16 uint32 uint64 uintptr float32 float64 complex64 complex128 error any".split())
NUMBERS = BASIC - {"bool", "string", "error", "any"}
ERROR = re.compile(r"(?:err|e?[a-z]\w*Err)\d?|err[A-Z_]\w*")  # the names Go programs give to an error
BUILTIN = set("append len cap make new delete copy close panic recover min max clear print println".split())
PRINTING = {"fmt.Print": 0, "fmt.Println": 0, "fmt.Printf": 0, "log.Print": 0, "log.Println": 0, "log.Printf": 0, "log.Fatal": 0, "log.Fatalln": 0, "log.Fatalf": 0,
            "fmt.Fprint": 1, "fmt.Fprintln": 1, "fmt.Fprintf": 1, "fmt.Sprintf": 0, "fmt.Errorf": 0, "errors.New": 0, "fmt.Sprint": 0}
SHIFTS = {"+": lambda a, b: a + b, "-": lambda a, b: a - b, "*": lambda a, b: a * b, "|": lambda a, b: a | b,
          "<<": lambda a, b: a << b if 0 <= b < 64 else None}


class Go(Common):
    DEFINITIONS = ("function_declaration", "method_declaration")
    CALLS = ("call_expression",)
    BLOCKS = ("block", "statement_list")
    NOTHING = ("nil",)
    TEXTS = ("interpreted_string_literal", "raw_string_literal")
    PLAIN = ("identifier", "int_literal", "float_literal", "rune_literal", "true", "false", "nil", "selector_expression")
    COMPOUND = ("binary_expression",)
    SELF = ()
    KNOWN, KNOWN_ON = KNOWN, KNOWN_ON

    def __init__(self, reading):
        super().__init__(reading)
        self.receiver = None  # the name the method gives to the object it belongs to
        self.iota = None
        self.types = {}  # type name -> usr
        self.type_names = set()  # every name the file declares as a type, also inside functions and in [ … ]
        self.package = ""
        self.sorts, self.global_sorts = {}, {}  # name -> "map", "list", … where the source makes that certain
        self.results = []  # the named results of the functions around
        self.methods, self.stored = set(), set()  # names of methods and of struct fields

    def kids(self, n):
        out = super().kids(n)
        if n.type == "block":
            return [s for c in out for s in (super(Go, self).kids(c) if c.type == "statement_list" else [c])]
        return out

    def broken(self, n):
        """Whether the parser could not read something here. The steps of a block are looked at one by one, so they do not count."""
        stack = [n]
        while stack:
            at = stack.pop()
            if at.is_error or at.is_missing:
                return True
            stack.extend(c for c in at.children if c.has_error and c.type != "block" or c.is_missing)
        return False

    def say(self, n):
        if n.has_error and self.broken(n):
            return self.r.unknown(n)
        return super().say(n)

    def call(self, n, effect=False):
        if n.has_error and self.broken(n):
            return self.r.unknown(n)
        return self.calls(n, effect)

    def step(self, n, steps):
        # A statement with a part that could not be read, outside its blocks, says nothing about the rest either.
        if not n.is_error and n.has_error and n.type not in (*self.BLOCKS, *self.DEFINITIONS, "labeled_statement", "type_declaration"):
            headers = [c for c in n.children if c.type not in ("block", "expression_case", "type_case", "communication_case", "default_case", "if_statement")]
            if any(c.is_error or c.is_missing or c.has_error and self.broken(c) for c in headers):
                return steps.unknown(n)
        super().step(n, steps)

    def block(self, n, steps, skip=None):
        """Code on the same line as a piece that could not be read may be the rest of that piece."""
        if n.is_error:
            return self.salvage(n, steps)
        if n.type not in self.BLOCKS:
            return self.step(n, steps)
        kids = self.kids(n)
        bad = {line for c in n.children if c.is_error for line in (c.start_point.row, c.end_point.row)}
        for c in kids:
            if c != skip:
                steps.unknown(c) if not c.is_error and bad & {c.start_point.row, c.end_point.row} else self.step(c, steps)

    def items(self, n):
        """The values of a list such as a, b := …"""
        return [] if n is None else self.kids(n) if n.type == "expression_list" else [n]

    # ---- Values ----
    plain = Common.plain
    say_int_literal = say_float_literal = say_imaginary_literal = say_field_identifier = say_package_identifier = say_type_identifier = say_label_name = plain
    say_qualified_type = say_generic_type = plain
    say_nil = lambda self, n: P("nothing (nil)")
    say_blank_identifier = lambda self, n: P("a part that is not kept")
    say_rune_literal = say_interpreted_string_literal = say_raw_string_literal = Common.raw_text

    def whole(self, n):
        """A value with words after it that are about all of it: brackets show where it ends."""
        text = self.side(n)
        return P("({0})", text) if isinstance(text, Phrase) and text.key not in ("({0})", "{0}’s {1}", "{1} of {0}", "this object’s {0}", "this object") else text

    def say_identifier(self, n):
        text = self.text(n)
        return P("a part that is not kept") if text == "_" else THIS if text == self.receiver else text

    def say_iota(self, n):
        return str(self.iota) if self.iota is not None else self.r.unknown(n)

    def say_expression_list(self, n):
        return listed(self.value(c) for c in self.kids(n))

    def value(self, n):
        text = super().value(n)
        return P("whether {0}", text) if getattr(text, "key", "") in ("there is an error ({0})", "there is no error ({0})", "{0} is {1}, or has {1} kept inside it") else text

    def is_package(self, n):
        return n is not None and n.type == "identifier" and self.text(n) in self.imports

    def say_selector_expression(self, n):
        on, name = self.part(n, "operand"), self.text(self.part(n, "field"))
        if self.is_package(on):
            return self.text(n)
        # A method that is not called here is handed on as a value.
        if name in self.methods and not (n.parent.type == "call_expression" and self.part(n.parent, "function") == n):
            return P("the function {0}", self.text(n))
        return member(name, self.side(on))

    def say_index_expression(self, n):
        index = self.part(n, "index")
        return item(self.say(index), self.side(self.part(n, "operand")), index.type == "int_literal" and self.sort_of(self.part(n, "operand")) in ("list", "text"))

    def say_slice_expression(self, n):
        of = self.side(self.part(n, "operand"))
        a, b, c = (self.part(n, k) for k in ("start", "end", "capacity"))
        if a and b:
            text = P("the part of {0} from position {1} to just before {2}", of, self.bracketed(a), self.bracketed(b))
        elif a:
            text = P("the part of {0} from position {1} on", of, self.bracketed(a))
        else:
            text = P("the part of {0} before position {1}", of, self.bracketed(b)) if b else P("all of {0}", of)
        return P("{0}, with room only up to position {1}", text, self.bracketed(c)) if c else text

    def say_type_assertion_expression(self, n):
        return P("{0}, stopping the program if that fails", self.asserted(n))

    def asserted(self, n):
        return P("{0} treated as {1}", self.whole(self.part(n, "operand")), self.kind_of(self.part(n, "type")))

    def say_type_conversion_expression(self, n):
        to = self.part(n, "type")
        if to.type == "generic_type":
            found = self.not_a_conversion(to, self.part(n, "operand"))
            if found is not None:
                return found
        return self.cast(self.whole(self.part(n, "operand")), self.kind_of(self.part(n, "type")))

    def not_a_conversion(self, to, operand):
        """name[i](x) reads like a conversion to a generic type: what to say when it is not certainly one."""
        base, given = self.text(self.part(to, "type")), [self.text(c) for c in self.kids(self.kids(to)[-1])]
        of, _, field = base.rpartition(".")
        first = of.partition(".")[0]
        kept = self.is_variable(first) or first == self.receiver if of else self.is_variable(base)
        if len(given) == 1 and (kept or self.is_variable(given[0])):
            if not of:
                entry = item(given[0], base)
            else:
                path = THIS if first == self.receiver else first
                for name in [*of.split(".")[1:], field]:
                    path = member(name, path)
                entry = item(given[0], path)
            return P("the result of calling {0} with {1}", entry, listed([self.value(operand)]))
        if not of and base in self.type_names:
            return None
        if not of and base in self.own_names:
            return P("the result of calling {0} with {1}", base, listed([self.value(operand)]))
        # A name from somewhere else: a type, or something kept there that is called.
        return P("the result of applying {0} to {1}", self.text(to), self.value(operand))

    def say_type_instantiation_expression(self, n):
        return self.text(n)

    def say_unary_expression(self, n):
        op, value = self.text(self.part(n, "operator")), self.part(n, "operand")
        if op == "!":
            return unary("not", self.test(value))
        if op == "&":
            return P("the address of {0}", self.bracketed(value))
        if op == "*":
            return P("what {0} points to", self.bracketed(value))
        if op == "<-":
            return P("the next value received from {0}", self.whole(value))
        if op == "^":  # the words stand after the value, so brackets show what they are about
            return unary("~", self.whole(value))
        return unary(op, self.side(value))

    def say_binary_expression(self, n):
        a, b, op = self.part(n, "left"), self.part(n, "right"), self.text(self.part(n, "operator"))
        if op in ("==", "!=") and "nil" in (a.type, b.type):
            other = a if b.type == "nil" else b
            if other.type == "identifier" and ERROR.fullmatch(self.text(other)):
                return P("there is an error ({0})" if op == "!=" else "there is no error ({0})", self.text(other))
        if op == "&^":
            return P("{0} with the bits of {1} cleared", closed(self.side(a)), self.side(b))
        # "a minus b remainder after dividing by c" hides what is divided, so a remainder inside arithmetic gets brackets.
        if op in ("+", "-", "*", "/") and any(self.remainder(x) for x in (a, b)) and not any(map(self.is_text, self.sum_parts(n))):
            return binary(op, *(P("({0})", self.say(x)) if self.remainder(x) else self.side(x) for x in (a, b)))
        return super().say_binary_expression(n)

    def remainder(self, n):
        return n.type == "binary_expression" and self.text(self.part(n, "operator")) == "%"

    def say_variadic_argument(self, n):
        return P("everything in {0}", self.say(self.kids(n)[0]))

    def unusual(self, a):
        return a.type == "variadic_argument"

    # ---- Types in everyday words ----
    def plain_name(self, text):
        """The name of a type without stars, package or type arguments. Lists, maps and channels have none."""
        found = re.fullmatch(r"\**(?:\w+\.)?(\w+)(?:\[.*\])?", text.strip(), re.S)
        return found[1] if found and found[1] != "map" else None

    def kind_of(self, n):
        while n.type in ("parenthesized_type", "type_constraint") and len(self.kids(n)) == 1:
            n = self.kids(n)[0]
        if n.type == "slice_type":
            return P("a list of {0}", self.kind_of(self.part(n, "element")))
        if n.type == "array_type":
            return P("a list of {0} {1}", self.say(self.part(n, "length")), self.kind_of(self.part(n, "element")))
        if n.type == "implicit_length_array_type":
            return P("a list of {0}", self.kind_of(self.part(n, "element")))
        if n.type == "map_type":
            return P("a group storing {1} under {0}", self.kind_of(self.part(n, "key")), self.kind_of(self.part(n, "value")))
        if n.type == "pointer_type":
            to = self.kids(n)[0]
            named = to.type in ("type_identifier", "qualified_type", "generic_type")
            return P("the address of a {0}" if named else "the address of {0}", self.kind_of(to))
        if n.type == "channel_type":
            text = self.text(n)
            words = "a channel for receiving {0}" if text.startswith("<-") else "a channel for sending {0}" if re.match(r"chan\s*<-", text) else "a channel of {0}"
            return P(words, self.kind_of(self.part(n, "value")))
        if n.type == "function_type":
            given, result = listed(self.signature_kinds(self.part(n, "parameters"))), self.part(n, "result")
            if result is None:
                return P("a function given {0}", given) if given else P("a function")
            gives = listed(self.signature_kinds(result)) if result.type == "parameter_list" else self.kind_of(result)
            return P("a function given {0} that gives {1}", given, gives) if given else P("a function that gives {0}", gives)
        return " ".join(self.text(n).split())

    def signature_kinds(self, n):
        return [self.kind_of(self.part(c, "type")) for c in self.kids(n) for _ in (c.children_by_field_name("name") or [None])]

    def param_names(self, n):
        out = []
        for c in self.kids(n) if n is not None and n.type == "parameter_list" else []:
            names = [self.text(x) for x in c.children_by_field_name("name")]
            if c.type == "variadic_parameter_declaration":
                out += [P("any further {0}", x) for x in names] or [P("any further values")]
            else:
                out += names
        return out

    # ---- What kind of thing a name holds ----
    def sort_from_type(self, t):
        if t is None:
            return None
        if t.type in ("slice_type", "array_type", "implicit_length_array_type"):
            return "list"
        if t.type == "map_type":
            return "map"
        if t.type == "channel_type":
            return "chan"
        text = self.text(t)
        return "int" if text in NUMBERS and not text.startswith(("float", "complex")) else "text" if text == "string" else "group" if text.lstrip("*") == "sync.WaitGroup" else None

    def sort_from_value(self, v):
        if v is None:
            return None
        if v.type == "int_literal":
            return "int"
        if v.type in self.TEXTS:
            return "text"
        if v.type == "composite_literal":
            return self.sort_from_type(self.part(v, "type"))
        if v.type == "call_expression":
            f, args = self.text(self.part(v, "function")), self.kids(self.part(v, "arguments"))
            if f == "make" and args:
                return self.sort_from_type(args[0])
            return "int" if f == "len" else "list" if f in ("strings.Split", "strings.Fields") else None
        return None

    def collect_sorts(self, root, found, deep=True):
        """name -> sort for what is declared below `root`; a name used for two sorts is left open."""
        def put(name, sort):
            found[name] = sort if found.get(name, sort) == sort else None

        stack = [root]
        while stack:
            n = stack.pop()
            if n.type in ("parameter_declaration", "variadic_parameter_declaration", "var_spec", "const_spec", "field_declaration"):
                kind, values = self.part(n, "type"), self.items(self.part(n, "value"))
                for i, name in enumerate(n.children_by_field_name("name")):
                    sort = "list" if n.type == "variadic_parameter_declaration" else self.sort_from_type(kind) if kind else self.sort_from_value(values[i] if i < len(values) else None)
                    put(("." if n.type == "field_declaration" else "") + self.text(name), sort)
            elif n.type in ("short_var_declaration", "range_clause"):
                left, right = self.items(self.part(n, "left")), self.items(self.part(n, "right"))
                for i, name in enumerate(left):
                    put(self.text(name), self.sort_from_value(right[i]) if n.type != "range_clause" and len(left) == len(right) else None)
            if deep or n.type not in self.DEFINITIONS:
                stack.extend(n.named_children)
        return found

    def sort_of(self, n):
        if n.type == "selector_expression" and self.text(self.part(n, "operand")) == self.receiver:
            return self.global_sorts.get("." + self.text(self.part(n, "field")))
        if n.type == "identifier":
            name = self.text(n)
            return self.sorts[name] if name in self.sorts else self.global_sorts.get(name)
        return self.sort_from_value(n) if n.type != "int_literal" else "int"

    # ---- Composite literals ----
    def say_composite_literal(self, n):
        return self.literal(self.part(n, "body"), self.part(n, "type"))

    def literal(self, body, kind):
        """{ … } after a type, or alone inside another literal whose type says what it is."""
        entries = [self.kids(e)[0] if e.type == "literal_element" else e for e in self.kids(body)]
        inner = None
        if kind is not None and kind.type in ("slice_type", "array_type", "implicit_length_array_type"):
            what, inner = "list", self.part(kind, "element")
        elif kind is not None and kind.type == "map_type":
            what, inner = "map", self.part(kind, "value")
        else:
            what = "object"

        def part(value, kind):
            if kind is not None and kind.type == "pointer_type":
                return P("the address of {0}", self.literal(value, self.kids(kind)[0]))
            return self.literal(value, kind)

        def say(e):
            if e.type == "literal_value":
                said = part(e, inner)
                return P("({0})", said) if getattr(said, "key", "") == "the list {0}" else said
            if e.type == "keyed_element":
                key, value = (self.kids(c)[0] for c in (self.part(e, "key") or self.kids(e)[0], self.part(e, "value") or self.kids(e)[-1]))
                said = part(value, inner) if value.type == "literal_value" else self.value(value)
                if what == "list" and value.type in ("literal_value", "composite_literal"):
                    said = P("({0})", said)  # otherwise the positions inside and outside run together
                if what == "object" and key.type in ("identifier", "field_identifier"):
                    return set_to(self.text(key), said)
                left = part(key, self.part(kind, "key")) if key.type == "literal_value" else self.say(key)
                # A key that is worked out: the type named in front is a map, whatever it is called.
                return P("{1} at position {0}", left, said) if what == "list" else P("{0}: {1}", left, said)
            said = self.value(e)
            return P("({0})", said) if getattr(said, "key", "") == "the list {0}" and e.type == "composite_literal" and what == "list" else said

        name = None if kind is None or kind.type == "struct_type" else self.kind_of(kind)
        if what == "object":
            if not entries:
                return P("a new {0}", name) if name else P("an empty group")
            if len(entries) > 1 and self.lines(body) >= 3 and (len(entries) > 4 or any(self.lines(e) > 1 for e in entries)):
                self.r.apart(body, lambda steps: self.entries(entries, say, steps, "group"))
                return P("a new {0} with {1} parts, listed below", name or P("group"), len(entries))
            values = listed(closed(say(e)) for e in entries)
            return new(name, [values]) if name else P("a group with {0}", values)
        if not entries:
            return P("an empty list") if what == "list" else P("an empty group")
        return self.group(body, "list" if what == "list" else "group", entries, say)

    def say_literal_value(self, n):
        return self.literal(n, None)

    # ---- Calls ----
    def called(self, n):
        f, args = self.part(n, "function"), self.kids(self.part(n, "arguments"))
        while f.type == "parenthesized_expression" and self.kids(f) and self.kids(f)[0].type in ("identifier", "selector_expression"):
            f = self.kids(f)[0]
        if f.type == "index_expression" and self.text(self.part(f, "index")) in BASIC | set(self.types):
            f = self.part(f, "operand")  # f[int](x): a generic function with its type written out
        return (self.part(f, "operand"), self.part(f, "field"), args) if f.type == "selector_expression" else (None, f, args)

    def word(self, name):
        return self.text(name) if name.type in ("identifier", "field_identifier", "type_identifier") else self.side(name)

    def converts(self, f):
        """The type a call converts to, or None: []byte(s), int(x), (*T)(p) and the types of this file look like calls."""
        while f.type == "parenthesized_expression" and self.kids(f):
            inner = self.kids(f)[0]
            if inner.type == "unary_expression" and self.text(self.part(inner, "operator")) == "*":
                return P("the address of a {0}", self.text(self.part(inner, "operand")))
            f = inner
        if f.type == "identifier" and (self.text(f) in BASIC or self.text(f) in self.types) and self.text(f) not in self.own_names:
            return self.text(f)
        return self.kind_of(f) if f.type in ("slice_type", "array_type", "map_type", "channel_type", "function_type", "pointer_type") else None

    def special(self, n, effect):
        """Built-in functions and conversions, which are not calls of the program's own functions."""
        f, args = self.part(n, "function"), self.kids(self.part(n, "arguments"))
        kind = self.converts(f)
        if kind is not None and len(args) == 1:
            return self.cast(self.whole(args[0]), kind)
        name = self.text(f)
        if f.type != "identifier" or name not in BUILTIN or name in self.own_names:
            return None
        count = len(args)
        if name == "make" and args:
            return self.made(args[0], args[1:])
        if name == "new" and count == 1:
            return self.new_one(args[0])
        if name == "append" and count > 1:
            return P("{0} followed by {1}", self.whole(args[0]), listed(self.values(args[1:])))
        if name == "len" and count == 1:
            return P("the length of {0}", self.whole(args[0]))
        if name == "cap" and count == 1:
            return P("the number of entries {0} has room for", self.whole(args[0]))
        if name in ("min", "max") and args:
            return P("the smallest of {0}" if name == "min" else "the largest of {0}", listed(self.values(args)))
        if name == "recover" and not count:
            return Act("catch the error that is stopping the program, if there is one") if effect else P("the error that is stopping the program (nothing if there is none), which is caught here")
        if name == "delete" and count == 2:
            return Act("remove {1} from {0}", self.side(args[0]), self.bracketed(args[1]))
        if name == "copy" and count == 2:
            words = (self.side(args[0]), self.side(args[1]))
            return Act("copy the entries of {1} into {0}, as many as fit", *words) if effect else P("the number of entries copied from {1} into {0}", *words)
        if name == "close" and count == 1:
            return Act("close {0}", self.side(args[0]))
        if name == "clear" and count == 1:
            return Act("empty {0}", self.side(args[0]))
        if name == "panic" and count == 1:
            return Act("stop the program with the error {0}, unless it is caught", self.value(args[0]))
        if name in ("print", "println"):
            return Act("print {0}", listed(self.values(args))) if args else Act("print an empty line")
        return None

    def is_variable(self, name):
        return (name in self.sorts or name in self.global_sorts) and name not in self.types and name not in BASIC

    def surely_type(self, n):
        """Whether the file or Go itself shows that what stands in new( … ) is a type."""
        while n.type == "parenthesized_type" and self.kids(n):
            n = self.kids(n)[0]
        if n.type == "pointer_type":
            return self.surely_type(self.kids(n)[0])
        if n.type in ("identifier", "type_identifier"):
            return self.text(n) in BASIC | {"comparable"} | self.type_names
        if n.type == "generic_type":
            return self.text(n).partition("[")[0] in self.type_names
        return n.type not in ("qualified_type", "selector_expression")

    def new_one(self, n):
        """new(T) makes an empty T. Since Go 1.26 new(value) makes a copy of a value; names are told apart by what the file declares."""
        text = self.text(n)
        if n.type in ("identifier", "type_identifier") and (text in ("true", "false", "nil") or self.is_variable(text)):
            return P("the address of a new copy of {0}", text)
        of, _, index = text[:-1].partition("[")
        if n.type == "generic_type" and (self.is_variable(of) or self.is_variable(index)):  # names[i] looks like a generic type
            return P("the address of a new copy of {0}", item(index, of))
        if n.type == "pointer_type":
            inner = self.text(self.kids(n)[0])
            if self.is_variable(inner):
                return P("the address of a new copy of {0}", P("what {0} points to", inner))
            return P("the address of a new empty place for {0}", self.kind_of(n))
        if n.type in ("qualified_type", "selector_expression"):
            of, _, name = text.partition(".")
            if of not in self.imports and (self.is_variable(of) or of == self.receiver):
                return P("the address of a new copy of {0}", member(name, THIS if of == self.receiver else of))
        # A name from somewhere else may be a type or, since Go 1.26, a value: only words that are true for both.
        if not self.surely_type(n):
            return P("the address of a new {0}", text)
        if n.type in ("identifier", "type_identifier", "qualified_type", "generic_type", "selector_expression", "parenthesized_type", "struct_type", "interface_type"):
            return P("the address of a new empty {0}", self.kind_of(n))
        if n.type in ("slice_type", "array_type", "map_type", "channel_type", "function_type"):
            return P("the address of a new empty place for {0}", self.kind_of(n))
        return P("the address of a new copy of {0}", self.value(n))

    def made(self, kind, sizes):
        if kind.type == "map_type" and len(sizes) < 2:
            key, value = self.kind_of(self.part(kind, "key")), self.kind_of(self.part(kind, "value"))
            text = P("a new empty group storing {1} under {0}", key, value)
            return P("{0}, with room for {1}", text, self.bracketed(sizes[0])) if sizes else text
        if kind.type == "channel_type":
            text = P("a new channel of {0}", self.kind_of(self.part(kind, "value")))
            return P("{0} that can hold {1} waiting values", text, self.bracketed(sizes[0])) if sizes else text
        if kind.type == "slice_type" and sizes:
            element = self.part(kind, "element")
            if element is not None and element.type == "pointer_type" and self.kids(element):
                of = P("addresses of {0}", self.kind_of(self.kids(element)[0]))
            else:
                of = self.kind_of(element)
            if len(sizes) == 1:
                return P("a new list of {0} empty values ({1})", self.bracketed(sizes[0]), of)
            room = self.bracketed(sizes[1])
            if self.text(sizes[0]) == "0":
                return P("an empty list of {0} with room for {1}", of, room)
            return P("a new list of {0} empty values ({1}) with room for {2}", self.bracketed(sizes[0]), of, room)
        return P("a new {0} using {1}", self.kind_of(kind), listed(self.values(sizes))) if sizes else P("a new {0}", self.kind_of(kind))

    def formatted(self, args):
        """A text with %v, %d, %s and %w: the values are put in their places. Other marks keep the text as it is written."""
        source = args[0]
        if source.type in self.TEXTS:
            pieces = re.split(r"(%[%vdsw])", self.text(source)[1:-1])
            marks = [p for p in pieces[1::2] if p != "%%"]
            if len(marks) == len(args) - 1 and not any("%" in p for p in pieces[::2]):
                given, out, text = iter(args[1:]), [], ""
                for i, p in enumerate(pieces):
                    if i % 2 and p != "%%":
                        out += [q(text)] if text else []
                        out.append(self.bracketed(next(given)))
                        text = ""
                    else:
                        text += "%" if p == "%%" else p
                out += [q(text)] if text else []
                return self.joined(out) if len(out) > 1 else out[0]
        given = listed(self.values(args[1:]))
        return P("{0} filled in with {1}", self.say(source), given) if given else self.say(source)

    def printing(self, dotted, args):
        skip = PRINTING[dotted]
        if len(args) <= skip or any(map(self.unusual, args)):
            return None
        rest = args[skip:]
        name = dotted.split(".")[1]
        text = self.formatted(rest) if name.endswith("f") else listed(self.values(rest))
        if name in ("Sprintf", "Sprint"):
            if name == "Sprint":
                return P("{0} as text", listed(self.values(rest))) if len(rest) == 1 else P("the text made of {0}", listed(self.values(rest)))
            return text if getattr(text, "key", "") in ("the text {0}", "{0} filled in with {1}") else P("{0} as text", text)
        if dotted in ("fmt.Errorf", "errors.New"):
            return P("an error saying {0}", text)
        if dotted.startswith("log."):
            return Act("write {0} to the log and stop the program" if name.startswith("Fatal") else "write to the log stream {0}", text)
        if skip:
            to = self.text(args[0])
            return Act("print {0}", text) if to == "os.Stdout" else Act("print the error {0}", text) if to == "os.Stderr" else Act("write {0} to {1}", text, self.side(args[0]))
        return Act("print {0}", text)

    def dotted(self, on, name):
        """"strings.Split" for a call into a package, whatever the file calls that package."""
        if not self.is_package(on):
            return None
        return f"{self.imports[self.text(on)].split('/')[-1]}.{name}"

    def single(self, on, name, args, effect):
        """The everyday sentence for one call, if there is one."""
        dotted = self.dotted(on, name)
        if dotted:
            if dotted in PRINTING and args:
                return self.printing(dotted, args)
            if dotted == "fmt.Println" and not args:
                return Act("print an empty line")
            if dotted == "http.ListenAndServe" and len(args) == 2 and args[1].type == "nil":
                # nil: Go then uses what was set up with http.Handle and http.HandleFunc.
                return Act("answer web requests on {0} using the handlers registered earlier", self.value(args[0]))
            return self.known(None, dotted, name, args, effect)
        if on is None:
            return None
        if self.sort_of(on) == "group" and (name, len(args)) in WAITING:
            words = WAITING[name, len(args)]
            return Act(words[0].lower() + words[1:], self.side(on), *self.values(args))
        words = KNOWN_ON.get((name, len(args)))
        if words and name not in self.own_names and (effect or not words[0].isupper()):
            return Act(words[0].lower() + words[1:], self.side(on)) if words[0].isupper() else P(words, self.side(on))
        return None

    def calls(self, n, effect):
        links, at = [], n
        while at is not None and at.type == "call_expression":
            found = self.special(at, effect and at == n)
            if found is not None:
                break
            on, name, args = self.called(at)
            links.append((on, name, args))
            at = on
        else:
            found = None
        links.reverse()
        text = found if found is not None else self.side(at) if at is not None else None
        left = []
        for i, (on, name, args) in enumerate(links):
            if not left and name.type in ("identifier", "field_identifier"):
                said = self.single(on, self.text(name), args, effect and i == len(links) - 1)
                if said is not None:
                    text = said
                    continue
            if name.type == "func_literal":
                text = self.at_once(name, args)
                continue
            left.append((name, args))
        if not left:
            return text
        if len(left) > 2 and self.r.span(left[-1][0])[0] - self.r.span(left[0][0])[0] > 2:
            if text is None:
                name, args = left.pop(0)
                text = P("the result of calling {0} with {1}", self.word(name), listed(self.values(args))) if args else P("the result of calling {0}", self.word(name))
            self.r.apart((self.r.span(left[0][0])[0] - 1, self.r.span(n)[1] + 1), lambda steps: self.links(left, steps))
            if effect:
                return Act("make {0} calls in a row on {1}, listed below", len(left), text)
            return P("the result of {0} calls in a row on {1}, listed below", len(left), text)
        name, args = left[0]
        values = listed(self.values(args))
        if text is None:
            text = P("the result of calling {0} with {1}", self.word(name), values) if values else P("the result of calling {0}", self.word(name))
        elif values:
            text = P("the result of calling {0} on {1} with {2}", self.word(name), text, values)
        else:
            text = P("the result of calling {0} on {1}", self.word(name), text)
        for name, args in left[1:]:
            text = self.follow(text, name, args)
        return text

    def say_call_expression(self, n):
        return self.call(n)

    def at_once(self, f, args):
        """func() { … }(): a function written and run in one go."""
        return P("the outcome of {0}", self.running(f, args))

    def running(self, f, args):
        """The words for the steps of a function literal that is run where it stands."""
        names, body = self.param_names(self.part(f, "parameters")), self.part(f, "body")
        given = [set_to(a, self.value(b)) for a, b in zip(names, args)]
        self.r.apart(body, lambda steps: self.inline(f, listed(names), body, steps))
        return P("the steps below, with {0}", listed(given)) if given else P("the steps below")

    def say_func_literal(self, n):
        params, body = self.param_names(self.part(n, "parameters")), self.part(n, "body")
        only = self.kids(body)
        if len(only) == 1 and only[0].type == "return_statement" and len(values := self.returned(only[0])) == 1:
            body = values[0]
        return self.small(n, params, body)

    def inline(self, n, given, body, steps):
        result = self.part(n, "result")
        self.results.append([x for x in self.param_names(result)])
        try:
            super().inline(n, given, body, steps)
        finally:
            self.results.pop()

    # ---- Statements ----
    def done(self, e):
        if e.type == "parenthesized_expression" and self.kids(e):
            return self.done(self.kids(e)[0])
        if e.type == "call_expression":
            f = self.part(e, "function")
            if f.type == "func_literal":
                return P("Run this at once: {0}", self.running(f, self.kids(self.part(e, "arguments"))))
            return as_step(self.chained(self.call(e, True)))
        if e.type == "unary_expression" and self.text(self.part(e, "operator")) == "<-":
            return P("Wait for a value from {0}", self.side(self.part(e, "operand")))
        return as_step(self.say(e))

    def step_inc_statement(self, n, steps):
        steps.add("Action", P("Increase {0} by one", self.say(self.kids(n)[0])), n)

    def step_dec_statement(self, n, steps):
        steps.add("Action", P("Decrease {0} by one", self.say(self.kids(n)[0])), n)

    def step_send_statement(self, n, steps):
        steps.add("Action", self.sending("Send {0} into {1}", n), n)

    def sending(self, words, n):
        return P(words, self.bracketed(self.part(n, "value")), self.side(self.part(n, "channel")))

    def assignment(self, n):
        """What `left = right` or `left := right` does, as one sentence."""
        left, right = self.items(self.part(n, "left")), self.items(self.part(n, "right"))
        operator = self.part(n, "operator")
        op = self.text(operator)[:-1] if operator is not None else ""
        if op:
            target, value = self.say(left[0]), self.side(right[0])
            if op == "&^":
                return P("Clear the bits of {1} in {0}", target, value)
            return assign(self.SIGNS.get(op, op), target, value)
        if len(left) == len(right):
            pairs = [self.one(a, b) for a, b in zip(left, right)]
            if len(pairs) == 1:
                return pairs[0]
            # All values are read before anything is stored: that matters when a target is also read.
            targets = [self.text(a) for a in left if self.text(a) != "_"]
            used = any(re.search(rf"(?<![\w.]){re.escape(t)}(?!\w)", self.text(b)) for t in targets for b in right)
            return P("At once, using the old values: {0}", sentences(*pairs)) if used else sentences(*pairs)
        names, value = listed(self.say(a) for a in left), right[0]
        if len(left) == 2:
            a, b = self.say(left[0]), self.say(left[1])
            if value.type == "index_expression":
                return P("Set {0} to {1}, and {2} to whether it was there", a, self.say(value), b)
            if value.type == "type_assertion_expression":
                return P("Set {0} to {1}, and {2} to whether that worked", a, self.asserted(value), b)
            if value.type == "unary_expression" and self.text(self.part(value, "operator")) == "<-":
                return P("Set {0} to {1}, and {2} to false if that is only because the channel was closed", a, self.say(value), b)
            if value.type == "call_expression":
                first, second = self.text(left[0]), self.text(left[1])
                if second == "_":
                    return P("Set {0} to the first value given back by {1}", a, self.value(value))
                if first == "_" and ERROR.fullmatch(second):
                    return P("Set {0} to any error from {1}", b, self.value(value))
                if first == "_":
                    return P("Set {0} to the second value given back by {1}", b, self.value(value))
                if ERROR.fullmatch(second):
                    return P("Set {0} to {1}, and {2} to any error", a, self.value(value), b)
        return P("Set {0} to the parts of {1}", names, self.value(value))

    def one(self, target, value):
        if self.text(target) == "_":
            return P("Leave {0} unused on purpose", self.value(value))
        # x = append(x, y) is the way to add to a list.
        if value.type == "call_expression" and self.text(self.part(value, "function")) == "append" and "append" not in self.own_names:
            args = self.kids(self.part(value, "arguments"))
            if len(args) > 1 and self.text(args[0]) == self.text(target):
                if len(args) == 2 and args[1].type == "variadic_argument":
                    return P("Add everything in {0} to the end of {1}", self.say(self.kids(args[1])[0]), self.say(target))
                return P("Add {0} to the end of {1}", listed(self.values(args[1:])), self.say(target))
        return P("Set {0} to {1}", self.say(target), self.value(value))

    def step_assignment_statement(self, n, steps):
        steps.add("Action", self.assignment(n), n)

    def step_short_var_declaration(self, n, steps):
        steps.add("Prepare", self.assignment(n), n)

    def step_expression_statement(self, n, steps):
        steps.add("Action", self.done(self.kids(n)[0]), n)

    def step_var_declaration(self, n, steps):
        self.each_spec(n, steps, self.var_spec)

    def each_spec(self, n, steps, one):
        specs = [s for c in self.kids(n) for s in (self.kids(c) if c.type == "var_spec_list" else [c])]
        grouped = len(specs) != 1 or self.r.span(specs[0])[0] != self.r.span(n)[0]
        if grouped:
            self.r.cover(*[self.r.span(n)[0]] * 2)
        for s in specs:
            one(s, steps, s if grouped else n)

    def var_spec(self, s, steps, at):
        names = [self.text(x) for x in s.children_by_field_name("name")]
        values, kind = self.items(self.part(s, "value")), self.part(s, "type")
        if not values:
            if kind.type == "struct_type":
                self.r.apart(kind, lambda steps: self.nested(kind, steps))
                return steps.add("Prepare", P("Declare {0} as {1}", listed(names), P("a group of its own, listed below")), at)
            return steps.add("Prepare", P("Declare {0} as {1}", listed(names), self.kind_of(kind)), at)
        if len(names) == len(values):
            said = [P("Set {0} to {1}", a, self.value(b)) if a != "_" else P("Leave {0} unused on purpose", self.value(b)) for a, b in zip(names, values)]
            return steps.add("Prepare", sentences(*said), at)
        steps.add("Prepare", P("Set {0} to the parts of {1}", listed(names), self.value(values[0])), at)

    def step_const_declaration(self, n, steps):
        specs = self.kids(n)
        last = None
        if len(specs) != 1 or self.r.span(specs[0])[0] != self.r.span(n)[0]:
            self.r.cover(*[self.r.span(n)[0]] * 2)
        kept = self.iota
        for i, s in enumerate(specs):
            self.iota = i
            names = [self.text(x) for x in s.children_by_field_name("name") if x.is_named]
            # A line without a value repeats the one above it, with iota one higher.
            last = self.items(self.part(s, "value")) or last
            if last is None or len(last) != len(names):
                steps.unknown(s)
                continue
            said = []
            for name, value in zip(names, last):
                if name == "_":
                    said.append(P("One value is skipped here"))
                    continue
                number = self.number(value)
                said.append(P("The fixed value {0} is {1}", name, str(number) if number is not None else self.value(value)))
            steps.add("Prepare", sentences(*said), s if len(specs) > 1 else n)
        self.iota = kept

    def number(self, n):
        """The value of simple arithmetic with iota, or None."""
        if not any(c == "iota" for c in re.findall(r"\w+", self.text(n))):
            return None
        if n.type == "iota":
            return self.iota
        if n.type == "int_literal":
            try:
                return int(self.text(n).replace("_", ""), 0)
            except ValueError:
                return None
        if n.type == "parenthesized_expression":
            return self.number_of(self.kids(n)[0])
        if n.type == "binary_expression" and (work := SHIFTS.get(self.text(self.part(n, "operator")))):
            a, b = self.number_of(self.part(n, "left")), self.number_of(self.part(n, "right"))
            out = work(a, b) if a is not None and b is not None else None
            return out if out is not None and abs(out) < 1 << 64 else None
        return None

    def number_of(self, n):
        if n.type == "int_literal":
            try:
                return int(self.text(n).replace("_", ""), 0)
            except ValueError:
                return None
        return self.number(n)

    def step_go_statement(self, n, steps):
        steps.add("Action", P("Start this at the same time, without waiting for it: {0}", self.later_call(self.kids(n)[0])), n)

    def step_defer_statement(self, n, steps):
        e = self.kids(n)[0]
        f = self.part(e, "function") if e.type == "call_expression" else None
        if f is not None and f.type == "func_literal" and not self.kids(self.part(e, "arguments")):
            body = self.part(f, "body")
            label = P("When this part ends, however it ends, do the steps below")
            steps.add("Prepare", label, n, body)
            return self.body(label, body, steps)
        steps.add("Prepare", P("When this function ends, however it ends: {0}", self.later_call(e)), n)

    def later_call(self, e):
        """The call of `go` and `defer`."""
        if e.type != "call_expression":
            return self.say(e)
        f = self.part(e, "function")
        if f.type == "func_literal":
            return self.running(f, self.kids(self.part(e, "arguments")))
        done = self.done(e)
        return inside(done) if isinstance(done, Phrase) else done

    def returned(self, n):
        return [v for c in self.kids(n) for v in self.items(c)]

    def step_return_statement(self, n, steps):
        values = self.returned(n)
        if not values:
            named = self.results[-1] if self.results else []
            return steps.add("Return", P("Return {0} as set so far", listed(named)) if named else P("Leave this function"), n)
        said = [self.value(v) if len(values) == 1 else self.bracketed(v) for v in values]
        steps.add("Return", P("Return {0}", said[0]) if len(said) == 1 else P("Return the values {0}", listed(said)), n)

    def step_block(self, n, steps):
        self.block(n, steps)

    step_statement_list = step_block

    def before(self, n, steps):
        """`if x := f(); …` and `switch x := f(); …`: the part in front is done first."""
        if first := self.part(n, "initializer"):
            self.step(first, steps)

    def step_if_statement(self, n, steps):
        self.before(n, steps)
        super().step_if_statement(n, steps)

    def otherwise(self, n, steps):
        while n is not None:
            if n.type == "if_statement" and self.part(n, "initializer") is None:
                label = P("Otherwise, if {0}", self.test(self.part(n, "condition")))
                body = self.part(n, "consequence")
                steps.add("Else", label, n, body, test=True)
                self.body(label, body, steps)
                n = self.part(n, "alternative")
                continue
            label = P("Otherwise")
            steps.add("Else", label, n, self.kids(n)[0] if n.type == "block" and self.kids(n) else n)
            if n.type == "block":
                return self.body(label, n, steps)
            with steps.inside(label):
                return self.step(n, steps)

    def step_for_statement(self, n, steps):
        body = self.part(n, "body")
        head = next((c for c in self.kids(n) if c != body), None)
        if head is not None and head.type == "for_clause":
            first, test, after = (self.part(head, k) for k in ("initializer", "condition", "update"))
            start = []
            if first is not None:
                if first.type in ("short_var_declaration", "assignment_statement"):
                    start = [set_to(self.say(a), self.value(b)) for a, b in zip(self.items(self.part(first, "left")), self.items(self.part(first, "right")))]
                else:
                    start = [self.done(first)]
            then = []
            if after is not None:
                if after.type in ("inc_statement", "dec_statement"):
                    then = [P("increase {0} by one" if after.type == "inc_statement" else "decrease {0} by one", self.say(self.kids(after)[0]))]
                else:
                    said = self.assignment(after) if after.type in ("assignment_statement", "short_var_declaration") else self.done(self.kids(after)[0] if after.type == "expression_statement" else after)
                    then = [lower(said) if isinstance(said, Phrase) else said]
            return self.loop(n, start, test, then, body, steps)
        if head is not None and head.type == "range_clause":
            label = self.ranging(head)
        elif head is None or head.type == "true":
            label = P("Repeat forever")
        else:
            label = P("Repeat while {0}", self.test(head))
        steps.add("Loop", label, n, body)
        self.body(label, body, steps, "loop")

    def ranging(self, head):
        """for … range x. What the names receive depends on what x is, so it is only said when the source shows it."""
        of_node = self.part(head, "right")
        sort, of = self.sort_of(of_node), self.side(of_node)
        names = self.items(self.part(head, "left"))
        said = [self.say(x) for x in names]
        if len(names) == 2 and self.text(names[1]) == "_":
            names, said = names[:1], said[:1]
        if not names or all(self.text(x) == "_" for x in names):
            return P("Repeat {0} times", of) if sort == "int" else P("Repeat once for each item of {0}", of)
        if len(names) == 1:
            if sort == "int":
                return P("For each {0} in {1}", said[0], P("the numbers from 0 to just before {0}", of))
            words = {"map": "For each key {0} of {1}", "chan": "For each {0} received from {1}", "list": "For each position {0} in {1}", "text": "For each position {0} in {1}"}
            return P(words.get(sort, "Go through {1}, with {0} set to each position, key or item in turn"), said[0], of)
        if self.text(names[0]) == "_":
            return P("For each {0} in {1}", said[1], of)
        words = {"map": "For each key {0} and its value {1} in {2}", "list": "For each item {1} of {2}, with its position {0}", "text": "For each character {1} of {2}, with its position {0}"}
        return P(words.get(sort, "For each entry of {2}, with {0} as its position or key and {1} as its value"), said[0], said[1], of)

    def step_expression_switch_statement(self, n, steps):
        self.before(n, steps)
        value = self.part(n, "value")
        cases = [c for c in self.kids(n) if c.type in ("expression_case", "default_case")]
        first = cases[0] if cases else None
        if value is not None:
            self.choice(n, self.say(value), first, steps)
        else:
            steps.add("Branch", P("Choose the first case that holds"), n, first)
        self.arms(cases, lambda c: self.either(self.side(v) if value is not None else self.test(v) for v in self.items(self.part(c, "value"))), steps)

    def step_type_switch_statement(self, n, steps):
        self.before(n, steps)
        value, alias = self.part(n, "value"), self.part(n, "alias")
        cases = [c for c in self.kids(n) if c.type in ("type_case", "default_case")]
        said = self.side(value)
        if alias is not None:
            said = P("{0} (called {1} here)", said, self.text(alias))
        steps.add("Branch", P("Choose a case by what kind of value {0} is", said), n, cases[0] if cases else None)

        def kinds(c):
            return self.either(P("nothing (nil)") if self.text(t) == "nil" else self.kind_of(t) for t in c.children_by_field_name("type") if t.is_named)

        self.arms(cases, kinds, steps)

    def arms(self, cases, words, steps):
        with steps.inside():
            for c in cases:
                label = P("If no case matches") if c.type == "default_case" else P("Case {0}", words(c))
                self.case(c, label, self.statements(c), steps)

    def statements(self, c):
        return [s for k in self.kids(c) if k.type == "statement_list" for s in self.kids(k)]

    def step_fallthrough_statement(self, n, steps):
        steps.add("Exit", P("Go on into the next case"), n)

    def step_select_statement(self, n, steps):
        cases = [c for c in self.kids(n) if c.type in ("communication_case", "default_case")]
        if not cases:
            return steps.add("Loop", P("Wait here forever"), n)
        ready = any(c.type == "default_case" for c in cases)
        steps.add("Branch", P("Do one of these that is ready now, without waiting") if ready else P("Wait until one of these can happen, then do it"), n, cases[0])
        with steps.inside():
            for c in cases:
                if c.type == "default_case":
                    label = P("If none is ready")
                else:
                    label = self.communication(self.part(c, "communication"))
                self.case(c, label, self.statements(c), steps)

    def communication(self, n):
        if n.type == "send_statement":
            return self.sending("When {0} can be sent into {1}", n)
        left, right = self.items(self.part(n, "left")), self.part(n, "right")
        if right.type != "unary_expression" or self.text(self.part(right, "operator")) != "<-":
            return P("Case {0}", self.r.unknown(n))
        channel = self.side(self.part(right, "operand"))
        if not left:
            return P("When a value arrives from {0}", channel)
        if len(left) == 1:
            return P("When a value arrives from {0}, put it into {1}", channel, self.say(left[0]))
        return P("When {0} gives a value or is closed, set {1} to the value and {2} to false if it was closed", channel, self.say(left[0]), self.say(left[1]))

    def label(self, n):
        return next((self.text(c) for c in self.kids(n) if c.type == "label_name"), None)

    def step_break_statement(self, n, steps):
        label = self.label(n)
        steps.add("Exit", P("Leave the {0} loop", label) if label else P("Leave this case") if self.places[-1:] == ["choice"] else P("Leave the loop"), n)

    def step_continue_statement(self, n, steps):
        label = self.label(n)
        steps.add("Exit", P("Skip to the next round of the {0} loop", label) if label else P("Skip to the next loop round"), n)

    def step_goto_statement(self, n, steps):
        steps.add("Exit", P("Continue at the part called {0}", self.label(n)), n)

    def step_labeled_statement(self, n, steps):
        inner = [c for c in self.kids(n) if c.type != "label_name"]
        steps.add("Prepare", P("The part below is called {0}", self.label(n)), n, inner[0] if inner else None)
        for c in inner:
            self.step(c, steps)

    ENDS = ("break_statement", "return_statement", "continue_statement", "goto_statement", "fallthrough_statement")

    # ---- Definitions ----
    def step_package_clause(self, n, steps):
        steps.add("Prepare", P("The code below belongs to {0}", self.text(self.kids(n)[0])), n)

    def step_import_declaration(self, n, steps):
        specs = [s for c in self.kids(n) for s in (self.kids(c) if c.type == "import_spec_list" else [c])]
        if not specs or self.r.span(specs[0])[0] != self.r.span(n)[0]:
            self.r.cover(*[self.r.span(n)[0]] * 2)
        for s in specs:
            path, name = self.text(self.part(s, "path"))[1:-1], self.part(s, "name")
            said = self.text(name) if name is not None else None
            if said == "_":
                text = P("Load {0} only for what it sets up by itself", path)
            elif said == ".":
                text = P("Use everything from {0}", path)
            else:
                text = P("Use {0} (called {1} here)", path, said) if said else P("Use the module {0}", path)
            steps.add("Prepare", text, s if len(specs) > 1 or self.r.span(s)[0] != self.r.span(n)[0] else n)

    def step_type_declaration(self, n, steps):
        specs = self.kids(n)
        if len(specs) != 1 or self.r.span(specs[0])[0] != self.r.span(n)[0]:
            self.r.cover(*[self.r.span(n)[0]] * 2)
        for s in specs:
            self.type_spec(s, steps, s if len(specs) > 1 else n)

    def type_parameters(self, n, steps):
        params = self.part(n, "type_parameters")
        for c in self.kids(params) if params is not None else []:
            names = listed(self.text(x) for x in c.children_by_field_name("name"))
            kind = self.part(c, "type")
            if self.text(kind) in ("any", "interface{}"):
                steps.add("Prepare", P("{0} stands for any type", names), c)
            else:
                steps.add("Prepare", P("{0} stands for any type that fits {1}", names, self.either(self.kind_of(t) for t in self.kids(kind))), c)

    def type_spec(self, s, steps, at):
        name, kind = self.text(self.part(s, "name")), self.part(s, "type")
        self.type_parameters(s, steps)
        if s.type == "type_alias":
            return steps.add("Prepare", P("{0} is another name for {1}", name, self.kind_of(kind)), at)
        if kind.type == "struct_type":
            fields = self.first(kind, "field_declaration_list")
            steps.add("Prepare", P("Define the structure {0}", name), at, fields)
            with steps.inside():
                for c in self.kids(fields):
                    self.field(c, steps) if c.type == "field_declaration" else steps.unknown(c)
        elif kind.type == "interface_type":
            parts = self.kids(kind)
            steps.add("Prepare", P("Define what a type must offer to count as {0}", name), at, parts[0] if parts else None)
            with steps.inside():
                for c in parts:
                    self.offered(c, steps)
        else:
            steps.add("Prepare", P("Define the type {0}: {1}", name, self.kind_of(kind)), at)

    def field(self, n, steps):
        names, kind, tag = [self.text(x) for x in n.children_by_field_name("name")], self.part(n, "type"), self.part(n, "tag")
        if not names:
            text = P("Each object includes a {0}, whose parts it can use directly", self.text(kind))
        else:
            if kind.type == "struct_type":
                said = P("a group of its own, listed below")
                self.r.apart(kind, lambda steps: self.nested(kind, steps))
            else:
                said = self.kind_of(kind)
            text = P("Each object has {0} ({1})", listed(names), said)
        if tag is not None:
            text = P("{0}, marked {1}", text, q(self.text(tag)[1:-1]))
        steps.add("Prepare", text, n)

    def nested(self, kind, steps):
        with steps.inside():
            for c in self.kids(self.first(kind, "field_declaration_list")):
                self.field(c, steps) if c.type == "field_declaration" else steps.unknown(c)

    def offered(self, c, steps):
        if c.type == "method_elem":
            given = listed(self.param_names(self.part(c, "parameters")) or self.signature_kinds(self.part(c, "parameters")))
            result = self.part(c, "result")
            text = P("It offers the function {0}", self.text(self.part(c, "name")))
            text = P("{0}, given {1}", text, given) if given else text
            if result is not None:
                gives = listed(self.signature_kinds(result)) if result.type == "parameter_list" else self.kind_of(result)
                text = P("{0}, giving {1}", text, gives)
            steps.add("Prepare", text, c)
        elif c.type == "type_elem":
            kinds = self.kids(c)
            if len(kinds) == 1 and kinds[0].type in ("type_identifier", "qualified_type") and self.text(kinds[0]) not in BASIC:
                return steps.add("Prepare", P("It also asks for everything {0} asks for", self.text(kinds[0])), c)
            said = [P("any type built on {0}", self.text(self.kids(k)[0])) if k.type == "negated_type" else self.kind_of(k) for k in kinds]
            steps.add("Prepare", P("It must be one of these types: {0}", self.either(said)), c)
        else:
            steps.unknown(c)

    def receiver_of(self, n):
        """(name of the object, name of its type) of a method."""
        given = self.first(self.part(n, "receiver"), "parameter_declaration")
        kind = self.part(given, "type")
        while kind.type in ("pointer_type", "parenthesized_type", "generic_type"):
            kind = self.part(kind, "type") or self.kids(kind)[0]
        name = self.part(given, "name")
        return (self.text(name) if name is not None else None), self.text(kind)

    def step_function_declaration(self, n, steps):
        name, body = self.text(self.part(n, "name")), self.part(n, "body")
        method = n.type == "method_declaration"
        receiver, kind = self.receiver_of(n) if method else (None, None)
        full = f"{kind}.{name}" if kind else name
        if body is None:
            return steps.add("Prepare", P("There is a function {0}", full), n)
        steps.add("Prepare", P("Define the function {0}", full), n, body)
        self.type_parameters(n, steps)
        start = name == "main" and not method and self.package == "main"
        if name == "init" and not method:
            steps.add("Prepare", P("It runs by itself before the program starts"), (self.r.span(n)[0],) * 2)
        params, result = self.part(n, "parameters"), self.part(n, "result")
        kept = self.receiver, self.sorts, self.owner, self.owner_name, self.results
        self.owner, self.owner_name = self.types.get(kind), kind
        # A receiver name that is used again for something else in the body cannot be read as "this object" there.
        self.receiver = receiver if receiver not in (None, "_") and not self.redeclared(body, receiver) else None
        self.sorts = self.collect_sorts(n, {})
        self.results = [self.param_names(result)]
        try:
            sign = " ".join(self.r.data[n.start_byte : body.start_byte].decode("utf-8", "replace").split())
            self.make(n, name, self.param_names(params), body, sign, start, self.param_types(n))
        finally:
            self.receiver, self.sorts, self.owner, self.owner_name, self.results = kept

    step_method_declaration = step_function_declaration

    def redeclared(self, body, name):
        stack = [body]
        while stack:
            n = stack.pop()
            if n.type in ("short_var_declaration", "range_clause") and any(self.text(x) == name for x in self.items(self.part(n, "left"))):
                return True
            if n.type in ("var_spec", "parameter_declaration") and any(self.text(x) == name for x in n.children_by_field_name("name")):
                return True
            stack.extend(n.named_children)
        return False

    def remark(self, n):
        text = super().remark(n)
        if not text:
            return None
        return re.sub(r"(?:^| )(?:go:\w+|\+build)\b.*$", "", text).strip() or None

    def step_comment(self, n, steps):
        pass

    def directives(self, root):
        """//go:build, //go:embed and //go:generate are orders to the Go tools, not only notes."""
        stack = [root]
        while stack:
            n = stack.pop()
            if n.type == "comment":
                found = re.match(r"//go:(build|embed|generate) +(.+)", self.text(n).rstrip())
                if found and (n.start_point.column == 0 or not self.r.data[n.start_byte - n.start_point.column : n.start_byte].strip()):
                    words = {"build": "Only build this file when this holds: {0}", "embed": "Fill the variable below with the contents of {0} while building",
                             "generate": "The command “go generate” runs: {0}"}[found[1]]
                    line = self.r.span(n)[0]
                    self.r.note(line, line, P(words, code_of(found[2])))
            stack.extend(n.children)

    # ---- Links ----
    def param_types(self, n):
        out = {}
        for part in ("receiver", "parameters", "result"):
            given = self.part(n, part)
            for c in self.kids(given) if given is not None and given.type == "parameter_list" else []:
                kind = self.plain_name(self.text(self.part(c, "type")))
                for x in c.children_by_field_name("name"):
                    out[self.text(x)] = kind
        return out

    def declares(self, n):
        if n.type == "var_spec" and self.part(n, "type") is not None:
            for x in n.children_by_field_name("name"):
                yield self.text(x), self.text(self.part(n, "type"))
        elif n.type == "short_var_declaration":
            left, right = self.items(self.part(n, "left")), self.items(self.part(n, "right"))
            for i, x in enumerate(left):
                value = right[i] if len(left) == len(right) else right[0] if not i else None
                if value is None:
                    continue
                if value.type == "unary_expression" and self.text(self.part(value, "operator")) == "&":
                    value = self.part(value, "operand")
                if value.type == "composite_literal":
                    yield self.text(x), self.text(self.part(value, "type"))
                elif value.type == "call_expression" and self.part(value, "function").type == "identifier":
                    yield self.text(x), self.returns.get(self.text(self.part(value, "function")))

    def type_of(self, n, env):
        if n.type == "parenthesized_expression" and self.kids(n):
            return self.type_of(self.kids(n)[0], env)
        if n.type == "identifier":
            return env.get(self.text(n))
        if n.type == "selector_expression" and (owner := self.type_of(self.part(n, "operand"), env)):
            return self.fields.get(owner, {}).get(self.text(self.part(n, "field")))
        return None

    def wanted(self, n, env):
        on, name, args = self.called(n)
        if name.type not in ("identifier", "field_identifier"):
            return None, [], 0
        word = self.text(name)
        if on is None:
            if self.converts(name) is not None or word in BUILTIN and word not in self.own_names:
                return None, [], 0
            return word, [word], len(args)
        if self.is_package(on):
            path = self.imports[self.text(on)]
            standard = path.split("/")[0] in STANDARD and path.split("/")[-1] in STANDARD
            return word, [] if standard else [word], len(args)
        kind = self.type_of(on, env)
        return word, [f"{kind}.{word}"] if kind else [], len(args)

    def trace(self, body, record, env):
        super().trace(body, record, env)
        for call in record["calls"]:
            call.pop("from", None)
            for name, path in self.imports.items():
                if call["wanted"] == [call["name"]] and call["line"] in self.used.get((name, call["name"]), ()):
                    call["from"] = path

    def own_fields(self, n):
        if n.type == "selector_expression" and self.receiver and self.text(self.part(n, "operand")) == self.receiver:
            name = self.text(self.part(n, "field"))
            if name in self.fields.get(self.owner_name, {}):
                yield name

    # ---- The whole file ----
    def prepare_names(self, root):
        """Package names, types and function names: they may be used above the line that defines them."""
        self.used = {}
        stack = [root]
        while stack:
            n = stack.pop()
            if n.type == "package_clause":
                self.package = self.text(self.kids(n)[0]) if self.kids(n) else ""
            elif n.type in ("type_spec", "type_alias"):
                self.type_names.add(self.text(self.part(n, "name")))
            elif n.type == "type_parameter_declaration":
                self.type_names.update(self.text(x) for x in n.children_by_field_name("name"))
            elif n.type == "import_spec":
                path, name = self.text(self.part(n, "path"))[1:-1], self.part(n, "name")
                parts = path.split("/")
                last = parts[-2] if len(parts) > 1 and re.fullmatch(r"v\d+", parts[-1]) else parts[-1]
                alias = self.text(name) if name is not None else re.sub(r"\.v\d+$|^go-|-go$", "", last)
                if alias not in ("_", "."):
                    self.imports[alias] = path
            elif n.type in ("function_declaration", "method_declaration"):
                name = self.text(self.part(n, "name"))
                result = self.part(n, "result")
                if n.type == "function_declaration":
                    self.own_names.add(name)
                    if result is not None and result.type == "parameter_list":
                        result = self.part(self.first(result, "parameter_declaration"), "type") if self.kids(result) else None
                    self.returns[name] = self.plain_name(self.text(result)) if result is not None else None
                else:
                    self.own_names.add(name)
                    self.methods.add(name)
            elif n.type == "field_declaration":
                self.stored.update(self.text(x) for x in n.children_by_field_name("name"))
                stack.extend(n.named_children)
                continue
            elif n.type == "selector_expression" and n.parent.type == "call_expression":
                self.used.setdefault((self.text(self.part(n, "operand")), self.text(self.part(n, "field"))), set()).add(self.r.span(n.parent)[0])
            stack.extend(n.named_children)

    def declare_types(self, root):
        for n in self.kids(root):
            for s in self.kids(n) if n.type == "type_declaration" else []:
                at, kind = self.part(s, "name"), self.part(s, "type")
                if at is None or kind is None or kind.type not in ("struct_type", "interface_type"):
                    if at is not None:
                        self.types[self.text(at)] = None
                    continue
                name = self.text(at)
                fields, bases = [], []
                if kind.type == "struct_type":
                    for c in self.kids(self.first(kind, "field_declaration_list")):
                        if c.type != "field_declaration":
                            continue
                        type_ = self.part(c, "type")
                        names = [self.text(x) for x in c.children_by_field_name("name")]
                        if not names:
                            bases.append(re.split(r"\.", self.text(type_))[-1])
                        fields += [(x, " ".join(self.text(type_).split())[:60], c) for x in names]
                self.fields[name] = {f: self.plain_name(t) for f, t, _ in fields}
                self.types[name] = self.r.type(name, s, fields, self.remark(n), bases)


def code_of(text):
    return "“" + " ".join(text.split())[:80] + "”"


def closing(data, at):
    """Where the bracket opened just before `at` closes, or None. Texts and comments are stepped over."""
    depth = 0
    for found in re.compile(rb""""(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*'|`[^`]*`|//[^\n]*|/\*.*?\*/|[()]""", re.S).finditer(data, at, at + 2000):
        if found[0] == b"(":
            depth += 1
        elif found[0] == b")":
            if not depth:
                return found.start()
            depth -= 1
    return None


def prepare(reading, grammar):
    """The parser only knows new(Type). Where something else stands in new(…), it is given another name of the same
    length, so the parser reads an ordinary call. Every text is still taken from the file as it is."""
    from tree_sitter import Parser

    data, parser, types = bytearray(reading.data), Parser(grammar), {}
    for found in re.finditer(rb"(?<![\w.])new[ \t]*\(", reading.data):
        end = closing(reading.data, found.end())
        if end is None:
            continue
        inside = reading.data[found.end() : end].strip().rstrip(b",")
        if inside not in types:
            types[inside] = not parser.parse(b"package a\nvar _ " + inside + b"\n").root_node.has_error
        if inside and not types[inside]:
            data[found.start() : found.start() + 3] = b"nEw"
    return bytes(data)


def read(reading, root):
    go = Go(reading)
    go.prepare_names(root)
    go.methods -= go.stored
    go.declare_types(root)
    go.global_sorts = go.collect_sorts(root, {}, deep=False)
    steps = Steps(reading, P("the program"))
    go.block_of_file(root, steps)
    go.directives(root)
