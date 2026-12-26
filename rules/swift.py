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
"""Swift: from the parser's tree to everyday steps.

The bundled parser does not keep Swift's order of operators (it reads "a > 0 && b" as "a > (0 && b)") and ties a leading
"!" to the first name only. So joined values are taken apart and put together again here, by Swift's own order."""
import re
from bisect import bisect_right
from collections import namedtuple
from contextlib import contextmanager
from analyze_code import Steps
from phrases import P, Act, Phrase, OPPOSITE, THIS, assign, binary, capital, closed, code, grouped, inside, item, listed, member, new, q, sentences, set_to, unary, whether, as_step, marked, may_change, MARKS, marked_kind
from rules.common import Common, YES_OR_NO, NAMING
from rules.switches import Switches, Branch

Op = namedtuple("Op", ["op", "left", "right", "node"])  # two values joined by a sign, in Swift's order; `right` of a cast is a type
# The parser reads "a + b.c" as "(a + b).c". `whole` is what it built; `inner` is what really stands in the place of `base`.
Chain = namedtuple("Chain", ["whole", "base", "inner"])

# Swift's order: the higher binds first. A sign that is not here is one the file made itself: its order is not known.
ORDER = {"<<": 8, ">>": 8, "*": 7, "/": 7, "%": 7, "&*": 7, "&": 7, "+": 6, "-": 6, "&+": 6, "&-": 6, "|": 6, "^": 6, "...": 5, "..<": 5,
         "&<<": 8, "&>>": 8, "is": 4, "as": 4, "as?": 4, "as!": 4, "??": 3, "==": 2, "!=": 2, "<": 2, ">": 2, "<=": 2, ">=": 2, "===": 2, "!==": 2, "~=": 2, "&&": 1, "||": 0}
JOINED = ("additive_expression", "multiplicative_expression", "comparison_expression", "equality_expression", "conjunction_expression",
          "disjunction_expression", "nil_coalescing_expression", "bitwise_operation", "range_expression", "infix_expression", "check_expression", "as_expression")
SIGNS = {"&&": "and", "||": "or", "===": "same", "!==": "not " + "same", "&<<": "<<", "&>>": ">>"}
NEGATED = {words for words in OPPOSITE if " not " in words}
WRAPPING = {"&+": "{0} plus {1}, wrapping around if too large", "&-": "{0} minus {1}, wrapping around if too small", "&*": "{0} times {1}, wrapping around if too large"}
STOPS = "{0}, stopping the program if it is missing"
FAILS = "{0}, stopping the program if that fails"
TRIES = {"try?": "{0}, or nothing if that fails", "try!": FAILS, "try": "{0}, handing any error on to the caller"}
NUMBER_KINDS = "Int Int8 Int16 Int32 Int64 UInt UInt8 UInt16 UInt32 UInt64 Double Float CGFloat Bool Character".split()

# Calls everyone meets, written without names for their values. A capital marks something done.
KNOWN = {
    ("print", 0): "Print an empty line", ("print", 1): "Print {0}", ("print", None): "Print {0}", ("debugPrint", 1): "Print {0}", ("NSLog", None): "Print {0}",
    ("fatalError", 0): "Stop the program at once", ("fatalError", 1): "Stop the program with the message {0}", ("preconditionFailure", 0): "Stop the program at once",
    ("preconditionFailure", 1): "Stop the program with the message {0}", ("abort", 0): "Stop the program at once", ("exit", 1): "Stop the program with the code {0}",
    ("assertionFailure", 1): "In a debug build, stop the program with the message {0}", ("max", 2): "the largest of {0} and {1}", ("min", 2): "the smallest of {0} and {1}",
    ("abs", 1): "{0} without its sign", ("sqrt", 1): "the square root of {0}", ("round", 1): "{0} rounded to a whole number", ("floor", 1): "{0} rounded down",
    ("ceil", 1): "{0} rounded up", ("pow", 2): "{0} to the power of {1}", ("readLine", 0): "the line typed in",
}
KNOWN_ON = {
    ("lowercased", 0): "{0} in lower case", ("uppercased", 0): "{0} in capitals", ("sorted", 0): "{0} in sorted order", ("reversed", 0): "{0} in reverse order",
    ("contains", 1): "{0} contains {1}", ("hasPrefix", 1): "{0} starts with {1}", ("hasSuffix", 1): "{0} ends with {1}", ("append", 1): "Add {1} to the end of {0}",
    ("removeLast", 0): "the last item of {0}, taken out", ("popLast", 0): "the last item of {0}, taken out", ("removeFirst", 0): "the first item of {0}, taken out",
    ("removeAll", 0): "Empty {0}", ("map", 1): "{0} with each item changed by {1}", ("filter", 1): "the items of {0} that pass {1}",
    ("forEach", 1): "For each item of {0}, run {1}", ("sorted", 1): "{0}, sorted by {1}",
}
# Calls whose values are named: ("name", names, "" for none) -> sentence.
NAMED = {
    ("append", ("contentsOf",)): "Put everything in {1} into {0}", ("contains", ("where",)): "whether any item of {0} passes {1}",
    ("first", ("where",)): "the first item of {0} that passes {1}", ("allSatisfy", ("",)): "whether every item of {0} passes {1}",
    ("joined", ("separator",)): "the items of {0} joined with {1}", ("split", ("separator",)): "{0} split at each {1}",
    ("components", ("separatedBy",)): "{0} split at each {1}", ("replacingOccurrences", ("of", "with")): "{0} with {1} replaced by {2}",
    ("remove", ("at",)): "Remove the entry at {1} from {0}", ("insert", ("", "at")): "Put {1} into {0} at position {2}", ("sorted", ("by",)): "{0}, sorted by {1}",
}
# A closure handed to one of these gives a value back.
GIVING = {"map", "filter", "compactMap", "flatMap", "reduce", "sorted", "sort", "first", "last", "contains", "allSatisfy", "min", "max", "firstIndex", "lastIndex", "drop", "prefix", "split"}
PROPERTIES = {"count": "the number of items in {0}", "isEmpty": "{0} is empty"}
CHAINS = ("navigation_expression", "call_expression", "postfix_expression")
# Functions that begin with a capital, as XCTest, Foundation, UIKit/AppKit, CoreGraphics and Dispatch write them. Anything else with a capital is a type.
# Names of Apple's C libraries, and words that say a name is for something done.
C_NAMES = re.compile(r"(?:AE|AX|CA|CF|CG|CM|CT|CV|GL|IO|LS|MD|MTL|NS|SC|Sec|UI|VT|Audio|Darwin|Carbon)[A-Z]")
VERBS = re.compile(r"(?:Add|Begin|Close|Contains|Copy|Create|End|Equal|From|Get|Has|Is|Log|Main|Make|Open|Post|Register|Release|Remove|Retain|Set(?=[A-Z])|Start|Stop|Update)(?=[A-Z]|$)")
FUNCTIONS = re.compile(r"""XCT(Assert\w*|Fail|Unwrap|SkipIf|SkipUnless|ExpectFailure|Main)
    |UIGraphics(Begin|End|Get|Push|Pop)\w*|UIImage(PNG|JPEG)Representation|(UI|NS)ApplicationMain|UIRect(Fill|Frame|Clip)\w*|UIImageWriteToSavedPhotosAlbum
    |UI(EdgeInsets|Offset)(Make|InsetRect)\w*|NS(EdgeInsets|Range|Point|Size|Rect)Make|NSMake(Range|Point|Size|Rect)|NS(RectFill|RectClip|FrameRect|Beep)
    |NS(Log|LocalizedString\w*|HomeDirectory\w*|TemporaryDirectory|SearchPathForDirectoriesInDomains|UserName|FullUserName|LocationInRange|EqualRanges|UnionRange|IntersectionRange)
    |NS\w+From\w+|CG(Rect|Point|Size)[A-Z]\w+|CG(Vector)Make|CGAffineTransform[A-Z]\w+|CATransform3D[A-Z]\w+|CACurrentMediaTime|CFAbsoluteTimeGetCurrent|AVMakeRect\w*
    |(CF|CG|CT|CV|CM|SC|Sec|UT|AudioServices)\w*?(Create|Make|Get|Set|Copy|Add|Remove|Release|Retain|Draw|Run|Apply|Finalize|Invalidate|Start|Stop|Uses|Is|Equal)(?![a-z])\w*
    |CC_(MD\d|SHA\d+)\w*|CC(Hmac|Crypt|KeyDerivation)\w*""", re.X)
# XCTest's checks: the sign each one puts between its two values.
COMPARES = {"XCTAssertEqual": "==", "XCTAssertNotEqual": "!=", "XCTAssertIdentical": "===", "XCTAssertNotIdentical": "!==", "XCTAssertGreaterThan": ">",
            "XCTAssertGreaterThanOrEqual": ">=", "XCTAssertLessThan": "<", "XCTAssertLessThanOrEqual": "<="}
# Wordings that add words behind a value. Handed over inside another, such a value gets brackets.
BEHIND = {"{0} with its content changed by {1}", "{1} of each item of {0}",
          *(words for words in NAMED.values() if words.startswith("{0} ") or words.startswith("{0}, "))}


def boxed(text):
    return P("({0})", text) if getattr(text, "key", "") in BEHIND else text


UNWRAPS = "{0}, stopping the test if it is missing"


class Entry:
    """a[i] that a call goes on from. The parser reads it as a call too; it must not be counted as one of the calls in a row."""
    type = "entry"

    def __init__(self, node):
        self.node = node

    def __getattr__(self, name):
        return getattr(self.node, name)


