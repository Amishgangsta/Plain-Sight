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
"""Loading a parser leaves Python's own html and xml modules alone, so an HTML file can still be read."""
import subprocess, sys, unittest
from pathlib import Path

import analyze_code, filetypes, grammars

base = Path(__file__).resolve().parent
check = unittest.TestCase()  # the same checks, for use in the fresh processes


def load_every_parser():
    """Every parser file that is shipped; without the desktop app's package, every parser a language names."""
    folder = grammars._folder("plainsight_grammars")
    if folder:
        names = sorted(f.name.split(".")[0] for f in folder.iterdir() if f.name.endswith((".abi3.so", ".pyd")))
    else:
        names = sorted({l.grammar for l in filetypes.LANGUAGES.values() if l.grammar} | {"tsx"})
    check.assertTrue(names, "no parsers found")
    for name in names:
        check.assertGreater(grammars.load(name).node_kind_count, 5, name)


def read_html():
    r = analyze_code.analyze((base / "fixtures/everyday.html").read_bytes(), filetypes.LANGUAGES["html"], "everyday")
    check.assertEqual((r["issues"], r["build"]["faults"]), ([], []))
    explained, lines = r["build"]["explained"]
    check.assertEqual(explained, lines)
    check.assertGreater(lines, 0)


def python_imported_first():
    import html, xml

    before = {m.__name__: (m, dict(vars(m))) for m in (html, xml)}
    for turn in (1, 2):  # the second load of a parser can write into a module that has its name
        load_every_parser()
        for name, (module, had) in before.items():
            check.assertIs(sys.modules.get(name), module, f"round {turn}: {name} was replaced")
            has = vars(module)
            changed = sorted(k for k in had.keys() | has.keys() if k not in had or k not in has or had[k] is not has[k])
            check.assertEqual(changed, [], f"round {turn}: {name} was changed")
        check.assertEqual(sys.modules["html"].unescape("&lt;"), "<")
    read_html()


def parsers_loaded_first():
    """The order of the original crash: the parsers come before Python's html and xml."""
    check.assertEqual([n for n in ("html", "xml") if n in sys.modules], [], "already imported, so this would prove nothing")
    load_every_parser()
    load_every_parser()
    read_html()
    import html

    check.assertEqual(html.unescape("&lt;"), "<")


class Loader(unittest.TestCase):
    def in_a_fresh_process(self, case):
        """So that what other tests have imported or loaded does not count."""
        r = subprocess.run([sys.executable, "-c", f"import test_loader\ntest_loader.{case.__name__}()"],
                           capture_output=True, text=True, cwd=base, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_pythons_modules_are_unchanged(self):
        self.in_a_fresh_process(python_imported_first)

    def test_parsers_loaded_before_python_modules(self):
        self.in_a_fresh_process(parsers_loaded_first)


if __name__ == "__main__":
    unittest.main()
