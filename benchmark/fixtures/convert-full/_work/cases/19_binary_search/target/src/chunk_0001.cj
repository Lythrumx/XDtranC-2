package migration

main(): Int64 {
    let values: Array<Int32> = [1, 3, 5, 7, 9]
    let target: Int32 = 7
    var low: Int64 = 0
    var high: Int64 = values.size
    while (low < high) {
        let mid = low + (high - low) / 2
        if (values[mid] < target) {
            low = mid + 1
        } else {
            high = mid
        }
    }
    println(low)
    return 0
}
