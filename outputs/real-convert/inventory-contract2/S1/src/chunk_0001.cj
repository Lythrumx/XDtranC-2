package migration

import std.collection.ArrayList
import std.collection.HashMap
import std.sort.sort

class InventoryStockEntry {
    let name: String
    let price: Int64
    var quantity: Int32
    var reserved: Int32

    init(name: String, price: Int64, quantity: Int32, reserved: Int32) {
        this.name = name
        this.price = price
        this.quantity = quantity
        this.reserved = reserved
    }
}

public struct Stock {
    private let entry: InventoryStockEntry

    public init(name: String, price: Int64, quantity: Int32, reserved: Int32) {
        this.entry = InventoryStockEntry(name, price, quantity, reserved)
    }

    init(entry: InventoryStockEntry) {
        this.entry = entry
    }

    public prop name: String {
        get() { entry.name }
    }
    public prop price: Int64 {
        get() { entry.price }
    }
    public prop quantity: Int32 {
        get() { entry.quantity }
    }
    public prop reserved: Int32 {
        get() { entry.reserved }
    }
}

public class Inventory {
    private static let limit: Int32 = 1000000
    private let items = HashMap<String, InventoryStockEntry>()

    public init() {}

    public func create(id: String, name: String, price: Int64, quantity: Int32): Unit {
        if (id.size == 0 || name.size == 0 || price < 0 || price > 1000000000) {
            throw IllegalArgumentException("invalid product")
        }
        if (quantity < 0 || quantity > Inventory.limit) {
            throw IllegalArgumentException("invalid quantity or duplicate id")
        }
        match (items.get(id)) {
            case Some(_) => throw IllegalArgumentException("invalid quantity or duplicate id")
            case None => items[id] = InventoryStockEntry(name, price, quantity, 0)
        }
    }

    public func get(id: String): Stock {
        return Stock(find(id))
    }

    public func available(id: String): Int32 {
        let s = find(id)
        return s.quantity - s.reserved
    }

    public func restock(id: String, amount: Int32): Unit {
        let s = find(id)
        if (amount <= 0 || amount > Inventory.limit - s.quantity) {
            throw IllegalArgumentException("invalid restock")
        }
        s.quantity += amount
    }

    public func reserve(id: String, amount: Int32): Unit {
        let s = find(id)
        if (amount <= 0 || amount > s.quantity - s.reserved) {
            throw IllegalArgumentException("insufficient available stock")
        }
        s.reserved += amount
    }

    public func release(id: String, amount: Int32): Unit {
        let s = find(id)
        if (amount <= 0 || amount > s.reserved) {
            throw IllegalArgumentException("invalid release")
        }
        s.reserved -= amount
    }

    public func ship(id: String, amount: Int32): Int64 {
        let s = find(id)
        if (amount <= 0 || amount > s.reserved) {
            throw IllegalArgumentException("invalid shipment")
        }
        let shippedValue = s.price * Int64(amount)
        s.reserved -= amount
        s.quantity -= amount
        return shippedValue
    }

    public func erase(id: String): Unit {
        if (find(id).reserved != 0) {
            throw IllegalArgumentException("product has reservations")
        }
        items.remove(id)
    }

    public func value(): Int64 {
        var result: Int64 = 0
        for ((_, s) in items) {
            result += s.price * Int64(s.quantity)
        }
        return result
    }

    public func low_stock(threshold: Int32): Array<String> {
        if (threshold < 0) {
            throw IllegalArgumentException("negative threshold")
        }
        let ids = ArrayList<String>()
        for ((id, s) in items) {
            if (s.quantity - s.reserved <= threshold) {
                ids.add(id)
            }
        }
        let result = ids.toArray()
        sort(result)
        return result
    }

    public func size(): Int64 {
        return items.size
    }

    private func find(id: String): InventoryStockEntry {
        match (items.get(id)) {
            case Some(s) => return s
            case None => throw IllegalArgumentException("unknown product")
        }
    }
}

public func expect(condition: Bool, message: String): Unit {
    if (!condition) {
        throw Exception(message)
    }
}

public func invalid(operation: () -> Unit): Unit {
    try {
        operation()
    } catch (error: IllegalArgumentException) {
        return
    }
    throw Exception("expected invalid_argument")
}

public type Test = (String, () -> Unit)
