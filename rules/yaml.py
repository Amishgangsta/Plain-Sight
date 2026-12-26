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
"""YAML: what each setting is set to. One section for each top-level key, list entry or document; nested settings stand
one level deeper. GitHub workflows, Docker Compose files, Kubernetes objects, Ansible playbooks and OpenAPI files are
recognised by clear signs only; their key settings are said in plain words, everything else as ordinary settings."""
import re
import grammars
from analyze_code import Rules, Steps
from phrases import P, code, few, listed, q

MOST = 500  # sections at most; in larger files neighbors share one
DEEPEST = 60  # settings nested deeper than this are not put into words
TEMPLATE = re.compile(rb"\{\{.*?\}\}")
TEMPLATE_LINE = re.compile(rb"\s*(?:-\s+)?(?:\{\{(?:(?!\{\{).)*?\}\}\s*)+")
# One mark of a Go template, as Helm uses them; a comment or a text in it may hold braces and span lines.
ACTION = re.compile(rb"\{\{-?\s*/\*.*?\*/\s*-?\}\}|\{\{(?:\"(?:\\.|[^\"\\\n])*\"|`[^`]*`|[^\"`{}]|\{(?!\{)|\}(?!\}))*\}\}", re.S)
# A line that begins with one of these makes the file a template: no other use of {{ }} writes them.
SIGN = re.compile(rb"\{\{-?\s*(?:/\*|(?:if|with|range|end|define|include|toYaml|template)\b|\$\w*\s*:=)")
BLOCK_HEAD = re.compile(r"(?:^|[:\-?]\s)\s*(?:[&!]\S+\s+)*[|>][-+\d]*\s*(?:#.*)?$")
# Words that some programs read as true or false, and dates: said as they stand, without quotation marks.
AS_IT_STANDS = re.compile(r"(?i:y|n|yes|no|on|off)|\d{4}-\d\d?-\d\d?(?:(?:[Tt]|[ \t]+)\d\d?:\d\d:\d\d(?:\.\d*)?(?:[ \t]*(?:Z|[-+]\d\d?(?::\d\d)?))?)?")
# A backslash that would mean something else between double quotes.
BACKSLASH = re.compile(r"\\[0abtnvfreNLPxuU\"\\/]")
PLAIN_KEY = re.compile(r"[\w$@<][\w .\-/:$@<]*")


class Value:
    """One value of the file, whatever the parser called it."""

    def __init__(self, kind, first, last):
        self.kind, self.first, self.last = kind, first, last  # map, list, text, alias, none or bad
        self.anchor = self.tag = None
        self.style = ""  # of a text: plain, ', ", | or >
        self.type = "str"
        self.text = self.raw = ""
        self.chomp = ""
        self.parts = []  # map: (key, value, first, last); list: values

    @property
    def bare(self):
        """A text without a mark or a tag, which special words may stand for."""
        return self.kind == "text" and not self.anchor and not self.tag

    @property
    def simple(self):
        return self.bare and self.type in ("str", "int") and self.style in ("plain", "'", '"')

    def get(self, name):
        return next((v for k, v, _, _ in self.parts if k.kind == "text" and k.text == name), None) if self.kind == "map" else None


def fold(lines, escaped=False):
    """Lines of a text written over several lines: a line break is a space, an empty line a line break."""
    out = lines[0].rstrip() if len(lines) > 1 else lines[0]
    empty = 0
    for i, line in enumerate(lines[1:], 1):
        line = line.strip() if i < len(lines) - 1 else line.lstrip()
        if not line and i < len(lines) - 1:
            empty += 1
            continue
        if escaped and not empty and (len(out) - len(out.rstrip("\\"))) % 2:
            out = out[:-1] + line
        else:
            out += ("\n" * empty if empty else " ") + line
        empty = 0
    return out


def block_text(header, lines, most=None):
    """What a text after | or > holds, without the line breaks at its end."""
    first = next((line for line in lines if line.strip()), "")
    indent = len(first) - len(first.lstrip(" "))
    indent = indent if most is None else min(indent, most)
    lines = [line[indent:] for line in lines]
    while lines and not lines[-1].strip():
        lines.pop()
    if header[0] == "|":
        return "\n".join(lines)
    out, breaks, before = "", 0, None
    for line in lines:
        if not line:
            breaks += 1
            continue
        more = line[0] in " \t"
        if before is None:
            out = "\n" * breaks + line
        elif more or before:
            out += "\n" * (breaks + 1) + line
        else:
            out += ("\n" * breaks if breaks else " ") + line
        breaks, before = 0, more
    return out



class Convert:
    """The parser's tree as values. Never deeper than DEEPEST."""

    def __init__(self, reading):
        self.r = reading
        self.anchors = set()

    def span(self, n):
        first, last = self.r.span(n)
        last = max(first, min(last, len(self.r.code)))
        while last > first and self.r.code[last - 1].strip()[:1] in ("", "#"):
            last -= 1
        return first, last

    def kids(self, n):
        return [c for c in n.named_children if c.type != "comment"]

    def empty(self, first, last):
        v = Value("none", first, last)
        v.type = "null"
        return v

    def value(self, n, depth=0):
        first, last = self.span(n)
        if depth > DEEPEST or n.is_error or n.is_missing:
            return Value("bad", first, last)
        if n.type not in ("flow_node", "block_node"):
            return Value("bad", first, last) if n.type != "flow_pair" else self.pairs([n], first, last, depth)
        anchor = tag = content = None
        for c in self.kids(n):
            if c.is_error or c.is_missing:
                return Value("bad", first, last)
            if c.type == "anchor":
                anchor = self.r.text(c)[1:]
            elif c.type == "tag":
                tag = self.r.text(c)
            else:
                content = c
        v = self.content(content, first, last, depth) if content is not None else self.empty(first, last)
        v.anchor, v.tag = anchor, tag
        if anchor:
            self.anchors.add(anchor)
        if tag and v.kind in ("text", "none"):
            self.typed(v, tag)
        return v

    def typed(self, v, tag):
        """The standard tags say what kind of value it is."""
        kind = {"!!str": "str", "!!int": "int", "!!float": "float", "!!bool": "bool", "!!null": "null"}.get(tag)
        if not kind:
            return
        if v.kind == "none":
            v.kind, v.style = "text", "plain"
        if kind == "str":
            if v.type != "str":
                v.text = v.raw
            if v.style == "plain":
                v.style = "'"  # it is a text, however it looks
        v.type, v.tag = kind, None

    def content(self, c, first, last, depth):
        kind = c.type
        if kind == "alias":
            name = self.r.text(c)[1:]
            v = Value("alias" if name in self.anchors else "bad", first, last)
            v.text = name
            return v
        if kind in ("block_mapping", "flow_mapping"):
            text = self.r.text(c) if kind == "flow_mapping" else ""
            if text.startswith("{{") and text.endswith("}}"):
                return self.template(text, first, last)
            return self.pairs(self.kids(c), first, last, depth)
        if kind in ("block_sequence", "flow_sequence"):
            v = Value("list", first, last)
            for item in self.kids(c):
                if item.type == "block_sequence_item":
                    inner = self.kids(item)
                    a, b = self.span(item)
                    value = self.value(inner[0], depth + 1) if len(inner) == 1 else self.empty(a, b) if not inner else Value("bad", a, b)
                    value.first = a
                elif item.is_error or item.is_missing:
                    value = Value("bad", *self.span(item))
                else:
                    value = self.value(item, depth + 1)
                v.parts.append(value)
            return v
        v = Value("text", first, last)
        raw = self.r.text(c)
        if kind == "plain_scalar":
            inner = self.kids(c)
            v.style, v.raw = "plain", fold(raw.split("\n"))
            v.text = v.raw
            if len(inner) == 1:
                if re.fullmatch(r"\{\{(?:(?!\}\}).)*\}\}", raw):
                    return self.template(raw, first, last)
                v.type = {"integer_scalar": "int", "float_scalar": "float", "boolean_scalar": "bool", "null_scalar": "null"}.get(inner[0].type, "str")
        elif kind == "single_quote_scalar":
            v.style, v.text = "'", fold(raw[1:-1].split("\n")).replace("''", "'")
            v.raw = v.text
        elif kind == "double_quote_scalar":
            # Escapes stay as they are written, as in the other languages; only \" needs no backslash here.
            v.style = '"'
            v.raw = fold(raw[1:-1].split("\n"), True)
            v.text = re.sub(r"\\(.)", lambda m: '"' if m[1] == '"' else m[0], v.raw)
        elif kind == "block_scalar":
            lines = raw.split("\n")
            header = lines[0].split("#")[0].strip()
            if not header or header[0] not in "|>":
                return Value("bad", first, last)
            v.style, v.chomp = header[0], "-" if "-" in header else "+" if "+" in header else ""
            digit = re.search(r"\d", header)
            line = self.r.code[c.start_point.row]
            parent = len(line) - len(line.lstrip(" -"))
            body = [line for i, line in enumerate(lines[1:], c.start_point.row + 2) if i not in self.r.quiet and i not in self.r.marks]
            v.text = v.raw = block_text(header, body, parent + int(digit[0]) if digit else None)
        else:
            return Value("bad", first, last)
        return v

    def template(self, text, first, last):
        v = Value("text", first, last)
        v.style, v.type, v.raw, v.text = "plain", "template", text, text
        return v

    def pairs(self, nodes, first, last, depth):
        v = Value("map", first, last)
        for p in nodes:
            a, b = self.span(p)
            if p.type in ("block_mapping_pair", "flow_pair"):
                key, value = p.child_by_field_name("key"), p.child_by_field_name("value")
                if any(c.is_error or c.is_missing for c in p.children):
                    v.parts.append((self.empty(a, b), Value("bad", a, b), a, b))
                    continue
                key = self.value(key, depth + 1) if key is not None else self.empty(a, a)
                value = self.value(value, depth + 1) if value is not None else self.empty(a, b)
            elif p.type == "flow_node":
                key, value = self.value(p, depth + 1), self.empty(a, b)
            else:
                key, value = self.empty(a, b), Value("bad", a, b)
            v.parts.append((key, value, a, b))
        return v


