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
"""TOML: settings, not a program. One section for what stands before the first table, one for each table and one for each
entry of a list of tables. The text is read here, not by a tree parser: that way every value and every break of the
rules of TOML (a name set twice, a table opened again) is known for certain."""
import datetime, re
from bisect import bisect_right
from contextlib import nullcontext
from analyze_code import Steps
from phrases import P, code, listed, q

MOST = 500  # sections at most; in larger files neighbors share one
DEEPEST = 100  # lists and groups inside each other; beyond that the file is reported as nested too deeply
BARE = re.compile(r"[A-Za-z0-9_-]+")
SPACE = re.compile(r"[ \t]*")
BLANK = re.compile(r"(?:[ \t\n]+|#[^\n]*)*")  # what may stand between the entries of a list
CONTROL = re.compile(r"[\x00-\x08\x0a-\x1f\x7f]")
WORD = re.compile(r"[^ \t\n,\[\]{}#=\"']+")
CLOCK = r"([0-9]{2}):([0-9]{2})(?::([0-9]{2})(\.[0-9]+)?)?"
DATE = re.compile(r"([0-9]{4})-([0-9]{2})-([0-9]{2})(?:[Tt ]%s([Zz]|[+-][0-9]{2}:[0-9]{2})?)?(?![^ \t\n,\]}#])" % CLOCK)
TIME = re.compile(CLOCK + r"(?![^ \t\n,\]}#])")
DIGITS = r"(?:0|[1-9](?:_?[0-9])*)"
INTEGER = re.compile(r"[+-]?" + DIGITS)
FLOAT = re.compile(r"[+-]?%s(?:\.[0-9](?:_?[0-9])*)?(?:[eE][+-]?[0-9](?:_?[0-9])*)?" % DIGITS)
BASED = re.compile(r"0x[0-9A-Fa-f](?:_?[0-9A-Fa-f])*|0o[0-7](?:_?[0-7])*|0b[01](?:_?[01])*")
ESCAPES = {"b": "\b", "t": "\t", "n": "\n", "f": "\f", "r": "\r", "e": "\x1b", '"': '"', "\\": "\\"}
# A line that starts something new: where reading goes on after a list or group that was never closed.
FRESH = re.compile(r"^[ \t]*(?:\[\[?[ \t]*[\w.\"' -]+\]\]?[ \t]*(?:#.*)?$|[\w.\"'-]+[ \t]*=)", re.M)
TOKENS = re.compile(r"\"\"\"(?:\\.|[^\\])*?\"\"\"|'''.*?'''|\"(?:\\.|[^\"\\\n])*\"|'[^'\n]*'|#[^\n]*|[\[\]{}]|\"\"\"|'''", re.S)


class Bad(Exception):
    """Not TOML. `rest`: a text over several lines never ends, so nothing behind it can be read."""

    def __init__(self, at, rest=False):
        super().__init__(at)
        self.at, self.rest = at, rest


class Value:
    """kind: text, integer, float, special, boolean, date, list or group. `data` is what it means."""

    def __init__(self, kind, data, raw, line=0, end=0):
        self.kind, self.data, self.raw, self.line, self.end = kind, data, raw, line, end


class Table:
    def __init__(self, how):
        self.how, self.keys = how, {}  # how it came to be: header, dotted or above (only named on the way to another)


class Tables(list):
    """A list of tables, written [[name]]."""


