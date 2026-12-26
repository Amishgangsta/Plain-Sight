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
"""Everything that differs between Linux, Windows and macOS, in one place."""
import os, re, shlex, shutil, subprocess, sys
from pathlib import Path

base = Path(__file__).resolve().parent
WINDOWS = sys.platform == "win32"
MAC = sys.platform == "darwin"
HEADERS = base / "headers"
MEMORY = 2400 * 1024**2
# Child programs on Windows would each flash a console window without this.
QUIET = {"creationflags": 0x08000000} if WINDOWS else {}

# The settings libc++ normally gets from its own build (LLVM 18).
LIBCXX = [
    "-D_LIBCPP_ABI_VERSION=1",
    "-D_LIBCPP_ABI_NAMESPACE=__1",
    "-D_LIBCPP_HAS_NO_VENDOR_AVAILABILITY_ANNOTATIONS",
    "-D_LIBCPP_PSTL_CPU_BACKEND_SERIAL",
    "-D_LIBCPP_HARDENING_MODE=_LIBCPP_HARDENING_MODE_NONE",
]


def python(script, *args):
    """A reader written in Python, run by the same Python with UTF-8 text everywhere."""
    return [sys.executable, "-X", "utf8", str(base / script), *args]


def node():
    """Node.js: the one inside the desktop app, otherwise the computer's own."""
    return os.environ.get("PLAINSIGHT_NODE") or shutil.which("node")


def javascript(script, *args):
    return [node() or "node", str(base / script), *args]


def reader_env():
    """The desktop app's own program doubles as Node.js when this is set."""
    if os.environ.get("PLAINSIGHT_NODE"):
        return dict(os.environ, ELECTRON_RUN_AS_NODE="1")
    return None


def settings_dir():
    config = os.environ.get("XDG_CONFIG_HOME")
    if config:
        return Path(config) / "plainsight"
    if WINDOWS and os.environ.get("APPDATA"):
        return Path(os.environ["APPDATA"]) / "PlainSight"
    if MAC:
        return Path.home() / "Library" / "Application Support" / "PlainSight"
    return Path.home() / ".config" / "plainsight"


def host_headers():
    """This computer's own C++ headers. Only Linux keeps them in a fixed place."""
    return sys.platform.startswith("linux") and any(Path("/usr/include/c++").glob("*/cstdio"))


def bundled_headers(machine=None):
    """Parser arguments for the C++ headers that come with the desktop app, for this platform."""
    arm = (machine or os.environ.get("PLAINSIGHT_ARCH") or "").lower() in ("arm64", "aarch64")
    if (HEADERS / "windows").is_dir():
        target, folders, extra = "x86_64-w64-windows-gnu", ["windows"], ["-D_WIN32_WINNT=0x0a00"]
    elif (HEADERS / "macos").is_dir():
        target, folders, extra = ("arm64" if arm else "x86_64") + "-apple-macos14", ["macos"], []
    elif (HEADERS / "linux").is_dir():
        target, folders, extra = "x86_64-unknown-linux-musl", ["linux-x86_64", "linux", "kernel-x86", "kernel"], ["-D_LIBCPP_HAS_MUSL_LIBC", "-D_GNU_SOURCE"]
    else:
        return []
    args = ["-target", target, "-nostdinc", "-nostdinc++", *LIBCXX, *extra]
    for folder in ("site", "libcxx", "clang", *folders):
        args += ["-isystem", str(HEADERS / folder)]
    return args


def is_bundled(name):
    """A header that came with the desktop app."""
    return name.replace("\\", "/").startswith(str(HEADERS).replace("\\", "/") + "/")


def is_system(name):
    """A header of the system or the C++ library, not of the project."""
    return name.startswith("/usr/") or is_bundled(name)


def split_command(command):
    """The words of a recorded compile command. In Windows paths a backslash is not an escape."""
    if WINDOWS or re.match(r'\s*"?(?:[A-Za-z]:[\\/]|[\w.-]+\.exe\b|(?:clang-)?cl\s)', command, re.I):
        command = re.sub(r'\\(?!")', r"\\\\", command)
    return shlex.split(command)


MSVC_STANDARD = {"c++latest": "c++2b"}


def gcc_style(tokens):
    """Microsoft-style flags (/I, /D, /U, /std:) written the way the reader expects them."""
    if not tokens or not re.search(r"(?:^|[\\/])(?:clang-)?cl(?:\.exe)?$", tokens[0], re.I):
        return tokens
    out = tokens[:1]
    for token in tokens[1:]:
        m = re.fullmatch(r"[/-](external:I|I|D|U|std:)(.*)", token)
        if not m:
            out.append(token)
            continue
        flag, value = m.groups()
        if flag == "std:":
            out.append("-std=" + MSVC_STANDARD.get(value, value))
        else:
            out.append(("-isystem" if flag == "external:I" else "-" + flag) + value)
    return out


