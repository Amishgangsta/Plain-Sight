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
"""Building blocks: recognize what a function computes from its structure.

Each recognizer reads the statement tree (loops, ifs, returns) and checks the
meaning of the parts, so loop style, braces and names do not matter. Every
recognizer is strict: when any part does not fit, it returns None and the
function keeps its plain step list. A wrong claim is worse than no claim.
"""

import re

NUM = r"-?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+)?[fFlLuU]*"
CHAR = r"'(?:[^'\\]|\\.)'"
STR = r'"(?:[^"\\]|\\.)*"'
LIT = rf"(?:{NUM}|{CHAR}|{STR}|true|false|nullptr|NULL)"
BUILTIN = {
    "int", "long", "short", "unsigned", "signed", "float", "double", "char",
    "bool", "size_t", "int64_t", "int32_t", "uint64_t", "uint32_t", "uint8_t",
    "int8_t", "int16_t", "uint16_t", "long long", "unsigned int", "std::size_t",
}
OPS = {
    "==": "equal to", "!=": "not equal to", ">": "greater than",
    "<": "less than", ">=": "at least", "<=": "at most",
}
FLIP = {"==": "!=", "!=": "==", ">": "<=", "<": ">=", ">=": "<", "<=": ">"}
SWAP = {"==": "==", "!=": "!=", ">": "<", "<": ">", ">=": "<=", "<=": ">="}


def words(s):
    return re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", s.replace("_", " ")).strip().lower()


def kind(c):
    return c.kind.name


def kids(c):
    return list(c.get_children())


def text(c):
    t = " ".join(x.spelling for x in c.get_tokens() if x.kind.name != "COMMENT")
    # Join a minus sign to the number it negates ("return - 1" -> "return -1").
    return re.sub(r"(^|[(,=<>!?:;{]|\breturn) - (?=\.?\d)", r"\1 -", t).strip()


def stmts(c):
    """Statements of a block, or the single statement itself."""
    while kind(c) == "COMPOUND_STMT":
        ch = kids(c)
        if len(ch) != 1:
            return ch
        c = ch[0]
    return [c]


def one(c):
    s = stmts(c)
    return s[0] if len(s) == 1 else None


def ret_value(c):
    if kind(c) != "RETURN_STMT":
        return None
    t = text(c)
    t = re.sub(r"^return\s*", "", t).rstrip(" ;")
    return t


def plural(n):
    if n.endswith("y") and not n.endswith(("ay", "ey", "oy", "uy")):
        return n[:-1] + "ies"
    if n.endswith(("s", "x", "ch", "sh")):
        return n + "es"
    return n + "s"


def element_noun(type_spelling):
    """'const std::vector<order> &' -> 'order', 'const int *' -> 'value'."""
    t = re.sub(r"\b(const|volatile|struct|class)\b|[&*]", " ", type_spelling)
    t = " ".join(t.split())
    m = re.search(r"<\s*(.+?)\s*>\s*$", t)
    if m:
        t = m.group(1)
    t = t.replace("std::", "").strip()
    if t in ("string", "char", "wstring", "string_view"):
        return "text"
    if t in BUILTIN or not t or not re.fullmatch(r"\w+", t):
        return "value"
    return words(t)


def container_noun(type_spelling):
    """Element noun of a container or pointer parameter."""
    t = type_spelling
    if t.count("*") >= 2 and "char" in t:
        return "text"
    return element_noun(t.replace("*", "", 1) if "<" not in t else t)


def value_words(v, params):
    v = v.strip()
    if v in params:
        return words(v)
    if re.fullmatch(CHAR, v):
        return "“" + v[1:-1] + "”"
    if re.fullmatch(STR, v):
        return "“" + v[1:-1] + "”"
    if v in ("nullptr", "NULL"):
        return "a null pointer"
    if re.fullmatch(NUM, v):
        return tidy(v)
    if re.fullmatch(r"(?:\w+ \. )*\w+", v) and v.split(" . ")[0] in params:
        return " ".join(words(p) for p in v.split(" . ")[::-1])
    return None


def tidy(v):
    v = re.sub(r"[fFlLuU]+$", "", v.strip())
    return re.sub(r"\.0*$", "", v) if re.fullmatch(r"-?\d+\.0*", v) else v


def number(v):
    v = re.sub(r"[fFlLuU]+$", "", v.strip())
    try:
        return float(v)
    except ValueError:
        return None


# ---------------------------------------------------------------- loops


class Loop:
    """One pass over a collection.

    `item` is a regex for the current item, `content` the one statement that
    does the work, and `checks` is True when safety checks were set aside.
    """

    def __init__(self, item, noun, index, reverse, content, line, bound="", checks=False, local=False):
        self.item, self.noun, self.index = item, noun, index
        self.reverse, self.content, self.line = reverse, content, line
        self.bound, self.checks, self.local = bound, checks, local
        self.container = None


