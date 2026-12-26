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
import unittest
from unittest.mock import patch
from app import Project, base
from assistant_api import handle, change


class Companion(unittest.TestCase):
    def setUp(self):
        self.p = Project(base / "demo")
        d = self.p.analyze(0, True)
        f = d["functions"][1]
        self.q = dict(
            index=0,
            hash=d["hash"],
            line=f["line"],
            usr=f["usr"],
            version=self.p.version,
            provider="Local",
            task="edit",
            question='Change "Recording saved." to "Saved successfully."',
        )

    def test_index(self):
        p = Project(base / "fixtures/project")
        p.analyze(0)
        a = p.symbols(0)["functions"][0]
        b = p.symbols(1)["functions"][0]
        self.assertTrue(b["usr"])
        self.assertEqual(a["calls"][0]["usr"], b["usr"])
        self.assertEqual(p.selected, 0)

    def test_preview(self):
        path = self.p.file(0)
        before = path.read_bytes()
        r = handle(self.p, self.q)
        self.assertIn("Saved successfully.", r["copy"])
        self.assertIn("Recording saved.", r["diff"])
        self.assertEqual(path.read_bytes(), before)
        self.q.update(question='Change "return 1;" to "return missing;"')
        self.assertIsNone(handle(self.p, self.q)["copy"])

    def test_refusal(self):
        with self.assertRaises(ValueError):
            change("aaa", 'change "a" to "b"')
        with self.assertRaises(ValueError):
            handle(self.p, dict(self.q, hash="stale"))
        with self.assertRaises(ValueError):
            handle(self.p, dict(self.q, provider="Codex", question='token="dangerous"'))

    @patch("assistant_api.invoke")
    def test_opt_in(self, invoke):
        q = dict(
            self.q,
            task="ask",
            provider="Claude",
            question="Explain what happens on failure",
        )
        prompt = handle(self.p, q)["prompt"]
        self.assertNotIn("std::fopen", prompt)
        self.assertIn("int main", prompt)
        handle(self.p, dict(q, confirmed=prompt, question="different request"))
        invoke.assert_not_called()
        invoke.return_value = "Test explanation"
        self.assertEqual(
            handle(self.p, dict(q, confirmed=prompt))["answer"], "Test explanation"
        )
        invoke.assert_called_once_with("Claude", prompt)
        q = dict(self.q, provider="Codex")
        invoke.return_value = '{"old":"Recording saved.","new":"File saved."}'
        self.assertIn(
            "File saved.",
            handle(self.p, dict(q, confirmed=handle(self.p, q)["prompt"]))["copy"],
        )


