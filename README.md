# XDtranC

C++ → 仓颉（Cangjie）迁移工具的原型实现：Clang 分析、代码分块与契约、模型转换、`cjpm` 编译、诊断与修复回滚，以及一个 Electron 迁移工作台。

> 这是可运行原型，不是 PRD 正式验收版。详细边界见 [docs/XDtranC-原型使用说明.md](docs/XDtranC-原型使用说明.md)。

## 目录结构

| 路径 | 说明 |
| --- | --- |
| `xdtranc/` | Python 核心：分析、分块、契约、转换、编译、诊断、修复/回滚 |
| `xdtranc/frontend/` | Clang/libclang 项目模型与 `compile_commands.json` 生成 |
| `desktop/` | Electron 迁移工作台（加载样例、分析、转换、编译、导出） |
| `benchmark/` | 20 个 C++ 样本的分析/转换基线与运行脚本 |
| `docs/` | PRD、演示脚本与使用说明 |
| `outputs/` | 运行报告与交付物（仅提交 `outputs/real-convert` 演示缓存） |

## 环境要求

- Windows x64（当前仅在 Windows 验证，Linux 未验证）
- Python 3.10+
- Node.js 18+ 与 npm
- 仓颉 SDK 1.0.6，默认 `D:\Cangjie\1.0.6\cangjie`，可用 `CANGJIE_HOME` 覆盖
- LLVM/Clang 23+，默认 `C:\Program Files\LLVM\bin\clang++.exe`
- 真实转换需要环境变量 `CUSTOM_PROVIDER_4ROUTER_API_KEY`

## 快速开始

```powershell
# 安装桌面依赖并启动工作台
.\start-demo.cmd
```

也可以手动执行：

```powershell
npm.cmd --prefix desktop install
npm.cmd --prefix desktop start
```

工作台默认加载 `outputs/real-convert/cart-split-demo3` 的已验证报告，离线也能演示。

### 命令行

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

## 配置与密钥

- 转换配置在 `desktop/config/convert.json`，其中只记录密钥的环境变量名 `api_key_env`。
- 不要把真实密钥写入任何文件，也不要把 `.env` 提交到仓库。
- 本地覆盖配置可用 `desktop/config/*.local.json`（已在 `.gitignore` 中忽略）。

## 参与协作

1. Fork 本仓库，或请维护者把你加入协作者。
2. 从 `main` 新建分支：`git switch -c feat/your-feature`。
3. 提交前跑一遍上面的测试与 `smoke` 脚本。
4. 发起 Pull Request，说明改动目的、验证方式和已知限制。

建议的提交信息格式：`feat: ...`、`fix: ...`、`docs: ...`、`test: ...`、`refactor: ...`。

## 已知限制

- 自动生成的 `compile_commands.json` 只适合简单项目；复杂项目请提供真实数据库。
- 非 ASCII 路径由 engine 的 ASCII 临时构建层处理，直接调试生成程序仍建议使用 ASCII 路径。
- 尚未验证 Linux。
- 尚未接入五个正式验收库、逐用例失败率和合规审计。
- 命令成功不等于功能一致，当前不计算正式验收指标。
