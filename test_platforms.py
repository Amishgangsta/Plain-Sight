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
import json, os, subprocess, sys, tempfile, threading, time, unittest, urllib.error, urllib.request
from pathlib import Path
from unittest.mock import patch

import assistant_api, platforms
from build_settings import build_settings

base = Path(__file__).resolve().parent


class Commands(unittest.TestCase):
    def test_windows_command_keeps_its_backslashes(self):
        words = platforms.split_command(r'C:\VS\bin\cl.exe /IC:\work\inc "/DNAME=1" C:\work\main.cpp')
        self.assertEqual(words, [r"C:\VS\bin\cl.exe", r"/IC:\work\inc", "/DNAME=1", r"C:\work\main.cpp"])
        for name in ("cl", "clang-cl", "cl.exe"):
            self.assertEqual(platforms.split_command(name + r" /IC:\work\include /DWIDE=1 main.cpp"), [name, r"/IC:\work\include", "/DWIDE=1", "main.cpp"])

    @unittest.skipIf(platforms.WINDOWS, "Windows has no such escapes")
    def test_linux_command_escapes(self):
        self.assertEqual(platforms.split_command(r"g++ -I/a\ b main.cpp"), ["g++", "-I/a b", "main.cpp"])

    def test_microsoft_flags_only_for_microsoft_compilers(self):
        self.assertEqual(platforms.gcc_style(["cl.exe", "/Iinc", "/DX=1", "/std:c++17", "/external:Iext", "/W4"]),
                         ["cl.exe", "-Iinc", "-DX=1", "-std=c++17", "-isystemext", "/W4"])
        self.assertEqual(platforms.gcc_style(["g++", "/Include/main.cpp"]), ["g++", "/Include/main.cpp"])

    def test_microsoft_project_settings_are_read(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            (root / "inc").mkdir()
            (root / "a.cpp").write_text("int a();")
            (root / "compile_commands.json").write_text(json.dumps([
                dict(directory=str(root), file="a.cpp", arguments=["cl.exe", "/Iinc", "/DWIDE=1", "/std:c++17", "a.cpp"])]))
            flags, info, _ = build_settings(root / "a.cpp", root)
            self.assertEqual(flags, ["-I", str(root / "inc"), "-DWIDE=1", "-std=c++17"])
            self.assertEqual(info["standard"], "c++17")


class Places(unittest.TestCase):
    def test_settings_folder(self):
        with patch.dict(os.environ, {"APPDATA": "/roaming"}, clear=False):
            os.environ.pop("XDG_CONFIG_HOME", None)
            with patch.multiple(platforms, WINDOWS=True, MAC=False):
                self.assertEqual(platforms.settings_dir(), Path("/roaming/PlainSight"))
            with patch.multiple(platforms, WINDOWS=False, MAC=True):
                self.assertEqual(platforms.settings_dir(), Path.home() / "Library/Application Support/PlainSight")
            with patch.multiple(platforms, WINDOWS=False, MAC=False):
                self.assertEqual(platforms.settings_dir(), Path.home() / ".config/plainsight")

    def test_system_headers(self):
        self.assertTrue(platforms.is_system("/usr/include/stdio.h"))
        self.assertTrue(platforms.is_system(str(platforms.HEADERS / "macos" / "stdio.h")))
        self.assertFalse(platforms.is_system(str(base / "demo" / "recording.cpp")))


def program(folder, name, script):
    """A command as npm installs them: a small file that starts another program with the same arguments."""
    (folder / (name + ".py")).write_text(script, encoding="utf-8")
    if platforms.WINDOWS:
        file = folder / (name + ".cmd")
        file.write_text(f'@ECHO off\r\n"{sys.executable}" "%~dp0{name}.py" %*\r\n', newline="")
    else:
        file = folder / name
        file.write_text(f'#!/bin/sh\n"{sys.executable}" "$(dirname "$0")/{name}.py" "$@"\n')
        file.chmod(0o755)
    return file


class BuildTree(unittest.TestCase):
    def test_a_failed_cleanup_does_not_mix_old_and_new_files(self):
        import desktop.prepare as prepare
        with tempfile.TemporaryDirectory() as d:
            dest = Path(d) / "stage"
            dest.mkdir()
            (dest / "old.h").write_text("old")
            def fill(tmp):
                (tmp / "new.h").write_text("new")
            real = prepare.shutil.rmtree
            def refuse(path, *args, **kwargs):
                if Path(path) == dest:
                    raise OSError("busy")
                return real(path, *args, **kwargs)
            with patch.object(prepare.shutil, "rmtree", side_effect=refuse):
                with self.assertRaises(OSError):
                    prepare.replace_tree(dest, fill)
            self.assertEqual((dest / "old.h").read_text(), "old")
            self.assertFalse((dest / "new.h").exists())
            self.assertEqual(list(Path(d).glob(".*")), [])


class Window(unittest.TestCase):
    def test_another_program_cannot_take_the_folder_window(self):
        import app
        saved = app.browser_pid, getattr(app, "origin", None), getattr(app, "claimed", None), getattr(app, "window_secret", None), getattr(app, "claim_lock", None)
        server = app.ThreadingHTTPServer(("127.0.0.1", 0), app.Handler)
        origin = "http://127.0.0.1:" + str(server.server_port)
        app.origin = origin
        app.claimed = False
        app.window_secret = None
        app.claim_lock = threading.Lock()
        app.browser_pid = None
        threading.Thread(target=server.serve_forever, daemon=True).start()
        folder = tempfile.mkdtemp(prefix="plainsight-browser-")
        ready = os.path.join(folder, "ready")
        result = os.path.join(folder, "result")
        code = (
            "import os,sys,time,urllib.request\n"
            "url,origin,ready,result=sys.argv[1:]\n"
            "open(ready,'w').write('ready')\n"
            "while not os.path.exists(ready+'.go'): time.sleep(0.02)\n"
            "pid=os.fork()\n"
            "if pid==0:\n"
            "  try:\n"
            "    body=urllib.request.urlopen(urllib.request.Request(url,data=b'',method='POST',headers={'Origin':origin}),timeout=10).read().decode()\n"
            "  except Exception as e:\n"
            "    body='ERR '+str(getattr(e,'code',e))\n"
            "  open(result,'w').write(body)\n"
            "  os._exit(0)\n"
            "os.wait()\n"
        )
        browser = subprocess.Popen([sys.executable, "-c", code, origin + "/claim", origin, ready, result])
        try:
            for _ in range(100):
                if os.path.exists(ready):
                    break
                time.sleep(0.02)
            app.browser_pid = browser.pid
            outsider = urllib.request.Request(origin + "/claim", data=b"", method="POST", headers={"Origin": origin})
            with self.assertRaises(urllib.error.HTTPError) as caught:
                urllib.request.urlopen(outsider, timeout=5)
            self.assertEqual(caught.exception.code, 403)
            open(ready + ".go", "w").close()
            browser.wait(timeout=10)
            body = Path(result).read_text() if os.path.exists(result) else ""
            self.assertIn('"key":', body)
            self.assertNotIn("ERR", body)
        finally:
            server.shutdown()
            if browser.poll() is None:
                browser.kill()
            app.browser_pid, app.origin, app.claimed, app.window_secret, app.claim_lock = saved
            shutil = __import__("shutil")
            shutil.rmtree(folder, ignore_errors=True)


class CleanUp(unittest.TestCase):
    def test_a_refused_windows_job_falls_back_to_ending_the_tree(self):
        with patch.object(platforms, "WINDOWS", True), patch.object(platforms, "_job", lambda *a: None), \
             patch.object(platforms.subprocess, "run") as run, patch("sys.stderr"):
            platforms.own_group()()
        self.assertEqual(run.call_args.args[0][1:], ["/PID", str(os.getpid()), "/T", "/F"])


class Limits(unittest.TestCase):
    def test_a_tighter_system_limit_is_what_gets_set(self):
        import resource
        seen = []
        with patch.object(resource, "getrlimit", return_value=(resource.RLIM_INFINITY, 1000)), \
             patch.object(resource, "setrlimit", side_effect=lambda *args: seen.append(args)):
            platforms.limit_memory(5000)
        self.assertEqual(seen, [(resource.RLIMIT_AS, (1000, 1000))])

    def test_memory_limit_ends_the_reader(self):
        run = ("import sys, time, platforms\nif sys.argv[1] == 'limit': platforms.limit_memory()\nkept = []\n"
               "for i in range(int(sys.argv[2])): kept.append(b'x' * (100 << 20)); time.sleep(0.06)\nprint('all of it')")
        for limit, amount, ends in (("limit", 30, True), ("limit", 5, False)):
            p = subprocess.run([sys.executable, "-c", run, limit, str(amount)], cwd=base, capture_output=True, text=True)
            self.assertEqual("all of it" not in p.stdout, ends, p.stderr[-300:])
            self.assertEqual(p.returncode != 0, ends, p.stderr[-300:])


class Assistants(unittest.TestCase):
    def test_commands_and_text_arrive_unchanged(self):
        with tempfile.TemporaryDirectory(prefix="with space é ") as tmp:
            folder = Path(tmp)
            for name in ("claude", "codex"):
                program(folder, name, "import json, sys\nsys.stdout.reconfigure(encoding='utf-8')\n"
                        "print(json.dumps([sys.argv[1:], sys.stdin.buffer.read().decode('utf-8')]))")
            text = 'Line "one" 100% ^ & | é 漢\nline two'
            with patch.dict(os.environ, {"PATH": str(folder) + os.pathsep + os.environ["PATH"]}):
                args, got = json.loads(assistant_api.invoke("Claude", text))
                self.assertEqual(got, text)
                self.assertEqual(args, ["-p", "--tools", "", "--strict-mcp-config", "--disable-slash-commands",
                                        "--setting-sources", "", "--no-session-persistence", "--output-format", "text"])
                args, got = json.loads(assistant_api.invoke("Codex", text))
                self.assertEqual(got, text)
                self.assertEqual(args[-3:], ["-c", 'web_search="disabled"', "-"])


SECRET = "s" * 64


class DesktopApp(unittest.TestCase):
    """The conversation between the desktop app and the reader."""

    def test_closing_ends_a_running_reader_and_what_it_started(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            folder, beats = Path(tmp), Path(tmp) / "beats"
            slow = program(folder, "slow", f"import time\nfor i in range(300):\n    open({str(beats)!r}, 'a').write('x'); time.sleep(0.1)")
            (folder / "a.js").write_text("let a = 1")
            for how in ("closed", "killed"):
                with self.subTest(how=how):
                    beats.write_text("")
                    p = subprocess.Popen([sys.executable, "app.py", "--desktop", str(folder / "a.js")], cwd=base, stdin=subprocess.PIPE,
                                         stdout=subprocess.PIPE, text=True, env=dict(os.environ, PLAINSIGHT_NODE=str(slow)))
                    try:
                        p.stdin.write(json.dumps(dict(window=SECRET)) + "\n")
                        p.stdin.flush()
                        origin = json.loads(p.stdout.readline())["origin"]
                        head = {"Origin": origin, "X-Window": SECRET}
                        key = json.loads(urllib.request.urlopen(urllib.request.Request(origin + "/claim", data=b"", headers=head), timeout=30).read())["key"]
                        import threading
                        def ask():
                            try: urllib.request.urlopen(urllib.request.Request(origin + "/reload", data=b"", headers=dict(head, **{"X-Key": key})), timeout=30)
                            except OSError: pass
                            except Exception: pass
                        threading.Thread(target=ask, daemon=True).start()
                        for _ in range(100):
                            if beats.stat().st_size > 2: break
                            time.sleep(0.1)
                        self.assertGreater(beats.stat().st_size, 2, "the slow reader did not start")
                        p.stdin.close() if how == "closed" else p.terminate()
                        p.wait(15)
                        time.sleep(0.5)
                        before = beats.stat().st_size
                        time.sleep(1)
                        self.assertEqual(beats.stat().st_size, before, "something kept running")
                    finally:
                        p.kill()
                        p.stdout.close()

    def test_a_reader_is_not_given_the_pipe_from_the_window(self):
        """The app waits on that pipe. On Windows a child that holds it too cannot start until something arrives."""
        child = "import json, sys; print(json.dumps(sys.stdin.read()))"
        parent = ("import os, sys, threading, time, app\n"
                  "threading.Thread(target=os.read, args=(0, 1), daemon=True).start()\n"
                  "time.sleep(0.5)\n"
                  f"print(repr(app.run([sys.executable, '-c', {child!r}], 20)), flush=True)\n"
                  "os._exit(0)\n")
        p = subprocess.Popen([sys.executable, "-c", parent], cwd=base, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE, text=True)
        try:
            # Nothing is sent and the pipe stays open, as while the app has no file dialog to answer.
            p.wait(60)
            self.assertEqual((p.returncode, p.stdout.read()), (0, "''\n"), p.stderr.read()[-600:])
        finally:
            p.kill()
            for pipe in (p.stdin, p.stdout, p.stderr):
                pipe.close()

    def test_window_address_file_dialog_and_ending(self):
        p = subprocess.Popen([sys.executable, "app.py", "--desktop"], cwd=base, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        try:
            p.stdin.write(json.dumps(dict(window=SECRET)) + "\n")
            p.stdin.flush()
            first = p.stdout.readline()
            origin = json.loads(first)["origin"]

            def post(path, key=None, window=SECRET):
                r = urllib.request.Request(origin + path, data=b"", method="POST", headers={"Origin": origin, **({"X-Window": window} if window else {}), **({"X-Key": key} if key else {})})
                return json.loads(urllib.request.urlopen(r, timeout=60).read())

            # Another program on this computer gets there first: it is refused, and the window still gets the key.
            self.assertNotIn(SECRET, first)
            for wrong in (None, "x" * 64):
                with self.assertRaises(urllib.error.HTTPError):
                    post("/claim", window=wrong)
            key = post("/claim")["key"]
            self.assertNotIn(key, first)
            with self.assertRaises(urllib.error.HTTPError):
                post("/claim")
            from concurrent.futures import ThreadPoolExecutor
            with ThreadPoolExecutor(1) as pool:
                for answer, check in ((None, lambda r: r == {"cancel": True}),
                                      (str(base / "fixtures" / "settings.json"), lambda r: r["files"] == ["settings.json"])):
                    waiting = pool.submit(post, "/file", key)
                    asked = json.loads(p.stdout.readline())
                    self.assertEqual(asked["pick"], "file")
                    p.stdin.write(json.dumps(dict(path=answer)) + "\n")
                    p.stdin.flush()
                    self.assertTrue(check(waiting.result(60)))
            p.stdin.close()  # the app is gone
            self.assertEqual(p.wait(15), 0)
        finally:
            p.kill()
            p.stdout.close()


STAGED = sorted(p for p in (base / "desktop" / "stage").glob("*/reader/headers"))


@unittest.skipUnless(STAGED and platforms.host_headers(), "Needs Linux with g++. Run desktop/prepare.py first to test the bundled headers")
class BundledHeaders(unittest.TestCase):
    def test_same_explanations_as_this_computers_headers(self):
        """Every sentence matches what Linux's own C++ library gives, for each platform's headers."""
        run = ("import sys, json; from pathlib import Path; import platforms, analyze; h = sys.argv[1]\n"
               "if h: platforms.HEADERS = Path(h); analyze.host_headers = lambda: False\n"
               "f = Path(sys.argv[2]); print(json.dumps(analyze.analyze(f, f.parent)))")
        shown = ("name", "title", "summary", "purpose", "role", "rows")
        sources = [base / f for f in ("demo/recording.cpp", "fixtures/everyday.cpp", "bench/holdout/holdout.cpp", "bench/challenge/fresh-3.cpp")]
        for source in sources:
            reports = {}
            for headers in ["", *map(str, STAGED)]:
                out = subprocess.run([sys.executable, "-c", run, headers, str(source)], cwd=base, capture_output=True, text=True, check=True)
                reports[headers] = json.loads(out.stdout)
            own = reports.pop("")
            for headers, report in reports.items():
                with self.subTest(source=source.name, headers=headers):
                    self.assertEqual(report["issues"], [])
                    self.assertEqual([{k: f.get(k) for k in shown} for f in report["functions"]],
                                     [{k: f.get(k) for k in shown} for f in own["functions"]])
                    self.assertFalse([d for d in report["deps"] if d.startswith(headers)])


if __name__ == "__main__":
    unittest.main()
