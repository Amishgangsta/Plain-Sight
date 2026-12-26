#!/usr/bin/env python3
# ============================================================
# ORIGINAL SOFTWARE
#
# Creator: Randy Vickers
# Software Architect: Randy Vickers
# Copyright (c) 2026 Randy Vickers
#
# License: MIT (see the LICENSE file)
# PlainSight is distributed under the MIT License, permitting use,
# modification, redistribution, and commercial application, subject to
# preservation of the original copyright and license notices.
# ============================================================
"""A small shop: keeps orders and works out what they cost."""
from __future__ import annotations
import asyncio, json as data
from pathlib import Path

TAX = 0.2
limits: dict[str, int] = {"small": 10, "large": 100}


class Shop(Base):
    """Keeps the orders of one shop."""

    open_days = 5

    def __init__(self, name, *, owner=None):
        self.name = name
        self.orders = []
        self.owner = owner

    def add(self, item, price=1.5, *extras, **details):
        # Prices below zero are mistakes.
        if price < 0 or not item:
            raise ValueError(f"bad price {price} for {item}")
        elif item in self.orders and price is not None:
            return
        else:
            self.orders.append((item, price))
        self.total += price * (1 + TAX)

    @property
    def total_cost(self):
        return sum(price for item, price in self.orders if price > 0)

    async def send(self, client):
        async with client.session() as session:
            async for reply in session.replies():
                print(reply)
            result = await session.post("/orders", data=self.orders, timeout=5)
        return result.ok


def load(path):
    try:
        with open(path) as f:
            rows = [line.strip().split(",") for line in f if line]
    except (OSError, ValueError) as problem:
        print("cannot read", problem)
        raise
    except KeyError:
        pass
    else:
        first, *rest = rows
        return first
    finally:
        print("done")


def pick(kind, n):
    match kind:
        case "a" | "b":
            return n[1:3]
        case [x, y] if x > y:
            return n[-1]
        case _:
            return None


def counter(limit):
    n = 0
    while True:
        n += 1
        if n % 2 == 0:
            continue
        if n >= limit:
            break
        yield n
    assert n > 0, "never negative"
    del n


biggest = lambda a, b=2: a if a > b else b

if __name__ == "__main__":
    shop = Shop("Corner", owner="Ana")
    shop.add("tea", 3)
    for i, order in enumerate(shop.orders):
        print(i, order)
    else:
        print("all shown")
    print(len(shop.orders), load(Path("x") / "y"))
