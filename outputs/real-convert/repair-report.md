# 诊断解析与修复闭环报告

- 日期：2026-12-03
- 范围：P0-4 的诊断解析、去重分类、補丁审批、轮次控制与回滚
- 未改动：分块策略、测试配对指标、Electron 工作台

## 1. 输入

使用历史失败产物 `inventory-contract/` 作为输入：它由契约分块后的第一次 inventory 转换产生，编译失败，原因是模型生成了：

```cangjie
import std.env.{println, eprintln}
```

cjc 1.0.6 报 2 个错误：

```text
error: 'println' is not accessible in package 'std.env'
 ==> .../target/src/chunk_0002.cj:3:8:
error: 'eprintln' is not accessible in package 'std.env'
 ==> .../target/src/chunk_0002.cj:3:8:
```

## 2. 诊断解析

`parse_diagnostics()`（[engine.py](../../xdtranc/engine.py#L261)）：

- 去除 ANSI 颜色序列
- 按 `error/warning:` 与 `==> file:line:col:` 提取结构化诊断
- 将绝对路径映射回 `target/` 下的相对路径
- 按 `(file, line, column, message)` 去重
- 分类：`missing_entry`、`unknown_member`、`import`、`undefined`、`syntax`、`type_mismatch`、`other`
- 附带 ±2 行源码上下文

本次结果：2 个 error，均归类为 `import`，去重后 2 条。

## 3. 修复执行

`_repair_round()`（[engine.py](../../xdtranc/engine.py#L337)）：

1. 读取全部 `target/src/*.cj` 和去重诊断（本次约 16.7 KB）
2. 要求模型只返回 `{"files": {...}, "unsupported": []}`
3. `_validate_patch()` 拒绝绝对路径、`..`、盘符、未知文件，只允许修改现有 `src/chunk_*.cj`
4. `_change_stats()` 计算改动比例，超过 30% 视为重大修改
5. 重大修改在未配置 `approve_repairs` 时只保存到 `repair-<n>/proposed/`，等待人工确认
6. 应用前保存 `before/`，应用后保存 `after/` 与完整 `snapshot/`
7. 重新编译，记录 `compile-repair-<n>.json` 和修复后诊断

本次补丁：

| 项目 | 值 |
|---|---|
| 文件 | `src/chunk_0002.cj` |
| 改动比例 | 0.58%（1–2 行） |
| 是否重大 | 否 |
| 应用方式 | 自动应用（配置同时允许重大修改） |
| 编译前错误 | 2 |
| 编译后错误 | 0 |

修复内容是把错误的 `std.env` 导入改为合法的 `std.console.Console`，未改变业务逻辑。

## 4. 结果

| 指标 | 结果 |
|---|---|
| `compile.status` | `passed` |
| `tests.status` | `passed`（cjpm test 0 用例） |
| 实际运行 | **47/47 PASS** |
| `compile_error_line_ratio` | 0.0 |
| `target_lines` | 487 |
| `status` | `needs_review` |
| `remaining_diagnostics` | 空 |

`status` 仍是 `needs_review`，因为尚未接入 C++ 基线与配对测试，不能宣称正式验收通过。

## 5. 回滚验证

`restore_snapshot()`（[engine.py](../../xdtranc/engine.py#L509)）与 CLI：

```text
python xdtranc/engine.py --mode rollback --target <output> --snapshot S0
python xdtranc/engine.py --mode rollback --target <output> --snapshot repair-1
```

在演示副本上验证：

- `--snapshot S0`：`chunk_0002.cj` 恢复为含 `std.env` 的失败版本
- `--snapshot repair-1`：恢复为修复后版本（不含 `std.env`）

## 6. 复现命令

```text
python xdtranc/engine.py --mode repair --target outputs/real-convert/inventory-repair-demo --config .deepworks/tmp/repair-config.json
```

配置中 `approve_commands=true`、`approve_source_upload=true`，`repair_rounds=3`。`approve_repairs` 仅在需要自动应用重大修改时开启；本次开启但实际补丁并非重大修改。

## 7. 限制

- 诊断格式解析针对 cjc/cjpm 1.0.6 的文本输出；升级 SDK 后需要回归。
- 每轮最多发送前 20 条去重诊断；错误很多时可能需要多轮。
- 自动修复上下文上限 60000 字符，超过即转人工。
- 最多 3 轮，轮次耗尽后保留 `remaining_diagnostics` 并转人工。
- 只修复编译错误；测试失败、语义错误不在本闭环内。
- 重大修改判定仅基于行级相似度（>30%），不分析符号删除或语义等价。
- 修复后仍不计算逐用例失败率；`tests.status` 只是 `cjpm test` 退出码。

## 8. 文件索引

- `inventory-repair-demo/report.json`：修复后的完整报告
- `inventory-repair-demo/repair-1/patch.json`：补丁、改动比例、审批记录
- `inventory-repair-demo/repair-1/before/`、`after/`、`snapshot/`：修改前后与完整快照
- `inventory-repair-demo/compile-repair-0.json`、`compile-repair-1.json`
- `logs/inventory-repair-build.log`：修复后编译日志（去 ANSI）
- `logs/inventory-repair-run.log`：47/47 运行日志
- `../../xdtranc/engine.py`、`../../xdtranc/tests/test_engine.py`：实现与 20 个测试
