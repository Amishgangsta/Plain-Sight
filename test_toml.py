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
"""TOML: the tests every language passes, and what is special in TOML."""
import unittest

import analyze_code, filetypes
from language_checks import checks

Common = checks(
    "toml", "toml",
    expected={
        "Top of the file": ["title is set to \"Tea Shop\"", "opened is set to the date 2019-03-14", "shop.owner is set to \"Ada Miller\"", "\"tax rate\" is set to 0.19"],
        "[opening]": ["opening is a group of 4 settings", "Entries 1 to 3: \"Monday\", \"Tuesday\" and \"Friday\"", "from is set to the time 09:00:00", "closed_on_holidays is set to on (true)"],
        "[till]": ["port is set to 8080 (written 0x1F90)", "largest_sale is set to 1000000", "greeting is set to \"Welcome to C:\\tea\" (the backslashes are ordinary characters)"],
        "[stock]": ["The settings below belong to the group stock", "highest_price is set to infinity", "checked_at is set to the date 2026-12-01 at 08:15:00 in the time zone UTC+01:00",
                    "suppliers is a list of 2 entries", "Entry 2 is set to \"Hill Farm\""],
        "[stock.scale]": ["serial is a group of 2 settings", "speed is set to 9600"],
        "[mail]": ["recipients is set to an empty list", "report.daily is set to on (true)"],
    },
    # A large file is the sample many times over. TOML sets every name only once, so only the list of products is repeated.
    once=r"(?s)\A.*?(?=^\[\[product\]\]$)",
    links=("Top of the file", "Top of the file"), good="[t%d]\na = %d\n", bad="x = = {{\n",
    deep=("a = ", "[", "1", "]", "", "[[x]]\n"))


def read(text, name="file"):
    report = analyze_code.analyze(text.encode(), filetypes.LANGUAGES["toml"], name)
    assert not report["build"]["faults"], report["build"]["faults"]
    return report


def rows(text, name="file"):
    return [r["body"] for f in read(text, name)["functions"] for r in f["rows"]]


