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
import { readFile } from "node:fs/promises";
import type { Server } from "./server";

export type Size = "small" | "large";

/** Something the shop sells. */
export interface Item {
  name: string;
  price?: number;
  readonly sizes: Size[];
}

enum State { Open, Closed = 5 }

const TAX = 0.19;

export abstract class Store<T extends Item> {
  protected items: Map<string, T> = new Map();
  private static count = 0;

  constructor(public owner: string, private state: State = State.Open) {
    Store.count++;
  }

  abstract label(item: T): string;

  add(item: T): this {
    if (!item.name) throw new Error("a name is needed");
    this.items.set(item.name, item);
    return this;
  }

  get total(): number {
    return [...this.items.values()].reduce((sum, i) => sum + (i.price ?? 0), 0) * (1 + TAX);
  }
}

export class Shop extends Store<Item> {
  label(item: Item): string {
    return `${item.name}: ${item.price?.toFixed(2) ?? "free"}`;
  }
}

function isItem(value: unknown): value is Item {
  return typeof value === "object" && value !== null && "name" in value;
}

export async function load(path: string, server?: Server): Promise<Item[]> {
  try {
    const text = await readFile(path, "utf8");
    const found = (JSON.parse(text) as unknown[]).filter(isItem);
    for (const { name, sizes = [] } of found) {
      console.log(name, sizes.length);
    }
    return found;
  } catch (error) {
    console.error(error);
    return [];
  } finally {
    server?.close();
  }
}

const shop = new Shop("Randy");
load("shop.json").then(items => items.forEach(i => shop.add(i)));
document.querySelector("#add")?.addEventListener("click", () => {
  shop.add({ name: "tea", sizes: ["small"] });
});
