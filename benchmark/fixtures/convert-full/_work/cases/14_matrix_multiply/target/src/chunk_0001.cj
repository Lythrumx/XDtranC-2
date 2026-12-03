package migration

main(): Int64 {
    let a: Array<Array<Int32>> = [[1, 2], [3, 4]]
    let b: Array<Array<Int32>> = [[5, 6], [7, 8]]
    let c: Array<Array<Int32>> = [[0, 0], [0, 0]]
    for (i in 0..2) {
        let row = c[i]
        for (j in 0..2) {
            for (k in 0..2) {
                row[j] = row[j] + a[i][k] * b[k][j]
            }
        }
    }
    for (row in c) {
        println("${row[0]} ${row[1]}")
    }
    return 0
}
