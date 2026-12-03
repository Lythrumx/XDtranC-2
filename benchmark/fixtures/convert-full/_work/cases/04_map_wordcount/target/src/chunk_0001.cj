package migration

main(): Int64 {
    let text = "a b a c b a"
    let words = text.split(" ")

    for (i in 1..words.size) {
        let word = words[i]
        var j = i
        while (j > 0 && word < words[j - 1]) {
            words[j] = words[j - 1]
            j -= 1
        }
        words[j] = word
    }

    var i = 0
    while (i < words.size) {
        let word = words[i]
        var end = i + 1
        while (end < words.size && words[end] == word) {
            end += 1
        }
        if (word != "") {
            println("${word}:${end - i}")
        }
        i = end
    }
    return 0
}
