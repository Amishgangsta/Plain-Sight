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
import shutil, tempfile, json, queue, subprocess, sys, secrets, threading, time, os, re
from pathlib import Path
import answers, filetypes, languages
from platforms import QUIET, is_junction, javascript, node, own_group, python, reader_env
from assistant_api import handle
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

base = Path(__file__).resolve().parent
key = secrets.token_hex(24)
lock = threading.Lock()
cache = {}
VERSION = (base / "VERSION").read_text(encoding="utf-8").strip() if (base / "VERSION").is_file() else "?"


def stamp(paths):
    def info(p):
        try:
            s = Path(p).stat()
            return s.st_mtime_ns, s.st_size, s.st_ino
        except OSError:
            return None

    return [info(p) for p in paths]


def run(cmd, seconds=80):
    try:
        # No reader gets this program's input: the desktop app's pipe is being waited on here, and on Windows a child
        # that holds the same pipe cannot start until the app sends something.
        p = subprocess.run(cmd, cwd=base, stdin=subprocess.DEVNULL, capture_output=True, encoding="utf-8", errors="replace", timeout=seconds, env=reader_env(), **QUIET)
    except subprocess.TimeoutExpired:
        raise ValueError("Reading this file took too long. Try a smaller file.")
    if p.returncode:
        raise ValueError(
            (p.stderr or "The parser stopped before finishing. Try a smaller file.")[
                -350:
            ]
        )
    return json.loads(p.stdout)


def inventory(root):
    if (base / "FileLens/agent/sourceImport.ts").is_file() and shutil.which("node"):
        return run(["node", "inventory.mjs", str(root), ",".join(filetypes.endings())])
    files = []
    skip = {"node_modules", "build", "target", "dist", "out", "vendor", "__pycache__", "site-packages", "__pypackages__"}
    for folder, dirs, names in os.walk(root):
        dirs[:] = sorted(
            d
            for d in dirs
            if d not in skip
            and not d.startswith(".")
            and not (Path(folder) / d / "pyvenv.cfg").is_file()  # a Python environment: other people's packages
            and not (d == "obj" and any(n.lower().endswith("proj") for n in names))  # what building C# leaves behind
            and not (Path(folder) / d).is_symlink()
            and not is_junction(Path(folder) / d)
        )
        for name in sorted(names):
            f = Path(folder) / name
            if name.startswith(".") or f.is_symlink() or not f.is_file():
                continue
            if filetypes.offered(name):
                files.append(f.relative_to(root).as_posix())
                if len(files) >= 15000:
                    return dict(files=files, cut=True)
    return dict(files=files, cut=False)


def readable():
    """The languages offered, for messages."""
    return ", ".join(l.label for l in filetypes.LANGUAGES.values() if l.ready)


def reader_for(p, root):
    """The command that reads this file."""
    language = filetypes.language_of_file(p)
    if not language:
        raise ValueError("PlainSight cannot tell which language this file is in.")
    if language.reader == "code":
        return python("analyze_code.py", str(p), str(root))
    if language.reader == "js":
        if not node():
            raise ValueError("Reading JavaScript needs Node.js. Install it (sudo apt install nodejs) and reload.")
        return javascript("analyze_js.mjs", str(p))
    if language.reader == "cpp":
        return python("analyze.py", str(p), str(root))
    return python(f"analyze_{language.reader}.py", str(p))


