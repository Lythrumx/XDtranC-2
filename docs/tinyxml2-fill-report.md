# tinyxml2 填实模式报告（2026-12-05）

## 目标

以骨架（`tinyxml2-skeleton4`，57 片段、1145 行、编译 0 错误）为唯一签名来源，
逐片段把 `throw Exception("TODO")` 替换为真实实现，不改类型、字段、方法签名和继承。

## 引擎改动

新增 `--mode fill --target <产物目录>`：

- 遍历 `plan.json` 的片段，跳过不含 `throw Exception("TODO")` 的文件；
- prompt 同时给出 C++ 原片段与仓颉骨架，要求“只填函数体、签名不变”；
- 单片段超时/空返回记入 `skipped`，不中断整批；
- 完成后用 repair 模式编译并记录诊断。

## 结果

| 指标 | 骨架 | 填实 |
| --- | --- | --- |
| 分片 | 57 | 57 |
| 行数 | 1145 | **4596** |
| 编译 | passed | **failed** |
| 错误数 | 0 | **8** |
| S0 错误行占比 | 0 | **0.17%** |
| S1 | 未测 | 未测 |

产物：`outputs/real-convert/tinyxml2-fill1`（gitignore）。

## 剩余 8 个错误

均为仓颉 API 细节，不是签名契约问题：

- `LibC.malloc<T>(n)` 需要 `count:` 参数前缀
- `CPointer<T>` 不能用 `!=` 直接比较，需 `toUIntNative()`
- `Option<XMLDocument>.MarkInUse(...)` 被当成成员方法调用（实际未定义）
- 枚举值 `==` 比较报 `invalid binary operator`
- 若干 `mismatched types`（`CString` / `String` / `CPointer<UInt8>` 互转）

自动 repair 跑了两轮（每轮改 1-2 个文件），错误数始终是 8：修掉一批，另一批转移出来。

## 结论

- “骨架 → 填实”流程跑通，代码量从 1145 行增长到 4596 行，S0 从 0 变成 0.17%。
- 但**编译未通过**，`S1` 未测，`formal_acceptance=false`。
- 继续逐轮自动修复收益很低。下一步应把这些仓颉 API 规则固化进生成提示词再整体重跑填实：
  `malloc(count:)`、`CPointer` 比较用 `toUIntNative()`、`Option` 成员调用前先判空、
  枚举比较、`CString`/`String` 转换。
- 规则固化后可重跑 fill 一次，预期一次收敛到 0 或个位数错误。
