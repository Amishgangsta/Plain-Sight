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
"""Offline purpose summaries with explicit evidence sources."""

import re


def expand(text):
    terms = {
        "val": "value",
        "dst": "destination",
        "kv": "key and value pairs",
        "tts": "text to speech",
        "llm": "language model",
        "lm": "language model",
        "ctx": "working context",
        "init": "initialization",
        "seq": "sequence",
        "ids": "identifiers",
        "ext": "external",
        "ref": "reference",
        "refs": "references",
        "sec": "seconds",
        "dbg": "debug",
        "rms": "root mean square",
        "wav": "WAV",
        "fp16": "16-bit floating point",
    }
    return re.sub(r"\b[a-zA-Z0-9]+\b", lambda m: terms.get(m[0].lower(), m[0]), text)


def note(lines, start):
    pieces = []
    for i in range(start - 2, max(-1, start - 22), -1):
        line = lines[i].strip()
        if not line.startswith("//") or line.startswith("// ==="):
            break
        pieces.insert(0, line.lstrip("/! ").strip())
    if not pieces:
        return None
    sentence = re.split(r"(?<=[.!?])\s+", " ".join(pieces))[0]
    if len(sentence) < 10 or len(sentence) > 260 or "copyright" in sentence.lower():
        return None
    return dict(text=sentence, line=start - len(pieces))


def value_type(t):
    integer = re.fullmatch(r"(u?)int(8|16|32|64)_t", t)
    if integer:
        return (
            ("an unsigned " if integer[1] else "a signed ")
            + integer[2]
            + "-bit integer"
        )
    return {
        "bool": "a true or false value",
        "float": "a 32-bit decimal number",
        "double": "a 64-bit decimal number",
        "const char *": "text",
    }.get(t, "a value")


def guard_text(test):
    bounds = re.fullmatch(r"(\w+)\s*>=\s*0\s*&&\s*\1\s*<\s*(.+)", test)
    if bounds:
        msg = (
            "the selected entry exists"
            if "get_n_kv(" in bounds[2]
            else bounds[1].replace("_", " ") + " is within the allowed range"
        )
    elif re.fullmatch(r"[^;&|]+\.get_ne\(\)\s*==\s*1", test):
        msg = "the entry contains exactly one element"
    elif re.fullmatch(r"\w+->kv\[\w+\]\.get_type\(\)\s*==\s*GGUF_TYPE_STRING", test):
        msg = "the selected entry holds text"
    elif re.fullmatch(r"\w+->kv\[\w+\]\.get_type\(\)\s*!=\s*GGUF_TYPE_STRING", test):
        msg = "the selected entry does not hold text"
    elif re.fullmatch(r"\w+->kv\[\w+\]\.is_array", test):
        msg = "the selected entry is an array"
    elif re.fullmatch(r"!\w+\.empty\(\)", test):
        msg = test[1:-8].replace("_", " ") + " is not empty"
    else:
        return "Safety check. If the condition shown in the source fails, the program stops."
    return "Check that " + msg + ". If this fails, the program stops."


def switch_ranges(rows):
    """For simple signed integer division, zero includes small negative inputs."""
    if not rows or "bucket" not in rows[0] or len(rows) > 17 or len(rows) % 2 == 0:
        return None
    name, divisor = rows[0]["bucket"]
    default = None
    ranges = []
    for case, out in zip(rows[1::2], rows[2::2]):
        if case["tag"] != "Case" or out["tag"] != "Return":
            return None
        value = out["body"].removeprefix("Leave this function and return ")
        if not re.fullmatch(r"0|[1-9]\d{0,7}", value):
            return None
        if case["body"] == "If no case matches":
            default = value
            continue
        if not re.fullmatch(r"Case \d{1,7}(?: or \d{1,7})*", case["body"]):
            return None
        labels = case["body"][5:].split(" or ")
        if any(len(label) > 1 and label.startswith("0") for label in labels):
            return None
        nums = sorted(map(int, labels))
        if (
            nums[-1] - nums[0] + 1 != len(nums)
            or nums[-1] * divisor + divisor - 1 > 2147483647
        ):
            return None
        low = nums[0] * divisor if nums[0] else 1 - divisor
        high = (nums[-1] + 1) * divisor - 1
        ranges.append(f"{value} for {low} through {high}")
    if default is not None and ranges:
        return (
            "Groups the "
            + name
            + " into ranges. It returns "
            + ", ".join(ranges)
            + ", and "
            + default
            + " for all other values."
        )