def limit_memory(amount=MEMORY):
    """Stop a reader that uses more than this: 2.4 GB for a C++ file."""
    if WINDOWS:
        return _limit_windows(amount)
    import resource

    if not MAC:
        # A system cap that is already lower stays. Raising the cap above it is refused, and then nothing is read.
        soft, hard = resource.getrlimit(resource.RLIMIT_AS)
        cap = amount if hard == resource.RLIM_INFINITY else min(amount, hard)
        try:
            resource.setrlimit(resource.RLIMIT_AS, (cap, hard if hard != resource.RLIM_INFINITY else cap))
        except (ValueError, OSError):
            sys.exit("The memory limit could not be set, so the file was not read.")
        return
    # macOS does not enforce that limit: watch the real use instead.
    import threading, time

    def watch():
        while resource.getrusage(resource.RUSAGE_SELF).ru_maxrss < amount:
            time.sleep(0.05)
        sys.stderr.write("The parser needed too much memory. Try a smaller file.")
        sys.stderr.flush()
        os._exit(3)

    threading.Thread(target=watch, daemon=True).start()


def is_junction(path):
    """A Windows folder link. Python before 3.12 cannot tell, and Linux has none."""
    return getattr(os.path, "isjunction", lambda p: False)(path)


def own_group():
    """Desktop app: tie every reader and assistant started from here to this program. Returns what ends them."""
    if WINDOWS:
        # Windows ends everything in the job when this program is gone, however it ended.
        own_group.job = _job(0x2000)  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        if own_group.job:
            return lambda: None
        # Refused: end this program and everything below it by name instead when the window closes.
        sys.stderr.write("Windows refused the clean-up job; using taskkill.\n")
        kill = [os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "taskkill.exe"), "/PID", str(os.getpid()), "/T", "/F"]
        return lambda: subprocess.run(kill, capture_output=True, **QUIET)
    import signal

    if os.getpgrp() != os.getpid():
        os.setpgid(0, 0)

    ending = []

    def end():  # also called outside the main thread, where Python cannot change signals
        ending.append(True)
        os.killpg(0, signal.SIGTERM)

    def ended(*_):
        if not ending:  # otherwise this is our own signal coming back
            end()
            sys.exit(0)

    signal.signal(signal.SIGTERM, ended)
    return end


def _limit_windows(amount):
    if not _job(0x100, amount):  # JOB_OBJECT_LIMIT_PROCESS_MEMORY
        sys.exit("The memory limit could not be set, so the file was not read.")


def _job(flags, memory=0):
    """Put this program in a new Windows job with these limits. The job lives as long as its handle."""
    import ctypes
    from ctypes import wintypes as w

    class Basic(ctypes.Structure):
        _fields_ = [("ProcessTime", ctypes.c_int64), ("JobTime", ctypes.c_int64), ("LimitFlags", w.DWORD),
                    ("MinSet", ctypes.c_size_t), ("MaxSet", ctypes.c_size_t), ("ActiveProcesses", w.DWORD),
                    ("Affinity", ctypes.c_size_t), ("Priority", w.DWORD), ("Scheduling", w.DWORD)]

    class Extended(ctypes.Structure):
        _fields_ = [("Basic", Basic), ("Io", ctypes.c_uint64 * 6), ("ProcessMemory", ctypes.c_size_t),
                    ("JobMemory", ctypes.c_size_t), ("PeakProcess", ctypes.c_size_t), ("PeakJob", ctypes.c_size_t)]

    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateJobObjectW.restype = w.HANDLE
    k.CreateJobObjectW.argtypes = [w.LPVOID, w.LPCWSTR]
    k.SetInformationJobObject.argtypes = [w.HANDLE, ctypes.c_int, w.LPVOID, w.DWORD]
    k.AssignProcessToJobObject.argtypes = [w.HANDLE, w.HANDLE]
    k.GetCurrentProcess.restype = w.HANDLE
    info = Extended()
    info.Basic.LimitFlags = flags
    info.ProcessMemory = memory
    job = k.CreateJobObjectW(None, None)
    done = job and k.SetInformationJobObject(job, 9, ctypes.byref(info), ctypes.sizeof(info)) and k.AssignProcessToJobObject(job, k.GetCurrentProcess())
    return job if done else None


def cli_path():
    """Where Claude and Codex are looked for. An app started from the Mac's Finder gets a very short PATH."""
    path = os.environ.get("PATH", "")
    if MAC:
        more = ["/opt/homebrew/bin", "/usr/local/bin", str(Path.home() / ".local" / "bin")]
        path = os.pathsep.join([path, *(p for p in more if p not in path.split(os.pathsep))])
    return path


CLI_ENV = ("HOME", "USER", "LANG", "XDG_CONFIG_HOME", "XDG_RUNTIME_DIR", "DBUS_SESSION_BUS_ADDRESS") + (
    ("SystemRoot", "SystemDrive", "ComSpec", "PATHEXT", "TEMP", "TMP", "USERPROFILE", "HOMEDRIVE", "HOMEPATH", "USERNAME",
     "APPDATA", "LOCALAPPDATA", "ProgramData", "ProgramFiles") if WINDOWS else ("TMPDIR",) if MAC else ()
)


def cli_env():
    return {**{k: os.environ[k] for k in CLI_ENV if k in os.environ}, "PATH": cli_path()}
