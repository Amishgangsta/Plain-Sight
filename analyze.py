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
import json, sys, re, hashlib
from pathlib import Path
from clang.cindex import Index
from build_settings import build_settings
from platforms import bundled_headers, host_headers, is_bundled, is_system, limit_memory
import blocks
from purpose import annotate, expand, value_type, guard_text


def words(s):
    return (
        re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", s.replace("_", " ")).strip().lower()
        or "unnamed"
    )


def kind(x):
    return x.kind.name


def children(x):
    return list(x.get_children())


def raw(x):
    a, b = x.extent.start.offset, x.extent.end.offset
    return " ".join(data[a : min(b, a + 280)].decode("utf8", "replace").split())


ops = {
    "==": "equals",
    "!=": "does not equal",
    "<": "is less than",
    ">": "is greater than",
    "<=": "is at most",
    ">=": "is at least",
    "&&": "and",
    "||": "or",
    "+": "plus",
    "-": "minus",
    "*": "times",
    "/": "divided by",
    "=": "gets",
    "+=": "increases by",
    "-=": "decreases by",
}


def say(x):
    k = kind(x)
    ch = children(x)
    s = raw(x)
    if k == "PAREN_EXPR" and re.fullmatch(
        r"GGML_PAD\(ggml_nbytes\(&\w+->info(?:\.back\(\)|\[i - 1\])\.t\), \w+->alignment\)",
        s,
    ):
        return "the previous tensor’s size in bytes rounded up for alignment"
    if k == "UNEXPOSED_EXPR" and len(ch) == 1:
        return say(ch[0])
    if k == "PAREN_EXPR" and ch:
        return "(" + say(ch[0]) + ")"
    if k == "DECL_REF_EXPR":
        return words(x.spelling)
    if k == "MEMBER_REF_EXPR" and x.spelling:
        if re.fullmatch(r"\w+->info(?:\.back\(\)|\[i - 1\])\.offset", s):
            return "the previous tensor’s offset"
        if re.fullmatch(r"\w+->kv\[\w+\]\.is_array", s):
            return "the selected entry is an array"
        selected = re.fullmatch(
            r"\w+->info\[tensor_id\]\.(offset|t\.name|t\.data|t\.type|t\.ne)", s
        )
        if selected:
            return "the selected tensor’s " + (
                "dimension sizes" if x.spelling == "ne" else words(x.spelling)
            )
        if ch and raw(ch[0]) and raw(ch[0]) != "this":
            return say(ch[0]) + "’s " + words(x.spelling)
        return "this object’s " + words(x.spelling)
    if k == "CSTYLE_CAST_EXPR" and ch:
        target = {
            "int": "an integer",
            "float": "a floating-point number",
            "double": "a double-precision number",
            "void *": "a generic pointer",
            "uintptr_t": "an integer address",
        }.get(x.type.spelling)
        if target:
            return say(ch[-1]) + " converted to " + target
    if k == "LAMBDA_EXPR" and ch:
        stmts = children(ch[-1])
        if len(stmts) == 1 and kind(stmts[0]) == "RETURN_STMT" and children(stmts[0]):
            return say(children(stmts[0])[0])
    if k == "ARRAY_SUBSCRIPT_EXPR" and len(ch) == 2:
        return "item at index " + say(ch[1]) + " in " + say(ch[0])
    if k in ("BINARY_OPERATOR", "COMPOUND_ASSIGNMENT_OPERATOR") and len(ch) == 2:
        op = (
            data[ch[0].extent.end.offset : ch[1].extent.start.offset]
            .decode("utf8", "replace")
            .strip()
        )
        if op in ("=", "+=", "-="):
            left, right = map(say, ch)
            if op == "=":
                return f"set {left} to {right}"
            if op == "+=":
                return f"add {right} to {left}"
            return f"subtract {right} from {left}"
        if op == "<=" and say(ch[1]) == "0":
            return say(ch[0]) + " is zero or negative"
        if op == "%":
            return "the remainder after dividing " + say(ch[0]) + " by " + say(ch[1])
        if op in ops:
            return say(ch[0]) + " " + ops[op] + " " + say(ch[1])
    if k == "UNARY_OPERATOR" and ch:
        if s.startswith("++") or s.endswith("++"):
            return "increase " + say(ch[0]) + " by one"
        if s.startswith("--") or s.endswith("--"):
            return "decrease " + say(ch[0]) + " by one"
        if s.startswith("-"):
            return "negative " + say(ch[0])
        if s.startswith("!"):
            inner = ch[0]
            while kind(inner) == "UNEXPOSED_EXPR" and len(children(inner)) == 1:
                inner = children(inner)[0]
            if kind(inner) == "DECL_REF_EXPR" and inner.referenced:
                definition = inner.referenced
                if (
                    str(definition.location.file) == str(x.location.file)
                    and definition.extent.end.offset < x.extent.start.offset
                ):
                    gap = data[definition.extent.end.offset : x.extent.start.offset]
                    if re.fullmatch(rb"[;\s]*if\s*\(\s*", gap) and any(
                        kind(z) == "CALL_EXPR"
                        and z.spelling == "fopen"
                        and say(z).startswith("open ")
                        for z in definition.walk_preorder()
                    ):
                        return "the file could not be opened"
            if kind(inner) == "CALL_EXPR" and inner.spelling == "operator==":
                pair = [say(a) for a in inner.get_arguments()]
                if len(pair) != 2:
                    pair = [say(a) for a in children(inner) if kind(a) != "DECL_REF_EXPR" or a.spelling != "operator=="][:2]
                if len(pair) == 2:
                    return pair[0] + " is not equal to " + pair[1]
            if kind(inner) == "CALL_EXPR" and inner.type.spelling == "bool":
                return (
                    "the call to "
                    + words(inner.spelling)
                    + " returns false ("
                    + ", ".join(say(a) for a in inner.get_arguments())
                    + ")"
                )
            if inner.type.kind.name == "POINTER":
                return say(inner) + " is a null pointer"
            return "the test for “" + say(ch[0]) + "” is false"
        if s.startswith("&"):
            return "the address of " + say(ch[0])
    if k == "CALL_EXPR":
        args = [say(a) for a in list(x.get_arguments())[:8] if raw(a)]
        name = x.spelling
        # The bundled C++ library has its own "not equal"; the Linux one is "equal" turned around, as above.
        if name == "operator!=" and len(args) == 2 and x.referenced and x.referenced.location.file and is_bundled(x.referenced.location.file.name):
            return args[0] + " is not equal to " + args[1]
        if name == "ggml_nbytes" and re.fullmatch(
            r"ggml_nbytes\(&\w+->info\[\w+\]\.t\)", s
        ):
            return "the selected tensor’s size in bytes"
        if name == "c_str" and re.fullmatch(
            r"\w+->kv\[\w+\]\.get_val<std::string>\(\)\.c_str\(\)", s
        ):
            return "the selected entry’s text"
        if name == "ov_log" and len(args) >= 2 and args[1].startswith('"'):
            # Keep the message and arguments, omitting format-control syntax.
            message = re.sub(
                r"%(?:[-+ #0]*\d*(?:\.\d+)?(?:ll|l|z|h)?[diuoxXfFeEgGcs])",
                "…",
                args[1].strip('"'),
            )
            if message.count("…") == len(args) - 2:
                for value in args[2:]:
                    message = message.replace("…", value, 1)
                return "write to the log “" + message + "”"
        if name == "get_type" and re.fullmatch(r"\w+->kv\[\w+\]\.get_type\(\)", s):
            return "the selected entry’s value type"
        if name == "c_str" and re.fullmatch(
            r"\w+->kv\[\w+\]\.get_key\(\)\.c_str\(\)", s
        ):
            return "the selected entry’s name"
        if name == "data" and re.fullmatch(r"\w+->kv\[\w+\]\.data\.data\(\)", s):
            return "the address of the selected entry’s data"
        if name == "c_str" and re.fullmatch(
            r"\w+->kv\[\w+\]\.data_string\[\w+\]\.c_str\(\)", s
        ):
            return "the text at the requested index in the selected entry"
        if name.endswith("_check_reserved_keys") and len(args) == 2:
            return "Check whether this name has special rules for its value"
        if name.endswith("_remove_key") and len(args) == 2:
            return "Remove the old entry for this name if present"
        if name == "basic_string" and s.isidentifier():
            return words(s)
        if (
            name == "emplace_back"
            and args
            and x.referenced
            and x.referenced.semantic_parent
            and "std::" in str(x.referenced.semantic_parent.type.spelling)
        ):
            return "Append a new entry using " + " and ".join(map(expand, args))
        if name == "get_val" and re.fullmatch(
            r"\w+(?:->|\.)\w+\[\w+\]\.get_val<\w+>\(\)", s
        ):
            return "the selected entry’s value as " + value_type(
                s.split("get_val<")[-1].split(">")[0]
            )

        if (
            name == "ggml_set_input"
            and args
            and x.referenced
            and "ggml" in str(x.referenced.location.file)
        ):
            return (
                "mark "
                + expand(args[0].removeprefix("t "))
                + " as an input to the calculation"
            )
        ref = x.referenced
        if name == "basic_string" and s.startswith('"') and s.endswith('"'):
            return s
        if (
            name == "operator<<"
            and len(ch) == 3
            and re.match(r"(std::)?(cout|cerr|clog)\s*<<", s)
        ):
            left = raw(ch[0])
            start = {
                "std::cout": "print ",
                "std::cerr": "write to the error stream ",
                "std::clog": "write to the log stream ",
            }
            prefix = start[left] if left in start else say(ch[0]) + ", then "
            value = say(ch[-1])
            if value.startswith("call "):
                return prefix + "the result of calling " + value[5:]
            return prefix + (
                "a new line" if raw(ch[-1]) in (r'"\n"', "std::endl") else value
            )
        if name == "operator=" and len(ch) == 3:
            return "set " + say(ch[0]) + " to " + say(ch[-1])
        if name == "operator[]" and len(ch) >= 2:
            label = "key" if "map<" in ch[0].type.spelling else "index"
            return "the entry at " + label + " " + say(ch[-1]) + " in " + say(ch[0])
        if name == "operator->" and ch:
            return say(ch[0])
        if name == "move" and s.startswith("std::move(") and args:
            return "a move from " + args[0]
        if name == "make_unique" and s.startswith("std::make_unique<"):
            return (
                "a new "
                + s.split("<", 1)[1].split(">", 1)[0]
                + (" using " + ", ".join(args) if args else "")
            )
        if name == "count_if" and len(args) == 3 and s.startswith("std::count_if("):
            actual = list(x.get_arguments())
            begin, end = raw(actual[0]), raw(actual[1])
            if (
                begin.endswith(".begin()")
                and end == begin[:-8] + ".end()"
                and kind(actual[2]) == "LAMBDA_EXPR"
            ):
                parameters = [
                    v.spelling for v in children(actual[2]) if kind(v) == "PARM_DECL"
                ]
                if len(parameters) == 1:
                    return (
                        "the number of items "
                        + parameters[0]
                        + " in "
                        + begin[:-8]
                        + " for which "
                        + args[2]
                    )
        if ch and kind(ch[0]) == "MEMBER_REF_EXPR" and children(ch[0]):
            obj = children(ch[0])[0]
            owner = say(obj)
            if name == "what" and "exception" in obj.type.spelling:
                return "the exception message"
            if name == "push_back" and args and "std::" in obj.type.spelling:
                return "add " + args[0] + " to the end of " + owner
            if name == "size" and "std::" in obj.type.spelling:
                return "the number of items in " + owner
            if name == "empty" and "std::" in obj.type.spelling:
                return owner + " is empty"
            if name and not name.startswith("operator"):
                return (
                    "call "
                    + words(name)
                    + " on "
                    + owner
                    + (" with " + ", ".join(args) if args else "")
                )
        if ref and ref.location.file and is_system(ref.location.file.name):
            if name == "fopen" and len(args) == 2:
                mode = {
                    '"wb"': "for binary writing, replacing any existing contents",
                    '"rb"': "for reading binary data",
                    '"w"': "for writing, replacing any existing contents",
                    '"r"': "for reading",
                }.get(args[1], "with mode " + args[1])
                return "open " + args[0] + " " + mode
            if name == "fwrite" and len(args) == 4:
                return f"try to write {args[2]} items of {args[1]} byte(s) from {args[0]} to {args[3]}"
            if name == "fclose" and args:
                return "close " + args[0]
            if name in ("puts", "printf"):
                return "print " + ", ".join(args)
        if name and not name.startswith("operator"):
            target = raw(ch[0]) if ch else ""
            obj = re.split(r"\.|->", target)
            return (
                "call "
                + words(name)
                + (" on " + obj[0] if len(obj) > 1 else "")
                + (" with " + ", ".join(args) if args else "")
            )
    if k == "CONDITIONAL_OPERATOR" and len(ch) == 3:
        return say(ch[1]) + " if " + say(ch[0]) + ", otherwise " + say(ch[2])
    return s or x.spelling or "unresolved expression"


