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
"""Every language of the shared reader: an everyday file, damaged and unusual files, and what is not explained."""
import json, random, re, subprocess, sys, tempfile, unittest
from pathlib import Path
import analyze_code, filetypes

base = Path(__file__).resolve().parent
ENDINGS = {"python": "py", "typescript": "ts", "c": "c", "csharp": "cs", "java": "java", "html": "html", "css": "css", "sql": "sql"}
# The languages added later have a test file each, test_<language>.py, which runs the tests below for its own language (language_checks.py).

# Sentences that must be there, by function or section: about each main thing an everyday file does.
EXPECTED = {
    "typescript": {
        "Top-level code": ["Use readFile from node:fs/promises", "The name Size stands for \"small\" or \"large\"", "It may have price (a number)", "The choice Closed, stored as 5",
                           "Define the class Shop, based on Store", "When \"click\" happens on the first page element matching \"#add\", run (a function, shown below)"],
        "Store.add": ["If item’s name is not set", "Stop Store.add and raise a new Error using \"a name is needed\"", "Return this object"],
        "load": ["Set text to the result of waiting for the result of calling readFile with path and \"utf8\"", "For each the parts name and sizes (default an empty list) in found", "Whatever happened above, finish with these steps"],
    },
    "c": {
        "Definitions": ["Use what stdio.h offers", "The fixed value MAX_ITEMS is 100", "The shortcut DOUBLE(x) stands for x times 2", "Each object has name (a list of 32 char)", "The choice CLOSED, stored as 5"],
        "add": ["Set it to new memory, as many bytes as the size of *it", "If it is not set", "Set it’s next to first"],
        "total": ["Start with it set to first. Repeat while it is set. After each round, set it to it’s next", "Only when the program is built with VERBOSE: line 50"],
        "main": ["Choose a case using now", "If no case matches", "Give back the memory of first", "Return EXIT_FAILURE if the result of calling total is greater than MAX_ITEMS, otherwise EXIT_SUCCESS"],
    },
    "csharp": {
        "Definitions": ["Use everything from System", "Each object holds Name and Price", "Every IStock must offer the function CountAsync(name), giving Task<int>", "Each object has Owner (string), starting as \"Ada\". Marked as: open to all code"],
        "Shop.Shop": ["Set Owner to owner"],
        "Shop.Add": ["If item is not set", "Set the entry at item’s Name in _items to list"],
        "Shop.Label": ["Return the outcome of the case chosen below using item’s Price", "Case more than 100"],
        "Shop.Save": ["Set writer to a new StreamWriter using path. It is closed at the end of this block", "Print the error e’s Message", "Rethrow the current exception"],
        "Program.Main": ["Set shop to a new Shop using \"Randy\""],
    },
    "java": {
        "Definitions": ["Use BufferedReader from java.io", "All objects of the class share TAX (double), starting as 0.19. Marked as: only for this class and set only once", "The choices are SMALL and LARGE", "Define how a new Shop is set up"],
        "Shop.add": ["Stop Shop.add and raise a new IllegalArgumentException using \"nothing to add\""],
        "Shop.price": ["Return net times (1 plus TAX) if stock has name, otherwise 0"],
        "Shop.load": ["Set parts to line split at each \",\"", "If the number of items in parts is less than 2", "Skip to the next loop round"],
        "Shop.describe": ["Choose a case using size", "Case SMALL", "Return \"small\""],
    },
    "css": {
        "@import url(\"base.css\")": ["Use the styles in base.css"],
        "body": ["Text color: #222", "Space around it: 0"],
        "a:hover": ["Text color: the shared value --accent"],
        "@media (max-width: 600px)": ["Only when the window is at most 600px wide", "It is not shown (this wins over other rules)"],
        "@keyframes pop": ["At 50% of the time"],
    },
    "html": {
        "The page": ["The title in the browser tab is \"Tea shop\"", "Use the styles in shop.css", "A link to https://example.com/help, opened in a new tab: \"Help\""],
        "main": ["A main heading: \"Our tea\"", "The picture tea.jpg, described as \"A cup of tea\"", "A form, sent to /order, with the method post",
                 "A number field, sent under the name count, must be filled in, with min set to \"1\" and max set to \"9\"", "When it is clicked", "Call count"],
        ".price": ["Its text is bold"],
        "count": ["Add 1 to orders", "Set document’s title to the text \"Orders: \" then orders"],
    },
    "sql": {
        "customers": ["Make the table customers", "name: text of up to 80 characters, must be filled in"],
        "SELECT customers": ["In all, it reads customers and orders", "With the matching rows of orders, if there are any, where orders.customer_id equals customers.id", "Sorted by spent from high to low", "At most 10 rows"],
        "UPDATE orders and 1 more": ["Change rows of orders, set paid to true, only rows where id equals 7"],
        "pay": ["In all, it changes orders", "Takes p_order (whole number). Gives back number", "If the last step found no row", "Call notify_owner with p_order", "Return v_total"],
    },
    "python": {"Shop.add": ["Add price times (1 plus TAX) to this object’s total"]},
}

