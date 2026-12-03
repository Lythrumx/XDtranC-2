"""Generate the v0 benchmark corpus.

Each case is a small, self-contained C++17 program with deterministic stdout.
The corpus is intentionally layered: language basics, STL containers, classes
and inheritance, exceptions/templates, and IO.  Two cases are multi-file so the
project-level path is exercised.

Run:
    python benchmark/tools/scaffold_cases.py
"""
from __future__ import annotations

import json
from pathlib import Path

CASES = [
    {
        'id': '01_sum_loop',
        'title': '循环求和',
        'level': 'basic',
        'features': ['loop', 'function'],
        'files': {'main.cpp': r'''#include <iostream>

int main() {
    int sum = 0;
    for (int i = 1; i <= 100; ++i) {
        sum += i;
    }
    std::cout << sum << "\n";
    return 0;
}
'''},
        'sources': ['main.cpp'],
        'include_dirs': [],
        'expected': '5050\n',
    },
    {
        'id': '02_vector_stats',
        'title': 'vector 统计',
        'level': 'basic',
        'features': ['stl', 'vector', 'algorithm'],
        'files': {'main.cpp': r'''#include <algorithm>
#include <iostream>
#include <numeric>
#include <vector>

int main() {
    std::vector<int> values{4, 8, 15, 16, 23, 42};
    auto bounds = std::minmax_element(values.begin(), values.end());
    double average = std::accumulate(values.begin(), values.end(), 0.0) / values.size();
    std::cout << values.size() << " " << *bounds.first << " " << *bounds.second << "\n";
    std::cout << static_cast<int>(average) << "\n";
    return 0;
}
'''},
        'sources': ['main.cpp'],
        'include_dirs': [],
        'expected': '6 4 42\n18\n',
    },
    {
        'id': '03_string_reverse',
        'title': '字符串反转',
        'level': 'basic',
        'features': ['string', 'algorithm'],
        'files': {'main.cpp': r'''#include <algorithm>
#include <iostream>
#include <string>

int main() {
    std::string text = "xdtranc";
    std::reverse(text.begin(), text.end());
    std::cout << text << "\n";
    return 0;
}
'''},
        'sources': ['main.cpp'],
        'include_dirs': [],
        'expected': 'cnartdx\n',
    },
    {
        'id': '04_map_wordcount',
        'title': 'map 词频统计',
        'level': 'basic',
        'features': ['stl', 'map', 'string'],
        'files': {'main.cpp': r'''#include <iostream>
#include <map>
#include <sstream>
#include <string>

int main() {
    std::string text = "a b a c b a";
    std::map<std::string, int> counts;
    std::istringstream input(text);
    std::string word;
    while (input >> word) {
        ++counts[word];
    }
    for (const auto& item : counts) {
        std::cout << item.first << ":" << item.second << "\n";
    }
    return 0;
}
'''},
        'sources': ['main.cpp'],
        'include_dirs': [],
        'expected': 'a:3\nb:2\nc:1\n',
    },
    {
        'id': '05_class_inherit',
        'title': '类继承与虚函数',
        'level': 'intermediate',
        'features': ['class', 'inheritance', 'virtual', 'unique_ptr'],
        'files': {'main.cpp': r'''#include <iomanip>
#include <iostream>
#include <memory>
#include <vector>

struct Shape {
    virtual ~Shape() = default;
    virtual double area() const = 0;
};

struct Circle : Shape {
    double radius;
    explicit Circle(double r) : radius(r) {}
    double area() const override { return 3.14159 * radius * radius; }
};

struct Rect : Shape {
    double width;
    double height;
    Rect(double w, double h) : width(w), height(h) {}
    double area() const override { return width * height; }
};

int main() {
    std::vector<std::unique_ptr<Shape>> shapes;
    shapes.push_back(std::make_unique<Circle>(1.0));
    shapes.push_back(std::make_unique<Rect>(2.0, 3.0));
    double total = 0.0;
    for (const auto& shape : shapes) {
        total += shape->area();
    }
    std::cout << std::fixed << std::setprecision(2) << total << "\n";
    return 0;
}
'''},
        'sources': ['main.cpp'],
        'include_dirs': [],
        'expected': '9.14\n',
    },
    {
        'id': '06_unique_ptr_raii',
        'title': 'unique_ptr 与 RAII',
        'level': 'intermediate',
        'features': ['unique_ptr', 'raii', 'destructor'],
        'files': {'main.cpp': r'''#include <iostream>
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
'''},
        'sources': ['main.cpp'],
        'include_dirs': [],
        'expected': '1\n0\n',
    },
    {
        'id': '07_exception_guard',
        'title': '异常处理',
        'level': 'intermediate',
        'features': ['exception', 'runtime_error'],
        'files': {'main.cpp': r'''#include <iostream>
#include <stdexcept>

int divide(int a, int b) {
    if (b == 0) {
        throw std::runtime_error("zero");
    }
    return a / b;
}

int main() {
    try {
        std::cout << divide(10, 2) << "\n";
        std::cout << divide(1, 0) << "\n";
    } catch (const std::exception& error) {
        std::cout << "caught:" << error.what() << "\n";
    }
    return 0;
}
'''},
        'sources': ['main.cpp'],
        'include_dirs': [],
        'expected': '5\ncaught:zero\n',
    },
    {
        'id': '08_template_max',
        'title': '函数模板',
        'level': 'intermediate',
        'features': ['template', 'generic'],
        'files': {'main.cpp': r'''#include <iostream>

template <class T>
T mymax(T a, T b) {
    return a > b ? a : b;
}

int main() {
    std::cout << mymax(3, 7) << " " << mymax(2.5, 1.5) << "\n";
    return 0;
}
'''},
        'sources': ['main.cpp'],
        'include_dirs': [],
        'expected': '7 2.5\n',
    },
    {
        'id': '09_sort_lambda',
        'title': 'lambda 排序',
        'level': 'basic',
        'features': ['lambda', 'algorithm', 'sort'],
        'files': {'main.cpp': r'''#include <algorithm>
#include <iostream>
#include <vector>

int main() {
    std::vector<int> values{5, 1, 4, 2, 3};
    std::sort(values.begin(), values.end(), [](int a, int b) { return a > b; });
    for (std::size_t i = 0; i < values.size(); ++i) {
        if (i) {
            std::cout << " ";
        }
        std::cout << values[i];
    }
    std::cout << "\n";
    return 0;
}
'''},
        'sources': ['main.cpp'],
        'include_dirs': [],
        'expected': '5 4 3 2 1\n',
    },
    {
        'id': '10_file_io',
        'title': '文件读写',
        'level': 'intermediate',
        'features': ['fstream', 'io'],
        'files': {'main.cpp': r'''#include <cstdio>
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
'''},
        'sources': ['main.cpp'],
        'include_dirs': [],
        'expected': 'hello\n',
    },
    {
        'id': '11_struct_compare',
        'title': '结构体比较与 set',
        'level': 'intermediate',
        'features': ['struct', 'operator<', 'set'],
        'files': {'main.cpp': r'''#include <iostream>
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
'''},
        'sources': ['main.cpp'],
        'include_dirs': [],
        'expected': '1,1\n1,2\n2,1\n',
    },
    {
        'id': '12_enum_switch',
        'title': '枚举与 switch',
        'level': 'basic',
        'features': ['enum', 'switch'],
        'files': {'main.cpp': r'''#include <iostream>

enum class Color { Red, Green, Blue };

const char* color_name(Color color) {
    switch (color) {
        case Color::Red: return "red";
        case Color::Green: return "green";
        case Color::Blue: return "blue";
    }
    return "?";
}

int main() {
    std::cout << color_name(Color::Green) << "\n";
    return 0;
}
'''},
        'sources': ['main.cpp'],
        'include_dirs': [],
        'expected': 'green\n',
    },
    {
        'id': '13_recursive_fib',
        'title': '递归斐波那契',
        'level': 'basic',
        'features': ['recursion'],
        'files': {'main.cpp': r'''#include <iostream>

long long fib(int n) {
    return n < 2 ? n : fib(n - 1) + fib(n - 2);
}

int main() {
    std::cout << fib(20) << "\n";
    return 0;
}
'''},
        'sources': ['main.cpp'],
        'include_dirs': [],
        'expected': '6765\n',
    },
    {
        'id': '14_matrix_multiply',
        'title': '矩阵乘法',
        'level': 'intermediate',
        'features': ['vector', 'nested-loop'],
        'files': {'main.cpp': r'''#include <iostream>
#include <vector>

int main() {
    std::vector<std::vector<int>> a{{1, 2}, {3, 4}};
    std::vector<std::vector<int>> b{{5, 6}, {7, 8}};
    std::vector<std::vector<int>> c(2, std::vector<int>(2, 0));
    for (int i = 0; i < 2; ++i) {
        for (int j = 0; j < 2; ++j) {
            for (int k = 0; k < 2; ++k) {
                c[i][j] += a[i][k] * b[k][j];
            }
        }
    }
    for (const auto& row : c) {
        std::cout << row[0] << " " << row[1] << "\n";
    }
    return 0;
}
'''},
        'sources': ['main.cpp'],
        'include_dirs': [],
        'expected': '19 22\n43 50\n',
    },
    {
        'id': '15_queue_stack',
        'title': '队列与栈',
        'level': 'intermediate',
        'features': ['queue', 'stack', 'stl'],
        'files': {'main.cpp': r'''#include <iostream>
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
'''},
        'sources': ['main.cpp'],
        'include_dirs': [],
        'expected': '3 2 1\n',
    },
    {
        'id': '16_set_unique',
        'title': 'set 去重排序',
        'level': 'basic',
        'features': ['set', 'stl'],
        'files': {'main.cpp': r'''#include <iostream>
#include <set>

int main() {
    std::set<int> values;
    for (int value : {3, 1, 3, 2, 1}) {
        values.insert(value);
    }
    bool first = true;
    for (int value : values) {
        if (!first) {
            std::cout << " ";
        }
        std::cout << value;
        first = false;
    }
    std::cout << "\n";
    return 0;
}
'''},
        'sources': ['main.cpp'],
        'include_dirs': [],
        'expected': '1 2 3\n',
    },
    {
        'id': '17_shared_ptr_poly',
        'title': 'shared_ptr 多态',
        'level': 'intermediate',
        'features': ['shared_ptr', 'polymorphism'],
        'files': {'main.cpp': r'''#include <iostream>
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
'''},
        'sources': ['main.cpp'],
        'include_dirs': [],
        'expected': '2 1\n',
    },
    {
        'id': '18_sstream_parse',
        'title': 'stringstream 解析',
        'level': 'intermediate',
        'features': ['sstream', 'string', 'stoi'],
        'files': {'main.cpp': r'''#include <iostream>
#include <sstream>
#include <string>

int main() {
    std::string line = "1,2,3,4";
    std::istringstream input(line);
    std::string token;
    int sum = 0;
    while (std::getline(input, token, ',')) {
        sum += std::stoi(token);
    }
    std::cout << sum << "\n";
    return 0;
}
'''},
        'sources': ['main.cpp'],
        'include_dirs': [],
        'expected': '10\n',
    },
    {
        'id': '19_binary_search',
        'title': '二分查找',
        'level': 'basic',
        'features': ['algorithm', 'lower_bound'],
        'files': {'main.cpp': r'''#include <algorithm>
#include <iostream>
#include <vector>

int main() {
    std::vector<int> values{1, 3, 5, 7, 9};
    auto found = std::lower_bound(values.begin(), values.end(), 7);
    std::cout << (found - values.begin()) << "\n";
    return 0;
}
'''},
        'sources': ['main.cpp'],
        'include_dirs': [],
        'expected': '3\n',
    },
    {
        'id': '20_multi_file',
        'title': '多文件调用',
        'level': 'advanced',
        'features': ['multi-file', 'header', 'function'],
        'files': {
            'include/math_utils.h': r'''#pragma once

int square(int x);
int cube(int x);
''',
            'src/math_utils.cpp': r'''#include "math_utils.h"

int square(int x) {
    return x * x;
}

int cube(int x) {
    return x * x * x;
}
''',
            'src/main.cpp': r'''#include <iostream>

#include "math_utils.h"

int main() {
    std::cout << square(5) + cube(2) << "\n";
    return 0;
}
''',
        },
        'sources': ['src/main.cpp', 'src/math_utils.cpp'],
        'include_dirs': ['include'],
        'expected': '33\n',
    },
]


def main() -> int:
    base = Path(__file__).resolve().parent.parent / 'cases'
    base.mkdir(parents=True, exist_ok=True)
    for case in CASES:
        directory = base / case['id']
        directory.mkdir(parents=True, exist_ok=True)
        for relative, content in case['files'].items():
            target = directory / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding='utf-8')
        metadata = {
            'id': case['id'],
            'title': case['title'],
            'level': case['level'],
            'features': case['features'],
            'sources': case['sources'],
            'include_dirs': case['include_dirs'],
            'expected': case['expected'],
            'argv': [],
        }
        (directory / 'case.json').write_text(
            json.dumps(metadata, ensure_ascii=False, indent=2), encoding='utf-8')
    print(f'wrote {len(CASES)} cases to {base}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