def split_header(t):
    """'for ( a ; b ; c ) body' -> ('a ; b ; c', body) using paren depth."""
    if not t.startswith(("for (", "while (")):
        return None
    start = t.index("(")
    depth = 0
    for i, ch in enumerate(t[start:], start):
        depth += ch == "("
        depth -= ch == ")"
        if depth == 0:
            return t[start + 1 : i].strip(), t[i + 1 :].strip()
    return None


def singular(word):
    if word.endswith("ies") and len(word) > 4:
        return word[:-3] + "y"
    if word.endswith("s") and not word.endswith("ss") and len(word) > 3:
        return word[:-1]
    return None


def type_noun(type_spelling, fn_name=""):
    """Noun for a user type such as 'ggml_backend_dev_t' -> 'backend dev'."""
    t = re.sub(r"\b(const|volatile|struct|class)\b|[&*]", " ", type_spelling).strip()
    t = t.replace("std::", "")
    if not re.fullmatch(r"\w+", t) or t in BUILTIN or t in ("string", "auto"):
        return None
    w = words(re.sub(r"_t$", "", t)).split()
    first = words(fn_name).split()[:1]
    if len(w) >= 3 and w[:1] == first:
        w = w[1:]
    return " ".join(w) or None


SAFETY = re.compile(r"^(?:GGML_ASSERT|assert|ASSERT|DCHECK|CHECK)\b")


_lines = {}


def source_line(c):
    loc = c.location
    if not loc.file:
        return ""
    name = loc.file.name
    if name not in _lines:
        try:
            with open(name, encoding="utf8", errors="replace") as fh:
                _lines[name] = fh.read().splitlines()
        except OSError:
            _lines[name] = []
    lines = _lines[name]
    return lines[loc.line - 1].strip() if 0 < loc.line <= len(lines) else ""


def is_safety_check(c):
    t = text(c)
    if t:
        return bool(SAFETY.match(t))
    # Macros such as GGML_ASSERT expand to statements without tokens of their own.
    return bool(SAFETY.match(source_line(c)))


def work_statements(body):
    """Statements of a loop body without safety checks -> (statements, had_checks)."""
    s = stmts(body)
    kept = [x for x in s if not is_safety_check(x)]
    return kept, len(kept) != len(s)


