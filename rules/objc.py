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
"""Objective-C: everything of C (rules/c.py), and on top of it classes, messages, literals, blocks and the @ words.

Words of Apple's that the parser stumbles over (NS_ENUM, NS_SWIFT_NAME …) are hidden from it or written as plain C of
the same length; what such a word means for a reader is said where it stands."""
import re
from analyze_code import Steps, row
from phrases import CALLS, OPPOSITE, UNARY, P, Act, Phrase, THIS, apart, as_step, call, closed, code, grouped, listed, new, q, set_to
from rules.c import C, KNOWN
from rules.common import Common
from rules.switches import Switches

# Words for the compiler, with their values. What they mean is said for those in MEANT.
HIDDEN = (r"NS_ASSUME_NONNULL_BEGIN|NS_ASSUME_NONNULL_END|NS_HEADER_AUDIT_BEGIN|NS_HEADER_AUDIT_END|NS_DESIGNATED_INITIALIZER|NS_UNAVAILABLE|NS_REFINED_FOR_SWIFT|NS_NOESCAPE|"
          r"NS_REQUIRES_NIL_TERMINATION|NS_REQUIRES_SUPER|NS_SWIFT_UI_ACTOR|NS_SWIFT_SENDABLE|NS_SWIFT_NONSENDABLE|NS_SWIFT_NONISOLATED|NS_SWIFT_ASYNC_NAME|NS_SWIFT_DISABLE_ASYNC|NS_SWIFT_NAME|NS_SWIFT_UNAVAILABLE|NS_FORMAT_FUNCTION|NS_FORMAT_ARGUMENT|"
          r"NS_AVAILABLE_IOS|NS_AVAILABLE_MAC|NS_AVAILABLE|NS_DEPRECATED_IOS|NS_DEPRECATED_MAC|NS_DEPRECATED|NS_CLASS_AVAILABLE_IOS|NS_CLASS_AVAILABLE|API_AVAILABLE|API_UNAVAILABLE|"
          r"API_DEPRECATED_WITH_REPLACEMENT|API_DEPRECATED|API_TO_BE_DEPRECATED|DEPRECATED_MSG_ATTRIBUTE|DEPRECATED_ATTRIBUTE|__deprecated_msg|__deprecated|NS_RETURNS_RETAINED|"
          r"NS_RETURNS_NOT_RETAINED|NS_RETURNS_INNER_POINTER|CF_RETURNS_RETAINED|CF_RETURNS_NOT_RETAINED|UI_APPEARANCE_SELECTOR|NS_TYPED_EXTENSIBLE_ENUM|NS_TYPED_ENUM|NS_STRING_ENUM|NS_EXTENSIBLE_STRING_ENUM|"
          r"IBOutletCollection|IBOutlet|IBInspectable|IB_DESIGNABLE|__unused")
SKIPPED = rb"""(?P<skip>//[^\n]*|/\*.*?(?:\*/|\Z)|"(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*'|^[ \t]*\#(?:\\\n|[^\n])*)"""
WORDS_FOR_COMPILER = re.compile(SKIPPED + rb"|(?<!\w)(?P<word>" + HIDDEN.encode() + rb")(?!\w)(?P<given>[ \t]*\((?:[^()\"\n]|\"[^\"\n]*\"|\((?:[^()\"\n]|\"[^\"\n]*\"|\([^()\n]*\))*\))*\))?"
                                rb"|(?<!\w)(?P<out>FOUNDATION_EXPORT|FOUNDATION_EXTERN|UIKIT_EXTERN|APPKIT_EXTERN|OBJC_EXPORT)(?!\w)"
                                rb"|(?<!\w)(?P<enum>typedef\s+(?P<macro>NS_ENUM|NS_OPTIONS|NS_CLOSED_ENUM|NS_ERROR_ENUM|CF_ENUM|CF_OPTIONS|CF_CLOSED_ENUM)\s*\(\s*(?P<a>\w+)\s*,\s*(?P<b>\w+)\s*\))", re.S | re.M)

# Messages everyone meets: what they are called -> sentence. {0} is who gets the message; a capital marks something done.
SENT = {
    "addObject:": "Add {1} to {0}", "addObjectsFromArray:": "Put everything in {1} into {0}", "removeObject:": "Remove {1} from {0}", "removeAllObjects": "Empty {0}",
    "removeObjectForKey:": "Remove the entry at {1} from {0}", "removeObjectAtIndex:": "take item {1} out of {0}", "removeLastObject": "take the last item out of {0}",
    "setObject:forKey:": "Set the entry at {2} in {0} to {1}", "insertObject:atIndex:": "Put {1} into {0} at position {2}",
    "objectForKey:": "the entry at {1} in {0}", "objectAtIndex:": "the entry at {1} in {0}", "count": "the number of items in {0}",
    "containsObject:": "{0} contains {1}", "containsString:": "{0} contains {1}", "hasPrefix:": "{0} starts with {1}", "hasSuffix:": "{0} ends with {1}",
    "isEqualToString:": "{0} has the same value as {1}", "isEqual:": "{0} has the same value as {1}", "isKindOfClass:": "{0} is a kind of {1}", "isMemberOfClass:": "{0} is exactly of the type {1}",
    "respondsToSelector:": "{0} can respond to {1}", "conformsToProtocol:": "{0} offers what {1} asks for",
    "uppercaseString": "{0} in capitals", "lowercaseString": "{0} in lower case", "copy": "a copy of {0}", "mutableCopy": "a copy of {0} that can be changed",
    "intValue": "the whole number in {0}", "integerValue": "the whole number in {0}", "doubleValue": "{0} as a number", "floatValue": "{0} as a number",
    "componentsSeparatedByString:": "{0} split at each {1}", "componentsJoinedByString:": "the items of {0} joined with {1}",
    "stringByReplacingOccurrencesOfString:withString:": "{0} with {1} replaced by {2}", "class": "the class of {0}",
}
NOT_ABLE = {"{0} can respond to {1}": "{0} cannot respond to {1}", "{0} offers what {1} asks for": "{0} does not offer what {1} asks for",
            "{0} is exactly of the type {1}": "{0} is not exactly of the type {1}", "the system is new enough for {0}": "the system is not new enough for {0}"}
NOT_ABLE |= {b: a for a, b in NOT_ABLE.items()}
EMPTY = {"NSArray": "list", "NSMutableArray": "list", "NSDictionary": "group", "NSMutableDictionary": "group", "NSSet": "set", "NSMutableSet": "set"}
MAKERS = ("array", "dictionary", "set")
MARKS = re.compile(r"%(?:%|@|l{0,2}[diu]|z[du]|s)|(%)")  # places in a text that take a value as it is; any other % mark changes it
MISREAD = re.compile(r"\s*(?:@(?:property|interface|implementation|end)\b|[-+]\s*\([\w\s*<>,^()]*\)\s*\w+\s*(?::|;|\{|$))")
PRIMITIVE = re.compile(r"(?:const )?(?:unsigned |signed )?(?:void|char|short|int|long|float|double|BOOL|bool|unichar|size_t|u?int\d+_t|NSInteger|NSUInteger|CG\w+|CF\w+|SEL|unsigned|signed)\b")