class Project:
    def __init__(self, p):
        p = Path(p).expanduser().resolve(strict=True)
        self.version = secrets.token_hex(10)
        self.stamps = {}
        self.snapshot_lock = threading.Lock()
        self.root = p if p.is_dir() else p.parent
        self.folder = p.is_dir()
        found = answers.read(p) if p.is_file() else None
        self.answers = p.name if found else None
        if found:
            self.with_answers(found[0])
            self.selected = 0
            return
        if p.is_dir():
            inv = inventory(p)
            self.files = inv["files"]
            self.cut = inv["cut"]
        else:
            if not filetypes.offered(p.name):
                raise ValueError(f"PlainSight cannot read this kind of file. It reads {readable()}.")
            self.files = [p.name]
            self.cut = False
        if not self.files:
            raise ValueError(
                f"This folder has no files PlainSight can read. It reads {readable()}."
            )
        # Open on the file where the program most likely starts.
        def found(fits):
            return next((i for i, f in enumerate(self.files) if fits(Path(f).name.lower())), None)

        tries = (lambda f: f in ("main.cpp", "main.cc", "main.cxx"), lambda f: f.endswith((".cpp", ".cc", ".cxx")), lambda f: f in filetypes.STARTS)
        self.selected = next((i for i in map(found, tries) if i is not None), 0)

    def with_answers(self, found):
        """The answers from File Lens come first, then the files they are about. File Lens may still be adding those."""
        files, self.cut = answers.about(self.root, self.answers, found, inventory)
        self.files = [self.answers] + [f for f in files if filetypes.offered(f)]

    def read_answers(self, select):
        p = self.root / self.answers
        before = stamp([p])
        found = answers.read(p)
        if not found:
            raise ValueError("The answers from File Lens are incomplete.")
        self.with_answers(found[0])
        with self.snapshot_lock:
            self.stamps = {0: ([p], before)}
            if select:
                self.selected = 0
        return dict(
            answers=found[0],
            code_state=answers.code_state(self.root),
            hash=found[1],
            functions=[],
            classes=[],
            issues=[],
            code=[],
            build=dict(standard="File Lens", macros=[], source=None),
        )

    def file(self, i):
        if not 0 <= i < len(self.files):
            raise ValueError("Select a file from the project.")
        p = (self.root / self.files[i]).resolve(strict=True)
        # Network recordings (HAR) are large by nature: File Lens's run to hundreds of MB.
        har = p.suffix.lower() == ".har"
        if (
            not p.is_relative_to(self.root)
            or not p.is_file()
            or p.stat().st_size > (1_000_000_000 if har else 3_000_000)
        ):
            raise ValueError(
                "Select a network recording (HAR) of at most 1 GB."
                if har
                else "Select a regular project file of at most 3 MB."
            )
        return p

    def analyze(self, i, force=False, select=True):
        if self.answers and i == 0:
            return dict(self.read_answers(select), answered=True, **self.about(0))
        p = self.file(i)
        entry = (self.root, p)
        suffix = p.suffix.lower()
        if force or entry not in cache or self.changed(i):
            before = stamp([p])
            r = run(reader_for(p, self.root), 600 if suffix == ".har" else 120)
            if stamp([p]) != before:
                raise ValueError("The file changed while reading it. Please reload.")
            paths = [p, *r.pop("deps")]
            record = (r, paths, stamp(paths))
        else:
            record = cache[entry]
        # A recording is large. Keep only the one on screen, and do not let it take one of the eight source slots.
        if suffix == ".har":
            # Keep the recording that is on screen, including a background re-read of that same file.
            if select or entry in cache:
                for key in list(cache):
                    if key[1].suffix.lower() == ".har" and key != entry:
                        cache.pop(key, None)
                cache[entry] = record
        else:
            if select:
                for key in list(cache):
                    if key[1].suffix.lower() == ".har":
                        cache.pop(key, None)
            if entry not in cache:
                sources = [key for key in cache if key[1].suffix.lower() != ".har"]
                if len(sources) >= 8:
                    cache.pop(sources[0])
            cache[entry] = record
        with self.snapshot_lock:
            # A background re-read of the file on screen must not clear its "changed" mark. Reload does that.
            if select or i != self.selected or i not in self.stamps:
                self.stamps[i] = record[1:]
            if select:
                self.selected = i
        return dict(record[0], answered=bool(self.answers), **self.about(i))

    def about(self, i):
        return dict(version=self.version, files=self.files, index=i, cut=self.cut, root=self.root.as_posix(), folder=self.folder)

    def changed(self, i):
        if i not in self.stamps:
            return True
        paths, old = self.stamps[i]
        return stamp(paths) != old

    def changes(self):
        # Snapshot only the references. File system I/O never holds this lock.
        with self.snapshot_lock:
            watched = self.stamps.copy()
            selected = self.selected
        dirty = [i for i, (paths, old) in watched.items() if stamp(paths) != old]
        return dict(
            version=self.version,
            index=selected,
            changed=selected not in watched or selected in dirty,
            dirty=dirty,
        )

    def symbols(self, i):
        report = self.analyze(i, select=False)
        fields = (
            "name",
            "title",
            "signature",
            "usr",
            "line",
            "end",
            "calls",
            "events",
            "params",
            "summary",
            "role",
            "purpose",
            "owner",
            "fieldRefs",
        )
        return dict(
            index=i,
            classes=report["classes"],
            build=report["build"],
            issues=report["issues"],
            hash=report["hash"],
            functions=[{k: f[k] for k in (*fields, "start", "local", "words") if k in f} for f in report["functions"]],
        )


