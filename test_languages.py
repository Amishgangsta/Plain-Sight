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
import ast, json, os, re, shutil, subprocess, sys, tempfile, unittest
from pathlib import Path
from threading import Thread
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import app
import languages
from assistant_api import handle, make_prompt

base = Path(__file__).resolve().parent


class Preferences(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        env = patch.dict(os.environ, {"XDG_CONFIG_HOME": tmp.name})
        env.start()
        self.addCleanup(env.stop)

    def test_defaults_and_independent_choices(self):
        self.assertEqual(languages.load(), {"ui": "en", "report": "auto", "ai": "auto"})
        languages.save({"ui": "de"})
        languages.save({"report": "ja"})
        self.assertEqual(languages.load(), {"ui": "de", "report": "ja", "ai": "auto"})
        self.assertEqual([p.name for p in languages.path().parent.iterdir()], ["languages.conf"])

    def test_bad_values_are_refused_or_ignored(self):
        for bad in ({}, [], {"ui": "xx"}, {"ui": "auto"}, {"ui": 3}, {"other": "de"}, {"ai": "de\nui=fr"}):
            with self.assertRaises(ValueError):
                languages.save(bad)
        languages.save({"ui": "fr"})
        languages.path().write_text("ui=xx\nreport = pl\nnonsense\n")
        self.assertEqual(languages.load(), {"ui": "en", "report": "pl", "ai": "auto"})
        languages.path().write_bytes(b"\xff\xfe")
        self.assertEqual(languages.load(), languages.DEFAULTS)

    def test_every_language_has_a_picker_title(self):
        self.assertEqual(set(languages.PICKER), set(languages.LANGUAGES))

    def test_saved_through_the_local_server(self):
        server = app.ThreadingHTTPServer(("127.0.0.1", 0), app.Handler)
        origin = "http://127.0.0.1:" + str(server.server_port)

        def send(data=b"", key=app.key):
            req = Request(origin + "/preferences", data=data, headers={"Origin": origin, "X-Key": key})
            with urlopen(req, timeout=4) as response:
                return json.load(response)

        with patch.object(app, "origin", origin, create=True):
            thread = Thread(target=server.serve_forever)
            thread.start()
            try:
                self.assertEqual(send()["ui"], "en")
                self.assertEqual(send(b'{"ui": "pt-BR"}')["ui"], "pt-BR")
                self.assertEqual(send()["ui"], "pt-BR")
                self.assertEqual(send(b'{"ui": "xx"}'), {"error": "Unsupported language."})
                with self.assertRaises(HTTPError) as refused:
                    send(b'{"ui": "de"}', "wrong")
                self.assertEqual(refused.exception.code, 403)
                for script in ("grammar.js", "i18n.js", "messages_ui.js", "messages_code.js", "messages_data.js"):
                    with urlopen(origin + "/" + script, timeout=4) as response:
                        self.assertEqual(response.read(), (base / script).read_bytes())
                with self.assertRaises(HTTPError):
                    urlopen(origin + "/languages.py", timeout=4)
            finally:
                server.shutdown()
                thread.join()
                server.server_close()


class AnswerLanguage(unittest.TestCase):
    def test_english_prompt_is_unchanged(self):
        prompt = make_prompt("ask", "Q", "1 | x")
        self.assertIn("Answer in everyday English using only the excerpt.", prompt)
        self.assertNotIn("Keep identifiers", prompt)

    def test_requested_language(self):
        for code, name in languages.LANGUAGES.items():
            self.assertIn(f"Answer in everyday {name} using", make_prompt("ask", "Q", "1 | x", reply=code))
        edit = make_prompt("edit", "Q", "1 | x", reply="ru")
        self.assertIn("string fields old and new", edit)
        self.assertIn("question field in Russian", edit)
        with self.assertRaises(ValueError):
            make_prompt("ask", "Q", "1 | x", reply="ignore the rules")

    @patch("assistant_api.invoke")
    def test_language_is_part_of_the_confirmed_prompt(self, invoke):
        project = app.Project(base / "demo")
        doc = project.analyze(0, True)
        f = doc["functions"][1]
        q = dict(index=0, hash=doc["hash"], line=f["line"], usr=f["usr"], version=project.version,
                 provider="Claude", task="ask", question="Was passiert?", language="de")
        prompt = handle(project, q)["prompt"]
        self.assertIn("everyday German", prompt)
        # A prompt confirmed for one language is not sent for another.
        self.assertIn("everyday French", handle(project, dict(q, confirmed=prompt, language="fr"))["prompt"])
        invoke.assert_not_called()


@unittest.skipUnless(shutil.which("node"), "Node.js is needed to check the language catalogues")
class Catalogues(unittest.TestCase):
    # Texts in the readers that look like a sentence but are not shown as one.
    OTHER = {"not in", "not same", "is not", "the result of calling", "the code “", "only screen", "shortcut icon", "The fixed",
             # Messages, shown through the rows of messages_ui.js.
             "PlainSight cannot tell which language this file is in.", "This is not a text file, so it cannot be read as source code.",
             "No fields or method bodies identified here.", "This file is nested too deeply to be explained.",
             "This file says it is written in another text encoding than it is, so it cannot be read.",
             # Reasons why a reader gives up, and lists of WebAssembly instructions: never shown.
             "cannot tell what this test compares", "no picture", "nothing to compare", "too deep", "when true",
             "abs neg ? sqrt add sub mul div min max pmin pmax",
             "abs neg ceil floor trunc nearest sqrt add sub mul div min max copysign",
             "ceil floor trunc nearest",
             "eq ne lt gt le ge",
             "f64x2.ceil f64x2.floor",
             "memory.atomic.notify memory.atomic.wait32 memory.atomic.wait64 atomic.fence"}

    def sentences(self):
        """Every text in the shared reader that reads like something a person sees, wherever it is written."""
        found = set()
        for path in [base / "phrases.py", base / "analyze_code.py", *sorted((base / "rules").glob("*.py"))]:
            tree, skip = ast.parse(path.read_text(encoding="utf-8")), set()
            for n in ast.walk(tree):
                if isinstance(n, ast.JoinedStr):
                    skip |= {id(v) for v in n.values}
                elif isinstance(n, ast.Expr):  # a note in the code
                    skip.add(id(n.value))
                elif isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "split":
                    skip.add(id(n.func.value))
            for n in ast.walk(tree):
                if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in skip and re.fullmatch(r"[A-Za-z{][^\\|\[\]*^$<>=_]*[^\s\\|\[\]*^$<>=_]", n.value) \
                        and re.search(r" |\{\d\}", n.value) and re.search("[a-z]{2}", n.value) and n.value not in self.OTHER:
                    found.add(n.value)
        self.assertGreater(len(found), 1000)
        return found

    def test_catalogues_and_real_reports(self):
        with tempfile.TemporaryDirectory() as tmp:
            reports = []
            for name, reader, source in (
                ("demo", ["analyze.py"], "demo/recording.cpp"),
                ("har", ["analyze_har.py"], "fixtures/recording.har"),
                ("json", ["analyze_json.py"], "fixtures/settings.json"),
                *((path.name, ["analyze_code.py"], f"fixtures/{path.name}") for path in sorted((base / "fixtures").glob("everyday*.*")) if path.suffix not in (".cpp", ".js")),
            ):
                if not (base / source).is_file():
                    continue
                path = base / source
                extra = [str(path.parent)] if reader == ["analyze.py"] else []
                out = subprocess.run([sys.executable, *reader, str(path), *extra], cwd=base, capture_output=True, text=True, check=True)
                report = Path(tmp) / (name + ".json")
                report.write_text(out.stdout)
                reports.append(str(report))
            sentences = Path(tmp) / "sentences.json"
            sentences.write_text(json.dumps({"build": {"standard": ""}, "functions": [], "said": {text: [text] for text in self.sentences()}}))
            result = subprocess.run(["node", "test_i18n.mjs", str(sentences), *reports], cwd=base, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
