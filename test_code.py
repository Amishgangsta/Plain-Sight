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
"""The shared reader: file types, parsers, steps, what is not explained, damaged files, and the app around it."""
import dataclasses, json, re, subprocess, sys, tempfile, unittest
from pathlib import Path
from unittest import mock
import analyze_code, app, assistant_api, filetypes, grammars
from phrases import P, Phrase, clip, few, listed, q

base = Path(__file__).resolve().parent
PYTHON = filetypes.LANGUAGES["python"]


def switched_on(*names):
    """These languages as they will be once their step is finished."""
    return mock.patch.dict(filetypes.LANGUAGES, {n: dataclasses.replace(filetypes.LANGUAGES[n], ready=True) for n in names})


def read(text, name="file"):
    return analyze_code.analyze(text if isinstance(text, bytes) else text.encode(), PYTHON, name)


def steps(report, function="Top-level code"):
    return [r["body"] for r in next(f for f in report["functions"] if f["name"] == function)["rows"]]


class FileTypes(unittest.TestCase):
    def test_what_is_offered(self):
        ready = [l.id for l in filetypes.LANGUAGES.values() if l.ready]
        self.assertEqual(ready[:4], ["cpp", "json", "js", "har"])
        self.assertTrue({"cpp", "cc", "cxx", "c++", "hpp", "hh", "hxx", "h", "ipp", "inl", "tpp", "json", "js", "har"} <= set(filetypes.endings()))
        for l in filetypes.LANGUAGES.values():
            for e in l.endings:
                self.assertEqual(filetypes.offered("a." + e.upper()), any(o.ready and e in o.endings for o in filetypes.LANGUAGES.values()))
        self.assertFalse(filetypes.offered("notes.txt") or filetypes.offered("py") or filetypes.offered(".py"))

    def test_all_thirty_are_listed(self):
        wanted = """Python TypeScript C C# Java HTML CSS SQL Rust Go Kotlin Swift PHP Assembly Smali Lua Bash PowerShell Ruby Dart R MATLAB
            Objective-C COBOL XML YAML TOML WebAssembly""".split() + ["Visual Basic .NET", "Visual Basic 6", "LLVM IR"]
        self.assertEqual({l.label for l in filetypes.LANGUAGES.values()} - {"C++", "JSON", "JavaScript", "HAR"}, set(wanted))

    def test_shared_endings(self):
        cases = [
            ("a.h", "#pragma once\n#include <vector>\nnamespace x { class A; }\n", "cpp"),
            ("a.h", "#ifndef A_H\n#define A_H\n#include <stdint.h>\n#ifdef __cplusplus\nextern \"C\" {\n#endif\ntypedef struct { int x; } point;\nvoid f(void);\n#endif\n", "c"),
            ("a.h", "#import <Foundation/Foundation.h>\n@interface A : NSObject\n- (void)go;\n@end\n", "objc"),
            ("a.h", "int add(int a, int b);\n", "cpp"),
            ("a.m", "% area\nfunction y = f(x)\n  y = x' * 2;\nend\n", "matlab"),
            ("a.m", "x = 1:10;\nplot(x)\n", "matlab"),
            ("a.m", "/* @interface */\n#import \"A.h\"\nint main() { return 0; }\n", "objc"),
            ("a.m", "// note\n@implementation A\n@end\n", "objc"),
            ("a.ts", "export const a: number = 1\n", "typescript"),
            ("a.ts", "<?xml version=\"1.0\"?>\n<!DOCTYPE TS>\n<TS></TS>\n", "xml"),
            ("a.ll", "define i32 @f() {\n  ret i32 0\n}\n", "llvm"),
        ]
        with switched_on(*filetypes.LANGUAGES):
            for name, text, language in cases:
                self.assertEqual(filetypes.language_of(name, text).id, language, text)
            self.assertIsNone(filetypes.language_of("a.ll", "%{\n%}\n%%\n[a-z]+ ;\n%%\n"))
        # Until its step is finished, a language changes nothing for the endings others already have.
        with mock.patch.dict(filetypes.LANGUAGES, {n: dataclasses.replace(filetypes.LANGUAGES[n], ready=False) for n in ("c", "objc")}):
            self.assertEqual({filetypes.language_of(n, t).id for n, t, _ in cases if n == "a.h"}, {"cpp"})

    def test_detection_stays_quick(self):
        for text in ("/*" * 200_000, "\n" * 400_000, "class a " * 50_000, "x" * 400_000, "a::" * 130_000, "[" + "a, " * 130_000):
            r = subprocess.run([sys.executable, "-c", "import sys, filetypes\nt = sys.stdin.read()\nfor n in ('a.h', 'a.m'): filetypes.language_of(n, t)"],
                               input=text, text=True, cwd=base, timeout=20)
            self.assertEqual(r.returncode, 0)

    def test_every_parser_is_here(self):
        for name in sorted({l.grammar for l in filetypes.LANGUAGES.values() if l.grammar} | {"tsx"}):
            self.assertIsNotNone(grammars.path(name), name)
            self.assertGreater(grammars.load(name).node_kind_count, 5, name)


