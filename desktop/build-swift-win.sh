#!/usr/bin/env bash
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
# Builds desktop/prebuilt/swift-win-x64.pyd, the Swift parser for Windows. The ready-made one misreads "try!" and
# everything that starts with "#" (#available, #expect), because of two mistakes in its source that only show on Windows:
# a 64-bit number written as a "long", which has 32 bits there, and working memory asked for with a size of zero.
# Runs on Linux, from the project's own source with those two corrected, with the Zig compiler prepare.py downloads.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
source_url=https://files.pythonhosted.org/packages/c1/83/d1bc738d6f253f415ee54a8afb99640f47028871436f53f2af637c392c4f/tree_sitter_language_pack-0.13.0.tar.gz
source_sum=032034c5e27b1f6e00730b9e7c2dbc8203b4700d0c681fd019d6defcf61183ec
zig_sum=d45312e61ebcc48032b77bc4cf7fd6915c11fa16e4aad116b66c9468211230ea
python_sum=51ce1061f62891598a63d3adefd55d4e6381ac82f2d2dbc7fe352511789831da
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
curl -fsSL -o "$work/pack.tar.gz" "$source_url"
zig=$here/cache/zig-linux-x86_64-0.13.0.tar.xz
python=$here/cache/cpython-3.12.16%2B20261215-x86_64-pc-windows-msvc-install_only_stripped.tar.gz
printf '%s  %s\n' "$source_sum" "$work/pack.tar.gz" "$zig_sum" "$zig" "$python_sum" "$python" | sha256sum -c --quiet
mkdir "$work/zig"
tar xJf "$zig" -C "$work/zig" --strip-components=1
tar xzf "$python" -C "$work" python/include python/libs
tar xzf "$work/pack.tar.gz" -C "$work" --strip-components=1 tree_sitter_language_pack-0.13.0/parsers/swift tree_sitter_language_pack-0.13.0/sources
cd "$work"
scanner=parsers/swift/src/scanner.c
sed -i -e 's/^    1UL << FAKE_TRY_BANG,/    1ULL << FAKE_TRY_BANG,/' -e 's/return calloc(0, sizeof(struct ScannerState));/return calloc(1, sizeof(struct ScannerState));/' "$scanner"
grep -q '^    1ULL << FAKE_TRY_BANG,' "$scanner"
grep -q 'return calloc(1, sizeof(struct ScannerState));' "$scanner"
mkdir -p "$here/prebuilt"
ZIG_GLOBAL_CACHE_DIR=$work/cache ZIG_LOCAL_CACHE_DIR=$work/cache zig/zig cc -target x86_64-windows-gnu -O2 -s -std=c11 -shared \
  -DPY_SSIZE_T_CLEAN -DTREE_SITTER_HIDE_SYMBOLS -DTS_LANGUAGE_NAME=swift -DPy_LIMITED_API=0x030A0000 \
  -Iparsers/swift/src -Ipython/include sources/language_extension.c parsers/swift/src/parser.c "$scanner" python/libs/python3.lib \
  -o swift.pyd
# The time of building is taken out, so the same source always gives the same file.
python3 -c 'import struct
d = bytearray(open("swift.pyd", "rb").read()); at = struct.unpack_from("<I", d, 60)[0]
d[at + 8 : at + 12] = bytes(4)
open("swift.pyd", "wb").write(d)'
mv swift.pyd "$here/prebuilt/swift-win-x64.pyd"
sha256sum "$here/prebuilt/swift-win-x64.pyd"