class Swift(Common):
    DEFINITIONS = ("function_declaration", "class_declaration", "protocol_declaration", "init_declaration", "property_declaration")
    CALLS = ("call_expression",)
    NEW = ("constructor_expression",)
    BLOCKS = ("statements", "function_body")
    SELF = ("self_expression",)
    NOTHING = ("nil",)
    TEXTS = ("line_string_literal", "multi_line_string_literal", "raw_string_literal")
    PLAIN = ("simple_identifier", "integer_literal", "real_literal", "boolean_literal", "hex_literal", "nil")
    COMPOUND = (*JOINED, "ternary_expression", "assignment", "lambda_literal", "try_expression", "await_expression", "if_statement", "switch_statement")
    CONSTRUCTOR = "init"
    KNOWN, KNOWN_ON = KNOWN, KNOWN_ON

    def __init__(self, reading):
        super().__init__(reading)
        self.hidden = set()  # a leading "!" or "-" already said for the whole chain; "?" already said at its end
        self.gives = None  # what a value standing alone in a branch is: the function's result or the case's outcome
        self.gives_back = False  # inside a function that hands a value back
        self.in_type = False  # the statements being read are the parts of a type
        self.depth_of_scope = 0  # how many blocks inside the function: decides what "defer" waits for
        self.swap = {}  # node id -> the operand that stands in its place while a chain is put into words
        self.own_names_of_values = set()  # properties this file declares
        self.lists = {}  # name -> whether every place that declares it makes it a list

    # ---- Looking at nodes ----
    def step(self, n, steps):
        # A line that opens with "<" or ">" goes on from the line above, which the parser does not see.
        after = self.r.span(n)[1]
        if after < len(self.r.code) and re.match(r"\s*[<>]=?\s", self.r.code[after]):
            return steps.unknown(n)
        super().step(n, steps)

    def all(self, n):
        """Every part, the signs too, without comments."""
        return [c for c in n.children if "comment" not in c.type]

    def optional(self, n):
        return any(c.type == "?" for c in n.children)

    def statements(self, n):
        return self.first(n, "statements")

    def kids(self, n):
        """`nil` has no name in this parser's tree, but it is a value like any other."""
        return [c for c in n.children if (c.is_named or c.type == "nil") and (c.is_error or not c.is_extra and "comment" not in c.type)]

    # ---- Joined values ----
    def joined_base(self, n):
        """The joined value a chain wrongly starts with, if it does."""
        at = n
        while at.type in CHAINS and at.children:
            at = at.children[0]
            if at.id in self.swap:
                return None
            if at.type in JOINED:
                return at
        return None

    def swallowed(self, n):
        """The joined value a leading sign or dot wrongly takes in: "-a + b" is read as "-(a + b)", ".pi / 2" as ".(pi / 2)"."""
        if n.type != "prefix_expression":
            return None
        sign, inner = self.text(n.children[0]), n.children[-1]
        if sign in ("!", "-", "~") and inner.type == "prefix_expression" and self.text(inner.children[0]) == ".":
            inner = inner.children[-1]
        elif sign not in ("!", "-", "~", "."):
            return None
        return inner if inner.type in JOINED and inner.id not in self.swap else None

    def joins(self, n):
        return n.type in JOINED or n.type in CHAINS and self.joined_base(n) is not None or self.swallowed(n) is not None

    def ternary(self, test, a, b):
        """"a ? b : c ? d : e" is read as "(a ? b : c) ? d : e", but the second choice belongs to "otherwise"."""
        if not isinstance(test, (Op, Chain)) and test.type == "ternary_expression":
            first, yes, no = (self.part(test, x) for x in ("condition", "if_true", "if_false"))
            return self.chosen_value(first, self.side(yes), self.ternary(no, a, b))
        return self.chosen_value(test, self.side(a), self.side(b))

    def chosen_value(self, test, a, b):
        return P("{0} if {1}, otherwise {2}", closed(whether(a)), self.test(test), whether(b))

    def split(self, n, out):
        """A joined value as [value, sign, value, sign, value] in the order written."""
        if (base := self.swallowed(n)) is not None:
            start = len(out)
            self.split(base, out)
            out[start] = Chain(n, base, out[start])
        elif n.type in CHAINS and (base := self.joined_base(n)) is not None:
            self.split(base, out)
            last = out[-1]
            if base.type in ("as_expression", "check_expression"):  # "as? Outer.Inner": the rest belongs to the type's name
                out[-1] = self.r.data[last.start_byte if not isinstance(last, str) else 0 : n.end_byte].decode("utf-8", "replace") if not isinstance(last, str) else last
            else:
                out[-1] = Chain(n, base, last)
        elif n.type not in JOINED:
            out.append(n)
        elif n.type in ("check_expression", "as_expression"):
            parts = self.all(n)
            self.split(parts[0], out)
            out += [self.text(parts[1]) if n.type == "as_expression" else "is", parts[-1]]
        else:
            a, *_, b = [c for c in self.all(n)]
            self.split(a, out)
            out.append(self.text(self.all(n)[1]))
            self.split(b, out)
        return out

    def tree(self, n):
        """The joined value put together in Swift's order; None when a sign's order is not known."""
        parts = self.split(n, [])
        if any(s not in ORDER for s in parts[1::2]) or any(not isinstance(v, (str, Chain)) and (v.type == "ternary_expression" or v.is_error) for v in parts[::2]):
            return None
        if any({"<", ">"} <= set(group.split()) for group in re.split(r" (?:&&|\|\|) ", " ".join(parts[1::2]).join("  "))):
            return None  # "Box<Int>" read as two comparisons, which Swift does not allow in a row
        at = [1]

        def climb(left, least):
            while at[0] < len(parts) and ORDER[parts[at[0]]] >= least:
                sign, right = parts[at[0]], parts[at[0] + 1]
                at[0] += 2
                if ORDER[sign] != 4:  # a cast takes a type, nothing more
                    while at[0] < len(parts) and (ORDER[parts[at[0]]] > ORDER[sign] or sign == "??" and parts[at[0]] == "??"):
                        right = climb(right, ORDER[parts[at[0]]])
                left = Op(sign, left, right, n)
            return left
        return climb(parts[0], 0)

    def bare(self, t):
        """Without the brackets around it."""
        while not isinstance(t, (Op, Chain)) and t.type == "tuple_expression" and len(self.kids(t)) == 1 and len(self.all(t)) == 3:
            t = self.kids(t)[0]
        return t

    def compound(self, t):
        return isinstance(t, Op) or not isinstance(t, Chain) and (t.type in self.COMPOUND or self.joins(t))

    @contextmanager
    def placed(self, chain):
        self.swap[chain.base.id] = chain.inner
        try:
            yield chain.whole
        finally:
            del self.swap[chain.base.id]

    def kind_name(self, t):
        return t if isinstance(t, str) else self.text(t)

    def side(self, n):
        if isinstance(n, Entry):
            return self.side(n.node)
        if isinstance(n, Op):
            return self.joint(n)
        if isinstance(n, Chain):
            with self.placed(n) as whole:
                return self.side(whole)
        if n.id in self.swap:
            return self.side(self.swap[n.id])
        inner = self.bare(n)
        text = self.say(n)
        signed = inner.type == "prefix_expression" and self.text(inner.children[0]) != "." or inner.type == "call_expression" and inner.children[0].type == "bang"
        return P("({0})", text) if inner is not n and (self.compound(inner) or signed) else text

    def value(self, n):
        if not isinstance(n, (Op, Chain)) and n.type == "nil":
            return self.say_nil(n)
        t = n
        if isinstance(n, Chain):
            with self.placed(n) as whole:
                return self.value(whole)
        if not isinstance(n, Op) and self.joins(n):
            t = self.tree(n)
            if t is None:
                return self.own_sign(n)
        if isinstance(t, Op) and t.op in ("&&", "||"):
            return P("whether {0}", self.test(t))
        return whether(self.joint(t) if isinstance(t, Op) else self.say(t))

    def bracketed(self, n):
        inner = n.children[-1] if n.type == "value_argument" else n
        text = self.value(n) if n.type != "value_argument" else self.say(n)
        key = getattr(text, "key", "")
        if key != "({0})" and (self.compound(inner) and inner.type != "lambda_literal" and " " in text or key.startswith("{0}, then ")):
            return P("({0})", text)
        return text

    def say_joined(self, n):
        t = self.tree(n)
        return self.joint(t) if t else self.own_sign(n)

    def own_sign(self, n):
        """A sign the program defines itself, between two values that have no other sign: its order among signs is not known."""
        parts = self.all(n)
        if n.type == "infix_expression" and len(parts) == 3 and parts[1].type == "custom_operator" and not any(self.joins(x) or x.type in (*JOINED, "ternary_expression") or x.id in self.swap for x in (parts[0], parts[2])):
            return P("the result of the sign {1} between {0} and {2}", closed(self.side(parts[0])), self.text(parts[1]), self.side(parts[2]))
        return self.r.unknown(n)

    say_additive_expression = say_multiplicative_expression = say_comparison_expression = say_equality_expression = say_joined
    say_conjunction_expression = say_disjunction_expression = say_nil_coalescing_expression = say_bitwise_operation = say_joined
    say_range_expression = say_infix_expression = say_check_expression = say_as_expression = say_joined

    def sum_of(self, t):
        return [*self.sum_of(t.left), t.right] if isinstance(t, Op) and t.op == "+" else [t]

    def part_of_join(self, t):
        """A side of a joined value. One that has more words after its value keeps to itself."""
        text = self.held(t)
        key = getattr(text, "key", "")
        return P("({0})", text) if key in (STOPS, FAILS, *TRIES.values()) or key in NEGATED else text

    def held(self, n):
        """A side used as a value: one that asks a yes/no question says "whether"."""
        text = self.side(n)
        if getattr(text, "key", "") == "{0}, if available" and whether(text.parts[0]) is not text.parts[0]:
            return P("({0})", P(text.key, whether(text.parts[0])))
        asked = whether(text)
        return text if asked is text else P("({0})", asked)

    def truth(self, a, b, sign):
        """"a.isEmpty == false" is plainly "a is not empty". None when neither side is such a question next to true or false."""
        for one, other in ((a, b), (b, a)):
            if isinstance(other, (Op, Chain)) or other.type != "boolean_literal" or not isinstance(one, (Op, Chain)) and "?" in self.text(one):
                continue  # behind a "?" there may be no answer at all, which equals neither
            text = self.side(one)
            if whether(text) is not text:
                asked = self.test(one)
                return asked if (self.text(other) == "true") == (sign in ("==", "===")) else unary("not", asked)
        return None

    def joint(self, t):
        sign, a, b = t.op, t.left, t.right
        if sign in ("==", "!=") and (plain := self.truth(a, b, sign)) is not None:
            return plain
        if sign == "is":
            return P("{0} is a kind of {1}", closed(self.side(a)), self.kind_name(b))
        if sign == "as":
            return P("{0} treated as {1}", closed(self.held(a)), self.kind_name(b))
        if sign == "as?":
            return P("{0} as a {1}, or nothing if it is something else", closed(self.held(a)), self.kind_name(b))
        if sign == "as!":
            return P(FAILS, self.cast(self.held(a), self.kind_name(b)))
        if sign in ("...", "..<"):
            return P("the numbers from {0} to {1}" if sign == "..." else "the numbers from {0} to just before {1}", closed(self.side(a)), self.side(b))
        if sign == "~=":
            return P("{1} fits {0}", closed(self.side(a)), self.side(b))
        if sign in WRAPPING:
            return P(WRAPPING[sign], closed(self.side(a)), self.side(b))
        if sign in ("==", "!="):
            nil = lambda x: not isinstance(x, (Op, Chain)) and self.bare(x).type == "nil"
            if nil(a) or nil(b):
                other = a if nil(b) else b
                return P("{0} is set" if sign == "!=" else "{0} is not set", self.held(other))
        if sign == "+":
            parts = self.sum_of(t)
            if any(not isinstance(p, (Op, Chain)) and p.type in self.TEXTS for p in parts):
                return self.joined([self.held(p) for p in parts])
        if sign in ("&&", "||"):
            return binary(SIGNS[sign], self.test(a, True), self.test(b, True))
        side = self.held if ORDER[sign] == 2 else self.part_of_join
        return binary(SIGNS.get(sign, sign), side(a), side(b))

    def test(self, n, within=False):
        if isinstance(n, Chain):
            with self.placed(n) as whole:
                return self.test(whole, within)
        if not isinstance(n, Op):
            if n.id in self.swap:
                return self.test(self.swap[n.id], within)
            if n.type == "tuple_expression" and len(self.kids(n)) == 1:
                inner = self.kids(n)[0]
                text = self.test(inner)
                return P("({0})", text) if within and self.compound(inner) else text
            if self.joins(n):
                t = self.tree(n)
                if t is None:
                    return self.r.unknown(n)
                return self.test(t, within)
        elif n.op in ("&&", "||", "??") or n.op in ORDER and ORDER[n.op] == 2 or n.op in ("is",):
            return self.joint(n)
        text = self.joint(n) if isinstance(n, Op) else self.say(n)
        if isinstance(n, Op) or n.type != "boolean_literal" and (not isinstance(text, Phrase) or text.key in NAMING):
            name = n
            if not isinstance(n, Op) and n.type == "call_expression":
                name = self.called(n)[1]
            if isinstance(text, Phrase) and text.key == "{0}, if available":
                text = text.parts[0]
            last = "" if isinstance(name, Op) else re.split(r"\W", self.text(name).rstrip("()"))[-1]
            if getattr(text, "key", "") in (STOPS, FAILS, *TRIES.values()):
                text = P("({0})", text)
            return P("{0} is true" if YES_OR_NO.match(last) else self.TRUTH, text)
        return text

    # ---- Simple values ----
    plain = Common.plain
    say_integer_literal = say_real_literal = say_hex_literal = say_oct_literal = say_bin_literal = say_type_identifier = plain
    say_user_type = say_identifier = say_special_literal = say_custom_operator = say_regex_literal = plain
    say_array_type = say_dictionary_type = say_optional_type = plain
    say_boolean_literal = lambda self, n: P(self.text(n)) if self.text(n) == "true" else P("false")
    say_nil = lambda self, n: P("nothing (nil)")
    say_self_expression = lambda self, n: THIS
    say_super_expression = lambda self, n: P("the class this one is based on")
    say_wildcard_pattern = lambda self, n: P("anything")
    say_bang = plain

    def say_simple_identifier(self, n):
        text = self.text(n)
        if text in ("$0", "$1", "$2"):
            return P({"$0": "the first value handed in", "$1": "the second value handed in", "$2": "the third value handed in"}[text])
        return text

    # ---- Text ----
    def say_line_string_literal(self, n):
        hashes = len(self.text(n)) - len(self.text(n).lstrip("#"))
        quote = 3 if self.text(n)[hashes:].startswith('"""') else 1
        parts, at = [], n.start_byte + hashes + quote
        stop = n.end_byte - hashes - quote
        holes, kids = [], n.children
        for i, c in enumerate(kids):
            if c.type in ("\\(", "\\#("):
                end = next((k for k in kids[i + 1 :] if k.type == ")"), None)
                holes.append((c.start_byte, end.end_byte if end else stop, [k for k in kids[i + 1 :] if k.type == "interpolated_expression" and (not end or k.end_byte <= end.start_byte)]))
            elif c.type == "raw_str_interpolation":
                holes.append((c.start_byte, c.end_byte, self.kids(c)))

        def words(a, b):
            text = self.r.data[a:b].decode("utf-8", "replace")
            if quote == 3:
                if not hashes:  # a backslash at the end of a line joins it to the next
                    text = re.sub(r"(?<!\\)\\\n[ \t]*", "", text)
                text = "\n".join(l.strip() for l in text.split("\n")).strip("\n")
            if text:
                parts.append(q(text))

        for first, last, inner in holes:
            words(at, first)
            at = last
            values = [c for c in inner if c.type == "interpolated_expression"]
            parts.append(self.filled(values) if values else self.r.unknown(n))
        words(at, stop)
        if not parts:
            return '""'
        return P("{0} as text", parts[0]) if len(parts) == 1 and holes else self.joined(parts)

    say_multi_line_string_literal = say_raw_string_literal = say_line_string_literal

    def filled(self, values):
        """What stands in \\( … ): a value, at times with a format."""
        first, *rest = values
        value = self.part(first, "value") or self.kids(first)[-1]
        text = self.held(value)
        if self.compound(value) or value.type == "tuple_expression":
            text = P("({0})", text) if getattr(text, "key", "") != "({0})" else text
        if not rest:
            return text
        label = self.first(rest[0], "value_argument_label")
        if len(rest) == 1 and label and self.text(label) in ("specifier", "format"):
            return P("{0} in the format {1}", text, self.say(self.kids(rest[0])[-1]))
        return self.r.unknown(first.parent)

    # ---- Signs in front and behind ----
    def leading(self, n):
        """The "!" or "-" the parser tied to the first name of a chain: it is meant for all of it."""
        at = n
        while at.type in CHAINS:
            at = self.swap.get(at.children[0].id, at.children[0])
            if isinstance(at, Chain):
                return None
            if at.type == "prefix_expression" and at.id not in self.hidden and self.text(at.children[0]) in ("!", "-", "~"):
                return at
            if at.type == "bang" and at.id not in self.hidden:
                return at
        return None

    def say(self, n):
        if isinstance(n, Chain):
            with self.placed(n) as whole:
                return self.say(whole)
        if n.id in self.swap:
            return self.say(self.swap[n.id])
        if n.type in CHAINS and self.joined_base(n) is not None or self.swallowed(n) is not None:
            return self.say_joined(n)
        if n.type in CHAINS and (sign := self.leading(n)) is not None and sign.type == "prefix_expression":
            self.hidden.add(sign.id)
            try:
                op = self.text(sign.children[0])
                return unary("not", self.test(n)) if op == "!" else unary(op, self.say(n))
            finally:
                self.hidden.discard(sign.id)
        if n.type in CHAINS and (marks := self.chain_marks(n)):
            self.hidden |= marks
            try:
                text = super().say(n)
            finally:
                self.hidden -= marks
            return P("{0}, if available", text)
        if n.type in ("simple_identifier",) and self.text(n) == "self":
            return THIS
        if n.type == "nil":
            return self.say_nil(n)
        if not n.is_named:
            return self.r.unknown(n)
        return super().say(n)

    def chain_marks(self, n):
        """Every part of a chain with a "?" in it, when not yet said."""
        ids, found, at = set(), False, n
        while at.type in CHAINS:
            ids.add(at.id)
            found |= self.optional(at)
            at = at.children[0]
        return ids if found and n.id not in self.hidden else set()

    def say_prefix_expression(self, n):
        op, value = self.text(n.children[0]), n.children[-1]
        if n.id in self.hidden:
            return self.say(value)
        if op == ".":
            return "." + self.text(self.swap.get(value.id, value))
        if op == "!":
            return unary("not", self.test(value))
        if op == "&":
            return P("{0}, lent to be changed", self.side(value))
        if op in ("-", "~", "+"):
            text = self.side(value)
            if value.id not in self.swap and value.type != "tuple_expression" and self.compound(value):
                text = P("({0})", text)
            return unary(op, text)
        return self.r.unknown(n)

    def say_postfix_expression(self, n):
        target, op = n.children[0], self.text(n.children[-1])
        if op == "!":
            value = self.side(target)
            if target.type == "tuple_expression" and self.bare(target).type == "prefix_expression":
                value = P("({0})", value)
            return P(STOPS, closed(value))
        if op == "...":
            return P("the numbers from {0} on", self.side(target))
        return self.r.unknown(n)

    def say_open_end_range_expression(self, n):
        return P("the numbers from {0} on", self.side(self.kids(n)[0]))

    def say_open_start_range_expression(self, n):
        return P("the numbers up to just before {0}" if self.text(n.children[0]) == "..<" else "the numbers up to {0}", self.side(self.kids(n)[0]))

    def say_ternary_expression(self, n):
        return self.ternary(self.part(n, "condition"), self.part(n, "if_true"), self.part(n, "if_false"))

    def say_try_expression(self, n):
        op = "".join(self.text(self.first(n, "try_operator")).split())
        inner = self.part(n, "expr") or self.kids(n)[-1]
        if op == "try" and self.unwraps(inner):
            return self.say(inner)  # "try" is how a missing value stops the test
        text = self.say(inner)
        if op == "try" and "try" in self.places:
            return text
        return P(TRIES[op], closed(text))

    def say_await_expression(self, n):
        text = unary("await", self.say(self.kids(n)[-1]))
        op = self.r.tried.get(n.start_byte)  # "try" that was hidden from the parser in a condition
        return text if op is None or op == "try" and "try" in self.places else P(TRIES[op], closed(text))

    # ---- Members ----
    def say_navigation_expression(self, n):
        on, suffix = n.children[0], self.first(n, "navigation_suffix")
        name = self.text(suffix).lstrip(".")
        text = self.text(n)
        if text.startswith("\\"):
            return P("the path to {0}", text.partition(".")[2])
        counts = name in PROPERTIES and name not in self.own_names_of_values  # a "count" the file makes itself is just a value
        if re.fullmatch(r"[A-Z]\w*(?:\.\w+)+", text) and not counts:
            return text
        kind = self.text(on).strip("( )").removeprefix("any ")
        if name == "self" and kind[:1].isupper():
            return P("the type {0}", kind)
        base = P("the type {0}", self.text(on)) if on.type == "user_type" else self.held(on)
        if name.isdigit():
            return item(name, base, True)
        if counts:
            return P(PROPERTIES[name], base)
        return member(name, base)

    def say_tuple_expression(self, n):
        kids = [c for c in self.all(n) if c.type not in ("(", ")", ",")]
        if not kids or all(c.type == "bang" for c in kids):
            return P("nothing")
        entries, name = [], None
        for i, c in enumerate(kids):
            if c.type == ":":
                continue
            if i + 1 < len(kids) and kids[i + 1].type == ":":
                name = self.text(c)
                continue
            entries.append((name, c))
            name = None
        if len(entries) == 1 and not entries[0][0]:
            return self.say(entries[0][1])
        return grouped("group", [P("{0}: {1}", k, self.value(v)) if k else P("({0})", self.say(v)) if v.type in self.COMPOUND else self.value(v) for k, v in entries])

    def say_array_literal(self, n):
        return self.group(n, "list", [c for c in n.children if c.type not in ("[", "]", ",") and "comment" not in c.type], self.value)

    def say_dictionary_literal(self, n):
        keys, values = n.children_by_field_name("key"), n.children_by_field_name("value")
        if not keys:
            return P("an empty group")
        pairs = list(zip(keys, values))
        entry = lambda k, v: set_to(self.value(k), self.value(v))
        if len(pairs) > 1 and self.lines(n) >= 3 and (len(pairs) > 6 or any(self.lines(v) > 1 for v in values) or n.end_byte - n.start_byte > 240):
            def rows(steps):
                with steps.inside():
                    for k, v in pairs:
                        steps.add("Prepare", entry(k, v), (self.r.span(k)[0], self.r.span(v)[1]))
            self.r.apart(n, rows)
            return P("a group with {0} entries, listed below", len(pairs))
        return grouped("group", [entry(k, v) for k, v in pairs])

    def say_key_path_expression(self, n):
        return P("the path to {0}", self.text(n)[1:].lstrip("."))

    def say_selector_expression(self, n):
        return P("the function {0}", self.text(n).partition("(")[2][:-1])

    def say_availability_condition(self, n):
        inner = " ".join(self.text(n).partition("(")[2][:-1].split())
        if inner.endswith(", *"):  # the star names no extra system; the versions already listed are the condition
            inner = inner[:-3]
        return P("the system is not new enough for {0}" if self.text(n).startswith("#unavailable") else "the system is new enough for {0}", inner)

    # ---- Calls ----
    def arguments(self, n):
        """(square brackets?, the values handed over) of a call: the ones in brackets, then the closures behind it."""
        suffix, args, square = self.first(n, "call_suffix", "constructor_suffix"), [], False
        for c in suffix.children:
            if c.type == "value_arguments":
                square = c.children[0].type == "["
                args += [a for a in c.named_children if a.type == "value_argument"]
            elif c.type == "lambda_literal":
                args.append(c)
        return square, args

    def label(self, a):
        """The name a value is handed over under, "" without one."""
        if a.type == "value_argument":
            found = self.first(a, "value_argument_label")
            return self.text(found) if found else ""
        before = a.prev_sibling
        return self.text(before.prev_sibling) if before is not None and before.type == ":" and before.prev_sibling is not None else ""

    def head_of(self, n):
        """What a call is made with: the operand it really belongs to, when the parser tied it to more."""
        f = n.children[0]
        other = self.swap.get(f.id)
        return f if other is None or isinstance(other, Chain) else other

    def called(self, n):
        f = self.head_of(n)
        args = self.arguments(n)[1] if self.first(n, "call_suffix", "constructor_suffix") else []
        if f.type == "navigation_expression" and not self.creates(f):
            suffix = self.first(f, "navigation_suffix")
            on = f.children[0]
            square = on.type == "call_expression" and self.first(on, "call_suffix") and self.arguments(on)[0]
            return Entry(on) if square else on, suffix.named_children[-1], args
        return None, f, args

    def word(self, name):
        if name.type in ("simple_identifier", "integer_literal") or name.type == "navigation_expression" and self.creates(name):
            return self.text(name)
        if name.type == "prefix_expression" and self.text(name.children[0]) == ".":
            return self.text(name)
        return self.side(name)



    def creates(self, name):
        text = self.text(name)
        if name.type == "navigation_expression":  # Outer.Inner(…)
            return re.fullmatch(r"(?:[A-Z]\w*\.)+[A-Z]\w*", text) is not None and not text.rpartition(".")[2].isupper()
        if name.type == "simple_identifier" and self.from_c(name, text):
            return False
        # URL(…) and UUID() are types too
        return name.type == "simple_identifier" and text[:1].isupper() and text not in self.own_names and not FUNCTIONS.fullmatch(text)

    def from_c(self, name, text):
        """CGRectMake(0, 0, 1, 1) and AXIsProcessTrusted() are functions of Apple's C libraries, not types. Such a function never
        has labels before its values. For one that turns out to be a type, "the result of calling X" is true as well."""
        call = name.parent
        if call is None or call.type != "call_expression" or not self.first(call, "call_suffix"):
            return False
        args = self.arguments(call)[1]
        if any(self.label(a) or a.type == "lambda_literal" for a in args):
            return False
        return VERBS.match(text) is not None or C_NAMES.match(text) is not None and VERBS.search(text, 2) is not None

    def say_value_argument(self, n):
        value, name = n.children[-1], self.label(n)
        text = self.value(value) if value.is_named or value.type == "nil" else P("the operator {0}", self.text(value))
        if not name:
            return text
        return P("{0}: {1}", name, P("({0})", text) if self.compound(value) and value.type != "lambda_literal" and " " in text else text)

    def values(self, args):
        texts = []
        for a in args:
            text = boxed(self.bracketed(a))
            if a.type == "lambda_literal" and self.label(a):
                text = P("{0}: {1}", self.label(a), text)
            texts.append(text)
        return texts

    def say_call_expression(self, n):
        f = self.head_of(n)
        if re.search(r"[(,]\s*\w+\s*:\s*(?=[),])", self.text(n)) and any(a.type == "value_argument" and not a.children[-1].is_named and a.children[-1].type == ":" for a in self.arguments(n)[1]):
            return P("the function {0}", " ".join(self.text(n).split()))  # String.init(describing:) names a function
        if f.type == "bang":  # !(a && b)
            square, args = self.arguments(n)
            return unary("not", self.test(args[0].children[-1])) if len(args) == 1 else self.r.unknown(n)
        if not self.first(n, "call_suffix"):
            return self.r.unknown(n)
        square, args = self.arguments(n)
        if f.type in ("-", "~") and not square and len(args) == 1:  # -(a)
            value = args[0].children[-1]
            return unary(f.type, P("({0})", self.side(value)) if self.compound(value) else self.side(value))
        if square:
            return self.entry_at(n, f, args)
        if f.type in ("array_literal", "dictionary_literal"):
            kind = P("a list of {0}", self.text(f)[1:-1]) if f.type == "array_literal" else P("a lookup table {0}", self.text(f))
            return P("{0}, made using {1}", kind, listed(self.values(args))) if args else P("an empty list") if f.type == "array_literal" else P("an empty group")
        if f.type == "prefix_expression" and self.text(f.children[0]) == "." and args:
            return P("{0}, holding {1}", self.text(f), listed(self.values(args)))
        on, name, _ = self.called(n)
        word = self.text(name)
        if on is None and word.startswith("XCT") and word not in self.own_names and (found := self.check(word, args, False)) is not None:
            return found
        if word == "init" and on is not None and re.fullmatch(r"[A-Z][\w.]*", self.text(on)):
            return new(self.text(on), self.values(args))
        if on is None and f.type == "simple_identifier" and len(args) == 1 and not self.label(args[0]) and args[0].type == "value_argument":
            if word == "String" or word in NUMBER_KINDS:
                value = self.say(args[0])
                if self.compound(args[0].children[-1]):
                    value = P("({0})", value)
                return P("{0} as text", closed(value)) if word == "String" else self.cast(value, word)
        if found := self.special(on, word, args):
            return found
        return self.call(n)

    def special(self, on, word, args, effect=False):
        """Known calls with named values, and those on a part written as a path."""
        labels = tuple(self.label(a) for a in args)
        if on is None and word == "stride" and labels in (("from", "to", "by"), ("from", "through", "by")):
            a, b, c = (self.side(x.children[-1]) for x in args)
            words = "the numbers from {0} to just before {1}, in steps of {2}" if labels[1] == "to" else "the numbers from {0} to {1}, in steps of {2}"
            return P(words, closed(a), closed(b), c)
        if on is None or (word, labels) not in NAMED and word not in ("map", "compactMap"):
            return None  # saying what it is called on would count the rows below it twice
        kept = len(self.r.later)
        found = self.on_thing(self.side(on), word, args, effect)
        if found is None:
            del self.r.later[kept:]
        return found

    def on_thing(self, base, word, args, effect):
        """The same for a call on something already put into words."""
        labels = tuple(self.label(a) for a in args)
        if word == "map" and len(args) == 1 and not labels[0] and not self.is_list(base):
            last = args[0].children[-1] if args[0].type == "value_argument" else args[0]
            path = self.text(last)
            how = P("the path to {0}", path[1:].lstrip(".")) if path.startswith("\\") else boxed(self.say(last)) if last.is_named else P("the operator {0}", path)
            return P("{0} with its content changed by {1}", closed(base), how)
        if len(args) == 1 and not labels[0] and args[0].type == "value_argument" and self.text(args[0]).startswith("\\") and word in ("map", "compactMap"):
            return P("{1} of each item of {0}", closed(base), self.text(args[0]).partition(".")[2])
        words = NAMED.get((word, labels))
        if words and word not in self.own_names and (effect or not words[0].isupper()):
            values = [closed(base)]
            for a in args:
                last = a.children[-1] if a.type == "value_argument" else a
                values.append(boxed(self.say(last)) if last.is_named or last.type == "nil" else P("the operator {0}", self.text(last)))
            values = [closed(v) if i < len(values) - 1 else v for i, v in enumerate(values)]
            return Act(words[0].lower() + words[1:], *values) if words[0].isupper() else P(words, *values)
        return None

    def is_list(self, base):
        """Whether a value, put into words, is certainly a list: a value that may be missing has one item at most."""
        key = getattr(base, "key", None)
        if key is None:
            return self.lists.get(str(base).removeprefix("self."), False)
        if key == member("x", THIS).key:  # self.x
            return self.lists.get(str(base.parts[0]), False)
        return key in ("the numbers from {0} to {1}", "the numbers from {0} to just before {1}", "a list of {0}", "{0} in sorted order", "{0}, sorted by {1}", "the items of {0} that pass {1}", "{0} with each item changed by {1}", "{0} split at each {1}")

    def known(self, on, dotted, name, args, effect):
        found = None if on is None else self.on_thing(on, name, args, effect)
        if found is not None or any(map(self.label, args)):
            return found
        return super().known(on, dotted, name, args, effect)

    def unusual(self, a):
        return False  # known() looks at the names itself

    def entry_at(self, n, f, args):
        """a[i]: the parser reads it as a call with square brackets."""
        of = self.side(f)
        if getattr(of, "key", "") in (STOPS, "{0} as text", "{0} converted to {1}"):
            of = P("({0})", of)
        if len(args) == 2 and not self.label(args[0]) and self.label(args[1]) == "default":
            return P("the entry at {0} in {1}, or {2} if there is none", self.say(args[0]), of, self.say(args[1].children[-1]))
        if len(args) != 1 or self.label(args[0]):
            return P("the entry at {0} in {1}", listed(self.values(args)), of) if args else self.r.unknown(n)
        key = args[0].children[-1]
        if self.text(key) == "...":
            return P("all of {0}", of)
        if key.type in ("open_end_range_expression", "postfix_expression") and self.text(key.children[-1]) == "...":
            return P("the part of {1} from position {0} on", closed(self.side(key.children[0])), of)
        if key.type == "open_start_range_expression" and self.text(key.children[0]) == "..<":
            return P("the part of {1} before position {0}", closed(boxed(self.side(key.children[-1]))), of)
        if key.type == "range_expression":
            t = self.tree(key)
            if t and t.op == "..<":
                return P("the part of {0} from position {1} to just before {2}", closed(of), closed(self.side(t.left)), self.side(t.right))
        return item(self.value(key), of, key.type == "integer_literal")

    def say_constructor_expression(self, n):
        kind = self.part(n, "constructed_type") or self.kids(n)[0]
        square, args = self.arguments(n)
        return new(self.text(kind), self.values(args))

    # ---- Test checks ----
    def unwraps(self, n):
        """XCTUnwrap(x) and #require(x): the value, or the test stops."""
        if n.type == "macro_invocation":
            return self.text(n).startswith("#require")
        return n.type == "call_expression" and self.text(n.children[0]) == "XCTUnwrap"

    def check(self, word, args, effect):
        """A check of XCTest or Swift Testing in plain words; None for a shape that is not known."""
        closures = [a for a in args if a.type == "lambda_literal"]
        plain = [a.children[-1] for a in args if a.type == "value_argument" and not self.label(a)]
        named = {self.label(a): a.children[-1] for a in args if a.type == "value_argument" and self.label(a)}
        if set(named) - {"accuracy", "throws", "file", "line", "sourceLocation"} or "throws" in named and word not in ("expect", "require"):
            return None
        need = 2 if word in COMPARES else 0 if word == "XCTFail" or "throws" in named else 1
        if len(plain) not in (need, need + 1):
            return None
        note = plain[need] if len(plain) > need else None
        if "throws" in named:  # #expect(throws: Kind.self) { one step }
            body = self.statements(closures[0]) if len(closures) == 1 else None
            if word != "expect" or body is None or len(self.kids(body)) != 1:
                return None
            step = self.kids(body)[0]
            kind = self.text(named["throws"])
            done = self.done(self.kids(step)[-1] if step.type == "try_expression" else step)
            text = P("Check that this raises no error: {0}", done) if kind == "Never.self" else P("Check that this raises {0}: {1}", self.say(named["throws"]), done)
        elif closures:
            return None
        elif word in ("XCTAssertEqual", "XCTAssertNotEqual") and "accuracy" not in named and (found := self.truth(plain[0], plain[1], COMPARES[word])) is not None:
            text = P("Check that {0}", found)
        elif word in COMPARES:
            a, b = self.held(plain[0]), self.held(plain[1])
            if "accuracy" in named:
                if word not in ("XCTAssertEqual", "XCTAssertNotEqual"):
                    return None
                text = P("Check that {0} is within {2} of {1}" if word == "XCTAssertEqual" else "Check that {0} is not within {2} of {1}", a, b, self.side(named["accuracy"]))
            else:
                sign = COMPARES[word]
                text = P("Check that {0}", binary(SIGNS.get(sign, sign), a, b))
        elif word in ("XCTAssert", "XCTAssertTrue", "expect"):
            text = P("Check that {0}", self.test(plain[0]))
        elif word == "XCTAssertFalse":
            text = P("Check that {0}", unary("not", self.test(plain[0])))
        elif word in ("XCTAssertNil", "XCTAssertNotNil"):
            text = P("Check that {0}", P("{0} is not set" if word == "XCTAssertNil" else "{0} is set", self.held(plain[0])))
        elif word == "XCTFail":
            text = P("Record that the test has failed")
        elif word in ("XCTAssertThrowsError", "XCTAssertNoThrow"):
            inner = plain[0]
            while inner.type in ("try_expression", "await_expression"):
                inner = self.kids(inner)[-1]
            words = "Check that this raises an error: {0}" if word == "XCTAssertThrowsError" else "Check that this raises no error: {0}"
            text = P(words, self.done(inner) if inner.type == "call_expression" else self.value(inner))
        elif word in ("XCTSkipIf", "XCTSkipUnless"):
            text = P("Skip this test if {0}" if word == "XCTSkipIf" else "Skip this test unless {0}", self.test(plain[0]))
        elif word in ("require", "XCTUnwrap"):
            asked = plain[0].type in ("comparison_expression", "equality_expression", "conjunction_expression", "disjunction_expression", "prefix_expression", "check_expression")
            if word == "require" and (effect or asked):
                text = P("Stop the test unless {0}", self.test(plain[0]))
            else:
                text = P(UNWRAPS, closed(self.value(plain[0])))
        else:
            return None
        return P("{0}. {1}", text, P("The note on failure is {0}", self.say(note))) if note is not None else text

    def say_macro_invocation(self, n):
        name = self.text(self.first(n, "simple_identifier") or n.children[1])
        args = self.arguments(n)[1] if self.first(n, "call_suffix") else []
        if name in ("expect", "require") and (found := self.check(name, args, False)) is not None:
            return found
        return P("the shortcut {0} with {1}", name, listed(self.values(args))) if args else P("the shortcut {0}", name)

    # ---- Closures ----
    def params_of_closure(self, n):
        kind = self.first(n, "lambda_function_type")
        found = self.first(kind, "lambda_function_type_parameters") if kind else None
        names = [self.text(self.part(p, "name") or self.first(p, "simple_identifier") or p) for p in self.kids(found)] if found else []
        if all(x == "_" for x in names):
            return []
        return [P("a value it ignores") if x == "_" else THIS if x == "self" else x for x in names]

    def say_lambda_literal(self, n):
        return self.captured(n, self.handed_over(n))

    def captured(self, n, text):
        """[weak self], [unowned x], [name = value]: how the function holds on to what it uses."""
        kept, weak, unowned = [], [], []
        captures = self.first(n, "capture_list")
        for c in self.kids(captures) if captures else []:
            mode = self.first(c, "ownership_modifier")
            parts = [x for x in self.all(c) if x.type not in ("ownership_modifier", "=")]
            name = self.text(parts[0])
            value = parts[-1] if len(parts) > 1 and self.text(parts[-1]) != name else None
            said = set_to(name, self.value(value)) if value is not None else THIS if name == "self" else name
            if mode is not None:
                (weak if self.text(mode) == "weak" else unowned).append(said)
            elif value is not None or name != "self":  # [self] only allows the word to be left out
                kept.append(said)
        if kept:
            text = P("{0}, keeping {1} as it is now", text, listed(kept))
        if weak:
            text = P("{0}, without keeping {1} alive", text, listed(weak))
        if unowned:
            text = P("{0}, without keeping {1} alive but counting on it being there", text, listed(unowned))
        return text

    def handed_over(self, n):
        params, body = self.params_of_closure(n), self.statements(n)
        given = listed(params)
        steps_ = self.kids(body) if body else []
        if not steps_:
            return P("a function that does nothing")
        one = steps_[0] if len(steps_) == 1 else None
        if one is not None and one.type == "assignment" and given:
            return P("a small function: given {0}, it does this: {1}", given, self.inline_change(one))
        inner = one
        while inner is not None and inner.type in ("await_expression", "try_expression"):
            inner = self.kids(inner)[-1]
        if one is not None and self.is_value(one) and (inner.type != "call_expression" or self.hands_back(n, inner)):
            result = self.value(one)
            text = P("a small function: given {0}, it gives {1}", given, result) if given else P("a small function that gives {0}", result)
        else:
            self.r.apart(n, lambda steps: self.closure(n, given, body, steps))
            text = P("a function given {0}, shown below", given) if given else P("a function, shown below")
        return P("{0}, to be run on the main thread", text) if any(c.type == "attribute" and "MainActor" in self.text(c) for c in n.children) else text

    def inline_change(self, n):
        done = self.change(n)
        if done.key == "{0}, if available":
            return P(done.key, inside(done.parts[0]))
        return inside(done)

    def is_value(self, n):
        return n.type not in ("assignment", "control_transfer_statement", "property_declaration", "if_statement", "guard_statement", "for_statement", "while_statement",
                              "repeat_while_statement", "switch_statement", "do_statement", "statement_label", "function_declaration") and not (n.type == "simple_identifier" and self.text(n) in ("return", "break", "continue"))

    def hands_back(self, closure, call):
        """Whether a closure that is only a call is used for what it gives."""
        f = call.children[0]
        if self.creates(f) or f.type in ("constructor_expression", "prefix_expression"):
            return True
        owner = closure.parent
        while owner is not None and owner.type in ("call_suffix", "value_arguments", "value_argument"):
            owner = owner.parent
        return owner is not None and owner.type == "call_expression" and self.text(self.called(owner)[1]) in GIVING

    def closure(self, n, given, body, steps):
        label = P("The function given {0}", given) if given else P("The function used here")
        steps.add("Function", label, n, body)
        kept = steps.name, self.places, self.gives, self.depth_of_scope, self.in_type
        steps.name, self.places, self.gives, self.depth_of_scope, self.in_type = P("this function"), [], None, 0, False
        with steps.inside(label):
            self.block(body, steps)
        steps.name, self.places, self.gives, self.depth_of_scope, self.in_type = kept
        self.r.cover(*[self.r.span(n)[1]] * 2)

    # ---- if and switch used as values ----
    def say_if_statement(self, n):
        self.r.apart(n, lambda steps: self.chosen(n, steps))
        return P("the value chosen below")

    def chosen(self, n, steps):
        kept, self.gives = self.gives, "case"
        with steps.inside():
            self.step_if_statement(n, steps)
        self.gives = kept

    def say_switch_statement(self, n):
        self.r.apart(n, lambda steps: self.chosen_case(n, steps))
        return P("the outcome of the case chosen below using {0}", self.say(self.part(n, "expr")))

    def chosen_case(self, n, steps):
        kept, self.gives = self.gives, "case"
        with steps.inside():
            self.cases(n, steps)
        self.gives = kept
        self.r.cover(*[self.r.span(n)[1]] * 2)

    # ---- Effects ----
    def done(self, e):
        if e.type == "call_expression" and not self.joins(e):
            f = e.children[0]
            if f.type != "bang" and self.first(e, "call_suffix") and (marks := self.chain_marks(e)) and self.leading(e) is None:
                self.hidden |= marks
                try:
                    return P("{0}, if available", self.done(e))
                finally:
                    self.hidden -= marks
            if f.type != "bang" and self.first(e, "call_suffix") and self.leading(e) is None:
                square, args = self.arguments(e)
                on, name, _ = self.called(e)
                word = self.text(name)
                if on is None and word.startswith("XCT") and word not in self.own_names and (found := self.check(word, args, True)) is not None:
                    return found
                if on is None and word in ("assert", "precondition") and args and not any(map(self.label, args)):
                    text = P("Stop with an error unless {0}", self.test(args[0].children[-1]))
                    return P("{0}. {1}", text, P("The error says {0}", self.say(args[1]))) if len(args) > 1 else text
                if on is not None and word == "async" and self.text(on) == "DispatchQueue.main" and len(args) == 1:
                    return P("Run this on the main thread, without waiting here: {0}", self.say(args[0]))
                if on is not None and word == "async" and re.fullmatch(r"DispatchQueue\.global\(.*\)", self.text(on)) and len(args) == 1:
                    return P("Start this at the same time, without waiting for it: {0}", self.say(args[0]))
                if on is None and word == "Task" and args and args[-1].type == "lambda_literal":
                    text = self.say(args[-1])
                    text = P("Start this at the same time, without waiting for it: {0}", text)
                    return P("{0}, using {1}", text, listed(self.values(args[:-1]))) if len(args) > 1 else text
                if not square and (found := self.special(on, word, args, True)) is not None:
                    return capital(found) if isinstance(found, Act) else as_step(found)
                if on is not None and word == "init" and self.text(on) in ("self", "super"):
                    given = self.values(args)
                    text = P("Start with the setup of the class this one is based on") if self.text(on) == "super" else P("Start with another setup of this class")
                    return P("{0}, using {1}", text, listed(given)) if given else text
                if not square and not f.type == "prefix_expression" and not f.type.endswith("literal") and self.leading(e) is None:
                    value = self.say_call_expression(e) if on is None and word in NUMBER_KINDS + ["String", "stride"] else self.call(e, True)
                    return as_step(self.chained(value))
        if e.type == "try_expression":
            op = "".join(self.text(self.first(e, "try_operator")).split())
            value = self.part(e, "expr") or self.kids(e)[-1]
            inner = self.done(value)
            if op == "try" and self.unwraps(value):
                return inner
            return inner if op == "try" and "try" in self.places else P(TRIES[op], inner)
        if e.type == "await_expression":
            return P("Wait for: {0}", self.say(self.kids(e)[-1]))
        if e.type == "postfix_expression" and self.text(e.children[-1]) == "!" and e.children[0].type in ("call_expression", "await_expression"):
            return P(STOPS, self.done(e.children[0]))
        if e.type == "assignment":
            return self.change(e)
        if e.type == "infix_expression" and (sign := self.text(e.children[1])).endswith("=") and sign[:-1] in WRAPPING:
            left = self.say(e.children[0])
            return P("Set {0} to {1}", left, P(WRAPPING[sign[:-1]], left, self.side(e.children[-1])))
        if e.type == "macro_invocation":
            name = self.text(self.first(e, "simple_identifier") or e.children[1])
            if name in ("expect", "require") and self.first(e, "call_suffix") and (found := self.check(name, self.arguments(e)[1], True)) is not None:
                return found
            text = self.say(e)
            return P("Use the shortcut {0} with {1}" if len(text.parts) > 1 else "Use the shortcut {0}", *text.parts)
        return super().done(e)

    def change(self, e):
        target, sign, result = self.part(e, "target"), self.text(self.part(e, "operator")), self.part(e, "result")
        inner = self.kids(target)[0] if target.type == "directly_assignable_expression" and self.kids(target) else target
        op = sign[:-1]
        if inner.type == "navigation_expression" and (marks := self.chain_marks(inner)):
            self.hidden |= marks  # said once, at the end of the sentence
            try:
                return P("{0}, if available", self.change(e))
            finally:
                self.hidden -= marks
        if inner.type == "simple_identifier" and self.text(inner) == "_" and not op:
            return self.done(result)
        if inner.type == "tuple_expression" and not op:
            return P("Set {0} to the parts of {1}", listed(self.say(c) for c in self.kids(inner)), self.value(result))
        if inner.type == "navigation_expression":
            on, name = inner.children[0], self.text(self.first(inner, "navigation_suffix")).lstrip(".")
            left = self.say(inner) if name in PROPERTIES else self.say_navigation_expression(inner)
        else:
            left = self.say(inner)
        right = self.held(result) if op else self.value(result)
        if op in ("", "+", "-", "*", "/"):
            return assign(op or "=", left, right)
        if op in WRAPPING or op in ORDER and op not in ("==", "!=", "<=", ">="):
            joined = P(WRAPPING[op], left, right) if op in WRAPPING else binary(SIGNS.get(op, op), left, right)
            return P("Set {0} to {1}", left, joined)
        return P("the code {0}", code(self.text(e))) if self.r.unknown(e) else None

    # ---- Statements ----
    def block(self, n, steps, skip=None):
        if n.type == "function_body":
            inner = self.statements(n)
            return self.block(inner, steps) if inner else None
        if n.type == "statements" and self.split_return(n):
            kids, i = self.kids(n), 0
            while i < len(kids):
                if i + 1 < len(kids) and self.bare_return(kids[i]) and self.gives_back and self.is_value(kids[i + 1]):
                    at = (self.r.span(kids[i])[0], self.r.span(kids[i + 1])[1])
                    steps.add("Return", P("Return {0}", self.value(kids[i + 1])), at)
                    self.r.later, i = [], i + 2
                else:
                    self.step(kids[i], steps)
                    i += 1
            return
        if n.type == "statements" and self.gives:
            kids = self.kids(n)
            if len(kids) == 1 and self.is_value(kids[0]) and not self.is_action(kids[0]):
                words = "Return {0}" if self.gives == "return" else "The outcome of this case is {0}"
                steps.add("Return", P(words, self.value(kids[0])), kids[0])
                self.r.later = []
                return
        super().block(n, steps, skip)

    def bare_return(self, n):
        return self.text(n) == "return"

    def split_return(self, n):
        """"return" alone on its line hands back what stands on the next one."""
        return self.gives_back and any(map(self.bare_return, self.kids(n)[:-1]))

    def is_action(self, n):
        """A call that only does something, such as stopping the program."""
        return n.type == "call_expression" and self.text(n.children[0]) in ("fatalError", "preconditionFailure", "assertionFailure", "print")

    def body(self, label, body, steps, kind=None, at=None):
        kept, self.depth_of_scope = self.depth_of_scope, self.depth_of_scope + 1
        with steps.inside(label):
            if body is None or not self.kids(body):
                if at is not None:
                    steps.add("Prepare", P("Do nothing here"), at)
            elif kind:
                with self.place(kind):
                    self.block(body, steps)
            else:
                self.block(body, steps)
        self.depth_of_scope = kept

    def step_statements(self, n, steps):
        self.block(n, steps)

    def step_simple_identifier(self, n, steps):
        word = self.text(n)
        if word == "fallthrough":
            return steps.add("Exit", P("Go on into the next case"), n)
        if word in ("return", "break", "continue"):
            return self.leave(n, word, None, steps)
        self.simple(n, [n], steps)

    def step_control_transfer_statement(self, n, steps):
        first = n.children[0]
        word = "throw" if first.type == "throw_keyword" else self.text(first)
        result = self.part(n, "result") or next((c for c in n.named_children[0 if word != "throw" else 1 :] if "comment" not in c.type), None)
        self.leave(n, word, result, steps)

    def leave(self, n, word, result, steps):
        if word == "return":
            steps.add("Return", P("Return {0}", self.value(result)) if result else P("Leave this function"), n)
        elif word == "yield" and result:
            steps.add("Return", P("Hand out {0}", self.value(result)), n)
        elif word == "throw" and result:
            steps.add("Exit", self.raises(self.say(result), steps), n)
        elif word == "break":
            steps.add("Exit", P("Leave the {0} loop", self.text(result)) if result else P("Leave this case") if self.places[-1:] == ["choice"] else P("Leave the loop"), n)
        elif word == "continue":
            steps.add("Exit", P("Skip to the next round of the {0} loop", self.text(result)) if result else P("Skip to the next loop round"), n)
        else:
            steps.unknown(n)

    def step_statement_label(self, n, steps):
        steps.add("Prepare", P("The part below is called {0}", self.text(n).rstrip(":")), n)

    def step_assignment(self, n, steps):
        steps.add("Action", self.change(n), n)

    def step_call_expression(self, n, steps):
        f = n.children[0]
        if f.type == "simple_identifier" and self.text(f) == "defer":
            square, args = self.arguments(n)
            body = self.statements(args[0]) if len(args) == 1 and args[0].type == "lambda_literal" else None
            if body is not None:
                kids = self.kids(body)
                if not self.depth_of_scope and len(kids) == 1 and kids[0].type in ("call_expression", "assignment"):
                    return steps.add("Prepare", P("When this function ends, however it ends: {0}", self.done(kids[0])), n)
                label = P("When this part ends, however it ends, do the steps below")
                steps.add("Prepare", label, n, body)
                return self.body(label, body, steps, at=n)
        self.simple(n, [n], steps)

    def simple(self, n, values, steps):
        if len(values) == 1 and values[0].type in ("if_statement", "switch_statement"):
            return steps.unknown(n)
        super().simple(n, values, steps)

    # Conditions
    def clauses(self, n):
        """The parts of a condition, cut at the commas, and the index where its body opens."""
        kids, out, current, i, depth = self.all(n), [], [], 1, 0
        while i < len(kids) and kids[i].type not in ("{", "else"):
            depth += (kids[i].type == "(") - (kids[i].type == ")")
            if kids[i].type == "," and not depth:
                out.append(current)
                current = []
            else:
                current.append(kids[i])
            i += 1
        return [*out, current], i

    def condition(self, n):
        parts, _ = self.clauses(n)
        texts = []
        for c in parts:
            text = self.clause(n, c)
            if len(parts) > 1 and getattr(text, "key", "") in ("{0} or {1}", "{0} fits the pattern {1}"):
                text = P("({0})", text)
            texts.append(text)
        out = texts[0]
        for t in texts[1:]:
            out = P("{0} and {1}", out, t)
        return out

    def clause(self, n, c):
        signs = [x.type for x in c]
        if not c or any(x.is_error for x in c):
            return self.r.unknown(n)
        if signs[0] == "value_binding_pattern":
            if len(c) >= 2 and c[1].type == "simple_identifier":
                name = self.text(c[1])
                if "=" not in signs:
                    return P("{0} has a value", name)
                value = c[signs.index("=") + 1 :]
                if len(value) == 1:
                    if value[0].type == "as_expression" and self.text(self.kids(value[0])[1]) == "as?" and (t := self.tree(value[0])) is not None and t.op == "as?":
                        return P("{0} is of the kind {1}, called {2} from here on", closed(self.side(t.left)), self.text(t.right), name)
                    if self.text(value[0]) in (name, "self." + name):
                        return P("{0} has a value", self.side(value[0]))
                    return P("{0} has a value, called {1} from here on", closed(self.side(value[0])), name)
            elif "=" in signs and len(c) - signs.index("=") == 2:
                return P("{0} has a value, called {1} from here on", closed(self.side(c[-1])), " ".join(self.text(x) for x in c[1 : signs.index("=")]))
        elif signs[0] == "case" and "=" in signs and len(c) - signs.index("=") == 2:
            return P("{0} fits the pattern {1}", closed(self.part_of_join(c[-1])), self.pattern(c[1 : signs.index("=")]))
        elif len(c) == 1:
            return self.test(c[0])
        return self.r.unknown(n)

    def step_if_statement(self, n, steps, word="If {0}", tag="Check", at=None):
        label = P(word, self.condition(n))
        kids, i = self.all(n), self.clauses(n)[1]
        rest = kids[i:]
        body = rest[1] if len(rest) > 1 and rest[1].type == "statements" else None
        other = next((k for k, c in enumerate(rest) if c.type == "else"), None)
        start = at or n
        if body is not None:
            steps.add(tag, label, start, body, test=tag == "Else")
        else:
            end = rest[other] if other is not None else n
            steps.add(tag, label, (self.r.span(start)[0], self.r.span(rest[0])[0] if rest else self.r.span(n)[1]), test=tag == "Else")
        self.body(label, body, steps, at=rest[0] if rest else n)
        if other is None:
            return
        tail = rest[other + 1 :]
        if tail and tail[0].type == "if_statement":
            return self.step_if_statement(tail[0], steps, "Otherwise, if {0}", "Else", rest[other])
        inner = tail[1] if len(tail) > 1 and tail[1].type == "statements" else None
        label = P("Otherwise")
        if inner is not None:
            steps.add("Else", label, rest[other], inner)
            self.body(label, inner, steps)
        else:
            steps.add("Else", label, rest[other])
            self.body(label, None, steps, at=tail[0] if tail else rest[other])
        self.r.cover(*[self.r.span(n)[1]] * 2)

    def step_guard_statement(self, n, steps):
        label = P("Unless {0}", self.condition(n))
        body = self.statements(n)
        steps.add("Guard", label, n, body) if body is not None else steps.add("Guard", label, n)
        self.body(label, body, steps, at=n)

    def step_while_statement(self, n, steps):
        parts, i = self.clauses(n)
        body = self.statements(n)
        forever = len(parts) == 1 and len(parts[0]) == 1 and self.text(parts[0][0]) == "true"
        label = P("Repeat forever") if forever else P("Repeat while {0}", self.condition(n))
        steps.add("Loop", label, n, body) if body is not None else steps.add("Loop", label, n)
        self.body(label, body, steps, "loop", at=n)

    def step_repeat_while_statement(self, n, steps):
        body = self.statements(n)
        kids = self.all(n)
        at = next(i for i, c in enumerate(kids) if c.type == "while")
        test = kids[at + 1 :]
        label = P("Do the following, then repeat while {0}", self.test(test[0]) if len(test) == 1 else self.r.unknown(n))
        steps.add("Loop", label, n, body) if body is not None else steps.add("Loop", label, n)
        self.r.cover(self.r.span(n)[1], self.r.span(n)[1])
        self.body(label, body, steps, "loop", at=n)

    def step_for_statement(self, n, steps):
        kids = self.all(n)
        where = self.first(n, "where_clause")
        body = self.statements(n)
        pattern, of = self.part(n, "item"), self.part(n, "collection")
        if pattern is None or of is None:
            return steps.unknown(n)
        inner = self.all(pattern)
        if inner and inner[0].type == "case":
            name = self.pattern(inner[1:])
            label = P("For each entry of {1} that fits the pattern {0}", name, self.say(of))
        else:
            text = self.text(pattern)
            waiting = any(c.type == "await" for c in kids)
            words = "For each {0} in {1}, waiting for each one" if waiting else "For each {0} in {1}"
            label = P("Repeat once for each of {0}", self.say(of)) if text == "_" and not waiting else P(words, text, self.say(of))
        if where is not None:
            label = P("{0}, only where {1}", label, self.test(self.kids(where)[-1]))
        steps.add("Loop", label, n, body) if body is not None else steps.add("Loop", label, n)
        self.body(label, body, steps, "loop", at=n)

    # Choices
    def pattern(self, tokens, bound=False):
        """The words of a case, from its signs and names in the order written. `bound`: a "let" stands in front, so
        the bare names inside are new names."""
        tokens = list(tokens)
        while len(tokens) == 1 and tokens[0].type == "pattern":
            tokens = self.all(tokens[0])
        if not tokens:
            return P("anything")
        types = [t.type for t in tokens]
        if types[0] == "value_binding_pattern":
            rest = tokens[1:]
            if len(rest) == 1 and rest[0].type in ("simple_identifier", "pattern"):
                return P("anything (called {0})", self.text(rest[0]))
            if len(rest) == 2 and rest[1].type == "?":
                return P("a value that is not missing (called {0})", self.text(rest[0]))
            return self.pattern(rest, True)
        if types[0] == "is":
            return P("anything of the kind {0}", self.text(tokens[-1]))
        if "as" in types:
            at = types.index("as")
            name = re.sub(r"^(?:let|var)\s+", "", " ".join(self.text(t) for t in tokens[:at]))
            return P("anything of the kind {0} (called {1})", self.text(tokens[-1]), name)
        if types[-1] == "?" and len(tokens) == 2:
            return P("a value that is not missing (called {0})", self.text(tokens[0]))
        if "(" in types and types[-1] == ")":
            at = types.index("(")
            head = "".join(self.text(t) for t in tokens[:at])
            items, group = [], []
            for t in tokens[at + 1 : -1]:
                if t.type == ",":
                    items.append(group)
                    group = []
                else:
                    group.append(t)
            items.append(group)
            words = []
            for g in items:
                if len(g) > 2 and g[1].type == ":":
                    words.append(P("{0}: {1}", self.text(g[0]), self.pattern(g[2:], bound)))
                elif len(g) == 1 and g[0].type == "simple_identifier" and bound:
                    words.append(P("anything (called {0})", self.text(g[0])))
                else:
                    words.append(self.pattern(g, bound))
            if not head:
                return grouped("group", words)
            return P("{0}, holding {1}", head, listed(words))
        if types[0] in (".", "user_type"):
            return "".join(self.text(t) for t in tokens)
        if len(tokens) == 1:
            t = tokens[0]
            if bound and t.type == "simple_identifier":
                return P("anything (called {0})", self.text(t))
            return self.say(t) if t.type != "wildcard_pattern" and self.text(t) != "_" else P("anything")
        return P("the code {0}", code(" ".join(self.text(t) for t in tokens))) if self.r.unknown(tokens[0]) else None

    def cases(self, n, steps):
        for c in self.kids(n):
            if c.type != "switch_entry":
                if c != self.part(n, "expr"):
                    steps.unknown(c)
                continue
            body = self.statements(c)
            patterns = [p for p in c.named_children if p.type == "switch_pattern"]
            kids = self.all(c)
            unknown_ = self.first(c, "modifiers")
            where = next((i for i, k in enumerate(kids) if k.type == "where_keyword"), None)
            if self.first(c, "default_keyword"):
                label = P("If it is a case added after this was written") if unknown_ and "unknown" in self.text(unknown_) else P("If no case matches")
            else:
                label = P("Case {0}", self.either([self.pattern(self.all(p)) for p in patterns]))
                if where is not None:
                    label = P("{0}, if {1}", label, self.test(kids[where + 1])) if len(patterns) == 1 else P("{0}, if {1}", label, self.r.unknown(c))
            steps.add("Case", label, c, body) if body is not None else steps.add("Case", label, c)
            with steps.inside(label), self.place("choice"):
                if body is not None:
                    self.block(body, steps)

    def step_switch_statement(self, n, steps):
        value = self.part(n, "expr")
        opened = next(c for c in n.children if c.type == "{")
        steps.add("Branch", P("Choose a case using {0}", self.say(value)), n, opened)
        with steps.inside():
            self.cases(n, steps)
        self.r.cover(*[self.r.span(n)[1]] * 2)

    # Errors
    def step_do_statement(self, n, steps):
        body = self.statements(n)
        handlers = [c for c in self.kids(n) if c.type == "catch_block"]
        label = P("Try the following steps") if handlers else P("Do the following steps")
        steps.add("Try", label, n, body) if body is not None else steps.add("Try", label, n)
        self.body(None, body, steps, "try" if handlers else None, at=n)
        for c in handlers:
            self.catch(c, steps)

    def catch(self, c, steps):
        kids, inner = self.all(c), self.statements(c)
        where = self.first(c, "where_clause")
        error = self.part(c, "error")
        only = self.test(self.kids(where)[-1]) if where is not None else None
        brace = next((k for k in kids if k.type == "{"), None)
        if brace is None:
            return steps.unknown(c)
        if error is None:
            label = P("If the preceding steps raise {0}, handle it here", P("an error"))
        else:
            words = self.all(error)
            if words[0].type == "value_binding_pattern" and len(words) == 2:
                label = P("If the preceding steps raise {0} (called {1}), handle it here", P("an error"), self.text(words[1]))
            else:
                label = P("If the preceding steps raise {0}, handle it here", self.pattern(words))
        if only is not None:
            label = P("{0}, but only if {1}", label, only)
        steps.add("Catch", label, c, inner) if inner is not None else steps.add("Catch", label, c)
        self.body(label, inner, steps, at=c)

    # ---- Values that are kept ----
    def bindings(self, n):
        """[name node, type, value, block] of each name a declaration makes."""
        out = []
        for c in self.all(n):
            if c.type == "pattern":
                out.append(dict(name=c, type=None, value=None, computed=None, watched=None))
            elif out and c.type == "type_annotation":
                out[-1]["type"] = " ".join(self.text(c).lstrip(": ").split())
            elif out and c.type == "computed_property":
                out[-1]["computed"] = c
            elif out and c.type == "willset_didset_block":
                out[-1]["watched"] = c
        for b, v in zip(out, [None] * len(out)):
            at = b["name"].next_sibling
            while at is not None and at.type != ",":
                if at.type == "=":
                    at = at.next_sibling
                    while at is not None and "comment" in at.type:
                        at = at.next_sibling
                    b["value"] = at
                    break
                at = at.next_sibling
        return out

    def marks(self, n, steps):
        """The labels that start with @ in front of a definition."""
        for c in self.kids(self.first(n, "modifiers")) if self.first(n, "modifiers") else []:
            if c.type != "attribute":
                continue
            text = self.text(c)[1:]
            if text in ("MainActor", "discardableResult", "escaping"):
                if text == "MainActor":
                    steps.add("Prepare", P("The definition below runs on the main thread"), c)
                else:
                    steps.add("Prepare", P("Mark the definition below with {0}", text), c)
                continue
            name, _, given = text.partition("(")
            steps.add("Prepare", P("Mark the definition below with {0}: {1}", name, code(given[:-1])) if given else P("Mark the definition below with {0}", name), c)

    def shared(self, n):
        mods = self.first(n, "modifiers")
        return bool(mods) and re.search(r"\b(?:static|class)\b", self.text(mods)) is not None

    def modifier(self, n, word):
        mods = self.first(n, "modifiers")
        return bool(mods) and re.search(rf"\b{word}\b", self.text(mods)) is not None

    def step_property_declaration(self, n, steps):
        self.marks(n, steps)
        found = self.bindings(n)
        if not found:
            return steps.unknown(n)
        beside = any(c.type == "async" for c in n.children)
        for i, b in enumerate(found):
            name, kind, value = self.text(b["name"]), b["type"], b["value"]
            start = n if len(found) == 1 else b["name"]
            end = self.r.span(value or n)[1] if len(found) > 1 else self.r.span(n)[1]
            where = (self.r.span(start)[0], max(end, self.r.span(start)[0]))
            if b["computed"] is not None:
                self.computed(n, name, kind, b["computed"], steps)
                continue
            text = None
            if self.in_type:
                if name.startswith("("):
                    steps.unknown(n)
                    continue
                if self.shared(n):
                    text = P("All objects of the class share {0} ({1})", name, kind) if kind else P("All objects of the class share {0}", name)
                else:
                    text = P("Each object has {0} ({1})", name, kind) if kind else P("Each object has {0}", name)
                if value is not None:
                    text = P("{0}, starting as {1}", text, self.value(value))
                if self.modifier(n, "lazy"):
                    text = P("{0}. It is worked out only when first needed", text)
            elif value is None:
                text = P("Declare {0} as {1}", name, kind) if kind else P("Declare {0}", name)
            elif name.startswith("("):
                names = [self.text(c) for c in self.all(b["name"]) if c.type == "pattern"]
                text = P("Set {0} to the parts of {1}", listed(P("nothing") if x == "_" else x for x in names), self.value(value))
            else:
                text = P("Set {0} to {1}", name, self.value(value))
            if any(self.text(c) == "var" for c in [*n.children, *(k for c in n.children if c.type == "value_binding_pattern" for k in c.children)]):
                text = may_change(text)
            if self.modifier(n, "weak"):
                text = P("{0}, without keeping {1} alive", text, name)
            if self.modifier(n, "unowned"):
                text = P("{0}, without keeping {1} alive, but counting on it to be there", text, name)
            mods = re.sub(r"@\w+(?:\([^()]*\))?", "", self.text(self.first(n, "modifiers"))) if self.first(n, "modifiers") else ""
            text = marked(text, [w for w in re.findall(r"\b(\w+)\b(?!\s*[()])", mods) if w != "final"], open=P("open to all code, which may also build on it"), private=P("only for this class") if self.in_type else P("only for this file"))
            if m := re.search(r"\b(\w+)\s*\(\s*set\s*\)", mods):
                text = P("{0}. {1}", text, P("Changing it is marked as: {0}", P("only for this file") if m[1] == "private" and not self.in_type else MARKS.get(m[1], m[1])))
            if beside:
                text = P("Start this at the same time, without waiting for it: {0}", text)
            steps.add("Prepare", text, where if value is None or len(found) > 1 else n)
            if b["watched"] is not None:
                self.watched(n, name, b["watched"], steps)

    def computed(self, n, name, kind, block, steps):
        """A property that is worked out each time, with what reading and changing it does."""
        parts = [c for c in self.kids(block) if c.type in ("computed_getter", "computed_setter", "computed_modify")]
        lead = "".join(w + " " for w in re.findall(r"\b(?:private|fileprivate|public|open|internal|static|class|override|final)\b(?!\s*\()", self.text(self.first(n, "modifiers")))) if self.first(n, "modifiers") else ""
        head = (self.r.span(n)[0], self.r.span(n)[1])
        if not parts:
            steps.add("Prepare", P("Define what reading {0} gives", name), head, block)
            self.accessor(n, name, kind, block, self.statements(block), steps, f"{lead}var {name}: {kind}")
            return
        for i, c in enumerate(parts):
            body = self.statements(c)
            at = c if i else (self.r.span(n)[0], self.r.span(c)[1])  # the first row also speaks for the name
            if c.type == "computed_getter":
                steps.add("Prepare", P("Define what reading {0} gives", name), at, body if body is not None else at)
                self.accessor(c, name, kind, c, body, steps, f"{lead}var {name}: {kind} get")
            elif c.type == "computed_setter":
                given = self.first(c, "simple_identifier")
                steps.add("Prepare", P("Define what happens when {0} is changed", name), at, body if body is not None else at)
                self.accessor(c, name, None, c, body, steps, f"{lead}var {name}: {kind} set", [self.text(given) if given else "newValue"])
            else:
                steps.unknown(c)
        self.r.cover(*[self.r.span(block)[1]] * 2)

    def watched(self, n, name, block, steps):
        for c in self.kids(block):
            before = c.type == "willset_clause"
            given = self.first(c, "simple_identifier")
            body = self.statements(c)
            steps.add("Prepare", P("Define what happens just before {0} is changed" if before else "Define what happens just after {0} is changed", name), c, body if body is not None else c)
            self.accessor(c, f"{name}.{'willSet' if before else 'didSet'}", None, c, body, steps, f"{name} {'willSet' if before else 'didSet'}",
                          [self.text(given)] if given else [])
        self.r.cover(*[self.r.span(block)[1]] * 2)

    def accessor(self, n, name, kind, block, body, steps, signature, params=()):
        if body is None:
            return
        self.function(n, name, list(params), body, signature, kind is not None, block)

    def function(self, n, name, params, body, signature, gives, header, start=False, types=None):
        """One function with a record of its own. `body` is its list of statements, or None."""
        kids = self.kids(body) if body is not None else []
        kept = self.gives, self.in_type, self.depth_of_scope
        back, self.gives_back = self.gives_back, gives
        self.gives = "return" if gives else None
        self.in_type, self.depth_of_scope = False, 0
        if gives and not (len(kids) == 1 and (kids[0].type in ("if_statement", "switch_statement") or self.is_value(kids[0]))):
            self.gives = None
        record = self.make(n, name, params, body if body is not None else header, signature, start, types, header, gives=False)
        self.gives, self.in_type, self.depth_of_scope = kept
        self.gives_back = back
        self.separate.add(n.id)
        return record

    # ---- Functions ----
    def parameters(self, n):
        """(names in words, {name: type}) of the values a function takes."""
        out, types, kids = [], {}, self.all(n)
        for i, c in enumerate(kids):
            if c.type != "parameter":
                continue
            names = [x for x in c.children if x.type == "simple_identifier"]
            name = self.text(names[-1]) if names else self.text(self.part(c, "name"))
            kind = self.part(c, "name") if self.part(c, "name") != (names[-1] if names else None) else None
            inner = [x for x in c.children if x.type.endswith("_type") or x.type == "user_type"]
            if inner:
                types[name] = self.plain_name(self.text(inner[-1]))
            word = name
            if any(x.type == "..." for x in c.children):
                word = P("any further {0}", name)
            elif any(x.type == "parameter_modifiers" and "inout" in self.text(x) for x in c.children):
                word = P("{0} (which it may change)", name)
            if i + 2 < len(kids) and kids[i + 1].type == "=":
                word = P("{0} (default {1})", word, self.value(kids[i + 2]))
            out.append(word)
        return out, types

    def header(self, n, body):
        """The definition as written, without its labels and body."""
        start = n.start_byte
        mods = self.first(n, "modifiers")
        if mods is not None:
            kept = [c for c in mods.children if c.type != "attribute"]
            start = kept[0].start_byte if kept else mods.end_byte
        return " ".join(self.r.data[start : body.start_byte if body is not None else n.end_byte].decode("utf-8", "replace").split())

    def returns_value(self, n):
        arrow = next((c for c in n.children if c.type == "->"), None)
        if arrow is None:
            return False
        kind = arrow.next_sibling
        return kind is not None and self.text(kind).strip() not in ("Void", "()", "Never")

    def step_function_declaration(self, n, steps):
        self.marks(n, steps)
        name = self.text(self.part(n, "name"))
        body = self.part(n, "body")
        steps.add("Prepare", P("Define the function {0}", name), (self.r.span(n)[0], self.r.span(n)[1]), body)
        params, types = self.parameters(n)
        start = name == "main" and self.shared(n) and not params
        if body is None:
            return
        owner = self.owner_name
        if not self.in_type:
            self.owner_name = None
        inner = self.statements(body)
        self.function(n, name, params, inner, self.header(n, body), self.returns_value(n), body, start, types)
        self.owner_name = owner
        self.r.cover(*[self.r.span(body)[1]] * 2)

    def step_init_declaration(self, n, steps):
        self.marks(n, steps)
        body = self.part(n, "body")
        owner = self.owner_name or ""
        may = any(c.type == "?" or c.type == "bang" for c in n.children)
        text = P("Define how a new {0} is set up", owner)
        if may:
            text = P("{0}; this may give nothing instead", text)
        steps.add("Prepare", text, (self.r.span(n)[0], self.r.span(n)[1]), body)
        params, types = self.parameters(n)
        if body is not None:
            self.function(n, "init", params, self.statements(body), self.header(n, body), False, body, types=types)
            self.r.cover(*[self.r.span(body)[1]] * 2)

    def step_deinit_declaration(self, n, steps):
        body = self.part(n, "body")
        steps.add("Prepare", P("Define what happens when an object is cleared away: {0}", self.owner_name or ""), n, body)
        self.function(n, "deinit", [], self.statements(body), "deinit", False, body)
        self.r.cover(*[self.r.span(body)[1]] * 2)

    def step_subscript_declaration(self, n, steps):
        self.marks(n, steps)
        params, types = self.parameters(n)
        block = self.first(n, "computed_property")
        if block is None:
            return steps.unknown(n)
        steps.add("Prepare", P("Define what reading an entry by {0} gives", listed(params)) if params else P("Define what reading an entry gives"), n, block)
        kind = "value"
        parts = [c for c in self.kids(block) if c.type in ("computed_getter", "computed_setter")]
        if not parts:
            self.function(n, "subscript", params, self.statements(block), self.header(n, block), True, block, types=types)
        else:
            for c in parts:
                setter = c.type == "computed_setter"
                if setter:
                    steps.add("Prepare", P("Define what happens when such an entry is changed"), c, self.statements(c) or c)
                if self.statements(c) is not None:
                    self.function(c, "subscript", params, self.statements(c), "subscript(set)" if setter else "subscript(get)", not setter, c, types=types)
        self.r.cover(*[self.r.span(block)[1]] * 2)

    # ---- Types ----
    def base_names(self, n):
        return [self.text(self.kids(c)[0]) for c in n.named_children if c.type == "inheritance_specifier" and self.kids(c)]

    def limits(self, n):
        """where Element == Int"""
        found = self.first(n, "type_constraints")
        if not found:
            return None
        out = []
        for c in self.kids(found):
            if c.type != "type_constraint":
                continue
            inner = self.kids(c)[0]
            parts = [self.text(x) for x in (self.kids(inner))]
            out.append(P("{0} is {1}" if inner.type == "equality_constraint" else "{0} is a kind of {1}", parts[0], parts[-1]) if len(parts) == 2 else self.r.unknown(c))
        return listed(out) if out else None

    def stored(self, body):
        """(name, type, node) of what each object keeps."""
        out = []
        for c in self.kids(body):
            if c.type == "property_declaration" and not self.shared(c):
                out += [(self.text(b["name"]), b["type"] or "", c) for b in self.bindings(c) if b["computed"] is None]
            elif c.type == "enum_entry":
                out += [(self.text(x), "", c) for x in c.children_by_field_name("name")]
        return out

    def step_class_declaration(self, n, steps):
        self.marks(n, steps)
        kind = self.text(self.part(n, "declaration_kind"))
        name_node, body = self.part(n, "name"), self.part(n, "body")
        if name_node is None or body is None:
            return steps.unknown(n)
        name = self.text(name_node)
        bases = self.base_names(n)
        bare = self.plain_name(name) or name
        if kind == "extension":
            text = P("Give the type {0} what {1} asks for", name, listed(bases)) if bases else P("Add to the type {0}", name)
        else:
            words = {"struct": "Define the structure {0}", "class": "Define the class {0}", "enum": "Define the set of choices {0}",
                     "actor": "Define the class {0}, whose data only one task at a time may touch"}.get(kind)
            if words is None:
                return steps.unknown(n)
            text = P(words, name)
            if bases:
                text = P("{0}, based on {1}", text, listed(bases))
        limits = self.limits(n)
        if limits:
            text = P("{0}, only where {1}", text, limits)
        words = re.findall(r"\w+", self.text(self.first(n, "modifiers"))) if self.first(n, "modifiers") else []
        text = marked_kind(text, words, private=P("only for this class") if self.in_type else P("only for this file"), open=P("open to all code, which may also build on it"), internal=P("only within this program or library"))
        steps.add("Prepare", text, (self.r.span(name_node)[0], self.r.span(n)[1]), body)
        fields = self.stored(body)
        if kind == "extension":
            usr = self.r.module + ":" + name
        else:
            usr = self.r.type(name, n, fields, self.remark(n), [self.plain_name(b) for b in bases])
            self.fields[bare] = {f: self.plain_name(t) for f, t, _ in fields}
        self.parts_of(n, body, steps, bare, usr, bases)

    def parts_of(self, n, body, steps, name, usr, bases):
        kept = self.in_type, self.gives, self.depth_of_scope
        self.in_type, self.gives, self.depth_of_scope = True, None, 0
        with steps.inside(), self.inside_class(name, usr, [self.plain_name(b) for b in bases]):
            for c in self.kids(body):
                self.step(c, steps)
        self.in_type, self.gives, self.depth_of_scope = kept
        self.separate.add(n.id)
        self.r.cover(*[self.r.span(body)[1]] * 2)

    def step_enum_entry(self, n, steps):
        names, choices = [], []
        for c in self.all(n):
            if c.type == "simple_identifier":
                choices.append([c, None, None])
            elif c.type == "enum_type_parameters" and choices:
                choices[-1][2] = c
            elif choices and c.is_named and c.prev_sibling is not None and c.prev_sibling.type == "=":
                choices[-1][1] = c
        if not choices:
            return steps.unknown(n)
        if len(choices) > 1 and not any(v is not None or h is not None for _, v, h in choices):
            return steps.add("Prepare", P("The choices are {0}", listed(self.text(c) for c, _, _ in choices)), n)
        for name, value, holds_ in choices:
            text = P("The choice {0}, stored as {1}", self.text(name), self.say(value)) if value is not None else P("The choice {0}", self.text(name))
            if holds_ is not None:
                parts, label = [], None
                for c in self.all(holds_):
                    if c.type in ("(", ",", ")", ":", "="):
                        continue
                    if c.next_sibling is not None and c.next_sibling.type == ":":
                        label = self.text(c)
                    elif c.prev_sibling is not None and c.prev_sibling.type == "=":
                        if parts:
                            parts[-1] = P("{0} (default {1})", parts[-1], self.value(c))
                    else:
                        parts.append(P("{0} ({1})", label, self.text(c)) if label else self.text(c))
                        label = None
                text = P("{0}, holding {1}", text, listed(parts))
            steps.add("Prepare", text, n)

    def step_protocol_declaration(self, n, steps):
        self.marks(n, steps)
        name, body = self.text(self.part(n, "name")), self.part(n, "body")
        bases = self.base_names(n)
        text = P("Define what a type must offer to count as {0}", name)
        steps.add("Prepare", P("{0}, based on {1}", text, listed(bases)) if bases else text, (self.r.span(self.part(n, "name"))[0], self.r.span(n)[1]), body)
        usr = self.r.type(name, n, [], self.remark(n), [self.plain_name(b) for b in bases])
        with steps.inside(), self.inside_class(name, usr, [self.plain_name(b) for b in bases]):
            for c in self.kids(body):
                self.step(c, steps)
        self.r.cover(*[self.r.span(body)[1]] * 2)

    def step_protocol_property_declaration(self, n, steps):
        self.marks(n, steps)
        name = self.text(self.first(n, "pattern")).split()[-1]
        kind = self.first(n, "type_annotation")
        needs = self.first(n, "protocol_property_requirements")
        text = P("It has {0}", name)
        if kind:
            text = P("{0} ({1})", text, self.text(kind).lstrip(": "))
        if needs and not any(c.type == "setter_specifier" for c in needs.children):
            text = P("{0}, which can only be read", text)
        steps.add("Prepare", text, n)

    def step_protocol_function_declaration(self, n, steps):
        self.marks(n, steps)
        name = self.text(self.part(n, "name"))
        params, _ = self.parameters(n)
        text = P("It offers the function {0}", name)
        if params:
            text = P("{0}, given {1}", text, listed(params))
        if self.returns_value(n):
            text = P("{0}, giving {1}", text, self.text(next(c for c in n.children if c.type == "->").next_sibling))
        steps.add("Prepare", text, n)

    def step_associatedtype_declaration(self, n, steps):
        steps.add("Prepare", P("Every {0} must name a type to use as {1}", self.owner_name or "", self.text(self.part(n, "name"))), n)

    def step_typealias_declaration(self, n, steps):
        self.marks(n, steps)
        kids = self.all(n)
        at = next((i for i, c in enumerate(kids) if c.type == "="), None)
        if at is None:
            return steps.unknown(n)
        value = self.r.data[kids[at].end_byte : n.end_byte].decode("utf-8", "replace")
        steps.add("Prepare", P("The name {0} stands for {1}", self.text(self.part(n, "name")), " ".join(value.split())), n)

    def step_operator_declaration(self, n, steps):
        sign = self.first(n, "custom_operator")
        steps.add("Prepare", P("Define the sign {0} for use between or beside values", self.text(sign)), n) if sign else steps.unknown(n)

    def step_precedence_group_declaration(self, n, steps):
        steps.add("Prepare", P("Define how tightly some signs hold their values, under the name {0}", self.text(self.first(n, "simple_identifier"))), n)

    def step_import_declaration(self, n, steps):
        self.marks(n, steps)
        name = self.text(self.first(n, "identifier"))
        narrow = any(c.type in ("struct", "class", "enum", "protocol", "func", "var", "let", "typealias") for c in n.children)
        if narrow and "." in name:
            source, _, last = name.rpartition(".")
            return steps.add("Prepare", P("Use {0} from {1}", last, source), n)
        steps.add("Prepare", P("Use the module {0}", name), n)



    def step_macro_declaration(self, n, steps):
        self.marks(n, steps)
        name = self.text(self.first(n, "simple_identifier") or self.part(n, "name"))
        kinds = self.first(n, "type_parameters")
        definition = self.first(n, "macro_definition")
        if definition is None:
            return steps.unknown(n)
        text = P("The shortcut {0} stands for {1}", name + (self.text(kinds) if kinds else ""), code(self.text(definition).lstrip("= ")))
        params, _ = self.parameters(n)
        if params:
            text = P("{0}, given {1}", text, listed(params))
        if arrow := next((c for c in n.children if c.type == "->"), None):
            text = P("{0}, giving {1}", text, self.text(arrow.next_sibling))
        steps.add("Prepare", text, n)

    def step_macro_invocation(self, n, steps):
        self.simple(n, [n], steps)

    # ---- Links ----
    def wanted(self, n, env):
        if n.type == "constructor_expression":
            kind = self.plain_name(self.text(self.part(n, "constructed_type")))
            return kind, [f"{kind}.init"] if kind else [], len(self.arguments(n)[1])
        if n.children[0].type == "bang" or not self.first(n, "call_suffix") or self.arguments(n)[0]:
            return None, [], 0
        on, name, args = self.called(n)
        if on is None and self.creates(name):
            text = self.text(name)
            return text, [f"{text}.init", text], len(args)
        return super().wanted(n, env)

    def declares(self, n):
        if n.type == "property_declaration":
            for b in self.bindings(n):
                value = b["value"]
                made = self.text(value.children[0]) if value is not None and value.type == "call_expression" and self.creates(value.children[0]) else None
                yield self.text(b["name"]), b["type"] or made

    def own_fields(self, n):
        mine = self.fields.get(self.owner_name, {})
        if n.type == "navigation_expression" and n.children[0].type == "self_expression":
            yield self.text(self.first(n, "navigation_suffix")).lstrip(".")
        elif n.type == "simple_identifier" and self.text(n) in mine and n.parent.type not in ("navigation_suffix", "value_argument_label", "parameter", "pattern"):
            yield self.text(n)


