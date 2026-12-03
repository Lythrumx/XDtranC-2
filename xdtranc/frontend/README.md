# Clang 前端与 project-model.json

从 `compile_commands.json` 构建项目级模型：

- `files`：源文件、头文件、include 关系
- `symbols`：函数、方法、构造/析构、结构体、类、枚举、typedef、全局变量
- `types`：记录类型、字段、基类、枚举底层类型
- `dependencies`：include、继承、调用、参数/返回值、字段类型
- `translation_units`：每个翻译单元的状态与诊断

schema 为 `xdtranc.project-model/1`，可直接给迁移规划、分块契约和 prompt 使用。

## 环境

- LLVM/Clang，已验证 23.1.7
- CMake，已验证 4.4.4
- Ninja，可选，用于生成 compile_commands
- Python `libclang`，可选；未安装时回退到 `clang -ast-dump=json`

```powershell
python -m pip install libclang
```

## 快速开始

```powershell
# 1. 生成 compile_commands.json
python -m xdtranc.frontend.compile_db `
  xdtranc/frontend/examples/demo `
  --output .deepworks/tmp/demo-compile-commands.json

# 2. 生成项目模型
python -m xdtranc.frontend `
  --root xdtranc/frontend/examples/demo `
  --compile-commands .deepworks/tmp/demo-compile-commands.json `
  --output outputs/frontend/demo/project-model.json
```

也可以由 engine 在分析时接入：

```powershell
python xdtranc/engine.py <项目> <输出> --mode analyze --frontend clang `
  --compile-commands <compile_commands.json>
```

## compile_commands.json 自动生成

`xdtranc.frontend.compile_db` 是小型项目的兜底生成器：

- 扫描 `.cpp/.cc/.cxx/.c++`
- 自动收集根目录和所有头文件目录作为 include path
- 默认使用 `clang++ -std=c++17`
- 支持 `--include`、`--define`、`--std`、`--clang`

```powershell
python -m xdtranc.frontend.compile_db <项目> `
  --output <数据库路径> `
  --include include `
  --define FEATURE_X=1
```

桌面端会传 `--reuse-existing`：如果项目里已有 `compile_commands.json`、`build/compile_commands.json` 或
`cmake-build-*/compile_commands.json`，会直接复用，不会用扫描结果覆盖它。

有 CMake/MSBuild 数据库、生成头文件或特殊编译参数时，优先使用真实数据库。

### demo 的稳定数据库

仓库已生成并验证：

- `outputs/frontend/demo/compile_commands.json`
- `outputs/frontend/demo/compile_commands_validation.json`
- `outputs/frontend/demo/compile_commands_validation.md`

两个翻译单元均通过 `clang++ -fsyntax-only`。

## 桌面端

桌面端“真实运行”区域提供：

- 前端选择：Clang（严格）/ 自动回退 / Heuristic
- 选择已有 `compile_commands.json`
- 一键生成临时数据库
- 分析/转换结果里显示前端与后端

## 真实样例

`examples/demo` 是一个 3 文件 CMake 项目，包含继承、虚函数、`unique_ptr`、`vector` 和跨文件调用：

- 2 个翻译单元
- 3 个文件
- 14 个符号、3 个类型、9 条依赖
- 约 0.85 秒
- `project-model.json` 与 convert 目标均已在仓库验证

## 测试

```powershell
python -m unittest discover -s xdtranc/frontend/tests -v
```

覆盖：缺失数据库回退、`--fallback error`、Windows 命令解析、libclang 端到端、JSON 后端回退、compile_commands 自动生成。

## 限制

- Clang AST 只覆盖 `compile_commands.json` 中列出的翻译单元；未列出的文件不会进入模型。
- 自动生成器不解析 CMake 宏、生成头文件或自定义编译选项。
- 非 ASCII 路径由 engine 的 ASCII 临时构建层处理；直接调试生成程序仍建议使用 ASCII 路径。
