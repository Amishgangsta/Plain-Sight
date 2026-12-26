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
import json, subprocess, sys, tempfile, unittest
from pathlib import Path

base = Path(__file__).resolve().parent


def read(path):
    out = subprocess.run([sys.executable, "analyze_har.py", str(path)], cwd=base, capture_output=True, text=True, check=True)
    return json.loads(out.stdout)


class HarReader(unittest.TestCase):
    def setUp(self):
        self.r = read(base / "fixtures/recording.har")
        self.code = "\n".join(self.r["code"])
        self.entries = {f["name"].split(" · ")[0]: f for f in self.r["functions"][2:]}

    def rows(self, n):
        return [(x["tag"], x["body"]) for x in self.entries[str(n)]["rows"]]

    def test_base64_answers_are_decoded_and_searchable(self):
        self.assertEqual(self.r["build"]["standard"], "HAR")
        self.assertEqual(self.r["issues"], [])
        self.assertIn("https://vid.example.com/v1?exp=1&sig=AB", self.code)
        self.assertIn('"shouldBlur": true', self.code)
        self.assertIn(("Decoded", "The answer is stored base64-encoded in the file. PlainSight decoded it to show it."), self.rows(1))
        self.assertIn(("Addresses", "2 web addresses inside the answer, 2 video addresses."), self.rows(1))

    def test_entry_numbers_count_from_one_with_the_index(self):
        self.assertEqual(len(self.entries), 6)
        self.assertIn("━━━ Entry 1  (index 0) ━━━", self.r["code"])
        self.assertIn("━━━ Entry 6  (index 5) ━━━", self.r["code"])

    def test_a_repeated_answer_is_named_not_shown_twice(self):
        self.assertIn(("Same", "The answer is exactly the same as entry 1's."), self.rows(2))
        self.assertEqual(self.code.count('"shouldBlur": true'), 1)
        self.assertIn(("Address", "https://vid.example.com/v1?exp=1&sig=AB"), self.rows(2))

    def test_pictures_missing_and_failed_answers_are_named(self):
        self.assertIn(("Kept", "The answer is a picture, kept in the file but not shown as text."), self.rows(3))
        self.assertIn(("Sent", "Sent 7 characters with the request."), self.rows(4))
        self.assertIn("https://example.com/x", self.code)
        self.assertIn(("Note", "The recording notes: not saved: the capture reached its size limit."), self.rows(5))
        self.assertIn(("Answer", "No answer: the request failed or was blocked."), self.rows(6))

    def test_address_list_and_summary(self):
        whole, addresses = self.r["functions"][:2]
        bodies = [x["body"] for x in whole["rows"]]
        self.assertIn("6 entries (requests and their answers) to 3 servers.", bodies)
        self.assertIn("Answers the recording did not keep: 1. Requests with no answer at all: 1.", bodies)
        self.assertIn("Text answers: 3, of them 2 stored base64-encoded and decoded here.", self.code)
        self.assertEqual(addresses["rows"][0]["body"], "vid.example.com: 2 addresses inside the answers")
        line = addresses["rows"][1]["line"]
        self.assertTrue(self.r["code"][line - 1].strip().startswith("https://vid.example.com/v1"))

    def recording(self, folder, text, url="https://a.example/1"):
        p = Path(folder) / "x.har"
        p.write_text(json.dumps(dict(log=dict(entries=[dict(
            request=dict(method="GET", url=url), response=dict(status=200, content=dict(mimeType="text/plain", text=text)))]))))
        return p

    def test_numeric_and_broken_addresses_do_not_stop_the_reader(self):
        with tempfile.TemporaryDirectory() as d:
            r = read(self.recording(d, "one https://[2001:db8::1] two https://[2001:db8::2]/a, three https://[broken/x", "https://[bad/y"))
            shown = [x["body"] for f in r["functions"] for x in f["rows"] if x["tag"] == "Address"]
            for address in ("https://[2001:db8::1]", "https://[2001:db8::2]/a", "https://[broken/x"):
                self.assertIn(address, shown)

    def test_ask_sends_the_lines_of_the_chosen_entry(self):
        import app, assistant_api
        project = app.Project(base / "fixtures/recording.har")
        doc = project.analyze(0)
        f = next(f for f in doc["functions"] if f["name"].startswith("4 "))
        payload = dict(task="ask", question="What is this?", provider="Claude", version=doc["version"], index=0, hash=doc["hash"],
                       line=f["line"], usr=f["usr"])
        prompt = assistant_api.handle(project, payload)["prompt"]
        self.assertIn("Network recording (HAR) excerpt", prompt)
        self.assertIn(f"{f['line']} | {doc['code'][f['line'] - 1]}", prompt)
        self.assertTrue(prompt.rstrip("\n").endswith(f"{f['end']} | {doc['code'][f['end'] - 1]}".rstrip("\n")))
        with self.assertRaisesRegex(ValueError, "C\\+\\+ and JavaScript"):
            assistant_api.handle(project, dict(payload, task="edit", provider="Local", question='Change "a" to "b"'))

    @unittest.skipUnless(sys.platform.startswith("linux"), "Uses Linux's own way to lower the limit")
    def test_too_little_memory_ends_with_a_clear_message(self):
        with tempfile.TemporaryDirectory() as d:
            p = self.recording(d, "x" * 150_000_000)
            run = ("import runpy, sys, platforms; limit = platforms.limit_memory; platforms.limit_memory = lambda _: limit(300 * 1024**2); "
                   "sys.argv = ['analyze_har.py', sys.argv[1]]; runpy.run_path('analyze_har.py', run_name='__main__')")
            out = subprocess.run([sys.executable, "-c", run, str(p)], cwd=base, capture_output=True, text=True)
            self.assertEqual((out.returncode, out.stderr.strip()), (1, "This recording needs too much memory to read. Try a smaller one."))

    def test_a_wrapped_line_counts_in_full_toward_the_cap(self):
        import analyze_har
        first = "z" * (analyze_har.WRAP + 25)
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "x.har"
            entries = [dict(request=dict(method="GET", url=f"https://a.example/{n}"),
                            response=dict(status=200, content=dict(mimeType="text/plain", text=text)))
                       for n, text in enumerate((first, "second answer"))]
            p.write_text(json.dumps(dict(log=dict(entries=entries))))
            old = analyze_har.MAX_TOTAL
            try:
                analyze_har.MAX_TOTAL = analyze_har.WRAP
                report = analyze_har.analyze(p)
            finally:
                analyze_har.MAX_TOTAL = old
        shown = "\n".join(report["code"])
        self.assertGreaterEqual(shown.count("z"), len(first))
        self.assertNotIn("second answer", shown)
        self.assertIn("the source pane is full", shown)

    def test_only_the_recording_on_screen_is_kept(self):
        import app
        app.cache.clear()
        try:
            with tempfile.TemporaryDirectory() as d:
                folder = Path(d)
                for n in range(8):
                    (folder / f"f{n}.json").write_text(json.dumps(dict(n=n)))
                for name in ("one.har", "two.har"):
                    (folder / name).write_text(json.dumps(dict(log=dict(entries=[dict(
                        request=dict(method="GET", url="https://a.example/" + name),
                        response=dict(status=200, content=dict(mimeType="text/plain", text=name)))]))))
                project = app.Project(folder)
                for n in range(8):
                    project.analyze(project.files.index(f"f{n}.json"), select=False)
                sources = [key[1].name for key in app.cache]
                project.analyze(project.files.index("one.har"))
                project.analyze(project.files.index("two.har"))
                self.assertEqual([key[1].name for key in app.cache if key[1].suffix.lower() == ".har"], ["two.har"])
                self.assertEqual([key[1].name for key in app.cache if key[1].suffix.lower() != ".har"], sources)
                project.analyze(project.files.index("f0.json"))
                self.assertFalse(any(key[1].suffix.lower() == ".har" for key in app.cache))
                self.assertIn("f0.json", [key[1].name for key in app.cache])
        finally:
            app.cache.clear()

    def test_a_background_reread_does_not_keep_a_stale_recording(self):
        import app
        app.cache.clear()
        try:
            with tempfile.TemporaryDirectory() as d:
                folder = Path(d)
                (folder / "note.json").write_text("{}")
                har = folder / "n.har"
                def write(text):
                    har.write_text(json.dumps(dict(log=dict(entries=[dict(
                        request=dict(method="GET", url="https://a.example/n"),
                        response=dict(status=200, content=dict(mimeType="text/plain", text=text)))]))))
                write("first answer")
                project = app.Project(folder)
                chosen = project.selected
                i = project.files.index("n.har")
                self.assertIn("first answer", "\n".join(project.analyze(i)["code"]))
                write("second answer")
                indexed = project.analyze(i, select=False)
                self.assertEqual(project.selected, i)
                self.assertIn("second answer", "\n".join(indexed["code"]))
                reloaded = "\n".join(project.analyze(i)["code"])
                self.assertIn("second answer", reloaded)
                self.assertNotIn("first answer", reloaded)
                project.analyze(project.files.index("note.json"))
                self.assertEqual(project.selected, project.files.index("note.json"))
                self.assertNotEqual(chosen, None)
        finally:
            app.cache.clear()

    def test_not_a_recording(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "x.har"
            p.write_text('{"a": 1}')
            self.assertIn("not a HAR file", read(p)["issues"][0])
            p.write_text("{")
            self.assertIn("not a valid HAR file", read(p)["issues"][0])
            p.write_bytes(b'{"log": {"entries": []}}' + b"\xa8\x00")
            self.assertIn("from byte 24 on it holds data that is not text", read(p)["issues"][0])


if __name__ == "__main__":
    unittest.main()
