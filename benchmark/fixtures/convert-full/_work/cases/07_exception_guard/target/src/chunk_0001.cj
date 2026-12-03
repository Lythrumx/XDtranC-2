package migration

func divide(a: Int32, b: Int32): Int32 {
    if (b == 0) {
        throw Exception("zero")
    }
    return a / b
}

main(): Int64 {
    try {
        println(divide(10, 2))
        println(divide(1, 0))
    } catch (error: Exception) {
        println("caught:" + error.message)
    }
    return 0
}