class ObjC(C):
    DEFINITIONS = ("function_definition", "class_implementation", "class_interface", "protocol_declaration", "method_definition")
    CALLS = ("call_expression", "message_expression")
    NOTHING = ("null",)
    COMPOUND = (*C.COMPOUND, "block_literal")
    PLAIN = (*C.PLAIN, "at_expression")
    KNOWN = {**KNOWN, ("NSStringFromClass", 1): "the name of {0}", ("NSStringFromSelector", 1): "the name of the message {0}", ("dispatch_get_main_queue", 0): "the main thread"}

    def __init__(self, reading):
        super().__init__(reading)
        self.types = {}  # class -> (node, its fields, what it builds on)
        self.made = {}  # class -> usr
        self.options = set()  # sets of choices that can be combined
        self.marked = {}  # line -> words for the compiler that stood there
        self.variables = []  # names of the values of the method being read
        self.in_shortcut = False  # reading what a #define stands for
        read = self.text
        # FOUNDATION_EXPORT and its like stand where the parser was given "extern".
        self.text = lambda n: "extern" if n is not None and not isinstance(n, tuple) and n.type == "storage_class_specifier" and read(n).isupper() else read(n)

    # ---- Looking at nodes ----
    def cls(self, n):
        return next((self.text(c) for c in n.children if c.type == "identifier"), None)

    def broken(self, n):
        return any(c.is_error or c.is_missing for c in n.children)

    def is_nothing(self, n):
        return n.type == "null" or n.type == "identifier" and self.text(n) in ("nil", "Nil")

    # ---- Values ----
    def say_identifier(self, n):
        name = self.text(n)
        if name == "self":
            return THIS
        if name == "super":
            return P("the class this one is based on")
        if name in ("YES", "NO"):
            return P("true" if name == "YES" else "false")
        if name in ("nil", "Nil"):
            return P("nothing (null)")
        if name.startswith("_") and name in self.fields.get(self.owner_name, {}) and name not in self.variables:
            return P("this object’s {0}", name)
        return name

    def say_at_expression(self, n):
        kids = self.kids(n)
        if len(kids) != 1 or self.broken(n):
            return self.r.unknown(n)
        inner = kids[0]
        if inner.type == "call_expression" and self.text(self.part(inner, "function")) == "protocol":
            return P("the type {0}", self.text(self.part(inner, "arguments")).strip("() "))
        return self.say(inner)

    def say_array_literal(self, n):
        if self.broken(n):
            return self.r.unknown(n)
        return self.group(n, "list", self.kids(n), self.value)

    def say_dictionary_literal(self, n):
        pairs = self.kids(n)
        if self.broken(n) or any(p.type != "dictionary_pair" or len(self.kids(p)) != 2 for p in pairs):
            return self.r.unknown(n)
        return self.group(n, "group", pairs, lambda p: set_to(self.bracketed(self.kids(p)[0]), self.value(self.kids(p)[1])))

    def say_selector_expression(self, n):
        found = re.fullmatch(r"@selector\s*\(\s*([\w:]+)\s*\)", self.text(n))
        return P("the message called {0}", found[1]) if found else self.r.unknown(n)

    def say_encode_expression(self, n):
        return P("the short code for the type {0}", self.text(n)[self.text(n).find("(") + 1 : -1].strip())

    def say_available_expression(self, n):
        found = re.fullmatch(r"(?:@available|__builtin_available)\s*\((.*?)(?:,\s*\*\s*)?\)", self.text(n), re.S)
        return P("the system is new enough for {0}", " ".join(found[1].split())) if found else self.r.unknown(n)

    def say_cast_expression(self, n):
        value, kind = self.part(n, "value"), self.part(n, "type")
        if value is None or kind is None:
            return self.r.unknown(n)
        words = self.text(kind).split()
        text = self.cast(self.side(value), self.object_kind(" ".join(w for w in words if not w.startswith("__bridge"))))
        if "__bridge_retained" in words:
            return P("{0}, which must then be released by hand", text)
        return P("{0}, which is then released automatically", text) if "__bridge_transfer" in words else text

    def say_conditional_expression(self, n):
        a, b, c = (self.part(n, x) for x in ("condition", "consequence", "alternative"))
        if a is None or c is None:
            return self.r.unknown(n)
        if b is None:  # a ?: b
            return P("{0} or, if that is zero or nothing, {1}", closed(self.side(a)), self.side(c))
        return self.choose(a, b, c)

    def say_block_literal(self, n):
        body = self.first(n, "compound_statement")
        if body is None:
            return self.r.unknown(n)
        given = self.first(n, "parameter_list")
        head = self.first(n, "type_name")
        if given is None and head is not None:
            stack = [head]
            while stack and given is None:
                at = stack.pop()
                given = self.part(at, "parameters")
                stack.extend(at.named_children)
        return self.small(n, self.params(given), body)

    def say_binary_expression(self, n):
        a, b, op = self.part(n, "left"), self.part(n, "right"), self.text(self.part(n, "operator"))
        if a is None or b is None:
            return self.r.unknown(n)
        if op in ("==", "!=") and (self.is_nothing(a) or self.is_nothing(b)):
            return P("{0} is set" if op == "!=" else "{0} is not set", self.side(a if self.is_nothing(b) else b))
        return super().say_binary_expression(n)

    def no(self, text):
        if isinstance(text, Phrase) and text.key in NOT_ABLE:
            return P(NOT_ABLE[text.key], *text.parts)
        return super().no(text)

    def say_unary_expression(self, n):
        value = self.part(n, "argument")
        if value is not None and self.text(self.part(n, "operator")) == "!":
            while value.type == "parenthesized_expression" and self.kids(value):
                value = self.kids(value)[0]
            if value.type in ("message_expression", "available_expression"):
                kept = len(self.r.later)
                text = self.say(value)
                if isinstance(text, Phrase) and (text.key in NOT_ABLE or text.key in OPPOSITE):
                    return self.no(text)
                del self.r.later[kept:]  # it is put into words once more
        return super().say_unary_expression(n)

    def value(self, n):
        text = super().value(n)
        return P("whether {0}", text) if isinstance(text, Phrase) and text.key in NOT_ABLE else text

    def bracketed(self, n):
        text = super().bracketed(n)
        return P("({0})", text) if n.type == "conditional_expression" and getattr(text, "key", "") == "{0} or, if that is zero or nothing, {1}" else text

    def side(self, n):
        text = super().side(n)  # "a and b with every bit flipped" would not say which of the two is flipped
        return P("({0})", text) if getattr(text, "key", "") == UNARY["~"] else text

    def with_type(self, n, d):
        name, kind = super().with_type(n, d)
        return name, self.object_kind(kind)

    def object_kind(self, kind):
        """Every object is held through a pointer, so its star says nothing."""
        if type(kind) is str and kind.endswith(" *") and not kind.endswith("**") and re.match(r"(?:const |__\w+ )*[A-Z]", kind) and not PRIMITIVE.match(kind):
            return kind[:-2]
        return kind

    def say_va_arg_expression(self, n):
        kind = self.first(n, "type_descriptor")
        if kind is None or self.broken(n):
            return self.r.unknown(n)
        return P("the next further value, taken as {0}", " ".join(self.text(kind).split()))

    def say_generic_specifier(self, n):
        """Name<Types> as who gets a message: the types change nothing that happens."""
        name = self.first(n, "type_identifier")
        return self.text(name) if name is not None else self.r.unknown(n)

    # ---- Messages ----
    def message(self, n):
        """(receiver node, the method's whole name, its parts' nodes, values) or nothing when it is damaged."""
        on = self.part(n, "receiver")
        parts = n.children_by_field_name("method")
        if on is None or not parts or self.broken(n):
            return None
        name, args, colons = "", [], 0
        for c in n.children:
            if c.type == ":":
                name, colons = name + ":", colons + 1
            elif c in parts:
                name += self.text(c)
            elif c.is_named and c != on and "comment" not in c.type:
                args.append(c)
        return (on, name, parts, args) if len(args) >= colons else None

    def called(self, n):
        if n.type == "message_expression":
            on, _, parts, args = self.message(n) or (None, "", [n], [])
            return on, parts[0], args
        f, args = self.part(n, "function"), self.kids(self.part(n, "arguments"))
        while f.type == "parenthesized_expression" and self.kids(f) and self.kids(f)[0].type in ("identifier", "field_expression"):
            f = self.kids(f)[0]
        return None, f, args

    def word(self, name):
        return self.text(name) if name.type in ("identifier", "field_identifier") else self.side(name)

    def say_message_expression(self, n):
        return self.send(n)

    def allocated(self, n):
        """The class of [Name alloc], or nothing."""
        found = self.message(n) if n.type == "message_expression" else None
        return found[0] if found and found[1] == "alloc" else None

    def class_word(self, n):
        """What is being made: the class named, or this one."""
        if n.type == "identifier" and self.text(n)[:1].isupper():
            return self.text(n)
        if n.type == "identifier" and self.text(n) == "self" or re.fullmatch(r"\[\s*self\s+class\s*\]", self.text(n)):
            return P("object of this class")
        return None

    def named_class(self, n):
        """[Name class], where only the class itself can be meant."""
        found = self.message(n) if n.type == "message_expression" else None
        return self.text(found[0]) if found and found[1] == "class" and found[0].type == "identifier" and self.text(found[0])[:1].isupper() else None

    def argument(self, n, part):
        """A value of a message. &error after "error:" is where a problem is reported."""
        if part.endswith("rror") and n.type == "pointer_expression" and self.text(n).startswith("&") and self.part(n, "argument") is not None:
            return P("{0}, which receives any error", self.bracketed(self.part(n, "argument")))
        return apart(self.bracketed(n))  # a message with several values keeps them to itself

    def values_of(self, parts, args):
        names = [self.text(p) for p in parts]
        return [self.argument(a, names[i] if i < len(names) else "") for i, a in enumerate(args)]

    def send(self, n, effect=False):
        found = self.message(n)
        if found is None:
            return self.r.unknown(n)
        on, name, parts, args = found
        above = on.type == "identifier" and self.text(on) == "super"
        own = above or on.type == "identifier" and self.text(on) == "self"
        inner = self.allocated(on)
        if inner is not None and name.startswith("init"):
            kind = self.class_word(inner)
            if kind is not None:
                if not args:
                    return new(kind) if name == "init" else P("a new {0}, set up by {1}", kind, name)
                return P("a new {0}, set up by {1} with {2}", kind, name, listed(self.values_of(parts, args)))
        if name == "new" and not args and self.class_word(on) is not None:
            return new(self.class_word(on))
        if name == "alloc" and not args and self.class_word(on) is not None:
            return P("a new {0}, not set up yet", self.class_word(on))
        if above and name == "init" and not args:
            return P("the setup of the class this one is based on")
        kind = self.text(on) if on.type == "identifier" else ""
        if kind in EMPTY and name in MAKERS and not args:
            return grouped(EMPTY[kind], [])
        if kind in ("NSString", "NSMutableString") and name == "stringWithFormat:" and args:
            return self.formatted(args)
        if kind in ("NSArray", "NSMutableArray") and name == "arrayWithObjects:" and len(args) > 1 and self.is_nothing(args[-1]):
            return self.group(n, "list", args[:-1], self.value)
        words = SENT.get(name)
        if words and not above and not (own and name in self.own_names) and (effect or not words[0].isupper() and not words.startswith("take ")):
            count = name.count(":")
            if len(args) == count:
                receiver = closed(self.side(on))
                kinds = name in ("isKindOfClass:", "isMemberOfClass:")
                values = [kinds and self.named_class(a) or self.bracketed(a) for a in args]
                if name == "objectAtIndex:" and args[0].type == "number_literal":
                    return P("item {0} of {1}", values[0], receiver)
                done = words[0].isupper() or words.startswith("take ")
                return Act(words[0].lower() + words[1:], receiver, *values) if done else P(words, receiver, *values)
        if name == "stringByAppendingString:" and len(args) == 1:
            return self.joined([self.side(on), self.side(args[0])])
        target = THIS if above else closed(self.side(on))
        if isinstance(target, Phrase) and target.key in CALLS:
            target = P("({0})", target)
        values = self.values_of(parts, args)
        text = call(name, target, values)
        if above:
            words = "{0}, using the version in the class this one is based on"
            return Act("call {0} on {1} with {2}, using the version in the class this one is based on" if values else "call {0} on {1}, using the version in the class this one is based on",
                       name, target, *([listed(values)] if values else [])) if effect else P(words, text)
        return text

    def formatted(self, args):
        """A text with values put into it. Only marks that take a value as it is are filled in."""
        first, given = args[0], args[1:]
        source = self.text(first)
        if first.type == "string_literal" and source.startswith('@"'):
            source = source[2:-1]
            found = list(MARKS.finditer(source))
            if not any(m[1] for m in found) and sum(m[0] != "%%" for m in found) == len(given):
                parts, at, waiting, values = [], 0, "", iter(given)
                for m in found:
                    waiting += source[at : m.start()]
                    at = m.end()
                    if m[0] == "%%":
                        waiting += "%"
                        continue
                    parts += [q(waiting)] if waiting else []
                    parts.append(self.bracketed(next(values)))
                    waiting = ""
                waiting += source[at:]
                parts += [q(waiting)] if waiting or not parts else []
                if len(parts) == 1:
                    return P("{0} as text", parts[0]) if given else parts[0]
                return self.joined(parts)
        values = listed(self.values(given))
        return P("{0} filled in with {1}", self.bracketed(first), values) if values else self.bracketed(first)

    # ---- Calls of C functions that hand work to another thread ----
    def call(self, n, effect=False):
        if n.type == "message_expression":
            return self.send(n, effect)
        if self.part(n, "function") is None or self.part(n, "arguments") is None:
            return self.r.unknown(n)
        name, args = self.text(self.part(n, "function")), self.kids(self.part(n, "arguments"))
        if effect and name not in self.own_names:
            if name in ("dispatch_async", "dispatch_sync") and len(args) == 2:
                main = re.fullmatch(r"dispatch_get_main_queue\s*\(\s*\)", self.text(args[0]))
                work = self.value(args[1])
                if name == "dispatch_sync":
                    return P("Run this on {0} and wait until it is done: {1}", self.value(args[0]), work)
                if main:
                    return P("Run this on the main thread, without waiting here: {0}", work)
                return P("Start this on {0}, without waiting for it: {1}", self.bracketed(args[0]), work)
            if name == "dispatch_once" and len(args) == 2:
                return P("Only once while the program runs, run {0}", self.value(args[1]))
            if name == "dispatch_after" and len(args) == 3:
                seconds = re.fullmatch(r"dispatch_time\s*\(\s*DISPATCH_TIME_NOW\s*,\s*(?:\(\s*int64_t\s*\)\s*)?\(\s*([\w.]+)\s*\*\s*(?:\(\s*double\s*\)\s*)?NSEC_PER_SEC\s*\)\s*\)", self.text(args[0]))
                work = self.value(args[2])
                if seconds:
                    return P("After {0} seconds, run this on {1}: {2}", seconds[1], self.bracketed(args[1]), work)
                return P("At the time {0}, run this on {1}: {2}", self.bracketed(args[0]), self.bracketed(args[1]), work)
            if name == "NSLog" and args:
                return Act("note in the log: {0}", self.formatted(args))
        f = self.part(n, "function")
        if f.type == "field_expression" and self.after_call(f):
            # expect(a).to.equal(b): what is called on is bracketed, or its values would run into these.
            text = call(self.text(self.part(f, "field")), P("({0})", self.side(self.part(f, "argument"))), self.values(args))
            return text
        return super().call(n, effect)

    def after_call(self, f):
        at = f.child_by_field_name("argument")
        while at is not None and at.type == "field_expression":
            at = at.child_by_field_name("argument")
        return at is not None and at.type in self.CALLS

    def done(self, e):
        if e.type == "conditional_expression" and (self.part(e, "consequence") is None or self.part(e, "alternative") is None):
            return as_step(self.say(e))  # a ?: b, which C's "if … otherwise" does not fit
        return super().done(e)

    def say_call_expression(self, n):
        return self.call(n)

    # ---- Classes ----
    def step_class_declaration(self, n, steps):
        names = [self.text(c) for c in self.kids(n) if c.type == "identifier"]
        if not names or self.broken(n):
            return steps.unknown(n)
        steps.add("Prepare", P("There is something called {0}, described elsewhere", listed(names)), n)

    def step_protocol_forward_declaration(self, n, steps):
        names = [self.text(c) for c in self.kids(n) if c.type == "identifier"]
        if not names or self.broken(n):
            return steps.unknown(n)
        steps.add("Prepare", P("There is something called {0}, described elsewhere", listed(names)), n)

    def step_module_import(self, n, steps):
        path = self.part(n, "path")
        if path is None or self.broken(n):
            return steps.unknown(n)
        steps.add("Prepare", P("Use what {0} offers", "".join(self.text(n).split()[1:]).rstrip(";")), n)

    def whole_type(self, name, n):
        if name not in self.made and name in self.types:
            at, fields, bases = self.types[name]
            self.made[name] = self.r.type(name, at, fields, self.remark(at), bases)
        return self.made.get(name)

    def body_of_class(self, n, steps):
        """The parts between a class's head and its @end."""
        for c in self.kids(n):
            if c.type in ("instance_variables", "property_declaration", "method_declaration", "implementation_definition", "declaration", "type_definition",
                          "qualified_protocol_interface_declaration", "function_definition", "method_definition") or c.is_error:
                self.step(c, steps)

    def step_class_interface(self, n, steps):
        name = self.cls(n)
        if name is None:
            return steps.unknown(n)
        category = self.part(n, "category")
        parent = self.part(n, "superclass")
        usr = self.whole_type(name, n)
        extension = any(c.type == "(" for c in n.children)
        if category is not None:
            text = P("{0}, in the part called {1}", P("Add to the type {0}", name), self.text(category))
        elif extension:
            text = P("Add to the type {0}", name)
        else:
            text = P("Define the class {0}, based on {1}", name, self.text(parent)) if parent is not None else P("Define the class {0}", name)
        head = [c for c in n.children if c.type in ("instance_variables", "property_declaration", "method_declaration", "declaration", "@end") or c.is_error]
        steps.add("Prepare", text, n, head[0] if head else n)
        protocols = [c for c in self.kids(n) if c.type in ("parameterized_arguments", "protocol_reference_list")]
        with self.inside_class(name, usr, self.types.get(name, (None, (), ()))[2]), steps.inside():
            if protocols:
                asked = [self.text(x) for x in self.kids(protocols[-1])]
                # With a generic class the first list names its placeholders; the list after the parent names what it offers.
                if asked and (parent is not None and protocols[-1].start_byte > parent.start_byte or category is not None or extension):
                    for one in asked:
                        steps.add("Prepare", P("It offers what {0} asks for", one), protocols[-1])
            self.body_of_class(n, steps)
        self.r.cover(*[self.r.span(n)[1]] * 2)

    def step_protocol_declaration(self, n, steps):
        name = self.cls(n)
        if name is None:
            return steps.unknown(n)
        bases = self.first(n, "protocol_reference_list", "parameterized_arguments")
        parts = [c for c in self.kids(n) if c.type not in ("identifier", "protocol_reference_list", "parameterized_arguments")]
        if not parts and self.text(n).rstrip().endswith(";"):
            names = [self.text(c) for c in self.kids(n) if c.type == "identifier"]
            return steps.add("Prepare", P("There is something called {0}, described elsewhere", listed(names)), n)
        text = P("Define what a type must offer to count as {0}", name)
        steps.add("Prepare", text, n, parts[0] if parts else n)
        usr = self.whole_type(name, n)
        with self.inside_class(name, usr, ()), steps.inside():
            if bases is not None:
                for x in self.kids(bases):
                    steps.add("Prepare", P("It also asks for everything {0} asks for", self.text(x)), bases)
            self.body_of_class(n, steps)
        self.r.cover(*[self.r.span(n)[1]] * 2)

    def step_qualified_protocol_interface_declaration(self, n, steps):
        word = self.text(n.children[0])
        steps.add("Prepare", P("The following may be left out" if word == "@optional" else "The following must be offered"), (self.r.span(n)[0],) * 2)
        with steps.inside():
            self.body_of_class(n, steps)

    def step_class_implementation(self, n, steps):
        name = self.cls(n)
        if name is None:
            return steps.unknown(n)
        category = self.part(n, "category")
        parent = self.part(n, "superclass")
        usr = self.whole_type(name, n)
        text = P("The code below belongs to {0}", name)
        if category is not None:
            text = P("{0}, in the part called {1}", text, self.text(category))
        elif parent is not None:
            text = P("{0}, based on {1}", text, self.text(parent))
        head = next((c for c in n.children if c.type in ("instance_variables", "implementation_definition", "@end") or c.is_error), None)
        steps.add("Prepare", text, n, head if head is not None else n)
        with self.inside_class(name, usr, self.types.get(name, (None, (), ()))[2]), steps.inside():
            self.body_of_class(n, steps)
        self.r.cover(*[self.r.span(n)[1]] * 2)

    def step_implementation_definition(self, n, steps):
        for c in self.kids(n):
            self.step(c, steps)

    def step_instance_variables(self, n, steps):
        for c in self.kids(n):
            if c.type != "instance_variable":
                self.step(c, steps)
                continue
            for x in self.kids(c):
                if x.type == "visibility_specification":
                    word = self.text(x)
                    seen = {"@private": "Only this class can use what follows", "@public": "All code can use what follows",
                            "@protected": "Only this class and those based on it can use what follows", "@package": "Only code of the same library can use what follows"}
                    steps.add("Prepare", P(seen[word]), x) if word in seen else steps.unknown(x)
                elif x.type == "struct_declaration":
                    self.stored(x, steps)
                else:
                    steps.unknown(x)
        self.r.cover(*[self.r.span(n)[0]] * 2)
        self.r.cover(*[self.r.span(n)[1]] * 2)

    def members(self, n):
        """(name, type words, node) for each name a struct_declaration introduces."""
        out = []
        kind = next((c for c in self.kids(n) if c.type != "struct_declarator" and c.type not in ("type_qualifier", "attribute_specifier")), None)
        marks = [self.text(c) for c in n.children if c.type == "type_qualifier" and self.text(c) in ("const", "__weak")]
        for d in n.named_children:
            if d.type != "struct_declarator" or not self.kids(d):
                continue
            at, stars, sizes, given = self.named(self.kids(d)[0])
            if at is None or kind is None:
                continue
            words = " ".join([*(m for m in marks if m == "const"), " ".join(self.text(kind).split())]) + (" " + "*" * stars if stars else "")
            words = self.object_kind(words)
            if given is not None:
                values = listed(self.params(given))
                if words == "void":
                    words = P("a function given {0}", values) if values else P("a function")
                else:
                    words = P("a function given {0} that gives {1}", values, words) if values else P("a function that gives {0}", words)
            if sizes:
                words = P("a list of {0} {1}", self.say(sizes[0]), words) if sizes[0] is not None else P("a list of {0}", words)
            out.append((self.text(at), words, d))
        return out

    def stored(self, n, steps):
        found = self.members(n)
        if not found or self.broken(n):
            return steps.unknown(n)
        weak = "__weak" in self.text(n)
        for name, words, d in found:
            text = P("Each object has {0} ({1})", name, words)
            steps.add("Prepare", P("{0}, without keeping {1} alive", text, name) if weak else text, n if len(found) == 1 else d)
        self.r.cover(*[self.r.span(n)[0]] * 2)

    def step_property_declaration(self, n, steps):
        inner = self.first(n, "struct_declaration")
        found = self.members(inner) if inner is not None else []
        if not found or self.broken(n) or self.broken(inner):
            return steps.unknown(n)
        attributes = self.first(n, "property_attributes_declaration")
        marks = {}
        for a in self.kids(attributes) if attributes is not None else []:
            key, _, value = "".join(self.text(a).split()).partition("=")
            marks[key] = value
        if set(marks) - {"nonatomic", "atomic", "strong", "retain", "assign", "unsafe_unretained", "readwrite", "readonly", "weak", "copy", "nullable", "nonnull",
                         "null_resettable", "null_unspecified", "class", "getter", "setter", "direct"}:
            return steps.unknown(n)
        whole = self.text(n)
        for name, words, _ in found:
            text = P("All objects of the class share {0} ({1})" if "class" in marks else "Each object has {0} ({1})", name, words)
            if "readonly" in marks:
                text = P("{0}, which can only be read", text)
            if "weak" in marks or "__weak" in whole:
                text = P("{0}, without keeping {1} alive", text, name)
            if "nonatomic" not in marks:
                text = P("{0}, protected when several threads use it at once", text)
            if "copy" in marks:
                text = P("{0}, which keeps its own copy", text)
            if "nullable" in marks or re.search(r"_Nullable|__nullable", whole):
                text = P("{0}, which may be missing (null)", text)
            if "null_resettable" in marks:
                text = P("{0}, which goes back to its usual value when set to nothing", text)
            if "getter" in marks:
                text = P("{0}, read with the name {1}", text, marks["getter"])
            if "setter" in marks:
                text = P("{0}, changed with the name {1}", text, marks["setter"])
            if re.search(r"\bIBOutlet(?:Collection\s*\([^)]*\))?\s", whole):
                text = P("{0}, connected to a part of the screen", text)
            if re.search(r"\bIBInspectable\s", whole):
                text = P("{0}, which can be set in the screen designer", text)
            steps.add("Prepare", self.compiler_notes(n, name, text), n)

    def compiler_notes(self, n, name, text):
        """What the words for the compiler on these lines say about something."""
        first, last = self.r.span(n)
        words = {w for line in range(first, last + 1) for w in self.marked.get(line, ())}
        if "NS_UNAVAILABLE" in words:
            text = P("{0}. Code may not use {1}", text, name)
        if any("DEPRECATED" in w or "deprecated" in w for w in words):
            text = P("{0}. {1} is outdated and should not be used", text, name)
        if any("AVAILABLE" in w and "UNAVAILABLE" not in w for w in words):
            text = P("{0}. {1} exists only on some system versions", text, name)
        if "API_UNAVAILABLE" in words:
            text = P("{0}. {1} does not exist on some systems", text, name)
        return text

    def step_property_implementation(self, n, steps):
        word = self.text(n.children[0])
        names = [c for c in n.children if c.type in ("identifier", "=", ",")]
        if self.broken(n) or word not in ("@synthesize", "@dynamic") or not names:
            return steps.unknown(n)
        groups, at = [[]], 0
        for c in names:
            groups.append([]) if c.type == "," else groups[-1].append(c)
        for g in groups:
            if not g:
                continue
            name = self.text(g[0])
            if word == "@dynamic":
                steps.add("Prepare", P("The code for the property {0} is supplied while the program runs", name), n)
            elif len(g) == 3:
                steps.add("Prepare", P("The property {0} is stored in {1}", name, self.text(g[2])), n)
            else:
                steps.add("Prepare", P("The property {0} is stored in {1}", name, name), n)

    # ---- Methods ----
    def signature(self, n):
        """(the method's whole name, the names of its values, their types, what it gives, further values allowed)."""
        name, params, kinds, gives, extra = "", [], {}, None, False
        for c in n.children:
            if c.type == "compound_statement" or c.type == ";":
                break
            if c.type == "identifier":
                name += c.text.decode("utf-8", "replace")
            elif c.type == "method_type" and gives is None:
                gives = " ".join(self.text(c).strip("() ").split())
            elif c.type == "method_parameter":
                name += ":"
                at = [x for x in c.children if x.type == "identifier"]
                if not at:
                    return None
                params.append(self.text(at[0]))
                kind = self.first(c, "method_type")
                kinds[params[-1]] = self.text(kind).strip("() ") if kind is not None else None
            elif c.type == "...":
                extra = True
            elif c.is_error:
                return None
        return (name, params, kinds, gives, extra) if name else None

    def step_method_declaration(self, n, steps):
        found = self.signature(n)
        if found is None:
            return steps.unknown(n)
        name, params, _, gives, extra = found
        given = [*params, *([P("any further values")] if extra else [])]
        text = P("It offers {0}, which takes {1}", name, listed(given)) if given else P("It offers the function {0}", name)
        if self.text(n.children[0]) == "+":
            text = P("{0}, called on the class itself", text)
        kind = self.object_kind(re.sub(r"\b(?:nullable|nonnull|_Nullable|_Nonnull|__nullable|__nonnull)\b\s*", "", gives or "").strip())
        if kind == "IBAction":
            text = P("{0}, which a control on screen can call", text)
        elif kind and kind != "void":
            text = P("{0}. It gives {1}", text, P("an object of this class") if kind == "instancetype" else kind)
        if re.search(r"\bnullable\b|_Nullable|__nullable", gives or ""):
            text = P("{0}. What it gives may be missing (null)", text)
        steps.add("Prepare", self.compiler_notes(n, name, text), n)

    def step_method_definition(self, n, steps):
        found, body = self.signature(n), self.first(n, "compound_statement")
        if found is None or body is None:
            return steps.unknown(n)
        name, params, kinds, gives, _ = found
        classwide = self.text(n.children[0]) == "+"
        full = f"{self.owner_name}.{name}" if self.owner_name else name
        text = P("Define the function {0}", name)
        if classwide:
            text = P("{0}, called on the class itself", text)
        if gives == "IBAction":
            text = P("{0}, which a control on screen can call", text)
        steps.add("Prepare", self.compiler_notes(n, name, text), n, body)
        sign = " ".join(self.r.data[n.start_byte : body.start_byte].decode("utf-8", "replace").split())
        kept, self.variables = self.variables, params
        at = n.parent if n.parent is not None and n.parent.type == "implementation_definition" else n
        inner = Steps(self.r, full, self.owner)
        places, self.places = self.places, []
        self.block(body, inner)
        self.places = places
        record = self.r.function(full, n, inner, params, sign, self.remark(at), self.owner, body)
        self.separate.add(n.id)
        self.separate.add(body.id)
        self.trace(body, record, {k: self.plain_name(v) if v else None for k, v in kinds.items()})
        self.variables = kept

    # ---- Statements ----
    def shortcut(self, *about):
        self.in_shortcut, kept = True, self.in_shortcut
        try:
            return super().shortcut(*about)
        finally:
            self.in_shortcut = kept

    def step(self, n, steps):
        kind = n.type
        if kind in ("expression_statement", "declaration", "return_statement", "labeled_statement"):
            lines = self.text(n).split("\n")
            top = kind == "expression_statement" and not self.in_shortcut and n.parent is not None and n.parent.type == "translation_unit" \
                and not any(a < self.r.span(n)[0] < b for a, b in self.r.specs)
            # A call outside every function is a macro, and what it makes is not known.
            if any(MISREAD.match(x) for x in lines) or top and any(c.type == "call_expression" for c in n.named_children):
                return steps.unknown(n)
        super().step(n, steps)

    def step_type_definition(self, n, steps):
        if self.part(n, "type") is None:
            return steps.unknown(n)
        super().step_type_definition(n, steps)

    def kind(self, n, steps, whole=None, called=None):
        super().kind(n, steps, whole, called)
        name = called or (self.text(self.part(n, "name")) if self.part(n, "name") is not None else "")
        if name in self.options:
            with steps.inside():
                steps.add("Prepare", P("Several of these choices can be combined"), (self.r.span(n)[0],) * 2)

    def step_declaration(self, n, steps):
        marks = {self.text(c) for c in n.children if c.type == "type_qualifier"}
        names = n.children_by_field_name("declarator")
        if marks & {"__weak", "__block"} and len(names) == 1 and not self.broken(n):
            d = names[0]
            if d.type == "init_declarator" and self.part(d, "value") is not None:
                name = self.with_type(n, self.part(d, "declarator"))[0]
                value = self.value(self.part(d, "value"))
                text = P("Set {0} to {1}", name, value)
            else:
                name, words = self.with_type(n, d)
                value, text = name, P("Declare {0} as {1}", name, words)
            if "__weak" in marks:
                text = P("{0}, without keeping {1} alive", text, value)
            if "__block" in marks:
                text = P("{0}. The small functions written here can change {1}", text, name)
            return steps.add("Prepare", text, n)
        super().step_declaration(n, steps)

    def step_if_statement(self, n, steps):
        test = self.part(n, "condition")
        inner = self.kids(test)[0] if test is not None and test.type == "parenthesized_expression" and self.kids(test) else None
        body = self.part(n, "consequence")
        if body is None or test is None:
            return steps.unknown(n)
        if inner is not None and inner.type == "assignment_expression" and self.text(self.part(inner, "left")) == "self" and self.text(self.part(inner, "operator")) == "=" \
                and self.part(inner, "right") is not None:
            label = P("Set this object to {0}. If that gave an object", self.value(self.part(inner, "right")))
            steps.add("Check", label, n, body)
            self.body(label, body, steps)
            return self.otherwise(self.part(n, "alternative"), steps)
        super().step_if_statement(n, steps)

    def step_for_statement(self, n, steps):
        kids = n.children
        at = next((i for i, c in enumerate(kids) if c.type == "in"), None)
        if at is None:
            return super().step_for_statement(n, steps) if self.part(n, "body") is not None else steps.unknown(n)
        close = next((i for i, c in enumerate(kids) if c.type == ")"), None)
        if close is None or close != at + 2 or at < 2 or close + 1 >= len(kids) or self.broken(n):
            return steps.unknown(n)
        d = kids[at - 1]
        name = self.named(d)[0] if "declarator" in d.type else d
        if name is None:
            return steps.unknown(n)
        self.each(n, self.text(name), kids[at + 1], kids[close + 1], steps)

    def step_try_statement(self, n, steps):
        body = self.first(n, "compound_statement")
        if body is None or self.broken(n):
            return steps.unknown(n)
        handlers = [c for c in self.kids(n) if c != body]
        self.guarded(n, body, steps, handled=any(c.type == "catch_clause" for c in handlers))
        for c in handlers:
            inner = self.first(c, "compound_statement")
            if inner is None:
                steps.unknown(c)
            elif c.type == "finally_clause":
                self.finish(c, inner, steps)
            else:
                caught = self.first(c, "type_name")
                words = re.findall(r"\w+", self.text(caught)) if caught is not None else []
                if len(words) == 2:
                    self.caught(c, inner, steps, None if words[0] in ("id", "NSException") else words[0], words[1])
                else:
                    self.caught(c, inner, steps)

    def step_synchronized_statement(self, n, steps):
        body = self.first(n, "compound_statement")
        lock = [c for c in self.kids(n) if c != body]
        if body is None or len(lock) != 1 or self.broken(n):
            return steps.unknown(n)
        label = P("Let only one thread at a time do the following, using the lock {0}", self.value(lock[0]))
        steps.add("Prepare", label, n, body)
        self.body(label, body, steps)

    def step_compound_statement(self, n, steps):
        if n.children and n.children[0].type == "@autoreleasepool":
            steps.add("Prepare", P("Free temporary objects when the steps below are done"), n, n.children[1] if len(n.children) > 1 else n)
            with steps.inside():
                self.block(n, steps)
            return
        super().step_compound_statement(n, steps)

    def step_expression_statement(self, n, steps):
        kids = self.kids(n)
        if kids and kids[0].type == "call_expression" and self.part(kids[0], "function") is not None and self.part(kids[0], "arguments") is not None:
            name, args = self.text(self.part(kids[0], "function")), self.kids(self.part(kids[0], "arguments"))
            if name in ("NSAssert", "NSCAssert", "NSParameterAssert", "NSCParameterAssert") and args and name not in self.own_names:
                text = P("Stop with an error unless {0}", self.test(args[0]))
                if len(args) > 1:
                    text = P("{0}, with the message {1}", text, self.formatted(args[1:]))
                return steps.add("Guard", text, n)
        super().step_expression_statement(n, steps)

    def step_return_statement(self, n, steps):
        kids = self.kids(n)
        if kids and self.broken(n):
            return steps.unknown(n)
        super().step_return_statement(n, steps)

    # ---- Links ----
    def type_of(self, n, env):
        if n.type == "identifier" and self.text(n) == "self":
            return self.owner_name
        if n.type == "message_expression":
            found = self.message(n)
            if found and (found[1] == "alloc" or found[1] == "new" or found[1].startswith(("init", "shared"))):
                return self.type_of(found[0], env)
            return None
        if n.type == "field_expression":
            field = self.part(n, "field")
            on = self.part(n, "argument")
            kind = self.type_of(on, env) if on is not None else None
            stored = self.fields.get(kind, {}).get(self.text(field))
            return self.plain_name(str(stored)) if stored else None
        if n.type == "identifier":
            name = self.text(n)
            if name in env:
                return env[name]
            stored = self.fields.get(self.owner_name, {}).get(name)
            if stored:
                return self.plain_name(str(stored))
            return name if name[:1].isupper() else None
        return None

    def declares(self, n):
        if n.type != "declaration":
            return ()
        kind = self.part(n, "type")
        found = []
        for d in n.children_by_field_name("declarator"):
            at = self.named(self.part(d, "declarator") if d.type == "init_declarator" else d)[0]
            if at is not None and kind is not None:
                found.append((self.text(at), self.text(kind)))
        return found

    def wanted(self, n, env):
        if n.type == "call_expression":
            name = self.part(n, "function")
            args = self.part(n, "arguments")
            if name is None or args is None or name.type != "identifier":
                return "", [], 0
            return self.text(name), [self.text(name)], len(self.kids(args))
        found = self.message(n)
        if found is None:
            return "", [], 0
        on, name, _, args = found
        if on.type == "identifier" and self.text(on) == "super":
            return name, [f"{b}.{name}" for b in self.bases], len(args)
        kind = self.type_of(on, env)
        return name, [f"{kind}.{name}"] if kind else [], len(args)

    def trace(self, body, record, env):
        """As Common.trace, for names that hold colons."""
        stack, calls, used = [body], [], set()
        while stack:
            n = stack.pop()
            if n.id in self.separate and n != body:
                continue
            if n.type in self.CALLS:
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
                self.failed(n, e)
                continue
            line = self.r.span(n)[0]
            if name and re.fullmatch(r"[\w$.:]+", name) and (name, line) not in seen:
                seen.add((name, line))
                record["calls"].append(dict(name=name, line=line, usr=None, wanted=names, args=count))
        if record["owner"]:
            record["fieldRefs"] = sorted(f"{record['owner']}.{f}" for f in used)

    def own_fields(self, n):
        fields = self.fields.get(self.owner_name, {})
        if n.type == "identifier" and self.text(n) in fields and self.text(n).startswith("_"):
            return (self.text(n),)
        if n.type == "field_expression":
            on, field = self.part(n, "argument"), self.part(n, "field")
            if on is not None and field is not None and self.text(on) == "self" and self.text(field) in fields:
                return (self.text(field),)
        return ()

    # ---- The lines for the compiler ----
    def describe(self, word, rest, line=0, last=0, start=0, end=0):
        if word == "pragma" and (found := re.match(r"mark\b\s*-?\s*(.*)", rest)):
            return P("A heading in the file: {0}", q(found[1])) if found[1] else P("A dividing line in the file")
        return super().describe(word, rest, line, last, start, end)


