// # ============================================================
// # ORIGINAL SOFTWARE
// #
// # Creator: Randy Vickers
// # Software Architect: Randy Vickers
// # Copyright (c) 2026 Randy Vickers
// #
// # License: MIT (see the LICENSE file)
// # PlainSight is distributed under the MIT License, permitting use,
// # modification, redistribution, and commercial application, subject to
// # preservation of the original copyright and license notices.
// # ============================================================
// A function PlainSight cannot explain on its own, for the "ask an assistant" link.
int mix(int a, int b) {
    int t = a * 31;
    t ^= b;
    return t >> 3;
}