def final_limit(f):
    rows = f["rows"]
    if (
        len(rows) < 3
        or rows[-3].get("operation") != "limit"
        or f.get("resultType") != "int"
        or any(r["tag"] != "Prepare" for r in rows[:-3])
    ):
        return None
    check, assign, out = rows[-3:]
    if [r["tag"] for r in rows[-3:]] != ["Check", "Action", "Return"] or [
        r["depth"] for r in rows[-3:]
    ] != [0, 1, 0]:
        return None
    test = re.fullmatch(r"If ([a-z ]+) is (less|greater) than (\d{1,8})", check["body"])
    if (
        test
        and assign["body"] == f"Set {test[1]} to {test[3]}"
        and out["body"] == "Leave this function and return " + test[1]
    ):
        limit = "minimum" if test[2] == "less" else "maximum"
        return dict(
            line=check["line"],
            text=f"The {limit} result is {test[3]}. Any calculated value {test[2]} than that becomes {test[3]}.",
        )


def data_operations(f):
    """Explain visible data flow. Never assume a write succeeded or a helper is safe."""
    rows = f["rows"]
    steps = [r["body"] for r in rows]
    calls = {c["name"] for c in f.get("calls", [])}
    if not steps:
        return
    last = steps[-1]
    if (
        "read_raw" in calls
        and f["resultType"] == "bool"
        and last.startswith("Return true if call read raw with ")
        and " equals " in last
    ):
        request, actual = (
            last.removeprefix("Return true if call read raw with ")
            .removesuffix(", otherwise return false")
            .split(" equals ", 1)
        )
        if (
            request.endswith(", " + actual)
            and len(steps) == 3
            and steps[1] == "Leave this function and return false"
            and steps[0] == f"If {actual} is greater than this object’s nbytes remain"
        ):
            return "Tries to read the requested number of bytes. It returns false if too few bytes remain or the read is short."
    if "write" in calls:
        if len(steps) == 2 and steps[1].startswith("Call write with "):
            arg = steps[1].removeprefix("Call write with ")
            if re.fullmatch(
                r"Set " + re.escape(arg) + r" to 1 if [a-z0-9 ]+, otherwise 0", steps[0]
            ):
                return "Writes 1 for true and 0 for false."
            if (
                steps[0].startswith("Start with ")
                and "is less than sizeof(" in steps[0]
                and "reinterpret_cast<const int8_t *>" in arg
            ):
                return "Passes individual bytes of the value to the writer in memory order."
        if len(steps) == 1 and re.fullmatch(r"Call write with int32_t\(\w+\)", last):
            return "Converts the value to a signed 32-bit integer and passes it to the writer."
        if len(steps) == 1 and re.fullmatch(
            r"Call write with std::string\(\w+\)", last
        ):
            return "Converts the input to a text string and passes it to the writer."
        if (
            len(steps) == 4
            and steps[0].startswith("Call length on ")
            and steps[1].startswith("Call write with ")
            and "call length on" in steps[2]
            and last.startswith("Call write with item at index")
        ):
            return "Writes the text length before writing the individual characters."
        if (
            len(steps) == 3
            and steps[0].startswith(
                "Repeat while the remainder after dividing this object’s written bytes by "
            )
            and steps[0].endswith(" does not equal 0")
            and steps[1] == "Set zero to 0"
            and last == "Call write with zero"
        ):
            return "Adds zero bytes until the number of bytes written is a multiple of the requested alignment."
    if (
        len(steps) == 3
        and steps[0].startswith("Declare ")
        and steps[0].endswith(" as std::vector<int8_t>")
        and "gguf_write_to_buf" in calls
        and steps[1].endswith(", true")
    ):
        buf = steps[0][8:].split(" as ")[0]
        if last == "Leave this function and return the number of items in " + buf:
            return "Builds the file metadata in a temporary buffer and returns its size in bytes."
        if "memcpy" in calls and last.endswith(
            f", call data on {buf}, the number of items in {buf}"
        ):
            return "Builds the file metadata in a temporary buffer and copies those bytes to the supplied destination."
    if (
        "gguf_init_from_reader" in calls
        and last.startswith("Leave this function and return call gguf init from reader")
        and steps[1:2] == ["Leave this function and return nullptr"]
    ):
        rejection = {
            "If data equals nullptr or size equals 0": "a memory buffer. Missing data or a zero size",
            "If callback equals nullptr": "a caller-supplied reading function. A missing function",
            "If file is a null pointer": "an open file. A missing file handle",
        }.get(steps[0])
        if rejection:
            return (
                "Tries to load a GGUF file from "
                + rejection
                + " causes it to return a null pointer."
            )
    if (
        {"ggml_fopen", "fclose", "gguf_init_from_file_ptr"} <= calls
        and steps[-2].startswith("Close ")
        and last == "Leave this function and return result"
    ):
        return "Opens a GGUF file for reading, tries to load its contents and closes the file before returning the result."
    if "gguf_find_tensor" in calls:
        if (
            "Stop the program with the message “duplicate tensor name”" in steps
            and last.startswith("Add ")
            and " to the end of " in last
            and "push_back" in calls
        ):
            return "Adds a tensor to the list. A duplicate name stops the program before the new entry is added."
        if "Stop the program with the message “tensor not found”" in steps:
            if last.startswith("Set the selected tensor’s data to "):
                return "Changes where the named tensor points for its data. A missing tensor stops the program."
            if "Set tensor’s type to type" in steps and "offset" in last:
                return "Changes the named tensor’s type and recalculates later offsets. A missing tensor stops the program."
    if (
        "gguf_type_size" in calls
        and last.startswith("Leave this function and return ")
        and " divided by type size" in last
        and any("data string" in step and "number of items" in step for step in steps)
    ):
        return "Counts entries. It counts strings directly and divides the byte count by the size of one value for other types."


