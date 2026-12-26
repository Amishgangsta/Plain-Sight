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
#include <string>
#include <vector>
#include <algorithm>
struct item { std::string name; int qty; };
int index_of(const std::vector<item> & v, const std::string & want) {   // early return inside loop
    for (size_t i = 0; i < v.size(); ++i) {
        if (v[i].name == want) return (int) i;
    }
    return -1;
}
int index_while(const char ** names, int n, const char * want) {      // while loop
    int i = 0;
    while (i < n) {
        if (std::strcmp(names[i], want) == 0) return i;
        i++;
    }
    return -1;
}
int index_last_early(const std::vector<int> & v, int x) {             // searches from the end: LAST match
    for (int i = (int) v.size() - 1; i >= 0; --i) if (v[i] == x) return i;
    return -1;
}
int at_least_one(int t) { return std::max(1, t); }                      // library clamp
int at_least_one_ternary(int t) { return t < 1 ? 1 : t; }
int at_most_ten(int t) { if (t > 10) t = 10; return t; }               // max, not min
int clamp_wrong_dir(int t) { if (t > 1) t = 1; return t; }             // looks like min-1 but is max-1
struct stopper { bool (*ask)(void *); void * user; bool done; };
bool must_stop(stopper * s) {
    if (s == nullptr || s->ask == nullptr) return false;
    if (s->done) return true;
    if (s->ask(s->user)) { s->done = true; return true; }
    return false;
}
bool must_stop_wrong_flag(stopper * s) {                               // sets the flag to false
    if (!s || !s->ask) return false;
    if (s->done) return true;
    if (s->ask(s->user)) { s->done = false; return true; }
    return false;
}
bool must_stop_no_early(stopper * s) {                                 // never reads the flag
    if (!s || !s->ask) return false;
    if (s->ask(s->user)) { s->done = true; return true; }
    return false;
}
int bucket(int age) {
    if (age < 13) return 0;
    else if (age < 20) return 1;
    else if (age < 65) return 2;
    return 3;
}
