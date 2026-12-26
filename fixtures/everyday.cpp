// ============================================================
// ORIGINAL SOFTWARE
//
// Creator: Randy Vickers
// Software Architect: Randy Vickers
// Copyright (c) 2026 Randy Vickers
//
// License: MIT (see the LICENSE file)
// PlainSight is distributed under the MIT License, permitting use,
// modification, redistribution, and commercial application, subject to
// preservation of the original copyright and license notices.
// ============================================================
#include <vector>
#include <string>
#include <map>
#include <stdexcept>
#include <algorithm>
#include <memory>
#include <iostream>

class Account {
public:
    explicit Account(std::string owner) : owner_(std::move(owner)) {}
    void deposit(double amount) {
        if (amount <= 0) throw std::invalid_argument("amount must be positive");
        balance_ += amount;
        history_.push_back(amount);
    }
    bool withdraw(double amount) {
        if (amount > balance_) return false;
        balance_ -= amount;
        history_.push_back(-amount);
        return true;
    }
    double balance() const { return balance_; }
private:
    std::string owner_;
    double balance_ = 0;
    std::vector<double> history_;
};

int grade(int score) {
    switch (score / 10) {
        case 10: case 9: return 4;
        case 8: return 3;
        case 7: return 2;
        default: return 0;
    }
}

int main() {
    std::map<std::string, std::unique_ptr<Account>> bank;
    bank["randy"] = std::make_unique<Account>("Randy");
    try {
        bank["randy"]->deposit(100);
        bank["randy"]->deposit(-5);
    } catch (const std::exception& e) {
        std::cout << "Error: " << e.what() << "\n";
    }
    std::vector<int> scores{95, 82, 40};
    for (int s : scores) std::cout << grade(s) << "\n";
    auto big = std::count_if(scores.begin(), scores.end(), [](int s) { return s > 80; });
    for (int i = 0; i < 3; ++i) { if (i == 1) continue; std::cout << i; }
    return big > 1 ? 0 : 1;
}
