#include <iostream>
#include <vector>

int main() {
    std::vector<std::vector<int>> a{{1, 2}, {3, 4}};
    std::vector<std::vector<int>> b{{5, 6}, {7, 8}};
    std::vector<std::vector<int>> c(2, std::vector<int>(2, 0));
    for (int i = 0; i < 2; ++i) {
        for (int j = 0; j < 2; ++j) {
            for (int k = 0; k < 2; ++k) {
                c[i][j] += a[i][k] * b[k][j];
            }
        }
    }
    for (const auto& row : c) {
        std::cout << row[0] << " " << row[1] << "\n";
    }
    return 0;
}
