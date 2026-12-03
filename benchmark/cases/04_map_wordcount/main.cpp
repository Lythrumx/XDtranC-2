#include <iostream>
#include <map>
#include <sstream>
#include <string>

int main() {
    std::string text = "a b a c b a";
    std::map<std::string, int> counts;
    std::istringstream input(text);
    std::string word;
    while (input >> word) {
        ++counts[word];
    }
    for (const auto& item : counts) {
        std::cout << item.first << ":" << item.second << "\n";
    }
    return 0;
}
