# Clang 前端 Demo 结果

- 项目：`xdtranc/frontend/examples/demo`（3 文件 CMake 项目）
- 编译数据库：`.deepworks/tmp/frontend-demo-build/compile_commands.json`
- 后端：libclang（LLVM 23.1.7）
- 翻译单元：2
- 文件：3（`include/shape.h`、`src/shape.cpp`、`src/main.cpp`）
- 符号：14
  - 3 个记录类型：`Shape`、`Circle`、`Rectangle`
  - 9 个方法/构造/析构：`area`、`name`、`~Shape`、构造函数
  - 2 个函数：`main`、`total_area`
- 类型：3
- 依赖：9（2 条 include、2 条继承、3 条调用、2 条类型边）
- 解析耗时：约 0.9 秒

## 验证

- 项目可编译运行，输出：

```text
9.14
circle
rectangle
```

- 前端单测 5/5 通过（含 Windows 命令行解析用例）。
- engine 以 `--frontend auto` 分析同一项目，生成 `project-model.json` 并注入 14 条全局符号。

## 命令

```powershell
cmake -S xdtranc/frontend/examples/demo -B .deepworks/tmp/frontend-demo-build `
  -G Ninja -DCMAKE_CXX_COMPILER="C:/Program Files/LLVM/bin/clang++.exe"

python -m xdtranc.frontend `
  --root xdtranc/frontend/examples/demo `
  --compile-commands .deepworks/tmp/frontend-demo-build/compile_commands.json `
  --output outputs/frontend/demo/project-model.json
```

## 说明

模型包含跨文件调用（`main` → `total_area` → `Shape::area`）、继承（`Circle`/`Rectangle` → `Shape`）和头文件依赖，可作为项目级迁移排序与契约生成的输入。它不是转换结果，也不代表转换成功率。

