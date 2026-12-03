package migration

struct Resource {
    public static var alive: Int32 = 0

    public init() {
        Resource.alive += 1
    }

    public func dispose(): Unit {
        Resource.alive -= 1
    }
}

main() {
    let resource = Resource()
    try {
        println(Resource.alive)
    } finally {
        resource.dispose()
    }
    println(Resource.alive)
    return 0
}