# Samples with another name than everyday.<ending>.
SAMPLES = {}
# A function that calls another one in the same file.
LINKS = {"c": ("main", "add"), "csharp": ("Program.Main", "Shop.Add"), "java": ("Shop.load", "Shop.add"), "typescript": ("Top-level code", "load"), "sql": ("pay", "notify_owner"), "html": ("main", "count")}
# A small part that is repeated, and something that cannot be read, put between the repetitions.
GOOD = {"c": "int f%d(int a)\n{\n    return a + %d;\n}\n", "csharp": "class C%d { int F(int a) { return a + %d; } }\n", "java": "class C%d { int f(int a) { return a + %d; } }\n", "typescript": "function f%d(a: number) {\n  return a + %d;\n}\n",
        "css": ".c%d { width: %dpx; }\n", "sql": "CREATE TABLE t%d (a INTEGER DEFAULT %d);\n", "html": "<h2>part %d</h2><p>about %d</p>\n"}
BAD = {"c": "int g( {{{ ;\n", "csharp": "class ( {{ ;\n", "java": "class ( {{ ;\n", "typescript": "function ( {{ ;;\n", "css": "}}} .x { : ; \n}\n", "sql": "CREATE TABLE (((;\n", "html": "<p <<< </b>\n"}
# start, what is repeated, middle, its end, end; and a block that is opened again and again
DEEP = {
    "c": ("int main(void) { return ", "(", "1", ")", "; }", "if (a) {\n"), "csharp": ("class A { int F() { return ", "(", "1", ")", "; } }", "if (a) {\n"),
    "java": ("class A { int f() { return ", "(", "1", ")", "; } }", "if (a) {\n"), "typescript": ("const a = ", "[", "1", "]", ";", "if (a) {\n"),
    "css": ("a { width: ", "calc(", "1px", ")", "; }", "@media print {\n"), "sql": ("SELECT ", "(", "1", ")", ";", "BEGIN\n"),
    "html": ("", "<div>", "x", "</div>", "", "<ul><li>\n"), "python": ("x = ", "(", "1", ")", "", "(\n"),
}
# What may stand only once, at the top of a file.
ONCE = {"csharp": r"^(?:using|namespace) .*;$"}


def read(language, text, name="file"):
    return analyze_code.analyze(text if isinstance(text, bytes) else text.encode(), filetypes.LANGUAGES[language], name)


def everyday(language):
    return (base / "fixtures" / SAMPLES.get(language, f"everyday.{ENDINGS[language]}")).read_bytes()


def spoken_for(report):
    return {n for f in report["functions"] for r in f["rows"] for n in range(r["line"], r["end"] + 1)}


