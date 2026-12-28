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
"""Brings an installed PlainSight to this version, changing only what differs. Nothing is downloaded.

It runs with the Python inside PlainSight, from a file that holds this program and the changed parts.
Every part of the copy is checked before anything is touched, and the result is checked again.
A copy that is not known is left exactly as it is."""
import argparse, contextlib, errno, hashlib, io, json, lzma, os, shutil, subprocess, sys, tempfile, time, zipfile
from pathlib import Path

HOME = "https://github.com/Amishgangsta/Plain-Sight/releases/latest"
UNKNOWN = "This copy can’t be changed by the small update. Get the full version instead."
DAMAGED = "The update file is damaged. Download it again."
OPEN = "PlainSight is still open. Close it and try again."
SPACE = "There is not enough free disk space."
FOLDER = "PlainSight can’t write in its own folder."
REFUSED = "Permission was not given."
MANAGER = "The system’s package manager could not install the update."
MISSING = "No PlainSight was found. Get the full version instead."
CURRENT = "PlainSight is up to date."
BUSY = "Another update is already running."
FAILED = "The update could not be finished. Try again, or get the full version."


class Stop(Exception):
    """The update ends here. The text is one of the messages above; the detail is for a terminal."""

    def __init__(self, text, detail=""):
        super().__init__(text)
        self.text, self.detail = text, detail


class Update:
    """The file this program came in."""

    def __init__(self, path):
        with zipfile.ZipFile(path) as z:
            self.header = json.loads(z.read("header.json"))
            self.words = json.loads(z.read("messages.json"))
        self.path = path
        self.version = self.header["version"]

    def parts(self, kind):
        """The changed parts for one kind of copy, checked."""
        try:
            with zipfile.ZipFile(self.path) as z:
                data = lzma.decompress(z.read(kind + ".xz"))
        except (KeyError, lzma.LZMAError, zipfile.BadZipFile, OSError) as e:
            raise Stop(DAMAGED, str(e))
        if hashlib.sha256(data).hexdigest() != self.header[kind]["parts"]:
            raise Stop(DAMAGED)
        return io.BytesIO(data)


