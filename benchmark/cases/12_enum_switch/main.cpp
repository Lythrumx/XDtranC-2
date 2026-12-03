#include <iostream>

enum class Color { Red, Green, Blue };

const char* color_name(Color color) {
    switch (color) {
        case Color::Red: return "red";
        case Color::Green: return "green";
        case Color::Blue: return "blue";
    }
    return "?";
}

int main() {
    std::cout << color_name(Color::Green) << "\n";
    return 0;
}