class Phrases(unittest.TestCase):
    def test_text_and_structure(self):
        a = P("Set {0} to {1}", "x", P("{0} plus {1}", "a {1}", "1"))
        self.assertEqual(a, "Set x to a {1} plus 1")
        self.assertEqual(a.tree(), ["Set {0} to {1}", "x", ["{0} plus {1}", "a {1}", "1"]])
        self.assertEqual(listed(["a", "b", "c"]), "a, b and c")
        self.assertEqual(few("abcdefgh"), "a, b, c, d, e, f and 2 more")
        self.assertIsInstance(few("ab"), Phrase)

    def test_quoting_and_cutting(self):
        self.assertEqual(q('say "hi"\n'), '“say "hi"\\n”')
        for text in ('Print "' + "a" * 600 + '"', "Print “" + "a" * 600 + "”"):
            cut = clip(text)
            self.assertLessEqual(len(cut), 401)
            self.assertIn(cut[-2:], ('…"', "…”"))


class Reader(unittest.TestCase):
    def test_everyday_file(self):
        r = analyze_code.analyze((base / "fixtures/everyday.py").read_bytes(), PYTHON, "everyday")
        self.assertEqual((r["issues"], r["build"]["faults"]), ([], []))
        self.assertEqual(*r["build"]["explained"])
        self.assertIn("Add price times (1 plus TAX) to this object’s total", steps(r, "Shop.add"))
        self.assertIn("If this file is started directly", steps(r))
        # The flowchart needs to know which "Otherwise" has a condition of its own.
        rows = next(f for f in r["functions"] if f["name"] == "Shop.add")["rows"]
        self.assertEqual([(x["body"], x.get("test")) for x in rows if x["tag"] == "Else"],
                         [("Otherwise, if item is in this object’s orders and price is set", True), ("Otherwise", None)])
        for f in r["functions"]:
            for row in f["rows"]:
                self.assertTrue(f["line"] <= row["line"] <= row["end"] <= f["end"] <= len(r["code"]), row)
        shop = r["classes"][0]
        self.assertEqual([f["name"] for f in shop["fields"]], ["open_days", "name", "orders", "owner"])
        add = next(f for f in r["functions"] if f["name"] == "Shop.add")
        self.assertEqual((add["owner"], add["fieldRefs"][0]), (shop["usr"], shop["usr"] + ".orders"))
        self.assertIn(add["name"], [n for c in r["functions"][0]["calls"] for n in c["wanted"]])  # links.js makes the link

    def test_nothing_is_passed_over(self):
        from rules.python import Python

        text = "a = 1\nwhile a:\n    print(a)\n    del a\nb = 2\n"
        # No rule for loops: the whole loop is shown as not explained.
        with mock.patch.object(Python, "step_while_statement", None):
            r = read(text)
        self.assertIn("Not explained: “while a: print(a) del a”", steps(r))
        self.assertEqual(r["build"]["explained"], [2, 5])
        # A rule that forgets what is inside: the reader notices the lines nobody spoke for.
        with mock.patch.object(Python, "step_while_statement", lambda self, n, s: s.add("Loop", P("Repeat forever"), n, n.child_by_field_name("body"))):
            r = read(text)
        self.assertEqual(steps(r), ["Set a to 1", "Repeat forever", "Not explained: “print(a) del a”", "Set b to 2"])
        self.assertEqual(r["build"]["explained"], [3, 5])

        # A rule that fails: only its own step is lost, and the failure is on record.
        def fails(self, n, s):
            s.add("Loop", P("Repeat forever"), n)
            raise IndexError("no such part")

        with mock.patch.object(Python, "step_while_statement", fails):
            r = read(text)
        self.assertEqual(steps(r), ["Set a to 1", "Not explained: “while a: print(a) del a”", "Set b to 2"])
        self.assertEqual(r["build"]["faults"], ["line 2, while_statement: IndexError: no such part"])
        # A value without a rule is shown as code inside its step.
        with mock.patch.object(Python, "say_integer", lambda self, n: self.r.unknown(n)):
            r = read("a = 1\n")
        self.assertEqual((steps(r), r["build"]["explained"]), (["Set a to the code “1”", "Not explained: “a = 1”"], [0, 1]))

    def test_damaged_and_unusual_files(self):
        self.assertEqual(read("")["functions"], [])
        self.assertEqual(read("# only a remark\n")["build"]["explained"], [0, 0])
        self.assertEqual(read(b"\x00\x01abc")["issues"], ["This is not a text file, so it cannot be read as source code."])
        for data in ("\ufeffx = 'é'\n".encode("utf-16-le"), "x = 'é'\n".encode("cp1252"), "\ufeffx = 'é'\n".encode()):
            self.assertEqual(steps(read(data)), ['Set x to "é"'])
        self.assertEqual([len(read(b"a = 1" + end + b"b = 2" + end)["code"]) for end in (b"\n", b"\r\n", b"\r")], [3, 3, 3])
        r = read("def good():\n    return 1\n\n)(\n\ndef fine():\n    return 2\n")
        self.assertEqual(r["issues"], ["Line 4: this part could not be read as Python."])
        self.assertEqual(steps(r, "fine"), ["Return 2"])
        # Breaks that make the parser give up on the file as a whole: the functions that are complete still count.
        text = "".join(f"def f{i}(a):\n    if a:\n        return {i}\n    return a\n\n\n" for i in range(40))
        for broken in (text + "class A(\n    def (:\n", "class A(\n    def (:\n" + text, text[:300] + "([{\n" + text[300:]):
            r = read(broken)
            self.assertTrue(r["issues"])
            spoken = {n for f in r["functions"] for row in f["rows"] for n in range(row["line"], row["end"] + 1)} | {f["line"] for f in r["functions"]}
            self.assertGreaterEqual(len(spoken), r["build"]["explained"][1])
        # Half a condition inside one method: every other method and class is still explained.
        r = read(text + "class A:\n    def g(self, n):\n        if n:\n            return 1\n        elif n ==     save = 2\n        return 3\n\n    def h(self):\n        return 4\n")
        self.assertTrue({f"f{i}" for i in range(40)} <= {f["name"] for f in r["functions"]})
        self.assertGreaterEqual(len(read(text + "class A(\n    def (:\n")["functions"]), 40)
        r = read("x = " + "(" * 50_000 + "1" + ")" * 50_000)
        self.assertTrue(r["functions"] or r["issues"])

    def test_deep_nesting_as_a_program(self):
        """Run the way the app runs it: explained, or a clear message, but never a crash."""
        with tempfile.TemporaryDirectory() as d:
            file = Path(d) / "deep.py"
            for depth in (300, 2500, 30_000):
                for start, end in (("(", ")"), ("[", "]"), ("f(", ")"), ("lambda: ", ""), ("{1: ", "}"), ("not ", "")):
                    file.write_text("x = " + start * depth + "1" + end * depth)
                    r = subprocess.run([sys.executable, "-X", "utf8", "analyze_code.py", str(file)], cwd=base, capture_output=True, text=True, timeout=60)
                    self.assertEqual(r.returncode, 0, (depth, start, r.stderr[-300:]))
                    report = json.loads(r.stdout)
                    self.assertTrue(report["functions"] if depth == 300 else report["functions"] or report["issues"], (depth, start))

    def test_missing_parser_is_said(self):
        with mock.patch.object(grammars, "path", return_value=None):
            self.assertEqual(read("a = 1\n")["issues"], ["The parser for Python is missing. Install PlainSight again."])