# ---- Build switches ----
SKIP = re.compile(rb'(?P<skip>//[^\n]*|/\*(?s:.*?)(?:\*/|\Z)|\#+"""(?s:.*?)(?:"""\#+|\Z)|\#+"(?:[^"\n]|"(?!\#))*"\#+|"""(?s:.*?)(?:"""|\Z)|"(?:\\.|[^"\\\n])*")'
                  rb'|^[ \t]*\#(?P<word>if|elseif|else|endif|error|warning)\b(?P<rest>[^\n]*)', re.M)
# What the parser stumbles over and what says nothing about what happens: throws(Kind), nonisolated(unsafe).
# Also "unsafe", "consume", "copy" and "sending", which only tell the compiler how memory is used.
NOTES = re.compile(rb"\bthrows(\([A-Za-z_][\w.]*\))(?=[ \t]*(?:->|\{|$))|\b(nonisolated\(unsafe\))|\bfor try await [^\n{]*? in (try )"
                   rb"|(?<![.\w])(?<!let )(?<!var )(?<!case )(?<!func )(unsafe[ \t]+)(?!(?:as|is|in)\b)(?=[\w.(&\\$\[])"
                   rb"|(?:(?<=[=:,] )(?<!_ = )|(?<=\()|(?<=switch ))((?:consume|copy)[ \t]+)(?!(?:as|is|in)\b)(?=[A-Za-z_])"
                   rb"|(?<=[:>] )(?:consuming |borrowing |inout )?(sending[ \t]+)(?=[A-Z\[(])"
                   rb"|@_lifetime\(((?:borrow|copy|inout|immortal)[ \t]+)(?=\w+\))", re.M)


