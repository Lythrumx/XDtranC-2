package migration

import std.collection.ArrayList
import std.collection.HashMap

// 金额以分为单位，库存与预留量分别存于 counts[0] 和 counts[1]。
public class Stock {
    public let name: String
    public let price: Int64
    private let counts: Array<Int32>

    internal init(name: String, price: Int64, counts: Array<Int32>) {
        this.name = name
        this.price = price
        this.counts = counts
    }

    public prop quantity: Int32 {
        get() { counts[0] }
    }

    public prop reserved: Int32 {
        get() { counts[1] }
    }
}

public class Inventory {
    private static let limit: Int32 = 1000000
    private let items = HashMap<String, (Stock, Array<Int32>)>()

    public init() {}

    public func create(id: String, name: String, price: Int64, quantity: Int32): Unit {
        if (id.size == 0 || name.size == 0 || price < 0 || price > 1000000000) {
            throw IllegalArgumentException("invalid product")
        }
        if (quantity < 0 || quantity > limit || items.contains(id)) {
            throw IllegalArgumentException("invalid quantity or duplicate id")
        }
        let counts: Array<Int32> = [quantity, 0]
        items[id] = (Stock(name, price, counts), counts)
    }

    private func find(id: String): (Stock, Array<Int32>) {
        if (!items.contains(id)) {
            throw IllegalArgumentException("unknown product")
        }
        return items[id]
    }

    public func get(id: String): Stock {
        let (stock, _) = find(id)
        return stock
    }

    public func available(id: String): Int32 {
        let stock = get(id)
        return stock.quantity - stock.reserved
    }

    public func restock(id: String, amount: Int32): Unit {
        let (stock, counts) = find(id)
        if (amount <= 0 || amount > limit - stock.quantity) {
            throw IllegalArgumentException("invalid restock")
        }
        counts[0] = stock.quantity + amount
    }

    public func reserve(id: String, amount: Int32): Unit {
        let (stock, counts) = find(id)
        if (amount <= 0 || amount > stock.quantity - stock.reserved) {
            throw IllegalArgumentException("insufficient available stock")
        }
        counts[1] = stock.reserved + amount
    }

    public func release(id: String, amount: Int32): Unit {
        let (stock, counts) = find(id)
        if (amount <= 0 || amount > stock.reserved) {
            throw IllegalArgumentException("invalid release")
        }
        counts[1] = stock.reserved - amount
    }

    public func ship(id: String, amount: Int32): Int64 {
        let (stock, counts) = find(id)
        if (amount <= 0 || amount > stock.reserved) {
            throw IllegalArgumentException("invalid shipment")
        }
        let shipmentValue = stock.price * Int64(amount)
        counts[1] = stock.reserved - amount
        counts[0] = stock.quantity - amount
        return shipmentValue
    }

    public func erase(id: String): Unit {
        if (get(id).reserved != 0) {
            throw IllegalArgumentException("product has reservations")
        }
        let _ = items.remove(id)
    }

    public func value(): Int64 {
        var result: Int64 = 0
        for ((_, entry) in items) {
            let (stock, _) = entry
            result += stock.price * Int64(stock.quantity)
        }
        return result
    }

    public func low_stock(threshold: Int32): ArrayList<String> {
        if (threshold < 0) {
            throw IllegalArgumentException("negative threshold")
        }
        let result = ArrayList<String>()
        for ((id, entry) in items) {
            let (stock, _) = entry
            if (stock.quantity - stock.reserved <= threshold) {
                result.add(id)
                var i = result.size - 1
                while (i > 0 && byteLess(id, result[i - 1])) {
                    result[i] = result[i - 1]
                    i -= 1
                }
                result[i] = id
            }
        }
        return result
    }

    private static func byteLess(a: String, b: String): Bool {
        var i: Int64 = 0
        while (i < a.size && i < b.size) {
            if (a[i] != b[i]) {
                return a[i] < b[i]
            }
            i += 1
        }
        return a.size < b.size
    }

    public func size(): UInt64 {
        return UInt64(items.size)
    }
}

