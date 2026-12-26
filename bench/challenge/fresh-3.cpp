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
#include <string>
#include <vector>
#include <map>
#include <algorithm>
struct user { std::string email; bool active; int age; };
const user * find_by_email(const std::vector<user> & us, const std::string & e) {   // pointer result, nullptr fallback
    for (const auto & u : us) if (u.email == e) return &u;
    return nullptr;
}
bool contains(const std::vector<int> & v, int x) {                                 // bool search
    return std::find(v.begin(), v.end(), x) != v.end();
}
int count_active(const std::vector<user> & us) {                                   // counting loop
    int n = 0;
    for (const auto & u : us) if (u.active) ++n;
    return n;
}
int total_age(const std::vector<user> & us) {                                      // sum
    int s = 0;
    for (const auto & u : us) s += u.age;
    return s;
}
int oldest(const std::vector<user> & us) {                                         // running max
    int best = 0;
    for (const auto & u : us) if (u.age > best) best = u.age;
    return best;
}
int clamp_0_100(int p) { return std::min(100, std::max(0, p)); }                  // two-sided clamp
int clamp_std(int p) { return std::clamp(p, 0, 100); }
int not_a_clamp(int p) { return std::max(p, p * 2); }                               // trap: not a limit
int price_band(double price) {                                                      // ladder with > and gaps
    if (price > 100.0) return 3;
    if (price > 50.0) return 2;
    if (price >= 10.0) return 1;
    return 0;
}
int ladder_trap(int a) {                                                            // trap: order makes 2nd branch unreachable
    if (a < 50) return 1;
    if (a < 20) return 2;
    return 3;
}
int find_ci(const std::vector<std::string> & v, const std::string & w) {           // trap: returns 0 on miss
    for (size_t i = 0; i < v.size(); ++i) if (v[i] == w) return (int) i;
    return 0;
}
int find_second(const std::vector<int> & v, int x) {                               // trap: returns index AFTER match
    for (size_t i = 0; i < v.size(); ++i) if (v[i] == x) return (int) i + 1;
    return -1;
}
std::string greet(const std::map<std::string, std::string> & names, const std::string & id) {
    auto it = names.find(id);
    if (it == names.end()) return "Hello, stranger";
    return "Hello, " + it->second;
}
