#include <iostream>
#include <set>

int main() {
    std::set<int> values;
    for (int value : {3, 1, 3, 2, 1}) {
        values.insert(value);
    }
    bool first = true;
    for (int value : values) {
        if (!first) {
            std::cout << " ";
        }
        std::cout << value;
        first = false;
    }
    std::cout << "\n";
    return 0;
}
