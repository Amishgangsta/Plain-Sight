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
package store;

import java.io.BufferedReader;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.stream.Collectors;

/** Keeps what the shop sells. */
public class Shop {
    private static final double TAX = 0.19;
    private final Map<String, Integer> stock = new HashMap<>();
    private String owner;

    enum Size { SMALL, LARGE }

    record Item(String name, int count) {}

    public Shop(String owner) {
        this.owner = owner;
    }

    /** Puts things on the shelf. */
    public void add(Item item) {
        if (item == null || item.count() <= 0) {
            throw new IllegalArgumentException("nothing to add");
        }
        stock.merge(item.name(), item.count(), Integer::sum);
    }

    public double price(String name, double net) {
        return stock.containsKey(name) ? net * (1 + TAX) : 0;
    }

    public List<String> missing() {
        return stock.entrySet().stream()
                .filter(e -> e.getValue() == 0)
                .map(Map.Entry::getKey)
                .collect(Collectors.toList());
    }

    public void load(Path file) throws IOException {
        try (BufferedReader in = Files.newBufferedReader(file)) {
            String line;
            while ((line = in.readLine()) != null) {
                String[] parts = line.split(",");
                if (parts.length < 2) continue;
                add(new Item(parts[0].trim(), Integer.parseInt(parts[1])));
            }
        } catch (NumberFormatException e) {
            System.err.println("bad number: " + e.getMessage());
        } finally {
            owner = owner.isEmpty() ? "nobody" : owner;
        }
    }

    static String describe(Size size) {
        switch (size) {
            case SMALL:
                return "small";
            case LARGE:
                return "large";
            default:
                return "?";
        }
    }

    public static void main(String[] args) throws IOException {
        Shop shop = new Shop("Randy");
        for (String name : args) {
            shop.add(new Item(name, 1));
        }
        shop.load(Path.of("stock.csv"));
        List<String> gone = new ArrayList<>(shop.missing());
        System.out.println(gone.size() + " missing, " + describe(Size.SMALL));
    }
}