def loop_of(c, decls, params, fn_name=""):
    """Recognize a plain visit of every item, forward or backward."""
    k = kind(c)
    body = kids(c)[-1] if kids(c) else None
    if body is None:
        return None
    if k == "CXX_FOR_RANGE_STMT":
        head = split_header(text(c))
        if not head:
            return None
        m = re.fullmatch(r"(.+?) (?:& |&& )?(\w+) : ((?:\w+ (?:->|\.) )*\w+)", head[0])
        if not m:
            return None
        work, checks = work_statements(body)
        if len(work) != 1:
            return None
        var = next((x for x in kids(c) if kind(x) == "VAR_DECL"), None)
        noun = element_noun(var.type.spelling if var else m[1])
        if noun != "value" and noun != "text":
            noun = type_noun(var.type.spelling if var else m[1], fn_name) or noun
            if len(noun.split()) > 3 and len(m[2]) >= 3 and words(m[2]).isalpha():
                noun = words(m[2])
        if noun == "value":
            last = m[3].split()[-1]
            if last in params and container_noun(params[last]) != "value":
                noun = container_noun(params[last])
            else:
                noun = singular(words(last)) or "value"
        loop = Loop(re.escape(m[2]), noun, None, False, work[0], c.location.line, m[3], checks)
        loop.container = m[3]
        return loop
    if k == "FOR_STMT":
        head = split_header(text(c))
        if not head:
            return None
        parts = [p.strip() for p in head[0].split(";")]
        if len(parts) != 3:
            return None
        init, cond, step = parts
        m = re.fullmatch(r"(?:[\w:]+ )+?(\w+) = (.+)", init)
        if not m:
            return None
        i, start = m[1], m[2]
        work, checks = work_statements(body)
    elif k == "WHILE_STMT":
        head = split_header(text(c))
        if not head:
            return None
        cond = head[0]
        work, checks = work_statements(body)
        if len(work) < 2:
            return None
        step = text(work[-1]).rstrip(" ;")
        work = work[:-1]
        m = re.match(r"(\w+) ", cond)
        if not m or m[1] not in decls:
            return None
        i, start = m[1], decls[m[1]]
    else:
        return None
    uses_i = re.compile(rf"\b{i}\b")
    cast = r"(?:\( [\w ]+ \) |static_cast < [\w ]+ > \( )?"
    bound = None
    m = re.fullmatch(rf"{i} < (.+)", cond)
    if start == "0" and m and step in (f"++ {i}", f"{i} ++", f"{i} += 1"):
        bound, reverse = m[1], False
    m = re.fullmatch(rf"(.+) - 1", start)
    if m and cond in (f"{i} >= 0", f"0 <= {i}") and step in (f"-- {i}", f"{i} --", f"{i} -= 1"):
        bound, reverse = m[1], True
    if bound is None or uses_i.search(bound) or re.search(r"\+\+|--|(?<![=!<>])=(?!=)", bound):
        return None
    # The index must not be changed inside the body.
    btext = " ; ".join(text(x) for x in work)
    if re.search(rf"(?:\b{i} (?:=|\+\+|--|\+=|-=)(?!=)|(?:\+\+|--) {i}\b)", btext):
        return None
    local = False
    if len(work) == 2 and kind(work[0]) == "DECL_STMT":
        vars_ = [x for x in kids(work[0]) if kind(x) == "VAR_DECL"]
        if len(vars_) != 1:
            return None
        v = vars_[0]
        init_m = re.fullmatch(r"(?:.* )?" + re.escape(v.spelling) + r" = (.+)", text(v))
        if not init_m or not uses_i.search(init_m[1]):
            return None
        rest = text(work[1])
        leftover = re.sub(rf"(?:return {cast}{i}(?: \))?|= {i}(?= ;|$))", "", rest)
        if uses_i.search(leftover):
            return None
        noun = type_noun(v.type.spelling, fn_name) or words(v.spelling)
        return Loop(re.escape(v.spelling), noun, i, reverse, work[1], c.location.line, bound, checks, True)
    if len(work) != 1:
        return None
    ct = text(work[0])
    arr_re = rf"((?:\w+ (?:->|\.) )*(\w+)) \[ {i} \]"
    call_re = rf"(\w+) \( (?:[^()]*? , )?{i} \)"
    items = {m.group(0) for m in re.finditer(arr_re, ct)} | {m.group(0) for m in re.finditer(call_re, ct)}
    if len(items) != 1:
        return None
    item = items.pop()
    leftover = ct.replace(item, " ITEM ")
    leftover = re.sub(rf"(?:return {cast}{i}(?: \))?|= {i}(?= ;|$))", "", leftover)
    if uses_i.search(leftover):
        return None
    am = re.fullmatch(arr_re, item)
    if am:
        last = am[2]
        noun = None
        if am[1] in params:
            noun = container_noun(params[am[1]])
            if noun == "value" and params[am[1]].count("*") >= 2 and "char" in params[am[1]]:
                noun = "text"
        if not noun or noun == "value":
            noun = singular(words(last)) or noun or "item"
    else:
        noun = "item"
    loop = Loop(re.escape(item), noun, i, reverse, work[0], c.location.line, bound, checks)
    loop.container = am[1] if am else None
    return loop


# ------------------------------------------------------------ phrases


def accessor_field(name, loop):
    """'ggml_backend_dev_type' on a 'backend dev' -> 'type'; 'x_get_max_size' -> 'max size'."""
    w = words(name).split()
    for key in ("get", "is", "has"):
        if key in w[:-1]:
            j = len(w) - 1 - w[::-1].index(key)
            rest = w[j + 1 :] if key == "get" else w[j:]
            return (" ".join(rest), key != "get")
    noun = loop.noun.split()
    for j in range(len(w) - 1, 0, -1):
        if w[j - len(noun) : j] == noun and j - len(noun) >= 0:
            return (" ".join(w[j:]), False)
    return None


def item_part(expr, loop):
    """'o . amount' -> ('field', 'amount'); 'o' -> ('item', None);
    'dev_type ( dev )' -> ('field', 'type'); 'buft_is_host ( b )' -> ('pred', 'is host')."""
    expr = expr.strip()
    m = re.fullmatch(rf"{loop.item}(?: (?:\.|->) (\w+))?", expr)
    if m:
        return ("field", words(m[1])) if m.lastindex and m[1] else ("item", None)
    m = re.fullmatch(rf"(\w+) \( {loop.item} \)", expr)
    if m:
        f = accessor_field(m[1], loop)
        if f and f[0]:
            return ("pred", f[0]) if f[1] else ("field", f[0])
    return None


def free_of(expr, loop, also=()):
    """True when expr does not depend on the current item, index or locals."""
    if re.search(loop.item, expr) or (loop.index and re.search(rf"\b{loop.index}\b", expr)):
        return False
    return not any(re.search(rf"\b{re.escape(a)}\b", expr) for a in also)


EQUAL_HELPERS = re.compile(r"(?:std :: )?(?:str_?i?equals?|streq|iequals|equals_ignore_case|strieq)")


