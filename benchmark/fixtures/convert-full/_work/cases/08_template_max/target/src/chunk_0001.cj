package migration

func mymax<T>(a: T, b: T): T where T <: Comparable<T> {
    return if (a > b) { a } else { b }
}

main(): Int64 {
    println("${mymax(3, 7)} ${mymax(2.5, 1.5)}")
    return 0
}
