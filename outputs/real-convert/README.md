# XDtranC 首次真实转换与编译记录

- 日期：2026-12-03
- 目的：安装仓颉 SDK，用现有 cart / inventory 样例跑通真实 `convert → cjpm build`，取得第一份真实编译日志。

## 1. 环境

| 项目 | 值 |
|---|---|
| 操作系统 | Windows 10.0.26300（x64） |
| 仓颉 SDK | 1.0.6 LTS（Windows x64） |
| 安装路径 | `D:\Cangjie\1.0.6\cangjie` |
| 安装包 | `cangjie-sdk-windows-x64-1.0.6.zip`（304,481,104 字节） |
| SHA256 | `939ba3131f566100ee6b86e6a19be95e7e8de96fdce02e9d8e8a16e96eb38c44`（官方值，实测一致） |
| 编译器 | `Cangjie Compiler: 1.0.6 (cjnative)`，`Target: x86_64-w64-mingw32` |
| 包管理器 | `Cangjie Project Manager: 1.0.6` |
| Python | 3.14.7 |

已写入当前用户环境变量（无需管理员权限）：

- `CANGJIE_HOME=D:\Cangjie\1.0.6\cangjie`
- `Path` 追加：
  - `D:\Cangjie\1.0.6\cangjie\runtime\lib\windows_x86_64_cjnative`
  - `D:\Cangjie\1.0.6\cangjie\lib\windows_x86_64_cjnative`
  - `D:\Cangjie\1.0.6\cangjie\bin`
  - `D:\Cangjie\1.0.6\cangjie\tools\bin`
  - `D:\Cangjie\1.0.6\cangjie\tools\lib`
  - `%USERPROFILE%\.cjpm\bin`

冒烟验证：`cjpm init` + `cjpm build` 的最小项目构建成功。

## 2. 转换配置

- Endpoint：`https://4router.net/v1/chat/completions`（OpenAI 兼容，HTTPS）
- 模型：`gpt-6.2-sol`
- `temperature=0`，`max_output_tokens=8192`
- `approve_source_upload=true`、`approve_commands=true`
- `repair_rounds=0`（先取首转真实日志，不自动修复）
- 密钥仅通过环境变量 `CUSTOM_PROVIDER_4ROUTER_API_KEY` 传入，未写入任何文件

可复现配置见 [config.example.json](config.example.json)。

## 3. 结果总览

| 样例 | 运行路径 | 片段数 | 生成行数 | `cjpm build` | 测试门禁 | 实际运行 |
|---|---|---|---|---|---|---|
| cart | 工作区中文路径 | 1 | 236 | **失败**：`Invalid unicode scalar value` | 未运行 | 未运行 |
| cart | `D:\Cangjie\runs\cart`（ASCII） | 1 | 236 | **通过**（1 条 deprecated 警告） | 通过（0 个 cjpm 用例） | **15/15 PASS** |
| inventory | `D:\Cangjie\runs\inventory`（ASCII） | 2 | 501 | **失败**：2 个错误 | 未运行 | 未运行 |

## 4. cart：中文路径问题

同一份生成代码（UTF-8 合法）在 ASCII 路径构建成功，在中文路径失败：

```text
Invalid unicode scalar value.
Error: failed to obtain package import information, please execute
'cjc.exe -p <...>\target\src --scan-dependency' to check
Error: cjpm build failed
```

将 `target/` 原样复制到 `D:\Cangjie\_smoke\cart-ascii` 后，`cjpm build` 直接通过，说明失败与代码内容无关，是 **cjc/cjpm 1.0.6 在 Windows 下无法处理含非 ASCII 字符的路径**。

影响：只要输出目录位于含中文的路径（本工作区即如此），原型的编译门禁必然失败。

建议：原型在启动时检测非 ASCII 路径并明确报错，或将构建目录放到 ASCII 临时路径，并在使用说明中声明该限制。

## 5. cart：功能验证

ASCII 路径下 `cjpm run` 执行生成代码自带的内联测试：

```text
PASS: empty_cart
PASS: add_product
PASS: merge_quantity
PASS: multiple_products
PASS: discount
PASS: rounding
PASS: full_discount
PASS: sorted_names
PASS: remove
PASS: clear
PASS: invalid_input
PASS: conflict_preserves_state
PASS: quantity_limit
PASS: invalid_discount
PASS: large_total
TOTAL=15 FAILED=0
```

注意：`cjpm test` 显示 `TOTAL: 0`，因为生成的是单文件内联测试，不是 cjpm 测试套件；15/15 的结果来自 `cjpm run`。PRD 要求的“逐用例失败率”仍不成立，`test_failure_rate` 保持 null。

## 6. inventory：失败原因（分块截断）

`cjpm build` 报 2 个错误：

1. `chunk_0002.cj:104:58: 'getMessage' is not a member of class 'Exception'`
   - 模型误用了不存在的 API（应为 `error.message`）。
2. `chunk_0001.cj:1:1: 'main' is missing`
   - 500 行被按行切成 1–386 / 387–500 两段，入口 `main` 与测试列表被切断，两个片段都无法独立构成完整入口。

模型在 `unsupported` 中明确报告了切分问题：

- 片段在 `lifecycle_1` 测试体内截断，无法完整迁移该测试。
- 原 `main` 的剩余测试列表及执行逻辑未提供，无法保留可执行入口。
- 片段开头缺少前一测试的名称与初始化，无法还原。
- 片段未包含 `Inventory`、`expect` 及原入口开头。

这是 P0-2“按行切分而非符号/契约切分”的直接证据，也说明 P0-4 的诊断解析与自动修复闭环有价值（`getMessage` 属于典型可自动修复错误）。

## 7. 文件索引

- `cart/`：中文路径下的首次运行（失败日志、生成源码、S0/S1）
- `evidence/cart-ascii/`：ASCII 路径成功运行的 plan、report、compile 结果与源码
- `evidence/inventory-ascii/`：inventory 两片段运行的 plan、report、编译错误与源码
- `logs/cart-zh-path-build.log`：中文路径编译失败原始日志（已去 ANSI）
- `logs/cart-cjpm-run.log`：cart 生成程序 15/15 通过日志
- `logs/inventory-build.log`：inventory 编译错误原始日志

## 8. 结论与下一步

1. 仓颉工具链已可用，cart 单文件样例完成“真实转换 → 编译 → 15 个内联测试全通过”，技术闭环首次跑通。
2. 两个阻塞问题已定位：
   - cjc/cjpm 的 Windows 非 ASCII 路径限制（环境级，需在原型中处理）。
   - 按行切分切断 `main`/测试/声明（P0-2 架构级）。
3. 建议修复顺序：
   - 低成本：非 ASCII 路径检测或 ASCII 构建目录。
   - 高优先：契约驱动分块，保证入口与跨片段声明完整。
   - 随后：诊断行级解析 + 自动修复，先解决 `getMessage` 一类确定性错误。
