package migration

import std.collection.ArrayList

main(): Int64 {
    let values = ArrayList<Int64>()
    for (value in [3, 1, 3, 2, 1]) {
        var index = 0
        while (index < values.size && values[index] < value) {
            index += 1
        }
        if (index == values.size || values[index] != value) {
            values.append(value)
            var position = values.size - 1
            while (position > index) {
                values[position] = values[position - 1]
                position -= 1
            }
            values[index] = value
        }
    }

    var first = true
    var output = ""
    for (value in values) {
        if (!first) {
            output += " "
        }
        output += "${value}"
        first = false
    }
    println(output)
    return 0
}
