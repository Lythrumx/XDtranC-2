cmake_minimum_required(VERSION 3.20)
project(xdtranc_frontend_demo LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_EXPORT_COMPILE_COMMANDS ON)

add_executable(demo
    src/main.cpp
    src/shape.cpp
)
target_include_directories(demo PRIVATE include)
