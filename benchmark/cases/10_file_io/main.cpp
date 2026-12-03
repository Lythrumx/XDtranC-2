#include <cstdio>
#include <fstream>
#include <iostream>
#include <string>

int main() {
    const char* path = "xdtranc_bench_io.tmp";
    {
        std::ofstream output(path);
        output << "hello\n";
    }
    std::ifstream input(path);
    std::string line;
    std::getline(input, line);
    std::cout << line << "\n";
    std::remove(path);
    return 0;
}
