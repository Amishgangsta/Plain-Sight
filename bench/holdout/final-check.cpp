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
// Final check for the wrap-up: written after the building blocks were finished and run once, unchanged.
// EXPECT lines give the truth; TRAP functions must get no building-block claim.
#include <algorithm>
#include <map>
#include <string>
#include <vector>
struct book { std::string title; int pages; bool loaned; double price; };
struct shelf { std::vector<book> books; int capacity; };
// EXPECT: counts books with more than 300 pages
int long_books(const shelf & s) { int n = 0; for (const book & b : s.books) { if (b.pages > 300) { ++n; } } return n; }
// EXPECT: adds up the price of every book
double shelf_value(const std::vector<book> & books) { double v = 0; for (size_t k = 0; k < books.size(); k++) v += books[k].price; return v; }
// EXPECT: true if any book is loaned
bool any_loaned(const std::vector<book> & books) { for (auto & b : books) { if (b.loaned) { return true; } } return false; }
// EXPECT: thickest book's page count, 0 for none
int thickest(const std::vector<book> & books) { int most = 0; for (const auto & b : books) most = std::max(most, b.pages); return most; }
// EXPECT: index of the book with this title, -1 if absent
int position(const std::vector<book> & books, const std::string & t) { for (int i = 0; i < (int) books.size(); ++i) { if (books[i].title == t) return i; } return -1; }
// EXPECT: temperature kept between -40 and 50
double sensor(double c) { if (c < -40.0) return -40.0; if (c > 50.0) return 50.0; return c; }
// EXPECT: 0 under 18, 1 for 18-64, 2 for 65 and over
int fare_class(int age) { if (age < 18) return 0; if (age < 65) return 1; return 2; }
// EXPECT: count of even numbers
int evens(const std::vector<int> & v) { int c = 0; for (int x : v) if (x % 2 == 0) c++; return c; }
// EXPECT: lowest price, starting from the first book
double cheapest(const std::vector<book> & books) { double low = books[0].price; for (const auto & b : books) if (b.price < low) low = b.price; return low; }
// EXPECT: nickname lookup with "unknown" fallback
std::string nick(const std::map<std::string, std::string> & m, const std::string & who) { auto f = m.find(who); if (f == m.end()) return "unknown"; return f->second; }
// TRAP: adds the index, not the item
int sum_indexes(const std::vector<int> & v) { int s = 0; for (size_t i = 0; i < v.size(); ++i) s += (int) i; return s; }
// TRAP: two conditions joined with "and"
int count_both(const std::vector<book> & books) { int n = 0; for (const auto & b : books) if (b.loaned && b.pages > 100) n++; return n; }
// CHECK: named like a minimum but compares with ">", so the true summary is "largest"
int not_min(const std::vector<int> & v) { int m = v[0]; for (int x : v) if (x > m) m = x; return m; }
// TRAP: stops after the first item whatever it is
bool only_first(const std::vector<book> & books) { for (const auto & b : books) { if (b.loaned) return true; else return false; } return false; }
// TRAP: clamp limits reversed (always 50)
double bad_sensor(double c) { if (c < 50.0) c = 50.0; if (c > -40.0) c = -40.0; return c; }
