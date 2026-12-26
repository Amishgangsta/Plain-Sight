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
"""The answers File Lens writes about a program or a web recording ("Explain this"). PlainSight shows them as they are."""

import functools, hashlib, json, re

ENDING = ".answers.json"
LIMIT = 50_000_000
TAGS = ("fact", "none", "unknown")
# What a program is able to do is never shown as done, and what was recorded is never shown as a mere ability.
MORE = dict(program=("says", "can"), recording=("did",))


def _texts(items):
    return isinstance(items, list) and all(isinstance(x, str) for x in items)


def _complete(r):
    return (
        r.get("kind") in ("program", "recording")
        and _texts([r.get(k) for k in ("madeBy", "title", "label", "path", "sha256", "intro")])
        and isinstance(r.get("questions"), list)
        and all(
            isinstance(q, dict)
            and isinstance(q.get("title"), str)
            and isinstance(q.get("answers"), list)
            and all(
                isinstance(a, dict)
                and a.get("tag") in TAGS + MORE[r["kind"]]
                and isinstance(a.get("text"), str)
                and _texts(a.get("proof"))
                and any(x.strip() for x in a["proof"])
                for a in q["answers"]
            )
            for q in r["questions"]
        )
    )


def read(p):
    """The answers in this file and the file's SHA-256, or None when it is some other JSON file."""
    if not p.name.lower().endswith(ENDING) or p.stat().st_size > LIMIT:
        return None
    data = p.read_bytes()
    try:
        r = json.loads(data)
    except ValueError:
        return None
    if not isinstance(r, dict) or r.get("format") != "filelens-answers":
        return None
    if r.get("version") != 1:
        raise ValueError("These answers need a newer PlainSight.")
    if not _complete(r):
        raise ValueError("The answers from File Lens are incomplete.")
    return r, hashlib.sha256(data).hexdigest()


@functools.lru_cache(maxsize=4)
def _fingerprint(p, *stamp):
    """The SHA-256 of a file. Worked out once, until the file is written to or replaced, even by one with the same size and date."""
    h = hashlib.sha256()
    with p.open("rb") as f:
        while part := f.read(1 << 20):
            h.update(part)
    return h.hexdigest()


def about(root, name, r, inventory):
    """The files these answers are about, and whether the list is cut: the recording itself, or the code File Lens recovered from
    the program. Each must carry the fingerprint in the answers. Anything else in the folder has nothing to do with them."""
    if r["kind"] == "recording":
        p = root / name[: -len(ENDING)]
        if p.is_symlink() or not p.is_file():
            return [], False
        s = p.stat()
        return ([p.name] if _fingerprint(p, s.st_size, s.st_mtime_ns, s.st_ctime_ns, s.st_ino) == r["sha256"] else []), False
    code = root / "code"
    try:
        said = re.findall(r"^SHA-256 ([0-9a-f]{64})\b", (code / "index.md").read_text(encoding="utf-8"), re.M | re.I)
    except (OSError, ValueError):
        return [], False
    if code.is_symlink() or not said or any(x.lower() != r["sha256"] for x in said):
        return [], False
    found = inventory(code)
    return ["code/" + f for f in found["files"]], found["cut"]


def code_state(root):
    """What File Lens says about the code it is still recovering: "working", "failed", "stopped" or "" (none, or ready)."""
    try:
        state = json.loads((root / ".code.json").read_text(encoding="utf-8")).get("state")
    except (OSError, ValueError, AttributeError):
        return ""
    return state if state in ("working", "failed", "stopped") else ""