class Toml(Common):
    def test_links_inside_a_file(self):
        """TOML holds only settings: no part of a file calls or names another in a way that is certain, so nothing is linked."""
        self.assertEqual([f["calls"] for f in read("[a]\nb = 'a'\n")["functions"]], [[]])

    def test_numbers(self):
        self.assertEqual(rows("a = +1_0\nb = -0x10\nc = 0o17\nd = -inf\ne = nan\nf = 6.0_1e+2"),
                         ["a is set to 10", "Not explained: “b = -0x10”", "c is set to 15 (written 0o17)", "d is set to minus infinity", "e is set to not a number (nan)", "f is set to 6.01e+2"])

    def test_texts(self):
        self.assertEqual(rows('a = "x\\ty"\nb = \'x\\ty\'\nc = """\\\n  one \\\n  two"""\nd = "\\u00e9"'),
                         ['a is set to "x\\ty"', 'b is set to "x\\ty" (the backslashes are ordinary characters)', 'c is set to "one two"', 'd is set to "é"'])
        self.assertEqual(rows('a = """\none\ntwo\nthree\nfour"""'), ['a is set to "one\\ntwo\\nthree\\nfour"'])
        self.assertEqual(rows('a = """\n' + "a line of a long text\n" * 4 + '"""'), ['a is set to a text of 4 lines that begins "a line of a long text"'])

    def test_keys(self):
        self.assertEqual(rows('"a.b" = 1\na.b = 2\n"" = 3\n\'c\' = 4'), ['"a.b" is set to 1', "a.b is set to 2", '"" is set to 3', "c is set to 4"])

    def test_dates(self):
        self.assertEqual(rows("a = 1979-05-27 07:32:00\nb = 07:32\nc = 1979-05-27T00:32:00.5-07:00"),
                         ["a is set to the date 1979-05-27 at 07:32:00", "b is set to the time 07:32", "c is set to the date 1979-05-27 at 00:32:00.5 in the time zone UTC-07:00"])

    def test_lists_and_groups(self):
        self.assertEqual(rows("a = [[1], [], {}]"), ["a is a list of 3 entries", "Entry 1 is a list of one entry", "Entry 1 is set to 1",
                                                     "Entries 2 to 3: an empty list and an empty group"])
        self.assertEqual(rows("a = {b.c = 1, b.d = 2}"), ["a is a group of one setting", "b.c is set to 1", "b.d is set to 2"])

    def test_tables(self):
        self.assertEqual(rows("[a]\n[b]\nx = 1\n[c.d]\n[[e]]\n[e.f]\nx = 1\n[[e]]"),
                         ["a is set to an empty group", "b is a group of one setting", "x is set to 1", "c.d is set to an empty group", "One more entry of the list e: entry number 1",
                          "e.f (in entry 1 of the list e) is a group of one setting", "x is set to 1", "One more entry of the list e: entry number 2"])

    def test_set_twice(self):
        self.assertEqual(rows("a = 1\na = 2"), ["a is set to 1", "Not valid TOML: a was already set above"])
        report = read("[t]\n[t]\nx = 1")
        self.assertEqual(report["functions"][1]["rows"][0]["body"], "Not valid TOML: the table t cannot be opened again")
        self.assertTrue(report["issues"])
        self.assertLess(*report["build"]["explained"])

    def test_closed_things_stay_closed(self):
        for text in ("a = {}\n[a.b]", "a = []\n[[a]]", "[a.b]\nx=1\n[a]\nb.y = 1", "a.b = 1\n[a]", "a = 1\na.b = 2", "a = {b = 1}\na.c = 2"):
            with self.subTest(text):
                self.assertTrue(any(r.startswith("Not valid TOML") for r in rows(text)), rows(text))

    def test_bad_values_are_not_explained(self):
        for text in ("a = 01", "a = yes", "a = 1979-02-30", "a = 25:00:00", 'a = "x\\q"', "a = 'x", "a = 1 b = 2", "a = 1__0", "a = .5", "= 1", "a", "[a", "[[a]"):
            with self.subTest(text):
                self.assertEqual(rows(text), [f"Not explained: “{text}”"])

    def test_broken_list_and_text(self):
        # A list that is never closed does not take the settings behind it with it; a text that never ends does.
        self.assertEqual(rows("a = [1,\nb = 2"), ["Not explained: “a = [1,”", "b is set to 2"])
        self.assertEqual(rows('a = """\nb = 2'), ["Not explained: “a = \"\"\" b = 2”"])
        self.assertEqual(rows('a = [\n  x,\n  ["y"]\n]\nb = 2'), ['Not explained: “a = [ x, ["y"] ]”', "b is set to 2"])

    def test_cargo(self):
        text = ('[package]\nname = "tea"\nedition = "2024"\nversion.workspace = true\n[dependencies]\nserde = "1.0"\nold = "=1.2.3"\nany = "*"\nbig = ">=1, <3"\n'
                'log = { version = "0.4", optional = true }\n[dev-dependencies.rand]\nfeatures = ["std"]\n[features]\ndefault = ["x"]\nx = ["dep:log", "serde/derive", "log?/std"]\n')
        said = rows(text, "Cargo")
        for sentence in ('The package is called "tea"', 'It is written for the "2024" edition of Rust', "version is taken from the workspace settings",
                         "The program needs the package serde: 1.0 or a newer one that fits together with it", "The program needs the package old: exactly version 1.2.3",
                         "The program needs the package any: any version", "The program needs the package big: at least 1 and below 3", "The program needs the package log: as set out below",
                         "Version: 0.4 or a newer one that fits together with it", "It is used only when a feature asks for it", "For testing and development only, the package rand: as set out below",
                         'With these extra features switched on: std', "Unless chosen otherwise, these are switched on: the feature x",
                         "The feature x switches on: the package log, the feature derive of serde and the feature std of log, if log is used"):
            self.assertIn(sentence, said)

    def test_dotted_package_settings(self):
        said = rows('[package]\nedition = "2021"\n[dependencies]\nserde.version = "1.0"\nserde.features = ["std"]\n', "Cargo")
        self.assertIn("The program needs the package serde: 1.0 or a newer one that fits together with it", said)
        self.assertIn("About the package serde: With these extra features switched on: std", said)

    def test_pyproject(self):
        text = ('[build-system]\nrequires = ["setuptools>=61"]\nbuild-backend = "setuptools.build_meta"\n[project]\nname = "tea"\nrequires-python = ">=3.9"\n'
                'dependencies = [\n  "requests[socks]>=2.0,<3",\n  "tomli ~= 2.0.1; python_version < \'3.11\'",\n  "rich",\n]\n[project.scripts]\ntea = "shop.main:run"\n'
                '[tool.ruff]\nline-length = 100\n[tool.poetry.dependencies]\npython = "^3.9"\nclick = "8.1"\n')
        said = rows(text)
        for sentence in ("Building the package needs these:", "The package setuptools: at least 61", "The tool \"setuptools.build_meta\" builds the package", "It needs Python: at least 3.9",
                         "The program needs these packages:", "The package requests: at least 2.0 and below 3, with its extras socks",
                         "The package tomli: 2.0.1 or a newer fix of it, only where this holds: “python_version < '3.11'”", "The package rich: any version",
                         "The command tea runs the function run from the module shop.main", "The settings of the tool ruff", "line-length is set to 100",
                         "It needs Python: 3.9 or a newer one that fits together with it", "The program needs the package click: exactly version 8.1"):
            self.assertIn(sentence, said)

    def test_versions_with_exceptions_and_choices(self):
        text = '[project]\nrequires-python = ">=3.8,!=3.9.*"\n[tool.poetry.dependencies]\nsphinx = "^7 || ^8"\n'
        said = rows(text)
        self.assertIn("It needs Python: at least 3.8 and no version that begins with 3.9", said)
        self.assertIn("The program needs the package sphinx: 7 or a newer one that fits together with it; or else 8 or a newer one that fits together with it", said)

    def test_no_guessing_of_the_kind(self):
        # A table called dependencies alone is not enough to call a file Cargo's.
        self.assertEqual(rows('[dependencies]\nserde = "1.0"'), ["dependencies is a group of one setting", 'serde is set to "1.0"'])
        self.assertIn('serde is set to "one"', rows('[package]\nedition = "2021"\n[dependencies]\nserde = "one"'))

    def test_different_values_read_differently(self):
        atoms = ['1', '"1"', "'1'", '1.0', '0x1', 'true', '"true"', '"on (true)"', 'inf', 'nan', '-inf', '1979-05-27', '"the date 1979-05-27"', '07:32:00', '[]', '{}', '"an empty list"',
                 '"a, b"', '"a\\nb"', "'a\\nb'", '"\\u0001"', "'\\u0001'"]
        values = atoms + [f"[{a}]" for a in atoms] + [f"[{a}, {b}]" for a in atoms[:8] for b in atoms[:8]] + [f"[[{a}], {b}]" for a in atoms[:6] for b in atoms[:6]] \
            + [f"[[{a}, {b}]]" for a in atoms[:6] for b in atoms[:6]] + [f"{{k = {a}}}" for a in atoms] + [f"{{k = {a}, m = {b}}}" for a in atoms[:6] for b in atoms[:6]]
        seen = {}
        for value in values:
            said = tuple((r["depth"], r["body"]) for f in read(f"v = {value}")["functions"] for r in f["rows"])
            # 1, "1" differ by their quotation marks; 0x1 says how it was written only when that changes the reading.
            seen.setdefault(said, []).append(value)
        same = [v for v in seen.values() if len(v) > 1]
        self.assertEqual([v for v in same if not all("0x1" in x or x.replace('"', "'") == v[0].replace('"', "'") for x in v[1:])], [])

    def test_long_lists_are_not_cut_off(self):
        names = [f"a-rather-long-feature-name-{i}" for i in range(20)]
        listed = "[\n" + "".join(f'"{n}",\n' for n in names) + "]"
        for text, file in (("[dependencies]\nx = { features = %s }" % listed, "Cargo"), ("y = " + listed.replace("\n", " "), "file")):
            said = " ".join(rows(text, file))
            self.assertNotIn("…", said)
            self.assertNotIn("Not explained", said)
            for n in names:
                self.assertIn(n, said)

    def test_many_tables(self):
        report = read("".join(f"[t{i}]\nx = {i}\n" for i in range(1200)))
        self.assertLessEqual(len(report["functions"]), 500)
        self.assertEqual(*report["build"]["explained"])


del Common  # its tests run once, as part of Toml, which replaces the one about links

if __name__ == "__main__":
    unittest.main()
