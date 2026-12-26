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
    out = subprocess.run([sys.executable, "analyze_json.py", str(path)], cwd=base, capture_output=True, text=True, check=True)
    return json.loads(out.stdout)


class JsonReader(unittest.TestCase):
    def test_sections_lines_and_words(self):
        r = read(base / "fixtures/settings.json")
        self.assertEqual(r["issues"], [])
        self.assertEqual([f["name"] for f in r["functions"]], ["Whole file", "name", "servers", "debug", "home"])
        servers = r["functions"][2]
        self.assertEqual((servers["line"], servers["end"]), (3, 8))
        self.assertIn("a list of 4 items, each with “address” and “port”", servers["rows"][0]["body"])
        bodies = [x["body"] for x in servers["rows"]]
        self.assertIn("“address” is set to the network address “10.0.0.1”", bodies)
        self.assertIn("…and 1 more item like these", bodies)
        self.assertIn("off (false)", r["functions"][3]["rows"][0]["body"])
        self.assertIn("web address", r["functions"][4]["rows"][0]["body"])

    def test_bad_json_is_reported_not_guessed(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "bad.json"
            p.write_text('{\n "a": 1,,\n}')
            r = read(p)
            self.assertEqual(r["functions"], [])
            self.assertIn("not valid JSON (line 2", r["issues"][0])

    def test_known_file_purpose(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "package.json"
            p.write_text('{"name": "x", "version": "1.2.3", "scripts": {"test": "node t.js"}}')
            r = read(p)
            self.assertIn("Node.js package file", r["functions"][0]["signature"])
            self.assertIn("version “1.2.3”", json.dumps(r["functions"][2]["rows"], ensure_ascii=False))


if __name__ == "__main__":
    unittest.main()