def strip_parens(cond):
    cond = cond.strip()
    while cond.startswith("( ") and cond.endswith(" )") and cond.count("(") == cond.count(")"):
        inner = cond[2:-2].strip()
        if inner.count("(") != inner.count(")"):
            break
        cond = inner
    return cond


def condition(cond, loop, params, avoid=()):
    """Plain wording for a test on the current item, or None.

    Returns (plural_phrase, verb_phrase) such as
    ('the orders whose amount is greater than limit', 'has an amount greater than limit').
    """
    cond = strip_parens(cond)
    if re.search(r"&&|\|\||\?", cond):
        return None
    neg = False
    if cond.startswith("! "):
        neg, cond = True, strip_parens(cond[2:])
    part = item_part(cond, loop)
    if part and part[0] == "field":
        state = "is not set" if neg else "is set"
        f = part[1]
        return (
            f"the {plural(loop.noun)} whose “{f}” flag {state}",
            f"has its “{f}” flag {'not set' if neg else 'set'}",
        )
    if part and part[0] == "pred":
        vp = part[1]
        if neg:
            vp = re.sub(r"^(is|has)\b", lambda m: "is not" if m[1] == "is" else "does not have", vp)
        are = re.sub(r"^is\b", "are", re.sub(r"^has\b", "have", re.sub(r"^does not have\b", "do not have", vp)))
        return (f"the {plural(loop.noun)} that {are}", vp)
    if neg:
        return None
    m = re.fullmatch(r"(.+?) (==|!=|<=|>=|<|>) (.+)", cond)
    if not m:
        return None
    left, op, right = m.groups()
    if not item_part(left, loop):
        left, right, op = right, left, SWAP[op]
    part = item_part(left, loop)
    if not part or part[0] == "pred" or not free_of(right, loop, avoid):
        return None
    other = value_words(right, params)
    if other is None:
        return None
    if part[0] == "field":
        f = part[1]
        return (
            f"the {plural(loop.noun)} whose {f} is {OPS[op]} {other}",
            f"has {'an' if f[:1] in 'aeiou' else 'a'} {f} {OPS[op]} {other}",
        )
    return (
        f"the {plural(loop.noun)} {OPS[op]} {other}",
        f"is {OPS[op]} {other}",
    )


def negate(cond):
    cond = strip_parens(cond)
    if re.search(r"&&|\|\||\?", cond):
        return None
    if cond.startswith("! "):
        return cond[2:]
    m = re.fullmatch(r"(.+?) (==|!=|<=|>=|<|>) (.+)", cond)
    if m:
        return f"{m[1]} {FLIP[m[2]]} {m[3]}"
    return "! " + cond


def match_cond(cond, loop, params, avoid=()):
    """Equality test used by searches -> (subject words, wanted words, verb)."""
    cond = strip_parens(cond)
    verb = "equals"
    m = re.fullmatch(r"(?:std :: )?strcmp \( (.+) , (.+) \) == 0", cond)
    if not m:
        h = re.fullmatch(rf"({EQUAL_HELPERS.pattern}) \( (.+) \)", cond)
        if h:
            args = split_args(h[2])
            if len(args) != 2:
                return None
            m = [None, args[0], args[1]]
            verb = "matches"
            if "i" in h[1].replace("std :: ", "").replace("is", "").lower() or "ignore" in h[1]:
                verb = "matches (ignoring capitals)"
    if not m:
        m = re.fullmatch(r"(.+?) == (.+)", cond)
    if not m:
        return None
    left, right = m[1], m[2]
    if not item_part(left, loop):
        left, right = right, left
    part = item_part(left, loop)
    if not part or part[0] == "pred" or not free_of(right, loop, avoid):
        return None
    other = value_words(right, params)
    if other is None:
        return None
    subject = f"whose {part[1]}" if part[0] == "field" else "that"
    return subject, other, verb


def said(mc):
    """'matches (ignoring capitals)' + 'name' -> 'matches name, ignoring capitals'."""
    verb, other = mc[2], mc[1]
    if verb.endswith("(ignoring capitals)"):
        return f"{verb.split(' (')[0]} {other}, ignoring capitals,"
    return f"{verb} {other}"


LARGEST = re.compile(r"(?:SIZE_MAX|INT_MAX|LONG_MAX|LLONG_MAX|INT64_MAX|INT32_MAX|UINT_MAX|UINT32_MAX|UINT64_MAX|FLT_MAX|DBL_MAX|"
                     r"std :: numeric_limits < [\w: ]+ > :: (?:max|infinity) \( \))")
SMALLEST = re.compile(r"(?:INT_MIN|LONG_MIN|LLONG_MIN|INT64_MIN|INT32_MIN|-FLT_MAX|-DBL_MAX|- (?:FLT|DBL)_MAX|"
                      r"std :: numeric_limits < [\w: ]+ > :: lowest \( \)|-? ?std :: numeric_limits < [\w: ]+ > :: infinity \( \))")


