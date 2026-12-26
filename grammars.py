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
"""Finds the bundled parser of a language. Nothing is ever downloaded: a missing parser is an error."""
import importlib.machinery, importlib.util, sys
from pathlib import Path


class Missing(Exception):
    """This installation has no parser for the language."""


def _folder(package):
    spec = importlib.util.find_spec(package)
    return Path(spec.submodule_search_locations[0]) if spec and spec.submodule_search_locations else None


def path(name):
    """The parser's file: from the desktop app, otherwise from the packages in requirements.txt."""
    for package, stem in (("plainsight_grammars", name), ("tree_sitter_language_pack", "bindings/" + name), ("tree_sitter_" + name, "_binding")):
        folder = _folder(package)
        for end in (".abi3.so", ".pyd"):
            if folder and (folder / (stem + end)).is_file():
                return folder / (stem + end)
    return None


# Each loaded parser module is kept here, by parser name: three of them share the module name "_binding".
_loaded = {}


def load(name):
    from tree_sitter import Language

    file = path(name)
    if not file:
        raise Missing(name)
    if name in _loaded:
        return Language(_loaded[name].language())
    # The module's name must match the start function inside the file, not its place on disk.
    module_name = "_binding" if name in ("c_sharp", "yaml", "vb_dotnet") else name
    # Python lists the parser under that name, which may be its own module's (html, xml): move that one out of the way first.
    original = sys.modules.pop(module_name, None)
    try:
        loader = importlib.machinery.ExtensionFileLoader(module_name, str(file))
        module = importlib.util.module_from_spec(importlib.util.spec_from_file_location(module_name, str(file), loader=loader))
        loader.exec_module(module)
        _loaded[name] = module
    finally:
        if original is None:
            sys.modules.pop(module_name, None)
        else:
            sys.modules[module_name] = original
    return Language(module.language())
