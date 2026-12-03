package migration

main(): Int64 {
    var sum: Int64 = 0
    for (i in 1..=100) {
        sum += i
    }
    println(sum)
    return 0
}
