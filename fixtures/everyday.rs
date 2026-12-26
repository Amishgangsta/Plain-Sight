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
//! A small tea shop.
use std::collections::HashMap;
use std::fs;
use std::io::{self, Write};

const TAX: f64 = 0.19;

#[derive(Debug, Clone)]
struct Item {
    name: String,
    price: f64,
    count: u32,
}

enum Size {
    Small,
    Large,
}

/// Keeps what the shop sells.
struct Shop {
    owner: String,
    stock: HashMap<String, Item>,
}

impl Shop {
    fn new(owner: &str) -> Self {
        Shop {
            owner: owner.to_string(),
            stock: HashMap::new(),
        }
    }

    /// Puts an item on the shelf.
    fn add(&mut self, item: Item) -> Result<(), String> {
        if item.name.is_empty() {
            return Err(String::from("a name is needed"));
        }
        self.stock.insert(item.name.clone(), item);
        Ok(())
    }

    fn price(&self, name: &str, size: Size) -> f64 {
        let Some(item) = self.stock.get(name) else {
            return 0.0;
        };
        let factor = match size {
            Size::Small => 1.0,
            Size::Large => 1.5,
        };
        item.price * factor * (1.0 + TAX)
    }

    fn total(&self) -> u32 {
        self.stock.values().map(|item| item.count).sum()
    }
}

fn load(shop: &mut Shop, path: &str) -> io::Result<()> {
    let text = fs::read_to_string(path)?;
    for line in text.lines() {
        let parts: Vec<&str> = line.split(',').collect();
        if parts.len() < 2 {
            continue;
        }
        let price = parts[1].trim().parse::<f64>().unwrap_or(0.0);
        let item = Item { name: parts[0].to_string(), price, count: 1 };
        if let Err(problem) = shop.add(item) {
            eprintln!("skipped: {problem}");
        }
    }
    Ok(())
}

fn main() {
    let mut shop = Shop::new("Randy");
    if load(&mut shop, "tea.csv").is_err() {
        println!("starting with an empty shop");
    }
    let mut out = io::stdout();
    writeln!(out, "{} has {} items", shop.owner, shop.total()).expect("could not write");
    let price = shop.price("mint", Size::Large);
    assert!(price >= 0.0, "a price below zero");
    println!("mint costs {:.2}", price);
}
