package migration

import std.collection.ArrayList
import std.sort.sort

extend Cart {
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
        if (items_.contains(id)) {
            let item = items_[id]
            if (item.product.price_cents != price_cents || item.product.name != name) {
                throw IllegalArgumentException("conflicting product")
            }
            let newQuantity = item.quantity + quantity
            if (newQuantity > 1000) {
                throw IllegalArgumentException("quantity exceeds limit")
            }
            items_[id] = Item(item.product, newQuantity)
        } else {
            items_[id] = Item(Product(name, price_cents), quantity)
        }
    }

    public func remove(id: String): Bool {
        if (!items_.contains(id)) {
            return false
        }
        items_.remove(id)
        return true
    }

    public func quantity(id: String): Int32 {
        if (!items_.contains(id)) {
            return 0
        }
        return items_[id].quantity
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
        return subtotal() * Int64(100 - discount_percent) / 100
    }

    public func names(): Array<String> {
        let collected = ArrayList<String>()
        for ((_, item) in items_) {
            collected.add(item.product.name)
        }
        let result = collected.toArray()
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
