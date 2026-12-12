# cart 类拆分真实验证

日期：2026-12-12

## 结果

| 指标 | 值 |
| --- | --- |
| 源文件 | `outputs/cart-cpp-test/input/cart.cpp` |
| 分片 | 4 |
| 生成行数 | 241 |
| 编译 | passed |
| 运行测试 | 15/15，FAILED=0 |
| 诊断 | 0 错误、0 警告、0 unsupported |
| 报告状态 | needs_review，非正式验收 |

## 4 个片段

1. `Product` 结构体
2. `Cart` 类骨架：字段、`init`、成员声明
3. `Cart` 成员方法：`extend Cart { ... }`
4. `expect` / `main` 等顶层代码

## 关键验证点

- 类骨架和成员实现分开生成。
- 成员片段只生成 `extend Cart`，没有重复声明 `class Cart`。
- 编译通过，实际执行 `TOTAL=15 FAILED=0`。
- `cart-split-demo3` 已作为桌面端默认缓存样例。

产物：

- `outputs/real-convert/cart-split-demo3/report.json`
- `outputs/real-convert/cart-split-demo3/plan.json`
- `outputs/real-convert/cart-split-demo3/target/src/chunk_0002.cj`（Cart 骨架）
- `outputs/real-convert/cart-split-demo3/target/src/chunk_0003.cj`（`extend Cart`）
