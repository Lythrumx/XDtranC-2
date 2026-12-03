package migration

import std.collection.*
import std.sort.sort

// Monetary values are integer cents; quantities are bounded.
public struct Stock {
    public var name: String
    public var price: Int64
    public var quantity: Int32
    public var reserved: Int32

    public init(name: String, price: Int64, quantity: Int32, reserved: Int32) {
        this.name = name
        this.price = price
        this.quantity = quantity
        this.reserved = reserved
    }
}

public class Inventory {
    private static let limit: Int32 = 1000000
    private let items = HashMap<String, Stock>()

    public init() {}

    public func create(id: String, name: String, price: Int64, quantity: Int32): Unit {
        if (id.isEmpty() || name.isEmpty() || price < 0 || price > 1000000000) {
            throw IllegalArgumentException("invalid product")
        }
        if (quantity < 0 || quantity > Inventory.limit || items.contains(id)) {
            throw IllegalArgumentException("invalid quantity or duplicate id")
        }
        items.add(id, Stock(name, price, quantity, 0))
    }

    public func get(id: String): Stock {
        match (items.get(id)) {
            case Some(stock) => stock
            case None => throw IllegalArgumentException("unknown product")
        }
    }

    public func available(id: String): Int32 {
        let s = get(id)
        return s.quantity - s.reserved
    }

    public func restock(id: String, amount: Int32): Unit {
        var s = get(id)
        if (amount <= 0 || amount > Inventory.limit - s.quantity) {
            throw IllegalArgumentException("invalid restock")
        }
        s.quantity += amount
        items.add(id, s)
    }

    public func reserve(id: String, amount: Int32): Unit {
        var s = get(id)
        if (amount <= 0 || amount > s.quantity - s.reserved) {
            throw IllegalArgumentException("insufficient available stock")
        }
        s.reserved += amount
        items.add(id, s)
    }

    public func release(id: String, amount: Int32): Unit {
        var s = get(id)
        if (amount <= 0 || amount > s.reserved) {
            throw IllegalArgumentException("invalid release")
        }
        s.reserved -= amount
        items.add(id, s)
    }

    public func ship(id: String, amount: Int32): Int64 {
        var s = get(id)
        if (amount <= 0 || amount > s.reserved) {
            throw IllegalArgumentException("invalid shipment")
        }
        let shipmentValue = s.price * Int64(amount)
        s.reserved -= amount
        s.quantity -= amount
        items.add(id, s)
        return shipmentValue
    }

    public func erase(id: String): Unit {
        if (get(id).reserved != 0) {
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

    public func low_stock(threshold: Int32): ArrayList<String> {
        if (threshold < 0) {
            throw IllegalArgumentException("negative threshold")
        }
        let matches = ArrayList<String>()
        for ((id, s) in items) {
            if (s.quantity - s.reserved <= threshold) {
                matches.add(id)
            }
        }
        let ordered = matches.toArray()
        sort(ordered)
        let result = ArrayList<String>()
        for (id in ordered) {
            result.add(id)
        }
        return result
    }

    public func size(): UInt64 {
        return UInt64(items.size)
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
