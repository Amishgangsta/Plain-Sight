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
// Held-out test set, written BEFORE changing any PlainSight code.
// Each EXPECT line is the truth a plain summary must convey. TRAP functions must get no
// count/total/max/find/clamp/ladder claim (a plain step list or Unknown is fine).
#include <algorithm>
#include <cstddef>
#include <map>
#include <string>
#include <vector>

struct order { std::string id; double amount; bool paid; int items; };

// EXPECT: counts the paid orders
int paid_count(const std::vector<order> & os) {
    int c = 0;
    for (size_t i = 0; i < os.size(); i++) { if (os[i].paid) c++; }
    return c;
}
// EXPECT: counts values equal to x
long how_many(const std::vector<int> & v, int x) { return std::count(v.begin(), v.end(), x); }
// EXPECT: counts values above the limit (while loop)
int above(const int * a, int n, int limit) {
    int i = 0, k = 0;
    while (i < n) { if (a[i] > limit) k += 1; ++i; }
    return k;
}
// EXPECT: adds up all order amounts
double revenue(const std::vector<order> & os) {
    double sum = 0.0;
    for (const order & o : os) sum = sum + o.amount;
    return sum;
}
// EXPECT: adds up the items of the paid orders only
int paid_items(const std::vector<order> & os) {
    int t = 0;
    for (const auto & o : os) if (o.paid) t += o.items;
    return t;
}
// EXPECT: smallest value (starts from the first element; empty input not handled)
int smallest(const std::vector<int> & v) {
    int m = v[0];
    for (int x : v) if (x < m) m = x;
    return m;
}
// EXPECT: largest amount, using the library
double biggest(const std::vector<double> & v) { return *std::max_element(v.begin(), v.end()); }
// EXPECT: true if any order is unpaid
bool any_unpaid(const std::vector<order> & os) {
    for (const auto & o : os) if (!o.paid) return true;
    return false;
}
// EXPECT: true only if every order is paid
bool all_paid(const std::vector<order> & os) {
    for (const auto & o : os) { if (!o.paid) { return false; } }
    return true;
}
// EXPECT: true if the name is in the list (library)
bool has_name(const std::vector<std::string> & names, const std::string & n) {
    return std::find(names.begin(), names.end(), n) != names.end();
}
// EXPECT: finds the first order with this id; returns a pointer or nullptr when absent
const order * order_by_id(const std::vector<order> & os, const std::string & id) {
    for (const auto & o : os) { if (o.id == id) { return &o; } }
    return nullptr;
}
// EXPECT: looks up a price by name; returns -1 when the name is missing
double price_of(const std::map<std::string, double> & prices, const std::string & name) {
    auto it = prices.find(name);
    if (it != prices.end()) return it->second;
    return -1.0;
}
// EXPECT: keeps the volume between 0 and 11
int volume(int v) {
    if (v < 0) v = 0;
    if (v > 11) v = 11;
    return v;
}
// EXPECT: keeps the percentage between 0 and 100 (library)
double pct(double p) { return std::clamp(p, 0.0, 100.0); }
// EXPECT: keeps the speed between 0 and 120 (nested min/max)
int speed(int s) { return std::max(0, std::min(s, 120)); }
// EXPECT: 'F' below 60, 'D' 60-69, 'C' 70-79, 'B' 80-89, 'A' 90 and up
char letter(int score) {
    if (score >= 90) return 'A';
    if (score >= 80) return 'B';
    if (score >= 70) return 'C';
    if (score >= 60) return 'D';
    return 'F';
}
// EXPECT: shipping 0 for 50 and over, 5 for 20 up to 50, 10 below 20
double shipping(double total) {
    if (total < 20.0) return 10.0;
    else if (total < 50.0) return 5.0;
    else return 0.0;
}

// ---- TRAPS: no building-block claim allowed ----
// TRAP: multiplies, not a total
int product(const std::vector<int> & v) { int p = 1; for (int x : v) p = p * x; return p; }
// TRAP: counter is reset inside the loop, so it is not a count
int not_count(const std::vector<order> & os) { int c = 0; for (const auto & o : os) { c = 0; if (o.paid) c++; } return c; }
// TRAP: keeps the LAST paid order's amount, not the largest
double last_paid(const std::vector<order> & os) { double m = 0; for (const auto & o : os) if (o.paid) m = o.amount; return m; }
// TRAP: returns true when the FIRST order is paid (returns inside the loop either way)
bool first_paid(const std::vector<order> & os) { for (const auto & o : os) { if (o.paid) return true; return false; } return false; }
// TRAP: limits are swapped, so the result is always 11 (not a 0..11 clamp)
int bad_clamp(int v) { if (v > 0) v = 0; if (v < 11) v = 11; return v; }
// TRAP: ladder whose later branches are unreachable
int bad_ladder(int x) { if (x >= 10) return 1; if (x >= 20) return 2; return 0; }
// TRAP: returns the index after the match
int off_by_one(const std::vector<int> & v, int x) { for (size_t i = 0; i < v.size(); ++i) if (v[i] == x) return (int) i + 1; return -1; }
// TRAP: map lookup that inserts a missing key (operator[]), not a pure lookup
double sneaky_lookup(std::map<std::string, double> & m, const std::string & k) { return m[k]; }