TRIED = re.compile(rb"(?m)^[ \t]*(?:\}[ \t]*else[ \t]+)?(?:if|guard|switch|while|for)\b[^\n{]*?(?<![\w.])(try[?!]?)[ \t]+(?=await\b)")
WRAP = re.compile(rb"(?m)^[ \t]*(#)([A-Z]\w*)(\([^\n]*\))?[ \t]*(\{)[ \t]*$")


def prepare(reading, grammar):
    # "(any Error).self" trips the parser; "any" says nothing about what happens.
    """The lines that switch parts of the program on and off are hidden from the parser: it then reads every side."""
    data = bytearray(reading.data)
    reading.switch_lines, open_, line, at = [], [], 1, 0
    for m in SKIP.finditer(reading.data):
        if not m["word"]:
            continue
        line += reading.data.count(b"\n", at, m.start())
        at = m.start()
        word = m["word"].decode()
        branch = None
        if word in ("error", "warning"):
            pass
        elif word == "endif":
            if open_:
                open_.pop().last = line - 1
        else:
            if word != "if" and open_:
                open_.pop().last = line - 1
            branch = Branch(line, m.end(), None)
            open_.append(branch)
        rest = re.sub(rb"//.*", b"", m["rest"]).decode("utf-8", "replace").strip()
        reading.switch_lines.append((line, word, " ".join(rest.split()), branch))
        data[m.start() : m.end()] = b" " * (m.end() - m.start())
    for branch in open_:
        branch.last = len(reading.code)
    # "/*" inside a text is read as the start of a remark when a value stands before it in that text.
    inside = []
    for m in SKIP.finditer(bytes(data)):
        if m["skip"]:
            inside.append(m.span())
            if not m[0].startswith((b"//", b"/*")):
                data[m.start() : m.end()] = m[0].replace(b"/*", b"/.")
    starts = [a for a, _ in inside]

    def written(at):
        """Not in a text or a remark."""
        i = bisect_right(starts, at) - 1
        return i < 0 or inside[i][1] <= at

    for m in NOTES.finditer(bytes(data)):
        group = m.lastindex
        if written(m.start(group)):
            data[m.start(group) : m.end(group)] = b" " * len(m[group])
    # "if let x = try await f() {": the brace is read as a function handed to f. The "try" is hidden and said from a note.
    reading.tried = {}
    for m in TRIED.finditer(bytes(data)):
        if written(m.start(1)):
            reading.tried[m.end()] = m[1].decode()
            data[m.start(1) : m.end(1)] = b" " * len(m[1])
    hide_wraps(reading, data, written)
    data = re.sub(rb"\(any (?=[A-Z][\w.]*\)\??\.self\b)", b"(    ", bytes(data))
    data = re.sub(rb"(?<=\w)<[A-Z\[(][\w.<>, ?\[\]()]*>(?=\.self\b)", lambda m: b" " * len(m[0]), data)  # Box<Int>.self
    # Box<Int>.make() and Pair<Key>(…) are read as two comparisons; the types in between say nothing about what happens.
    data = re.sub(rb"(\b[A-Z_]\w*[a-z]\w*)(<[A-Za-z_\[][\w.<> ?\[\]]*(?:, *[\w.<> ?\[\]]+)*>)(?=[.(])", lambda m: m[1] + b" " * len(m[2]), data)
    data = re.sub(rb"(?<=[=(] )([A-Z]\w*[a-z]\w*)(<[A-Za-z_\[][\w.<> ?\[\]]*>)(?= \{)", lambda m: m[1] + b" " * len(m[2]), data)  # = Stream<Int> {
    return data.replace(b"#_sourceLocation", b"__sourceLocation")


