#include <iostream>
#include <queue>
#include <stack>

int main() {
    std::queue<int> input;
    input.push(1);
    input.push(2);
    input.push(3);
    std::stack<int> reversed;
    while (!input.empty()) {
        reversed.push(input.front());
        input.pop();
    }
    bool first = true;
    while (!reversed.empty()) {
        if (!first) {
            std::cout << " ";
        }
        std::cout << reversed.top();
        first = false;
        reversed.pop();
    }
    std::cout << "\n";
    return 0;
}
