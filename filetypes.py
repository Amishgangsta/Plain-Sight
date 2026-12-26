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
"""Every kind of file PlainSight reads, in one place: its name, endings, reader and view.

A language is offered to people only when it is `ready`. Endings shared by several languages (.h, .m, .ts, .ll)
are settled by looking at the text."""
import re
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Language:
    id: str
    label: str
    endings: tuple
    reader: str = "code"  # cpp, js, json, har, or code: the shared reader with rules/<id>.py
    grammar: str = ""
    view: str = "functions"  # functions, sections (data and layout) or routines (low level)
    comments: tuple = ()  # what starts a comment that runs to the end of the line
    quotes: str = "\"'"
    ready: bool = False


LANGUAGES = {l.id: l for l in (
    Language("cpp", "C++", ("cpp", "cc", "cxx", "c++", "hpp", "hh", "hxx", "h", "ipp", "inl", "tpp"), "cpp", ready=True),
    Language("json", "JSON", ("json",), "json", view="sections", ready=True),
    Language("js", "JavaScript", ("js",), "js", ready=True),
    Language("har", "HAR", ("har",), "har", view="sections", ready=True),
    # Tier 1
    Language("python", "Python", ("py", "pyw", "pyi"), grammar="python", comments=("#",), ready=True),
    Language("typescript", "TypeScript", ("ts", "mts", "cts", "tsx"), grammar="typescript", comments=("//",), quotes="\"'`", ready=True),
    Language("c", "C", ("c", "h"), grammar="c", comments=("//",), ready=True),
    Language("csharp", "C#", ("cs", "csx"), grammar="c_sharp", comments=("//",), ready=True),
    Language("java", "Java", ("java",), grammar="java", comments=("//",), ready=True),
    Language("html", "HTML", ("html", "htm", "xhtml"), grammar="html", view="sections", ready=True),
    Language("css", "CSS", ("css",), grammar="css", view="sections", ready=True),
    Language("sql", "SQL", ("sql",), view="sections", comments=("--",), ready=True),
    # Tier 2
    Language("rust", "Rust", ("rs",), grammar="rust", comments=("//",), quotes='"', ready=True),
    Language("go", "Go", ("go",), grammar="go", comments=("//",), quotes="\"'`", ready=True),
    Language("kotlin", "Kotlin", ("kt", "kts"), grammar="kotlin", comments=("//",), ready=True),
    Language("swift", "Swift", ("swift",), grammar="swift", comments=("//",), quotes='"', ready=True),
    Language("php", "PHP", ("php", "phtml"), grammar="php", comments=("//", "# "), ready=True),
    Language("asm", "Assembly", ("s", "asm", "nasm"), grammar="asm", view="routines", comments=(";", "#", "//"), ready=True),
    Language("smali", "Smali", ("smali",), grammar="smali", view="routines", comments=("#",), ready=True),
    Language("lua", "Lua", ("lua",), grammar="lua", comments=("--",), ready=True),
    # Tier 3
    Language("bash", "Bash", ("sh", "bash"), grammar="bash", comments=("#",), ready=True),
    Language("powershell", "PowerShell", ("ps1", "psm1", "psd1"), grammar="powershell", comments=("#",), ready=True),
    Language("ruby", "Ruby", ("rb", "rake"), grammar="ruby", comments=("#",), ready=True),
    Language("dart", "Dart", ("dart",), grammar="dart", comments=("//",), ready=True),
    Language("r", "R", ("r",), grammar="r", comments=("#",), ready=True),
    Language("matlab", "MATLAB", ("m",), grammar="matlab", comments=("%",), ready=True),
    Language("objc", "Objective-C", ("m", "mm", "h"), grammar="objc", comments=("//",), ready=True),
    Language("vbnet", "Visual Basic .NET", ("vb",), grammar="vb_dotnet", comments=("'",), quotes='"', ready=True),
    Language("vb6", "Visual Basic 6", ("bas", "cls", "frm", "ctl"), comments=("'",), quotes='"', ready=True),
    Language("cobol", "COBOL", ("cob", "cbl", "cpy"), grammar="cobol", comments=("*>",), ready=True),
    Language("xml", "XML", ("xml", "xsd", "xsl", "xslt", "svg", "plist"), grammar="xml", view="sections", ready=True),
    Language("yaml", "YAML", ("yaml", "yml"), grammar="yaml", view="sections", comments=("#",), ready=True),
    Language("toml", "TOML", ("toml",), grammar="toml", view="sections", comments=("#",), ready=True),
    Language("wasm", "WebAssembly", ("wat", "wasm"), grammar="wat", view="routines", comments=(";;",), quotes='"', ready=True),
    Language("llvm", "LLVM IR", ("ll",), grammar="llvm", view="routines", comments=(";",), quotes='"', ready=True),
)}

# Files a program or page usually starts in, for the languages whose files carry such names.
STARTS = ("main.c", "__main__.py", "main.py", "app.py", "program.cs", "main.java", "application.java", "main.ts", "index.ts", "main.tsx", "index.tsx",
          "app.tsx", "main.rs", "main.go", "main.kt", "main.swift", "index.php", "main.lua", "main.s", "main.asm", "main.sh", "main.ps1", "main.rb", "app.rb",
          "main.dart", "main.r", "app.r", "main.m", "main.mm", "program.vb", "main.vb", "main.bas", "main.cob", "main.cbl", "main.wat", "main.ll",
          "index.html", "index.htm")


def ending(name):
    return Path(name).suffix.lower().lstrip(".")


def offered(name):
    """Whether a file with this name is offered in PlainSight."""
    return any(l.ready and ending(name) in l.endings for l in LANGUAGES.values())


