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
import json, shutil, subprocess, tempfile, unittest
from pathlib import Path

base = Path(__file__).resolve().parent


def read(path):
    out = subprocess.run(["node", "analyze_js.mjs", str(path)], cwd=base, capture_output=True, text=True, check=True)
    return json.loads(out.stdout)


@unittest.skipUnless(shutil.which("node"), "Node.js is needed to read JavaScript")
class JsReader(unittest.TestCase):
    def test_everyday_steps(self):
        r = read(base / "fixtures/everyday.js")
        self.assertEqual(r["issues"], [])
        self.assertEqual(r["build"]["standard"], "JavaScript")
        names = [f["name"] for f in r["functions"]]
        self.assertEqual(names, ["Top-level code", "Account.constructor", "Account.deposit", "Account.withdraw", "grade"])
        fn = {f["name"]: f for f in r["functions"]}
        deposit = [x["body"] for x in fn["Account.deposit"]["rows"]]
        self.assertEqual(deposit, ["If amount is at most 0", "Stop Account.deposit and raise the error \"amount must be positive\"",
                                   "Add amount to this object’s balance", "Add amount to the end of this object’s history"])
        self.assertEqual(fn["Account.deposit"]["purpose"]["text"], "Adds money to the account.")
        self.assertIn("Case 10 or 9", [x["body"] for x in fn["grade"]["rows"]])
        top = [x["body"] for x in fn["Top-level code"]["rows"]]
        self.assertIn("Call deposit on the value stored under \"randy\" in bank with 100", top)
        self.assertIn("Skip to the next loop round", top)
        linked = {c["name"] for c in fn["Top-level code"]["calls"] if c["usr"]}
        self.assertEqual(linked, {"deposit", "grade"})

    def test_lines_match_source(self):
        r = read(base / "fixtures/everyday.js")
        code = r["code"]
        for f in r["functions"]:
            for row in f["rows"]:
                self.assertTrue(1 <= row["line"] <= row["end"] <= len(code), row)
        g = next(f for f in r["functions"] if f["name"] == "grade")
        self.assertIn("function grade", code[g["line"] - 1])

    def test_broken_javascript_is_reported(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "bad.js"
            p.write_text("function f( {\n  return 1\n}\n")
            r = read(p)
            self.assertEqual(r["functions"], [])
            self.assertRegex(r["issues"][0], r"could not be read \(line 2, column 3\): Unexpected keyword .return.")


if __name__ == "__main__":
    unittest.main()