# --------------------------------------------------------- recognizers


def accumulate(fn, body, params):
    """count / total / smallest / largest / any / all / find over one loop."""
    s = stmts(body)
    decls = {}
    lead = []
    for x in s:
        if kind(x) != "DECL_STMT":
            break
        for v in kids(x):
            if kind(v) != "VAR_DECL":
                return None
            m = re.fullmatch(r"(?:.* )?" + re.escape(v.spelling) + r" = (.+)", text(v))
            if not m:
                return None
            decls[v.spelling] = m[1].strip()
        lead.append(x)
    rest = s[len(lead) :]
    if len(rest) != 2 or len(decls) > 3:
        return None
    loop = loop_of(rest[0], decls, params, fn.spelling)
    final = ret_value(rest[1])
    if not loop or final is None:
        return None
    content = loop.content
    ctext = text(content)
    acc = final if final in decls and final != loop.index else None
    # Every other local is either the index or only read (for example a count used as the bound).
    for d in decls:
        if d in (acc, loop.index):
            continue
        if re.search(rf"\b{re.escape(d)}\b", ctext):
            return None
    if acc and re.search(rf"\b{re.escape(acc)}\b", loop.bound):
        return None
    line = loop.line
    note = " It also runs a safety check on each one." if loop.checks else ""

    # ---- searches without an accumulator: any / all / find with early return
    if acc is None:
        if any(re.search(rf"\b{re.escape(d)}\b", final) for d in decls):
            return None
        if kind(content) != "IF_STMT" or len(kids(content)) != 2:
            return None
        cond_c, then = kids(content)
        then = one(then)
        hit = ret_value(then) if then is not None else None
        if hit is None:
            return None
        cond = text(cond_c)
        if hit in ("true", "false") and final == ("false" if hit == "true" else "true"):
            if hit == "true":
                c = condition(cond, loop, params)
                if not c:
                    return None
                return (
                    f"Returns true if any {loop.noun} {c[1]}, stopping at the first one found. "
                    f"Otherwise it returns false.{note}",
                    line,
                )
            inv = negate(cond)
            c = condition(inv, loop, params) if inv else None
            if not c:
                return None
            return (
                f"Returns true only if every {loop.noun} {c[1]}. "
                f"It returns false at the first {loop.noun} that does not.{note}",
                line,
            )
        mc = match_cond(cond, loop, params)
        if not mc:
            return None
        order = "last" if loop.reverse else "first"
        cast = r"(?:\( [\w ]+ \) |static_cast < [\w ]+ > \( )?"
        if loop.index and re.fullmatch(rf"{cast}{loop.index}(?: \))?", hit):
            fail = number(final)
            if fail is None or fail >= 0:
                return None
            if mc[0] == "that":
                return (
                    f"Finds the {order} position of {mc[1]} and returns it (counting from zero), "
                    f"or {value_words(final, params)} if it is not there.{note}",
                    line,
                )
            return (
                f"Finds the {order} {loop.noun} {mc[0]} {said(mc)} and returns its position "
                f"(counting from zero), or {value_words(final, params)} if there is none.{note}",
                line,
            )
        what = f"{loop.noun} {mc[0]} {said(mc)}"
        if final in ("nullptr", "NULL", "0"):
            if re.fullmatch(rf"& {loop.item}", hit):
                return (
                    f"Finds the {order} {what} and returns a pointer to it, or a null pointer if there is none.{note}",
                    line,
                )
            if loop.local and re.fullmatch(loop.item, hit):
                return (
                    f"Finds the {order} {what} and returns it, or a null pointer if there is none.{note}",
                    line,
                )
        return None

    start = decls[acc]
    # ---- store-and-break search: found = -1; if (match) { found = i; break; }
    if kind(content) == "IF_STMT" and len(kids(content)) == 2:
        cond_c, then = kids(content)
        inner = [text(x).rstrip(" ;") for x in stmts(then)]
        if loop.index and inner == [f"{acc} = {loop.index}", "break"]:
            fail = number(start)
            mc = match_cond(text(cond_c), loop, params, avoid=(acc,))
            if fail is None or fail >= 0 or not mc:
                return None
            order = "last" if loop.reverse else "first"
            if mc[0] == "that":
                return (
                    f"Finds the {order} position of {mc[1]} (counting from zero), or {value_words(start, params)} if it is not there.{note}",
                    line,
                )
            return (
                f"Finds the {order} {loop.noun} {mc[0]} {said(mc)} and returns its position "
                f"(counting from zero), or {value_words(start, params)} if there is none.{note}",
                line,
            )
    # ---- filtered or plain updates
    guard = None
    update = content
    if kind(content) == "IF_STMT" and len(kids(content)) == 2:
        cond_c, then = kids(content)
        update = one(then)
        if update is None:
            return None
        guard = text(cond_c)
    utext = text(update).rstrip(" ;")
    a = re.escape(acc)

    def extreme(value, big):
        part = item_part(value, loop)
        if not part or part[0] == "pred":
            return None
        if part[0] == "field":
            what, among = part[1], f"among the {plural(loop.noun)}"
        elif loop.local:
            what, among = loop.noun, "found"
        else:
            what = "value"
            among = "in the list" if loop.noun == "value" else f"among the {plural(loop.noun)}"
        word = "largest" if big else "smallest"
        first = re.fullmatch(r"((?:\w+ (?:->|\.) )*\w+) \[ 0 \](?: (?:\.|->) (\w+))?", start)
        if first and not loop.local and loop.container == first[1] and (
            (words(first[2]) if first[2] else None) == (part[1] if part[0] == "field" else None)
        ):
            return (f"Returns the {word} {what} {among}. It starts from the first one, so the list must not be empty.{note}", line)
        if re.fullmatch(NUM, start):
            s0 = value_words(start, params)
            edge = "larger" if big else "smaller"
            return (
                f"Returns the {word} {what} {among}, or {s0} if none is {edge} than {s0} (including when there are none).{note}",
                line,
            )
        if (LARGEST if not big else SMALLEST).fullmatch(start):
            limit = "largest" if not big else "smallest"
            return (f"Returns the {word} {what} {among}, or the {limit} possible value if there are none.{note}", line)
        return None

    # smallest / largest so far: if (x < m) m = x;  or  m = std::max(m, x);
    if guard:
        m = re.fullmatch(rf"{a} = (.+)", utext)
        g = re.fullmatch(r"(.+?) (<|>|<=|>=) (.+)", strip_parens(guard))
        if m and g:
            value = m[1]
            lft, op, rgt = g.groups()
            if rgt == acc and lft == value:
                return extreme(value, op in (">", ">="))
            if lft == acc and rgt == value:
                return extreme(value, op in ("<", "<="))
    else:
        m = re.fullmatch(rf"{a} = (?:std :: )?(max|min) \( (.+) \)", utext)
        if m:
            args = split_args(m[2])
            if len(args) == 2 and acc in args:
                value = args[1] if args[0] == acc else args[0]
                if not re.search(rf"\b{a}\b", value):
                    return extreme(value, m[1] == "max")
            return None
    if not re.fullmatch(NUM, start) or number(start) != 0:
        return None
    # count: c++ / ++c / c += 1 / c = c + 1
    if utext in (f"{acc} ++", f"++ {acc}", f"{acc} += 1", f"{acc} = {acc} + 1"):
        if guard:
            c = condition(guard, loop, params, avoid=(acc,))
            if not c:
                return None
            return (f"Counts {c[0]}. It returns 0 if there are none.{note}", line)
        return (f"Counts the {plural(loop.noun)}.{note}", line)
    # total: t += e / t = t + e / t = e + t
    m = (
        re.fullmatch(rf"{a} \+= (.+)", utext)
        or re.fullmatch(rf"{a} = {a} \+ (.+)", utext)
        or re.fullmatch(rf"{a} = (.+?) \+ {a}", utext)
    )
    if m:
        part = item_part(m[1], loop)
        if not part or part[0] == "pred":
            return None
        if part[0] == "field":
            what = f"the {part[1]} of "
        elif loop.local:
            what = f"the {loop.noun} of "
        else:
            what = ""
        if guard:
            c = condition(guard, loop, params, avoid=(acc,))
            if not c:
                return None
            target = c[0]
        else:
            target = f"all the {plural(loop.noun)}" if not loop.local else "all the items"
        return (f"Adds up {what}{target}. It returns 0 if there are none.{note}", line)
    return None