class Scanner:
    def __init__(self, text):
        self.text, self.i = text, 0
        self.breaks = [m.start() for m in re.finditer("\n", text)]

    def line(self, at):
        return bisect_right(self.breaks, at - 1) + 1

    def skip(self, pattern=SPACE):
        m = pattern.match(self.text, self.i)
        self.i = m.end()
        return m[0]

    def take(self, sign):
        if self.text.startswith(sign, self.i):
            self.i += len(sign)
            return True
        return False

    def need(self, sign):
        if not self.take(sign):
            raise Bad(self.i)

    def end_of_line(self):
        self.skip()
        if self.i < len(self.text) and self.text[self.i] == "#":
            stop = self.text.find("\n", self.i)
            stop = len(self.text) if stop < 0 else stop
            if CONTROL.search(self.text, self.i, stop):
                raise Bad(self.i)
            self.i = stop
        if self.i < len(self.text):
            self.need("\n")

    def key(self):
        """The parts of a.b."c d"."""
        parts = []
        while True:
            self.skip()
            if self.text.startswith(('"', "'"), self.i):
                if self.text.startswith(('"""', "'''"), self.i):
                    raise Bad(self.i)
                parts.append(self.string().data)
            else:
                m = BARE.match(self.text, self.i)
                if not m:
                    raise Bad(self.i)
                parts.append(m[0])
                self.i = m.end()
            self.skip()
            if not self.take("."):
                return parts

    def string(self):
        text, start = self.text, self.i
        mark = text[start]
        long = text.startswith(mark * 3, start)
        self.i += 3 if long else 1
        if long:
            self.take("\n")
            body = self.i
            for m in re.compile(r"\\.|\"{3,}" if mark == '"' else r"'{3,}", re.S).finditer(text, body):
                if m[0][0] == mark:
                    if len(m[0]) > 5:
                        raise Bad(m.start(), True)
                    stop, self.i = m.end() - 3, m.end()
                    break
            else:
                raise Bad(start, True)
        else:
            body = self.i
            found = re.compile(r'(?:\\.|[^"\\\n])*"' if mark == '"' else r"[^'\n]*'").match(text, body)
            if not found:
                raise Bad(start)
            self.i = found.end()
            stop = self.i - 1
        data = text[body:stop]
        if CONTROL.search(data.replace("\n", "") if long else data):
            raise Bad(start)
        if mark == '"' and "\\" in data:
            data = self.escaped(data, long, start)
        return Value("text", data, text[start : self.i])

    def escaped(self, data, long, at):
        def one(m):
            if m[1]:  # a backslash at the end of a line joins it to the next text
                if not long:
                    raise Bad(at)
                return ""
            sign = m[2]
            if sign[0] in "xuU" and len(sign) > 1:
                number = int(sign[1:], 16)
                if number > 0x10FFFF or 0xD800 <= number < 0xE000:
                    raise Bad(at)
                return chr(number)
            if sign not in ESCAPES:
                raise Bad(at)
            return ESCAPES[sign]

        return re.sub(r"\\(?:([ \t]*\n[ \t\n]*)|(x[0-9A-Fa-f]{2}|u[0-9A-Fa-f]{4}|U[0-9A-Fa-f]{8}|.))", one, data, flags=re.S)

    def value(self, depth=0):
        if depth > DEEPEST:
            raise RecursionError
        start, first = self.i, self.text[self.i : self.i + 1]
        if first in ('"', "'"):
            v = self.string()
        elif first == "[":
            v = self.array(depth)
        elif first == "{":
            v = self.group(depth)
        else:
            v = self.plain()
        v.line, v.end = self.line(start), self.line(self.i - 1)
        return v

    def array(self, depth):
        start, found = self.i, []
        self.i += 1
        while True:
            self.skip(BLANK)
            if self.take("]"):
                return Value("list", found, self.text[start : self.i])
            found.append(self.value(depth + 1))
            self.skip(BLANK)
            if not self.take(","):
                self.need("]")
                return Value("list", found, self.text[start : self.i])

    def group(self, depth):
        """{ a = 1, b.c = 2 }; newer TOML lets it run over several lines and end with a comma."""
        start, found, table, made = self.i, [], Table("header"), set()
        self.i += 1
        while True:
            self.skip(BLANK)
            if self.take("}"):
                break
            at = self.i
            key = self.key()
            self.need("=")
            self.skip()
            value = self.value(depth + 1)
            if put(table, key, made):
                raise Bad(at)
            found.append((key, value, self.line(at)))
            self.skip(BLANK)
            if not self.take(","):
                self.need("}")
                break
        return Value("group", found, self.text[start : self.i])

    def plain(self):
        start = self.i
        m = DATE.match(self.text, start) or TIME.match(self.text, start)
        if m:
            self.i = m.end()
            return Value("date", date(m, start), m[0])
        m = WORD.match(self.text, start)
        if not m:
            raise Bad(start)
        word, self.i = m[0], m.end()
        if word in ("true", "false"):
            return Value("boolean", word == "true", word)
        if word.lstrip("+-") in ("inf", "nan") and len(word) - len(word.lstrip("+-")) < 2:
            return Value("special", word, word)
        if INTEGER.fullmatch(word):
            return Value("integer", word.replace("_", "").lstrip("+"), word)
        if BASED.fullmatch(word):
            number = int(word.replace("_", ""), 0)
            return Value("integer", str(number) if number.bit_length() < 10_000 else word, word)
        if FLOAT.fullmatch(word):
            return Value("float", word.replace("_", "").lstrip("+"), word)
        raise Bad(start)


