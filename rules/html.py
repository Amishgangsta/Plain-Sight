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
"""HTML: what a page says about itself, what it shows, and what its forms, scripts and styles do. Scripts are explained
with the rules for TypeScript, styles with those for CSS; both are read in place, so every line keeps its number."""
import html as entities
import json, re
from bisect import bisect_left
import grammars
from analyze_code import Rules, Steps
from phrases import P, Phrase, code, few, listed, one_line, set_to
from rules import css
from rules.css import TAGS
from rules.typescript import TypeScript

# Words inside running text. One with settings of its own still gets a line.
INLINE = set("abbr b bdi bdo big br cite code data del dfn em font i ins kbd mark q rp rt ruby s samp small span strong strike sub sup time tt u var wbr center nobr".split())
CODE_TYPES = {"", "module", "text/javascript", "application/javascript", "application/x-javascript", "text/ecmascript", "application/ecmascript", "text/babel", "text/jsx", "text/typescript", "javascript"}
TEMPLATE_TYPES = {"text/template", "text/html", "text/x-template", "text/x-handlebars", "text/x-handlebars-template", "text/ng-template", "x-tmpl-mustache", "text/x-jquery-tmpl"}
MORE_TAGS = {
    "address": "contact details", "area": "a clickable part of a picture", "bdi": "a piece of text", "cite": "the title of a work", "col": "a table column", "colgroup": "a group of table columns", "data": "a value",
    "datalist": "a list of suggestions", "del": "removed text", "dfn": "a term being explained", "embed": "embedded content", "hgroup": "a heading with its subtitle", "ins": "added text", "map": "the clickable parts of a picture",
    "mark": "highlighted text", "math": "a formula", "menu": "a list of commands", "meter": "a measuring bar", "noscript": "what appears when scripts are switched off", "object": "embedded content", "optgroup": "a group of choices",
    "output": "a result", "picture": "a picture with several versions", "progress": "a progress bar", "q": "a short quotation", "ruby": "text with reading help", "s": "text that no longer applies", "samp": "sample output",
    "search": "a search part", "slot": "a place filled in from outside", "sub": "lowered text", "sup": "raised text", "template": "a part kept for scripts, not shown", "time": "a date or time", "u": "marked text", "var": "a variable name",
    "option": "a choice", "source": "a version of the file", "track": "subtitles or other text for a player", "param": "a setting for embedded content", "wbr": "a place where the line may break",
    "center": "centered text", "font": "a piece of text", "frameset": "a page split into frames", "frame": "a frame", "marquee": "moving text", "tt": "text in typewriter letters", "big": "larger text", "strike": "text that no longer applies",
}
FIELDS = {
    "text": "a text field", "email": "a field for an email address", "password": "a password field", "checkbox": "a box to tick", "radio": "a choice of which only one can be picked", "submit": "a button that sends the form",
    "reset": "a button that clears the form", "button": "a button", "file": "a field to pick a file", "hidden": "a value that is not shown", "number": "a number field", "date": "a date field", "time": "a time field",
    "datetime-local": "a field for a date and time", "month": "a field for a month", "week": "a field for a week", "range": "a slider", "color": "a color picker", "search": "a search field", "tel": "a field for a phone number",
    "url": "a field for a web address", "image": "a picture that sends the form",
}
EVENTS = {
    "click": "When it is clicked", "dblclick": "When it is double-clicked", "change": "When its value has changed", "input": "While something is typed or changed in it", "submit": "When the form is sent", "reset": "When the form is cleared",
    "load": "When it has loaded", "unload": "When the page is left", "beforeunload": "Before the page is left", "error": "When it could not be loaded", "focus": "When it is selected", "blur": "When it is no longer selected",
    "keydown": "When a key is pressed", "keyup": "When a key is let go", "keypress": "When a key is pressed", "mouseover": "When the mouse moves onto it", "mouseenter": "When the mouse moves onto it",
    "mouseout": "When the mouse leaves it", "mouseleave": "When the mouse leaves it", "mousedown": "When the mouse button is pressed on it", "mouseup": "When the mouse button is let go on it", "mousemove": "While the mouse moves over it",
    "scroll": "When it is scrolled", "resize": "When the window changes size", "toggle": "When it is opened or closed", "contextmenu": "When it is right-clicked", "drop": "When something is dropped on it",
}
PARTS = set("header nav main section article aside footer form table dialog".split())
SHAPES = set("path rect circle ellipse line polyline polygon use image".split())
LONG = 160


