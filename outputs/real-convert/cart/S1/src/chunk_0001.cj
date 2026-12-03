package migration

import std.collection.HashMap
import std.console.Console
import std.sort.sort

public struct Product {
    public let name: String
    public let price_cents: Int32

    public init(name: String, price_cents: Int32) {
        this.name = name
        this.price_cents = price_cents
    }
}

private class Item {
    let product: Product
    var quantity: Int32

    init(product: Product, quantity: Int32) {
        this.product = product
        this.quantity = quantity
    }
}

public class Cart {
    private let items_ = HashMap<String, Item>()

    public init() {}

    public func add(id: String, name: String, price_cents: Int32, quantity: Int32): Unit {
        if (id.size == 0 || name.size == 0) {
            throw IllegalArgumentException("empty product identity")
        }
        if (price_cents < 0 || quantity <= 0 || quantity > 1000) {
            throw IllegalArgumentException("invalid price or quantity")
        }
        if (price_cents > 1000000) {
            throw IllegalArgumentException("price exceeds limit")
        }
        match (items_.get(id)) {
            case Some(item) =>
                if (item.product.price_cents != price_cents || item.product.name != name) {
                    throw IllegalArgumentException("conflicting product")
                }
                if (item.quantity + quantity > 1000) {
                    throw IllegalArgumentException("quantity exceeds limit")
                }
                item.quantity += quantity
            case None =>
                items_.add(id, Item(Product(name, price_cents), quantity))
                ()
        }
    }

    public func remove(id: String): Bool {
        match (items_.get(id)) {
            case Some(_) =>
                items_.remove(id)
                true
            case None => false
        }
    }

    public func quantity(id: String): Int32 {
        match (items_.get(id)) {
            case Some(item) => item.quantity
            case None => 0
        }
    }

    public func subtotal(): Int64 {
        var result: Int64 = 0
        for ((_, item) in items_) {
            result += Int64(item.product.price_cents) * Int64(item.quantity)
        }
        return result
    }

    public func total(discount_percent: Int32): Int64 {
        if (discount_percent < 0 || discount_percent > 100) {
            throw IllegalArgumentException("invalid discount")
        }
        // Integer cents: round down after applying the discount.
        return subtotal() * Int64(100 - discount_percent) / 100
    }

    public func names(): Array<String> {
        let result = Array<String>(items_.size, repeat: "")
        var index: Int64 = 0
        for ((_, item) in items_) {
            result[index] = item.product.name
            index += 1
        }
        sort(result)
        return result
    }

    public func size(): UInt64 {
        return UInt64(items_.size)
    }

    public func clear(): Unit {
        items_.clear()
    }
}

private func expect(condition: Bool, message: String): Unit {
    if (!condition) {
        throw Exception(message)
    }
}

private func expect_invalid(operation: () -> Unit): Unit {
    try {
        operation()
    } catch (_: IllegalArgumentException) {
        return
    }
    throw Exception("expected invalid_argument")
}

main(): Int64 {
    let tests: Array<(String, () -> Unit)> = [
        ("empty_cart", { =>
            let c = Cart()
            expect(c.size() == 0 && c.subtotal() == 0, "empty state")
        }),
        ("add_product", { =>
            let c = Cart()
            c.add("a", "Apple", 125, 2)
            expect(c.size() == 1 && c.subtotal() == 250, "add")
        }),
        ("merge_quantity", { =>
            let c = Cart()
            c.add("a", "Apple", 125, 2)
            c.add("a", "Apple", 125, 3)
            expect(c.quantity("a") == 5 && c.size() == 1, "merge")
        }),
        ("multiple_products", { =>
            let c = Cart()
            c.add("a", "Apple", 125, 2)
            c.add("b", "Bread", 300, 1)
            expect(c.subtotal() == 550, "subtotal")
        }),
        ("discount", { =>
            let c = Cart()
            c.add("a", "Apple", 125, 2)
            expect(c.total(20) == 200, "discount")
        }),
        ("rounding", { =>
            let c = Cart()
            c.add("a", "Apple", 101, 1)
            expect(c.total(50) == 50, "round down")
        }),
        ("full_discount", { =>
            let c = Cart()
            c.add("a", "Apple", 125, 1)
            expect(c.total(100) == 0 && c.total(0) == 125, "endpoints")
        }),
        ("sorted_names", { =>
            let c = Cart()
            c.add("a", "Zebra", 10, 1)
            c.add("z", "Apple", 10, 1)
            let names = c.names()
            expect(names.size == 2 && names[0] == "Apple" && names[1] == "Zebra", "sort")
        }),
        ("remove", { =>
            let c = Cart()
            c.add("a", "Apple", 125, 1)
            expect(c.remove("a") && !c.remove("a"), "remove")
            expect(c.subtotal() == 0 && c.quantity("a") == 0, "removed state")
        }),
        ("clear", { =>
            let c = Cart()
            c.add("a", "Apple", 125, 1)
            c.clear()
            expect(c.size() == 0 && c.names().size == 0, "clear")
        }),
        ("invalid_input", { =>
            let c = Cart()
            expect_invalid({ => c.add("", "Apple", 10, 1) })
            expect_invalid({ => c.add("a", "", 10, 1) })
            expect_invalid({ => c.add("a", "Apple", -1, 1) })
            expect_invalid({ => c.add("a", "Apple", 10, 0) })
            expect_invalid({ => c.add("a", "Apple", 10, 1001) })
            expect_invalid({ => c.add("a", "Apple", 1000001, 1) })
            expect(c.size() == 0, "invalid input changed state")
        }),
        ("conflict_preserves_state", { =>
            let c = Cart()
            c.add("a", "Apple", 125, 2)
            expect_invalid({ => c.add("a", "Apple", 126, 1) })
            expect_invalid({ => c.add("a", "Pear", 125, 1) })
            expect(c.quantity("a") == 2 && c.subtotal() == 250, "mutation")
        }),
        ("quantity_limit", { =>
            let c = Cart()
            c.add("a", "Apple", 1, 1000)
            expect_invalid({ => c.add("a", "Apple", 1, 1) })
            expect(c.quantity("a") == 1000, "limit mutation")
        }),
        ("invalid_discount", { =>
            let c = Cart()
            expect_invalid({ =>
                c.total(-1)
                ()
            })
            expect_invalid({ =>
                c.total(101)
                ()
            })
        }),
        ("large_total", { =>
            let c = Cart()
            c.add("a", "A", 1000000, 1000)
            c.add("b", "B", 1000000, 1000)
            c.add("c", "C", 1000000, 1000)
            expect(c.subtotal() == 3000000000, "64-bit total")
        })
    ]

    var failed: Int64 = 0
    for ((name, operation) in tests) {
        try {
            operation()
            println("PASS: ${name}")
        } catch (error: Exception) {
            failed += 1
            Console.stdErr.write("FAIL: ${name}: ${error.message}\n")
        }
    }
    println("TOTAL=${tests.size} FAILED=${failed}")
    return if (failed == 0) { 0 } else { 1 }
}