def purpose(f, lines):
    rows = f["rows"]
    name = expand(f["title"])
    start = f["line"]

    def result(text, source="Source pattern", line=start):
        return dict(text=text, basis=source, line=line)

    code = " ".join(lines[start - 1 : f.get("end", start)])
    params = f.get("paramTypes", [])
    if rows and rows[0].get("operation") == "result_rule":
        return result(rows[0]["explanation"], line=rows[0]["line"])
    early = next((r for r in rows[:2] if r.get("operation") == "early_search"), None)
    if early:
        subject = early["subject"].replace("its ", "the item’s ")
        return result(
            f"Finds the {early['order']} position where {subject} equals {early['target']}. Positions start at zero. It returns -1 if nothing matches.",
            line=early["line"],
        )
    search = next((r for r in rows[:3] if r.get("operation") == "search_name"), None)
    if search:
        item = search["item"]
        target = "text" if item == "entry" else "name"
        return result(
            f"Finds the first {item} with the requested {target}. It returns its position, starting at zero, or -1 if no {target} matches.",
            line=search["line"],
        )
    if rows and rows[0].get("operation") == "callback_check":
        intro = "Checks whether to cancel. " if "cancel" in f["name"].lower() else ""
        text = "Without the settings or callback it returns false. If the flag is set, it returns true. "
        if rows[0]["saves"]:
            text += "Otherwise it asks the callback and remembers a yes so later checks can return true without asking again."
        else:
            text += "Otherwise it returns the callback’s answer without setting the flag itself."
        return result(intro + text, line=rows[0]["line"])
    if f.get("block"):
        return result(f["block"]["text"], line=f["block"]["line"])
    if (
        rows
        and rows[-1]["tag"] == "Return"
        and all(r["tag"] == "Guard" for r in rows[:-1])
    ):
        value = rows[-1]["body"].removeprefix("Leave this function and return ")
        if value in {
            "the selected entry’s value type",
            "the selected entry’s name",
            "the address of the selected entry’s data",
            "the selected tensor’s dimension sizes",
            "the selected tensor’s size in bytes",
            "the selected tensor’s type",
            "the selected entry’s text",
            "the selected tensor’s offset",
            "the selected tensor’s name",
            "the selected tensor’s data",
            "the text at the requested index in the selected entry",
        }:
            return result("Returns " + value + ".", line=rows[-1]["line"])
    if rows and rows[-1].get("operation") == "read_exact":
        return result(
            "Tries to read one value into the destination. It reports success only if it reads the full number of bytes needed for that value."
        )
    if (
        rows
        and rows[-1]["tag"] == "Return"
        and "the selected entry’s value as " in rows[-1]["body"]
        and all(r["tag"] == "Guard" for r in rows[:-1])
    ):
        return result(
            "Returns the selected entry’s value as "
            + value_type(f["resultType"])
            + ".",
            line=rows[-1]["line"],
        )
    if (
        params
        and len(rows) >= 2
        and re.search(
            r"\b\w*remove_key\(\s*(\w+),\s*(\w+)\s*\);\s*\1->\w+\.emplace_back\(\s*\2,\s*\w+\s*\);\s*\}\s*$",
            code,
        )
        and all(r["depth"] == 0 and r["tag"] == "Action" for r in rows)
        and any(c["name"] == "emplace_back" for c in f.get("calls", []))
    ):
        return result(
            "Stores "
            + value_type(params[-1])
            + " under a name. It removes the old entry before adding the new one, so updating a setting moves it to the end of the list.",
            line=rows[-2]["line"],
        )
    ranges = switch_ranges(rows)
    if ranges:
        return result(ranges, line=rows[0]["line"])
    fields = [
        s
        for s in f["role"]
        if "this object’s " in s["text"]
        and "target" not in s
        and len(s["text"]) < 150
        and "unresolved expression" not in s["text"]
    ]
    if fields:
        if fields[0]["text"].startswith("Reports "):
            return result(fields[0]["text"], line=fields[0]["line"])
        actions = " ".join(r["text"] for r in fields[:2])
        if (
            len(rows) >= 3
            and rows[0]["tag"] == "Check"
            and rows[1]["depth"] == 1
            and rows[2]["depth"] == 0
            and rows[2]["line"] == fields[0]["line"]
        ):
            if rows[1]["tag"] == "Exit" and " and raise " in rows[1]["body"]:
                actions += (
                    " "
                    + rows[0]["body"]
                    + ", it raises an error before making these changes."
                )
            elif rows[1]["body"] == "Leave this function and return false":
                actions += (
                    " "
                    + rows[0]["body"]
                    + ", it returns false before making these changes."
                )
        return result(actions, line=fields[0]["line"])
    annotation = note(lines, start)
    if annotation:
        text = annotation["text"]
        glossary = {
            "full llm forward": "one complete pass through the language model",
            "constant inputs that stay identical": "inputs that stay the same",
            "pre-compute": "prepare in advance",
            "long-form tts": "speech generation for long passages",
            "tts entry": "entry point for text to speech",
            "chunking": "splitting into smaller parts",
            "post-processing": "finishing the output",
            "batched llm forward": "running a language model on several inputs together",
            "llm forward": "running a language model on its input",
            "single-shot synthesis": "generation in one pass",
            "raw reference waveform": "original reference recording",
            "rvq codes": "compressed audio codes",
            "static graph": "reusable calculation plan",
            "lm graph": "language model calculation plan",
            "constant inputs": "inputs that stay the same",
        }
        for phrase, meaning in glossary.items():
            text = re.sub(r"\b" + re.escape(phrase) + r"\b", meaning, text, flags=re.I)
        text = expand(text)
        return result(
            text[:1].upper() + text[1:],
            "Source comment · expanded terms",
            annotation["line"],
        )
    if rows and rows[0]["tag"] == "Branch":
        return result(f["summary"], line=rows[0]["line"])
    if any("erase the previous contents" in s["text"] for s in f["role"]):
        writes = [s for s in rows if s["body"].startswith("Try to write ")]
        if writes:
            return result(
                "Opens a file for writing and attempts to save data. Opening an existing file this way can erase its contents even if the write later fails.",
                line=writes[0]["line"],
            )
    if f["name"] == "main":
        return result(f["summary"] or "This is where the program starts.")
    if (
        len(rows) == 2
        and rows[0]["tag"] == "Guard"
        and rows[1]["body"]
        == "Leave this function and return gguf type array if the selected entry is an array, otherwise the selected entry’s value type"
    ):
        return result(
            "Reports whether the entry is an array and otherwise returns the type of its value.",
            line=rows[1]["line"],
        )
    if len(rows) == 1 and rows[0]["tag"] == "Return":
        return result(
            f["summary"] if f["summary"].startswith("Returns ") else rows[0]["body"],
            line=rows[0]["line"],
        )
    if f["role"] and f["role"][0]["text"].startswith("Sets up"):
        return result(f["role"][0]["text"])
    # Names are clues. Never present them as proven intent.
    operation = data_operations(f)
    if operation:
        return result(operation, line=rows[0]["line"])
    if name.endswith("should cancel"):
        activity = name.removesuffix("should cancel").strip() or "the operation"
        return result(
            "Checks whether " + activity + " should stop.", "Inferred from name"
        )
    parts = name.split()
    verbs = {
        "load": "load",
        "free": "release resources for",
        "save": "save",
        "read": "read",
        "write": "write",
        "create": "create",
        "delete": "delete",
        "remove": "remove",
        "check": "check",
        "validate": "validate",
        "decode": "decode",
        "encode": "encode",
        "synthesize": "generate",
        "generate": "generate",
        "build": "build",
        "parse": "interpret",
        "update": "update",
        "convert": "convert",
        "reset": "reset",
        "cancel": "cancel",
        "open": "open",
        "close": "close",
        "initialize": "prepare",
    }
    for i, word in enumerate(parts):
        if word in verbs and len(parts) > 1:
            obj = " ".join(parts[i + 1 :] + parts[:i])
            if obj.startswith("pipeline "):
                obj = "the " + obj[9:] + " pipeline"
            if word == "synthesize" and "text to speech" in obj:
                obj = "speech from text"
            return result(
                "The name suggests this helps " + verbs[word] + " " + obj + ".",
                "Inferred from name",
            )
    if (
        f["summary"]
        and len(f["summary"]) < 190
        and not re.search(
            r"unresolved expression|abort|ASSERT|->|[{};]|can call ", f["summary"]
        )
    ):
        return result(f["summary"])
    return result(
        "The source does not establish a clear purpose. Inspect the steps and where this function is called.",
        "Unknown",
    )