def error_message(expr, function_name, inside_try):
    match = re.fullmatch(
        r'std::(?:invalid_argument|logic_error|runtime_error|out_of_range)\(("[^"]*")\)',
        raw(expr),
    )
    error = "the error " + match[1] if match else raw(expr)
    if kind(expr) in {
        "INTEGER_LITERAL",
        "FLOATING_LITERAL",
        "CHARACTER_LITERAL",
        "CXX_BOOL_LITERAL_EXPR",
    }:
        error = "the value " + raw(expr)
    if inside_try:
        return (
            "Raise "
            + error
            + ". Look for a matching catch here before leaving the function."
        )
    return f"Stop {function_name} and raise {error}."


def explain_role(fn, rows):
    """Explain a supported effect and the guard that prevents it. Never infer intent from names."""
    evidence = []
    statements = [r for r in rows if r["depth"] == 0]
    for step in statements:
        if (
            step["tag"] == "Action"
            and step["body"].startswith("Open ")
            and "replacing any existing contents" in step["body"]
        ):
            evidence.append(
                dict(
                    line=step["line"],
                    text="This can replace an existing file. Opening it for writing can erase the previous contents before any new data is saved.",
                )
            )
            break
    updates = [
        r
        for r in statements
        if r["tag"] == "Action"
        and r["body"].startswith(("Add ", "Subtract ", "Set "))
        and "this object’s " in r["body"]
    ]
    if updates:
        for r in updates[:2]:
            evidence.append(dict(line=r["line"], text=r["body"] + "."))
    if rows and rows[0]["tag"] == "Branch":
        results = [r for r in rows if r["tag"] == "Return"]
        if results:
            evidence.append(
                dict(
                    line=rows[0]["line"],
                    text="The value of "
                    + rows[0]["body"].removeprefix("Choose a case using ")
                    + " selects a branch. The branches include "
                    + str(len(results))
                    + " return statements.",
                )
            )
    if len(rows) == 1 and rows[0]["tag"] == "Return":
        value = rows[0]["body"].removeprefix("Leave this function and return ")
        if value.startswith("this object’s "):
            evidence.append(dict(line=rows[0]["line"], text="Reports " + value + "."))
    if kind(fn) == "CONSTRUCTOR":
        evidence.append(
            dict(
                line=fn.location.line, text="Sets up a new " + fn.spelling + " object."
            )
        )
    if fn.spelling == "main":
        evidence.append(
            dict(line=fn.location.line, text="This is the program’s entry point.")
        )
    actions = [r for r in statements if r["tag"] == "Action"]
    for i, step in enumerate(rows[:-1]):
        if step["depth"] or step["tag"] != "Check":
            continue
        stop = rows[i + 1]
        if stop["depth"] != 1 or not (
            stop["tag"] == "Return"
            or (stop["tag"] == "Exit" and stop["body"].startswith("Stop "))
        ):
            continue
        next_action = next((r for r in actions if r["line"] > stop["end"]), None)
        if not next_action:
            continue
        verb = next_action["body"].split(". Store the result")[0].rstrip(".")
        evidence.append(
            dict(
                line=step["line"],
                text=step["body"]
                + ", the function exits before this action on line "
                + str(next_action["line"])
                + " — "
                + verb
                + ".",
                target=next_action["line"],
            )
        )
        if len(evidence) >= 5:
            break
    return evidence


