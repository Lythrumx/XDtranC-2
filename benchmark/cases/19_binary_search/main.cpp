#include <algorithm>
#include <iostream>
#include <vector>

int main() {
    std::vector<int> values{1, 3, 5, 7, 9};
    auto found = std::lower_bound(values.begin(), values.end(), 7);
    std::cout << (found - values.begin()) << "\n";
    return 0;
}
