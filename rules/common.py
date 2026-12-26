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
"""What most programming languages have in common, in everyday sentences: values, tests, calls, chains of calls, groups,
loops, choices, errors, functions and the links between them. The rules of a language say which node of its parser is
which; whatever differs from this file is written there."""
import re
from contextlib import contextmanager
from analyze_code import Rules, Steps
from phrases import CALLS, FUNCTIONS, TESTS, Act, P, Phrase, THIS, as_step, assign, binary, call, capital, closed, fitted, grouped, holds, inside, listed, new, q, sentences, unary, whether

# Values that are true or false by themselves when they stand as a test get "is set" or "is true" behind them.
NAMING = {*CALLS, "this object’s {0}", "{0}’s {1}", "the entry at {0} in {1}", "item {0} of {1}", "the result of waiting for {0}",
          "{0}, then {1}", "({0})", "this object", "{1} of {0}", "{0}, if available", "what {0} points to", "the result of {0} calls in a row on {1}, listed below", "{0} (now set to {1})",
          "the value stored under {1} in {0}"}

# Names that promise yes or no: "isOpen is true" reads better than "isOpen is set".
YES_OR_NO = re.compile(r"_*(?:is|has|can|should|was|are|does|did|will|needs?)(?:[A-Z_].*|$)|is[a-z]+$|_*(?:equals?|match(?:es)?|contains|includes|exists)$")


def lower(p):
    return Act(p.key[:1].lower() + p.key[1:], *p.parts)


