package migration

import std.collection.TreeMap

internal struct Item {
    internal var product: Product
    internal var quantity: Int32

    internal init(product: Product, quantity: Int32) {
        this.product = product
        this.quantity = quantity
    }
}

public class Cart {
    internal let items_: TreeMap<String, Item>

    public init() {
        this.items_ = TreeMap<String, Item>()
    }
}