def said(text):
    """Text of the page, in quotation marks."""
    text = one_line(text, LONG)
    return "“" + text + "”" if '"' in text else '"' + text + '"'


def begin(p):
    """The same words with a capital letter, wherever the first word comes from."""
    if p.key.startswith("{0}") and p.parts and isinstance(p.parts[0], Phrase):
        return P(p.key, begin(p.parts[0]), *p.parts[1:])
    return P(p.key[:1].upper() + p.key[1:], *p.parts)


class Html(Rules):
    def __init__(self, reading, data):
        super().__init__(reading)
        self.data = data  # what the parsers get: like the file, but without marks filled in by a server
        self.code = TypeScript(reading)
        self.code.cut = False
        self.css = css.Css(reading)
        self.weights, self.scripts, self.styles, self.waiting = {}, [], [], set()
        self.calls = []

    # ---- Looking at elements ----
    def tag(self, n):
        return next((c for c in n.named_children if c.type in ("start_tag", "self_closing_tag")), None)

    def whole(self, n):
        """First and last line of an element, without the blank space the parser counts with it."""
        last = n.children[-1] if n.type == "element" and n.children else n
        return self.r.span(n)[0], max(self.r.span(n)[0], self.r.span(last)[1]) if last.type in ("start_tag", "self_closing_tag", "end_tag") else self.r.span(n)[1]

    def name(self, n):
        tag = self.tag(n)
        return self.text(tag.named_children[0]).lower() if tag is not None and tag.named_children else ""

    def settings(self, n):
        """{name: value or None} of an element, and where each stands."""
        found, places = {}, {}
        for a in (self.tag(n) or n).named_children:
            if a.type == "attribute" and a.named_children:
                key = self.text(a.named_children[0]).lower()
                value = a.named_children[1] if len(a.named_children) > 1 else None
                if value is not None and value.type == "quoted_attribute_value":
                    inner = value.named_children
                    found[key], places[key] = entities.unescape(self.text(inner[0])) if inner else "", inner[0] if inner else value
                else:
                    found[key], places[key] = entities.unescape(self.text(value)) if value is not None else None, value or a
        return found, places

    def within(self, n):
        """What stands inside an element."""
        if n.type in ("script_element", "style_element"):
            return []
        return [c for c in self.kids(n) if c.type not in ("start_tag", "end_tag", "self_closing_tag") and not (c.type == "text" and not self.text(c).strip())]

    def weigh(self, root):
        """How many elements each element holds, itself included."""
        order, stack = [], [root]
        while stack:
            n = stack.pop()
            order.append(n)
            stack.extend(c for c in n.named_children if c.type in ("element", "script_element", "style_element", "ERROR"))
        for n in reversed(order):
            self.weights[n.id] = 1 + sum(self.weights.get(c.id, 0) for c in n.named_children)

    def quiet(self, n):
        """Whether an element is only words inside the text around it."""
        return n.type == "element" and self.name(n) in INLINE and not self.settings(n)[0] and all(c.type in ("text", "entity") or self.quiet(c) for c in self.within(n))

    def running(self, n):
        """The text of an element, without what gets lines of its own."""
        parts, last = [], None
        for c in self.within(n):
            words = entities.unescape(self.text(c)) if c.type in ("text", "entity") else self.running(c) if self.is_inline(c) else None
            if words is None:
                continue
            if last is not None and self.data[last : c.start_byte].isspace():
                parts.append(" ")
            parts.append(words)
            last = c.end_byte
        return " ".join("".join(parts).split())

    def is_inline(self, n):
        return n.type == "element" and (self.name(n) in INLINE or self.name(n) in ("a", "label"))

    # ---- Words for an element ----
    def about(self, n):
        """An element in words, with every setting it has."""
        name = self.name(n)
        a, _ = self.settings(n)
        used = {"class", "id", "style", *(k for k in a if k.startswith("on") and k[2:] in EVENTS)}

        def take(key):
            used.add(key)
            return a.get(key)

        extra = []

        def also(key, words):
            if a.get(key):
                extra.append(P(words, take(key)))

        if name == "a":
            to = take("href")
            if to is None:
                text = P("a link without an address")
            elif to.startswith("#"):
                text = P("a link to the part {0} of this page", to[1:]) if len(to) > 1 else P("a link to the top of this page")
            elif to.lower().startswith("mailto:"):
                text = P("a link that writes an email to {0}", to[7:])
            elif to.lower().startswith("tel:"):
                text = P("a link that calls {0}", to[4:])
            elif to.lower().startswith("javascript:"):
                text = P("a link that runs {0}", code(to[11:]))
            else:
                text = P("a link to {0}", one_line(to, 120))
            if "download" in a:
                take("download")
                extra.append(P("which is saved as a file"))
            if a.get("target") == "_blank":
                take("target")
                extra.append(P("opened in a new tab"))
        elif name == "img":
            text = P("the picture {0}", one_line(take("src") or "?", 120))
            if a.get("alt"):
                extra.append(P("described as {0}", said(take("alt"))))
            elif "alt" in a:
                take("alt")
                extra.append(P("only for decoration"))
        elif name == "input":
            kind = (take("type") or "text").lower()
            text = P(FIELDS[kind]) if kind in FIELDS else P("an input field of the kind {0}", kind)
        elif name == "button":
            kind = (take("type") or "").lower()
            text = P(FIELDS[kind if kind in ("submit", "reset") else "button"])
        elif name == "form":
            text = P("a form")
            also("action", "sent to {0}")
            also("method", "with the method {0}")
        elif name == "label":
            text = P("the label of {0}", take("for")) if a.get("for") else P("a label")
        elif name in ("iframe", "frame", "embed") and a.get("src"):
            text = P("the page {0} inside this page", one_line(take("src"), 120))
        elif name in ("video", "audio", "source", "track") and a.get("src"):
            text = P({"video": "the video {0}", "audio": "the sound {0}", "source": "the file {0}", "track": "the subtitles or other text in {0}"}[name], one_line(take("src"), 120))
        elif name == "br":
            text = P("a line break")
        elif name in TAGS:
            text = P(TAGS[name][0])
        elif name in MORE_TAGS:
            text = P(MORE_TAGS[name])
        elif "-" in name:
            text = P("the custom element {0}", name)
        else:
            text = P("the element {0}", name or "?")
        if name in ("input", "select", "textarea", "button", "output", "option"):
            also("name", "sent under the name {0}")
            if a.get("value"):
                extra.append(P("with the value {0}", said(take("value"))))
        for key, words in (("placeholder", "with the hint {0}"), ("title", "with the tip {0}"), ("aria-label", "read aloud as {0}")):
            if a.get(key):
                extra.append(P(words, said(take(key))))
        also("role", "used as {0}")
        for key, words in (("required", "must be filled in"), ("disabled", "switched off"), ("checked", "already ticked"), ("selected", "already chosen"), ("readonly", "cannot be changed"), ("multiple", "more than one is possible"),
                           ("hidden", "hidden at first"), ("open", "open at first"), ("autofocus", "selected when the page opens"), ("controls", "with buttons to play and stop"), ("autoplay", "starts by itself"), ("loop", "starts again at the end"), ("muted", "without sound")):
            if key in a:
                take(key)
                extra.append(P(words))
        if a.get("class"):
            classes = a["class"].split()
            extra.append(P("with the class {0}" if len(classes) == 1 else "with the classes {0}", ", ".join(classes)))
        if a.get("id"):
            extra.append(P("with the id {0}", a["id"]))
        rest = [set_to(k, said(v) if v else P("nothing")) if v is not None else k for k, v in a.items() if k not in used and k != "/"]
        if rest:
            extra.append(P("with {0}", few(rest, 8)))
        for e in extra:
            text = P("{0}, {1}", text, e)
        return text

    # ---- What the page shows ----
    def show(self, n, steps):
        """The lines of the explanation for something on the page."""
        if n.is_error:
            return self.broken(n, steps)
        if n.type in ("text", "entity"):
            return steps.add("Show", P("The text {0}", said(entities.unescape(self.text(n)))), n)
        if n.type == "script_element":
            return self.script(n, steps)
        if n.type == "style_element":
            return self.style(n, steps)
        if n.type == "erroneous_end_tag":
            return steps.add("Show", P("The end mark {0} closes nothing", code(self.text(n))), n)
        if n.type == "doctype":
            return steps.add("Setting", P("This is a page in today's HTML") if re.fullmatch(r"<!doctype\s+html\s*>", self.text(n), re.I) else P("This page follows an older standard: {0}", code(self.text(n), 120)), n)
        if n.type != "element":
            return steps.unknown(n)
        name = self.name(n)
        head = getattr(self, "head_" + name, None)
        if head:
            return head(n, steps)
        if n.id in self.waiting:
            return steps.rows.append(self.pointer("Show", n, P("{0}, explained on its own", begin(self.about(n))), steps))
        own = self.tag(n)
        first = self.r.span(own)
        if name == "svg":
            return self.drawing(n, steps)
        inside = self.within(n)
        words = self.running(n) if any(c.type in ("text", "entity") for c in inside) or inside and all(self.is_inline(c) for c in inside) else ""
        about = begin(self.about(n))
        if name == "tr" and self.plain_row(n):
            cells = [self.running(c) for c in inside]
            self.r.cover(*self.r.span(n))
            return steps.add("Show", P("{0}: {1}", about, " | ".join(c or "–" for c in cells)), n)
        if name == "pre":
            words = " ".join(words.split())
        text = P("{0}: {1}", about, said(words)) if words else about
        noted = [c for c in inside if not (words and (c.type in ("text", "entity") or self.quiet(c)))]
        extra = self.extras(n)
        if not noted:
            steps.add("Show", text, self.whole(n))
        else:
            steps.add("Show", text, self.whole(n), (first[1] + 1, first[1] + 1))
            self.r.cover(*first)
            for c in inside:
                if c not in noted:
                    self.r.cover(*self.r.span(c))
            end = n.children[-1]
            if end.type == "end_tag":
                self.r.cover(*self.r.span(end))
        with steps.inside():
            for e in extra:
                e(steps)
            for c in noted:
                self.show(c, steps)

    def plain_row(self, n):
        """A table row whose cells hold only text."""
        return all(c.type == "element" and self.name(c) in ("td", "th") and set(self.settings(c)[0]) <= {"scope"} and all(k.type in ("text", "entity") or self.quiet(k) for k in self.within(c)) for c in self.within(n)) and bool(self.within(n))

    def drawing(self, n, steps):
        shapes, words, stack = 0, [], [n]
        while stack:
            c = stack.pop()
            if c.type == "element" and self.name(c) in SHAPES:
                shapes += 1
            if c.type == "text" and self.text(c).strip():
                words.append(" ".join(entities.unescape(self.text(c)).split()))
            stack.extend(reversed(c.named_children))
        text = P("{0}, made of {1} shapes", begin(self.about(n)), shapes)
        steps.add("Show", P("{0}: {1}", text, said(" ".join(words))) if words else text, n)

    def extras(self, n):
        """Styles and actions written in an element itself: functions that add their lines."""
        a, places = self.settings(n)
        out = []
        if a.get("style"):
            at = self.r.span(places["style"])
            out.append(lambda steps: [steps.add("Setting", self.css.setting(k.strip(), v), at) for k, _, v in (d.partition(":") for d in re.split(r";(?![^(]*\))", a["style"])) if k.strip() and v.strip()])
        for key, value in a.items():
            if value and key.startswith("on") and (key[2:] in EVENTS or key[2:].isalpha()):
                out.append(lambda steps, key=key, value=value: self.event(key[2:], value, self.r.span(places[key]), steps))
        return out

    def event(self, name, value, at, steps):
        """What happens when something is done to an element: onclick="…" and the like."""
        from tree_sitter import Parser

        label = P(EVENTS[name]) if name in EVENTS else P("When {0} happens", name)
        steps.add("Check", label, at)
        with self.r.instead(b"\n" * (at[0] - 1) + value.encode()) as data, steps.inside(label):
            root = Parser(grammars.load("typescript")).parse(data).root_node
            if root.has_error and not value.lstrip().startswith("return"):
                return steps.unknown(at)
            self.code.block_of(root, steps)
            record = dict(calls=[], owner=None)
            self.code.trace(root, record, {})
            self.calls += record["calls"]

    def broken(self, n, steps):
        """Marks the parser could not place. The elements among them are still explained."""
        if re.fullmatch(r"<!\[\s*(?:if\b[^<>]*|endif)\]>", self.text(n)):  # <![if !mso]> … <![endif]>
            return steps.add("Setting", P("A note for old versions of Word and Internet Explorer: {0}", code(self.text(n))), n)
        whole = [c for c in self.kids(n) if c.type in ("element", "script_element", "style_element", "text", "entity")]
        for c in whole:
            self.show(c, steps)
        if not whole:
            steps.unknown(n)

    # ---- What the page says about itself ----
    def container(self, n, steps, words=None):
        own = self.tag(n)
        if own is None:  # the marks <head> and <body> may be left out
            return [self.show(c, steps) for c in self.within(n)]
        if words is not None:
            steps.add("Setting", words, own)
        self.r.cover(*self.r.span(own))
        if n.children[-1].type == "end_tag":
            self.r.cover(*self.r.span(n.children[-1]))
        for e in self.extras(n):
            e(steps)
        for c in self.within(n):
            self.show(c, steps)

    def head_html(self, n, steps):
        a, _ = self.settings(n)
        parts = [P("The language of the page is {0}", a["lang"])] if a.get("lang") else []
        rest = [set_to(k, said(v) if v else P("nothing")) if v is not None else k for k, v in a.items() if k != "lang" and not k.startswith("on") and k != "style"]
        parts += [P("The whole page has {0}", few(rest, 8))] if rest else []
        text = parts[0] if parts else P("The page begins")
        self.container(n, steps, P("{0}. {1}", *parts) if len(parts) > 1 else text)

    def head_head(self, n, steps):
        self.container(n, steps, P("What the page says about itself"))

    def head_body(self, n, steps):
        self.container(n, steps, begin(self.about(n)))

    def head_title(self, n, steps):
        steps.add("Setting", P("The title in the browser tab is {0}", said(self.running(n))), self.whole(n))

    def head_base(self, n, steps):
        a, _ = self.settings(n)
        steps.add("Setting", P("Addresses on this page start from {0}", a["href"]) if a.get("href") else begin(self.about(n)), self.whole(n))

    def head_meta(self, n, steps):
        a, _ = self.settings(n)
        name, value = (a.get("name") or a.get("property") or a.get("itemprop") or "").lower(), a.get("content") or ""
        if a.get("charset"):
            text = P("The text encoding is {0}", a["charset"])
        elif name == "viewport" and "width=device-width" in value.replace(" ", ""):
            text = P("On phones the page is as wide as the screen ({0})", value)
        elif name == "description":
            text = P("The page describes itself as {0}", said(value))
        elif name == "author":
            text = P("The page was written by {0}", value)
        elif name == "keywords":
            text = P("Search words of the page: {0}", value)
        elif name.startswith(("og:", "twitter:", "fb:")):
            text = P("When the page is shared, {0} is {1}", name.split(":", 1)[1], said(value))
        elif a.get("http-equiv"):
            text = P("The browser treats the page as if the server had sent {0}: {1}", a["http-equiv"], said(value))
        elif name:
            text = P("Information about the page: {0} is {1}", name, said(value))
        else:
            text = P("Information about the page: {0}", few([set_to(k, said(v)) if v else k for k, v in a.items() if k != "/"], 8) or P("nothing"))
        steps.add("Setting", text, self.whole(n))

    def head_link(self, n, steps):
        a, _ = self.settings(n)
        kind, to = (a.get("rel") or "").lower(), one_line(a.get("href") or "?", 120)
        words = {"stylesheet": "Use the styles in {0}", "icon": "The small picture in the browser tab is {0}", "shortcut icon": "The small picture in the browser tab is {0}", "apple-touch-icon": "The picture on a phone's home screen is {0}",
                 "canonical": "The main address of this page is {0}", "manifest": "Settings for installing the page as an app are in {0}", "preload": "Load {0} early", "modulepreload": "Load {0} early", "prefetch": "Load {0} for later",
                 "preconnect": "Connect to {0} early", "dns-prefetch": "Connect to {0} early", "next": "The next page is {0}", "prev": "The previous page is {0}"}.get(kind)
        rest = [set_to(k, said(v)) if v else k for k, v in a.items() if k not in ("href", "rel", "/")]
        text = P(words, to) if words else P("This page is connected to {0} as {1}", to, kind or "?")
        steps.add("Setting", P("{0}, with {1}", text, few(rest, 8)) if rest else text, self.whole(n))

    # ---- Scripts and styles ----
    def region(self, n, grammar, tidy=None):
        """The tree of a script or style, read where it stands in the file."""
        from tree_sitter import Parser, Range

        raw = next((c for c in n.named_children if c.type == "raw_text"), None)
        if raw is None or not self.text(raw).strip():
            return None
        a, b = raw.start_byte, raw.end_byte
        part = re.sub(rb"<!--|-->|<!\[CDATA\[|\]\]>", lambda m: b" " * len(m[0]), self.data[a:b])
        data = self.data[:a] + (tidy(part) if tidy else part) + self.data[b:]
        root = Parser(grammars.load(grammar), included_ranges=[Range(raw.start_point, raw.end_point, a, b)]).parse(data).root_node
        self.r.roots.append((root, a))
        return root

    def script(self, n, steps):
        a, _ = self.settings(n)
        kind = (a.get("type") or "").split(";")[0].strip().lower()
        extra = [P(words) for key, words in (("defer", "after the page has been read"), ("async", "as soon as it has arrived")) if key in a]
        if a.get("src"):
            text = P("Load and run the script {0}", one_line(a["src"], 120))
            rest = [set_to(k, said(v)) if v else k for k, v in a.items() if k not in ("src", "defer", "async", "/") and not (k == "type" and kind in CODE_TYPES)]
            text = P("{0}, {1}", text, extra[-1]) if extra else text
            return steps.add("Script", P("{0}, with {1}", text, few(rest, 8)) if rest else text, n)
        if kind in CODE_TYPES:
            root = self.region(n, "tsx" if kind in ("text/babel", "text/jsx") else "typescript")
            if root is None:
                return steps.add("Script", P("An empty script"), n)
            self.scripts.append((n, root))
            self.ends(n)
            return steps.rows.append(self.pointer("Script", n, P("Run the script on lines {0} to {1}, explained on its own", *self.r.span(n)), steps))
        raw = next((c for c in n.named_children if c.type == "raw_text"), None)
        if kind == "importmap" or kind.endswith("json"):
            try:
                held = json.loads(self.text(raw)) if raw is not None else {}
            except ValueError:
                held = None
            if held is None:
                return steps.unknown(n)
            names = few([str(k) for k in held], 12) if isinstance(held, dict) else P("{0} entries", len(held) if isinstance(held, list) else 1)
            return steps.add("Script", P("Where scripts find what they import: {0}", names) if kind == "importmap" else P("Data kept for scripts: {0}", names or P("nothing")), n)
        if kind in TEMPLATE_TYPES:
            root = self.region(n, "html")
            steps.add("Script", P("A template kept for scripts, with the id {0}", a["id"]) if a.get("id") else P("A template kept for scripts"), n, (self.r.span(n)[0] + 1,) * 2)
            self.ends(n)
            if root is not None:
                with steps.inside():
                    for c in self.within(root):
                        self.show(c, steps)
            return
        steps.unknown(n)

    def style(self, n, steps):
        root = self.region(n, "css", css.tidy)
        if root is None:
            return steps.add("Style", P("An empty style part"), n)
        self.styles.append((n, root))
        self.ends(n)
        media = self.settings(n)[0].get("media")
        text = P("The styles on lines {0} to {1}, each explained on its own", *self.r.span(n))
        steps.rows.append(self.pointer("Style", n, P("{0}. {1}", text, P("Only when {0}", self.css.condition(media))) if media else text, steps))

    def ends(self, n):
        """The marks around a script or style are explained by the line that points to it."""
        for c in n.children:
            if c.type in ("start_tag", "end_tag"):
                self.r.cover(*self.r.span(c))

    def pointer(self, tag, n, text, steps):
        first, last = self.r.span(n)
        return dict(line=first, end=last, tag=tag, body=self.r.keep(text), depth=steps.depth, when=steps.when)

    # ---- Sections ----
    def parts(self, body):
        """The parts of the page that get a section of their own. A small page stays in one piece."""
        found, stack = [], [body] if self.weights.get(body.id, 0) > 25 else []
        while stack:
            n = stack.pop()
            for c in self.within(n):
                size = self.weights.get(c.id, 0)
                if c.type != "element" or self.name(c) in ("svg", "head", "select", "tr", "tbody", "thead") or getattr(self, "head_" + self.name(c), None) and self.name(c) not in ("html", "body"):
                    continue
                if self.name(c) in ("html", "body"):
                    stack.append(c)
                elif self.name(c) in PARTS and size > 3 or size > 25:
                    found.append(c)
                    if size > 60:
                        stack.append(c)
                elif size > 12:
                    stack.append(c)
        return found

    def label(self, n):
        """A short name for a part, like the ones style sheets use, and the first heading in it."""
        a, _ = self.settings(n)
        name = self.name(n) + ("#" + a["id"] if a.get("id") else "." + a["class"].split()[0] if (a.get("class") or "").split() else "")
        at = bisect_left(self.headings, (n.start_byte, ""))
        return name, self.headings[at][1] if at < len(self.headings) and self.headings[at][0] < n.end_byte else None

    def find_headings(self, root):
        """(place, text) of every heading, in the order of the page."""
        self.headings, stack = [], [root]
        while stack:
            c = stack.pop()
            if c.type == "element" and re.fullmatch(r"h[1-6]|legend|caption", self.name(c)) and self.running(c):
                self.headings.append((c.start_byte, self.running(c)))
            else:
                stack.extend(reversed(self.within(c)))

    def page(self, root):
        self.weigh(root)
        self.find_headings(root)
        parts = self.parts(root)
        self.waiting = {p.id for p in parts}
        everything = Steps(self.r, "the page")
        for c in self.kids(root):
            if c.type != "text" or self.text(c).strip():
                self.show(c, everything)
        self.keep_calls(self.r.section(P("The page"), 1, len(self.r.code), everything, P("what it says about itself and what it shows")))
        for n in parts:
            name, heading = self.label(n)
            self.waiting.discard(n.id)
            steps = Steps(self.r, name)
            self.show(n, steps)
            self.waiting.add(n.id)
            about = begin(self.about(n))
            self.keep_calls(self.r.section(name, *self.r.span(n), steps, P("{0}: {1}", about, said(heading)) if heading else about))
        for _, tree in self.scripts:
            self.code.learn(tree)
        for n, tree in self.scripts:
            first, last = self.r.span(n)
            steps = Steps(self.r, P("the program"))
            self.code.block_of(tree, steps)
            if steps.rows:
                record = self.r.section(P("Script at line {0}", first), first, last, steps, P("runs when the page is loaded"))
                record["usr"] = f"{self.r.module}:script{first}:top"
                self.code.trace(tree, record, {})
        for _, tree in self.styles:
            self.css.sections(tree)

    def keep_calls(self, record):
        record["calls"], self.calls = self.calls, []


