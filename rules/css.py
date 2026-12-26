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
"""CSS: which parts of a page each rule is about, and what it changes there. Also used for the styles inside web pages."""
import re
from analyze_code import Rules, Steps, leaves
from phrases import P, code, few, listed, q

# What the elements of a page are called: one of them, and all of them.
TAGS = {
    "a": ("a link", "links"), "abbr": ("an abbreviation", "abbreviations"), "article": ("an article", "articles"), "aside": ("a part at the side", "parts at the side"),
    "audio": ("a sound player", "sound players"), "b": ("bold text", "bold text"), "blockquote": ("a quotation", "quotations"), "body": ("the visible page", "the visible page"),
    "br": ("a line break", "line breaks"), "button": ("a button", "buttons"), "canvas": ("a drawing area", "drawing areas"), "caption": ("a table title", "table titles"),
    "code": ("a piece of code", "pieces of code"), "dd": ("an explanation", "explanations"), "details": ("a part that can be opened", "parts that can be opened"),
    "dialog": ("a dialog window", "dialog windows"), "div": ("a box", "boxes"), "dl": ("a list of terms", "lists of terms"), "dt": ("a term", "terms"), "em": ("stressed text", "stressed text"),
    "fieldset": ("a group of fields", "groups of fields"), "figcaption": ("a picture caption", "picture captions"), "figure": ("a figure", "figures"), "footer": ("the bottom part", "bottom parts"),
    "form": ("a form", "forms"), "h1": ("a main heading", "main headings"), "h2": ("a heading", "headings"), "h3": ("a smaller heading", "smaller headings"),
    "h4": ("a heading of level 4", "headings of level 4"), "h5": ("a heading of level 5", "headings of level 5"), "h6": ("a heading of level 6", "headings of level 6"),
    "header": ("the top part", "top parts"), "hr": ("a dividing line", "dividing lines"), "html": ("the whole page", "the whole page"), "i": ("slanted text", "slanted text"),
    "iframe": ("another page shown inside this one", "other pages shown inside this one"), "img": ("a picture", "pictures"), "input": ("an input field", "input fields"),
    "kbd": ("a key to press", "keys to press"), "label": ("a label", "labels"), "legend": ("a group title", "group titles"), "li": ("a list entry", "list entries"),
    "main": ("the main part", "the main part"), "nav": ("the navigation", "navigation parts"), "ol": ("a numbered list", "numbered lists"), "option": ("a choice", "choices"),
    "p": ("a paragraph", "paragraphs"), "pre": ("text kept exactly as written", "text kept exactly as written"), "section": ("a section", "sections"), "select": ("a choice list", "choice lists"),
    "small": ("small text", "small text"), "span": ("a piece of text", "pieces of text"), "strong": ("bold text", "bold text"), "summary": ("the title of a part that can be opened", "titles of parts that can be opened"),
    "svg": ("a drawing", "drawings"), "table": ("a table", "tables"), "tbody": ("the table rows", "the table rows"), "td": ("a table cell", "table cells"),
    "textarea": ("a text box", "text boxes"), "tfoot": ("the last rows of a table", "the last rows of tables"), "th": ("a column heading", "column headings"),
    "thead": ("the heading rows of a table", "the heading rows of tables"), "tr": ("a table row", "table rows"), "ul": ("a list", "lists"), "video": ("a video player", "video players"),
}
# What a setting is about.
SETTINGS = {
    "align-items": "How its contents line up across", "align-self": "How it lines up across", "animation": "Animation", "animation-duration": "How long the animation takes", "animation-name": "Animation",
    "appearance": "Look given by the system", "aspect-ratio": "Width compared to height", "backdrop-filter": "Effect on what is behind it", "background": "Background", "background-color": "Background color",
    "background-image": "Background picture", "background-position": "Place of the background picture", "background-repeat": "Repeating the background picture", "background-size": "Size of the background picture",
    "border": "Border", "border-bottom": "Border below", "border-collapse": "Borders between table cells", "border-color": "Border color", "border-left": "Border on the left", "border-radius": "Rounded corners",
    "border-right": "Border on the right", "border-style": "Border style", "border-top": "Border above", "border-width": "Border thickness", "bottom": "Distance from the bottom", "box-shadow": "Shadow",
    "box-sizing": "What counts as its size", "clear": "Start below floating parts", "color": "Text color", "column-gap": "Space between columns", "content": "Text or picture added", "cursor": "Mouse pointer",
    "display": "How it is laid out", "fill": "Fill color", "filter": "Picture effect", "flex": "How it shares the space", "flex-basis": "Size before sharing the space", "flex-direction": "Direction of its contents",
    "flex-flow": "Direction and wrapping of its contents", "flex-grow": "How much it may grow", "flex-shrink": "How much it may shrink", "flex-wrap": "Wrapping of its contents", "float": "Float to the side",
    "font": "Font", "font-family": "Font", "font-size": "Text size", "font-style": "Slanted or upright text", "font-weight": "Thickness of the letters", "gap": "Space between its contents",
    "grid": "Grid", "grid-area": "Place in the grid", "grid-column": "Columns it takes up", "grid-row": "Rows it takes up", "grid-template-areas": "Named areas of the grid", "grid-template-columns": "Columns of the grid",
    "grid-template-rows": "Rows of the grid", "height": "Height", "inset": "Distance from all sides", "justify-content": "How its contents are spread out", "left": "Distance from the left", "letter-spacing": "Space between letters",
    "line-height": "Height of a line", "list-style": "List markers", "list-style-type": "List markers", "margin": "Space around it", "margin-bottom": "Space below it", "margin-left": "Space on its left",
    "margin-right": "Space on its right", "margin-top": "Space above it", "max-height": "Largest height", "max-width": "Largest width", "min-height": "Smallest height", "min-width": "Smallest width",
    "object-fit": "How the picture fills its space", "opacity": "How solid it looks (0 invisible, 1 solid)", "order": "Position among its neighbors", "outline": "Outline", "outline-offset": "Space between it and its outline",
    "overflow": "What happens to contents that do not fit", "overflow-x": "What happens to contents that are too wide", "overflow-y": "What happens to contents that are too tall", "padding": "Space inside its edge",
    "padding-bottom": "Space inside its bottom edge", "padding-left": "Space inside its left edge", "padding-right": "Space inside its right edge", "padding-top": "Space inside its top edge",
    "pointer-events": "Reaction to the mouse", "position": "How it is placed", "right": "Distance from the right", "row-gap": "Space between rows", "stroke": "Line color", "stroke-width": "Line thickness",
    "text-align": "Alignment of the text", "text-decoration": "Line under or through the text", "text-indent": "Indent of the first line", "text-overflow": "How text that is too long is cut",
    "text-shadow": "Shadow of the text", "text-transform": "Capital letters", "top": "Distance from the top", "transform": "Move, turn or resize", "transform-origin": "Point it turns around",
    "transition": "Smooth change", "user-select": "Selecting its text", "vertical-align": "Vertical alignment", "visibility": "Visible or hidden", "white-space": "Spaces and line breaks", "width": "Width",
    "will-change": "What is about to change", "word-break": "Breaking of long words", "overflow-wrap": "Breaking of long words", "word-wrap": "Breaking of long words", "z-index": "In front of or behind others (higher is in front)",
}
WHOLE = {
    ("display", "none"): "It is not shown", ("display", "flex"): "Its contents stand next to or below each other and share the space", ("display", "grid"): "Its contents stand in a grid",
    ("display", "block"): "It takes a line of its own", ("display", "inline-block"): "It stands in the line of text but keeps its own size", ("display", "inline"): "It stands in the line of text",
    ("position", "absolute"): "It is placed at an exact spot, apart from the rest", ("position", "relative"): "It stays in its place and is the reference for what is inside", ("position", "fixed"): "It stays in place while the page scrolls",
    ("position", "sticky"): "It scrolls along until it reaches the edge, then stays there", ("visibility", "hidden"): "It is invisible but keeps its place", ("text-decoration", "none"): "Its text is not underlined",
    ("text-align", "center"): "Its text is centered", ("font-weight", "bold"): "Its text is bold", ("cursor", "pointer"): "The mouse pointer becomes a hand over it", ("list-style", "none"): "Its entries have no markers",
    ("box-sizing", "border-box"): "Its size includes its border and the space inside", ("overflow", "hidden"): "Contents that do not fit are cut off", ("pointer-events", "none"): "It does not react to the mouse",
    ("border", "none"): "It has no border", ("border", "0"): "It has no border", ("background", "none"): "It has no background", ("float", "left"): "It floats to the left", ("float", "right"): "It floats to the right",
    ("text-transform", "uppercase"): "Its text is shown in capitals", ("white-space", "nowrap"): "Its text stays on one line",
}
STATES = {
    "hover": "{0} while the mouse is over them", "focus": "{0} while selected", "focus-visible": "{0} while selected with the keyboard", "focus-within": "{0} while something inside is selected", "active": "{0} while pressed",
    "visited": "{0} already visited", "link": "{0} not yet visited", "first-child": "{0} that come first in their group", "last-child": "{0} that come last in their group", "only-child": "{0} that stand alone in their group",
    "first-of-type": "{0} that are the first of their kind in their group", "last-of-type": "{0} that are the last of their kind in their group", "disabled": "{0} that are switched off", "enabled": "{0} that are switched on",
    "checked": "{0} that are ticked", "required": "{0} that must be filled in", "invalid": "{0} filled in wrongly", "valid": "{0} filled in correctly", "empty": "{0} without contents", "target": "{0} the address points to",
}
PARTS = {"before": "what is added in front of {0}", "after": "what is added behind {0}", "placeholder": "the hint text in {0}", "first-line": "the first line of {0}", "first-letter": "the first letter of {0}",
         "selection": "the selected text in {0}", "marker": "the list markers of {0}", "backdrop": "what is behind {0}"}
