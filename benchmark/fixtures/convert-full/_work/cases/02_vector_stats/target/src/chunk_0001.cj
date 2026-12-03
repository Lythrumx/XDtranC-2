package migration

main(): Int64 {
    let values: Array<Int64> = [4, 8, 15, 16, 23, 42]
    var minimum = values[0]
    var maximum = values[0]
    var sum: Float64 = 0.0
    for (value in values) {
        if (value < minimum) {
            minimum = value
        }
        if (value > maximum) {
            maximum = value
        }
        sum += Float64(value)
    }
    let average = sum / Float64(values.size)
    println("${values.size} ${minimum} ${maximum}")
    println(Int64(average))
    return 0
}