class Everyday(unittest.TestCase):
    def check_places(self, report, about):
        lines = len(report["code"])
        for f in report["functions"]:
            self.assertTrue(1 <= f["line"] <= f["end"] <= max(1, lines), (about, f["name"]))
            for r in f["rows"]:
                self.assertTrue(1 <= r["line"] <= r["end"] <= lines, (about, f["name"], r))
        json.dumps(report)

    def test_every_language_is_tested(self):
        ready = {l.id for l in filetypes.LANGUAGES.values() if l.ready} - {"cpp", "json", "js", "har"}
        self.assertEqual(ready, set(ENDINGS) | {l for l in ready if (base / f"test_{l}.py").is_file()})

    def test_everyday_files(self):
        for language in ENDINGS:
            with self.subTest(language):
                r = read(language, everyday(language), "everyday")
                self.assertEqual((r["issues"], r["build"]["faults"]), ([], []))
                self.assertEqual(*r["build"]["explained"])
                self.assertGreater(r["build"]["explained"][0], 20)
                self.check_places(r, language)
                rows = {f["name"]: [x["body"] for x in f["rows"]] for f in r["functions"]}
                for name, wanted in EXPECTED[language].items():
                    for sentence in wanted:
                        self.assertIn(sentence, rows[name], f"{language} {name}")
                # What is shown can be said in every language: it is remembered how each sentence was built.
                for f in r["functions"]:
                    for x in f["rows"]:
                        self.assertIn(x["body"], r["said"])

    def test_links_inside_a_file(self):
        for language, (caller, callee) in LINKS.items():
            r = read(language, everyday(language), "everyday")
            f = next(f for f in r["functions"] if f["name"] == caller)
            self.assertIn(callee, [n for c in f["calls"] for n in c["wanted"]], language)

    def test_empty_and_unreadable(self):
        for language in ENDINGS:
            with self.subTest(language):
                for text in ("", "\n", "   \n\n"):
                    r = read(language, text)
                    self.assertEqual((r["issues"], [f for f in r["functions"] if f["rows"]]), ([], []), repr(text))
                self.assertEqual(read(language, b"\x00\x01\x02abc\xff")["issues"], ["This is not a text file, so it cannot be read as source code."])
                text = everyday(language).decode()
                whole = [f["name"] for f in read(language, text)["functions"]]
                for data in (text.encode("utf-16"), text.replace("\n", "\r\n").encode(), b"\xef\xbb\xbf" + text.encode()):
                    self.assertEqual([f["name"] for f in read(language, data)["functions"]], whole)

    def test_damaged_files(self):
        """Cut off, with a line lost, or with stray signs: an answer that stays inside the file, and no line passed over in silence."""
        chance = random.Random(7)
        for language in ENDINGS:
            text = everyday(language).decode()
            lines = text.split("\n")
            broken = [text[: len(text) * i // 5] for i in range(1, 5)]
            for _ in range(6):
                at = chance.randrange(12, len(lines))
                broken.append("\n".join(lines[:at] + lines[at + 1 :]))
                at = chance.randrange(len(text) // 4, len(text))
                broken.append(text[:at] + chance.choice(("}", ")", "{", "(", '"', "'", "<", ">", ";", "/*", "\x01", "é")) + text[at:])
            for i, data in enumerate(broken):
                with self.subTest(language, i=i):
                    r = read(language, data)
                    self.check_places(r, language)
                    self.assertEqual(r["build"]["faults"], [])
                    done, all_ = r["build"]["explained"]
                    self.assertLessEqual(done, all_)
                    if not r["issues"]:  # nothing reported as unreadable: then what is not explained must be shown as such
                        self.assertTrue(done == all_ or any(x["tag"] == "Review" for f in r["functions"] for x in f["rows"]) or "the code “" in json.dumps(r["said"], ensure_ascii=False), data[-200:])

    def test_one_bad_part_leaves_the_rest(self):
        for language, text in GOOD.items():
            parts = [text % (i, i) for i in range(40)]
            r = read(language, "".join(parts[:20]) + BAD[language] + "".join(parts[20:]))
            fine = sum(1 for f in r["functions"] for x in f["rows"] if x["tag"] != "Review")
            self.assertGreaterEqual(fine, 38, language)


class LargeAndDeep(unittest.TestCase):
    """Run the way the app runs it: explained, or a clear message, within a minute and never a crash."""
    def run_all(self, language):
        start, more, middle, less, end, block = DEEP[language]
        body = everyday(language).decode()
        if language in ONCE:
            body = re.sub(ONCE[language], "", body, flags=re.M)
        texts = [start + more * n + middle + less * n + end for n in (300, 10_000)] + [block * 5000, body * (1_000_000 // len(body))]
        with tempfile.TemporaryDirectory() as d:
            for i, text in enumerate(texts):
                file = Path(d) / f"{i}.{ENDINGS[language]}"
                file.write_text(text, encoding="utf-8")
                r = subprocess.run([sys.executable, "-X", "utf8", "analyze_code.py", str(file)], cwd=base, capture_output=True, timeout=60)
                self.assertEqual(r.returncode, 0, (i, r.stderr[-300:]))
                report = json.loads(r.stdout)
                self.assertTrue(report["functions"] or report["issues"], i)
                if i == 3:
                    self.assertEqual((report["issues"], report["build"]["faults"]), ([], []))


for _language in ENDINGS:
    setattr(LargeAndDeep, "test_" + _language, lambda self, language=_language: self.run_all(language))


if __name__ == "__main__":
    unittest.main()