# __attribute__((…)) with its brackets, and a word in capitals that stands alone in front of a class.
ATTRIBUTE = re.compile(SKIPPED + rb"""|(?P<word>\b__attribute(?:__)?[ \t]*\()""", re.S | re.M)
BEFORE_CLASS = re.compile(SKIPPED + rb"""|^[ \t]*(?P<word>[A-Z_][A-Z0-9_]{2,}(?:[ \t]*\([^()\n]*\))?)(?=\s+@(?:interface|protocol|implementation)\b)""", re.S | re.M)
# Attributes that change nothing a reader would see. Any other one is named.
QUIET = re.compile(rb"\(\s*\(\s*_*(?:deprecated|unavailable|format|format_arg|nonnull|unused|swift_\w+|visibility|warn_unused_result|availability|objc_\w+|ns_\w+|cf_\w+|NSObject|const|pure)\b")
# A macro that opens a test or a matcher, and the one that closes it: what stands between is not plain Objective-C.
REGION = re.compile(SKIPPED + rb"""|^[ \t]*(?P<word>\w+?)Begin[ \t]*\(""", re.S | re.M)


def closing(data, at):
    """Where the bracket that opens at `at` closes, or nothing."""
    depth = 0
    for m in re.compile(rb""""(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*'|[()]""").finditer(data, at, at + 4000):
        depth += {b"(": 1, b")": -1}.get(m[0], 0)
        if not depth:
            return m.end()
    return None