MOST = 500  # sections at most; in larger files neighbors share one


class Css(Rules):
    def named(self, tag, one=False):
        names = TAGS.get(tag.lower())
        return P(names[0 if one else 1]) if names else P("an element {0}" if one else "{0} elements", tag)

    # ---- Which elements ----
    def which(self, n):
        """The words for a selector."""
        kids, text = self.kids(n), self.text(n)
        kind = n.type
        if kind == "tag_name":
            return self.named(text)
        if kind == "universal_selector":
            return P("all elements")
        if kind == "nesting_selector":
            return P("the elements above")
        last = kids[-1] if kids else n
        if kind == "class_selector":
            return P("{0} with the class {1}", self.base(kids[:-1]), self.text(last).replace("\\", ""))
        if kind == "id_selector":
            return P("{0} with the id {1}", self.base(kids[:-1]), self.text(last).replace("\\", ""))
        if kind == "attribute_selector":
            of = [k for k in kids if n.children[0] == k]
            inside = re.search(r"\[(.*)\]\s*$", text, re.S)
            name, sign, value = re.match(r"\s*([^~|^$*=\s]+)\s*([~|^$*]?=)?\s*(.*)", inside[1] if inside else text, re.S).groups()
            value = re.sub(r"\s+[iIsS]$", "", value.strip()).strip("\"'")
            words = {None: "{0} that have {1}", "=": "{0} whose {1} is {2}", "^=": "{0} whose {1} starts with {2}", "$=": "{0} whose {1} ends with {2}"}.get(sign, "{0} whose {1} contains {2}")
            return P(words, self.base(of), name, *([q(value)] if sign else []))
        if kind == "pseudo_class_selector":
            given = self.first(n, "arguments")
            marks = [k for k in kids if k.type == "class_name"]
            name = self.text(marks[-1]) if marks else text.rsplit(":", 1)[-1]
            of = self.base([k for k in kids if k != given and k not in marks[-1:]])
            if given is not None:
                inner = [k for k in self.kids(given)]
                words = few([self.which(k) if "selector" in k.type or k.type == "tag_name" else self.text(k) for k in inner])
                if not inner:
                    words = self.text(given).strip("()")
                if name in ("is", "where", "matches", "host", "-webkit-any"):
                    return P("{0} that are also {1}", of, words)
                return P({"not": "{0}, except {1}", "has": "{0} that contain {1}", "nth-child": "{0} at position {1} in their group", "nth-of-type": "{0} at position {1} of their kind"}.get(name, "{0} in the state {1}"), of,
                         words if name in ("not", "has") else self.text(given).strip("()") if name.startswith("nth-") else code(f"{name}{self.text(given)}"))
            if name in ("root", "host"):
                return P("the whole page")
            return P(STATES[name], of) if name in STATES else P("{0} in the state {1}", of, name)
        if kind == "pseudo_element_selector":
            name = text.rsplit("::", 1)[-1]
            of = self.base([k for k in kids if n.children[0] == k])
            return P(PARTS[name], of) if name in PARTS else P("the part {1} of {0}", of, name)
        if kind in ("child_selector", "descendant_selector", "adjacent_sibling_selector", "sibling_selector", "namespace_selector"):
            words = {"child_selector": "{0} directly inside {1}", "descendant_selector": "{0} inside {1}", "adjacent_sibling_selector": "{0} right after {1}"}.get(kind, "{0} somewhere after {1}")
            return P(words, self.which(kids[-1]), self.which(kids[0]) if len(kids) > 1 else P("the elements above"))
        return P("the elements {0}", code(text))

    def base(self, kids):
        return self.which(kids[-1]) if kids else P("elements")

    def first(self, n, *types):
        return next((c for c in n.named_children if c.type in types), None)

    def who(self, n):
        """Who a rule is about, and the text of its selector."""
        found = self.first(n, "selectors")
        parts = self.kids(found) if found is not None else []
        return few([self.which(p) for p in parts], 4) if parts else P("elements"), " ".join(self.text(found).split())

    # ---- What it changes ----
    def value(self, text):
        text = " ".join(text.split())
        strong = re.search(r"\s*!\s*important\s*$", text, re.I)
        text = text[: strong.start()] if strong else text
        shared = re.fullmatch(r"var\(\s*(--[\w-]+)\s*(?:,\s*(.+?)\s*)?\)", text)
        if shared and shared[2] and "var(" not in shared[2]:
            words = P("the shared value {0}, or {1} if that is missing", shared[1], shared[2])
        elif shared and not shared[2]:
            words = P("the shared value {0}", shared[1])
        else:
            words = text if len(text) <= 80 else text[:79] + "…"
        return P("{0} (this wins over other rules)", words) if strong else words

    def setting(self, name, text):
        plain, low = re.sub(r"\s*!\s*important\s*$", "", text.strip(), flags=re.I), name.lower()
        words = WHOLE.get((low, plain.lower()))
        if words:
            return P("{0} (this wins over other rules)", P(words)) if "!" in text else P(words)
        if name.startswith("--"):
            return P("Remember the shared value {0}: {1}", name, self.value(text))
        own = re.match(r"-(?:webkit|moz|ms|o)-(.+)", low)
        label = SETTINGS.get(own[1] if own else low)
        if label:
            return P("{0}, for some browsers: {1}", P(label), self.value(text)) if own else P("{0}: {1}", P(label), self.value(text))
        return P("Set {0} to {1}", name, self.value(text))

    def unclosed(self, n, steps, sign=")", line=None):
        first, last = (line, line) if line else self.r.span(n)
        steps.rows.append(dict(line=first, end=last, tag="Review", body=self.r.keep(P("Not explained: a closing {0} is missing here, so what follows may not work as written", q(sign))), depth=steps.depth, when=steps.when))
        self.r.doubt()
        self.r.cover(first, last)

    def step_declaration(self, n, steps):
        if n.has_error and any(c.is_missing for c in leaves(n)):  # an open bracket or quote: what follows belongs to it as well
            return self.unclosed(n, steps)
        after = n.next_sibling
        if after is not None and after.is_error and self.r.data[after.start_byte : after.start_byte + 1] == b"(" and after.start_byte == n.end_byte:
            return self.unclosed(n, steps)
        name = self.first(n, "property_name", "plain_value", "feature_name")
        text = self.text(n)
        label, _, value = text.partition(":")
        words = self.setting(self.text(name) if name is not None else label.strip(), value.rstrip(" ;\n}"))
        old = self.r.data[n.start_byte - 1 : n.start_byte] == b"*"
        steps.add("Setting", P("Only for very old versions of Internet Explorer: {0}", words) if old else words, n)

    def step_postcss_statement(self, n, steps):
        words, _, rest = self.text(n).rstrip(";").partition(" ")
        steps.add("Setting", P("Use the ready-made styles {0}", " ".join(rest.split())) if words == "@apply" else P("An instruction for the style tools: {0}", code(self.text(n))), n)

    def broken(self, n):
        """Whether other rules got lost between the name of this one and its block, because a bracket is missing."""
        return any(c.is_error and b"{" in self.r.data[c.start_byte : c.end_byte] for c in n.children)

    def gap(self, n, steps):
        """A bracket that is missing in front of the block, so the rule is not what it looks like."""
        for c in n.children:
            if c.type in ("block", "keyframe_block_list"):
                return
            for k in leaves(c) if c.has_error else ():
                if k.is_missing:
                    return self.unclosed(n, steps, k.type, self.r.span(k)[0])

    def step(self, n, steps):
        if n.type.endswith(("_statement", "at_rule", "rule_set")):
            self.gap(n, steps)
        super().step(n, steps)

    def step_rule_set(self, n, steps):
        if self.broken(n):
            return steps.unknown(n)
        who, _ = self.who(n)
        steps.add("Style", P("The look of {0}", who), n, self.first(n, "block"))
        with steps.inside():
            self.inside(n, steps)

    def inside(self, n, steps):
        body = self.first(n, "block", "keyframe_block_list") or n
        if body.children and body.children[-1].is_missing:
            line = self.r.span(n)[0]
            steps.rows.append(dict(line=line, end=line, tag="Review", body=self.r.keep(P("Not explained: the closing {0} of this rule is missing", q("}"))), depth=steps.depth, when=steps.when))
            self.r.doubt()
            self.r.cover(line, line)
        for c in self.kids(body):
            if c.type != "selectors":
                self.step(c, steps)
        if not self.kids(body) and self.r.span(body)[1] > self.r.span(body)[0]:
            self.r.cover(*self.r.span(body))

    # ---- Rules with an @ ----
    def condition(self, text):
        """The words for the condition of @media."""
        text = " ".join(text.split())
        parts = [p.strip() for p in re.split(r"\s+and\s+", text)]
        words = []
        for p in parts:
            m = re.fullmatch(r"\(\s*([\w-]+)\s*:\s*([^()]+?)\s*\)", p)
            wide = re.fullmatch(r"\(\s*width\s*([<>]=?)\s*([^()<>=]+?)\s*\)", p)
            name, value = m.groups() if m else (None, None)
            if name in ("max-width", "min-width") or wide:
                value = wide[2] if wide else value
                words.append(P("the window is at most {0} wide" if (wide[1][0] == "<" if wide else name == "max-width") else "the window is at least {0} wide", value))
            elif name in ("max-height", "min-height"):
                words.append(P("the window is at most {0} tall" if name == "max-height" else "the window is at least {0} tall", value))
            elif (name, value) in (("prefers-color-scheme", "dark"), ("prefers-color-scheme", "light")):
                words.append(P("the system uses dark colors" if value == "dark" else "the system uses light colors"))
            elif name == "prefers-reduced-motion" or p == "(prefers-reduced-motion)":
                words.append(P("the person asked for less movement") if value != "no-preference" else P("the person did not ask for less movement"))
            elif name == "orientation":
                words.append(P("the window is taller than wide") if value == "portrait" else P("the window is wider than tall"))
            elif name == "hover" or p == "(hover)":
                words.append(P("there is no mouse") if value == "none" else P("there is a mouse"))
            elif p in ("screen", "only screen", "all"):
                words.append(P("it is shown on a screen")) if p != "all" else None
            elif p == "print":
                words.append(P("the page is printed"))
            else:
                words.append(P("this is true: {0}", code(p)))
        return listed(words) or P("always")

    def heading(self, n):
        """The @ word of a rule, and what stands behind it up to its block."""
        body = self.first(n, "block", "keyframe_block_list")
        text = self.r.data[n.start_byte : body.start_byte if body is not None else n.end_byte].decode("utf-8", "replace").strip().rstrip(";").strip()
        found = re.match(r"(@[\w-]+)\s*(.*)", re.sub(r"/\*.*?\*/", " ", text, flags=re.S), re.S)
        for c in n.children:  # newer conditions, such as (width >= 40em), which the parser does not know yet
            if c != body and c.has_error:
                self.r.fine.update(range(c.start_byte, c.end_byte + 1))
        return found[1].lower(), " ".join(found[2].split()), body

    def about(self, n):
        """The words for the head of an @ rule."""
        word, rest, _ = self.heading(n)
        if word == "@media":
            sides = [self.condition(p) for p in rest.split(",")]
            text = sides[0]
            for s in sides[1:]:
                text = P("{0} or {1}", text, s)
            return P("Only when {0}", text)
        if word in ("@keyframes", "@-webkit-keyframes", "@-moz-keyframes", "@-o-keyframes"):
            return P("The steps of the animation {0}", rest)
        if word == "@font-face":
            return P("Load a font")
        if word == "@import":
            return P("Use the styles in {0}", re.sub(r"^(?:url\()?\s*[\"']?|[\"']?\s*\)?$", "", rest))
        if word == "@supports":
            return P("Only in browsers that know {0}", code(rest))
        if word == "@layer":
            return P("The style layer {0}, which later layers win over", rest) if rest else P("A style layer of its own")
        if word == "@container":
            return P("Only when the surrounding part is like this: {0}", code(rest))
        if word == "@charset":
            return P("The text encoding is {0}", rest.strip("\"'"))
        if word == "@page":
            return P("How printed pages look")
        if word == "@property":
            return P("Describe the shared value {0}", rest)
        if word in ("@source", "@plugin", "@config"):
            return P("An instruction for the style tools: {0}", code(f"{word} {rest}"))
        if word == "@function":
            return P("Define the function {0} for use in styles", code(rest))
        return P("The instruction {0}", code(f"{word} {rest}".strip()))

    def step_at(self, n, steps):
        body = self.first(n, "block", "keyframe_block_list")
        steps.add("Style", self.about(n), n, body)
        if body is not None:
            with steps.inside():
                self.inside(n, steps)

    step_media_statement = step_at_rule = step_keyframes_statement = step_import_statement = step_supports_statement = step_charset_statement = step_namespace_statement = step_scope_statement = step_at

    def step_keyframe_block(self, n, steps):
        at = self.text(self.kids(n)[0])
        stage = re.search(rb"(?:^|[\n,])[ \t]*(entry|exit|cover|contain|entry-crossing|exit-crossing)[ \t]+\Z", self.r.data[max(0, n.start_byte - 60) : n.start_byte])
        if stage:
            at = f"{stage[1].decode()} {at}"
        steps.add("Style", P("At the start") if at in ("from", "0%") else P("At the end") if at in ("to", "100%") else P("At {0} of the time", at), n, self.first(n, "block"))
        with steps.inside():
            self.inside(self.first(n, "block"), steps)

    # ---- Sections ----
    def sections(self, root):
        """One section for each rule. The rules inside a long @ rule are sections of their own."""
        found = []

        def collect(nodes, within):
            for n in nodes:
                body = self.first(n, "block") if n.type in ("media_statement", "at_rule", "supports_statement", "scope_statement") else None
                inner = [c for c in self.kids(body) if c.type not in ("declaration", "postcss_statement")] if body is not None else []
                if len(inner) > 8:
                    about = self.about(n)
                    found.append((n, body, within, None))
                    collect(self.kids(body), [*within, about])
                else:
                    found.append((n, None, within, None))

        collect(self.kids(root), [])
        size = -(-len(found) // MOST)
        for i in range(0, len(found), max(1, size)):
            self.section(found[i : i + max(1, size)])

    def section(self, group):
        steps, name, about = Steps(self.r, ""), None, None
        for n, body, within, _ in group:
            if n.type == "rule_set":
                who, title = self.who(n)
                words = P("The look of {0}", who)
            elif n.type in ("media_statement", "at_rule", "keyframes_statement", "import_statement", "supports_statement", "charset_statement", "namespace_statement", "scope_statement"):
                word, rest, _ = self.heading(n)
                words, title = self.about(n), f"{word} {rest}".strip()
            else:
                words, title = P("Settings outside any rule"), " ".join(self.text(n).split())
            for w in within:
                words = P("{0}. {1}", w, words)
            if name is None:
                name, about = title, words
            if body is not None:
                self.gap(n, steps)
                steps.add("Style", self.about(n), n, body)
                with steps.inside():
                    steps.add("Style", P("It holds {0} rules, each shown as a section of its own", len([c for c in self.kids(body) if c.type != "declaration"])), n, body)
            elif n.type == "rule_set" and len(group) == 1 and not self.broken(n):
                self.r.cover(self.r.span(n)[0], self.r.head(self.r.span(n)[0], self.first(n, "block") or n))
                self.gap(n, steps)
                self.inside(n, steps)
            else:
                self.step(n, steps)
        first, last = self.r.span(group[0][0])[0], self.r.span(group[-1][0])[1]
        if group[0][1] is not None and len(group) == 1:
            last = self.r.head(first, group[0][1])
        name = name if len(name) <= 120 else name[:119] + "…"
        self.r.section(name if len(group) == 1 else P("{0} and {1} more", name, len(group) - 1), first, max(first, last), steps, about if len(group) == 1 else P("{0} rules that follow each other", len(group)))


WORDS = sorted(set(SETTINGS) | {"important"})


def tidy(data):
    """The same styles without what the parser stumbles over: slashes and stars in texts and addresses, and the star
    in front of a setting that only very old versions of Internet Explorer read. Every place stays the same."""
    data = re.sub(rb"(\burl\(\s*)([^\s\"')][^)]*?)(\s*\))", lambda m: m[1] + b"u" * len(m[2]) + m[3], data)
    data = re.sub(rb"'[^'\n]*'|\"[^\"\n]*\"", lambda m: m[0].translate(bytes.maketrans(b"*/{};", b"_____")), data)
    # Instructions the parser does not know, given the shape of one it does. What is shown comes from the file itself.
    data = re.sub(rb"@(?:source|plugin|config)(?=\s+[\"'])", b"@import", data)
    data = re.sub(rb"(?<=@function )[^{}]*(?=\{)", lambda m: re.sub(rb"[^\w\n-]", b"_", m[0]), data)
    # Parts of an animation that runs while something scrolls into view: entry 10%
    data = re.sub(rb"(?m)^([ \t]*)((?:entry|exit|cover|contain|entry-crossing|exit-crossing)[ \t]+)(?=[\d.]+%)", lambda m: m[1] + b" " * len(m[2]), data)
    return re.sub(rb"([;{]\s*)\*(?=[\w-]+\s*:)", rb"\1 ", data)


def prepare(reading, grammar):
    return tidy(reading.data)


def read(reading, root):
    Css(reading).sections(root)
