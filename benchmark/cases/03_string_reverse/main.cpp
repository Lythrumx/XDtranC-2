#include <algorithm>
#include <iostream>
#include <string>

int main() {
    std::string text = "xdtranc";
    std::reverse(text.begin(), text.end());
    std::cout << text << "\n";
    return 0;
}
