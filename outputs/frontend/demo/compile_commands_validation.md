# compile_commands.json 验证

- 数据库：`outputs/frontend/demo/compile_commands.json`
- 项目：`xdtranc/frontend/examples/demo`
- 条目数：2
- 结果：通过

## 逐项

- `main.cpp`：`clang++ -fsyntax-only` 通过
- `shape.cpp`：`clang++ -fsyntax-only` 通过

## 用途

这份数据库可以直接在桌面端“选择”后用于 Clang/libclang 分析，也可以作为 CLI 的
`--compile-commands` 参数输入。