def date(m, at):
    """(date, time, zone) of what DATE or TIME found; a date or time that cannot be is not TOML."""
    g = m.groups()
    day, clock = (g[:3], g[3:7]) if len(g) == 8 else (None, g)
    zone = g[7] if day else None
    try:
        if day:
            datetime.date(*map(int, day))
        if clock[0] is not None:
            datetime.time(int(clock[0]), int(clock[1]), 0 if clock[2] == "60" else int(clock[2] or 0))  # 60: a leap second
        if zone and len(zone) > 1:
            datetime.time(int(zone[1:3]), int(zone[4:]))
    except ValueError:
        raise Bad(at) from None
    time = None if clock[0] is None else f"{clock[0]}:{clock[1]}" + (f":{clock[2]}{clock[3] or ''}" if clock[2] else "")
    return "-".join(day) if day else None, time, zone


def put(table, key, here):
    """Set a.b.c in a table. Gives back what is wrong: "twice" or "value". `here` are the tables made by dotted names
    under the present header: only those may be added to."""
    for part in key[:-1]:
        if part not in table.keys:
            table.keys[part] = Table("dotted")
            here.add(table.keys[part])
        inner = table.keys[part]
        if not isinstance(inner, Table):
            return "value"
        elif inner not in here:
            return "table"
        table = inner
    if key[-1] in table.keys:
        return "twice"
    table.keys[key[-1]] = None
    return None


# ---- Names and values in words ----
def name(part):
    return part if BARE.fullmatch(part) else q(shown(part))


def dotted(key):
    return ".".join(map(name, key))


def shown(text):
    """Signs that cannot be seen, written as TOML writes them."""
    return re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", lambda m: f"\\u{ord(m[0]):04X}", text)


def text_words(data):
    lines = data.rstrip("\n").split("\n")
    if len(lines) > 1 and len(data) > 70:
        return P("a text of {0} lines that begins {1}", len(lines), q(shown(next((l.strip() for l in lines if l.strip()), ""))))
    words = q(shown(data))
    # \n written in a text and a real line break would look the same.
    return P("{0} (the backslashes are ordinary characters)", words) if re.search(r"\\[ntruxeU]", data) else words


def words(v):
    """A value that holds no others."""
    if v.kind == "text":
        return text_words(v.data)
    if v.kind == "integer":
        based = v.raw[:2] in ("0x", "0o", "0b") and v.data != v.raw
        return P("{0} (written {1})", v.data, v.raw) if based else v.data
    if v.kind == "float":
        return v.data
    if v.kind == "boolean":
        return P("on (true)") if v.data else P("off (false)")
    if v.kind == "special":
        if v.data.endswith("nan"):
            return P("not a number (nan)")
        return P("minus infinity") if v.data[0] == "-" else P("infinity")
    if v.kind == "date":
        day, time, zone = v.data
        if not day:
            return P("the time {0}", time)
        if not time:
            return P("the date {0}", day)
        both = P("the date {0} at {1}", day, time)
        if not zone:
            return both
        return P("{0} in universal time (UTC)", both) if zone in "Zz" else P("{0} in the time zone {1}", both, "UTC" + zone)
    if v.kind == "list":
        return P("an empty list") if not v.data else P("a list of one entry") if len(v.data) == 1 else P("a list of {0} entries", len(v.data))
    return P("an empty group") if not v.data else P("a group of settings")