def describe_class(record):
    fields = []
    for field in children(record):
        if kind(field) != "FIELD_DECL":
            continue
        fields.append(
            dict(
                name=field.spelling,
                title=words(field.spelling),
                type=field.type.spelling,
                line=field.location.line,
                usr=field.get_usr(),
            )
        )
    return dict(
        name=record.spelling,
        usr=record.get_usr(),
        line=record.location.line,
        fields=fields,
    )


def rewrite_steps(rows, messages):
    for index, text in messages.items():
        old = rows[index]["body"]
        rows[index]["body"] = text
        for step in rows:
            step["when"] = step["when"].replace(old, text)


def recognize_search(fn, source, rows):
    # Bind each operand once. Both direct arrays and accessor-based searches
    # must store the current index and leave the loop on equality.
    search = re.fullmatch(
        r"\{ (?P<type>int|int64_t|long) (?P<found>\w+) = - 1 ; "
        r"(?:(?:const )?(?P=type) (?P<size>\w+) = (?P<counter>\w+) \( (?P<owner>\w+) \) ; )?"
        r"for \( (?P=type) (?P<index>\w+) = 0 ; (?P=index) < (?P<count>\w+) ; "
        r"(?:\+\+ (?P=index)|(?P=index) \+\+) \) \{ "
        r"if \( (?:std :: )?strcmp \( (?P<name>\w+) , "
        r"(?:(?P<array>\w+) \[ (?P=index) \](?: \. \w+)?|(?P<getter>\w+) \( (?P<context>\w+) , (?P=index) \))"
        r" \) == 0 \) \{ (?P=found) = (?P=index) ; break ; \} \} return (?P=found) ; \}",
        source,
    )
    if not search or fn.result_type.spelling != search["type"]:
        return
    params = {arg.spelling: arg.type.spelling for arg in fn.get_arguments()}
    container = search["array"] or search["context"]
    if (
        container not in params
        or search["name"] not in params
        or len(
            {
                container,
                search["name"],
                search["index"],
                search["found"],
                search["count"],
            }
        )
        != 5
    ):
        return
    if search["size"]:
        if search["size"] != search["count"] or search["owner"] != container:
            return
    elif params.get(search["count"]) != search["type"]:
        return
    loop = 2 if search["size"] else 1
    if len(rows) != loop + 5:
        return
    item = "entry"
    if search["getter"] and search["counter"]:
        for suffix, accessor, label in (
            ("_get_n_kv", "_get_key", "setting"),
            ("_get_n_tensors", "_get_tensor_name", "tensor"),
        ):
            if (
                search["counter"].endswith(suffix)
                and search["getter"]
                == search["counter"].removesuffix(suffix) + accessor
            ):
                item = label
    rows[loop].update(operation="search_name", item=item)
    messages = {
        0: "Start with -1 to mean no match",
        loop: f"Visit each {item} in order, starting at position zero",
        loop + 1: "If the text matches the requested value",
        loop + 2: "Keep this position",
        loop + 3: "Stop searching",
        loop + 4: "Return the position, or -1 if there was no match",
    }
    if loop == 2:
        messages[1] = "Get the number of entries to check"
    rewrite_steps(rows, messages)