class InTheApp(unittest.TestCase):
    def project(self, files):
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        for name, text in files.items():
            (folder / name).write_text(text, encoding="utf-8")
        return folder

    def test_a_language_not_ready_is_refused(self):
        with mock.patch.dict(filetypes.LANGUAGES, {"python": dataclasses.replace(PYTHON, ready=False)}):
            folder = self.project({"a.py": "a = 1\n"})
            with self.assertRaisesRegex(ValueError, r"^PlainSight cannot read this kind of file. It reads C\+\+, JSON, JavaScript, HAR"):
                app.Project(folder / "a.py")
            with self.assertRaisesRegex(ValueError, "^This folder has no files PlainSight can read."):
                app.Project(folder)

    def test_reading_and_asking(self):
        folder = self.project({"a.py": "def go():\n    return 1\n", "b.cpp": "int main() { return 0; }\n"})
        with switched_on("python"):
            project = app.Project(folder)
            self.assertEqual(project.files, ["a.py", "b.cpp"])
            r = project.analyze(0)
            self.assertEqual((r["build"]["standard"], r["build"]["view"]), ("Python", "functions"))
            self.assertEqual(project.symbols(0)["functions"][0]["name"], r["functions"][0]["name"])
            go = next(f for f in r["functions"] if f["name"] == "go")
            asked = dict(task="ask", question="What is this?", version=project.version, index=0, hash=r["hash"], line=go["line"], usr=go["usr"], provider="Claude")
            prompt = assistant_api.handle(project, asked)["prompt"]
            self.assertTrue(prompt.endswith("Python excerpt\n1 | def go():\n2 |     return 1\n"), prompt[-90:])
            with self.assertRaisesRegex(ValueError, "Changes can be previewed"):
                assistant_api.handle(project, dict(asked, task="edit", provider="Local", question='Change "1" to "2"'))

    def test_too_slow_is_said(self):
        with mock.patch.object(app.subprocess, "run", side_effect=subprocess.TimeoutExpired("x", 1)):
            with self.assertRaisesRegex(ValueError, "^Reading this file took too long. Try a smaller file.$"):
                app.run(["x"])


if __name__ == "__main__":
    unittest.main()