def library(fn, body, params):
    """One-line uses of standard algorithms on a whole container."""
    s = stmts(body)
    if len(s) != 1:
        return None
    v = ret_value(s[0])
    if v is None:
        return None
    def rng(n):
        return rf"(\w+) \. begin \( \) , \{n} \. end \( \)|std :: begin \( (\w+) \) , std :: end \( \{n + 1} \)"

    def cont(m):
        name = m[1] or m[2]
        return name if name in params else None

    m = re.fullmatch(rf"(?:std :: )?count \( (?:{rng(1)}) , (.+) \)", v)
    if m and cont(m):
        other = value_words(m[3], params)
        if other:
            return (f"Counts how many items in {words(cont(m))} are equal to {other}.", s[0].location.line)
    m = re.fullmatch(rf"(?:std :: )?find \( (?:{rng(1)}) , (.+) \) (!=|==) (\w+) \. end \( \)", v)
    if m and cont(m) and m[5] == cont(m):
        other = value_words(m[3], params)
        if other:
            yes = "is" if m[4] == "!=" else "is not"
            return (f"Returns true if {other} {yes} in {words(cont(m))}.", s[0].location.line)
    m = re.fullmatch(rf"\* (?:std :: )?(max|min)_element \( (?:{rng(2)}) \)", v)
    if m and (m[2] or m[3]) in params:
        word = "largest" if m[1] == "max" else "smallest"
        return (
            f"Returns the {word} value in {words(m[2] or m[3])}. The list must not be empty.",
            s[0].location.line,
        )
    m = re.fullmatch(rf"(?:std :: )?accumulate \( (?:{rng(1)}) , ({NUM}) \)", v)
    if m and (m[1] or m[2]) in params and number(m[3]) == 0:
        return (f"Adds up all the values in {words(m[1] or m[2])}.", s[0].location.line)
    c = clamp_expr(v, params)
    if c:
        return (c, s[0].location.line)
    return None