def early_search(fn, source, rows):
    """Recognize traversal and comparison separately, binding the returned index."""
    if fn.result_type.spelling not in ("int", "long", "int64_t") or len(rows) not in (
        4,
        6,
    ):
        return
    params = {a.spelling: a.type.spelling for a in fn.get_arguments()}
    source = re.sub(r"\{ (return [^;{}]+ ;) \}", r"\1", source)
    # A while loop with a single trailing increment has the same visit order.
    loop = re.fullmatch(
        r"\{ (int|long|size_t|int64_t) (\w+) = 0 ; while \( (\2 < [^;{}]+) \) \{ (if .+ ;) (?:\2 \+\+|\+\+ \2) ; \} return - 1 ; \}",
        source,
    )
    if loop:
        source = f"{{ for ( {loop[1]} {loop[2]} = 0 ; {loop[3]} ; ++ {loop[2]} ) {{ {loop[4]} }} return - 1 ; }}"
    if len(rows) != (6 if loop else 4):
        return
    head = re.fullmatch(
        r"\{ for \( (int|long|size_t|int64_t|std :: size_t) (\w+) = (.+?) ; (.+?) ; ([^;{}]+?) \) (.+) return - 1 ; \}",
        source,
    )
    if not head:
        return
    typ, i, start, condition, step, block = head.groups()
    if block.startswith("{ ") and block.endswith(" }"):
        block = block[2:-2]
    test = re.fullmatch(
        r"if \( (.+) \) return (?:(?:\( int \) )?"
        + i
        + r"|static_cast < int > \( "
        + i
        + r" \)) ;",
        block,
    )
    if not test or i in params:
        return
    compare = test[1]
    eq = re.fullmatch(r"(.+) == (.+)", compare)
    strings = re.fullmatch(r"(?:std :: )?strcmp \( (.+) , (.+) \) == 0", compare)
    if not eq:
        return
    left, right = (strings or eq).groups()
    if left in params:
        left, right = right, left
    access = re.fullmatch(r"(\w+) \[ " + i + r" \](?: \. (\w+))?", left)
    if not access or access[1] not in params or right not in params:
        return
    collection, field = access.groups()
    size = collection + " . size ( )"
    reverse = step in (i + " --", "-- " + i)
    if reverse:
        if (
            typ not in ("int", "long", "int64_t")
            or condition != i + " >= 0"
            or start
            not in (
                "( " + typ + " ) " + size + " - 1",
                *(n + " - 1" for n, t in params.items() if t == typ),
            )
        ):
            return
    elif (
        step not in (i + " ++", "++ " + i)
        or start != "0"
        or condition
        not in (
            i + " < " + size,
            *(i + " < " + n for n, t in params.items() if t == typ),
        )
    ):
        return
    if not strings and "*" in params[right]:
        return
    pos = int(bool(loop))
    order = "last" if reverse else "first"
    subject = "its " + words(field) if field else "the item"
    target = "the requested value"
    rows[pos].update(
        operation="early_search", order=order, subject=subject, target=target
    )
    messages = {
        pos: (
            "Visit the items from the end toward the start"
            if reverse
            else "Visit the items in order, starting at position zero"
        ),
        pos + 1: f"If {subject} equals {target}",
        pos + 2: "Return this position immediately",
        len(rows) - 1: "Return -1 if nothing matched",
    }
    rewrite_steps(rows, messages)


def integer_result(fn, source, rows):
    """Derive inclusive boundaries only for a complete int-to-int rule."""
    if fn.result_type.spelling != "int" or not rows:
        return
    args = [
        a.spelling
        for a in fn.get_arguments()
        if a.type.spelling in ("int", "const int") and a.spelling
    ]
    literal = r"(?:0|[1-9]\d{0,7})"
    for name in args:
        if not re.fullmatch(r"\w+", name):
            continue
        if len(rows) == 1:
            lib = re.fullmatch(
                r"\{ return std :: (max|min) \( (\w+) , (\w+) \) ; \}", source
            )
            ternary = re.fullmatch(
                r"\{ return "
                + name
                + r" (<|>|<=|>=) ("
                + literal
                + r") \? (\w+) : (\w+) ; \}",
                source,
            )
            if lib and name in (lib[2], lib[3]):
                value = lib[3] if lib[2] == name else lib[2]
                if not re.fullmatch(literal, value):
                    continue
                lower = lib[1] == "max"
            elif ternary and {ternary[3], ternary[4]} == {name, ternary[2]}:
                value = ternary[2]
                lower = ternary[1].startswith("<") == (ternary[3] == value)
            else:
                continue
            bound = "at least" if lower else "at most"
            rows[0].update(
                operation="result_rule",
                explanation=f"The result is {bound} {value}. Values {'below' if lower else 'above'} {value} become {value}. All other values stay the same.",
            )
            rows[0][
                "body"
            ] = f"Return the {'larger' if lower else 'smaller'} of {words(name)} and {value}"
            return
        if not 5 <= len(rows) <= 24 or rows[0]["tag"] != "Check":
            continue
        flat = re.sub(r"\{ (return \d+ ;) \}", r"\1", source)
        rule = (
            r"if \( "
            + name
            + r" (<|<=) ("
            + literal
            + r") \) return ("
            + literal
            + r") ; "
        )
        tail = re.fullmatch(
            r"\{ ((?:(?:else )?"
            + rule
            + r"){2,8})(?:else )?return ("
            + literal
            + r") ; \}",
            flat,
        )
        if not tail:
            continue
        ranges = []
        low = None
        for op, limit, value in re.findall(rule, tail[1]):
            high = int(limit) - (op == "<")
            if low is not None and high < low:
                break
            ranges.append(
                f"{value} below {high+1}"
                if low is None
                else f"{value} for {low} through {high}"
            )
            low = high + 1
        else:
            ranges.append(f"{tail[5]} for {low} and above")
            rows[0].update(
                operation="result_rule",
                explanation="Groups the "
                + words(name)
                + " by range. It returns "
                + ", ".join(ranges)
                + ".",
            )
            return


