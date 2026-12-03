# Windows 非 ASCII 路径修复报告

- 日期：2026-12-03
- 范围：仅修复 cjc/cjpm 1.0.6 在 Windows 下无法处理非 ASCII 路径的问题
- 未改动：分块策略、模型提示词、测试配对、快照语义

## 1. 问题

首次真实转换时，生成代码位于工作区中文路径下，`cjpm build` 失败：

```text
Invalid unicode scalar value.
Error: failed to obtain package import information
Error: cjpm build failed
```

同一份生成代码复制到 `D:\Cangjie\runs\cart`（纯 ASCII）后构建成功，确认与代码内容无关，是 cjc/cjpm 的路径限制。

## 2. 修复方式

在 `engine.py` 中增加执行层兼容，不改变原型的目录结构和报告格式：

- `_requires_ascii_workaround(path)`：仅 Windows 且 `resolve()` 后路径非 ASCII 时启用。
- `_ascii_work_root()`：选择可写的 ASCII 临时目录，优先 `%TEMP%`，回退 `%PUBLIC%`。
- `command(argv, cwd, approved)`：
  1. 创建 `xdtranc-build-*` 临时目录；
  2. 复制 `cjpm.toml` 与 `src/`，忽略 `target/`、`.cjpm`、`__pycache__`；
  3. 在临时目录执行 `cjpm build` / `cjpm test`；
  4. 把输出中的临时路径替换回用户可见的 `target/` 路径；
  5. 返回结果增加 `ascii_workdir: true`；
  6. `finally` 清理临时目录。

`run()` 在检测到该标记时，向 `report.json` 的 `limitations` 追加说明，便于审计。

代码位置：[engine.py](../../xdtranc/engine.py#L76-L116)（兼容层）、[engine.py](../../xdtranc/engine.py#L158-L159)（报告说明）。

## 3. 验证

### 3.1 单元测试

```text
Ran 11 tests in 0.053s
OK
```

新增：

- `test_ascii_workaround`：非 ASCII 目录下命令在 ASCII 临时目录执行，且源码已复制。
- `test_ascii_path_keeps_cwd`：ASCII 路径不触发临时目录，行为保持不变。

### 3.2 中文路径端到端

对 `outputs/cart-cpp-test/input` 重新执行真实转换，输出到工作区内的 `outputs/real-convert/cart-pathfix`：

| 项目 | 结果 |
|---|---|
| report.status | `needs_review` |
| compile.status | `passed`（`cjpm build success`） |
| tests.status | `passed`（cjpm test 0 用例，返回 0） |
| target_lines | 231 |
| 编译警告 | 1 条：`Console` deprecated |
| ascii_workdir | `true` |

诊断路径已回写为工作区路径，例如：

```text
...\outputs\real-convert\cart-pathfix\target\src\chunk_0001.cj:226:13
```

### 3.3 生成程序运行

通过同一兼容层执行 `cjpm run`，15 个内联测试全部通过：

```text
TOTAL=15 FAILED=0
```

## 4. 行为变化与限制

- 非 ASCII 路径下构建发生在 `%TEMP%\xdtranc-build-*`，运行结束后删除。
- `target/` 只保留 `cjpm.toml` 与 `src/`，不再保留 `target/target/release` 构建产物；S1 快照也因此更干净。
- 直接在工作区执行 `cjpm run` 仍会失败，必须先复制到 ASCII 路径，或通过 `engine.command` 调用。
- 临时目录必须可写且为 ASCII；否则 `command` 返回 `blocked`。
- 本次只修复路径问题；inventory 的 `main` 缺失与分块截断属于 P0-2，尚未处理。

## 5. 文件索引

- `cart-pathfix/`：本次中文路径成功运行的 plan、report、compile 结果、源码与 S0/S1
- `logs/cart-pathfix-build.log`：中文路径编译日志（去 ANSI）
- `logs/cart-pathfix-run.log`：15/15 运行日志（去 ANSI）
- `../../xdtranc/engine.py`：兼容层实现
- `../../xdtranc/tests/test_engine.py`：新增的两个测试