# ---- What other programs require of a version ----
def version(text, style):
    """The words for a version requirement of Cargo, Poetry or Python; None if it is not one we know."""
    either = re.split(r"\|\|?", text) if style == "poetry" else [text]
    found = []
    for choice in either:
        parts = []
        for p in choice.split(","):
            m = re.fullmatch(r"\s*(\^|~=|~|>=|<=|===|==|!=|=|>|<)?\s*(\*|[0-9][0-9A-Za-z.+-]*(?:\.\*)?)\s*", p)
            if not m:
                return None
            op, number = m.groups()
            if number.endswith("*"):
                if op == "!=" and number != "*":
                    parts.append(P("no version that begins with {0}", number[:-2]))
                    continue
                if op not in (None, "=", "=="):
                    return None
                parts.append(P("any version") if number == "*" else P("any version that begins with {0}", number[:-2]))
                continue
            size = number.split("-")[0].count(".") + 1
            if op == "^" or op is None and style == "cargo" or op == "~=" and size == 2:
                parts.append(P("{0} or a newer one that fits together with it", number))
            elif op == "=" and style == "cargo" and size < 3 or op == "~" and size == 1:
                parts.append(P("any version that begins with {0}", number))
            elif op in ("~", "~="):
                parts.append(P("{0} or a newer fix of it", number))
            elif op in (None, "=", "==", "==="):
                parts.append(P("exactly version {0}", number))
            else:
                parts.append(P({">=": "at least {0}", "<=": "at most {0}", "<": "below {0}", ">": "newer than {0}", "!=": "not version {0}"}[op], number))
        found.append(listed(parts))
    result = found[0]
    for other in found[1:]:
        result = P("{0}; or else {1}", result, other)
    return result


def requirement(text):
    """One package as Python writes it: requests[socks]>=2.0,<3; python_version < "3.9"."""
    m = re.fullmatch(r"\s*([A-Za-z0-9][\w.-]*)\s*(?:\[([^\]]*)\])?\s*(?:@\s*(\S+)|\(([^;()]*)\)|([^;@()\[\]]*?))\s*(?:;\s*(\S.*?)\s*)?", text)
    if not m:
        return None
    package, extras, address, bracketed, spec, marker = m.groups()
    spec = (bracketed or spec or "").strip()
    if address:
        result = P("The package {0}, taken from {1}", package, address)
    else:
        wanted = version(spec, "python") if spec else P("any version")
        if wanted is None:
            return None
        result = P("The package {0}: {1}", package, wanted)
    if extras and extras.strip():
        result = P("{0}, with its extras {1}", result, listed([e.strip() for e in extras.split(",") if e.strip()]))
    return P("{0}, only where this holds: {1}", result, code(marker)) if marker else result


# ---- Cargo (Rust) and pyproject (Python) ----
DEPENDENCIES = {"dependencies": "The program needs the package {0}: {1}", "dev-dependencies": "For testing and development only, the package {0}: {1}",
                "build-dependencies": "For building only, the package {0}: {1}"}
SHARED = "Packages of the workspace can share the package {0}: {1}"
PACKAGE = {"name": "The package is called {0}", "version": "Its version is {0}", "description": "It is described as {0}", "license": "It is shared under the licence {0}",
           "repository": "Its source code is kept at {0}", "homepage": "Its home page is {0}"}
DETAILS = {"path": "It comes from the folder {0}", "git": "It comes from the Git store at {0}", "branch": "Use the branch {0}", "tag": "Use the version marked {0}",
           "rev": "Use the saved state {0}", "package": "Its real name is {0}", "registry": "It comes from the package site {0}"}
PACKED = re.compile(r"(?i)\.(?:whl|zip|tar|tgz|tar\.\w+|crate)$")  # a package kept as one file
SWITCHES = {("optional", True): "It is used only when a feature asks for it", ("optional", False): "It is always used",
            ("default-features", True): "Its usual features are on", ("default-features", False): "Its usual features are switched off",
            ("workspace", True): "Its version and origin are taken from the workspace settings"}


def kind_of(reading, headers, keys):
    """"cargo", "python" or None, by certain signs. `headers` are the table names, `keys` the full names of the settings."""
    file = reading.module.rsplit(":", 1)[-1].rsplit("/", 1)[-1].lower()
    tables = headers | {k[:i] for k in keys for i in range(1, len(k))}
    if ("build-system", "requires") in keys or ("project", "requires-python") in keys or ("tool", "poetry") in tables \
            or file == "pyproject" and tables & {("project",), ("build-system",), ("tool",)}:
        return "python"
    if ("package", "edition") in keys or ("package", "rust-version") in keys or ("workspace", "members") in keys and ("workspace", "resolver") in keys \
            or file == "cargo" and tables & {("package",), ("workspace",), ("dependencies",)}:
        return "cargo"
    return None


