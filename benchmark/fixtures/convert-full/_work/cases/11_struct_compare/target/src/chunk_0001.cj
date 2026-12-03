package migration

struct Point {
    public let x: Int32
    public let y: Int32

    public init(x: Int32, y: Int32) {
        this.x = x
        this.y = y
    }

    public operator func <(other: Point): Bool {
        if (x != other.x) {
            return x < other.x
        }
        return y < other.y
    }
}

main(): Int64 {
    let points: Array<Point> = [Point(2, 1), Point(1, 2), Point(1, 1)]
    var i: Int64 = 1
    while (i < points.size) {
        let point = points[i]
        var j = i
        while (j > 0 && point < points[j - 1]) {
            points[j] = points[j - 1]
            j -= 1
        }
        points[j] = point
        i += 1
    }

    i = 0
    while (i < points.size) {
        let point = points[i]
        if (i == 0 || points[i - 1] < point) {
            println("${point.x},${point.y}")
        }
        i += 1
    }
    return 0
}