def hide_wraps(reading, data, written):
    """"#Name(…) { func … }" around definitions loses the parser: the two lines of the shortcut are read by themselves."""
    reading.wraps = []
    for m in WRAP.finditer(bytes(data)):
        depth, at = 0, m.start(4)
        if not written(m.start(1)):
            continue
        for found in re.finditer(rb"[{}]", bytes(data[at:])):
            if written(at + found.start()):
                depth += 1 if found[0] == b"{" else -1
                if not depth:
                    break
        if depth or not re.search(rb"(?m)^[ \t]*func\b", data[at : at + found.start()]):
            continue
        end = at + found.start()
        line = reading.data.count(b"\n", 0, m.start(1)) + 1
        last = line + reading.data.count(b"\n", m.start(1), end)
        reading.wraps.append((line, last, m[2].decode(), (m[3] or b"")[1:-1].decode("utf-8", "replace")))
        data[m.start(1) : m.end(4)] = b" " * (m.end(4) - m.start(1))
        data[end] = 32


def listed_as(swift, n):
    """Notes whether the names a place declares are certainly lists there."""
    found = []
    if n.type == "property_declaration":
        for b in swift.bindings(n):
            value = b["value"]
            sure = re.fullmatch(r"\[.*\]|(?:Array|Set|Dictionary|ArraySlice)<.*>", b["type"]) if b["type"] else value is not None and value.type in ("array_literal", "dictionary_literal")
            found.append((swift.text(b["name"]), bool(sure)))
    elif n.type == "parameter":
        names = [x for x in n.children if x.type == "simple_identifier"]
        kind = swift.text(n).partition(":")[2].strip()
        if names:
            found.append((swift.text(names[-1]), bool(re.fullmatch(r"(?:inout )?(?:\[.*\]|(?:Array|Set|Dictionary|ArraySlice)<.*>)", kind))))
    elif n.type in ("lambda_parameter", "value_binding_pattern") and n.parent.type != "property_declaration":
        at = n.next_sibling if n.type == "value_binding_pattern" else swift.first(n, "simple_identifier")
        if at is not None:
            found.append((swift.text(at), False))
    for name, sure in found:
        swift.lists[name] = swift.lists.get(name, True) and sure