# ---- Words for values ----
def words(v):
    """A value that is not a group or a list, without its mark and tag."""
    if v.kind == "alias":
        return P("the same as what is marked {0}", v.text)
    if v.type == "null":
        return P("empty (null)")
    if v.type == "template":
        return P("a value filled in later by a template: {0}", code(v.raw))
    if v.type == "bool":
        # A tag may call any word true or false; only these two are certain.
        return P("on (true)") if v.text.lower() == "true" else P("off (false)") if v.text.lower() == "false" else v.text
    if v.type in ("int", "float"):
        return v.text
    if v.style in ("|", ">"):
        text = P("the text {0}, kept line by line", q(v.text)) if v.style == "|" else P("the text {0}, its single line breaks turned into spaces", q(v.text))
        # A written \n and a real line break would look the same.
        if BACKSLASH.search(v.text):
            text = P("{0} (the backslashes are ordinary characters)", text)
        if v.chomp:
            text = P("{0}, without a line break at the end", text) if v.chomp == "-" else P("{0}, keeping the empty lines at its end", text)
        return text
    if v.style == "plain" and AS_IT_STANDS.fullmatch(v.text):
        return v.text
    if v.style in ("plain", "'") and BACKSLASH.search(v.text):
        return P("{0} (the backslashes are ordinary characters)", q(v.text))
    return q(v.text)


def marked(text, v):
    if v.tag:
        text = P("{0}, of the special kind {1}", text, v.tag)
    if v.anchor:
        text = P("{0} (marked {1}, to be used again)", text, v.anchor)
    return text


def said(v):
    """Any value, in a few words."""
    if v.kind == "map":
        text = P("an empty group") if not v.parts else code("{…}")
    elif v.kind == "list":
        text = P("an empty list") if not v.parts else code("[…]")
    else:
        text = words(v)
    return marked(text, v)


def key_words(k):
    if k.kind == "text" and k.type == "str" and k.style in ("plain", "'", '"'):
        text = k.text if PLAIN_KEY.fullmatch(k.text) and (k.style == "plain" or not re.fullmatch(r"(?i)[-+]?[\d.]+|true|false|null", k.text)) else q(k.text)
        if k.style in ("plain", "'") and BACKSLASH.search(k.text):
            text = P("{0} (the backslashes are ordinary characters)", text)
    elif k.kind == "text" and k.type in ("int", "float", "bool"):
        text = k.text
    elif k.kind == "text":
        text = words(k)
    elif k.kind == "none":
        text = P("empty (null)")
    elif k.kind == "alias":
        text = words(k)
    else:
        return None
    return marked(text, k)


def spare_lines(r):
    """The lines no parser was given, as a set: a long template asks for them again and again."""
    if len(r.spare) != r.spare_known[0]:
        r.spare_known = len(r.spare), set(r.spare)
    return r.spare_known[1]


def templated(r, v):
    """Whether a template may add to this group or list, or repeat or leave out parts of it."""
    spare = spare_lines(r)
    if any(line in spare and line not in r.quiet for line in range(v.first, v.last + 1)):
        return True
    indent = len(r.code[v.first - 1]) - len(r.code[v.first - 1].lstrip(" "))
    for n in range(v.last + 1, len(r.code) + 1):
        text = r.code[n - 1].strip()
        if n in r.inserts:
            if r.inserts[n] is None or r.inserts[n] >= indent:
                return True
        elif n not in spare and text and not text.startswith("#"):
            break
    return False


def a_group(name, v, r=None):
    n = len(v.parts)
    if r is not None and r.spare and templated(r, v):
        # A template may add to it, so it is not counted.
        return P("{0} is a group of settings, partly made by a template", name) if v.kind == "map" else P("{0} is a list of entries, partly made by a template", name)
    if v.kind == "map":
        return P("{0} is a group of one setting", name) if n == 1 else P("{0} is a group of {1} settings", name, n)
    return P("{0} is a list of one entry", name) if n == 1 else P("{0} is a list of {1} entries", name, n)


def texts(v):
    """The entries of a value that is one plain text or a list of them; None otherwise."""
    if v.simple:
        return [v.text]
    if v.kind == "list" and not v.anchor and not v.tag and v.parts and all(p.simple for p in v.parts):
        return [p.text for p in v.parts]
    return None


