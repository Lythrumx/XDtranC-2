package migration

enum Color {
    | Red
    | Green
    | Blue
}

func color_name(color: Color): String {
    match (color) {
        case Red => "red"
        case Green => "green"
        case Blue => "blue"
    }
}

main(): Int64 {
    println(color_name(Color.Green))
    return 0
}