def closing_brace(data, at, stop):
    depth = 0
    for m in re.compile(rb"""//[^\n]*|/\*.*?(?:\*/|\Z)|"(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*'|[{}]""", re.S).finditer(data, at, stop):
        depth += {b"{": 1, b"}": -1}.get(m[0], 0)
        if not depth:
            return m.start()
    return None


def hide_more(data, out, marked):
    """Regions, attributes and lone macros. Returns (first line, last line) of what is hidden unread, the words to name with
    their lines, and the (opening, closing) lines of test lists, whose contents are read as usual."""
    regions, named, specs, done = [], [], [], 0
    lists = []  # (name, first line, last line, where the text between begins and ends) of test lists that hold methods

    def blank(a, b):
        out[a:b] = re.sub(rb"[^\n]", b" ", bytes(out[a:b]))

    def line(a):
        return data.count(b"\n", 0, a) + 1

    for m in REGION.finditer(data):
        if m["skip"] or m.start() < done:
            continue
        end = re.compile(rb"^[ \t]*" + m["word"] + rb"End\b[^\n]*", re.M).search(data, m.end())
        if not end:
            continue
        if not m["word"].endswith(b"Matcher") and not m["word"].startswith(b"EXPMatcher"):
            # SpecBegin(Name) … SpecEnd: only those two lines, and the braces that may go with them, are not read.
            stop = closing(data, m.end() - 1)
            if stop is None:
                continue
            brace = re.compile(rb"\s*\{").match(data, stop)
            if re.compile(rb"^[ \t]*[-+][ \t]*\(", re.M).search(data, stop, end.start()):
                # The opening words make a class: what stands between is read again as the inside of one.
                name = data[m.end() : stop - 1].strip().decode("utf-8", "replace")
                if re.fullmatch(r"\w+", name):
                    first, final = line(m.start("word")), line(end.start())
                    lists.append((name, first, final, brace is not None, brace.end() if brace else stop, end.start()))
                    at = m.start()
                    for part in data[m.start() : end.end()].split(b"\n"):
                        if not part.lstrip().startswith(b"#"):
                            blank(at, at + len(part))
                        at += len(part) + 1
                    regions += [(first, first), (final, final)]
                    done = end.end()
                    continue
            blank(m.start(), brace.end() if brace else stop)
            if brace:
                # Its own closing brace: around the whole list, or only around the values the tests share.
                last = closing_brace(data, brace.end() - 1, end.start())
                if last is not None:
                    blank(last, last + 1)
            blank(end.start(), end.end())
            first, final = line(m.start("word")), line(end.start())
            specs.append((first, final))
            regions += [(first, first), (final, final)]
        else:
            blank(m.start(), end.end())
            regions.append((line(m.start("word")), line(end.start())))
            done = end.end()
    for m in ATTRIBUTE.finditer(bytes(out)):
        if m["word"] and (stop := closing(data, m.end() - 1)):
            inner = data[m.end() - 1 : stop]
            for word, means in ((b"deprecated", "deprecated"), (b"unavailable", "NS_UNAVAILABLE")):
                if re.match(rb"\(\s*\(\s*_*" + word, inner):
                    marked.setdefault(line(m.start("word")), []).append(means)
            if not QUIET.match(inner):
                named.append((line(m.start("word")), line(stop), data[m.start("word") : stop]))
            blank(m.start("word"), stop)
    for m in BEFORE_CLASS.finditer(bytes(out)):
        if m["word"]:
            named.append((line(m.start("word")), line(m.start("word")), data[m.start("word") : m.end("word")]))
            blank(*m.span("word"))
    return regions, named, specs, lists


