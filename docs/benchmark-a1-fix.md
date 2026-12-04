# A 线转换规则修复与 20 例复测（2026-12-04）

## 背景

B 线在 `9452e1e` 上用修正后的四态口径跑 `benchmark/fixtures/convert-full`，结果为
17 passed / 3 failed，`test_failure_rate = 3/20 = 0.15`。三个失败：

| 用例 | 原因 |
| --- | --- |
| `08_template_max` | `output_mismatch`：C++ 输出 `2.5`，仓颉输出 `2.500000` |
| `16_set_unique` | `build_failed`：`ArrayList.append` 不是 Cangjie 1.0.6 成员 |
| `17_shared_ptr_poly` | `build_failed`：父类 `id()` 未标 `open`，子类 `override` 非法 |

## 修复内容

修改 `xdtranc/engine.py` 的片段生成规则：

1. **`open` 修饰符**：原文把 `open` 列为“要避开的仓颉关键字”，模型因此省略了父类方法的
   `open`。现明确：`open` 作为成员修饰符表示可被子类 override，必须保留
   （`public open func id()`）；只有标识符命名冲突时才避让。
2. **集合 API**：`ArrayList` 追加用 `add`（不是 `append`）；`HashMap` 用下标读写
   `map[key]` 和 `contains(key)`，不能用 `put` 或 `containsKey`；`HashSet` 用 `add/contains`。
3. **浮点输出**：要求匹配 C++ `std::cout` 默认格式（最多 6 位有效数字、去掉尾随零）。
   不要让模型直接插值 `Float64`，先定义 `fmtFloat`（`%.6g`）再插值。

## 复测结果

- 生成：`python benchmark/run.py --mode convert --config benchmark/config.convert.json`
- 产物：`outputs/benchmark/a1-fix-final2`（被 gitignore，不提交）
- 配对验证：`python -m xdtranc.validation --cases benchmark/cases --run outputs/benchmark/a1-fix-final2`
- 结果：**20 passed / 0 failed / 0 missing / 0 blocked**，`test_failure_rate = 0`
- `formal_acceptance = false`（合成 benchmark，不是正式验收）

## 说明与限制

- 期间 4router 出现过 `URLError WinError 10060` 连接超时，导致个别用例失败；单例重跑后
  全部通过。最终结果以 `a1-fix-final2` 的连续 20 例为准。
- 20 例全部是合成样例；真实库验收仍需 tinyxml2 等公开开发样本与课题方认可的五库。
- `08` 的 `fmtFloat` 依赖 `snprintf("%.6g")`，与 C++ 默认 6 位有效数字一致；若后续迁移
  到其他浮点格式场景，需要单独补充规则。
