package migration

// Synthetic fixture used to exercise the validation pipeline end to end.
// See benchmark/fixtures/convert-smoke/README.md.
main(): Int64 {
    var sum: Int64 = 0
    for (i in 1..=100) {
        sum += i
    }
    println(sum)
    return 0
}