def endings():
    """Every ending offered, without repeats, in the order of the table."""
    return list(dict.fromkeys(e for l in LANGUAGES.values() if l.ready for e in l.endings))


# #import also names type libraries (.tlb, .dll) in Microsoft's C++.
_OBJC = re.compile(r"^[ \t]*(?:@(?:interface|implementation|protocol|class|property|end|import|selector|autoreleasepool)\b|#\s*import\s*(?![<\"][^>\"\n]*\.(?:tlb|olb|dll|ocx|exe)\b)[<\"])", re.M)
_METHOD = re.compile(r"^[ \t]*[-+]\s*\(\s*\w[^()]*\)\s*\w", re.M)  # only looked for in .m: a line of a C calculation may start with "- (type) value"
# A C header may hold a few lines for Objective-C alone; they do not make it Objective-C.
_OBJC_ONLY = re.compile(r"^[ \t]*#[ \t]*if(?:def[ \t]+|[ \t]+defined\s*\(?\s*)__OBJC__\b.*?^[ \t]*#[ \t]*(?:else|elif|endif)\b", re.M | re.S)
_CPP = re.compile(
    r"^[ \t]*(?:class\s+\w+[^;({:]{0,300}[{:]|class\s+\w+\s*;|namespace\b|template\s*<|using\s+(?:namespace\s+)?\w+|(?:public|private|protected)\s*:"
    r"|#\s*include\s*<(?:c?std\w*|[a-z_]+)>|extern\s+\"C\"\s*$)|\b\w+::\w|\b(?:constexpr|noexcept|nullptr|virtual|typename|static_cast|operator\s*[^\w\s])", re.M)
_C_ONLY = re.compile(r"^[ \t]*(?:typedef\s+(?:struct|enum|union)\b|#\s*include\s*<\w+(?:/\w+)*\.h>|extern\b)|\b(?:restrict|_Bool|_Noreturn|_Static_assert)\b|\(\s*void\s*\)\s*;", re.M)
_C_SIGNS = re.compile(r"^[ \t]*#\s*(?:include|define|if|pragma)|^[ \t]*(?:typedef|extern|static)\b|^(?:[A-Za-z_]\w*[ \t*]+)+[A-Za-z_]\w*\([^()]*\)\s*\{", re.M)
# Classes of LaTeX and of Salesforce, and MySQL's table files, share their endings with Visual Basic 6.
_NOT_VB = re.compile(r"^[ \t]*\\(?:NeedsTeXFormat|Provides\w*Class|LoadClass|DeclareOption|newcommand|RequirePackage)\b|^[ \t]*(?:(?:public|private|global|virtual|abstract|(?:with|without|inherited)[ \t]+sharing)[ \t]+)+(?:class|interface|enum)\b[^\n]*\s*\{|\A\xfe\x01|\A\ufffd\x01", re.M | re.I)
# Czech word lists of TeX and groff, and the Czech settings of some programs, end in .cs like C#.
_NOT_CSHARP = re.compile(r"\A\ufeff?\s*%|^\\(?:patterns|hyphenation)\b|^[ \t]*\w+(?:::[\w-]+)+\s+(?:\"[^\"\n]*\";|\{)", re.M)
_MATLAB = re.compile(r"^[ \t]*(?:%|function\b|classdef\b|end\s*;?\s*$|(?:clc|clear|close\s+all|hold\s+on)\b|\.\.\.|\[?[\w, ]+\]?\s*=)", re.M)


def _without_block_comments(text):
    parts, at = [], 0
    while (start := text.find("/*", at)) >= 0:
        parts.append(text[at:start])
        stop = text.find("*/", start + 2)
        if stop < 0:
            return " ".join(parts)
        at = stop + 2
    return " ".join([*parts, text[at:]])


def _shared(name, text):
    end = ending(name)
    text = text[:400_000]
    code = _without_block_comments(text) if end in ("m", "h") else text
    if end == "m":
        # A C-style comment or @interface never starts MATLAB code; % and function never start Objective-C code.
        bare = re.sub(r"^[ \t]*//.*$", "", code, flags=re.M)
        if _OBJC.search(bare) or _METHOD.search(bare) or _C_SIGNS.search(bare) or code != text and not _MATLAB.search(bare):
            return "objc"
        return "matlab"
    if end == "h":
        code = re.sub(r"//.*", "", code)
        if _OBJC.search(_OBJC_ONLY.sub("", code)):
            return "objc"
        if _CPP.search(re.sub(r"^[ \t]*#\s*ifdef\s+__cplusplus.*?^[ \t]*#\s*endif", "", code, flags=re.M | re.S)):
            return "cpp"
        return "c" if _C_ONLY.search(code) else "cpp"
    if end == "ts" and re.match(r"\s*(?:<\?xml|<!DOCTYPE TS)", text):
        return "xml"  # Qt translation files share this ending
    if end == "cs" and _NOT_CSHARP.search(text):
        return None
    if end in ("cls", "frm") and _NOT_VB.search(text):
        return None
    if end == "ll" and re.search(r"^%%\s*$", text, re.M):
        return None  # a Lex scanner
    return next((l.id for l in LANGUAGES.values() if end in l.endings), None)


def language_of(name, text=""):
    """The language of a file. A shared ending falls back to the language that already had it."""
    found = LANGUAGES.get(_shared(name, text))
    if found and not found.ready:
        return next((l for l in LANGUAGES.values() if l.ready and ending(name) in l.endings), found)
    return found


def language_of_file(path):
    """The language of a file on disk. Only the beginning is read, and only when its ending is not enough."""
    with open(path, "rb") as f:
        head = f.read(400_000)
    return language_of(Path(path).name, head.decode("utf-16" if head[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8", "replace"))
