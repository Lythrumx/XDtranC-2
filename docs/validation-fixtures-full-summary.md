# convert-full 20 例验证摘要

- 生成时间：2026-12-03T22:11:28
- 代码版本：`6d1e64f6de8189f01f459fe1200e85cc0436f31e`
- 夹具：`benchmark/fixtures/convert-full`（20 例）
- 报告原文：`outputs/benchmark/validation-fixtures-full-3/validation-report.json`（本地产物，不提交）
- 本文件只保留摘要与状态，不含源码。

## 汇总

| 状态 | 数量 |
| --- | --- |
| passed | 17 |
| failed | 3 |
| missing | 0 |
| blocked | 0 |
| total | 20 |
| denominator | 20 |
| test_failure_rate | **0.15** |
| formal_acceptance | false |

## 两个指标，分开写

| 指标 | 当前值 | 口径 |
| --- | --- | --- |
| P0-5 逐用例失败率 | `3 / 20 = 0.15` | `failed / (passed + failed)`，按“用例”计 |
| PRD 的 15% | 未测（`null`） | S0 编译错误行占比，按“代码行”计，需要 A 线 S0 报告 |

`0.15` 与 `15%` 只是数值巧合，**不能写成“刚好达标”**；两者不是同一个指标。

## 失败明细

| 用例 | 状态 | 原因 |
| --- | --- | --- |
| `08_template_max` | failed | `output_mismatch`：C++ 输出 `2.5`，仓颉输出 `2.500000` |
| `16_set_unique` | failed | `build_failed`：`ArrayList.append` 不是 Cangjie 1.0.6 成员 |
| `17_shared_ptr_poly` | failed | `build_failed`：父类 `id()` 未标 `open`，子类 `override` 非法 |

`build_failed` 和 `run_error` 属于可判定的转换失败，计入 `failed` 与分母；`blocked` 只保留给工具缺失、构建/运行超时、C++ 基线本身失效。