class HeaderDiscovery(unittest.TestCase):
    def test_unique_header_and_ambiguity(self):
        import tempfile
        from pathlib import Path

        header = (
            "\n".join((base / "demo/recording.cpp").read_text().splitlines()[:12])
            + "\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "src").mkdir()
            main = root / "src/main.cpp"
            main.write_text(
                header + '#include "meter_api.hpp"\nint main() { return meter(); }'
            )
            folder = root / "audio/include"
            folder.mkdir(parents=True)
            (folder / "meter_api.hpp").write_text(header + "int meter();\n")
            for selected in (main, root):
                p = Project(selected)
                r = p.analyze(p.selected, True)
                self.assertFalse(r["issues"])
                self.assertEqual(r["inferredIncludes"], [str(folder)])
                self.assertEqual(r["functions"][0]["name"], "main")
            duplicate = root / "alternate/include"
            duplicate.mkdir(parents=True)
            (duplicate / "meter_api.hpp").write_text(header + "void meter();\n")
            r = Project(main).analyze(0, True)
            self.assertEqual(r["inferredIncludes"], [])
            self.assertTrue(r["issues"])


class Everyday(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.result = Project(base / "fixtures/everyday.cpp").analyze(0, True)
        cls.functions = {f["name"]: f for f in cls.result["functions"]}
        cls.rows = [row for f in cls.functions.values() for row in f["rows"]]

    def test_integer_ranges_and_rejections(self):
        self.assertIn("90 through 109", self.functions["grade"]["summary"])
        self.assertIn("0 for all other", self.functions["grade"]["summary"])
        self.assertIn("raises an error", self.functions["deposit"]["summary"])
        self.assertIn("returns false", self.functions["withdraw"]["summary"])

    def test_wording(self):
        self.assertFalse(self.result["issues"])
        self.assertEqual(len(self.functions), 6)
        self.assertFalse([r for r in self.rows if r["tag"] == "Review"])
        for line, phrase in [
            (23, "Store the supplied owner"),
            (25, "positive"),
            (26, "balance"),
            (27, "end of"),
            (31, "Subtract"),
            (53, 'key "randy"'),
            (57, "standard exception"),
            (58, "exception message"),
            (61, "For each"),
            (62, "greater than 80"),
            (63, "increase i by one"),
        ]:
            self.assertTrue(
                any(r["line"] == line and phrase in r["body"] for r in self.rows),
                phrase,
            )

    def test_offline_explanation(self):
        deposit = self.functions["deposit"]
        self.assertEqual(deposit["purpose"]["basis"], "Source pattern")
        self.assertTrue(
            any(r.get("target") == 26 and r["line"] == 25 for r in deposit["role"])
        )
        self.assertIn("owner", self.result["classes"][0]["purpose"]["text"])
        from purpose import purpose

        f = dict(
            line=1,
            rows=[],
            role=[],
            title="tts should cancel",
            name="tts_should_cancel",
            summary="",
        )
        self.assertIn("should stop", purpose(f, [])["text"])
        f["line"] = 2
        self.assertEqual(purpose(f, ["// Run the language model once."])["line"], 1)

    def test_error_scope(self):
        import tempfile
        from pathlib import Path

        self.assertIn("Stop deposit", self.functions["deposit"]["rows"][1]["body"])
        with tempfile.TemporaryDirectory() as temp:
            file = Path(temp) / "caught.cpp"
            header = "\n".join(
                (base / "fixtures/everyday.cpp").read_text().splitlines()[:12]
            )
            file.write_text(header + "\nint run(){try{throw 7;}catch(int){return 0;}}")
            result = Project(file).analyze(0)
            self.assertFalse(result["issues"])
            step = result["functions"][0]["rows"][1]["body"]
            self.assertIn("matching catch here", step)
            self.assertIn("value 7", step)
            self.assertNotIn("Stop run", step)

    def test_class_members(self):
        account = next(c for c in self.result["classes"] if c["name"] == "Account")
        refs = {f["title"]: f["usr"] for f in account["fields"]}
        self.assertEqual(set(refs), {"balance", "history", "owner"})
        self.assertIn(refs["history"], self.functions["withdraw"]["fieldRefs"])
        self.assertNotIn(refs["history"], self.functions["balance"]["fieldRefs"])
        self.assertEqual(account["usr"], self.functions["deposit"]["owner"])

    def test_switch(self):
        cases = self.functions["grade"]["rows"]
        self.assertEqual(
            [r["body"] for r in cases if r["tag"] == "Case"],
            ["Case 10 or 9", "Case 8", "Case 7", "If no case matches"],
        )
        self.assertEqual(
            [r["body"].split()[-1] for r in cases if r["tag"] == "Return"],
            ["4", "3", "2", "0"],
        )

    def test_usage(self):
        import subprocess

        for flag, status in [("--help", 0), ("--unexpected", 2)]:
            p = subprocess.run(
                [base / "plainsight", flag], capture_output=True, text=True
            )
            self.assertEqual(p.returncode, status)
            self.assertIn("usage:", p.stdout + p.stderr)
            self.assertNotIn("Traceback", p.stderr)


class ResponsiveReader(unittest.TestCase):
    def test_check_during_parse(self):
        import app
        from threading import Thread, Event
        import json
        from urllib.request import Request, urlopen
        from urllib.error import HTTPError

        project = Project(base / "demo")
        project.analyze(0)
        server = app.ThreadingHTTPServer(("127.0.0.1", 0), app.Handler)
        origin = "http://127.0.0.1:" + str(server.server_port)

        def send(route):
            req = Request(
                origin + route, data=b"", headers={"Origin": origin, "X-Key": app.key}
            )
            with urlopen(req, timeout=4) as response:
                return json.load(response)

        entered, release = Event(), Event()
        original = app.run

        def wait_for_test(*args):
            entered.set()
            release.wait(8)
            return original(*args)

        with patch.object(app, "origin", origin, create=True), patch.object(
            app, "project", project, create=True
        ), patch.object(app, "run", wait_for_test):
            reader = Thread(target=server.serve_forever)
            reader.start()
            result = []
            reload_thread = Thread(target=lambda: result.append(send("/reload")))
            reload_thread.start()
            try:
                self.assertTrue(entered.wait(3))
                self.assertFalse(send("/check")["changed"])
                with self.assertRaises(HTTPError) as rejected:
                    send("/select/0")
                self.assertEqual(rejected.exception.code, 409)
            finally:
                release.set()
                reload_thread.join(5)
                server.shutdown()
                reader.join()
                server.server_close()
            self.assertEqual(result[0]["issues"], [])


class BuildSettings(unittest.TestCase):
    def test_context_without_execution(self):
        import json, tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            (d / "build").mkdir()
            (d / "custom").mkdir()
            header = (
                "\n".join((base / "demo/recording.cpp").read_text().splitlines()[:12])
                + "\n"
            )
            (d / "custom/version.hpp").write_text(header + "#define CURRENT 1\n")
            f = d / "engine.cpp"
            f.write_text(
                header
                + '#include "version.hpp"\n#if ENABLE_AUDIO && CURRENT\nvoid record(){}\n#else\nvoid mute(){}\n#endif'
            )
            project = Project(f)
            self.assertTrue(project.analyze(0)["issues"])
            db = d / "build/compile_commands.json"
            entry = dict(
                file="../engine.cpp",
                directory=str(d / "build"),
                command="not-a-compiler -I ../custom -std=c++17 -D ENABLE_AUDIO=1 -c ../engine.cpp",
            )
            db.write_text(json.dumps([entry]))
            self.assertTrue(project.changed(0))
            r = project.analyze(0)
            self.assertEqual(r["issues"], [])
            self.assertEqual(r["functions"][0]["name"], "record")
            self.assertEqual(r["build"]["standard"], "c++17")
            entry["arguments"] = ["c++", "-I../custom", "-DENABLE_AUDIO=0"]
            db.write_text(json.dumps([entry]))
            self.assertTrue(project.changed(0))
            self.assertEqual(project.analyze(0)["functions"][0]["name"], "mute")
            db.write_text(
                json.dumps([entry, dict(entry, arguments=["c++", "-DENABLE_AUDIO=1"])])
            )
            self.assertTrue(project.analyze(0)["build"]["warnings"])


class RealPatterns(unittest.TestCase):
    def test_fresh_review(self):
        result = Project(base / "bench/challenge/fresh-2.cpp").analyze(0, True)
        self.assertFalse(result["issues"])
        summary = {f["name"]: f["summary"] for f in result["functions"]}
        for name in ("index_of", "index_while", "index_last_early"):
            self.assertIn(
                "last position" if name == "index_last_early" else "first position",
                summary[name],
            )
            self.assertIn("-1", summary[name])
        for name in ("at_least_one", "at_least_one_ternary"):
            self.assertIn("at least 1", summary[name])
        self.assertIn("maximum result is 10", summary["at_most_ten"])
        self.assertIn("maximum result is 1", summary["clamp_wrong_dir"])
        self.assertIn("without asking again", summary["must_stop"])
        for name in ("must_stop_wrong_flag", "must_stop_no_early"):
            self.assertNotIn("remember", summary[name])
        self.assertIn(
            "0 below 13, 1 for 13 through 19, 2 for 20 through 64, 3 for 65 and above",
            summary["bucket"],
        )

    def test_review_variations(self):
        result = Project(base / "bench/challenge/variations.cpp").analyze(0, True)
        self.assertFalse(result["issues"])
        fs = {f["name"]: f for f in result["functions"]}
        self.assertEqual(len(fs), 13)
        summary = {name: f["summary"] for name, f in fs.items()}
        self.assertIn("90 through 109", summary["grade"])
        self.assertIn(
            "1 for -3 through 3, 2 for 8 through 11, and 0 for all other values",
            summary["grade_div4"],
        )
        for name in ("grade_unsigned", "grade_octal", "grade_fall"):
            self.assertNotIn("through", summary[name])
        self.assertIn("minimum result is 1", summary["min_frames"])
        self.assertNotIn("minimum result", str(fs["min_wrong"]))
        self.assertIn("first", summary["find_key"])
        self.assertIn("-1", summary["find_key"])
        for name in ("find_last", "find_reversed", "find_zero_fail"):
            self.assertNotIn("first", summary[name])
            self.assertNotIn("search_name", str(fs[name]["rows"]))
        self.assertIn("without asking again", summary["should_cancel"])
        self.assertNotIn("remember", summary["should_cancel_forget"])
        self.assertNotIn("cancel forget should", summary["should_cancel_forget"])

    def test_renamed_patterns(self):
        import tempfile
        from pathlib import Path

        source = (
            (base / "bench/challenge/variations.cpp").read_text().replace("// #", "//")
        )
        # Change identifiers independently of the guard syntax.
        for before, after in (
            (" ud;", " arg;"),
            ("should_cancel", "poll"),
            ("triggered", "saved"),
            ("cb", "probe"),
            ("->ud", "->arg"),
            ("find_key", "locate"),
            ("found", "pos"),
            ("key", "needle"),
        ):
            source = source.replace(before, after)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "renamed.cpp"
            path.write_text(source)
            result = Project(path).analyze(0, True)
            self.assertFalse(result["issues"])
            fs = {f["name"]: f for f in result["functions"]}
            self.assertIn("first", fs["locate"]["summary"])
            self.assertIn("without asking again", fs["poll"]["summary"])
            self.assertNotIn("cancel", fs["poll"]["summary"].lower())
            self.assertNotIn("remember", fs["poll_forget"]["summary"])

    def test_boundary_and_review_examples(self):
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp) / "examples.cpp"
            header = "\n".join(
                (base / "demo/recording.cpp").read_text().splitlines()[:12]
            )
            source = """
#include <cstdint>
#include <cstring>
#include <cstdlib>
#include <algorithm>
void ggml_abort(const char *, ...);
#define GGML_ABORT(...) ggml_abort(__VA_ARGS__)
#define APP_ASSERT(x) if (!(x)) std::abort()
void stop(const char *name) { GGML_ABORT("missing: %s",name); }
void release(int *ctx) { APP_ASSERT(ctx); delete ctx; }
int ceiling(int n) { return std::min(n,7); }
int opposite(int n) { return n < 4 ? n : 4; }
int trap(int n) { return n < 4 ? 3 : n; }
int skipped(int *a,int n,int x) { for(int j=0;j<n;j+=2) if(a[j]==x) return j; return -1; }
int mismatched(int *a,int n,int x) { for(int j=0;j<n;j++) if(a[j]==x) return x; return -1; }
int wrongFallback(int *a,int n,int x) { for(int j=0;j<n;j++) if(a[j]==x) return j; return 0; }
int steps(int n) { if(n<=4) return 1; if(n<9) return 2; return 3; }
int upper(int n) { if (n > 20) { n = 20; } return n; }
int distinct(int myVar, int my_var) { if (myVar < 2) my_var = 2; return myVar; }
int octal(int n) { switch(n/4) {case 010: return 1; default: return 2;} }
int gap(int n) { switch(n/4) {case 1: case 3: return 1; default: return 2;} }
int64_t app_get_n_kv(int ctx);
const char *app_get_key(int ctx,int64_t i);
int64_t lookup(int ctx,const char *key) {
    int64_t found=-1;
    const int64_t count=app_get_n_kv(ctx);
    for(int64_t i=0;i<count;++i) {
        if(strcmp(key,app_get_key(ctx,i))==0) { found=i; break; }
    }
    return found;
}
struct State { bool triggered; bool (*cb)(int); int ud; };
bool should_cancel(State *s) {
    if(!s || !s->cb) { return false; }
    if(s->triggered) { return true; }
    if(s->cb(s->ud)) { s->triggered=true; return true; }
    return false;
}
"""
            file.write_text(
                header
                + source
                + source[source.index("int64_t lookup") : source.index("struct State")]
                .replace("lookup", "different")
                .replace("==0", "!=0")
            )
            result = Project(file).analyze(0, True)
            self.assertFalse(result["issues"])
            fs = {f["name"]: f for f in result["functions"]}
            self.assertIn(
                "Stop the program with the message “missing”",
                fs["stop"]["rows"][0]["body"],
            )
            self.assertIn("is present", fs["release"]["rows"][0]["body"])
            self.assertIn("Free the working context", fs["release"]["rows"][1]["body"])
            self.assertIn("at most 7", fs["ceiling"]["summary"])
            self.assertIn("at most 4", fs["opposite"]["summary"])
            self.assertNotIn("at least", fs["trap"]["summary"])
            for name in ("skipped", "mismatched", "wrongFallback"):
                self.assertNotIn("first position", fs[name]["summary"])
            self.assertIn("2 for 5 through 8", fs["steps"]["summary"])
            self.assertIn("maximum result is 20", fs["upper"]["role"][0]["text"])
            self.assertNotIn("minimum result", str(fs["distinct"]["role"]))
            for name in ("octal", "gap"):
                self.assertNotIn("through", fs[name]["summary"])
            self.assertIn("-1 if no name matches", fs["lookup"]["summary"])
            self.assertNotIn("-1 if no name matches", fs["different"]["summary"])
            self.assertIn("without asking again", fs["should_cancel"]["summary"])

    def test_safety_read_and_settings(self):
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp) / "settings.cpp"
            file.write_text(
                "\n".join((base / "demo/recording.cpp").read_text().splitlines()[:12])
                + """
#include <cstdint>
#include <vector>
#include <cstdlib>
#define APP_ASSERT(x) if (!(x)) std::abort()
#define OTHER_ASSERT(x) if (!(x)) return false
struct Item {
    Item(int,bool);
    template<class T> T get_val();
};
struct Store { std::vector<Item> data; };
uint32_t fetch(Store *s,int index) {
    APP_ASSERT(index >= 0 && index < s->data.size());
    return s->data[index].get_val<uint32_t>();
}
bool test(int i) { OTHER_ASSERT(i); return true; }
void app_remove_key(Store *,int);
void update(Store *s,int id,bool value) {
    app_remove_key(s,id);
    s->data.emplace_back(id,value);
}
int lower(int number) { if (number < 2) number = 2; return number; }
int other(int number) { if (number < 2) number = 3; return number; }
int bucket(int count) { switch(count/4) {case 0: return 1; default: return 2;} }
size_t nbytes_remain;
size_t read_raw(void *,size_t);
bool read_number(int & number) {
    const size_t count = sizeof(number);
    if (count > nbytes_remain) { return false; }
    return read_raw(&number, count) == count;
}
"""
            )
            result = Project(file).analyze(0, True)
            self.assertFalse(result["issues"])
            fs = {f["name"]: f for f in result["functions"]}
            self.assertEqual(fs["fetch"]["rows"][0]["tag"], "Guard")
            self.assertIn("unsigned 32-bit", fs["fetch"]["summary"])
            self.assertNotIn("Guard", [r["tag"] for r in fs["test"]["rows"]])
            self.assertIn("end of the list", fs["update"]["summary"])
            self.assertIn("reports success", fs["read_number"]["summary"])
            self.assertIn("minimum result is 2", fs["lower"]["role"][0]["text"])
            self.assertFalse(
                any("minimum result" in r["text"] for r in fs["other"]["role"])
            )
            self.assertIn("-3 through 3", fs["bucket"]["summary"])
            for f in fs.values():
                self.assertNotIn("yes-or-no", f["summary"])
                self.assertNotIn("ASSERT", f["summary"])