def hide(data):
    """The words of Apple's that the parser cannot read, hidden or written as plain C. Same length, same lines.
    Returns the new bytes, the words found on each line, and the sets of choices that can be combined."""
    out, marked, options = bytearray(data), {}, set()
    line, at = 1, 0

    def blank(a, b):
        out[a:b] = re.sub(rb"[^\n]", b" ", bytes(out[a:b]))

    def put(a, b, words):
        blank(a, b)
        if len(words) <= b - a and b"\n" not in data[a : a + len(words)]:
            out[a : a + len(words)] = words

    for m in WORDS_FOR_COMPILER.finditer(data):
        if m["skip"]:
            continue
        line += data.count(b"\n", at, m.start())
        at = m.start()
        if m["word"]:
            marked.setdefault(line, []).append(m["word"].decode())
            blank(*m.span())
        elif m["out"]:
            put(*m.span(), b"extern")
        else:
            # The name stays where it stands, so that it is still read from the file as it is.
            name = m.start("b")
            blank(m.start(), name)
            blank(m.end("b"), m.end())
            out[m.start() : m.start() + 4] = b"enum"
            if m["macro"].endswith(b"OPTIONS"):
                options.add(m["b"].decode())
    return out, marked, options


def prepare(reading, grammar):
    data, reading.marked, reading.options = hide(reading.data)
    reading.unread, reading.named, reading.specs, reading.lists = hide_more(reading.data, data, reading.marked)
    with reading.instead(bytes(data)):
        reading.switches = Switches(reading, loose=True)
        return reading.switches.prepare(grammar)


