#include "shape.h"

#include <iomanip>
#include <iostream>

int main() {
    std::vector<std::unique_ptr<Shape>> shapes;
    shapes.push_back(std::make_unique<Circle>(1.0));
    shapes.push_back(std::make_unique<Rectangle>(2.0, 3.0));

    std::cout << std::fixed << std::setprecision(2)
              << total_area(shapes) << "\n";
    for (const auto& shape : shapes) {
        std::cout << shape->name() << "\n";
    }
    return 0;
}