def prepare(reading, grammar):
    """Hide marks that a server fills in before the page is sent, and say so."""
    data = bytearray(reading.data)
    for m in re.finditer(rb"<\?xml\b.*?\?>|<%.*?%>|<\?(?:php|=).*?(?:\?>|\Z)|\{%.*?%\}", reading.data, re.S):
        first = reading.data.count(b"\n", 0, m.start()) + 1
        text = m[0].decode("utf-8", "replace")
        reading.note(first, first + text.count("\n"), P("The page is written in the strict form of XML") if text.startswith("<?xml") else P("Filled in by the server before the page is sent: {0}", code(text)))
        data[m.start() : m.end()] = re.sub(rb"[^\n]", b" ", m[0])
    # Signs inside a text box or a title are plain text, which the parser does not know.
    for m in re.finditer(rb"(<(textarea|title)\b[^>]*>)(.*?)(?=</\2\s*>)", bytes(data), re.S | re.I):
        data[m.start(3) : m.end(3)] = m[3].translate(bytes.maketrans(b"<>", b"__"))
    reading.prepared = bytes(data)
    return reading.prepared


def read(reading, root):
    Html(reading, reading.prepared).page(root)


WORDS = sorted({*TAGS, *MORE_TAGS, "script", "style", "head", "title", "meta", "link", "base", "doctype"} - {"a", "b", "i", "p", "q", "s", "u"})
