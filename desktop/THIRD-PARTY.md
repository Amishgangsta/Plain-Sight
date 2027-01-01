<!--
============================================================
ORIGINAL SOFTWARE

Creator: Randy Vickers
Software Architect: Randy Vickers
Copyright (c) 2026 Randy Vickers

License: MIT (see the LICENSE file)
PlainSight is distributed under the MIT License, permitting use,
modification, redistribution, and commercial application, subject to
preservation of the original copyright and license notices.
============================================================
-->
# What PlainSight's desktop app includes from others

PlainSight itself is under the MIT License: `plainsight.txt`. These parts keep their own licences; the texts are in this folder.

| Part | Used for | Licence |
|---|---|---|
| Electron 45.8.3 (Chromium, Node.js) | The window, and running the JavaScript reader | MIT and others: `LICENSE.electron.txt`, `LICENSES.chromium.html` beside the program |
| Python 3.12 (python-build-standalone) | Running the readers | PSF: `python.txt` |
| libclang 18.1.1 | Parsing C++ | Apache 2.0 with LLVM exceptions: `libclang.txt` |
| libc++ and Clang headers (LLVM 18, from Zig 0.13.0) | Recognizing the C++ standard library | Apache 2.0 with LLVM exceptions: `libcxx.txt`; collected by Zig (MIT): `zig.txt` |
| mingw-w64 headers (Windows package) | Recognizing C and Windows functions | `mingw-w64.txt` |
| macOS C headers (Mac packages) | Recognizing C and macOS functions | Apple Public Source Licence 2.0 and others: the notice at the top of each file |
| musl and Linux headers (Linux package) | Recognizing C and Linux functions where g++ is not installed | musl MIT: `musl.txt`; Linux: GPL-2.0 WITH Linux-syscall-note, stated in each file |
| tree-sitter and one parser for each of the other languages | Parsing them | MIT; WebAssembly text: Apache 2.0 with LLVM exceptions. Each author and licence: `parsers.txt` |
| Acorn | Parsing JavaScript | MIT: `acorn.txt` |

The headers are only read, to recognize names in the code being explained. Nothing is compiled or run.
