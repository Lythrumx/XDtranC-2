#pragma once

#include <memory>
#include <string>
#include <vector>

struct Shape {
    virtual ~Shape() = default;
    virtual double area() const = 0;
    virtual std::string name() const = 0;
};

struct Circle : Shape {
    double radius;

    explicit Circle(double r) : radius(r) {}

    double area() const override { return 3.141592653589793 * radius * radius; }
    std::string name() const override { return "circle"; }
};

struct Rectangle : Shape {
    double width;
    double height;

    Rectangle(double w, double h) : width(w), height(h) {}

    double area() const override { return width * height; }
    std::string name() const override { return "rectangle"; }
};

double total_area(const std::vector<std::unique_ptr<Shape>>& shapes);