def recognized_sequence(fn, body, rows):
    """Match complete short bodies, including the order and identity of operands."""
    if (
        not 1 <= len(rows) <= 24
        or body.extent.end.offset - body.extent.start.offset > 1500
    ):
        return
    source = " ".join(t.spelling for t in body.get_tokens() if t.kind.name != "COMMENT")
    if len(rows) == 2:
        lookup = re.fullmatch(
            r"\{ auto (\w+) = (\w+) \. find \( (\w+) \) ; return \1 == \2 \. end \( \) \? (nullptr|0) : \1 -> second ; \}",
            source,
        )
        if lookup and lookup[3] in {a.spelling for a in fn.get_arguments()}:
            fallback = "a null pointer" if lookup[4] == "nullptr" else "0"
            table = words(lookup[2]).removeprefix("gguf ")
            rewrite_steps(
                rows,
                {
                    0: f"Look up {words(lookup[3])} in the {table} table",
                    1: f"Return {fallback} if there is no match, otherwise return the stored value",
                },
            )
            rows[0].update(
                operation="result_rule",
                explanation=f"Looks up the {table} and returns {fallback} if there is no match.",
            )
            return
    if fn.result_type.spelling != "bool":
        integer_result(fn, source, rows)
        if len(rows) in (4, 6):
            early_search(fn, source, rows)
        if len(rows) in (6, 7):
            recognize_search(fn, source, rows)
        return
    args = list(fn.get_arguments())
    if len(args) != 1 or args[0].type.kind.name != "POINTER":
        return
    source = re.sub(r"(\w+(?: -> \w+)?) == nullptr", r"! \1", source)
    # Normalize only braces around a single boolean return.
    source = re.sub(r"\{ (return (?:true|false) ;) \}", r"\1", source)
    match = re.fullmatch(
        r"\{ if \( ! (?P<state>\w+) \|\| ! (?P=state) -> (?P<callback>\w+) \) return false ; "
        r"if \( (?P=state) -> (?P<flag>\w+) \) return true ; "
        r"if \( (?P=state) -> (?P=callback) \( (?P=state) -> \w+ \) \) "
        r"(?P<save>\{ (?P=state) -> (?P=flag) = true ; return true ; \}|return true ;) return false ; \}",
        source,
    )
    if (
        not match
        or match["state"] != args[0].spelling
        or match["flag"] == match["callback"]
    ):
        return
    saves = match["save"].startswith("{")
    if len(rows) != 7 + int(saves):
        return
    rows[0].update(operation="callback_check", saves=saves)
    messages = {
        0: "If the settings or callback are missing",
        2: "If the flag is already set",
        4: "If the callback returns true",
    }
    if saves:
        messages[5] = "Set the flag for later checks"
    rewrite_steps(rows, messages)


