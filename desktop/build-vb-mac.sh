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
# Builds desktop/prebuilt/vb_dotnet-mac-x64.abi3.so, the Visual Basic parser for Intel Macs: its project offers
# no ready-made one. Runs on Linux, from the project's own source, with the Zig compiler prepare.py downloads.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
source_url=https://files.pythonhosted.org/packages/04/a1/95f99d291163cab128f86e6303268f50c37856bcf7dc361435f752549a48/tree_sitter_vb_dotnet-0.3.0.tar.gz
source_sum=6e7178a8cf7c34b8ba07aa3914bef5475f4eafd348cdd393ff3ebfc7cb41ae61
zig_sum=d45312e61ebcc48032b77bc4cf7fd6915c11fa16e4aad116b66c9468211230ea
python_sum=c6383b7e07bfda82bde259e716b1a66b57e794601bc883c4a60a14d5685fa995
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
curl -fsSL -o "$work/vb.tar.gz" "$source_url"
zig=$here/cache/zig-linux-x86_64-0.13.0.tar.xz
python=$here/cache/cpython-3.12.16%2B20261215-x86_64-apple-darwin-install_only_stripped.tar.gz
printf '%s  %s\n' "$source_sum" "$work/vb.tar.gz" "$zig_sum" "$zig" "$python_sum" "$python" | sha256sum -c --quiet
mkdir "$work/zig"
tar xJf "$zig" -C "$work/zig" --strip-components=1
tar xzf "$python" -C "$work" python/include
tar xzf "$work/vb.tar.gz" -C "$work" --strip-components=1
mkdir -p "$here/prebuilt"
cd "$work"
ZIG_GLOBAL_CACHE_DIR=$work/cache ZIG_LOCAL_CACHE_DIR=$work/cache zig/zig cc -target x86_64-macos.10.13 -O2 -s -std=c11 \
  -fvisibility=hidden -shared -fPIC -Wl,-undefined,dynamic_lookup -DPY_SSIZE_T_CLEAN -DTREE_SITTER_HIDE_SYMBOLS \
  -DPy_LIMITED_API=0x030A0000 -Isrc -Ipython/include/python3.12 bindings/python/tree_sitter_vb_dotnet/binding.c src/parser.c \
  -o vb.so
mv vb.so "$here/prebuilt/vb_dotnet-mac-x64.abi3.so"
sha256sum "$here/prebuilt/vb_dotnet-mac-x64.abi3.so"