def survey(c, root):
    """Before anything is said: the classes with what they keep, and the names the file defines."""
    stack = [root]
    while stack:
        n = stack.pop()
        if n.type in ("class_interface", "class_implementation", "protocol_declaration"):
            name = c.cls(n)
            if name is None or n.type == "protocol_declaration" and c.text(n).rstrip().endswith(";"):
                continue
            at, fields, bases = c.types.get(name, (n, [], []))
            known = c.fields.setdefault(name, {})
            parent = n.child_by_field_name("superclass")
            if parent is not None and not bases:
                bases = [c.text(parent)]
            inner = [n]
            while inner:
                x = inner.pop()
                if x.type == "struct_declaration" and x.parent is not None and x.parent.type in ("property_declaration", "instance_variable"):
                    prop = x.parent.type == "property_declaration"
                    for field, words, d in c.members(x):
                        if field not in known:
                            known[field] = str(words)
                            fields.append((field, str(words), d))
                        if prop:
                            known.setdefault("_" + field, str(words))
                elif x.type == "property_implementation":
                    ids = [y for y in x.children if y.type in ("identifier", "=")]
                    for i, y in enumerate(ids):
                        if y.type == "=" and 0 < i < len(ids) - 1:
                            known.setdefault(c.text(ids[i + 1]), known.get(c.text(ids[i - 1]), ""))
                elif x.type in ("method_definition", "method_declaration"):
                    if x.type == "method_definition" and (found := c.signature(x)):
                        c.own_names.add(found[0])
                    continue
                inner.extend(reversed(x.named_children))
            c.types[name] = at, fields, bases
        elif n.type == "function_declarator":
            c.own_names.add(c.text(c.named(n)[0]))
        elif n.type != "compound_statement":
            stack.extend(reversed(n.named_children))


