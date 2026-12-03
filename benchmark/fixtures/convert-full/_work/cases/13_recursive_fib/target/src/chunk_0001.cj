package migration

func fib(n: Int32): Int64 {
    if (n < 2) {
        return Int64(n)
    }
    return fib(n - 1) + fib(n - 2)
}

main(): Int64 {
    println(fib(20))
    return 0
}
