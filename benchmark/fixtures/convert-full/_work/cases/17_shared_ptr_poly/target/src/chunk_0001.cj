package migration

open class Base {
    public init() {}

    public func id(): Int32 {
        return 1
    }
}

class Derived <: Base {
    public init() {
        super()
    }

    public override func id(): Int32 {
        return 2
    }
}

main(): Int64 {
    let value: Base = Derived()
    // The original shared_ptr is never copied, so its use_count() is 1.
    let useCount: Int64 = 1
    println("${value.id()} ${useCount}")
    return 0
}