def read(reading, root):
    c = ObjC(reading)
    c.marked, c.options = reading.marked, reading.options
    survey(c, root)
    for line, words in sorted(reading.marked.items()):
        for word, text in (("NS_ASSUME_NONNULL_BEGIN", "From here on, a value is never missing unless it is marked"), ("NS_ASSUME_NONNULL_END", "The rule about missing values ends here")):
            if word in words and reading.code[line - 1].strip() == word:
                reading.note(line, line, P(text))
    steps = Steps(reading, P("the program"))
    c.block_of_file(root, steps, runs=False)
    reading.switches.explain(c, c.describe)
    for test_list in reading.lists:
        read_list(reading, c, *test_list)
    for first, last, words in reading.named:
        if not reading.state[first]:
            reading.note(first, last, P("An instruction for the compiler: {0}", code(words.decode("utf-8", "replace"))))
    for first, last in reading.unread:
        reading.doubt()
        reading.cover(first, last)
        reading.asides.append([row(first, last, "Review", reading.keep(not_explained(reading, first, last)))])
        reading.spare += [n for n in range(first, last + 1) if reading.code[n - 1].strip()]
    # A sentence with unread code in it is no explanation: the whole step says so.
    for rows in [f["rows"] for f in reading.functions] + reading.asides:
        for r in rows:
            if r["tag"] != "Review" and holds_code(reading.said.get(r["body"])):
                r.update(tag="Review", body=reading.keep(not_explained(reading, r["line"], r["end"])))
                reading.state[r["line"] : r["end"] + 1] = bytes([2]) * (r["end"] + 1 - r["line"])


