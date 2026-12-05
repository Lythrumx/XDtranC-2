# tinyxml2 填实模式报告（2026-12-05）

## 两条实现

- `--mode fill`（A 线，`8dbddce`）：直接遍历骨架目标目录，替换 `throw Exception("TODO")`。
- `--fill-from <skeleton>`（B 线，`d7880a4`，已 cherry-pick 到 main 为 `1a3a5b9`）：
  跑 `--mode convert` 时复制骨架为目标，逐片段填充，并做**签名漂移检查**；
  生成文件若改写了骨架签名，则回退到骨架并记录 `signature_drift`。

本次真实 tinyxml2 用 B 的 `--fill-from` 跑。

## 结果（tinyxml2-fill2）

| 指标 | 值 |
| --- | --- |
| 骨架片段 | 48（前置声明已跳过） |
| 填实成功 | **25** |
| 签名漂移回退 | **23** |
| 剩余 TODO | 321 |
| 目标行数 | 1815 |
| 编译 | failed |
| 错误数 | 8 |
| S0 占比 | 0.44% |
| S1 | 未测 |

产物：`outputs/real-convert/tinyxml2-fill2`（gitignore）。

## 签名漂移回退的原因

模型在填充时重写了整个文件，导致骨架中的部分签名行消失或改写，例如：

- `ChildElementCount(value: CString)` 重载被合并
- `Name(): CString` / `Value(): CString` 返回类型被改
- `MarkInUse`、`PrintString` 等私有方法被删

回退机制按设计生效：宁可保留 TODO，也不让接口被静默改掉。因此填实率 52% 不是失败，
而是“保护性回退”。

## 对比

| 方案 | 行数 | 错误 | 说明 |
| --- | --- | --- | --- |
| 骨架 | 1145 | 0 | 只有签名 |
| 无保护填实（fill1） | 4596 | 8 | 模型自由重写，签名漂移 |
| 保护性填实（fill2） | 1815 | 8 | 25 片段真实实现，23 回退骨架 |

## 下一步

1. 提高 `max_output_tokens`（16384 → 32768），减少长文件被截断/省略。
2. 把大片段（>8000 字符）再拆小，降低单次重写丢失方法的概率。
3. 放宽漂移检查：只比对函数名 + 参数个数，允许返回类型之外的等价改写；
   或在 prompt 中要求“只返回被替换的方法体”，由引擎做定点替换。
4. 规则固化（`malloc(count:)`、`CPointer` 比较、`Option` 成员、枚举比较）后重跑。
