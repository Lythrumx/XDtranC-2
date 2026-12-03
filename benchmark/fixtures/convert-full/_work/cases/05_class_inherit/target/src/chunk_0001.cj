package migration

interface Shape {
    func area(): Float64
}

struct Circle <: Shape {
    public let radius: Float64

    public init(r: Float64) {
        radius = r
    }

    public func area(): Float64 {
        return 3.14159 * radius * radius
    }
}

struct Rect <: Shape {
    public let width: Float64
    public let height: Float64

    public init(w: Float64, h: Float64) {
        width = w
        height = h
    }

    public func area(): Float64 {
        return width * height
    }
}

main(): Int64 {
    let circle: Shape = Circle(1.0)
    let rect: Shape = Rect(2.0, 3.0)
    let shapes: Array<Shape> = [circle, rect]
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
