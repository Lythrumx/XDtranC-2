#include <algorithm>
#include <iostream>
#include <numeric>
#include <vector>

int main() {
    std::vector<int> values{4, 8, 15, 16, 23, 42};
    auto bounds = std::minmax_element(values.begin(), values.end());
    double average = std::accumulate(values.begin(), values.end(), 0.0) / values.size();
    std::cout << values.size() << " " << *bounds.first << " " << *bounds.second << "\n";
    std::cout << static_cast<int>(average) << "\n";
    return 0;
}