# ---- Kinds of files that are recognised ----
def kind_of(top):
    """What a document is, by clear signs only."""
    if top.kind == "list":
        plays = [p for p in top.parts if p.kind == "map" and p.get("hosts") is not None and any(p.get(k) is not None for k in ("tasks", "roles", "pre_tasks", "post_tasks", "handlers"))]
        return "playbook" if plays and all(p.kind == "map" and (p.get("hosts") is not None or p.get("import_playbook") is not None) for p in top.parts) else ""
    if top.kind != "map":
        return ""
    jobs, services, api, kind = top.get("jobs"), top.get("services"), top.get("apiVersion"), top.get("kind")
    if top.get("on") is not None and jobs is not None and jobs.kind == "map" and jobs.parts and all(v.get("runs-on") is not None or v.get("uses") is not None for _, v, _, _ in jobs.parts):
        return "workflow"
    if api is not None and api.simple and kind is not None and kind.simple:
        return "kube"
    if services is not None and services.kind == "map" and services.parts and all(v.get("image") is not None or v.get("build") is not None or v.get("extends") is not None for _, v, _, _ in services.parts):
        return "compose"
    if (top.get("openapi") is not None or top.get("swagger") is not None) and top.get("paths") is not None:
        return "openapi"
    return ""


EVENTS = {
    "push": "Start when changes are pushed to the repository", "pull_request": "Start when a pull request is opened or changed", "workflow_dispatch": "Start when somebody starts it by hand",
    "schedule": "Start at set times", "release": "Start when something happens to a release", "workflow_call": "Start when another workflow calls it", "issues": "Start when something happens to an issue",
}
FILTERS = {
    "branches": "Only for the branches {0}", "branches-ignore": "Not for the branches {0}", "tags": "Only for the tags {0}", "tags-ignore": "Not for the tags {0}",
    "paths": "Only when one of these files changed: {0}", "paths-ignore": "Not when only these files changed: {0}", "types": "Only for these kinds of the event: {0}",
}
OBJECTS = {
    "Deployment": "This describes a Deployment: it keeps copies of a program running", "Service": "This describes a Service: one address at which programs can be reached",
    "ConfigMap": "This describes a ConfigMap: settings that programs can read", "Secret": "This describes a Secret: secret values that programs can read",
    "Ingress": "This describes an Ingress: it lets web requests from outside in",
}
RESTART = {
    "always": "Always start it again when it stops", "unless-stopped": "Start it again when it stops, unless somebody stopped it", "on-failure": "Start it again when it fails",
    "no": "Do not start it again by itself",
}
# Settings of an Ansible task that are not the work it does.
TASK_WORDS = set("name when loop loop_control register notify become become_user become_method become_flags vars tags environment delegate_to delegate_facts ignore_errors ignore_unreachable changed_when failed_when until retries delay args listen no_log run_once async poll check_mode diff any_errors_fatal connection remote_user debugger timeout throttle collections module_defaults port block rescue always action local_action sudo sudo_user".split())


def workflow_value(text):
    """${{ … }} that names one thing."""
    m = re.fullmatch(r"\$\{\{\s*(secrets|env|matrix)\.([\w-]+)\s*\}\}", text)
    if not m:
        return None
    return P({"secrets": "the secret {0}", "env": "the system setting {0}", "matrix": "the value of {0} in the current combination"}[m[1]], m[2])


def port(text):
    """"8080:80" in words."""
    m = re.fullmatch(r"(?:(?:(\d+\.\d+\.\d+\.\d+):)?(\d+(?:-\d+)?):)?(\d+(?:-\d+)?)(?:/(tcp|udp))?", text)
    if not m:
        return None
    address, outside, inside, traffic = m.groups()
    if address:
        words_ = P("Port {0} of this computer’s address {1} leads to port {2} inside the container", outside, address, inside)
    elif outside:
        words_ = P("Port {0} of this computer leads to port {1} inside the container", outside, inside)
    else:
        words_ = P("Port {0} inside the container is reached through a port of this computer chosen at the start", inside)
    return P("{0}, for {1} traffic", words_, traffic) if traffic else words_


def volume(text):
    m = re.fullmatch(r"([^:$]+)(?::(/[^:$]*))?(?::(ro|rw))?", text)
    if not m or m[3] and not m[2]:
        return None
    source, at, mode = m.groups()
    if not at:
        return P("Keep what is written to {0} in a storage area of its own", source) if source.startswith("/") else None
    text = P("The file or folder {0} of this computer appears inside the container at {1}", source, at) if source[0] in "./~" else P("The storage area {0} appears inside the container at {1}", source, at)
    return P("{0}, only for reading", text) if mode == "ro" else text