def describe(fn):
    body = next((x for x in children(fn) if kind(x) == "COMPOUND_STMT"), None)
    if not body:
        return
    rows = []

    try_depth = 0

    def walk(x, d=0, when=""):
        nonlocal try_depth
        k = kind(x)
        ch = children(x)
        line = x.extent.start.line

        def add(tag, msg, end=None):
            rows.append(
                dict(
                    line=line,
                    end=end or x.extent.end.line,
                    tag=tag,
                    body=msg[:600],
                    depth=d,
                    when=when,
                )
            )

        if k in {
            "IF_STMT",
            "DO_STMT",
            "CALL_EXPR",
            "CONDITIONAL_OPERATOR",
            "UNEXPOSED_EXPR",
            "PAREN_EXPR",
        }:
            assertion = re.fullmatch(
                r"(?:[A-Z0-9_]+_)?(?:ASSERT|assert)\s*\((.+)\)", raw(x)
            )
            if assertion and any(
                kind(n) == "CALL_EXPR"
                and n.spelling in {"abort", "ggml_abort", "__assert_fail"}
                for n in x.walk_preorder()
            ):
                message = guard_text(assertion[1])
                if assertion[1].isidentifier() and any(
                    kind(n) == "DECL_REF_EXPR"
                    and n.spelling == assertion[1]
                    and n.type.kind.name == "POINTER"
                    for n in x.walk_preorder()
                ):
                    message = (
                        "Check that "
                        + expand(words(assertion[1]))
                        + " is present. If this fails, the program stops."
                    )
                add("Guard", message)
                return
        if k == "CALL_EXPR" and x.spelling in {"abort", "ggml_abort"}:
            call = raw(x)
            if re.fullmatch(r"(?:::|std::)?abort\s*\(\s*\)", call) or call.startswith(
                "GGML_ABORT("
            ):
                message = re.match(
                    r'GGML_ABORT\(\s*"([^"\\%]+)"\s*\)$|GGML_ABORT\(\s*"([^"\\%]+): %s"\s*,',
                    call,
                )
                text = "Stop the program"
                if message:
                    text += " with the message “" + (message[1] or message[2]) + "”"
                add("Exit", text)
                return
        if k == "CXX_DELETE_EXPR" and ch:
            plural = bool(re.match(r"delete\s*\[", raw(x)))
            if raw(x) == "delete ctx":
                add("Action", "Free the working context’s memory")
                return
            add(
                "Action",
                "Free the "
                + ("array " if plural else "memory ")
                + "pointed to by "
                + expand(say(ch[-1])),
            )
            return
        if k == "COMPOUND_STMT":
            for a in ch:
                walk(a, d, when)
        elif k == "UNEXPOSED_EXPR" and len(ch) == 1:
            walk(ch[0], d, when)
        elif k == "CXX_THROW_EXPR":
            add(
                "Exit",
                (
                    error_message(ch[0], fn.spelling, try_depth > 0)
                    if ch
                    else "Rethrow the current exception"
                ),
            )
        elif k == "CXX_TRY_STMT" and ch:
            add("Try", "Try the following steps", line)
            try_depth += 1
            walk(ch[0], d + 1, when)
            try_depth -= 1
            for case in ch[1:]:
                walk(case, d, when)
        elif k == "CXX_CATCH_STMT" and ch:
            label = (
                "Handle any exception"
                if len(ch) == 1
                else "Handle exceptions matching " + ch[0].type.spelling
            )
            if len(ch) > 1 and re.fullmatch(
                r"(?:const )?std::exception\s*&?", ch[0].type.spelling
            ):
                label = (
                    "If the preceding steps raise a standard exception, handle it here"
                )
            if len(ch) > 1:
                type_name = re.sub(r"^const |[ &]+$", "", ch[0].type.spelling)
                meanings = {
                    "std::runtime_error": "a runtime error",
                    "std::invalid_argument": "an invalid argument error",
                    "std::out_of_range": "an out-of-range error",
                    "std::logic_error": "a logic error",
                    "std::overflow_error": "an overflow error",
                    "std::bad_alloc": "a memory allocation failure",
                }
                if type_name in meanings:
                    label = (
                        "If the preceding steps raise "
                        + meanings[type_name]
                        + ", handle it here"
                    )
            add("Catch", label, line)
            walk(ch[-1], d + 1, when + label + " → ")
        elif k == "SWITCH_STMT" and len(ch) >= 2 and kind(ch[-1]) == "COMPOUND_STMT":
            add("Branch", "Choose a case using " + say(ch[-2]), line)
            division = re.fullmatch(r"([a-zA-Z_]\w*)\s*/\s*([1-9]\d{0,4})", raw(ch[-2]))
            if (
                division
                and len(ch) == 2
                and kind(ch[-2]) == "BINARY_OPERATOR"
                and ch[-2].type.spelling == "int"
                and fn.result_type.spelling == "int"
                and any(
                    kind(arg) == "PARM_DECL"
                    and arg.type.spelling == "int"
                    and arg.spelling == division[1]
                    for arg in children(fn)
                )
            ):
                rows[-1]["bucket"] = [words(division[1]), int(division[2])]
            label = ""
            for stmt in children(ch[-1]):
                if kind(stmt) in ("CASE_STMT", "DEFAULT_STMT"):
                    labels = []
                    label_line = stmt.extent.start.line
                    while kind(stmt) in ("CASE_STMT", "DEFAULT_STMT"):
                        parts = children(stmt)
                        if not parts:
                            break
                        labels.append(
                            "default" if kind(stmt) == "DEFAULT_STMT" else say(parts[0])
                        )
                        stmt = parts[-1]
                    label = (
                        "If no case matches"
                        if labels == ["default"]
                        else "Case " + " or ".join(labels)
                    )
                    rows.append(
                        dict(
                            line=label_line,
                            end=label_line,
                            tag="Case",
                            body=label,
                            depth=d + 1,
                            when=when,
                        )
                    )
                walk(stmt, d + 2, when + label + " → ")
        elif k == "CXX_FOR_RANGE_STMT" and len(ch) >= 3:
            desc = "For each " + words(ch[-3].spelling) + " in " + say(ch[-2])
            add("Loop", desc, line)
            walk(ch[-1], d + 1, when + desc + " → ")
        elif k == "FOR_STMT" and len(ch) == 4 and kind(ch[0]) == "DECL_STMT":
            desc = (
                "Start with "
                + re.sub(
                    r"^(?:int|long|short|unsigned|size_t|std::size_t|auto) (\w+)\s*=\s*",
                    r"\1 set to ",
                    raw(ch[0]).rstrip(";"),
                )
                + ". Repeat while "
                + say(ch[1])
                + ". After each iteration, "
                + say(ch[2])
            )
            add("Loop", desc, line)
            walk(ch[-1], d + 1, when + desc + " → ")
        elif k == "IF_STMT" and len(ch) >= 2:
            n = (
                2
                if len(ch) > 2
                and re.search(
                    rb"\belse\b",
                    data[ch[-2].extent.end.offset : ch[-1].extent.start.offset],
                )
                else 1
            )
            test = ch[-n - 1]
            q = say(test)
            if kind(test) == "UNEXPOSED_EXPR" and len(children(test)) == 1:
                ref = children(test)[0]
                decl = ref.referenced if kind(ref) == "DECL_REF_EXPR" else None
                if (
                    decl
                    and kind(decl) == "VAR_DECL"
                    and decl.type.spelling == "bool"
                    and str(decl.location.file) == str(test.location.file)
                ):
                    initial = [c for c in children(decl) if c.kind.is_expression()]
                    if initial and "=" in raw(decl) and len(raw(initial[-1])) < 100:
                        q = (
                            expand(q)
                            + " is true (initial test at line "
                            + str(decl.location.line)
                            + ": "
                            + expand(say(initial[-1]))
                            + ")"
                        )
            if (
                kind(test) == "CALL_EXPR"
                and test.type.spelling == "bool"
                and not q.endswith(" is empty")
            ):
                q = (
                    "the call to "
                    + words(test.spelling)
                    + " returns true ("
                    + ", ".join(say(a) for a in test.get_arguments())
                    + ")"
                )
            if len(ch) > n + 1:
                add(
                    "Review",
                    "This condition includes extra setup. Check the source.",
                    test.extent.end.line,
                )
            add("Check", "If " + q, test.extent.end.line)
            walk(ch[-n], d + 1, when + "If " + q + " → ")
            if n == 2:
                line = ch[-1].extent.start.line
                add("Else", "Otherwise", line)
                walk(ch[-1], d + 1, when + "If the previous test fails → ")
        elif (
            k
            in (
                "FOR_STMT",
                "CXX_FOR_RANGE_STMT",
                "WHILE_STMT",
                "DO_STMT",
                "SWITCH_STMT",
            )
            and ch
        ):
            test = raw(x).split("{")[0][:120]
            desc = (
                "Repeat while " + say(ch[0])
                if k == "WHILE_STMT"
                else (
                    "Run once, then repeat while " + say(ch[-1])
                    if k == "DO_STMT"
                    else (
                        "Choose a case using " + say(ch[0])
                        if k == "SWITCH_STMT"
                        else "Repeat using " + test
                    )
                )
            )
            add("Branch" if k == "SWITCH_STMT" else "Loop", desc, line)
            walk(ch[0] if k == "DO_STMT" else ch[-1], d + 1, when + desc + " → ")
        elif k == "RETURN_STMT":
            v = say(ch[0]) if ch else ""
            if (
                fn.result_type.spelling == "bool"
                and ch
                and kind(ch[0]) == "BINARY_OPERATOR"
            ):
                add("Return", "Return true if " + v + ", otherwise return false")
                return
            if fn.spelling == "main" and v == "0":
                v = "0 to signal successful completion"
            add("Return", "Leave this function" + (" and return " + v if v else ""))
        elif k == "DECL_STMT":
            for var in ch:
                if kind(var) != "VAR_DECL":
                    add("Review", raw(var))
                    continue
                vs = [v for v in children(var) if v.kind.is_expression()]
                val = say(vs[-1]) if vs and "=" in raw(var) else ""
                name = words(var.spelling)
                if val.startswith("try to write "):
                    add(
                        "Action",
                        val[0].upper()
                        + val[1:]
                        + ". Keep the number of items written in “"
                        + name
                        + "”",
                    )
                elif val.startswith(("open ", "close ", "call ")):
                    add(
                        "Action",
                        val[:1].upper() + val[1:] + ". Store the result in " + name,
                    )
                elif val:
                    add("Prepare", "Set " + name + " to " + val)
                elif var.type.spelling.startswith("std::map<") and raw(var).endswith(
                    var.spelling
                ):
                    add("Prepare", "Create an empty lookup table named " + name)
                elif var.type.spelling.startswith("std::vector<") and "{" in raw(var):
                    add(
                        "Prepare",
                        "Create the list "
                        + name
                        + " with "
                        + raw(var).split("{", 1)[1].rstrip("}"),
                    )
                else:
                    add("Prepare", "Declare " + name + " as " + var.type.spelling)
        elif k == "BREAK_STMT":
            add("Exit", "Leave the nearest loop or switch")
        elif k == "CONTINUE_STMT":
            add("Exit", "Skip to the next loop iteration")
        else:
            v = say(x)
            if v == raw(x):
                add("Review", "Inspect this expression in the source — " + v)
            else:
                verb = v.partition(" ")[0]
                if verb in {
                    "mark",
                    "set",
                    "add",
                    "subtract",
                    "call",
                    "print",
                    "write",
                    "increase",
                    "decrease",
                    "close",
                    "open",
                    "try",
                }:
                    v = v[:1].upper() + v[1:]
                add("Action", v)

    if kind(fn) == "CONSTRUCTOR":
        parts = children(fn)
        for field, init in zip(parts, parts[1:]):
            if kind(field) != "MEMBER_REF" or not init.kind.is_expression():
                continue
            args = (
                list(init.get_arguments())
                if kind(init) == "CALL_EXPR"
                and init.referenced
                and kind(init.referenced) == "CONSTRUCTOR"
                else [init]
            )
            detail = ", ".join(say(a) for a in args)
            member = words(field.spelling)
            message = (
                "Initialize this object’s "
                + member
                + (" using " + detail if detail else "")
            )
            if detail == "a move from " + member and any(
                words(p.spelling) == member and kind(p) == "PARM_DECL" for p in parts
            ):
                message = "Store the supplied " + member + " in this object"
            rows.append(
                dict(
                    line=field.location.line,
                    end=init.extent.end.line,
                    tag="Prepare",
                    body=message,
                    depth=0,
                    when="",
                )
            )
    walk(body)
    recognized_sequence(fn, body, rows)
    # Keep source identity separate from display names (x_y and xY look alike).
    statements = children(body)
    if len(rows) >= 3 and len(statements) >= 2 and kind(statements[-2]) == "IF_STMT":
        check, out = statements[-2:]
        match = re.fullmatch(
            r"if\s*\(\s*(\w+)\s*[<>]\s*(0|[1-9]\d{0,7})\s*\)\s*(?:\{\s*)?\1\s*=\s*\2\s*;?\s*\}?",
            raw(check),
        )
        if match and raw(out) == "return " + match[1]:
            refs = [
                n
                for node in (check, out)
                for n in node.walk_preorder()
                if kind(n) == "DECL_REF_EXPR"
            ]
            if (
                len(refs) == 3
                and refs[0].type.spelling == "int"
                and all(n.referenced == refs[0].referenced for n in refs)
            ):
                rows[-3]["operation"] = "limit"
    if (
        fn.result_type.spelling == "bool"
        and [r["tag"] for r in rows] == ["Prepare", "Check", "Return", "Return"]
        and re.fullmatch(
            r"\{ (?:const )?(?:std::)?size_t (\w+) = sizeof\((\w+)\); if \(\1 > nbytes_remain\) \{ return false; \} return read_raw\(&\2, \1\) == \1; \}",
            raw(body),
        )
    ):
        for row, message in zip(
            rows,
            [
                "Find how many bytes this value needs",
                "If there are fewer bytes left than needed",
                "Report failure without reading anything",
                "Read into the destination and report success only if every requested byte was read",
            ],
        ):
            row["body"] = message
        rows[-1]["operation"] = "read_exact"
    calls = []
    events = []
    field_refs = set()
    for cur in fn.walk_preorder():
        if (
            kind(cur) in ("MEMBER_REF_EXPR", "MEMBER_REF")
            and cur.referenced
            and kind(cur.referenced) == "FIELD_DECL"
        ):
            field_refs.add(cur.referenced.get_usr())
    for cur in body.walk_preorder():
        if kind(cur) != "CALL_EXPR":
            continue
        ref = cur.referenced
        if ref and ref.spelling:
            calls.append(
                dict(name=ref.spelling, line=cur.location.line, usr=ref.get_usr())
            )
        if cur.spelling == "connect":
            m = re.search(
                r"connect\s*\(\s*(\w+)\s*,\s*&[\w:]+::(\w+)\s*,\s*\w+\s*,\s*&[\w:]+::(\w+)\s*\)",
                raw(cur),
            )
            if m:
                events.append(
                    dict(sender=m[1], signal=m[2], handler=m[3], line=cur.location.line)
                )
    actions = [r for r in rows if r["tag"] == "Action"]
    summary = ""
    if any(
        r["body"].startswith("Open ") and "replacing any existing contents" in r["body"]
        for r in actions
    ):
        summary = "This function can replace the contents of an existing file. Opening it for writing can clear the old contents even if a later write fails."
    elif any(r["body"].startswith("Print ") for r in actions):
        summary = "This function can display messages. The steps below show which conditions lead to each message."
    if not summary:
        if kind(fn) == "CONSTRUCTOR":
            summary = (
                "Sets up a new "
                + fn.spelling
                + " object. This view shows what the constructor sets directly."
            )
        elif rows and rows[0]["tag"] == "Branch":
            summary = (
                "Selects a branch based on "
                + rows[0]["body"].removeprefix("Choose a case using ")
                + "."
            )
        elif actions:
            summary = (
                "Depending on the input, this function can "
                + " and ".join(
                    r["body"][:1].lower() + r["body"][1:] for r in actions[:2]
                )
                + "."
            )
        elif len(rows) == 1 and rows[0]["tag"] == "Return" and rows[0]["body"] != "Leave this function":
            value = rows[0]["body"].removeprefix("Leave this function and return ")
            if value.startswith("Return "):
                value = value.removeprefix("Return ").replace(", otherwise return false", ", otherwise false")
            summary = "Returns " + value + "."
    if fn.spelling == "main":
        named = list(
            dict.fromkeys(
                c["name"]
                for c in calls
                if c["usr"].startswith("c:@")
                and "@N@std" not in c["usr"]
                and c["name"].isidentifier()
                and c["name"] not in {"puts", "printf", "move", "operator"}
            )
        )
        if named:
            summary = (
                "The program starts here. Calls in this function include "
                + ", ".join(named[:5])
                + ". Select a step to see when it runs."
            )
    return dict(
        offsets=[fn.extent.start.offset, fn.extent.end.offset],
        summary=summary,
        resultType=fn.result_type.spelling,
        paramTypes=[x.type.spelling for x in children(fn) if kind(x) == "PARM_DECL"],
        role=explain_role(fn, rows),
        block=blocks.explain(fn),
        owner=fn.semantic_parent.get_usr() if fn.semantic_parent else "",
        fieldRefs=sorted(field_refs),
        name=fn.spelling,
        title=words(fn.spelling),
        signature=fn.displayname,
        usr=fn.get_usr(),
        line=fn.extent.start.line,
        end=fn.extent.end.line,
        rows=rows,
        params=[words(x.spelling) for x in children(fn) if kind(x) == "PARM_DECL"],
        calls=calls,
        events=events,
    )


