# Linux 验证与 CI（B4）

- 更新时间：2026-12-03
- 状态：脚本与诊断已写；**Linux 真机尚未运行**，结论为 `blocked`，不声称 CI 已通过。

## 1. 环境矩阵

| 项 | Windows 本地 | Ubuntu / WSL（目标） |
| --- | --- | --- |
| Python | 3.7.6（默认）/ 3.11.9（临时） | 3.11（workflow 使用 `setup-python`） |
| C++ | MinGW g++ 16.2.0；LLVM clang++ 18.1.8 缺 MSVC 头文件 | `clang++`（待 A6 环境） |
| 仓颉 | Cangjie SDK 1.0.6（临时目录） | `cjpm` / `cjc` + `CANGJIE_HOME` |
| 桌面 | Electron 未安装 `node_modules` | 不跑 Electron |

## 2. 命令

```bash
bash scripts/ci/check-env.sh
bash scripts/ci/run-validation.sh
bash scripts/ci/run-library-s1.sh
```

- `check-env.sh` 输出 JSON；全部就绪退出 0，缺任一关键工具退出 1。
- `run-validation.sh` 需要 `benchmark/fixtures/convert-full`（A 线产物）；缺失时退出 2，并打印 `missing`，不会生成假通过。
- `run-library-s1.sh` 需要 `xdtranc.validation.library`（B1）；当前不存在时输出 `{"status":"blocked","reason":"library_module_missing"}` 并退出 2。
- 三个脚本都 `set -euo pipefail`，输出目录可用 `OUT` 覆盖，不写死 Windows 盘符。

## 3. 平台差异

- 路径大小写：Linux 区分大小写；`benchmark/cases` 与 `outputs` 必须使用仓库中的实际大小写。
- 无 D 盘假设：脚本以自身位置推导仓库根，`CANGJIE_HOME` 必须由环境提供。
- `CANGJIE_HOME`：Linux 通常指向 SDK 根目录；动态库路径需要 `runtime/lib/linux_x86_64_cjnative`（或 SDK 实际目录）。
- ASCII 路径 workaround：Windows 上为绕开中文路径曾使用 ASCII 根；Linux 不需要，且不应把该 workaround 带进 CI。
- `cjpm`/`cjc` 缺失时一律 `blocked`，不把退出码写成 `passed`。
- `cjpm test` 退出码不能当测试通过；本仓库已有此约束。

## 4. CI

`.github/workflows/linux-validation.yml` 目前只做 `check-env` 诊断并上传 JSON：

- 不在 CI 安装仓颉 SDK；SDK 未就绪时 `check-env.sh` 退出 1，workflow 失败是预期结果。
- 没有 Linux 实跑记录前，文档与 PR 都写 `blocked`，不写“CI 已通过”。

## 5. 实际结果

- Windows 上 Node/Python 门禁与验证器单测已通过；本机没有 `bash`，Linux 脚本尚未执行语法检查或真实 `clang++`/`cjpm` 链路，统一记为 `blocked`。
- `scripts/ci/run-validation.sh` 的 `benchmark/fixtures/convert-full` 在当前 `main` 不存在，实际运行会以 `missing` 退出 2。
- 责任线：真实 Linux 运行依赖 A6 的 Linux 路径/工具链；B4 负责脚本、差异说明与复现命令。
