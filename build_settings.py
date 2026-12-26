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
"""Read an allowlisted subset of compilation databases. Never run project commands."""

import json
import os
import re
from pathlib import Path

from platforms import gcc_style, split_command


def flags(tokens, directory, root):
    result = []
    tokens = iter(gcc_style(tokens)[1:])
    for token in tokens:
        if token in {
            "-Xclang",
            "-Xpreprocessor",
            "-Xlinker",
            "-include",
            "-imacros",
            "-o",
            "-MF",
            "-MT",
            "-MQ",
        }:
            next(tokens, None)
            continue
        if re.fullmatch(r"-std=(gnu|c)\+\+(98|03|11|14|17|20|23|2a|2b)", token):
            result.append(token)
            continue
        for flag in ("-isystem", "-iquote", "-I", "-D", "-U"):
            if not token.startswith(flag):
                continue
            arg = token[len(flag) :] or next(tokens, "")
            if flag in ("-D", "-U"):
                if re.fullmatch(r"[a-zA-Z_]\w*(?:=[-+\w.]+)?", arg) and not (
                    flag == "-U" and "=" in arg
                ):
                    result.append(flag + arg)
            elif arg and not arg.startswith(("-", "@", "=")):
                folder = (directory / arg).resolve()
                if folder.is_relative_to(root) and folder.is_dir():
                    result.extend([flag, str(folder)])
            break
    return result


def build_settings(path, root):
    if path.parent == root and root.name in {"src", "source", "tools", "lib", "app"}:
        root = root.parent
    choices = [
        root,
        root / "build",
        root / "out",
        root / "cmake-build-debug",
        root / "cmake-build-release",
    ]
    watched = [p / "compile_commands.json" for p in choices]
    matches = []
    warnings = []
    for db in watched:
        if not db.is_file() or not db.resolve().is_relative_to(root):
            continue
        try:
            if db.stat().st_size > 32 * 1024**2:
                raise ValueError("oversize")
            records = json.loads(db.read_text(encoding="utf-8"))
            if not isinstance(records, list):
                raise ValueError("expected array")
            for entry in records:
                if not isinstance(entry, dict):
                    continue
                source = entry.get("file")
                if not isinstance(source, str) or os.path.normcase(Path(source).name) != os.path.normcase(path.name):
                    continue
                cwd = (db.parent / entry.get("directory", ".")).resolve()
                if (cwd / source).resolve() != path:
                    continue
                tokens = entry.get("arguments")
                if tokens is None:
                    tokens = split_command(entry.get("command", ""))
                if not isinstance(tokens, list) or not all(
                    isinstance(x, str) for x in tokens
                ):
                    raise ValueError("invalid arguments")
                matches.append((db, flags(tokens, cwd, root)))
        except (ValueError, TypeError, OSError, RuntimeError):
            warnings.append("Could not read " + str(db.relative_to(root)))
    selected = []
    if matches and all(args == matches[0][1] for _, args in matches):
        selected = matches[0][1]
    elif matches:
        warnings.append("Conflicting build profiles. Using parser defaults.")
    info = dict(
        source=str(matches[0][0].relative_to(root)) if selected else None,
        standard=next(
            (arg[5:] for arg in reversed(selected) if arg.startswith("-std=")), "c++20"
        ),
        macros=[
            arg[2:].split("=")[0] for arg in selected if arg.startswith(("-D", "-U"))
        ],
        warnings=warnings,
    )
    return selected, info, list(map(str, watched))
