#include <iostream>

long long fib(int n) {
    return n < 2 ? n : fib(n - 1) + fib(n - 2);
}

int main() {
    std::cout << fib(20) << "\n";
    return 0;
}