# Set in the desktop app, which shows the system's own file dialog. Otherwise Zenity does.
pick = None
# Set in the desktop app: what its window must show to get the key.
window_secret = None
# Set for the folder launcher: only that Chrome process, or one it started, may take the key.
browser_pid = None


def _client_pid(conn):
    """Process that opened this connection, from the system's socket table. None when it cannot be shown."""
    import socket, struct

    try:
        peer_ip, peer_port = conn.getpeername()[:2]
        local_ip, local_port = conn.getsockname()[:2]
        want_local = f"{struct.unpack('<I', socket.inet_aton(peer_ip))[0]:08X}:{peer_port:04X}"
        want_remote = f"{struct.unpack('<I', socket.inet_aton(local_ip))[0]:08X}:{local_port:04X}"
    except (OSError, TypeError):
        return None
    inode = None
    for table in ("/proc/net/tcp", "/proc/net/tcp6"):
        try:
            rows = Path(table).read_text().splitlines()[1:]
        except OSError:
            continue
        for row in rows:
            parts = row.split()
            if len(parts) > 9 and parts[1] == want_local and parts[2] == want_remote:
                inode = parts[9]
                break
        if inode:
            break
    if not inode:
        return None
    needle = f"socket:[{inode}]"
    for entry in Path("/proc").iterdir():
        if not entry.name.isdigit():
            continue
        try:
            for fd in (entry / "fd").iterdir():
                if os.readlink(fd) == needle:
                    return int(entry.name)
        except OSError:
            continue
    return None


def _from_browser(conn):
    """True when this connection belongs to the Chrome window this program started."""
    pid = _client_pid(conn)
    seen = set()
    while pid and pid not in seen:
        if pid == browser_pid:
            return True
        seen.add(pid)
        try:
            parent = int(Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[1])
        except (OSError, IndexError, ValueError):
            return False
        pid = parent
    return False


class Desktop:
    """The desktop app starts this program and talks to it in JSON lines over its input and output:
    it first sends a secret that only its own window adds to the request for the key, then it is told where
    the window can connect, and asked to show a file dialog. No key is ever sent."""

    def __init__(self, server):
        self.answers = queue.Queue()
        self.server = server
        self.end_children = own_group()
        self.secret = str(json.loads(sys.stdin.readline())["window"])
        if len(self.secret) < 32:
            raise ValueError("The window's secret is too short.")

    def say(self, **message):
        sys.stdout.write(json.dumps(message) + "\n")
        sys.stdout.flush()

    def pick(self, kind, title):
        self.say(pick=kind, title=title, endings=filetypes.endings())
        return self.answers.get()

    def listen(self):
        for line in sys.stdin:
            try:
                self.answers.put(json.loads(line).get("path"))
            except (ValueError, AttributeError):
                continue
        # The app closed or crashed: stop too, also when a dialog was open.
        self.end_children()
        self.answers.put(None)
        self.server.shutdown()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def send(self, obj, status=200, typ="application/json"):
        data = obj if isinstance(obj, bytes) else json.dumps(obj).encode()
        self.send_response(status)
        self.send_header("Content-Type", typ + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'",
        )
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        scripts = ("/ui.js", "/grammar.js", "/i18n.js", "/messages_ui.js", "/messages_code.js", "/messages_data.js", "/links.js")
        if self.path != "/" and self.path not in scripts:
            return self.send({}, 404)
        page = self.path == "/"
        body = (base / ("index.html" if page else self.path[1:])).read_bytes()
        if page:
            body = body.replace(b"@VERSION@", VERSION.encode())
        self.send(
            body,
            200,
            "text/html" if page else "text/javascript",
        )

    def do_POST(self):
        global project, claimed
        if browser_pid and not _from_browser(self.connection):
            return self.send({}, 403)
        if self.path == "/claim":
            # One-time hand-over of the key to the desktop window; refused after the first request.
            with claim_lock:
                if claimed or self.headers.get("Origin") != origin or not (
                    window_secret is None or secrets.compare_digest(self.headers.get("X-Window", "").encode(), window_secret.encode())
                ):
                    return self.send({}, 403)
                claimed = True
            return self.send(dict(key=key))
        if self.headers.get("Origin") != origin or self.headers.get("X-Key") != key:
            return self.send({}, 403)
        try:
            if self.path == "/check":
                return self.send(project.changes())
            if self.path == "/preferences":
                size = int(self.headers.get("Content-Length", "0"))
                if not 0 <= size <= 1000:
                    return self.send({}, 413)
                return self.send(languages.save(json.loads(self.rfile.read(size))) if size else languages.load())
            # Concurrent writes are serialized, but never queue behind the picker or an AI request.
            if not lock.acquire(blocking=False):
                return self.send(
                    dict(
                        error="The reader is busy. Retry after the current operation."
                    ),
                    409,
                )
            try:
                if self.path == "/assistant":
                    size = int(self.headers.get("Content-Length", "0"))
                    if not 0 < size <= 150000:
                        return self.send({}, 413)
                    return self.send(handle(project, json.loads(self.rfile.read(size))))
                if self.path.startswith("/symbols/"):
                    return self.send(project.symbols(int(self.path.split("/")[-1])))
                if self.path in ("/folder", "/file", "/demo"):
                    path = base / "demo"
                    if self.path != "/demo":
                        lang = languages.load()["ui"]
                        path = pick(self.path[1:], languages.PICKER[lang]) if pick else None
                        if pick and not path:
                            return self.send(dict(cancel=True))
                    if self.path != "/demo" and not pick:
                        result = subprocess.run(
                            [
                                "zenity",
                                "--file-selection",
                                "--title=PlainSight • " + languages.PICKER[lang],
                            ]
                            + (["--directory"] if self.path == "/folder" else []),
                            capture_output=True,
                            text=True,
                            # The dialog's own buttons follow too, where the system has that language installed.
                            env=dict(os.environ, LANGUAGE=lang.replace("-", "_")) if lang != "en" else None,
                        )
                        if result.returncode:
                            return self.send(dict(cancel=True))
                        path = result.stdout.strip()
                    nxt = Project(path)
                    project = nxt
                i = (
                    int(self.path.split("/")[-1])
                    if self.path.startswith("/select/")
                    else project.selected
                )
                try:
                    obj = project.analyze(i, self.path == "/reload")
                except Exception as e:
                    obj = dict(
                        error=str(e),
                        version=project.version,
                        files=project.files,
                        root=project.root.as_posix(),
                        folder=project.folder,
                        index=i,
                    )
            finally:
                lock.release()
            self.send(obj)
        except Exception as e:
            self.send(dict(error=str(e)))