private func expect(condition: Bool, message: String): Unit {
    if (!condition) {
        throw Exception(message)
    }
}

private func invalid(operation: () -> Unit): Unit {
    try {
        operation()
    } catch (e: IllegalArgumentException) {
        return
    }
    throw Exception("expected invalid_argument")
}

// 保留片段中定义完整的测试及其原有顺序。
public func inventoryTests(): Array<(String, () -> Unit)> {
    let tests: Array<(String, () -> Unit)> = [
        ("empty", { =>
            let s = Inventory()
            expect(s.size() == 0 && s.value() == 0, "empty")
        }),
        ("create", { =>
            let s = Inventory()
            s.create("a", "Apple", 125, 10)
            expect(s.available("a") == 10 && s.value() == 1250, "create")
        }),
        ("duplicate", { =>
            let s = Inventory()
            s.create("a", "Apple", 125, 10)
            invalid({ => s.create("a", "Other", 9, 2) })
            expect(s.get("a").name == "Apple" && s.value() == 1250, "unchanged")
        }),
        ("empty_id", { =>
            let s = Inventory()
            invalid({ => s.create("", "Apple", 1, 1) })
        }),
        ("empty_name", { =>
            let s = Inventory()
            invalid({ => s.create("a", "", 1, 1) })
        }),
        ("negative_price", { =>
            let s = Inventory()
            invalid({ => s.create("a", "Apple", -1, 1) })
        }),
        ("price_limit", { =>
            let s = Inventory()
            invalid({ => s.create("a", "Apple", 1000000001, 1) })
        }),
        ("negative_stock", { =>
            let s = Inventory()
            invalid({ => s.create("a", "Apple", 1, -1) })
        }),
        ("stock_limit", { =>
            let s = Inventory()
            invalid({ => s.create("a", "Apple", 1, 1000001) })
        }),
        ("unknown_get", { =>
            let s = Inventory()
            invalid({ =>
                let _ = s.get("missing")
            })
        }),
        ("unknown_restock", { =>
            let s = Inventory()
            invalid({ => s.restock("missing", 1) })
        }),
        ("unknown_reserve", { =>
            let s = Inventory()
            invalid({ => s.reserve("missing", 1) })
        }),
        ("unknown_release", { =>
            let s = Inventory()
            invalid({ => s.release("missing", 1) })
        }),
        ("unknown_ship", { =>
            let s = Inventory()
            invalid({ =>
                let _ = s.ship("missing", 1)
            })
        }),
        ("unknown_erase", { =>
            let s = Inventory()
            invalid({ => s.erase("missing") })
        }),
        ("restock", { =>
            let s = Inventory()
            s.create("a", "Apple", 10, 5)
            s.restock("a", 3)
            expect(s.available("a") == 8, "restock")
        }),
        ("restock_overflow", { =>
            let s = Inventory()
            s.create("a", "Apple", 10, 1000000)
            invalid({ => s.restock("a", 1) })
            expect(s.available("a") == 1000000, "unchanged")
        }),
        ("reserve", { =>
            let s = Inventory()
            s.create("a", "Apple", 10, 5)
            s.reserve("a", 3)
            expect(s.available("a") == 2 && s.value() == 50, "reservation")
        }),
        ("reserve_excess", { =>
            let s = Inventory()
            s.create("a", "Apple", 10, 5)
            invalid({ => s.reserve("a", 6) })
            expect(s.available("a") == 5, "unchanged")
        }),
        ("release", { =>
            let s = Inventory()
            s.create("a", "Apple", 10, 5)
            s.reserve("a", 3)
            s.release("a", 2)
            expect(s.available("a") == 4, "release")
        }),
        ("release_excess", { =>
            let s = Inventory()
            s.create("a", "Apple", 10, 5)
            invalid({ => s.release("a", 1) })
            expect(s.available("a") == 5, "unchanged")
        }),
        ("ship", { =>
            let s = Inventory()
            s.create("a", "Apple", 125, 5)
            s.reserve("a", 3)
            expect(s.ship("a", 2) == 250, "shipment value")
            expect(s.get("a").quantity == 3 && s.get("a").reserved == 1, "shipment stock")
        }),
        ("ship_excess", { =>
            let s = Inventory()
            s.create("a", "Apple", 10, 5)
            invalid({ =>
                let _ = s.ship("a", 1)
            })
            expect(s.get("a").quantity == 5, "unchanged")
        }),
        ("erase", { =>
            let s = Inventory()
            s.create("a", "Apple", 10, 5)
            s.erase("a")
            expect(s.size() == 0 && s.value() == 0, "erase")
        }),
        ("erase_reserved", { =>
            let s = Inventory()
            s.create("a", "Apple", 10, 5)
            s.reserve("a", 1)
            invalid({ => s.erase("a") })
            expect(s.size() == 1, "unchanged")
        }),
        ("low_stock_sorted", { =>
            let s = Inventory()
            s.create("z", "Zebra", 10, 2)
            s.create("a", "Apple", 10, 3)
            let ids = s.low_stock(3)
            expect(ids.size == 2 && ids[0] == "a" && ids[1] == "z", "sorted ids")
        }),
        ("low_stock_reserved", { =>
            let s = Inventory()
            s.create("a", "Apple", 10, 5)
            s.reserve("a", 4)
            let ids = s.low_stock(1)
            expect(ids.size == 1 && ids[0] == "a", "available stock")
        }),
        ("negative_threshold", { =>
            let s = Inventory()
            invalid({ =>
                let _ = s.low_stock(-1)
            })
        }),
        ("large_value", { =>
            let s = Inventory()
            s.create("a", "Apple", 1000000000, 1000000)
            expect(s.value() == 1000000000000000, "64 bit value")
        }),
        ("free_product", { =>
            let s = Inventory()
            s.create("a", "Apple", 0, 10)
            s.reserve("a", 10)
            expect(s.ship("a", 10) == 0 && s.available("a") == 0, "free shipment")
        }),
        ("restock_zero", { =>
            let s = Inventory()
            s.create("a", "Apple", 10, 5)
            invalid({ => s.restock("a", 0) })
            expect(s.available("a") == 5 && s.get("a").reserved == 0, "unchanged")
        }),
        ("restock_negative", { =>
            let s = Inventory()
            s.create("a", "Apple", 10, 5)
            invalid({ => s.restock("a", -1) })
            expect(s.available("a") == 5 && s.get("a").reserved == 0, "unchanged")
        }),
        ("reserve_zero", { =>
            let s = Inventory()
            s.create("a", "Apple", 10, 5)
            invalid({ => s.reserve("a", 0) })
            expect(s.available("a") == 5 && s.get("a").reserved == 0, "unchanged")
        }),
        ("reserve_negative", { =>
            let s = Inventory()
            s.create("a", "Apple", 10, 5)
            invalid({ => s.reserve("a", -1) })
            expect(s.available("a") == 5 && s.get("a").reserved == 0, "unchanged")
        }),
        ("release_zero", { =>
            let s = Inventory()
            s.create("a", "Apple", 10, 5)
            invalid({ => s.release("a", 0) })
            expect(s.available("a") == 5 && s.get("a").reserved == 0, "unchanged")
        }),
        ("release_negative", { =>
            let s = Inventory()
            s.create("a", "Apple", 10, 5)
            invalid({ => s.release("a", -1) })
            expect(s.available("a") == 5 && s.get("a").reserved == 0, "unchanged")
        }),
        ("ship_zero", { =>
            let s = Inventory()
            s.create("a", "Apple", 10, 5)
            invalid({ =>
                let _ = s.ship("a", 0)
            })
            expect(s.available("a") == 5 && s.get("a").reserved == 0, "unchanged")
        }),
        ("ship_negative", { =>
            let s = Inventory()
            s.create("a", "Apple", 10, 5)
            invalid({ =>
                let _ = s.ship("a", -1)
            })
            expect(s.available("a") == 5 && s.get("a").reserved == 0, "unchanged")
        })
    ]
    return tests
}