def dependency(kind, path):
    """(wording, package, rest, style) when the full name is about a package that is needed."""
    if kind == "cargo":
        at = 2 if path[:1] == ("target",) else 1 if path[:1] == ("workspace",) else 0
        if len(path) > at + 1 and path[at] in DEPENDENCIES:
            return SHARED if path[0] == "workspace" else DEPENDENCIES[path[at]], path[at + 1], path[at + 2 :], "cargo"
    elif kind == "python" and path[:2] == ("tool", "poetry"):
        at = 4 if path[2:3] == ("group",) else 2
        if len(path) > at + 1 and path[at] in ("dependencies", "dev-dependencies"):
            words = DEPENDENCIES["dev-dependencies" if at == 4 or path[at] == "dev-dependencies" else "dependencies"]
            return words, path[at + 1], path[at + 2 :], "poetry"
    return None


def strings(v):
    return [x.data for x in v.data] if v.kind == "list" and all(x.kind == "text" for x in v.data) else None


def detail(key, v, style):
    """One setting of a package that is needed."""
    if key == "version" and v.kind == "text":
        wanted = version(v.data, style)
        return P("Version: {0}", wanted) if wanted else None
    if key == "path" and v.kind == "text" and PACKED.search(v.data):
        return P("It comes from the file {0}", q(shown(v.data)))
    if key in DETAILS and v.kind == "text":
        return P(DETAILS[key], q(shown(v.data)))
    if key in ("features", "extras") and strings(v):
        return P("With these extra features switched on: {0}", listed([name(s) for s in strings(v)]))
    if v.kind == "boolean" and (key, v.data) in SWITCHES:
        return P(SWITCHES[key, v.data])
    return None


def feature(text):
    if text.startswith("dep:"):
        return P("the package {0}", text[4:])
    package, slash, part = text.partition("/")
    if not slash:
        return P("the feature {0}", text)
    if package.endswith("?"):
        return P("the feature {0} of {1}, if {1} is used", part, package[:-1])
    return P("the feature {0} of {1}", part, package)


def narrowed(kind, path, words):
    """[target.'cfg(unix)'.dependencies]: what is said there holds only there."""
    return P("{0}, only where this holds: {1}", words, code(path[1])) if kind == "cargo" and path[:1] == ("target",) and len(path) > 3 else words


def special(kind, path, v, own):
    """What a setting means in a Cargo.toml or pyproject.toml, or None for an ordinary one. `own` is how many parts
    of the full name are written on the line itself."""
    if not kind:
        return None
    text = q(shown(v.data)) if v.kind == "text" else None
    found = dependency(kind, path)
    if found:
        wording, package, rest, style = found
        if not rest:
            if style == "poetry" and package == "python" and text:
                wanted = version(v.data, style)
                return P("It needs Python: {0}", wanted) if wanted else None
            wanted = version(v.data, style) if text else P("as set out below") if v.kind == "group" and v.data else None
            return narrowed(kind, path, P(wording, name(package), wanted)) if wanted else None
        if len(rest) != 1:
            return None
        named = own > 1  # "serde.version = …": the line itself names the package
        if named and rest[0] == "workspace" and v.kind == "boolean" and v.data:
            return narrowed(kind, path, P(wording, name(package), P("as the workspace settings say")))
        if named and rest[0] == "version" and v.kind == "text":
            # "serde.version = …" says the same as "serde = …".
            wanted = version(v.data, style)
            return narrowed(kind, path, P(wording, name(package), wanted)) if wanted else None
        said = detail(rest[0], v, style)
        return narrowed(kind, path, P("About {0}: {1}", P("the package {0}", name(package)), said)) if said and named else said
    if kind == "cargo":
        if path == ("lints", "workspace") and v.kind == "boolean" and v.data:
            return P("{0} is taken from the workspace settings", "lints")
        if len(path) == 3 and path[0] == "package" and path[2] == "workspace" and v.kind == "boolean" and v.data:
            return P("{0} is taken from the workspace settings", name(path[1]))
        if len(path) == 2 and path[0] in ("package", "workspace"):
            key = path[1]
            if path[0] == "package":
                if key in PACKAGE and text:
                    return P(PACKAGE[key], text)
                if key == "edition" and text:
                    return P("It is written for the {0} edition of Rust", text)
                if key == "rust-version" and text:
                    return P("It needs Rust version {0} or a newer one", text)
                if key == "build" and text:
                    return P("Before building, run the script in {0}", text)
                if key == "publish" and v.kind == "boolean" and not v.data:
                    return P("It is never uploaded to the public package site")
            elif strings(v) and key in ("members", "exclude"):
                folders = listed([q(shown(s)) for s in strings(v)])
                return P("The workspace holds the packages in these folders: {0}", folders) if key == "members" else P("These folders are left out of the workspace: {0}", folders)
        if len(path) == 2 and path[0] == "features" and strings(v) is not None:
            parts = listed([feature(s) for s in strings(v)])
            if path[1] == "default":
                return P("Unless chosen otherwise, these are switched on: {0}", parts) if parts else P("Unless chosen otherwise, no features are switched on")
            return P("The feature {0} switches on: {1}", name(path[1]), parts) if parts else P("The feature {0} switches on nothing else", name(path[1]))
        if len(path) == 2 and path[0] in ("bin", "lib", "example", "test", "bench") and text and path[1] in ("name", "path"):
            return P("It is called {0}", text) if path[1] == "name" else P("It starts in the file {0}", text)
    else:
        if path == ("build-system", "build-backend") and text:
            return P("The tool {0} builds the package", text)
        if len(path) == 2 and path[0] == "project" or len(path) == 3 and path[:2] == ("tool", "poetry"):
            key = path[-1]
            if key in PACKAGE and text:
                return P(PACKAGE[key], text)
            if key == "requires-python" and text:
                wanted = version(v.data, "python")
                return P("It needs Python: {0}", wanted) if wanted else None
        if text and (len(path) == 3 and path[0] == "project" and path[1] in ("scripts", "gui-scripts") or len(path) == 4 and path[:3] == ("tool", "poetry", "scripts")):
            m = re.fullmatch(r"([\w.]+):([\w.]+)", v.data)
            return P("The command {0} runs the function {1} from the module {2}", name(path[-1]), m[2], m[1]) if m else None
    return None


