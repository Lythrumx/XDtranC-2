# XDtranC

C++ → 仓颉迁移原型。当前包含：

- `xdtranc/engine.py`：分析、分块、契约、模型转换、编译、诊断、修复/回滚
- `xdtranc/frontend/`：Clang/libclang 项目模型与 compile_commands 生成
- `desktop/`：Electron 迁移工作台
- `benchmark/`：20 个样本的分析/转换基线
- `outputs/`：运行报告与交付物

## 环境

- Python 3.10+
- 仓颉 SDK 1.0.6（默认 `D:\Cangjie\1.0.6\cangjie`）
- LLVM/Clang 23+（默认 `C:\Program Files\LLVM\bin\clang++.exe`）
- `CUSTOM_PROVIDER_4ROUTER_API_KEY` 环境变量

## 快速开始

```powershell
# 启动工作台
.\start-demo.cmd

# 或在 desktop 目录
npm.cmd start
```

真实转换前确认 SDK、Clang 和 Provider 密钥。配置见 `desktop/config/convert.json`，密钥不写入文件。

## CLI

```powershell
# Clang 分析
python -m xdtranc.frontend.compile_db <项目> --output <compile_commands.json>
python xdtranc/engine.py <项目> <输出> --mode analyze --frontend clang `
  --compile-commands <compile_commands.json>

# 转换并编译
python xdtranc/engine.py <项目> <输出> --mode convert `
  --config desktop/config/convert.json `
  --frontend clang --compile-commands <compile_commands.json>
```

输出目录必须不存在，且不能与源码目录嵌套。

## 分片与 C 运行时边界

- 分片器会展开 namespace，并把大类拆成 `class` 骨架 + `extend` 成员片段。
- `virtual/override/final` 成员保留在类骨架；Cangjie `extend` 不能使用 `override`。
- 被 `extend` 使用的字段必须包内可见，不能生成 `private`。
- `va_list`、`snprintf`、`FILE*`、`malloc/free` 等会进入 FFI 边界策略；不能映射时写入 `unsupported`，不伪造实现。
- 超过片段预算的单个大函数会标记 `XDTRANCC_UNSUPPORTED_OVERSIZE`，不发送给模型。

详细规则见 `docs/分片与FFI边界策略.md`。

## 真实链路验证

`xdtranc/frontend/examples/demo`：

- Clang/libclang 前端，未回退
- 2 个翻译单元、3 个文件、14 个符号、3 个类型、9 条依赖
- `cjpm build` 通过
- `cjpm run` 输出 `9.14 / circle / rectangle`

报告：`outputs/desktop-runs/demo-clang-convert/report.json`

## 测试

```powershell
python -m unittest discover -s xdtranc/frontend/tests -v
Push-Location xdtranc
python -m unittest discover -s tests -v
Pop-Location
```

## 分片与 FFI 边界

- 命名空间会被展开为内部声明，避免整个 `namespace` 变成一个超大片段。
- 大类会拆成“类骨架”和 `extend` 成员片段；骨架保留字段、构造、虚函数/覆盖方法和声明。
- Cangjie `extend` 不能使用 `override`，也不能访问 `private` 字段；生成器会提示保持包内可见性。
- C 运行时符号（`va_list`、`snprintf`、`FILE*`、`fopen` 等）会进入 `ffi_boundaries`，按 `direct` / `ffi` / `unsupported` 三类处理。
- 超过预算且无法安全拆分的单片不会发给模型，而是生成显式 unsupported 占位，避免截断和伪造。

详细策略见 `docs/FFI边界策略.md`。

## 边界

这是可运行原型，不是 PRD 正式验收版。尚未完成五个正式代码库、Linux 验证、逐用例失败率和合规审计。详细用法见 `docs/XDtranC-原型使用说明.md` 和 `desktop/README.md`。