def include_candidates(path, root):
    """Limit fallback search to conventional project include directories."""
    base = root
    if path.parent == root and root.name in ("src", "source", "lib", "tools", "app"):
        base = root.parent
    base = base.resolve()
    if base == Path(base.anchor) or base == Path.home():
        return
    for pattern in (
        "include",
        "*/include",
        "third_party/*/include",
        "vendor/*/include",
        "deps/*/include",
    ):
        for folder in sorted(base.glob(pattern)):
            if folder.is_dir() and folder.resolve().is_relative_to(base):
                yield folder.resolve()


def shown_issues(unit, path, root):
    """Errors to show. Text from other files never reaches the screen."""
    here = str(path)
    issues = []
    elsewhere = {}
    for e in unit.diagnostics:
        if e.severity < 3:
            continue
        f = e.location.file
        if f is None or f.name == here:
            issues.append(e.spelling if f is None else
                          f"{path.name}:{e.location.line}:{e.location.column}: {e.spelling}")
            continue
        try:
            inside = Path(f.name).resolve().is_relative_to(Path(root).resolve())
        except OSError:
            inside = False
        label = Path(f.name).name if inside else "a file outside the project"
        elsewhere[label] = elsewhere.get(label, 0) + 1
    for label, n in elsewhere.items():
        issues.append(f"{n} error{'s' if n > 1 else ''} in included file {label} (details not shown)")
    return issues


