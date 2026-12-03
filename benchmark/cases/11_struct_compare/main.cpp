#include <iostream>
#include <set>

struct Point {
    int x;
    int y;
};

bool operator<(const Point& a, const Point& b) {
    if (a.x != b.x) {
        return a.x < b.x;
    }
    return a.y < b.y;
}

int main() {
    std::set<Point> points{{2, 1}, {1, 2}, {1, 1}};
    for (const auto& point : points) {
        std::cout << point.x << "," << point.y << "\n";
    }
    return 0;
}