def packages(kind, path):
    """The words above a list of Python packages."""
    if kind != "python":
        return None
    if path == ("build-system", "requires"):
        return P("Building the package needs these:")
    if path == ("project", "dependencies"):
        return P("The program needs these packages:")
    if len(path) == 3 and path[:2] == ("project", "optional-dependencies"):
        return P("The extra {0} adds these packages:", name(path[2]))
    if len(path) == 2 and path[0] == "dependency-groups":
        return P("The group {0} of development packages holds:", name(path[1]))
    return None


# ---- Rows ----
class Writer:
    def __init__(self, reading, kind):
        self.r, self.kind = reading, kind

    def setting(self, steps, label, path, v, first, own=1):
        """The rows for name = value. `path` is the full name, `label` the name as it is shown."""
        meant = special(self.kind, path, v, own)
        span = (first, max(first, v.end))
        if v.kind == "list" and v.data:
            over = packages(self.kind, path)
            if meant:
                # A long list gets a row for every few entries, so that none is cut off the end of a sentence.
                for i in range(0, len(v.data), 8):
                    some = v.data[i : i + 8]
                    part = Value("list", some, "", some[0].line, some[-1].end)
                    steps.add("Setting", special(self.kind, path, part, own), (part.line if i else span[0], part.end if i + 8 < len(v.data) else span[1]))
                return
            steps.add("Setting", over or (P("{0} is a list of one entry", label) if len(v.data) == 1 else P("{0} is a list of {1} entries", label, len(v.data))), span)
            with steps.inside():
                self.entries(steps, path, v, over is not None)
        elif v.kind == "group" and v.data:
            steps.add("Setting", meant or (P("{0} is a group of one setting", label) if len({k[0] for k, _, _ in v.data}) == 1 else P("{0} is a group of {1} settings", label, len({k[0] for k, _, _ in v.data}))), span)
            with steps.inside():
                for key, inner, line in v.data:
                    self.setting(steps, dotted(key), (*path, *key), inner, line, len(key))
        else:
            steps.add("Setting", meant or P("{0} is set to {1}", label, words(v)), span)

    def entries(self, steps, path, v, required):
        """The entries of a list: those on one line share a row, unless they hold others."""
        together = []

        def hand_in():
            while together:
                group, together[:] = together[:10], together[10:]
                if len(group) == 1:
                    number, x = group[0]
                    steps.add("Setting", P("{0} is set to {1}", P("Entry {0}", number), words(x)), (x.line, x.end))
                else:
                    steps.add("Setting", P("Entries {0} to {1}: {2}", group[0][0], group[-1][0], listed([words(x) for _, x in group])), (group[0][1].line, group[-1][1].end))

        for number, x in enumerate(v.data, 1):
            wanted = requirement(x.data) if required and x.kind == "text" else None
            holds = x.kind in ("list", "group") and x.data
            if wanted or holds or together and (together[-1][1].end != x.line or x.kind == "text" and "\n" in x.data):
                hand_in()
            if wanted:
                steps.add("Setting", wanted, (x.line, x.end))
            elif holds:
                self.setting(steps, P("Entry {0}", number), (*path, "[]"), x, x.line)
            else:
                if sum(len(words(y)) for _, y in together) + len(words(x)) > 300:
                    hand_in()
                together.append((number, x))
        hand_in()


