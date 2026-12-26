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
"""The answers File Lens writes ("Explain this") open as their own first page, with the files they are about after them."""

import hashlib, json, os, tempfile, unittest
from pathlib import Path

import answers
from app import Project

GOOD = dict(
    format="filelens-answers",
    version=1,
    madeBy="File Lens",
    kind="program",
    title="tool",
    label="Linux program",
    path="/usr/bin/tool",
    sha256="ab" * 32,
    intro="A program.",
    questions=[dict(title="What is it?", answers=[dict(tag="fact", text="A program.", proof=["64-bit"])])],
)


class Answers(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.folder = Path(self.temp.name)
        self.file = self.write(GOOD)

    def write(self, content, name="tool.answers.json"):
        p = self.folder / name
        p.write_text(json.dumps(content), encoding="utf-8")
        return p

    def test_opens_as_the_first_page(self):
        p = Project(self.file)
        r = p.analyze(0)
        self.assertEqual(r["answers"], GOOD)
        self.assertTrue(r["answered"])
        self.assertEqual((r["files"], r["functions"], r["code_state"]), (["tool.answers.json"], [], ""))

    def test_code_that_arrives_later_is_listed_and_opens_as_usual(self):
        p = Project(self.file)
        (self.folder / ".code.json").write_text('{"state":"working"}')
        self.assertEqual(p.analyze(0)["code_state"], "working")
        (self.folder / "code").mkdir()
        (self.folder / "code" / "0010_main.c").write_text("int main(void) { return 0; }\n")
        (self.folder / ".code.json").write_text('{"state":"ready"}')
        self.assertEqual(len(p.analyze(0)["files"]), 1)  # the code does not say yet what it was recovered from
        (self.folder / "code" / "index.md").write_text("# tool\n\nSHA-256 " + "ab" * 32 + ". 1 function\n")
        r = p.analyze(0)
        self.assertEqual((r["files"], r["code_state"]), (["tool.answers.json", "code/0010_main.c"], ""))
        code = p.analyze(1)
        self.assertNotIn("answers", code)
        self.assertTrue(code["answered"])
        self.assertIn("main", [f["name"] for f in code["functions"]])

    def test_other_files_in_the_folder_are_not_shown_as_its_code(self):
        (self.folder / "mine.c").write_text("int x;")
        (self.folder / "code").mkdir()
        (self.folder / "code" / "other.c").write_text("int y;")
        for index in ("SHA-256 " + "cd" * 32, "SHA-256 " + "ab" * 32 + "\nSHA-256 " + "CD" * 32, "ab" * 32):
            (self.folder / "code" / "index.md").write_text(index)
            self.assertEqual(Project(self.file).files, ["tool.answers.json"], index)

    def test_only_the_very_recording_is_shown(self):
        har = json.dumps(dict(log=dict(entries=[]))).encode()
        (self.folder / "x.har").write_bytes(har)
        (self.folder / "y.har").write_bytes(har)
        a = self.write(dict(GOOD, kind="recording", sha256=hashlib.sha256(har).hexdigest()), "x.har.answers.json")
        self.assertEqual(Project(a).files, ["x.har.answers.json", "x.har"])
        # Another recording with the same size and the same date takes its place.
        was = (self.folder / "x.har").stat()
        (self.folder / "new").write_bytes(har.replace(b"entries", b"ENTRIES"))
        os.utime(self.folder / "new", ns=(was.st_atime_ns, was.st_mtime_ns))
        os.replace(self.folder / "new", self.folder / "x.har")
        now = (self.folder / "x.har").stat()
        self.assertEqual((now.st_size, now.st_mtime_ns), (was.st_size, was.st_mtime_ns))
        self.assertEqual(Project(a).files, ["x.har.answers.json"])
        (self.folder / "x.har").write_bytes(har + b" ")
        self.assertEqual(Project(a).files, ["x.har.answers.json"])

    def test_states(self):
        for text, expected in (('{"state":"failed"}', "failed"), ('{"state":"stopped"}', "stopped"), ('{"state":"<b>"}', ""), ("[]", ""), ("x", "")):
            (self.folder / ".code.json").write_text(text)
            self.assertEqual(answers.code_state(self.folder), expected, text)

    def test_other_json_opens_as_before(self):
        self.assertIsNone(answers.read(self.write(dict(format="other"))))
        self.assertIsNone(answers.read(self.write([1, 2])))
        self.assertIsNone(answers.read(self.write(GOOD, "tool.json")))
        self.assertNotIn("answers", Project(self.write(dict(a=1), "other.answers.json")).analyze(0))

    def test_damaged_or_newer_answers_say_so(self):
        for change in (
            dict(questions=[dict(title="x", answers=[dict(tag="sure", text="x", proof=[])])]),
            dict(questions=[dict(title="x", answers=[dict(tag="fact", text="x", proof="x")])]),
            dict(questions=[dict(title="x", answers=[dict(tag="did", text="x", proof=["x"])])]),
            dict(questions=[dict(title="x", answers=[dict(tag="can", text="x", proof=[])])]),
            dict(questions=[dict(title="x", answers=[dict(tag="can", text="x", proof=[" "])])]),
            dict(kind="recording", questions=[dict(title="x", answers=[dict(tag="can", text="x", proof=["x"])])]),
            dict(questions=[None]),
            dict(title=5),
            dict(kind="other"),
        ):
            with self.assertRaisesRegex(ValueError, "incomplete"):
                Project(self.write(dict(GOOD, **change)))
        with self.assertRaisesRegex(ValueError, "newer PlainSight"):
            Project(self.write(dict(GOOD, version=2)))


if __name__ == "__main__":
    unittest.main()
