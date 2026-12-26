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
"""Language choices. They live in the user's configuration folder because the browser profile is temporary."""
import tempfile, threading
from pathlib import Path
from platforms import settings_dir

# Code -> English name, used to tell an AI provider which language to answer in.
LANGUAGES = {
    "en": "English",
    "de": "German",
    "es": "Spanish",
    "pt-BR": "Brazilian Portuguese",
    "fr": "French",
    "it": "Italian",
    "pl": "Polish",
    "zh-CN": "Simplified Chinese",
    "ja": "Japanese",
    "ru": "Russian",
}
# "auto" follows the interface language.
DEFAULTS = {"ui": "en", "report": "auto", "ai": "auto"}

PICKER = {
    "en": "Choose what to read",
    "de": "Auswählen, was gelesen werden soll",
    "es": "Elegir qué leer",
    "pt-BR": "Escolher o que ler",
    "fr": "Choisir quoi lire",
    "it": "Scegli cosa leggere",
    "pl": "Wybierz, co odczytać",
    "zh-CN": "选择要读取的内容",
    "ja": "読み取るものを選択",
    "ru": "Выберите, что прочитать",
}

_lock = threading.Lock()


def path():
    return settings_dir() / "languages.conf"


def allowed(name, value):
    return isinstance(value, str) and (value in LANGUAGES or (value == "auto" and name != "ui"))


def load():
    """The saved choices. Missing, damaged or unknown values fall back to the defaults."""
    found = dict(DEFAULTS)
    try:
        lines = path().read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError):
        return found
    for line in lines:
        name, sep, value = (part.strip() for part in line.partition("="))
        if sep and name in DEFAULTS and allowed(name, value):
            found[name] = value
    return found


def save(changes):
    """Check and store changed choices; returns all of them. The file is replaced in one step."""
    if not isinstance(changes, dict) or not changes or not all(
        name in DEFAULTS and allowed(name, value) for name, value in changes.items()
    ):
        raise ValueError("Unsupported language.")
    with _lock:
        values = {**load(), **changes}
        target = path()
        temp = None
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(
                "w", encoding="utf-8", dir=target.parent, prefix=".languages-", delete=False
            ) as out:
                temp = Path(out.name)
                out.write("# PlainSight language choices: ui, report and ai. auto follows ui.\n")
                out.writelines(f"{name}={value}\n" for name, value in values.items())
            temp.replace(target)
        except OSError:
            if temp:
                temp.unlink(missing_ok=True)
            raise ValueError("Could not save the language choice.")
    return values
