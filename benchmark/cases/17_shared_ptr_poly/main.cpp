#include <iostream>
#include <memory>

struct Base {
    virtual ~Base() = default;
    virtual int id() const { return 1; }
};

struct Derived : Base {
    int id() const override { return 2; }
};

int main() {
    std::shared_ptr<Base> value = std::make_shared<Derived>();
    std::cout << value->id() << " " << value.use_count() << "\n";
    return 0;
}
