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
# Safe to run again after git pull.
set -euo pipefail
here="$(cd "$(dirname "$(readlink -f "$0")")" && pwd)"
cd "$here"

missing=()
for c in python3 g++ zenity; do command -v "$c" >/dev/null || missing+=("$c"); done
command -v google-chrome >/dev/null || command -v chromium >/dev/null || command -v chromium-browser >/dev/null || missing+=("google-chrome")
python3 -c 'import venv' 2>/dev/null || missing+=("python3-venv")
if (( ${#missing[@]} )); then
  echo "Still needed (install with apt): ${missing[*]}"
fi

[[ -x .venv/bin/python ]] || python3 -m venv .venv
.venv/bin/pip install -q -r requirements.txt

apps="$HOME/.local/share/applications"
mkdir -p "$apps"
sed "s#@DIR@#$here#g" plainsight.desktop > "$apps/plainsight.desktop"
chmod 755 "$apps/plainsight.desktop" plainsight

pinned=no
for f in "$HOME"/.config/cinnamon/spices/grouped-window-list@cinnamon.org/*.json; do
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
  [[ $favs == *"'plainsight.desktop'"* ]] || gsettings set org.gnome.shell favorite-apps "${favs%]*}, 'plainsight.desktop']"
  pinned=yes
fi
# Cinnamon reads the pinned list when the taskbar loads: reload just the taskbar.
dbus-send --session --dest=org.Cinnamon --type=method_call /org/Cinnamon org.Cinnamon.ReloadXlet \
  string:'grouped-window-list@cinnamon.org' string:'APPLET' 2>/dev/null || true
[[ $pinned == yes ]] && echo "Shortcut pinned to the taskbar." || echo "No taskbar found; use the menu entry."
echo "PlainSight installed. Open it from the taskbar, or run $here/plainsight"