if __name__ == "__main__":
    import argparse

    cli = argparse.ArgumentParser(
        prog="plainsight",
        description="Read what a program does in everyday language. Opens a desktop window by default.",
    )
    cli.add_argument(
        "path",
        nargs="?",
        default=base / "demo",
        help="source file or project folder (default: recording example)",
    )
    outputs = cli.add_mutually_exclusive_group()
    outputs.add_argument(
        "--json",
        action="store_true",
        help="print analysis of the selected file as JSON and exit",
    )
    outputs.add_argument(
        "--serve",
        action="store_true",
        help="print a private local URL instead of opening Chrome",
    )
    # Used by the desktop app only.
    outputs.add_argument("--desktop", action="store_true", help=argparse.SUPPRESS)
    cli.add_argument("--version", action="version", version=f"PlainSight {VERSION}")
    args = cli.parse_args()
    try:
        project = Project(args.path)
    except (ValueError, OSError, subprocess.TimeoutExpired) as exc:
        cli.error(str(exc))
    if args.json:
        print(json.dumps(project.analyze(project.selected)))
        sys.exit()
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    origin = "http://127.0.0.1:" + str(server.server_port)
    url = origin + "/#" + key
    claim_lock = threading.Lock()
    claimed = True
    if args.serve:
        print(url, flush=True)
    elif args.desktop:
        server.daemon_threads = True
        claimed = False
        desktop = Desktop(server)
        pick = desktop.pick
        window_secret = desktop.secret
        threading.Thread(target=desktop.listen, daemon=True).start()
        desktop.say(origin=origin)
    else:
        profile_dir = tempfile.TemporaryDirectory(
            prefix="plainsight-view-", ignore_cleanup_errors=True
        )
        profile = profile_dir.name
        chrome = (
            os.environ.get("CHROME_BIN")
            or shutil.which("google-chrome")
            or shutil.which("chromium")
        )
        if not chrome:
            sys.exit(
                "Set CHROME_BIN to a Chrome or Chromium executable, or use --serve."
            )
        browser = subprocess.Popen(
            [
                chrome,
                "--user-data-dir=" + str(profile),
                "--disable-background-networking",
                "--no-first-run",
                "--no-default-browser-check",
                "--disable-sync",
                "--window-size=1440,920",
                "--class=PlainSight",
                "--app=" + origin + "/",
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

        def watch():
            browser.wait()
            server.shutdown()

        threading.Thread(target=watch, daemon=True).start()
        claimed = False
        browser_pid = browser.pid
    server.serve_forever()