@contextlib.contextmanager
def alone(path, made_here=False):
    """Two updates never work on the same copy: the second one is refused."""
    f = os.open(path, os.O_RDWR | os.O_CREAT if made_here else os.O_RDONLY, 0o600)
    mine = False
    try:
        try:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(f, msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as e:
            if os.name == "nt" or e.errno in (errno.EAGAIN, errno.EACCES):
                raise Stop(BUSY, str(e))
            # Some network disks have no such locks: there the update goes on without one. Any other trouble stops it.
            if e.errno not in (errno.EBADF, errno.ENOLCK, errno.EOPNOTSUPP, errno.ENOSYS):
                raise Stop(FAILED, str(e))
        mine = True
        yield
    finally:
        os.close(f)
        if mine and made_here:
            try:
                os.unlink(path)
            except OSError:
                pass  # another update already waits for it


def digest(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while block := f.read(1 << 20):
            h.update(block)
    return h.hexdigest()


def mark(path):
    """Which file is there now, without reading it: another file, or a change, gives another mark. "" means none.
    A handle gives the mark of the open file itself, whatever has its name by now."""
    try:
        s = os.fstat(path) if isinstance(path, int) else os.lstat(path)
    except FileNotFoundError:
        return ""
    return s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns


def pieces(steps, old, new):
    """The bytes of a file: each step is [1, start, size] out of the old file or [0, start, size] out of the update."""
    for from_old, start, size in steps:
        source = old if from_old else new
        source.seek(start)
        while size:
            block = source.read(min(size, 1 << 20))
            if not block:
                raise Stop(UNKNOWN, "a part is shorter than expected")
            size -= len(block)
            yield block


def room(folder, size):
    if shutil.disk_usage(folder).free < size + (64 << 20):
        raise Stop(SPACE, f"{size >> 20} MB needed in {folder}")


# ---- Debian package: the complete new package is put together from the installed files, then the system installs it.

def package(plan, new, root="/"):
    """The bytes of the new package, in order. Every reused file must be exactly the one expected."""
    for step in plan:
        if step[0] == "new":
            yield from pieces([[0, step[1], step[2]]], None, new)
            continue
        _, name, size, wanted = step
        h, left = hashlib.sha256(), size
        try:
            with open(os.path.join(root, name.lstrip("/")), "rb") as f:
                while left and (block := f.read(min(left, 1 << 20))):
                    h.update(block)
                    left -= len(block)
                    yield block
        except OSError as e:
            raise Stop(UNKNOWN, str(e))
        if left or h.hexdigest() != wanted:
            raise Stop(UNKNOWN, f"different: {name}")


# Runs with administrator rights: takes the package from its input into a folder only root can reach, checks it, installs it.
INSTALL = """umask 077; d=$(mktemp -d /tmp/plainsight-update.XXXXXXXX) || exit 5
trap 'rm -rf "$d"' EXIT; f=$d/plainsight.deb; cat > "$f" || exit 5
printf '%s  %s\\n' "$1" "$f" | sha256sum -c --status || exit 6
export DEBIAN_FRONTEND=noninteractive LC_ALL=C.UTF-8
if command -v apt-get >/dev/null; then apt-get -o DPkg::Lock::Timeout=60 install -y --no-remove "$f"; else dpkg -i "$f"; fi >&2 || exit 7"""


def installed_deb():
    try:
        r = subprocess.run(["dpkg-query", "-W", "-f", "${Status}|${Version}", "plainsight"], capture_output=True, text=True)
    except OSError:
        return None
    status, _, version = r.stdout.partition("|")
    return version if r.returncode == 0 and status == "install ok installed" else None


DEB_FOLDER = "/opt/PlainSight"


def update_deb(update, say):
    if not os.path.isdir(DEB_FOLDER):
        raise Stop(UNKNOWN, f"not there: {DEB_FOLDER}")
    with alone(DEB_FOLDER):
        return exchange_deb(update, say)


def exchange_deb(update, say):
    if installed_deb() == update.version:
        raise Stop(CURRENT)
    about, new = update.header["deb"], update.parts("deb")
    say("check")
    # A first pass checks everything, so nobody is asked for a password for an update that can't work.
    h = hashlib.sha256()
    for block in package(about["plan"], new):
        h.update(block)
    if h.hexdigest() != about["sha256"]:
        raise Stop(UNKNOWN)
    room("/tmp", about["size"])  # emptied when the computer starts, so nothing stays behind for good
    room("/opt", about["size"])
    script = ["/bin/sh", "-c", INSTALL, "plainsight-update", about["sha256"]]
    window = os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")
    if os.geteuid() == 0:
        ask = []
    elif window and shutil.which("pkexec"):
        ask = ["pkexec"]
    elif sys.stderr.isatty() and shutil.which("sudo"):
        ask = ["sudo"]
    else:
        raise Stop(REFUSED, "neither pkexec nor sudo can ask for the password here")
    say("install")
    with tempfile.TemporaryFile() as notes:
        p = subprocess.Popen(ask + script, stdin=subprocess.PIPE, stdout=notes, stderr=notes if ask != ["sudo"] else None)
        try:
            with p.stdin:
                for block in package(about["plan"], new):
                    p.stdin.write(block)
        except BrokenPipeError:
            pass
        code = p.wait()
        notes.seek(0)
        detail = notes.read()[-2000:].decode("utf-8", "replace").strip()
    if installed_deb() == update.version and code == 0:
        return "/opt/PlainSight/plainsight"
    if code in (126, 127) or ask == ["sudo"] and code == 1:
        raise Stop(REFUSED, detail)
    raise Stop({5: SPACE, 6: DAMAGED}.get(code, MANAGER), detail)


# ---- AppImage: one file. The new one is written beside it and takes its place in one step.

def known_image(update, path):
    """The version of this AppImage, or None when it is not one the update knows."""
    about = update.header["appimage"]
    try:
        size = os.path.getsize(path)
        sizes = {about["size"]: update.version, **{v["size"]: k for k, v in about["from"].items()}}
        if size not in sizes:
            return None
        found = digest(path)
    except OSError:
        return None
    if found == about["sha256"]:
        return update.version
    return next((k for k, v in about["from"].items() if v["sha256"] == found), None)


def own_folder(name):
    """Where this person's desktop or downloads are; the folder has another name in every language."""
    try:
        return Path(subprocess.run(["xdg-user-dir", name], capture_output=True, text=True).stdout.strip() or Path.home())
    except OSError:
        return Path.home()


def has_shortcut(path):
    """Whether a menu entry or another shortcut of this person starts the file by its present name."""
    home = Path.home()
    data = Path(os.environ.get("XDG_DATA_HOME") or home / ".local/share")
    config = Path(os.environ.get("XDG_CONFIG_HOME") or home / ".config")
    for folder in (data / "applications", config / "autostart", home / "Desktop", own_folder("DESKTOP")):
        try:
            for entry in folder.glob("*.desktop"):
                if path.name in entry.read_text("utf-8", "replace"):
                    return True
        except OSError:
            continue
    return False


def update_appimage(update, say, chosen):
    chosen = Path(os.path.abspath(chosen))
    path = chosen.resolve()
    if not path.is_file():
        raise Stop(UNKNOWN, f"not there: {path}")
    with alone(path):
        return exchange_image(update, say, chosen, path)


def give_name(handle, place):
    """A name for an open file. It never overwrites: a download that takes the name at this very moment stays."""
    os.link(f"/proc/self/fd/{handle}", place, src_dir_fd=handle)


@contextlib.contextmanager
def new_file(folder):
    """A file to write in this folder, and a function that gives it a hidden name. Before that it has no name, so an update
    that is interrupted leaves nothing behind. Where the disk has no such files, it has the hidden name from the start."""
    hidden = None
    try:
        handle = os.open(folder, os.O_TMPFILE | os.O_RDWR, 0o600)
    except (OSError, AttributeError):  # some builds of Python don't know such files either
        handle, hidden = tempfile.mkstemp(prefix=".plainsight-update-", dir=folder)

    def named():
        nonlocal hidden
        if not hidden:
            name = os.path.join(folder, ".plainsight-update-" + os.urandom(8).hex())
            give_name(handle, name)
            hidden = name
        return hidden

    with open(handle, "wb") as out:
        try:
            yield out, named
        finally:
            # A name proves nothing: only this very file is removed, never another one that has the name by now.
            if hidden and mark(hidden)[:2] == mark(handle)[:2]:
                os.unlink(hidden)


def exchange_image(update, say, chosen, path):
    say("check")
    before = mark(path)
    old = known_image(update, path)
    if old == update.version:
        raise Stop(CURRENT)
    if not old:
        raise Stop(UNKNOWN, str(path))
    about, new = update.header["appimage"], update.parts("appimage")
    folder = path.parent
    if not os.access(folder, os.W_OK):
        raise Stop(FOLDER, str(folder))
    room(folder, about["size"])
    say("install")
    try:
        with new_file(folder) as (out, named):
            with open(path, "rb") as source:
                out.writelines(pieces(about["from"][old]["steps"], source, new))
            out.flush()
            handle = out.fileno()
            os.fchmod(handle, (path.stat().st_mode & 0o777) | 0o100)
            os.fsync(handle)
            # What counts is what is on the disk now, not what was written.
            ours = mark(handle)
            os.lseek(handle, 0, os.SEEK_SET)
            if digest(os.dup(handle)) != about["sha256"]:
                raise Stop(UNKNOWN)
            # The version in the name changes too, unless something starts the file by its present name.
            renamed = folder / path.name.replace(old, update.version)
            place = path if chosen != path or has_shortcut(path) or mark(renamed) else renamed
            # Another file that somebody has put there meanwhile stays.
            if mark(path) != before or mark(handle) != ours:
                raise OSError(f"changed: {path}")
            if place != path:
                try:
                    give_name(handle, place)
                except OSError:
                    place = path  # the name is taken, or the disk has no second names
            if place != path:
                if mark(path) == before:
                    path.unlink()
            else:
                # Only a file with a name can take the place of another one in one step.
                hidden = named()
                if mark(hidden) != ours or mark(path) != before:
                    raise OSError(f"changed: {path}")
                os.replace(hidden, path)
    except OSError as e:
        raise Stop(FAILED, str(e))
    return str(place)


# ---- Windows: only the changed files are exchanged, each in one step, so none is ever missing. Any failure puts the old ones back.

WORK = ".plainsight-update"


def put_back(root, work, about, written=None):
    """Preflight the whole interrupted exchange before restoring any file.
    `written` is given during immediate rollback: the mark of each file this update has just exchanged."""
    aside, record = work / "old", work / "plan.json"
    if written is None and not record.exists():
        # The plan is there from before the first exchange until the last file is right. Without it nothing
        # needs to be put back: the exchange had not begun, or was finished and only clearing up was interrupted.
        shutil.rmtree(work, ignore_errors=True)
        return
    try:
        plan = json.loads(record.read_text("utf-8"))
        if not isinstance(plan, dict):
            raise Stop(UNKNOWN, f"invalid recovery plan: {record}")
        # Validate names against the update before using them as paths. An empty
        # old hash denotes an addition and an empty new hash denotes a removal.
        # The unfinished update may have been an older one, so both hashes may be of any version this one knows.
        for name, pair in plan.items():
            if not isinstance(pair, list) or len(pair) != 2:
                raise Stop(UNKNOWN, f"invalid recovery entry: {name}")
            change, removed = about["changed"].get(name), about["removed"].get(name)
            known = {change["sha256"], *change["from"]} if change else {"", *removed} if removed else set()
            if not set(pair) <= known:
                raise Stop(UNKNOWN, f"left from another update: {name}")
        files = {p.relative_to(aside).as_posix(): p for p in aside.rglob("*") if p.is_file()}
        backups = {}
        for name, f in files.items():
            if name not in plan or not plan[name][0]:
                raise Stop(UNKNOWN, f"left from another update: {f}")
            if written is not None and name not in written:
                # Its exchange failed, so the original is still in its place and this second name is not needed.
                continue
            backups[name] = mark(f)
            if digest(f) != plan[name][0] or mark(f) != backups[name]:
                raise Stop(UNKNOWN, f"changed old file: {f}")
    except (OSError, ValueError, TypeError) as e:
        raise Stop(UNKNOWN, f"left from another update: {work}: {e}")

    seen = dict(written or {})
    if written is None:
        for name, (old, new) in plan.items():
            target = root / name
            seen[name] = mark(target)
            if seen[name] and digest(target) not in (old, new):
                raise Stop(UNKNOWN, f"changed since an update that did not finish: {name}")
            if not old and (work / "new" / name).exists():
                # This addition never got to its place, so a file there is somebody's own.
                del seen[name]

    spoiled = []
    for name, before in seen.items():
        to, kept = root / name, files.get(name)
        if kept:
            to.parent.mkdir(parents=True, exist_ok=True)
        # What somebody has put there meanwhile stays, and the others go back.
        there = mark(to)
        if there not in ("", before) and digest(to) not in plan[name]:
            continue
        # Reading the target can take long, so the old file is looked at again after it.
        if kept and mark(kept) != backups[name]:
            spoiled.append(name)
            continue
        # The last look at the target comes directly before the step.
        if mark(to) != there:
            continue
        if kept:
            # On Windows rename refuses to overwrite a file that appears at this very moment.
            (os.replace if there else os.rename)(kept, to)
        elif there and not plan[name][0]:
            to.unlink()
    if spoiled:
        # The plan and the folder stay, because these files are not back.
        raise Stop(UNKNOWN, f"changed old files in {aside}: {', '.join(spoiled)}")
    # Everything is back. Without the plan, an interrupted clearing up can't make a later file look like ours.
    record.unlink(missing_ok=True)
    shutil.rmtree(work, ignore_errors=True)


def keep(file, aside, part):
    """A second name for the old file; a copy where the disk has no second names. Only a complete copy gets its place."""
    aside.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.link(file, aside)
    except OSError:
        shutil.copy2(file, part)
        os.replace(part, aside)


def closed(program, seconds):
    """Windows lets nobody write to a program that is running."""
    end = time.monotonic() + seconds
    while True:
        try:
            with open(program, "r+b"):
                return
        except FileNotFoundError:
            raise Stop(MISSING, str(program))
        except PermissionError as e:
            if time.monotonic() > end:
                raise Stop(OPEN, str(e))
        time.sleep(0.3)


def update_folder(update, say, root, wait=0):
    root = Path(root)
    if not root.is_dir():
        raise Stop(MISSING, str(root))
    try:
        with alone(root / (WORK + ".lock"), made_here=True):
            closed(root / update.header["windows"]["program"], wait)
            return exchange_folder(update, say, root)
    except PermissionError as e:
        raise Stop(FOLDER, str(e))


def exchange_folder(update, say, root):
    about = update.header["windows"]
    work = root / WORK
    say("check")
    try:
        put_back(root, work, about)
    except OSError as e:
        raise Stop(OPEN if isinstance(e, PermissionError) else FAILED, str(e))
    try:
        found = {}
        for name in [*about["same"], *about["changed"], *about["removed"]]:
            try:
                found[name] = digest(root / name)
            except FileNotFoundError:
                found[name] = ""
        for name, wanted in about["same"].items():
            if found[name] != wanted:
                raise Stop(UNKNOWN, f"different: {name}")
        jobs = {n: a for n, a in about["changed"].items() if found[n] != a["sha256"]}
        gone = [n for n in about["removed"] if found[n]]
        if not jobs and not gone:
            raise Stop(CURRENT)
        for name, a in jobs.items():
            if found[name] not in a["from"]:
                raise Stop(UNKNOWN, f"different: {name}")
        for name in gone:
            if found[name] not in about["removed"][name]:
                raise Stop(UNKNOWN, f"different: {name}")
        if work.exists():
            # Old files that are still in use must not mix with the ones this update keeps aside.
            raise Stop(OPEN, f"still in use: {work}")
        new = update.parts("windows")
        room(root, sum(a["size"] for a in jobs.values()))
        say("install")
        # A removal-only retry stages no files but still needs a recovery plan.
        work.mkdir()
        for name, a in jobs.items():
            to = work / "new" / name
            to.parent.mkdir(parents=True, exist_ok=True)
            h = hashlib.sha256()
            source = open(root / name, "rb") if found[name] else None
            try:
                with open(to, "wb") as out:
                    for block in pieces(a["from"][found[name]], source, new):
                        h.update(block)
                        out.write(block)
                    out.flush()
                    os.fsync(out.fileno())
            finally:
                if source:
                    source.close()
            if h.hexdigest() != a["sha256"]:
                raise Stop(UNKNOWN, f"not right: {name}")
        with open(work / "plan.tmp", "w", encoding="utf-8") as out:
            # What each file holds before and after.
            json.dump({n: [found[n], jobs[n]["sha256"] if n in jobs else ""] for n in [*jobs, *gone]}, out)
            out.flush()
            os.fsync(out.fileno())
        (work / "plan.tmp").rename(work / "plan.json")
    except Stop:
        shutil.rmtree(work, ignore_errors=True)
        raise
    except PermissionError as e:
        shutil.rmtree(work, ignore_errors=True)
        raise Stop(FOLDER, str(e))
    except OSError as e:
        shutil.rmtree(work, ignore_errors=True)
        raise Stop(FAILED, str(e))
    written = {}
    try:
        # The files that tell the version come last: a copy that was interrupted still offers the update again.
        last = about["last"]
        for name in sorted([*jobs, *gone], key=lambda n: (last.index(n) if n in last else -1, n)):
            source, target = work / "new" / name, root / name
            # Moving keeps the mark, so what is ours is known before it gets to its place.
            ours = mark(source) if name in jobs else ""
            if not found[name]:
                target.parent.mkdir(parents=True, exist_ok=True)
                if mark(target):
                    raise FileExistsError(str(target))
                os.rename(source, target)
            else:
                aside, before = work / "old" / name, mark(target)
                keep(target, aside, work / "copying")
                if digest(aside) != found[name] or mark(target) != before:
                    # Somebody changed it since the check above: theirs stays, and the others go back.
                    aside.unlink()
                    raise OSError(f"changed: {name}")
                if name in jobs:
                    os.replace(source, target)
                else:
                    target.unlink()
            written[name] = ours
        for name, a in jobs.items():
            if digest(root / name) != a["sha256"]:
                raise OSError(f"not right: {name}")
        # Now the update is finished: without its plan nothing is ever put back, however clearing up ends.
        # Only this one file decides, because Windows does not rename a folder while anything in it is open.
        (work / "plan.json").unlink()
    except OSError as e:
        try:
            put_back(root, work, about, written)
        except (OSError, Stop) as worse:
            raise Stop(FAILED, f"{e}; the old files are in {work}: {worse}")
        raise Stop(OPEN if isinstance(e, PermissionError) else FAILED, str(e))
    shutil.rmtree(work, ignore_errors=True)
    for name in gone:
        for folder in (root / name).parents:
            if folder == root:
                break
            try:
                folder.rmdir()
            except OSError:
                break
    if os.name == "nt":
        registered(update, root)
        forget_installer()
    return str(root / about["program"])


def forget_installer():
    """Installers before 1.5.0 left a hidden copy of themselves, as big as the program's download. Nothing uses it."""
    if place := os.environ.get("LOCALAPPDATA"):
        folder = Path(place) / "plainsight-updater"
        try:
            for name in ("installer.exe", "package.7z"):
                (folder / name).unlink(missing_ok=True)
            folder.rmdir()  # only when nothing else is in it
        except OSError:
            pass


def registered(update, root):
    """The version Windows shows in its list of programs."""
    import winreg
    key = update.header["windows"]["key"]
    for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        try:
            with winreg.OpenKey(hive, rf"Software\{key}", 0, winreg.KEY_READ | winreg.KEY_WOW64_64KEY) as k:
                place = winreg.QueryValueEx(k, "InstallLocation")[0]
            if os.path.normcase(os.path.abspath(place)) != os.path.normcase(os.path.abspath(root)):
                continue
            with winreg.OpenKey(hive, rf"Software\Microsoft\Windows\CurrentVersion\Uninstall\{key}", 0,
                                winreg.KEY_READ | winreg.KEY_WRITE | winreg.KEY_WOW64_64KEY) as k:
                old = winreg.QueryValueEx(k, "DisplayVersion")[0]
                name = winreg.QueryValueEx(k, "DisplayName")[0]
                winreg.SetValueEx(k, "DisplayVersion", 0, winreg.REG_SZ, update.version)
                winreg.SetValueEx(k, "DisplayName", 0, winreg.REG_SZ, name.replace(old, update.version))
        except OSError:
            continue


# ---- Opened by a person on Linux: a few questions in small windows, or in the terminal.

def language(codes):
    """The place of PlainSight's own language in the list."""
    chosen = os.environ.get("PLAINSIGHT_LANGUAGE")
    if os.environ.get("XDG_CONFIG_HOME"):
        config = Path(os.environ["XDG_CONFIG_HOME"]) / "plainsight"
    elif os.name == "nt":
        config = Path(os.environ.get("APPDATA", "")) / "PlainSight"
    else:
        config = Path.home() / ".config/plainsight"
    try:
        for line in (config / "languages.conf").read_text("utf-8").splitlines():
            name, _, value = (p.strip() for p in line.partition("="))
            if name == "ui":
                chosen = chosen or value
    except (OSError, UnicodeDecodeError):
        pass
    return codes.index(chosen) if chosen in codes else 0


class Talk:
    def __init__(self, update):
        self.words = update.words
        self.at = language(self.words["codes"])
        window = os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")
        self.tool = next((t for t in ("zenity", "kdialog") if shutil.which(t)), None) if window else None

    def t(self, text, *values):
        text = self.words["rows"].get(text, [text])[self.at if text in self.words["rows"] else 0]
        for i, value in enumerate(values):
            text = text.replace("{%d}" % i, value)
        return text

    def run(self, *command):
        r = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
        return r.returncode == 0, r.stdout.strip()

    def tell(self, text, bad=False):
        print(text, file=sys.stderr if bad else sys.stdout, flush=True)
        if self.tool == "zenity":
            self.run("zenity", "--error" if bad else "--info", "--no-markup", "--width=420", "--title=PlainSight", "--text=" + text)
        elif self.tool == "kdialog":
            self.run("kdialog", "--title", "PlainSight", "--error" if bad else "--msgbox", text)

    @contextlib.contextmanager
    def working(self):
        """A small window for as long as the update takes."""
        text = self.t("Updating PlainSight…")
        print(text, flush=True)
        shown = None
        if self.tool == "zenity":
            shown = subprocess.Popen(["zenity", "--progress", "--pulsate", "--no-cancel", "--auto-close", "--width=420", "--title=PlainSight", "--text=" + text],
                                     stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        elif self.tool == "kdialog":
            self.run("kdialog", "--title", "PlainSight", "--passivepopup", text, "15")
        try:
            yield
        finally:
            if shown:
                shown.stdin.close()
                shown.terminate()
                shown.wait()

    def agree(self, text):
        if self.tool == "zenity":
            return self.run("zenity", "--question", "--no-markup", "--width=420", "--title=PlainSight", "--text=" + text,
                            "--ok-label=" + self.t("Update now"), "--cancel-label=" + self.t("Later"))[0]
        if self.tool == "kdialog":
            return self.run("kdialog", "--title", "PlainSight", "--yes-label", self.t("Update now"), "--no-label", self.t("Later"), "--yesno", text)[0]
        if not sys.stdin.isatty():
            return False
        return input(text + " [y/N] ").strip().lower() in ("y", "yes")

    def choose(self, found):
        """One of several copies: (number of the copy) or None."""
        title = self.t("Which PlainSight should be updated?")
        rows = [f"{version} • {place}" for _, version, place in found]
        if self.tool == "zenity":
            ok, answer = self.run("zenity", "--list", "--width=720", "--height=320", "--title=PlainSight", "--text=" + title,
                                  "--column=PlainSight", "--hide-header", *rows)
        elif self.tool == "kdialog":
            ok, answer = self.run("kdialog", "--title", "PlainSight", "--menu", title, *[x for r in rows for x in (r, r)])
        elif sys.stdin.isatty():
            print(title, *(f"{i}. {r}" for i, r in enumerate(rows, 1)), sep="\n")
            answer = input("> ").strip()
            return int(answer) - 1 if answer.isdecimal() and 0 < int(answer) <= len(rows) else None
        else:
            return None
        return rows.index(answer) if ok and answer in rows else None

    def pick(self):
        title = self.t("Choose your PlainSight AppImage")
        if self.tool == "zenity":
            return self.run("zenity", "--file-selection", "--title=" + title, "--file-filter=AppImage | *.AppImage *.appimage")[1]
        if self.tool == "kdialog":
            return self.run("kdialog", "--title", title, "--getopenfilename", str(Path.home()), "*.AppImage *.appimage")[1]
        return ""


def copies(update):
    """Every PlainSight this person is likely to have: the package, and AppImages in the usual places."""
    found = []
    if version := installed_deb():
        found.append(("deb", version, "/opt/PlainSight"))
    home, seen = Path.home(), set()
    for folder in (update.path.parent, own_folder("DOWNLOAD"), own_folder("DESKTOP"), home, home / "Downloads", home / "Applications",
                   home / "Desktop", home / "bin", home / ".local/bin"):
        try:
            for p in sorted(folder.iterdir()):
                if p.name.lower().endswith(".appimage") and "plainsight" in p.name.lower() and p.is_file() and p.resolve() not in seen:
                    seen.add(p.resolve())
                    if version := known_image(update, p):
                        found.append(("appimage", version, str(p)))
        except OSError:
            continue
    return found


def person(update, chosen):
    talk = Talk(update)
    try:
        found = [("appimage", known_image(update, chosen) or "?", chosen)] if chosen else copies(update)
        old = [c for c in found if c[1] != update.version]
        if found and not old:
            raise Stop(CURRENT)
        if not old:
            path = talk.pick()
            if not path:
                raise Stop(MISSING)
            old = [("appimage", known_image(update, path) or "?", path)]
        at = 0 if len(old) == 1 else talk.choose(old)
        if at is None:
            return 1
        kind, version, place = old[at]
        if kind == "appimage" and version == "?":
            raise Stop(UNKNOWN)
        if not talk.agree(talk.t("Update PlainSight {0} to {1}?", version, update.version) + "\n" + place):
            return 1
        quiet = lambda step: None
        with talk.working():
            update_deb(update, quiet) if kind == "deb" else update_appimage(update, quiet, place)
        talk.tell(talk.t("PlainSight was updated to {0}.", update.version))
        return 0
    except Stop as e:
        if e.detail:
            print(e.detail, file=sys.stderr)
        done = e.text == CURRENT
        talk.tell(talk.t(e.text) + ("" if done else "\n" + HOME), bad=not done)
        return 0 if done else 1


def main():
    cli = argparse.ArgumentParser(prog="PlainSight update", description="Updates the PlainSight you have. Your files and settings stay as they are.")
    cli.add_argument("appimage", nargs="?", help="the PlainSight AppImage to update, if it is not found by itself")
    # Used by PlainSight and by the Windows update.
    cli.add_argument("--kind", choices=["deb", "appimage", "windows"], help=argparse.SUPPRESS)
    cli.add_argument("--place", help=argparse.SUPPRESS)
    cli.add_argument("--wait", type=float, default=0, help=argparse.SUPPRESS)
    cli.add_argument("--result", help=argparse.SUPPRESS)
    args = cli.parse_args()
    try:
        update = Update(Path(sys.argv[0]).resolve())
    except (OSError, KeyError, ValueError, zipfile.BadZipFile):
        sys.exit(DAMAGED)
    if not args.kind:
        sys.exit(person(update, args.appimage))

    def say(step):
        print(json.dumps({"step": step}), flush=True)

    try:
        place = (update_deb(update, say) if args.kind == "deb" else update_appimage(update, say, args.place) if args.kind == "appimage"
                 else update_folder(update, say, args.place, args.wait))
        text, code = "", 0
        print(json.dumps({"done": place}), flush=True)
    except Stop as e:
        text = e.text
        code = {CURRENT: 0, OPEN: 3, FOLDER: 4}.get(e.text, 1)
        print(json.dumps({"stop": e.text}), flush=True)
        print(e.detail, file=sys.stderr)
    if args.result:
        # The Windows update shows this text; its own words are few, so the translation is made here.
        talk = Talk(update)
        shown = talk.t(text) if text else talk.t("PlainSight was updated to {0}.", update.version)
        Path(args.result).write_bytes(f"[update]\r\noutcome={text}\r\nshown={shown}\r\n".encode("utf-16"))
    sys.exit(code)


if __name__ == "__main__":
    main()
