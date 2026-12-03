#include <algorithm>
#include <iostream>
#include <vector>

int main() {
    std::vector<int> values{5, 1, 4, 2, 3};
    std::sort(values.begin(), values.end(), [](int a, int b) { return a > b; });
    for (std::size_t i = 0; i < values.size(); ++i) {
        if (i) {
            std::cout << " ";
        }
        std::cout << values[i];
    }
    std::cout << "\n";
    return 0;
}