def clamp_text(name, lo, hi, params):
    a, b = number(lo), number(hi)
    if a is None or b is None or a > b:
        return None
    lo, hi = tidy(lo), tidy(hi)
    return (
        f"Keeps {words(name)} between {lo} and {hi}: values below {lo} become {lo}, "
        f"values above {hi} become {hi}, and the rest stay the same."
    )


def clamp_expr(v, params):
    p = "|".join(re.escape(x) for x in params) or r"(?!)"
    m = re.fullmatch(rf"(?:std :: )?clamp \( ({p}) , ({NUM}) , ({NUM}) \)", v)
    if m:
        return clamp_text(m[1], m[2], m[3], params)
    # max(lo, min(x, hi)) in any argument order, and min(hi, max(lo, x))
    outer = re.fullmatch(r"(?:std :: )?(max|min) \( (.+) \)", v)
    if not outer:
        return None
    args = split_args(outer[2])
    if len(args) != 2:
        return None
    inner_i = [i for i, x in enumerate(args) if re.match(r"(?:std :: )?(?:max|min) \(", x)]
    if len(inner_i) != 1:
        return None
    lit = args[1 - inner_i[0]]
    inner = re.fullmatch(r"(?:std :: )?(max|min) \( (.+) \)", args[inner_i[0]])
    if not inner or inner[1] == outer[1] or not re.fullmatch(NUM, lit):
        return None
    iargs = split_args(inner[2])
    if len(iargs) != 2:
        return None
    names = [x for x in iargs if x in params]
    nums = [x for x in iargs if re.fullmatch(NUM, x)]
    if len(names) != 1 or len(nums) != 1:
        return None
    if outer[1] == "max":  # max(lo, min(x, hi))
        return clamp_text(names[0], lit, nums[0], params)
    return clamp_text(names[0], nums[0], lit, params)  # min(hi, max(lo, x))


def split_args(t):
    out, depth, cur = [], 0, []
    for tok in t.split(" "):
        if tok in ("(", "<", "[", "{"):
            depth += 1
        elif tok in (")", ">", "]", "}"):
            depth -= 1
        if tok == "," and depth == 0:
            out.append(" ".join(cur))
            cur = []
        else:
            cur.append(tok)
    out.append(" ".join(cur))
    return [x.strip() for x in out]


def clamp_ifs(fn, body, params):
    """if (v < lo) v = lo; if (v > hi) v = hi; return v;  (or return lo / hi)"""
    s = stmts(body)
    if len(s) != 3 or kind(s[0]) != "IF_STMT" or kind(s[1]) != "IF_STMT":
        return None
    final = ret_value(s[2])
    if final not in params:
        return None
    lo = hi = None
    for x in s[:2]:
        ch = kids(x)
        if len(ch) != 2:
            return None
        cond = text(ch[0])
        act = one(ch[1])
        if act is None:
            return None
        atext = ret_value(act) or text(act).rstrip(" ;")
        m = re.fullmatch(rf"{re.escape(final)} (<|<=|>|>=) ({NUM})", cond)
        if not m:
            return None
        if atext not in (f"{final} = {m[2]}", m[2]):
            return None
        if m[1].startswith("<"):
            if lo is not None:
                return None
            lo = m[2]
        else:
            if hi is not None:
                return None
            hi = m[2]
    if lo is None or hi is None:
        return None
    t = clamp_text(final, lo, hi, params)
    return (t, s[0].location.line) if t else None


