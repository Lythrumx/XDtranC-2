# XDtranC 迁移工作台（Electron）

单窗口演示 C++ → 仓颉链路：加载样例、Clang 分析、转换、`cjpm` 编译、诊断、修复/回滚、导出。

## 启动

在工作区根目录双击 `start-demo.cmd`，或：

```powershell
cd desktop
npm.cmd start
```

> PowerShell 可能禁止执行 `npm.ps1`，所以请使用 `npm.cmd`。`start-demo.cmd` 已处理这一点。

## 冒烟测试

```powershell
npm.cmd run smoke          # 打开窗口并截图
npm.cmd run smoke:clang    # 生成 compile_commands + Clang/libclang 分析
npm.cmd run smoke:convert  # 真实 demo：Clang 分析、转换、cjpm build/run
```

截图输出：`outputs/electron-demo/workbench.png`。

## 演示模式（默认）

启动后自动加载 `outputs/real-convert/cart-contract2` 的已验证报告，左侧可切换：

- `cart · 15/15`
- `inventory · 47/47`
- `inventory · 修复闭环`
- `cart · 路径修复`

缓存报告不依赖网络、SDK 或密钥，适合离线演示。

## 真实运行

1. 选择 C++ 源码目录。
2. 选择分析前端：
   - `Clang（严格）`：没有数据库时自动生成；失败不静默回退。
   - `自动回退`：优先 Clang，失败回退 heuristic。
   - `Heuristic`：旧分析器。
3. 可手动选择已有的 `compile_commands.json`，或点击“生成 compile_commands.json”。
4. 点击“分析”或“转换并编译”。
5. 输出写入 `outputs/desktop-runs/<run-name>/`。
6. 在真实运行结果上可执行“修复当前输出”“回滚 S0”“导出 ZIP”。

### compile_commands.json 自动生成

当前生成器是**小型项目兜底方案**：

- 优先复用项目已有的 `compile_commands.json`、`build/compile_commands.json` 或 `cmake-build-*/compile_commands.json`
- 没有现成数据库时，扫描 `.cpp/.cc/.cxx/.c++` 源文件
- 把根目录和所有头文件目录加入 include path
- 默认 `clang++ -std=c++17`
- 输出到 `outputs/desktop-runs/_compile_commands/`

有 CMake/MSBuild 生成数据库、特殊宏、生成头文件或自定义编译参数的项目，请直接选择真实的 `compile_commands.json`。

demo 的稳定数据库在 `outputs/frontend/demo/compile_commands.json`，两个翻译单元均通过 `clang++ -fsyntax-only`。

### 前置条件

- 仓颉 SDK 1.0.6，默认路径 `D:\Cangjie\1.0.6\cangjie`，可用 `CANGJIE_HOME` 覆盖。
- Provider 密钥环境变量 `CUSTOM_PROVIDER_4ROUTER_API_KEY`。
- Clang：默认 `C:\Program Files\LLVM\bin\clang++.exe`。
- 配置见 `desktop/config/convert.json`，密钥不写入文件。
- 当前 `test_argv` 为 `cjpm run`，用于运行含 `main` 的迁移目标。

## 已验证的真实链路

使用 `xdtranc/frontend/examples/demo`：

- Clang/libclang 前端，未回退
- 2 个翻译单元、3 个文件、14 个符号、3 个类型、9 条依赖
- 生成 3 个片段
- `cjpm build` 通过
- `cjpm run` 输出 `9.14 / circle / rectangle`

产物示例：`outputs/desktop-runs/demo-clang-convert/report.json`。

## 打包

```powershell
npm.cmd run dist
```

输出在 `desktop/dist/win-unpacked/`，双击 `XDtranC Workbench.exe`。当前为未签名便携构建，未生成安装器。

## 已知限制

- 演示版不宣称 PRD 正式验收通过。
- 自动 `compile_commands.json` 只适合简单项目；复杂项目必须提供真实数据库。
- 尚未接入五个正式验收库、逐用例失败率和合规审计。
- Linux 未验证。
- 修复/回滚只允许在 `outputs/desktop-runs` 下执行。
- 真实运行依赖网络、Provider 额度、Clang 与仓颉 SDK；失败时日志会显示原因。
