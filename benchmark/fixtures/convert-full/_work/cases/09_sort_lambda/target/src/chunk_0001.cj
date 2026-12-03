package migration

main(): Int64 {
    let values: Array<Int64> = [5, 1, 4, 2, 3]
    var i: Int64 = 1
    while (i < values.size) {
        let value = values[i]
        var j = i
        while (j > 0 && values[j - 1] < value) {
            values[j] = values[j - 1]
            j -= 1
        }
        values[j] = value
        i += 1
    }

    i = 0
    while (i < values.size) {
        if (i > 0) {
            print(" ")
        }
        print(values[i])
        i += 1
    }
    println("")
    return 0
}