def empty_brackets(reading, root):
    """The parser misses a "!" inside some empty brackets, f(()) or @Name(), where nothing is missing."""
    stack = [root] if root.has_error else []
    while stack:
        n = stack.pop()
        if n.is_missing and n.type in ("!", "bang") and reading.data[: n.start_byte].rstrip().endswith(b"(") and reading.data[n.start_byte :].lstrip().startswith(b")"):
            reading.fine.add(n.start_byte)
        stack.extend(c for c in n.children if c.has_error or c.is_missing)


def read(reading, root):
    empty_brackets(reading, root)
    swift = Swift(reading)
    stack, runs = [root], False
    while stack:
        n = stack.pop()
        if n.type == "function_declaration" and (name := n.child_by_field_name("name")) is not None:
            swift.own_names.add(reading.text(name))
            arrow = next((c for c in n.children if c.type == "->"), None)
            if arrow is not None and arrow.next_sibling is not None:
                swift.returns[reading.text(name)] = swift.plain_name(reading.text(arrow.next_sibling))
        listed_as(swift, n)
        if n.type == "property_declaration" and n.parent.type.endswith("class_body"):
            swift.own_names_of_values |= {reading.text(c) for c in n.children if c.type == "pattern"}
        stack.extend(n.named_children)
    declared = ("import_declaration", "class_declaration", "protocol_declaration", "function_declaration", "property_declaration", "typealias_declaration",
                "operator_declaration", "precedence_group_declaration", "macro_invocation", "macro_declaration")
    runs = any(c.type not in declared and not c.is_error and "comment" not in c.type for c in root.named_children)
    steps = Steps(reading, P("the program"))
    swift.block_of_file(root, steps, runs, runs and reading.module.rpartition(":")[2].rpartition("/")[2] == "main")
    for line, last, name, values in reading.wraps:
        reading.note(line, line, P("Use the shortcut {0} with {1}", name, code(values)) if values else P("Use the shortcut {0}", name))
        reading.note(last, last, None)
    for line, word, rest, branch in reading.switch_lines:
        if word in ("error", "warning"):
            text = P("Stop building with the message {0}" if word == "error" else "Warn while building: {0}", rest.strip("()"))
        else:
            text = Switches.words(None, "elif" if word == "elseif" else word, rest, branch) if branch else None
        reading.note(line, line, text)