class Section:
    def __init__(self, path=(), line=1, title="", table=None, entry=None, within=()):
        self.path, self.line, self.title, self.table, self.entry, self.within = path, line, title, table, entry, within
        self.pairs, self.end, self.wrong = [], line, None  # pairs: (first line, key, value or None, what is wrong)


def header(top, key, listed_one):
    """Open the table [a.b] or [[a.b]]: (table, number in its list, lists on the way, what is wrong)."""
    table, within = top, []
    for i, part in enumerate(key[:-1]):
        inner = table.keys.get(part)
        if inner is None and part not in table.keys:
            inner = table.keys[part] = Table("above")
        if isinstance(inner, Tables):
            within.append((key[: i + 1], len(inner)))
            inner = inner[-1]
        if not isinstance(inner, Table):
            return Table("header"), None, within, "value"
        table = inner
    last = key[-1]
    found = table.keys.get(last)
    if listed_one:
        if last not in table.keys:
            found = table.keys[last] = Tables()
        if not isinstance(found, Tables):
            return Table("header"), None, within, "again"
        found.append(Table("header"))
        return found[-1], len(found), within, None
    if last not in table.keys:
        found = table.keys[last] = Table("header")
    elif isinstance(found, Table) and found.how == "above":
        found.how = "header"
    else:
        return Table("header"), None, within, "again"
    return found, None, within, None


def read_file(reading, text):
    """The sections of the file: the first holds what stands before the first table."""
    scan, top = Scanner(text), Table("header")
    sections, here, pieces = [Section(table=top)], set(), []
    while scan.i < len(text):
        scan.skip()
        start = scan.i
        if scan.i >= len(text) or text[scan.i] in "#\n":
            try:
                scan.end_of_line()
            except Bad:
                stop = text.find("\n", start)
                scan.i = len(text) if stop < 0 else stop + 1
                line = scan.line(start)
                pieces.append((line, line, "x"))
                sections[-1].pairs.append((line, None, None, "unread", line))
            continue
        first, section, value_at = scan.line(start), sections[-1], None
        try:
            if text[scan.i] == "[":
                double = scan.take("[[") or not scan.take("[")
                key = scan.key()
                scan.need("]]" if double else "]")
                title = text[start : scan.i]
                scan.end_of_line()
                table, number, within, wrong = header(top, key, double)
                here = set()
                sections.append(Section(tuple(key), first, title, table, number, within))
                sections[-1].wrong = wrong
                pieces.append((first, first, "x"))
                continue
            key = scan.key()
            scan.need("=")
            scan.skip()
            value_at = scan.i
            value = scan.value()
            scan.end_of_line()
            wrong = put(section.table, key, here)
            section.pairs.append((first, key, value, wrong, value.end))
            section.end = value.end
            pieces.append((first, value.end, "x"))
        except Bad as bad:
            stop = None
            if bad.rest:
                stop = len(text)
            elif value_at is not None and text.startswith(("[", "{"), value_at):
                stop = closing(text, value_at)
                if stop is None:
                    fresh = FRESH.search(text, (text.find("\n", value_at) + 1) or len(text))
                    stop = fresh.start() - 1 if fresh else len(text)
            if stop is None:
                stop = start
            stop = text.find("\n", stop)
            stop = len(text) if stop < 0 else stop
            scan.i = stop + 1
            last = max(first, scan.line(len(text[:stop].rstrip()) - 1))
            section.pairs.append((first, None, None, "unread", last))
            section.end = last
            pieces.append((first, last, "x"))
    reading.pieces = pieces
    return sections


