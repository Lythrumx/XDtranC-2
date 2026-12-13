package migration

import std.collection.ArrayList
import std.collection.TreeMap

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
        if (this.items_.contains(id)) {
            var item = this.items_[id]
            if (item.product.price_cents != price_cents || item.product.name != name) {
                throw IllegalArgumentException("conflicting product")
            }
            if (item.quantity + quantity > 1000) {
                throw IllegalArgumentException("quantity exceeds limit")
            }
            item.quantity += quantity
            this.items_[id] = item
        } else {
            this.items_[id] = Item(Product(name, price_cents), quantity)
        }
    }

    public func remove(id: String): Bool {
        if (!this.items_.contains(id)) {
            return false
        }
        this.items_.remove(id)
        return true
    }

    public func quantity(id: String): Int32 {
        if (!this.items_.contains(id)) {
            return 0
        }
        return this.items_[id].quantity
    }

    public func subtotal(): Int64 {
        var result: Int64 = 0
        for ((_, item) in this.items_) {
            result += Int64(item.product.price_cents) * Int64(item.quantity)
        }
        return result
    }

    public func total(discount_percent: Int32): Int64 {
        if (discount_percent < 0 || discount_percent > 100) {
            throw IllegalArgumentException("invalid discount")
        }
        return this.subtotal() * Int64(100 - discount_percent) / 100
    }

    public func names(): ArrayList<String> {
        let counts = TreeMap<String, Int64>()
        for ((_, item) in this.items_) {
            let name = item.product.name
            if (counts.contains(name)) {
                counts[name] = counts[name] + 1
            } else {
                counts[name] = 1
            }
        }
        let result = ArrayList<String>()
        for ((name, count) in counts) {
            var remaining = count
            while (remaining > 0) {
                result.add(name)
                remaining -= 1
            }
        }
        return result
    }

    public func size(): UInt64 {
        return UInt64(this.items_.size)
    }

    public func clear(): Unit {
        this.items_.clear()
    }
}
