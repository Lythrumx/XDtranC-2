package migration

import std.collection.ArrayList

public interface Shape {
    func area(): Float64
}

public struct Circle <: Shape {
    public var radius: Float64

    public init(r: Float64) {
        radius = r
    }

    public func area(): Float64 {
        return 3.14159 * radius * radius
    }
}

public struct Rect <: Shape {
    public var width: Float64
    public var height: Float64

    public init(w: Float64, h: Float64) {
        width = w
        height = h
    }

    public func area(): Float64 {
        return width * height
    }
}

main(): Int64 {
    let shapes = ArrayList<Shape>()
    shapes.add(Circle(1.0))
    shapes.add(Rect(2.0, 3.0))

    var total: Float64 = 0.0
    for (shape in shapes) {
        total += shape.area()
    }

    let hundredths = Int64(total * 100.0 + 0.5)
    let whole = hundredths / 100
    let fraction = hundredths % 100
    if (fraction < 10) {
        println("${whole}.0${fraction}")
    } else {
        println("${whole}.${fraction}")
    }
    return 0
}
