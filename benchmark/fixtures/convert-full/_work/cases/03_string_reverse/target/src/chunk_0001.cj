package migration

main(): Int64 {
    let text = "xdtranc"
    let chars = text.toRuneArray()
    var i: Int64 = 0
    var j: Int64 = chars.size - 1
    while (i < j) {
        let temp = chars[i]
        chars[i] = chars[j]
        chars[j] = temp
        i += 1
        j -= 1
    }
    println(String(chars))
    return 0
}