def closing(text, at):
    """Where the list or group that opens at `at` is closed, or None."""
    depth = 0
    for m in TOKENS.finditer(text, at):
        sign = m[0]
        if sign in ('"""', "'''"):
            return len(text)
        if sign in ("[", "{"):
            depth += 1
        elif sign in ("]", "}"):
            depth -= 1
            if not depth:
                return m.start()
    return None


WRONG = {"twice": "Not valid TOML: {0} was already set above", "value": "Not valid TOML: {0} goes inside something that already holds a value",
         "table": "Not valid TOML: {0} adds to a table that was already made above", "again": "Not valid TOML: the table {0} cannot be opened again"}


def title_words(kind, s):
    """What a table is, for the top of its section."""
    path = dotted(s.path)
    for key, number in reversed(s.within):
        path = P("{0} (in entry {1} of the list {2})", path, number, dotted(key))
    if s.entry:
        return P("One more entry of the list {0}: entry number {1}", path, s.entry)
    if kind == "python" and s.path[:1] == ("tool",) and len(s.path) > 1:
        return P("The settings of the tool {0}", name(s.path[1])) if len(s.path) == 2 else P("The settings of the tool {0}, in the group {1}", name(s.path[1]), dotted(s.path[2:]))
    found = dependency(kind, s.path)
    if found and not found[2]:
        return narrowed(kind, s.path, P(found[0], name(found[1]), P("as set out below")))
    own = len({key[0] for _, key, _, wrong, _ in s.pairs if not wrong})
    if len(s.table.keys) > own:  # some of what it holds stands in tables of their own
        return P("The settings below belong to the group {0}", path) if s.pairs else P("{0} is a group; what it holds follows in tables of its own", path)
    if not own:
        return P("{0} is set to {1}", path, P("an empty group"))
    return P("{0} is a group of one setting", path) if own == 1 else P("{0} is a group of {1} settings", path, own)


def add_rows(reading, writer, s, steps):
    """The rows of one section, in the order of its lines. Gives back the words for the top of it."""
    if s.title:
        if s.wrong:
            about = P(WRONG[s.wrong], dotted(s.path))
            reading.doubt()
            steps.add("Review", about, (s.line, s.line))
            reading.trouble.append(s.line)
        else:
            about = title_words(writer.kind, s)
            steps.add("Setting", about, (s.line, s.line))
    else:
        about = P("what stands before the first table")
    with steps.inside() if s.title else nullcontext():
        for first, key, value, wrong, last in s.pairs:
            if wrong == "unread":
                steps.unknown((first, last))
                reading.trouble.append(first)
            elif wrong:
                reading.doubt()
                steps.add("Review", P(WRONG[wrong], dotted(key)), (first, last))
                reading.trouble.append(first)
            else:
                writer.setting(steps, dotted(key), (*s.path, *key), value, first, len(key))
    return about


def parse(reading):
    text = "\n".join(reading.code)
    sections = read_file(reading, text)
    headers = {s.path[:i] for s in sections for i in range(1, len(s.path) + 1)}
    keys = {(*s.path, *key)[:i] for s in sections for _, key, _, _, _ in s.pairs if key for i in (len(s.path) + len(key), 2) if i}
    writer = Writer(reading, kind_of(reading, headers, keys))
    if not sections[0].pairs:
        sections = sections[1:]
    size = max(1, -(-len(sections) // MOST))
    for i in range(0, len(sections), size):
        group = sections[i : i + size]
        steps = Steps(reading, "")
        about = [add_rows(reading, writer, s, steps) for s in group]
        first, last = group[0].line, max(max(s.line, s.end) for s in group)
        title = group[0].title or P("Top of the file")
        if group[0].title:
            title = title if len(title) <= 120 else title[:119] + "…"
        if len(group) == 1:
            reading.section(title, first, last, steps, about[0])
        else:
            reading.section(P("{0} and {1} more", title, len(group) - 1), first, last, steps, P("{0} parts that follow each other", len(group)))
    return dict(words=["false", "inf", "nan", "true"])
