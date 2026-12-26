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
import Foundation

/// What can go wrong in the shop.
enum ShopError: Error {
    case soldOut(String)
    case unknownItem
}

/// One thing on the shelf.
struct Item {
    let name: String
    var price: Double
    var count: Int = 0

    var isAvailable: Bool {
        count > 0
    }
}

protocol Sellable {
    func sell(_ name: String) throws -> Double
}

/// Keeps what the shop sells.
final class Shop: Sellable {
    static let tax = 0.19
    private(set) var items: [String: Item] = [:]
    var owner: String?

    init(owner: String?) {
        self.owner = owner
    }

    /// Puts things on the shelf.
    func add(_ item: Item) {
        guard item.count > 0 && !item.name.isEmpty else { return }
        items[item.name] = item
    }

    func sell(_ name: String) throws -> Double {
        guard var item = items[name] else {
            throw ShopError.unknownItem
        }
        if item.count == 0 {
            throw ShopError.soldOut(name)
        }
        item.count -= 1
        items[name] = item
        return price(of: item)
    }

    func price(of item: Item) -> Double {
        item.price * (1 + Shop.tax)
    }

    func missing() -> [String] {
        items.values.filter { !$0.isAvailable }.map(\.name).sorted()
    }

    func describe(count: Int) -> String {
        switch count {
        case 0:
            return "nothing"
        case 1...5:
            return "a few"
        default:
            return "\(count) things"
        }
    }
}

extension Shop {
    func restock(names: [String], amount: Int) {
        for name in names where items[name] != nil {
            items[name]?.count += amount
        }
    }
}

@main
struct Program {
    static func main() {
        let shop = Shop(owner: "Ada")
        shop.add(Item(name: "apple", price: 0.5, count: 2))
        var total = 0.0
        for _ in 0..<3 {
            do {
                total += try shop.sell("apple")
            } catch ShopError.soldOut(let name) {
                print("No \(name) left")
            } catch {
                print("Error: \(error)")
            }
        }
        shop.restock(names: shop.missing(), amount: 10)
        if let owner = shop.owner {
            print("\(owner) sold \(total)")
        } else {
            print("Sold \(total)")
        }
    }
}