def read_list(reading, c, name, first, last, braced, start, end):
    """What stands between SpecBegin(Name) and SpecEnd, where it holds methods: read as the inside of a class."""
    inner = reading.data[start:end]
    head = b"@implementation " + name.encode() + (b" {" if braced else b"")
    text = re.sub(rb"(?m)^[ \t]*#[^\n]*", b"", inner)
    made = b"\n" * (first - 1) + head + text + b"@end\n"
    bare = re.sub(rb"""("(?:\\.|[^"\\\n])*")|//[^\n]*|/\*.*?\*/""", lambda m: m[1] or re.sub(rb"[^\n]", b"", m[0]), inner, flags=re.S)
    reading.spare += [n for n, part in enumerate(bare.split(b"\n"), first) if n > first and re.search(rb"\w", part) and not part.lstrip().startswith(b"#")]
    with reading.instead(made):
        data = hide(made)[0]
        root = reading.switches.parser.parse(bytes(data)).root_node
        survey(c, root)
        steps = Steps(reading, P("the program"))
        found = [n for n in root.named_children if n.type == "class_implementation"]
        if not found:
            return
        with c.inside_class(name, c.whole_type(name, found[0]), []):
            c.body_of_class(found[0], steps)
    if steps.rows:
        reading.asides.append(steps.rows)
    if root.has_error:
        reading.trouble.append(first)


def holds_code(tree):
    """Whether a sentence, as it was built, has a part that is only code nothing was said about."""
    return isinstance(tree, list) and (tree[0] == "the code {0}" or any(map(holds_code, tree[1:])))


def not_explained(reading, first, last):
    return P("Not explained: {0}", code(" ".join(reading.code[first - 1 : last]), 120)[1:-1])
