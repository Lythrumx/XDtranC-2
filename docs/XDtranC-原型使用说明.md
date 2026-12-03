# XDtranC 可运行原型使用说明

## 交付边界

本次实现 C++ → 仓颉技术原型，不包含 Java/ArkTS，也不代表 PRD 七项 P0 已全部完成。
当前重点是把“真实 C++ 项目 → Clang 分析 → 仓颉转换 → `cjpm` 编译运行”打通并留下可复算记录。

## 启动工作台

在工作区根目录双击 `start-demo.cmd`，或：

```powershell
cd desktop
npm.cmd start
```

PowerShell 若禁止 `npm.ps1`，使用 `npm.cmd`。默认加载已验证缓存，离线也能演示。

## 真实运行

1. 选择 C++ 源码目录。
2. 选择分析前端：`Clang（严格）`、`自动回退` 或 `Heuristic`。
3. 无数据库时，Clang 模式会自动生成临时 `compile_commands.json`；也可手动选择已有数据库。
4. 点击“分析”或“转换并编译”。
5. 输出写入 `outputs/desktop-runs/<run-name>/`。
6. 可在真实结果上修复、回滚 S0、导出 ZIP。

自动生成器适合简单项目：扫描 C++ 源文件，把根目录与头文件目录加入 include path。
有 CMake/MSBuild 数据库、生成头文件或特殊宏的项目，应提供真实数据库。

前置条件：

- 仓颉 SDK 1.0.6，默认 `D:\Cangjie\1.0.6\cangjie`，可用 `CANGJIE_HOME` 覆盖
- LLVM/Clang，默认 `C:\Program Files\LLVM\bin\clang++.exe`
- `CUSTOM_PROVIDER_4ROUTER_API_KEY`
- 配置 `desktop/config/convert.json`，密钥只放环境变量

## CLI

```powershell
# 生成 compile_commands.json
python -m xdtranc.frontend.compile_db <项目> --output <数据库路径>

# Clang 分析
python xdtranc/engine.py <项目> <输出> --mode analyze --frontend clang `
  --compile-commands <数据库路径>

# 转换并编译
python xdtranc/engine.py <项目> <输出> --mode convert `
  --config desktop/config/convert.json `
  --frontend clang --compile-commands <数据库路径>
```

输出目录必须尚不存在，且不能与源码目录相互嵌套。

## 已验证链路

`xdtranc/frontend/examples/demo`：

- Clang/libclang，未回退
- 2 个翻译单元、3 个文件、14 个符号、3 个类型、9 条依赖
- 3 个片段
- `cjpm build` 通过
- `cjpm run` 输出 `9.14 / circle / rectangle`

开发态与打包版均通过 `smoke:clang` 和 `smoke:convert`。

## Benchmark

- `outputs/benchmark/baseline`：20/20 C++ 自检、20/20 analyze
- `outputs/benchmark/convert-smoke`：3 个代表样本 S0/S1 3/3

3/3 是冒烟结果，不代表 20 个样本总体成功率。全量 convert 仍需运行。

## 测试

```powershell
python -m unittest discover -s xdtranc/frontend/tests -v
Push-Location xdtranc
python -m unittest discover -s tests -v
Pop-Location
npm.cmd --prefix desktop run smoke
npm.cmd --prefix desktop run smoke:clang
npm.cmd --prefix desktop run smoke:convert
```

## 已知限制

- 自动 `compile_commands.json` 不解析复杂构建系统；复杂项目必须提供真实数据库。
- 非 ASCII 路径由 engine 的 ASCII 临时构建层处理；直接调试生成程序仍建议 ASCII 路径。
- 尚未验证 Linux。
- 尚未接入五个正式验收库、逐用例失败率和合规审计。
- 命令成功不等于功能一致，当前不计算正式验收指标。
- 大类会拆成 `class` 骨架 + `extend` 成员片段；Cangjie `extend` 不能使用 `override`，也不能访问 `private` 字段。
- `va_list`、`snprintf`、`FILE*` 等 C 运行时边界只做分类和 `unsupported` 标记，尚未自动生成可链接的 FFI 存根。详见 `docs/分片与FFI边界策略.md`。
