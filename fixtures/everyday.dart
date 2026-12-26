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
import 'dart:async';
import 'dart:math' show max;
import 'package:shop/storage.dart' as storage;

const double taxRate = 0.2;
const int lowStock = 3;

/// One thing the shop sells.
class Item {
  final String name;
  final double price;
  int stock;

  Item(this.name, this.price, {this.stock = 0});

  Item.empty() : name = '', price = 0, stock = 0;

  bool get isLow => stock < lowStock;

  double priceWithTax() {
    return price * (1 + taxRate);
  }

  @override
  String toString() => '$name: ${priceWithTax()} ($stock left)';
}

enum Payment { cash, card }

/// Thrown when there is not enough of an item.
class OutOfStock implements Exception {
  OutOfStock(this.message);
  final String message;
}

class Shop {
  final List<Item> items = [];
  final Map<String, int> sold = {};

  void add(Item item) {
    items.add(item);
  }

  Item? find(String name) {
    for (final item in items) {
      if (item.name == name) return item;
    }
    return null;
  }

  double sell(String name, int count, {Payment method = Payment.cash}) {
    final item = find(name);
    if (item == null) {
      throw OutOfStock('No item called $name');
    } else if (item.stock < count) {
      throw OutOfStock('Only ${item.stock} left');
    }
    item.stock -= count;
    sold[name] = (sold[name] ?? 0) + count;
    final fee = switch (method) {
      Payment.cash => 0.0,
      Payment.card => 0.5,
    };
    return item.priceWithTax() * count + fee;
  }

  List<String> lowItems() => items.where((i) => i.isLow).map((i) => i.name).toList();

  Future<void> save() async {
    await storage.write('shop.txt', items.join('\n'));
  }
}

Future<void> main(List<String> args) async {
  final shop = Shop();
  shop.add(Item('apple', 0.5, stock: 10));
  shop.add(Item('bread', 2.25, stock: 2));

  var total = 0.0;
  try {
    total += shop.sell('apple', 4);
    total += shop.sell('bread', 5, method: Payment.card);
  } on OutOfStock catch (e) {
    print('Sorry: ${e.message}');
  } finally {
    print('Total so far: ${total.toStringAsFixed(2)}');
  }

  for (var i = 0; i < args.length; i++) {
    final found = shop.find(args[i]);
    print(found?.toString() ?? 'unknown');
  }

  Timer(const Duration(seconds: 1), () {
    print('Checking stock');
  });
  final biggest = max(total, 10);
  print(shop.lowItems().isEmpty ? 'All good' : 'Order more, biggest sale $biggest');
  await shop.save();
}
