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
package store

import java.io.File
import kotlin.math.roundToInt

const val TAX = 0.19

/** One thing on the shelf. */
data class Item(val name: String, var count: Int = 0)

enum class Size { SMALL, LARGE }

/** Keeps what the shop sells. */
class Shop(private val owner: String) {
    private val stock = mutableMapOf<String, Item>()
    private lateinit var log: File
    var sales = 0
        private set
    val title: String by lazy { "Shop of $owner" }
    val empty: Boolean
        get() = stock.isEmpty()

    /** Puts things on the shelf. */
    fun add(item: Item) {
        require(item.count > 0) { "nothing to add" }
        stock[item.name] = item
    }

    fun price(name: String, net: Double): Double {
        val item = stock[name] ?: return 0.0
        return if (item.count > 0) net * (1 + TAX) else 0.0
    }

    fun missing(): List<String> =
        stock.values.filter { it.count == 0 }.map { it.name }

    fun load(path: String) {
        try {
            for (line in File(path).readLines()) {
                val (name, count) = line.split(",")
                if (name.isBlank()) continue
                add(Item(name.trim(), count.toInt()))
            }
        } catch (e: NumberFormatException) {
            println("bad number: ${e.message}")
        } finally {
            sales += 1
        }
    }

    fun describe(size: Size): String = when (size) {
        Size.SMALL -> "small"
        Size.LARGE -> "large"
    }

    fun rate(count: Int) {
        when {
            count == 0 -> println("none left")
            count in 1..5 -> println("only $count")
            else -> println("plenty")
        }
        repeat(2) { println("-") }
        stock.values.forEach { println(it.name) }
    }
}

fun total(prices: List<Double>): Int {
    var sum = 0.0
    prices.forEach { sum += it }
    return sum.roundToInt()
}

fun main(args: Array<String>) {
    val shop = Shop("Randy")
    for (name in args) {
        shop.add(Item(name, 1))
    }
    shop.load("stock.txt")
    val gone = shop.missing().sortedBy { it.length }
    gone.firstOrNull()?.let { println("first gone: $it") }
    println("${gone.size} missing, ${shop.describe(Size.SMALL)}")
    println(total(listOf(1.5, 2.0)))
}
