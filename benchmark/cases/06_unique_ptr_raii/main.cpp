#include <iostream>
#include <memory>

struct Resource {
    static int alive;
    Resource() { ++alive; }
    ~Resource() { --alive; }
};

int Resource::alive = 0;

int main() {
    {
        auto resource = std::make_unique<Resource>();
        std::cout << Resource::alive << "\n";
    }
    std::cout << Resource::alive << "\n";
    return 0;
}
