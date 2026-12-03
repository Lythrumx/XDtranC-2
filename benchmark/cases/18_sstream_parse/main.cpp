#include <iostream>
#include <sstream>
#include <string>

int main() {
    std::string line = "1,2,3,4";
    std::istringstream input(line);
    std::string token;
    int sum = 0;
    while (std::getline(input, token, ',')) {
        sum += std::stoi(token);
    }
    std::cout << sum << "\n";
    return 0;
}
