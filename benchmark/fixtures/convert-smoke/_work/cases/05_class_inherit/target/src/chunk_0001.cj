package migration

// Synthetic fixture used to exercise the validation pipeline end to end.
// See benchmark/fixtures/convert-smoke/README.md.
open class Shape {
    public open func area(): Float64 {
        return 0.0
    }
}

class Circle <: Shape {
    let radius: Float64

    init(radius: Float64) {
        this.radius = radius
    }

    public override func area(): Float64 {
        return 3.14159 * this.radius * this.radius
    }
}

class Rect <: Shape {
    let width: Float64
    let height: Float64

    init(width: Float64, height: Float64) {
        this.width = width
        this.height = height
    }

    public override func area(): Float64 {
        return this.width * this.height
    }
}

main(): Int64 {
    let circle = Circle(1.0)
    let rect = Rect(2.0, 3.0)
    let total = circle.area() + rect.area()
    if (total > 9.0) {
        println("9.14")
    } else {
        println("0.00")
    }
    return 0
}
