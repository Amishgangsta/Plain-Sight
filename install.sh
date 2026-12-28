#!/bin/bash
# # ============================================================
# # ORIGINAL SOFTWARE
# #
# # Creator: Randy Vickers
# # Software Architect: Randy Vickers
# # Copyright (c) 2026 Randy Vickers
# #
# # License: MIT (see the LICENSE file)
# # PlainSight is distributed under the MIT License, permitting use,
# # modification, redistribution, and commercial application, subject to
# # preservation of the original copyright and license notices.
# # ============================================================
# PlainSight installer: sets up its Python environment, adds a menu entry and pins
# the shortcut to the taskbar (Randy: shortcuts go on the taskbar, not the desktop).
# Safe to run again after git pull. With --no-menu it sets up the Python environment and nothing else.
# Started with sh, it goes on with bash, which it is written for.
[ -n "${BASH_VERSION:-}" ] || exec bash "$0" "$@"
set -euo pipefail
menu=yes
for option in "$@"; do
  case "${option,,}" in
    --no-menu|--nomenu|-no-menu|no-menu|nomenu) menu=no ;;
    *) echo "PlainSight's installer does not know \"$option\". Use ./install.sh, or ./install.sh --no-menu to add no menu entry." >&2; exit 2 ;;
  esac
done
# A line break in the folder name cannot be written into a menu entry. The shell drops one at the end of an answer, so
# the address is taken with a mark behind it.
here="$(readlink -f "$0" && echo .)"
here="${here%$'\n'.}"
here="${here%/*}"
here="${here:-/}"
if [[ $here == *$'\n'* ]]; then
  echo "PlainSight cannot be installed from a folder with a line break in its name. Rename the folder and try again." >&2
  exit 1
fi
cd "$here"

missing=()
for c in python3 g++ zenity; do command -v "$c" >/dev/null || missing+=("$c"); done
python3 -c 'import venv, ensurepip' 2>/dev/null || missing+=("python3-venv")
if (( ${#missing[@]} )); then
  echo "Still needed (install with apt): ${missing[*]}"
fi
# The same places where PlainSight looks for them.
if [[ -z ${CHROME_BIN:-} ]] && ! command -v google-chrome >/dev/null && ! command -v chromium >/dev/null; then
  echo "Still needed: Google Chrome or Chromium. Install one of them from its website or your software manager."
fi
node="$("${PLAINSIGHT_NODE:-node}" -p 'process.versions.node.split(".")[0]' 2>/dev/null)" || node=0
if ! [[ $node =~ ^[0-9]+$ ]] || (( node < 16 )); then
  echo "Only for reading JavaScript: Node.js 16 or newer is still needed."
fi

# An environment without pip is left behind when python3-venv was missing the first time, so it is made again.
if ! .venv/bin/python -m pip --version >/dev/null 2>&1; then
  if [[ -L .venv || -L .venv/bin ]]; then
    echo "The Python environment in .venv is a link to another place, and its pip does not work. Repair it or remove the link, then try again." >&2
    exit 1
  fi
  # Links to a Python that was removed since would stay as they are, so they go first.
  [[ ! -d .venv/bin ]] || find .venv/bin -maxdepth 1 -name 'python*' -xtype l -delete
  if [[ $here != *:* ]]; then
    python3 -m venv .venv
  else
    # Python refuses to make one in a folder with a colon in its name, so it gets there through a link without one.
    link="$(mktemp -d /tmp/plainsight.XXXXXX)"
    ln -s "$here" "$link/here"
    made=0
    python3 -m venv --without-pip "$link/here/.venv" || made=$?
    rm -r "$link"
    (( made == 0 )) || exit "$made"
    # The activate scripts cannot work with a colon and would name the link. PlainSight does not use them.
    rm -f .venv/bin/activate .venv/bin/activate.csh .venv/bin/activate.fish .venv/bin/Activate.ps1
    .venv/bin/python -Im ensurepip --upgrade --default-pip >/dev/null
  fi
fi
.venv/bin/python -m pip install -q -r requirements.txt
# Written so that it can be copied into a terminal, spaces and all.
run="$(printf '%q' "$here/plainsight")"
if [[ $menu == no ]]; then
  chmod 755 plainsight
  echo "PlainSight is ready. The menu was left as it is. Run $run"
  exit 0
fi

# People can keep their data and settings elsewhere; only a full address counts.
data="${XDG_DATA_HOME:-}"
[[ $data == /* ]] || data="$HOME/.local/share"
config="${XDG_CONFIG_HOME:-}"
[[ $config == /* ]] || config="$HOME/.config"
apps="$data/applications"
mkdir -p "$apps"
# Any folder name must come out right in the menu entry, so its special characters are written as the entry needs them.
python3 - "$here" "$apps/plainsight.desktop" <<'PY'
import re, sys
here, entry = sys.argv[1:]
text = lambda value: value.replace("\\", "\\\\").replace("\t", "\\t").replace("\r", "\\r")
program = text(re.sub(r'(["`$\\])', r"\\\1", here)).replace("%", "%%")
# Some desktops look for the program before they turn %% back into %, so there nice starts it, at the usual priority.
start = 'Exec=nice -n 0 "' if "%" in here else 'Exec="'
with open("plainsight.desktop", encoding="utf-8") as source:
    filled = re.sub('Exec="@DIR@|@DIR@', lambda found: text(here) if found[0] == "@DIR@" else start + program, source.read())
with open(entry, "w", encoding="utf-8") as target:
    target.write(filled)
PY
chmod 755 "$apps/plainsight.desktop" plainsight

pinned=no
for f in "$config"/cinnamon/spices/grouped-window-list@cinnamon.org/*.json; do
  [[ -f "$f" ]] || continue
  python3 - "$f" <<'PY' && pinned=yes
import json, sys
p = sys.argv[1]
d = json.load(open(p))
apps = d.setdefault("pinned-apps", {}).setdefault("value", [])
if "plainsight.desktop" not in apps:
    apps.append("plainsight.desktop")
    json.dump(d, open(p, "w"), indent=4)
PY
done
if [[ $pinned == no ]] && gsettings get org.gnome.shell favorite-apps >/dev/null 2>&1; then
  favs=$(gsettings get org.gnome.shell favorite-apps)
  # An empty list has nothing to put a comma behind.
  [[ $favs == *"[]" ]] && more="['plainsight.desktop']" || more="${favs%]*}, 'plainsight.desktop']"
  if [[ $favs == *"'plainsight.desktop'"* ]] || gsettings set org.gnome.shell favorite-apps "$more"; then pinned=yes; fi
fi
# Cinnamon reads the pinned list when the taskbar loads: reload just the taskbar.
dbus-send --session --dest=org.Cinnamon --type=method_call /org/Cinnamon org.Cinnamon.ReloadXlet \
  string:'grouped-window-list@cinnamon.org' string:'APPLET' 2>/dev/null || true
if [[ $pinned == yes ]]; then
  echo "Shortcut pinned to the taskbar."
  echo "PlainSight installed. Open it from the taskbar or the menu, or run $run"
else
  echo "PlainSight installed. Open it from the menu, or run $run"
fi