def annotate(functions, classes, lines):
    for f in functions:
        f["purpose"] = purpose(f, lines)
        limit = None if f.get("block") else final_limit(f)
        if limit:
            f["role"].insert(0, limit)
            if f["purpose"]["basis"].startswith("Source comment"):
                f["purpose"]["text"] += " " + limit["text"]
                f["purpose"]["basis"] = "Source comment and pattern"
            else:
                f["purpose"] = dict(**limit, basis="Source pattern")
        f["summary"] = f["purpose"]["text"]
    for c in classes:
        comment = note(lines, c["line"])
        fields = [expand(field["title"]) for field in c["fields"]]
        methods = [
            f["title"]
            for f in functions
            if f["owner"] and f["owner"] == c["usr"] and f["name"] != c["name"]
        ]
        if comment:
            c["purpose"] = dict(
                text=comment["text"], line=comment["line"], basis="Source comment"
            )
            continue
        sentences = []
        if fields:
            sentences.append(
                "Keeps "
                + ", ".join(fields[:4])
                + (" and other data" if len(fields) > 4 else "")
                + " together in one object."
            )
        if methods:
            sentences.append("Its methods include " + ", ".join(methods[:4]) + ".")
        c["purpose"] = dict(
            text=" ".join(sentences) or "No fields or method bodies identified here.",
            line=c["line"],
            basis="Source structure",
        )
