#!/bin/sh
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
# Updates PlainSight to @VERSION@: the installed Debian package or a PlainSight AppImage.
# Double-click it (allow it to run first), or type: sh PlainSight-@VERSION@-Update-Linux.run
# The rest of this file is an archive that Python reads: the update program and the changed parts.
for python in /opt/PlainSight/resources/python/bin/python3 python3; do
  if "$python" -I -c 'import lzma, sys, zipfile; sys.exit(sys.version_info < (3, 8))' 2>/dev/null; then
    exec "$python" -I -B "$0" "$@"
  fi
done
text="This update needs PlainSight's Debian package or Python 3 on this computer. Get the full version instead: https://github.com/Amishgangsta/Plain-Sight/releases/latest"
echo "$text" >&2
if command -v zenity >/dev/null; then zenity --error --no-markup --title=PlainSight --text="$text"
elif command -v kdialog >/dev/null; then kdialog --title PlainSight --error "$text"; fi
exit 1
