package migration

public struct Product {
    public var name: String
    public var price_cents: Int32

    public init(name: String, price_cents: Int32) {
        this.name = name
        this.price_cents = price_cents
    }
}