class Common(Rules):
    CALLS = ()  # node types of calls
    NEW = ()  # node types that create an object
    BLOCKS = ("block",)
    cut = False  # the code being read stops in the middle: an empty block says nothing
    NOTHING = ("null_literal", "null", "undefined", "none")
    TEXTS = ("string_literal", "string", "template_string")
    PLAIN = ("identifier", "number", "true", "false")  # simple values, for long lists
    COMPOUND = ("binary_expression", "update_expression", "assignment_expression", "augmented_assignment_expression", "ternary_expression", "conditional_expression")
    SELF = ("this", "this_expression")
    SIGNS = {"&&": "and", "||": "or", "===": "==", "!==": "!=", "instanceof": "kind"}
    TRUTH = "{0} is true"  # how a bare value reads as a test; "{0} is set" where any value can be tested
    SCOPED = False  # names from other files must be imported to be used
    CONSTRUCTOR = None  # what a constructor is called; None: like its class
    KNOWN = {}  # ("name" or "Thing.name", how many values, None for any) -> sentence; a capital marks something done
    AFTER = ()  # further wordings for a call on what the call before it gave
    KNOWN_ON = {}  # the same for calls on something: {0} is what they are called on

    def __init__(self, reading):
        super().__init__(reading)
        self.owner = self.owner_name = None  # the class being read
        self.bases = []
        self.around = []  # the classes this one is written in
        self.fields = {}  # class -> {field: type}
        self.imports = {}  # name here -> the module it comes from
        self.real = {}  # name here -> its name there, when an import renames it
        self.returns = {}  # function -> type it gives
        self.separate = set()  # nodes with a record of their own; their calls are not those of the code around them
        self.own_names = set()  # functions this file defines: the everyday meaning of "add" may not be theirs
        self.places = []  # loops, choices and guarded blocks around the current step

    # ---- Looking at nodes ----
    def part(self, n, *names):
        for name in names:
            found = n.child_by_field_name(name)
            if found:
                return found
        return None

    def first(self, n, *types):
        return next((c for c in n.named_children if c.type in types), None)

    def lines(self, n):
        first, last = self.r.span(n)
        return last - first + 1

    def plain_name(self, text):
        """The bare name of a type: List<Shop> -> List, a.b.Shop -> Shop. Lists and pointers of lists have none."""
        text = re.sub(r"<.*", "", text.strip(), flags=re.S).replace("?", "").replace("*", "").replace("const ", "").strip()
        return None if "[" in text or "|" in text or not text else re.split(r"::|\.", text)[-1].split()[-1:][0]

    # ---- Values ----
    def value(self, n):
        """A value that is stored, handed over or returned."""
        kept = len(self.r.later)
        text = self.say(n)
        if isinstance(text, Phrase) and text.key in ("{0} and {1}", "{0} or {1}") and self.holds_test(text):
            del self.r.later[kept:]  # it is put into words once more
            return P("whether {0}", self.test(n))
        return whether(text)

    def holds_test(self, text):
        return any(isinstance(p, Phrase) and (p.key in TESTS or p.key in ("({0})", "{0} and {1}", "{0} or {1}") and self.holds_test(p)) for p in text.parts)

    def plain(self, n):
        return self.text(n)

    say_identifier = say_number = say_type_identifier = plain
    say_true = lambda self, n: P("true")
    say_false = lambda self, n: P("false")
    say_null = say_null_literal = lambda self, n: P("nothing (null)")
    say_this = lambda self, n: THIS

    def raw_text(self, n, cut=1):
        """A text written in the source, with its escapes as they are."""
        inner = self.text(n)[cut:-1]
        return q(inner)

    say_string_literal = say_string = raw_text

    def say_parenthesized_expression(self, n):
        return self.say(self.kids(n)[0])

    def side(self, n):
        """A part of a larger value. Brackets that matter for the meaning stay."""
        text = self.say(n)
        inner = n
        while inner.type == "parenthesized_expression" and self.kids(inner):
            inner = self.kids(inner)[0]
        return P("({0})", text) if inner is not n and (inner.type in self.COMPOUND or getattr(text, "key", "") == "{0}, if available") else text

    def is_text(self, n):
        return n.type in self.TEXTS

    def sum_parts(self, n):
        """The parts of a + b + c, from left to right."""
        parts = []
        while n.type in ("binary_expression", "binary_operator") and self.text(self.part(n, "operator")) == "+":
            parts.append(self.part(n, "right"))
            n = self.part(n, "left")
        return [n, *reversed(parts)]

    def say_binary_expression(self, n):
        a, op, b = self.part(n, "left"), self.text(self.part(n, "operator")), self.part(n, "right")
        op = self.SIGNS.get(op, op)
        if op in ("==", "!=") and (b.type in self.NOTHING or a.type in self.NOTHING):
            return P("{0} is set" if op == "!=" else "{0} is not set", self.side(a if b.type in self.NOTHING else b))
        if op == "+":
            parts = self.sum_parts(n)
            if any(map(self.is_text, parts)):
                return self.joined([self.side(p) for p in parts])
        if op in ("and", "or") and self.TRUTH == "{0} is true":
            return binary(op, self.test(a, True), self.test(b, True))
        return binary(op, self.side(a), self.side(b))

    def joined(self, parts):
        if len(parts) < 2:
            return parts[0] if parts else '""'
        text = parts[0]
        for p in parts[1:]:
            text = P("{0} then {1}", text, p)
        return P("the text {0}", text)

    def say_unary_expression(self, n):
        op, value = self.text(self.part(n, "operator") or n.children[0]), self.part(n, "operand", "argument") or self.kids(n)[-1]
        return unary("not", self.test(value)) if op == "!" else unary(op, self.side(value))

    def test(self, n, within=False):
        """A value used as a test: "done" becomes "done is true"."""
        if n.type == "parenthesized_expression":
            inner = self.kids(n)[0]
            text = self.test(inner)
            return P("({0})", text) if within and inner.type in self.COMPOUND else text
        if n.type == "binary_expression":
            op = self.SIGNS.get(self.text(self.part(n, "operator")), self.text(self.part(n, "operator")))
            if op in ("and", "or"):
                return binary(op, self.test(self.part(n, "left"), True), self.test(self.part(n, "right"), True))
        text = self.say(n)
        if n.type not in ("true", "false", "boolean_literal") and (not isinstance(text, Phrase) or text.key in NAMING):
            name = self.called(n)[1] if n.type in self.CALLS else n
            text = text.parts[0] if isinstance(text, Phrase) and text.key == "{0}, if available" else text
            return P("{0} is true" if YES_OR_NO.match(re.split(r"\W", self.text(name))[-1]) else self.TRUTH, text)
        return holds(text)

    def choose(self, test, a, b):
        return P("{0} if {1}, otherwise {2}", closed(whether(self.side(a))), self.test(test), whether(self.side(b)))

    def say_ternary_expression(self, n):
        return self.choose(self.part(n, "condition"), self.part(n, "consequence"), self.part(n, "alternative"))

    say_conditional_expression = say_ternary_expression

    def say_assignment_expression(self, n):
        return P("{0} (now set to {1})", self.say(self.part(n, "left")), self.assigned(n))

    say_augmented_assignment_expression = say_assignment_expression

    def assigned(self, n):
        op = self.text(self.part(n, "operator"))[:-1] if self.part(n, "operator") else ""
        value = self.value(self.part(n, "right"))
        return binary(self.SIGNS.get(op, op), self.say(self.part(n, "left")), value) if op else value

    def step_of_change(self, n):
        """What x++ or --x does, and whether the old value is the one used."""
        word = "increase {0} by one" if "++" in (self.text(n.children[0]), self.text(n.children[-1])) else "decrease {0} by one"
        return Act(word, self.say(self.kids(n)[0])), n.children[0].is_named

    def say_update_expression(self, n):
        act, after = self.step_of_change(n)
        words = ("{0}, which then goes up by one", "{0} after adding one") if "in" in act.key[:2] else ("{0}, which then goes down by one", "{0} after taking away one")
        return P(words[0] if after else words[1], *act.parts)

    def cast(self, value, type_):
        return P("{0} converted to {1}", *fitted("{0} converted to {1}", (value, type_)))

    def available(self, optional, build, on):
        """a?.b?.c: "c of a’s b, if available" says it once, at the end."""
        if isinstance(on, Phrase) and on.key == "{0}, if available":
            on, optional = on.parts[0], True
        return P("{0}, if available", build(on)) if optional else build(on)

    # ---- Long groups and lists ----
    def group(self, n, kind, entries, say, rows=None):
        """A group or list written out. A long one gets a row for each entry; a long list of plain values is counted."""
        simple = kind != "group" and all(e.type in self.PLAIN or e.type in self.TEXTS and self.lines(e) == 1 for e in entries)
        if len(entries) > 6 and simple:
            return P("a list of {0} values, starting with {1}", len(entries), listed(say(e) for e in entries[:3]))
        if len(entries) > 1 and self.lines(n) >= 3 and (len(entries) > 6 or any(self.lines(e) > 1 for e in entries) or n.end_byte - n.start_byte > 240):
            self.r.apart(n, rows or (lambda steps: self.entries(entries, say, steps, kind)))
            return P("a group with {0} entries, listed below" if kind == "group" else "a list of {0} entries, listed below", len(entries))
        return grouped(kind, [P("({0})", say(e)) if e.type in self.COMPOUND else say(e) for e in entries])

    def entries(self, entries, say, steps, kind):
        with steps.inside():
            for e in entries:
                text = say(e)
                steps.add("Prepare", text if kind == "group" else P("Entry: {0}", text), e)

    # ---- Calls ----
    def called(self, n):
        """(what it is called on or None, node of its name, nodes of the values) of a call."""
        raise NotImplementedError

    def known(self, on, dotted, name, args, effect):
        """The everyday sentence for a call everyone knows, if there is one."""
        tables = [(self.KNOWN, dotted, [])]
        if on is not None and name not in self.own_names:
            tables.append((self.KNOWN_ON, name, [on]))
        for table, key, first in tables:
            for count in (len(args), None):
                words = table.get((key, count))
                if words and (effect or not words[0].isupper()) and (count is not None or args):
                    values = [self.value(args[0])] if words[0].isupper() and len(args) == 1 else self.values(args)
                    values = [*first, *(values if count is not None else [listed(values)])]
                    values = fitted(words, values)
                    return Act(words[0].lower() + words[1:], *values) if words[0].isupper() else P(words, *values)
        return None

    def values(self, args):
        """The values handed over in a call. One that has "plus", "and" or "or" in it needs brackets."""
        texts = [self.bracketed(a) for a in args]
        # One text or small function that ends the sentence is clear without them.
        inner = texts[0].parts[0] if len(texts) == 1 and getattr(texts[0], "key", "") == "({0})" else None
        return [inner] if getattr(inner, "key", "") in (*FUNCTIONS, "the text {0}") else texts

    def bracketed(self, n):
        """A value in the middle of a sentence: "(a plus b)", so that the words around it cannot be taken for part of it."""
        inner, text = n, self.value(n)
        while inner.type in ("parenthesized_expression", "argument") and self.kids(inner):
            inner = self.kids(inner)[-1]
        key = getattr(text, "key", "")
        return P("({0})", text) if key != "({0})" and (inner.type in self.COMPOUND and " " in text or key.startswith("{0}, then ")) else text

    def unusual(self, a):
        """A value handed over by name or unpacked: then the everyday sentences do not fit."""
        return False

    def call(self, n, effect=False):
        links, at = [], n
        while at and at.type in self.CALLS:
            on, name, args = self.called(at)
            links.append((name, args))
            at = on
        links.reverse()
        base = at
        on = self.side(base) if base else None
        left = []
        for i, (name, args) in enumerate(links):
            word = re.sub(r"<.*", "", self.text(name), flags=re.S)
            if not left and not any(map(self.unusual, args)):
                dotted = f"{self.text(base)}.{word}" if not i and base is not None else word if not i else None
                found = self.known(on, dotted, word, args, effect and i == len(links) - 1)
                if found is not None:
                    on = found
                    continue
            if not i and base is None and self.creates(name):
                on = new(self.word(name), self.values(args))
                continue
            left.append((name, args))
        if not left:
            return on
        if len(left) > 2 and self.r.span(left[-1][0])[0] - self.r.span(left[0][0])[0] > 2:
            if on is None:
                name, args = left.pop(0)
                on = call(self.word(name), None, self.values(args))
            self.r.apart((self.r.span(left[0][0])[0] - 1, self.r.span(n)[1] + 1), lambda steps: self.links(left, steps))
            words = "the result of {0} calls in a row on {1}, listed below"
            return Act("make {0} calls in a row on {1}, listed below", len(left), on) if effect else P(words, len(left), on)
        name, args = left[0]
        text = call(self.word(name), on, self.values(args))
        for name, args in left[1:]:
            text = self.follow(text, name, args)
        return text

    def follow(self, text, name, args):
        """One more call on what the calls before it gave."""
        return P("{0}, then {1}", closed(text, FUNCTIONS), self.link(name, args))

    def creates(self, name):
        """Whether calling this makes a new object (Python, Kotlin and others have no word for it)."""
        return False

    def word(self, name):
        return self.text(name)

    def link(self, name, args):
        return P("{0} with {1}", self.word(name), listed(self.values(args))) if args else self.word(name)

    def links(self, left, steps):
        with steps.inside():
            for i, (name, args) in enumerate(left):
                first, last = self.r.span(name)[0], self.r.span(args[-1] if args else name)[1]
                if i + 1 < len(left):  # types written between two calls belong to the first
                    last = max(last, self.r.span(left[i + 1][0])[0] - 1)
                steps.add("Action", self.link_step(i, name, args), (first, last))

    def link_step(self, i, name, args):
        values = listed(self.values(args))
        words = ("Then call {0} with {1}" if values else "Then call {0}") if i else "Call {0} with {1}" if values else "Call {0}"
        return P(words, *filter(None, (self.word(name), values)))

    # ---- Functions as values ----
    def small(self, n, params, body):
        """A function written inside a statement. Its steps, if it has any, follow below the statement."""
        given = listed(params)
        if body.type in ("assignment_expression", "augmented_assignment_expression") and given:
            return P("a small function: given {0}, it does this: {1}", given, inside(self.change(body)))
        if body.type not in self.BLOCKS:
            result = self.value(body)
            return P("a small function: given {0}, it gives {1}", given, result) if given else P("a small function that gives {0}", result)
        if not self.kids(body):
            return P("a function that does nothing")
        self.r.apart(body, lambda steps: self.inline(n, given, body, steps))
        return P("a function given {0}, shown below", given) if given else P("a function, shown below")

    def inline(self, n, given, body, steps):
        label = P("The function given {0}", given) if given else P("The function used here")
        steps.add("Function", label, (self.r.span(body)[0], self.r.span(body)[1]), body)
        name, steps.name, places, self.places = steps.name, P("this function"), self.places, []
        with steps.inside(label):
            self.block(body, steps)
        steps.name, self.places = name, places

    # ---- Statements ----
    def simple(self, n, values, steps):
        """A statement that is one value, change or call."""
        steps.add("Action", self.done(values[0]) if len(values) == 1 else as_step(listed(self.say(v) for v in values)), n)

    def done(self, e):
        """What a value worked out for its effect does."""
        if e.type == "parenthesized_expression" and self.kids(e):
            return self.done(self.kids(e)[0])
        if e.type in ("assignment_expression", "augmented_assignment_expression"):
            return self.change(e)
        if e.type == "update_expression":
            return capital(self.step_of_change(e)[0])
        if e.type in self.CALLS:
            return as_step(self.chained(self.call(e, True)))
        return as_step(self.say(e))

    def chained(self, text):
        """ "the result of calling a, then b" as something done: "Call a, then b"."""
        if isinstance(text, Phrase) and text.key in ("{0}, then {1}", *self.AFTER):
            return Act(text.key, as_step(self.chained(text.parts[0])), text.parts[1])
        return text

    def change(self, e):
        op = self.text(self.part(e, "operator"))[:-1] if self.part(e, "operator") else ""
        op = self.SIGNS.get(op, op)
        right = self.part(e, "right")
        targets = [self.part(e, "left")]
        while not op and right.type == "assignment_expression" and self.text(self.part(right, "operator") or right.children[1]) == "=":
            targets.append(self.part(right, "left"))
            right = self.part(right, "right")
        return assign(op or "=", listed(self.say(t) for t in targets), self.side(right) if op else self.value(right))

    def step_expression_statement(self, n, steps):
        kids = self.kids(n)
        self.simple(n, kids, steps) if kids else None

    def step_empty_statement(self, n, steps):
        self.r.cover(*self.r.span(n))

    def block(self, n, steps, skip=None):
        """The steps of a block, or of the single statement that stands in its place."""
        super().block(n, steps, skip) if n.type in self.BLOCKS or n.is_error else self.step(n, steps)

    def block_of(self, n, steps):
        """Everything directly inside a node, whatever kind it is."""
        Rules.block(self, n, steps)

    def step_block(self, n, steps):
        self.block(n, steps)

    @contextmanager
    def place(self, kind):
        self.places.append(kind)
        try:
            yield
        finally:
            self.places.pop()

    def body(self, label, body, steps, kind=None):
        with steps.inside(label):
            if body.type in self.BLOCKS and not self.kids(body) and not self.cut:
                return steps.add("Prepare", P("Do nothing here"), body)
            if kind:
                with self.place(kind):
                    self.block(body, steps)
            else:
                self.block(body, steps)

    def step_if_statement(self, n, steps, before=None):
        label = P("If {0}", self.test(self.part(n, "condition")))
        body = self.part(n, "consequence", "body")
        steps.add("Check", label, n, body)
        self.body(label, body, steps)
        self.otherwise(self.part(n, "alternative"), steps)

    def otherwise(self, n, steps):
        while n:
            at = n
            if n.type == "else_clause":
                n = self.kids(n)[0] if self.kids(n) else None
                if n is None:
                    return self.r.cover(*self.r.span(at))
            if n.type == "if_statement":
                label = P("Otherwise, if {0}", self.test(self.part(n, "condition")))
                body = self.part(n, "consequence")
                steps.add("Else", label, at, body, test=True)
                self.body(label, body, steps)
                n = self.part(n, "alternative")
            else:
                label = P("Otherwise")
                steps.add("Else", label, at, n)
                return self.body(label, n, steps)

    def step_while_statement(self, n, steps):
        test, body = self.part(n, "condition"), self.part(n, "body")
        forever = self.text(test).strip("() ") in ("true", "1")
        label = P("Repeat forever") if forever else P("Repeat while {0}", self.test(test))
        steps.add("Loop", label, n, body)
        self.body(label, body, steps, "loop")

    def step_do_statement(self, n, steps):
        body, test = self.part(n, "body"), self.part(n, "condition")
        label = P("Do the following, then repeat while {0}", self.test(test))
        steps.add("Loop", label, n, body)
        self.r.cover(self.r.span(body)[1], self.r.span(test)[1])
        self.body(label, body, steps, "loop")

    def loop(self, n, start, test, after, body, steps):
        """for (start; test; after): every part may be missing."""
        parts = [P("Start with {0}", listed(start)) if start else None, P("Repeat while {0}", self.test(test)) if test else P("Repeat forever"),
                 P("After each round, {0}", listed(after)) if after else None]
        label = sentences(*parts)
        steps.add("Loop", label, n, body)
        self.body(label, body, steps, "loop")

    def after_round(self, nodes):
        return [lower(d) if isinstance(d := self.done(c), Phrase) else d for c in nodes]

    def each(self, n, name, of, body, steps, words="For each {0} in {1}"):
        label = P(words, name, self.say(of))
        steps.add("Loop", label, n, body)
        self.body(label, body, steps, "loop")

    def step_return_statement(self, n, steps):
        values = self.kids(n)
        steps.add("Return", P("Return {0}", self.value(values[0])) if values else P("Leave this function"), n)

    def named_place(self, n):
        return next((c for c in self.kids(n) if c.type in ("identifier", "statement_identifier")), None)

    def step_break_statement(self, n, steps):
        label = self.named_place(n)
        steps.add("Exit", P("Leave the {0} loop", self.text(label)) if label else P("Leave this case") if self.places[-1:] == ["choice"] else P("Leave the loop"), n)

    def step_continue_statement(self, n, steps):
        label = self.named_place(n)
        steps.add("Exit", P("Skip to the next round of the {0} loop", self.text(label)) if label else P("Skip to the next loop round"), n)

    def raises(self, value, steps):
        """In a guarded block the error goes to the handling below it, otherwise it ends the function."""
        if "try" in self.places:
            return sentences(P("Raise {0}", value), P("Look for a matching catch here before leaving the function"))
        return P("Stop {0} and raise {1}", steps.name, value)

    def step_throw_statement(self, n, steps):
        values = self.kids(n)
        steps.add("Exit", self.raises(self.say(values[0]), steps) if values else P("Rethrow the current exception"), n)

    def step_labeled_statement(self, n, steps):
        label, inner = self.part(n, "label") or self.kids(n)[0], self.kids(n)[-1]
        steps.add("Prepare", P("The part below is called {0}", self.text(label)), n, inner)
        self.block(inner, steps)

    def guarded(self, n, body, steps, opened=(), handled=True):
        """The start of try: what is opened for it and its body."""
        steps.add("Try", P("Try the following steps, using {0} and closing it afterwards", listed(opened)) if opened else P("Try the following steps"), n, body)
        self.body(None, body, steps, "try" if handled else None)

    def caught(self, n, body, steps, kinds=None, name=None, only=None):
        error = kinds or P("an error")
        label = P("If the preceding steps raise {0} (called {1}), handle it here", error, name) if name else P("If the preceding steps raise {0}, handle it here", error)
        if only:
            label = P("{0}, but only if {1}", label, only)
        steps.add("Catch", label, n, body)
        self.body(label, body, steps)

    def finish(self, n, body, steps):
        steps.add("Prepare", P("Whatever happened above, finish with these steps"), n, body)
        self.body(None, body, steps)

    def either(self, parts):
        text, *more = parts
        for p in more:
            text = P("{0} or {1}", text, p)
        return text

    def choice(self, n, value, body, steps):
        steps.add("Branch", P("Choose a case using {0}", value), n, body)

    ENDS = ("break_statement", "return_statement", "throw_statement", "continue_statement", "goto_statement", "yield_statement")

    def case(self, n, label, statements, steps, goes_on=False):
        """One case and its steps. `goes_on`: the language continues into the next case when nothing stops it."""
        first = statements[0] if statements else None
        steps.add("Case", label, n, first)
        with steps.inside(label), self.place("choice"):
            for s in statements:
                self.step(s, steps)
            last = statements[-1] if statements else None
            while last is not None and last.type in self.BLOCKS and self.kids(last):
                last = self.kids(last)[-1]
            if goes_on and last is not None and last.type not in self.ENDS:
                steps.add("Exit", P("Go on into the next case"), (self.r.span(last)[1],) * 2)

    # ---- Definitions ----
    def remark(self, n):
        """The comment directly above a definition, without its decoration."""
        parts, at, row = [], n.prev_sibling, n.start_point.row
        while at and "comment" in at.type and at.end_point.row - (0 if at.end_point.column else 1) >= row - 1:
            parts.insert(0, self.text(at))
            row, at = at.start_point.row, at.prev_sibling
            if at and at.end_point.row == row:
                break  # it belongs to the code on its own line
        return self.clean("\n".join(parts))

    def clean(self, text):
        if summary := re.search(r"<summary>(.*?)</summary>", text, re.S):
            text = re.sub(r"""<(?:see|seealso|paramref|typeparamref)\s+\w+=["'](?:\w:)?([^"']*)["']\s*/>""", r"\1", summary[1])
        lines = []
        for line in text.split("\n"):
            line = re.sub(r"^\s*(?:/\*+!?|\*+/|\*(?!\*)|//+[!/]?|#+!?|--+|;+)", "", re.sub(r"\*+/\s*$", "", line)).strip()
            if re.match(r"[@\\]\w+", line):
                break
            lines.append(line)
        text = re.sub(r"\{@\w+\s+([^}]*)\}", r"\1", " ".join(l for l in lines if l))
        text = " ".join(re.sub(r"</?(?:p|b|i|em|strong|code|pre|ul|li|ol|br|see|c|para|a)\b[^>]*>", " ", text).split())
        return text if any(c.isalpha() for c in text) and not re.search(r"Copyright|ORIGINAL SOFTWARE|SPDX-|eslint|@ts-", text) else None

    def make(self, n, name, params, body, signature=None, start=False, types=None, header=None, usr=None, gives=True):
        """The record of one function, with the steps of its body. `params` are words, `types` {name: type}."""
        full = f"{self.owner_name}.{name}" if self.owner_name else name
        steps = Steps(self.r, full, self.owner)
        places, self.places = self.places, []
        if body.type in self.BLOCKS or body.is_error:
            self.block(body, steps)
        elif gives:
            steps.add("Return", P("Return {0}", self.value(body)), body)
        else:  # a single value worked out for its effect
            self.simple(body, [body], steps)
        self.places = places
        record = self.r.function(full, n, steps, params, signature, self.remark(n), self.owner, header or body, start, usr)
        self.separate.add(n.id)
        self.separate.add(body.id)
        self.trace(body, record, dict(types or {}))
        return record

    @contextmanager
    def inside_class(self, name, usr, bases):
        kept = self.owner, self.owner_name, self.bases
        self.owner, self.owner_name, self.bases = usr, name, bases
        self.around.append(name)
        try:
            yield
        finally:
            self.around.pop()
            self.owner, self.owner_name, self.bases = kept

    def block_of_file(self, root, steps, runs=False, start=False):
        """Everything at the top of the file. `runs`: the language carries out what stands there."""
        Rules.block(self, root, steps)
        self.r.runs = runs
        if steps.rows:
            self.trace(root, self.r.top(steps, runs, start), {})

    # ---- Links between functions ----
    def declares(self, n):
        """(name, type) for every variable this node declares with a type that is written there."""
        return ()

    def type_of(self, n, env):
        """The class of the thing a function is called on, when the source says so."""
        if n.type == "parenthesized_expression" and self.kids(n):
            return self.type_of(self.kids(n)[0], env)
        if n.type in self.SELF:
            return self.owner_name
        if n.type in self.NEW:
            return self.plain_name(self.text(self.part(n, "type", "constructor")))
        if n.type in self.CALLS:
            on, name, _ = self.called(n)
            return self.returns.get(self.text(name)) if not on or on.type in self.SELF else None
        text = self.text(n)
        for kind in self.SELF:
            text = re.sub(rf"^{kind}(?:\.|->)", "", text)
        if text in env or text in self.fields.get(self.owner_name, {}):
            return env.get(text) or self.fields.get(self.owner_name, {}).get(text)
        return text if re.fullmatch(r"[A-Za-z_]\w*", text) and (text in self.imports or text[:1].isupper()) else None

    def wanted(self, n, env):
        """(name shown, names it may stand for, how many values) of a call or of a new object."""
        if n.type in self.NEW:
            kind = self.plain_name(self.text(self.part(n, "type", "constructor") or n))
            args = self.part(n, "arguments")
            return kind, [f"{kind}.{self.CONSTRUCTOR or kind}"] if kind else [], len(self.kids(args)) if args else 0
        on, name, args = self.called(n)
        name = re.sub(r"<.*", "", self.text(name), flags=re.S)
        if on is None:
            names = [f"{c}.{name}" for c in reversed(self.around)] if not self.SCOPED else []
            return name, [*names, name], len(args)
        if self.text(on) in ("super", "base", "super()"):
            return name, [f"{b}.{name}" for b in self.bases], len(args)
        kind = self.type_of(on, env)
        module = self.imports.get(self.text(on))
        return name, [f"{kind}.{name}", *([name] if module else [])] if kind else [], len(args)

    def trace(self, body, record, env):
        """Calls made in this body, and the fields of its own object that it uses."""
        stack, calls, used = [body], [], set()
        while stack:
            n = stack.pop()
            if n.id in self.separate and n != body:
                continue
            if n.type in self.CALLS or n.type in self.NEW:
                calls.append(n)
            for name, kind in self.declares(n):
                env.setdefault(name, self.plain_name(kind) if kind else None)
            used.update(self.own_fields(n))
            stack.extend(reversed(n.named_children))
        seen = set()
        for n in calls:
            try:
                name, names, count = self.wanted(n, env)
            except self.FAILURES as e:
                self.failed(n, e)  # it must not stop the rest of the file, and it must not go unseen
                continue
            line = self.r.span(n)[0]
            if not name or not re.fullmatch(r"[\w$@~#.]+", name) or (name, line) in seen:
                continue
            seen.add((name, line))
            source = next((self.imports[k] for k in (names[0].split(".")[0] if names else "", name) if k in self.imports), None)
            names = [".".join([self.real.get(first, first), *rest]) for first, *rest in (w.split(".") for w in names)]
            entry = dict(name=name, line=line, usr=None, wanted=names, args=count)
            if source:
                entry["from"] = source
            elif self.SCOPED:
                entry["near"] = True
            record["calls"].append(entry)
        if record["owner"]:
            record["fieldRefs"] = sorted(f"{record['owner']}.{f}" for f in used)

    def own_fields(self, n):
        return ()
