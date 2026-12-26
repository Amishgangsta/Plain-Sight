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
#include <cstring>
#include <cstdint>
int grade(int score) {            // original
    switch (score / 10) { case 10: case 9: return 4; case 8: return 3; case 7: return 2; default: return 0; }
}
int grade_div4(int score) {       // signed /4
    switch (score / 4) { case 0: return 1; case 2: return 2; default: return 0; }
}
int grade_unsigned(unsigned score) {
    switch (score / 10) { case 9: return 4; case 7: return 2; default: return 0; }
}
int grade_octal(int score) {
    switch (score / 10) { case 010: return 4; default: return 0; }
}
int grade_fall(int score) {
    int g = 0;
    switch (score / 10) { case 9: g += 2; case 8: g += 1; break; default: g = 0; }
    return g;
}
int min_frames(int t) {           // correct clamp
    int frames = t;
    if (frames < 1) frames = 1;
    return frames;
}
int min_wrong(int t) {            // clamps a different variable
    int frames = t; int frame = t;
    if (frames < 1) frame = 1;
    return frames;
}
struct kv { const char * k; };
int find_key(kv * a, int n, const char * key) {   // correct first match
    int found = -1;
    for (int i = 0; i < n; ++i) { if (strcmp(key, a[i].k) == 0) { found = i; break; } }
    return found;
}
int find_last(kv * a, int n, const char * key) {  // no break: last match
    int found = -1;
    for (int i = 0; i < n; ++i) { if (strcmp(key, a[i].k) == 0) { found = i; } }
    return found;
}
int find_reversed(kv * a, int n, const char * key) { // != : first NON-match
    int found = -1;
    for (int i = 0; i < n; ++i) { if (strcmp(key, a[i].k) != 0) { found = i; break; } }
    return found;
}
int find_zero_fail(kv * a, int n, const char * key) { // failure value 0 collides with index 0
    int found = 0;
    for (int i = 0; i < n; ++i) { if (strcmp(key, a[i].k) == 0) { found = i; break; } }
    return found;
}
struct cancel { bool (*cb)(void *); void * ud; bool triggered; };
bool should_cancel(cancel * cc) {
    if (!cc || !cc->cb) return false;
    if (cc->triggered) return true;
    if (cc->cb(cc->ud)) { cc->triggered = true; return true; }
    return false;
}
bool should_cancel_forget(cancel * cc) {
    if (!cc || !cc->cb) return false;
    if (cc->triggered) return true;
    if (cc->cb(cc->ud)) { return true; }
    return false;
}
