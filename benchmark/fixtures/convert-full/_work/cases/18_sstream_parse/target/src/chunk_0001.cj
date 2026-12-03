package migration

import std.convert.*

main(): Int64 {
    let line = "1,2,3,4"
    var sum: Int32 = 0
    for (token in line.split(",")) {
        sum += Int32.parse(token)
    }
    println(sum)
    return 0
}
