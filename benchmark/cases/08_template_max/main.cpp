#include <iostream>

template <class T>
T mymax(T a, T b) {
    return a > b ? a : b;
}

int main() {
    std::cout << mymax(3, 7) << " " << mymax(2.5, 1.5) << "\n";
    return 0;
}