class Yaml:
    def __init__(self, reading):
        self.r = reading
        self.rows = []
        self.name = ""  # of the section being made
        self.marks = {}  # mark -> the section where it stands
        self.calls = []

    def follows(self, first, last):
        """What the template lines behind an empty key do to it: "filled", "unsure", or nothing."""
        indent, spare = len(self.r.code[first - 1]) - len(self.r.code[first - 1].lstrip(" -")), spare_lines(self.r)
        for n in range(last + 1, len(self.r.code) + 1):
            text = self.r.code[n - 1].strip()
            if n in self.r.inserts:
                deeper = self.r.inserts[n]
                return "filled" if deeper is not None and deeper > indent else "open"
            if n in spare and n not in self.r.marks:
                return "unsure"
            if n not in spare and text and not text.startswith("#"):
                break
        return ""

    def left_empty(self, name, v, first, last, depth):
        found = self.follows(first, last) if v.kind == "none" else ""
        if found == "filled":
            self.add(P("{0} is filled in by the template", name), first, last, depth)
        elif found == "open":
            self.add(P("{0} has no value written here; the template may fill it in", name), first, last, depth)
        elif found:
            self.unread(first, last, depth)
        return bool(found)

    # ---- Rows ----
    def add(self, text, first, last, depth, head=None, tag="Setting"):
        self.rows.append(dict(line=first, end=last, tag=tag, body=self.r.keep(text), depth=depth, when=""))
        self.r.cover(first, last if head is None else head)

    def unread(self, first, last, depth):
        self.add(P("Not explained: {0}", code(" ".join(self.r.code[first - 1 : last]), 120)), first, last, depth, tag="Review")
        for n in range(first, last + 1):
            self.r.state[n] = 2

    def note_mark(self, v):
        if v.anchor:
            self.marks[v.anchor] = self.name
        if v.kind == "alias":
            self.calls.append((v.text, v.first))

    def group(self, text, v, first, last, depth, ctx):
        """The row of a group or list, and the rows of what it holds."""
        head = v.parts[0]
        start = head[2] if v.kind == "map" else head.first
        self.add(marked(text, v), first, last, depth, max(first, start - 1))
        self.inside(v, depth + 1, ctx)

    def inside(self, v, depth, ctx):
        if v.kind == "map":
            for key, value, first, last in v.parts:
                self.entry(key, value, first, last, depth, ctx)
        else:
            for i, value in enumerate(v.parts, 1):
                self.item(i, value, depth, ctx)

    def plain_entry(self, name, v, first, last, depth, ctx=""):
        """An ordinary setting."""
        if v.kind == "bad":
            self.unread(first, last, depth)
        elif self.left_empty(name, v, first, last, depth):
            return
        elif v.kind in ("map", "list") and v.parts:
            self.group(a_group(name, v, self.r), v, first, last, depth, ctx)
        else:
            self.add(P("{0} is set to {1}", name, said(v)), first, last, depth)

    def entry(self, key, v, first, last, depth, ctx):
        self.note_mark(key)
        self.note_mark(v)
        if key.kind in ("map", "list"):
            name = P("the key {0}", code(" ".join(self.r.code[key.first - 1 : key.last]).strip().lstrip("? ")))
        else:
            name = key_words(key)
        if name is None:
            return self.unread(first, last, depth)
        if key.kind == "text" and key.style == "plain" and key.text == "<<" and self.merge(v, first, last, depth, ctx):
            return
        if v.kind == "bad":
            return self.unread(first, last, depth)
        if self.left_empty(name, v, first, last, depth):
            return
        if ctx and key.kind == "text" and not key.anchor and not key.tag and self.special(ctx, key.text, name, v, first, last, depth):
            return
        self.plain_entry(name, v, first, last, depth)

    def merge(self, v, first, last, depth, ctx):
        if v.kind == "alias":
            self.add(P("Take over the settings marked {0}", v.text), first, last, depth)
        elif v.kind == "list" and v.parts and all(p.kind == "alias" and not p.anchor for p in v.parts):
            for p in v.parts:
                self.note_mark(p)
            self.add(P("Take over the settings marked {0}", listed(p.text for p in v.parts)), first, last, depth)
        elif v.kind == "map" and v.parts:
            self.group(P("Take over the settings below"), v, first, last, depth, ctx)
        else:
            return False
        return True

    def item(self, i, v, depth, ctx):
        self.note_mark(v)
        first, last = v.first, v.last
        if v.kind == "bad":
            return self.unread(first, last, depth)
        if ctx and self.special_item(ctx, i, v, depth):
            return
        if v.kind in ("map", "list") and v.parts:
            self.group(a_group(P("Entry {0}", i), v, self.r), v, first, last, depth, "")
        else:
            self.add(P("Entry: {0}", said(v)), first, last, depth)

    # ---- What known files mean ----
    def head(self, text, v, first, last, depth, ctx):
        """A group or list whose first row says what it is. False if it is something else."""
        if v.kind not in ("map", "list") or not v.parts:
            return False
        self.group(text, v, first, last, depth, ctx)
        return True

    def one(self, text, first, last, depth):
        self.add(text, first, last, depth)
        return True

    def special(self, ctx, key, name, v, first, last, depth):
        """Say a setting whose meaning is fixed. False: it is an ordinary one."""
        at = (first, last, depth)
        s = v.text if v.simple else None
        kind = ctx.split(".")[0]
        if kind == "workflow":
            found = workflow_value(s) if s is not None else None
            if found is not None:
                return self.one(P("{0} is set to {1}", name, found), *at)
        if ctx == "workflow":
            if key == "name" and s is not None:
                return self.one(P("The workflow is called {0}", q(s)), *at)
            if key == "on":
                return self.starts(v, *at)
            if key == "env":
                return self.head(P("For all jobs, set these system settings"), v, *at, "settings")
        elif ctx == "workflow.event":
            given = texts(v)
            if key in FILTERS and given:
                return self.one(P(FILTERS[key], few([q(t) for t in given])), *at)
            if key == "cron" and s is not None:
                return self.one(P("At the times given by the schedule {0}", q(s)), *at)
        elif ctx == "workflow.job":
            if key == "runs-on" and s is not None:
                return self.one(P("It runs on a machine of the kind {0}", q(s)), *at)
            if key == "needs" and texts(v):
                for t in texts(v):
                    self.calls.append((P("The job {0}", t), first))
                return self.one(P("It waits for these jobs first: {0}", few(texts(v))) if len(texts(v)) > 1 else P("It waits for the job {0} first", texts(v)[0]), *at)
            if key == "steps" and v.kind == "list":
                return self.head(P("Its steps, one after the other"), v, *at, "workflow.steps")
        if ctx in ("workflow.job", "workflow.step"):
            if key == "if" and s is not None:
                return self.one(P("Only when {0}", code(s, 160)), *at)
            if key == "env":
                return self.head(P("Set these system settings for it"), v, *at, "settings")
            if key == "uses" and s is not None:
                return self.one(P("Use the ready-made action {0}", q(s)), *at)
            if key == "with":
                return self.head(P("Give it these settings"), v, *at, "workflow.with")
        if ctx == "workflow.step" and key == "run" and v.bare:
            return self.commands(v, *at)
        if ctx == "settings":
            if v.kind in ("text", "none"):
                value = workflow_value(s) if s is not None else None
                return self.one(P("The system setting {0} is set to {1}", name, value if value is not None else said(v)), *at)
        if kind == "compose":
            return self.compose(ctx, key, name, v, s, at)
        if kind == "kube":
            return self.kube(ctx, key, name, v, s, at)
        if kind == "playbook":
            return self.playbook(ctx, key, name, v, s, at)
        if kind == "openapi":
            return self.openapi(ctx, key, name, v, s, at)
        return False

    def starts(self, v, first, last, depth):
        """The "on" of a workflow."""
        given = texts(v)
        if given:
            for t in given:
                self.add(P(EVENTS[t]) if t in EVENTS else P("Start when the event {0} happens", t), first, last, depth)
            return True
        if v.kind != "map" or not v.parts or v.anchor or v.tag or any(k.kind != "text" for k, _, _, _ in v.parts):
            return False
        self.r.cover(first, max(first, v.parts[0][2] - 1))  # the line with "on" is said by the rows of its events
        for k, value, a, b in v.parts:
            self.note_mark(value)
            text = P(EVENTS[k.text]) if k.text in EVENTS else P("Start when the event {0} happens", k.text)
            if value.kind == "bad":
                self.unread(a, b, depth)
            elif value.type == "null" and value.bare or value.kind == "none" and not value.anchor and not value.tag or value.kind == "map" and not value.parts:
                self.add(text, a, b, depth)
            elif value.kind in ("map", "list") and value.parts:
                self.group(text, value, a, b, depth, "workflow.schedule" if k.text == "schedule" else "workflow.event")
            else:
                self.add(text, a, a, depth)
                self.plain_entry(key_words(k), value, a, b, depth + 1)
        return True

    def commands(self, v, first, last, depth):
        """The shell commands of a step, quoted and not explained."""
        if v.style != "|" or "\n" not in v.text:
            return self.one(P("Run the command {0}", code(v.text, 160)), first, last, depth)
        self.add(P("Run these commands"), first, last, depth, first)
        at = first
        for line in v.text.split("\n"):
            if not line.strip():
                continue
            while at < last and line.strip() not in self.r.code[at]:
                at += 1
            at += 1
            self.add(P("Command line: {0}", code(line, 160)), min(at, last), min(at, last), depth + 1)
        self.r.cover(first, last)
        return True

    def compose(self, ctx, key, name, v, s, at):
        if ctx == "compose.service":
            if key == "image" and s is not None:
                return self.one(P("Start it from the image {0}", q(s)), *at)
            if key == "build":
                if s is not None:
                    return self.one(P("Build its image from the folder {0}", q(s)), *at)
                return self.head(P("Build its image like this"), v, *at, "compose.build")
            if key in ("ports", "volumes") and v.kind == "list":
                return self.head(P("Ports that can be reached") if key == "ports" else P("Files and storage it can use"), v, *at, "compose." + key)
            if key == "environment":
                return self.head(P("Set these system settings for it"), v, *at, "compose.environment")
            if key == "depends_on":
                if v.kind == "list" and texts(v):
                    for t in texts(v):
                        self.calls.append((P("The service {0}", t), at[0]))
                    given = texts(v)
                    return self.one(P("It starts after these services: {0}", few(given)) if len(given) > 1 else P("It starts after the service {0}", given[0]), *at)
                return self.head(P("It starts after these services"), v, *at, "compose.depends")
            if key == "restart" and s in RESTART:
                return self.one(P(RESTART[s]), *at)
            if key == "command" and s is not None:
                return self.one(P("When it starts, use the command {0} instead of the image’s own", code(s, 160)), *at)
        elif ctx == "compose.build":
            if key == "context" and s is not None:
                return self.one(P("Build from the folder {0}", q(s)), *at)
            if key == "dockerfile" and s is not None:
                return self.one(P("Follow the building instructions in the file {0}", q(s)), *at)
            if key == "target" and s is not None:
                return self.one(P("Stop building at the stage {0}", q(s)), *at)
        elif ctx == "compose.environment" and v.kind in ("text", "none"):
            if v.type == "null" and not v.anchor and not v.tag:
                return self.one(P("The system setting {0} is passed on from this computer", name), *at)
            return self.one(P("The system setting {0} is set to {1}", name, said(v)), *at)
        elif ctx == "compose.depends" and v.kind == "map":
            self.calls.append((P("The service {0}", key), at[0]))
            return self.head(P("It starts after the service {0}", name), v, *at, "compose.condition") or self.one(P("It starts after the service {0}", name), *at)
        elif ctx == "compose.condition" and key == "condition" and s in ("service_healthy", "service_started", "service_completed_successfully"):
            return self.one(P("Wait until it reports that it is healthy") if s == "service_healthy" else P("Wait until it has started") if s == "service_started" else P("Wait until it has finished successfully"), *at)
        return False

    def kube(self, ctx, key, name, v, s, at):
        if ctx == "kube" and key == "kind" and s is not None:
            return self.one(P(OBJECTS[s]) if s in OBJECTS else P("This describes a Kubernetes object of the kind {0}", s), *at)
        if key == "replicas" and ctx == "kube.spec" and v.bare and v.type == "int":
            return self.one(P("Keep one copy running") if v.text == "1" else P("Keep {0} copies running", v.text), *at)
        if key == "spec":
            return self.head(a_group(name, v, self.r), v, *at, "kube.spec") if v.kind == "map" else False
        if key == "template" and ctx == "kube.spec":
            return self.head(P("Each copy is made from this pattern"), v, *at, "kube.spec")
        if key in ("containers", "initContainers") and ctx == "kube.spec" and v.kind == "list":
            return self.head(P("The containers to run") if key == "containers" else P("Containers that run first"), v, *at, "kube.containers")
        if ctx == "kube.container":
            if key == "image" and s is not None:
                return self.one(P("Start it from the image {0}", q(s)), *at)
            if key == "ports" and v.kind == "list":
                return self.head(a_group(name, v, self.r), v, *at, "kube.ports")
        if ctx == "kube.port" and key == "containerPort" and v.bare and v.type == "int":
            return self.one(P("It listens on port {0}", v.text), *at)
        if key == "ports" and ctx == "kube.spec" and v.kind == "list":
            return self.head(a_group(name, v, self.r), v, *at, "kube.serviceports")
        if ctx == "kube.serviceport" and s is not None:
            if key == "port":
                return self.one(P("It is reached on port {0}", s), *at)
            if key == "targetPort":
                return self.one(P("Requests go on to port {0} of the program", s), *at)
        if key == "selector" and ctx == "kube.spec":
            return self.head(P("It picks the copies that match this"), v, *at, "")
        return False

    def playbook(self, ctx, key, name, v, s, at):
        if key == "become" and v.bare and v.type == "bool":
            return self.one(P("Do this with administrator rights") if v.text.lower() == "true" else P("Do this without administrator rights"), *at)
        if ctx == "playbook.play":
            if key == "hosts" and texts(v):
                return self.one(P("Do this on the machines {0}", few([q(t) for t in texts(v)])), *at)
            if key in ("tasks", "pre_tasks", "post_tasks", "handlers") and v.kind == "list":
                title = {"tasks": "The tasks, one after the other", "pre_tasks": "Tasks done before everything else", "post_tasks": "Tasks done after everything else",
                         "handlers": "Handlers: tasks done only when another task asks for them"}[key]
                return self.head(P(title), v, *at, "playbook.tasks")
            if key == "roles" and v.kind == "list" and texts(v):
                return self.head(P("Use these ready-made roles"), v, *at, "playbook.roles")
        elif ctx in ("playbook.task", "playbook.module"):
            if key == "when" and texts(v):
                given = [code(t, 160) for t in texts(v)]
                return self.one(P("Only when {0}", listed(given)), *at)
            if key == "loop" or key.startswith("with_"):
                if key in ("loop", "with_items"):
                    if s is not None:
                        return self.one(P("Do it once for each entry of {0}", q(s)), *at)
                    return self.head(P("Do it once for each of these"), v, *at, "")
                return False
            if key == "notify" and texts(v):
                return self.one(P("If this changed something, later run the handler {0}", few([q(t) for t in texts(v)])), *at)
            if key == "register" and s is not None:
                return self.one(P("Keep the result, called {0}", s), *at)
            if key in ("block", "rescue", "always") and v.kind == "list":
                title = {"block": "Do these tasks as one group", "rescue": "If one of those tasks fails, do these", "always": "Whatever happened above, finish with these steps"}[key]
                return self.head(P(title), v, *at, "playbook.tasks")
            if ctx == "playbook.module" and key not in TASK_WORDS:
                if key in ("shell", "command", "ansible.builtin.shell", "ansible.builtin.command") and s is not None:
                    return self.one(P("Run the command {0}", code(s, 160)), *at)
                if v.kind == "none" and not v.anchor and not v.tag:
                    return self.one(P("Use the module {0}", name), *at)
                if v.kind == "map" and v.parts:
                    return self.head(P("Use the module {0} with these settings", name), v, *at, "")
                if v.kind == "text":
                    return self.one(P("Use the module {0} with {1}", name, said(v)), *at)
        return False

    def openapi(self, ctx, key, name, v, s, at):
        if ctx == "openapi" and key in ("openapi", "swagger") and v.kind == "text":
            return self.one(P("This describes a web interface, in OpenAPI version {0}", v.text), *at)
        if ctx == "openapi" and key == "paths":
            return self.head(P("The addresses it answers"), v, *at, "openapi.paths")
        if ctx == "openapi.paths" and key.startswith("/"):
            return self.head(P("The address {0}", q(key)), v, *at, "openapi.path")
        if ctx == "openapi.path" and key in ("get", "put", "post", "delete", "patch", "head", "options"):
            return self.head(P("What a {0} request does", key.upper()), v, *at, "openapi.operation")
        if ctx == "openapi.operation" and key == "responses":
            return self.head(P("The possible answers"), v, *at, "openapi.responses")
        if ctx == "openapi.responses" and re.fullmatch(r"\d\d\d|default", key):
            return self.head(P("The answer with the code {0}", key), v, *at, "")
        return False

    def special_item(self, ctx, i, v, depth):
        at = (v.first, v.last, depth)
        s = v.text if v.simple else None
        if ctx == "workflow.schedule" and v.kind == "map" and len(v.parts) == 1 and not v.anchor and not v.tag:
            time = v.get("cron")
            return time is not None and time.simple and self.one(P("At the times given by the schedule {0}", q(time.text)), *at)
        if ctx == "workflow.steps" and v.kind == "map" and v.parts:
            title = v.get("name")
            named = title is not None and title.simple
            self.add(marked(P("Step {0}, called {1}", i, q(title.text)) if named else P("Step {0}", i), v), *at, v.parts[0][2])
            for key, value, first, last in v.parts:
                if not (named and value is title):
                    self.entry(key, value, first, last, depth + 1, "workflow.step")
                else:
                    self.r.cover(first, last)
            return True
        if ctx == "compose.ports" and s is not None:
            found = port(s)
            return found is not None and self.one(found, *at)
        if ctx == "compose.volumes" and s is not None:
            found = volume(s)
            return found is not None and self.one(found, *at)
        if ctx == "compose.environment" and s is not None:
            name, eq, value = s.partition("=")
            if not re.fullmatch(r"[\w.-]+", name):
                return False
            return self.one(P("The system setting {0} is set to {1}", name, q(value)) if eq else P("The system setting {0} is passed on from this computer", name), *at)
        if ctx in ("kube.containers", "kube.ports", "kube.serviceports") and v.kind == "map" and v.parts:
            title = P("Container {0}", i) if ctx == "kube.containers" else P("Entry {0}", i)
            self.group(a_group(title, v, self.r), v, *at, {"kube.containers": "kube.container", "kube.ports": "kube.port", "kube.serviceports": "kube.serviceport"}[ctx])
            return True
        if ctx == "playbook.tasks" and v.kind == "map" and v.parts:
            self.task(i, v, depth)
            return True
        if ctx == "playbook.roles" and s is not None:
            return self.one(P("Use the role {0}", q(s)), *at)
        return False

    def task(self, i, v, depth):
        title = v.get("name")
        named = title is not None and title.simple
        self.add(marked(P("Task {0}, called {1}", i, q(title.text)) if named else P("Task {0}", i), v), v.first, v.last, depth, v.parts[0][2])
        work = [k for k, _, _, _ in v.parts if k.kind == "text" and k.text not in TASK_WORDS and not k.text.startswith("with_") and k.text != "<<"]
        for key, value, first, last in v.parts:
            if named and value is title:
                self.r.cover(first, last)
            else:
                self.entry(key, value, first, last, depth + 1, "playbook.module" if len(work) == 1 else "playbook.task")

    # ---- Sections ----
    def section(self, name, about, first, last, make):
        self.rows, self.calls, self.name = [], [], str(name)
        make()
        steps = Steps(self.r, "")
        steps.rows = self.rows
        record = self.r.section(name, first, last, steps, about)
        record["marks_used"] = self.calls
        comment = self.comment(first)
        if comment:
            record["summary"], record["purpose"] = comment, dict(text=comment, basis="Comment", line=first)
        return record

    def comment(self, first):
        found, n = [], first - 2
        while n >= 0 and len(found) < 4 and self.r.code[n].startswith("#"):
            found.append(self.r.code[n].lstrip("#").strip())
            n -= 1
        return " ".join(t for t in reversed(found) if any(c.isalnum() for c in t))[:300]

    def parts(self, top, kind, number):
        """The sections of one document: (name, what it is about, first, last, function that adds its rows)."""
        if number:
            label = P("Document {0}", number)
            if kind == "kube":
                title = top.get("metadata") and top.get("metadata").get("name")
                what = top.get("kind").text + (f" {title.text}" if title is not None and title.simple else "")
                label = P("Document {0}: {1}", number, what)
            about = marked(a_group(label, top, self.r), top) if top.kind in ("map", "list") and top.parts else P("The file holds {0}", said(top))
            return [(label, about, top.first, top.last, lambda: self.whole(top, kind))]
        if top.kind == "map" and top.parts and not top.anchor and not top.tag:
            out = []
            jobs = {"workflow": ("jobs", "The job {0}", "workflow.job"), "compose": ("services", "The service {0}", "compose.service")}.get(kind)
            for key, value, first, last in top.parts:
                if jobs and key.kind == "text" and key.text == jobs[0]:
                    count = len(value.parts)
                    out.append((key.text, a_group(key.text, value, self.r), first, max(first, value.parts[0][2] - 1), lambda k=key.text, v=value, a=first: self.add(a_group(k, v, self.r), a, max(a, v.parts[0][2] - 1), 0)))
                    for k, v, a, b in value.parts:
                        title = P(jobs[1], key_words(k))
                        out.append((title, a_group(title, v, self.r) if v.kind == "map" and v.parts else title, a, b, lambda k=k, v=v, a=a, b=b, t=title, c=jobs[2]: self.job(t, k, v, a, b, c)))
                    continue
                name = key_words(key) if key.kind not in ("map", "list") else P("the key {0}", code(self.r.code[key.first - 1].strip().lstrip("? ")))
                name = name if name is not None else code(self.r.code[first - 1])
                about = a_group(name, value, self.r) if value.kind in ("map", "list") and value.parts else name if value.kind == "bad" else P("{0} is set to {1}", name, said(value))
                out.append((name, about, first, last, lambda k=key, v=value, a=first, b=last: self.entry(k, v, a, b, 0, kind)))
            return out
        if top.kind == "list" and top.parts and not top.anchor and not top.tag:
            out = []
            for i, value in enumerate(top.parts, 1):
                name = P("Entry {0}", i)
                about = a_group(name, value, self.r) if value.kind in ("map", "list") and value.parts else name
                if kind == "playbook":
                    hosts = value.get("hosts")
                    if hosts is not None and texts(hosts):
                        name = P("Play {0}: {1}", i, ", ".join(texts(hosts)))
                        about = P("Do this on the machines {0}", few([q(t) for t in texts(hosts)]))
                    out.append((name, about, value.first, value.last, lambda i=i, v=value: self.play(i, v)))
                else:
                    out.append((name, about, value.first, value.last, lambda i=i, v=value: self.item(i, v, 0, "")))
            return out
        name = P("Rest of the file")
        return [(name, P("what the file holds"), top.first, top.last, lambda: self.whole(top, kind))]

    def whole(self, top, kind):
        self.note_mark(top)
        if top.kind == "bad":
            self.unread(top.first, top.last, 0)
        elif top.kind == "map" and top.parts:
            if top.anchor or top.tag:
                self.add(marked(a_group(P("the whole file"), top), top), top.first, top.first, 0)
            self.inside(top, 0, kind)
        elif top.kind == "list" and top.parts:
            if top.anchor or top.tag:
                self.add(marked(a_group(P("the whole file"), top), top), top.first, top.first, 0)
            for i, value in enumerate(top.parts, 1):
                self.play(i, value) if kind == "playbook" else self.item(i, value, 0, "")
        elif top.kind != "none" or top.anchor or top.tag:
            self.add(P("The file holds {0}", said(top)), top.first, top.last, 0)

    def play(self, i, v):
        self.note_mark(v)
        if v.kind != "map" or not v.parts:
            return self.item(i, v, 0, "")
        self.add(marked(P("Play {0}", i), v), v.first, v.last, 0, v.parts[0][2] - 1 if v.parts[0][2] > v.first else v.first)
        self.inside(v, 1, "playbook.play")

    def job(self, title, key, v, first, last, ctx):
        self.note_mark(key)
        self.note_mark(v)
        if v.kind == "bad":
            self.unread(first, last, 0)
        elif v.kind == "map" and v.parts:
            self.group(a_group(title, v, self.r), v, first, last, 0, ctx)
        else:
            self.add(P("{0} is set to {1}", title, said(v)), first, last, 0)

    def whole_template(self, tops):
        """A template is one part, so that its conditions stand between the lines they govern."""

        def rows():
            for i, top in enumerate(tops, 1):
                if len(tops) > 1 and top.kind in ("map", "list") and top.parts:
                    self.add(a_group(P("Document {0}", i), top, self.r), top.first, top.first, 0)
                self.whole(top, kind_of(top))

        self.section(P("The whole template"), P("a file that is filled in before it is read"), 1, len(self.r.code), rows)

    def build(self, sections):
        size = max(1, -(-len(sections) // MOST))
        made = []
        for i in range(0, len(sections), size):
            group = sections[i : i + size]
            name, about, first, _, _ = group[0]
            last = max(s[3] for s in group)
            if len(group) > 1:
                about = P("{0} parts that follow each other", len(group))
                name = P("{0} and {1} more", name, len(group) - 1)
            made.append(self.section(name, about, first, max(first, last), lambda g=group: [s[4]() for s in g]))
        # An alias leads to the section with its mark; a job or service to the one it waits for.
        names = {f["name"] for f in made}
        for f in made:
            seen = set()
            for target, line in f.pop("marks_used"):
                to = self.marks.get(target, str(target))
                if to in names and to != f["name"] and to not in seen:
                    seen.add(to)
                    f["calls"].append(dict(name=str(target), line=line, usr=None, wanted=[to], args=0))


# ---- Reading the file ----
FINISHED = re.compile(rb"""[\w.-]+:[ ]+[^\s|>&!*{\[\"'#][^#\n]*""")


def chunks(data):
    """Byte ranges that each begin with a line that is not indented: what a bad line spoils stays inside one.
    The third value tells whether the range can belong there: a list entry behind a finished "key: value" cannot."""
    starts, listing, stray, before = [0], None, set(), b""
    for m in re.finditer(rb"(?m)^(?![ \t#\n\]\}])[^\n]+", data):
        line = m[0]
        entry = line == b"-" or line.startswith(b"- ")
        if line.startswith((b"---", b"%", b"...")):
            listing = None
        elif listing is None:
            listing = entry  # an entry under a key may stand without indent; only a list at the top is split at entries
        elif entry and not listing:
            if starts[-1] not in stray and (not FINISHED.fullmatch(before) or data[starts[-1] : m.start()].count(b"\n") != 1):
                continue
            stray.add(m.start())
        before = line
        if m.start() > starts[-1]:
            starts.append(m.start())
    return [(a, b, a not in stray) for a, b in zip(starts, starts[1:] + [len(data)])]


def too_deep(code):
    """Whether lines are indented in more steps than the parser can hold: beyond about 250 it brings the program down."""
    open_ = [0]
    for line in code:
        text = line.lstrip(" ")
        if not text or text[0] == "#":
            continue
        column = len(line) - len(text)
        while open_[-1] > column:
            open_.pop()
        if column > open_[-1]:
            open_.append(column)
        while text.startswith(("- ", "? ")):  # each mark at the start of a line opens one more step
            rest = text[1:].lstrip(" ")
            column += len(text) - len(rest)
            text = rest
            open_.append(column)
        if len(open_) > 200:
            return True
    return False


def block_lines(code_):
    """{line: indent of its header} for the lines inside texts after | or >."""
    found, indent = {}, None
    for n, line in enumerate(code_, 1):
        text = line.lstrip(" ")
        if indent is not None:
            if not text or len(line) - len(text) > indent or text.startswith("{{"):
                found[n] = indent
                continue
            indent = None
        if text[:1] != "#" and BLOCK_HEAD.search(line):
            key = re.match(r"[ \-]*", line)[0]  # behind "- key: |" the text is indented more than the key
            indent = len(line) - len(text) if line[len(key) :][:1] in ("|", ">") else len(key)
    return found


def expression(text):
    return code(text, 300)


def output(inner):
    """The words for a mark that writes something, and by how many spaces it is moved in."""
    moved = re.search(r"\|\s*n?indent\s+(\d+)\s*$", inner)
    plain = inner[: moved.start()].strip() if moved else inner
    named = re.fullmatch(r'(?:include|template)\s+"([^"]*)"(?:\s+[.$])?', plain)
    written = re.fullmatch(r"toYaml\s+([.$][\w.]*)", plain)
    if named:
        words_ = P("When the template is filled in, put the template named {0} here", q(named[1]))
    elif written:
        words_ = P("When the template is filled in, put {0} here, written as YAML", expression(written[1]))
    else:
        words_ = P("When the template is filled in, put here what {0} gives", expression(plain))
    return words_, int(moved[1]) if moved else None


def mark_words(word, rest, opener, upto, start):
    """The words for one mark of a template. `opener` is the kind of part it opens or belongs to, `upto` the line of
    the next else or end, `start` the line where the part begins."""
    if word == "end":
        return P("End of the part of the template that starts at line {0}", start)
    if word == "else":
        more = re.match(r"(if|with)\s+(.*)", rest, re.S)
        if more and more[1] == "if":
            return P("Otherwise, keep the lines before line {0} only if {1} is on or has a value", upto, expression(more[2]))
        if more:
            return P("Otherwise, keep the lines before line {0} only if {1} has a value, which a dot stands for there", upto, expression(more[2]))
        if rest:
            return None
        return P("If there was nothing to repeat for, keep the lines before line {0} instead", upto) if opener == "range" else P("Otherwise, keep the lines before line {0}", upto)
    if word == "if":
        return P("When the template is filled in, keep the lines before line {0} only if {1} is on or has a value", upto, expression(rest))
    if word == "with":
        return P("When the template is filled in, keep the lines before line {0} only if {1} has a value, which a dot stands for there", upto, expression(rest))
    if word == "range":
        names = re.fullmatch(r"(\$\w*(?:\s*,\s*\$\w*)?)\s*:=\s*(.+)", rest, re.S)
        if names:
            return P("When the template is filled in, repeat the lines before line {0} for each entry of {1}, named {2}", upto, expression(names[2]), names[1])
        return P("When the template is filled in, repeat the lines before line {0} for each entry of {1}", upto, expression(rest))
    name = re.match(r'"([^"]*)"', rest)
    if not name:
        return None
    if word == "define":
        return P("The lines before line {0} are a template named {1}, used only where it is asked for", upto, q(name[1]))
    return P("The lines before line {0} are a template named {1}, used here unless another one has that name", upto, q(name[1]))


def template(reading):
    """A file that is filled in before it is read, such as a Helm template. Its marks are given their own rows and
    taken out of what the parser gets. None: it is no such file; b"": its marks do not add up."""
    data = reading.data
    if b"{{" not in data:
        return None
    lines = data.split(b"\n")
    blocks = block_lines(reading.code)
    if not any(n not in blocks and SIGN.match(line.lstrip()) for n, line in enumerate(lines, 1)):
        return None
    found, at, row_ = [], 0, 1
    for m in ACTION.finditer(data):
        row_ += data.count(b"\n", at, m.start())
        at = m.start()
        inner = m[0][2:-2].decode("utf-8", "replace")
        inner = re.sub(r"^-(?=\s)|(?<=\s)-$", "", inner).strip()
        word = "/*" if inner.startswith("/*") else re.match(r"\S*", inner)[0]
        found.append(dict(a=m.start(), b=m.end(), first=row_, last=row_ + m[0].count(b"\n"), word=word, inner=inner, rest=inner[len(word) :].strip()))
    # Each if, with, range, define and block must have its end.
    open_, wrong = [], None
    for x in found:
        if x["word"] in ("if", "with", "range", "define", "block"):
            open_.append([x])
        elif x["word"] == "else" and open_ and open_[-1][0]["word"] in ("if", "with", "range"):
            open_[-1].append(x)
        elif x["word"] == "end" and open_:
            chain = open_.pop() + [x]
            for one, after in zip(chain, chain[1:]):
                one["upto"] = after["first"]
            for one in chain:
                one["start"], one["opener"], one["end"] = chain[0]["first"], chain[0]["word"], x["first"]
        elif x["word"] in ("else", "end"):
            wrong = wrong or x["first"]
    left = bytearray(data)
    for m in found:
        left[m["a"] : m["b"]] = re.sub(rb"[^\n]", b" ", data[m["a"] : m["b"]])
    left = bytes(left).split(b"\n")
    starts = [0]  # where each line begins
    for line in lines:
        starts.append(starts[-1] + len(line) + 1)
    if wrong or open_:
        reading.spare += [n for n, line in enumerate(left, 1) if line.strip()[:1] not in (b"", b"#")]
        reading.spare += [n for x in found if x["word"] != "/*" for n in range(x["first"], x["last"] + 1)]
        reading.trouble.append(wrong or open_[0][0]["first"])
        return b""
    out, aside = bytearray(data), set()
    for x in found:
        span_ = range(x["first"], x["last"] + 1)
        alone = all(left[n - 1].strip()[:1] in (b"", b"#") for n in span_)
        control = "start" in x
        assigned = re.match(r"(\$\w*)\s*(:?=)\s*(.+)", x["inner"], re.S)
        head = lines[x["first"] - 1]
        begins = head.lstrip().startswith(b"{{") and x["a"] == data.find(b"{{", starts[x["first"] - 1])
        blank = lambda fill: re.sub(rb"[^\n]", fill, data[x["a"] : x["b"]])
        if x["word"] == "/*":
            out[x["a"] : x["b"]] = blank(b" ")
            if alone:
                reading.quiet.update(span_)
            continue
        inside_text = x["first"] in blocks and len(head) - len(head.lstrip(b" ")) > blocks[x["first"]]
        if inside_text and not control and not assigned:
            continue  # part of a text: it is quoted with it
        if control and x["start"] == x["end"]:
            if alone or begins:
                aside.add(x["first"])
            else:
                out[x["a"] : x["b"]] = blank(b"_")
            continue
        if not alone and not control:
            out[x["a"] : x["b"]] = blank(b"_")
            continue
        moved = None
        if control:
            words_ = mark_words(x["word"], x["rest"], x["opener"], x.get("upto"), x["start"])
        elif assigned:
            words_ = P("When the template is filled in, remember {0} as {1}" if assigned[2] == ":=" else "When the template is filled in, change {0} to {1}", assigned[1], expression(assigned[3]))
        elif x["word"] == "fail":
            words_ = P("When the template is filled in, stop with the error {0}", expression(x["rest"]))
        elif x["word"] in ("", "break", "continue"):
            words_ = None
        else:
            words_, moved = output(x["inner"])
            # The column where the written lines begin, when the mark says it.
            if moved is not None and not re.search(r"\bnindent\b", x["inner"]):
                moved = None if head.lstrip().startswith(b"{{-") else moved + len(head) - len(head.lstrip(b" "))
            reading.inserts[x["first"]] = moved
        out[x["a"] : x["b"]] = blank(b" ")
        if words_ is None:
            aside.update(span_)
            continue
        reading.pending.append((x["first"], x["last"], words_))
        reading.spare += span_
        if alone:
            reading.marks.update(span_)
    for n in aside:
        reading.spare.append(n)
        reading.trouble.append(n)
    result = bytes(out).split(b"\n")
    for n in aside | reading.quiet | reading.marks:
        result[n - 1] = b""
    # Blank lines keep their length: the places of everything behind them must stay.
    return b"\n".join(line if len(line) == len(lines[i]) else b" " * len(lines[i]) for i, line in enumerate(result))


def trees(reading, parser):
    """The parser's trees: one for the file, or one for each top-level part when the file holds something unreadable."""
    data = reading.data if reading.filled is None else reading.filled
    root = parser.parse(data).root_node
    if not root.has_error:
        return [root]
    # Templates such as Helm's are not YAML: lines that hold only template marks are set aside, marks inside a line
    # are given the shape of a word. What is shown still comes from the file itself.
    if b"{{" in data and reading.filled is None:
        lines = data.split(b"\n")
        for i, line in enumerate(lines):
            if TEMPLATE_LINE.fullmatch(line):
                lines[i] = b" " * len(line)
                reading.spare.append(i + 1)
                reading.trouble.append(i + 1)
            else:
                lines[i] = TEMPLATE.sub(lambda m: b"_" * len(m[0]), line)
        data = b"\n".join(lines)
        root = parser.parse(data).root_node
        if not root.has_error:
            return [root]
    from tree_sitter import Range

    found, row, seen = [], 0, 0
    for a, b, fits in chunks(data):
        row += data.count(b"\n", seen, a)
        seen = a
        if not fits:
            reading.trouble.append(row + 1)  # no tree covers it, so analyze_code.py marks its lines
            continue
        end = data.count(b"\n", a, b)
        column = b - (data.rfind(b"\n", a, b) + 1 or a)
        parser.included_ranges = [Range((row, 0), (row + end, column), a, b)]
        found.append(parser.parse(data).root_node)
    parser.included_ranges = None
    return found


def parse(reading):
    from tree_sitter import Parser

    if too_deep(reading.code):
        raise RecursionError  # analyze_code.py says that the file is nested too deeply
    parser = Parser(grammars.load("yaml"))
    yaml, convert = Yaml(reading), Convert(reading)
    documents = []  # [values at the top of one document]
    reading.marks, reading.quiet, reading.inserts, reading.pending, reading.spare_known = set(), set(), {}, [], (0, set())
    reading.filled = template(reading)
    if reading.filled == b"":
        return dict(words=[])
    roots = trees(reading, parser)
    for root in roots:
        reading.roots.append((root, None))
        if root.type != "stream":
            continue
        for n in root.named_children:
            if n.type != "document":
                continue
            marker = n.children and n.children[0].type in ("---", "yaml_directive", "tag_directive", "reserved_directive")
            if marker or not documents:
                documents.append([])
                convert.anchors = set()
            for c in n.named_children:
                if c.type == "yaml_directive":
                    reading.note(*reading.span(c), P("The file says it is written in YAML version {0}", " ".join(reading.text(c).split()[1:2])))
                elif c.type == "tag_directive":
                    words_ = reading.text(c).split()
                    reading.note(*reading.span(c), P("In tags, {0} is short for {1}", q(words_[1]), q(words_[2])) if len(words_) > 2 else P("Not explained: {0}", code(reading.text(c))))
                elif c.type in ("block_node", "flow_node") and not c.has_error:
                    value = convert.value(c)
                    # A lone word cut out of a damaged file is a scrap, not what the file holds.
                    if len(roots) == 1 or value.kind in ("map", "list"):
                        documents[-1].append(value)
    # The chunks of a damaged file are one group or list again.
    tops = []
    for found in documents:
        if not found:
            continue
        top = found[0]
        for more in found[1:]:
            if more.kind == top.kind and top.kind in ("map", "list"):
                top.parts += more.parts
                top.last = more.last
            else:
                tops.append(top)
                top = more
        tops.append(top)
    if reading.filled is not None:
        yaml.whole_template(tops)
        for first, last, words_ in reading.pending:
            reading.note(first, last, words_)
        return dict(words=["true", "false", "null"])
    sections = []
    for i, top in enumerate(tops, 1):
        sections += yaml.parts(top, kind_of(top), i if len(tops) > 1 else 0)
    yaml.build(sections)
    return dict(words=["true", "false", "null"])