def ladder(fn, body, params):
    """if (x < 10) return A; else if (x < 20) return B; ... return Z;"""
    chain = []
    s = stmts(body)
    final = None
    queue = list(s)
    while queue:
        x = queue.pop(0)
        if kind(x) == "IF_STMT":
            ch = kids(x)
            if len(ch) not in (2, 3):
                return None
            then = one(ch[1])
            r = ret_value(then) if then is not None else None
            if r is None:
                return None
            chain.append((text(ch[0]), r))
            if len(ch) == 3:
                queue = stmts(ch[2]) + queue
        elif kind(x) == "RETURN_STMT" and not queue:
            final = ret_value(x)
        else:
            return None
    if final is None or len(chain) < 2:
        return None
    var = None
    steps = []
    for cond, r in chain:
        m = re.fullmatch(rf"(\w+) (<|<=|>|>=) ({NUM})", cond)
        if not m or not re.fullmatch(LIT, r):
            return None
        if var and m[1] != var:
            return None
        var = m[1]
        steps.append((m[2], m[3], r))
    if var not in params or not re.fullmatch(LIT, final):
        return None
    up = all(op.startswith("<") for op, _, _ in steps)
    down = all(op.startswith(">") for op, _, _ in steps)
    vals = [number(n) for _, n, _ in steps]
    if up and any(b <= a for a, b in zip(vals, vals[1:])):
        return None
    if down and any(b >= a for a, b in zip(vals, vals[1:])):
        return None
    if not (up or down):
        return None
    integer = params[var].replace("const ", "").strip() in BUILTIN - {"float", "double"} and all(
        re.fullmatch(r"-?\d+", n) for _, n, _ in steps
    )
    # Build regions from low to high: list of (low_bound, high_bound, result).
    # A bound is (value, inclusive) or None for open-ended.
    regions = []
    if up:
        low = None
        for op, n, r in steps:
            high = (n, op == "<=")
            regions.append((low, high, r))
            low = (n, op == "<")  # next region starts at n (inclusive if op was '<')
        regions.append((low, None, final))
    else:
        high = None
        for op, n, r in steps:
            low = (n, op == ">=")
            regions.append((low, high, r))
            high = (n, op == ">")  # region below ends at n (inclusive if op was '>')
        regions.append((None, high, final))
        regions.reverse()
    parts = []
    for low, high, r in regions:
        parts.append(f"{value_words(r, params)} {region_words(low, high, integer)}")
    return (
        f"Sorts {words(var)} into bands. It returns " + ", ".join(parts[:-1]) + ", and " + parts[-1] + ".",
        chain and s[0].location.line,
    )


def region_words(low, high, integer):
    def lo_int(b):
        return int(b[0]) if b[1] else int(b[0]) + 1

    def hi_int(b):
        return int(b[0]) if b[1] else int(b[0]) - 1

    if integer:
        if low is None:
            return f"for {hi_int(high)} and below"
        if high is None:
            return f"for {lo_int(low)} and above"
        a, b = lo_int(low), hi_int(high)
        return f"for {a}" if a == b else f"for {a} through {b}"
    def n(b):
        return tidy(b[0])
    if low is None:
        return f"for {n(high)} or less" if high[1] else f"below {n(high)}"
    if high is None:
        return f"for {n(low)} or more" if low[1] else f"above {n(low)}"
    start = f"from {n(low)}" if low[1] else f"from above {n(low)}"
    end = f"up to {n(high)}" if high[1] else f"to just under {n(high)}"
    return f"{start} {end}"


def map_lookup(fn, body, params):
    """auto it = m.find(k); if (it != m.end()) return it->second; return d;"""
    s = stmts(body)
    if len(s) != 3 or kind(s[0]) != "DECL_STMT" or kind(s[1]) != "IF_STMT":
        return None
    m = re.fullmatch(r"(?:const )?auto (\w+) = (\w+) \. find \( (\w+) \) ;?", text(s[0]))
    if not m or m[2] not in params or m[3] not in params:
        return None
    it, table, key = m.groups()
    ch = kids(s[1])
    if len(ch) != 2:
        return None
    cond = text(ch[0])
    then = one(ch[1])
    hit = ret_value(then) if then is not None else None
    final = ret_value(s[2])
    found = f"{it} -> second"
    if cond == f"{it} != {table} . end ( )" and hit == found:
        default = final
    elif cond == f"{it} == {table} . end ( )" and final == found:
        default = hit
    else:
        return None
    d = value_words(default, params) if default else None
    if d is None:
        return None
    return (
        f"Looks up {words(key)} in {words(table)} and returns the stored value, or {d} if {words(key)} is not there.",
        s[0].location.line,
    )


def explain(fn):
    """Return (text, line) for a recognized building block, or None."""
    body = next((x for x in kids(fn) if kind(x) == "COMPOUND_STMT"), None)
    if body is None:
        return None
    params = {a.spelling: a.type.spelling for a in fn.get_arguments() if a.spelling}
    for rule in (library, clamp_ifs, ladder, map_lookup, accumulate):
        try:
            found = rule(fn, body, params)
        except (ValueError, IndexError, AttributeError):
            found = None
        if found:
            return dict(text=found[0], line=found[1])
    return None
