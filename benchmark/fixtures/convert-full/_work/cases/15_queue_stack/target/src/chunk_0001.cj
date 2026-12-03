package migration

main(): Int64 {
    let input: Array<Int64> = [1, 2, 3]
    let reversed = Array<Int64>(input.size, repeat: 0)
    var front = 0
    var stackSize = 0
    while (front < input.size) {
        reversed[stackSize] = input[front]
        stackSize += 1
        front += 1
    }

    var first = true
    while (stackSize > 0) {
        if (!first) {
            print(" ")
        }
        print(reversed[stackSize - 1])
        first = false
        stackSize -= 1
    }
    println("")
    return 0
}