def parse_source(path, root, args):
    index = Index.create()
    inferred = []
    folders = None
    while True:
        unit = index.parse(str(path), args=args, unsaved_files=[(str(path), data)])
        if len(inferred) >= 12:
            break
        missing = [
            re.fullmatch(r"'([^']+)' file not found", d.spelling)
            for d in unit.diagnostics
            if d.severity >= 3
        ]
        names = [Path(match[1]) for match in missing if match]
        if not names:
            break
        if folders is None:
            folders = set(include_candidates(path, root))
        chosen = None
        for name in names:
            if name.is_absolute() or ".." in name.parts:
                continue
            matches = [
                f
                for f in folders
                if (f / name).is_file() and (f / name).resolve().is_relative_to(f)
            ]
            if len(matches) == 1:
                chosen = matches[0]
                break
        if chosen is None:
            break
        folders.remove(chosen)
        inferred.append(str(chosen))
        args.extend(["-I", str(chosen)])
    return unit, inferred


def analyze(path, root):
    global data
    data = sys.stdin.buffer.read() if "--input" in sys.argv[3:] else path.read_bytes()
    args = ["-x", "c++", "-std=c++20", "-ferror-limit=20"]
    flags, build, watched = build_settings(path, root)
    args.extend(flags)
    headers = list(
        Path("/usr/lib").glob("llvm-*/lib/clang/*/include/stddef.h")
    ) or list(Path("/usr/lib/gcc").glob("*linux*/*/include/stddef.h"))
    bundled = [] if host_headers() else bundled_headers()
    if bundled:
        args += bundled
    elif headers:
        args += ["-isystem", str(sorted(headers)[-1].parent)]
    qt = Path("/usr/include/x86_64-linux-gnu/qt6")
    for folder in (
        root,
        root / "include",
        root / "src",
        qt,
        qt / "QtCore",
        qt / "QtGui",
        qt / "QtWidgets",
        qt / "QtSql",
        qt / "QtNetwork",
        qt / "QtPrintSupport",
    ):
        if folder.is_dir():
            args += ["-I", str(folder)]
    unit, inferred = parse_source(path, root, args)

    classes = []

    def find(c):
        for x in c.get_children():
            if not x.location.file or x.location.file.name != str(path):
                continue
            if kind(x) in (
                "FUNCTION_DECL",
                "CXX_METHOD",
                "CONSTRUCTOR",
                "DESTRUCTOR",
                "FUNCTION_TEMPLATE",
                "CONVERSION_FUNCTION",
            ):
                result = describe(x)
                if result:
                    yield result
            elif kind(x) in (
                "NAMESPACE",
                "CLASS_DECL",
                "STRUCT_DECL",
                "CLASS_TEMPLATE",
                "LINKAGE_SPEC",
                "UNEXPOSED_DECL",
                "UNION_DECL",
            ):
                if (
                    kind(x) in ("CLASS_DECL", "STRUCT_DECL", "CLASS_TEMPLATE")
                    and x.is_definition()
                ):
                    classes.append(describe_class(x))
                yield from find(x)

    issues = shown_issues(unit, path, root)
    deps = {
        str(Path(i.include.name).resolve())
        for i in unit.get_includes()
        if i.include and not is_system(i.include.name)
    }
    deps.update(watched)
    code = data.decode("utf8", "replace").splitlines()
    functions = list(find(unit.cursor))
    annotate(functions, classes, code)
    return dict(
        inferredIncludes=inferred,
        build=build,
        code=code,
        functions=functions,
        classes=classes,
        issues=issues,
        hash=hashlib.sha256(data).hexdigest(),
        deps=sorted(deps),
    )


if __name__ == "__main__":
    limit_memory()
    print(json.dumps(analyze(*map(Path, sys.argv[1:3]))))
