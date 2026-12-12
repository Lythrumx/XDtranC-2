# XDtranC 双线并行任务拆分

版本：2026-12-03
适用仓库：https://github.com/Lythrumx/XDtranC-2

## 1. 拆分依据：当前真实基线

来自 `outputs/benchmark/convert-full`（2026-12-03，`repair_rounds=0`）：

| 指标 | 当前值 | 说明 |
| --- | --- | --- |
| 样本数 | 20 | `benchmark/cases` |
| C++ 自检 | 20/20 | 样本本身可编译可运行 |
| S0 `cjpm build` | 18/20 | 16、17 编译失败 |
| S1 stdout 一致 | 17/20 | 08 编译通过但输出不一致 |
| 首轮转换通过率 | 85% | 17/20 |
| 测试证据 | **无效** | `report.tests` 只记录 `cjpm test` 退出码，实际 `TOTAL: 0` |
| 正式验收指标 | 未计算 | `formal_acceptance=false`，`test_failure_rate=null` |

> 状态更新（2026-12-12）：`outputs/benchmark/convert-current` 已复跑为 C++ 20/20、S0 20/20、S1 20/20，旧 17/20 归因保留作回归历史。正式验收仍需真实库 S1 与五库授权。

已定位的三个失败：

| 用例 | 阶段 | 根因 | 修复方向 |
| --- | --- | --- | --- |
| `08_template_max` | S1 输出不一致 | 仓颉 `println(Float64)` 固定 6 位小数，C++ 默认 6 位有效数字 | 浮点输出格式化规则 |
| `16_set_unique` | S0 编译失败 | 生成了 `ArrayList.append`，仓颉应为 `add`/`insert` | 集合 API 规则 |
| `17_shared_ptr_poly` | S0 编译失败 | 基类函数缺少 `public open`，派生类无法 `override` | 继承覆盖规则 |

因此本轮只拆两件事：**把 3 个失败收敛**、**把测试证据做实**。Linux/CI 不在本轮，避免两条线同时改 `desktop/`。

## 2. 拆分原则

1. **按目录所有权切，不按功能切**：每条线只写自己拥有的文件，跨线改动先提 issue。
2. **接口冻结**：`engine.py` 的 CLI 参数和 `report.json` 顶层字段由 A 线维护；B 线只读，不新增、不改名。
3. **产物即接口**：B 线消费 A 线产出的 `outputs/benchmark/convert-full`，不重新调用模型。
4. **不伪造通过**：未运行 = `missing` 或 `blocked`，永远不算 `passed`。

## 3. 线 A（你）：转换失败收敛与 S0/S1 基线

目标：维持 `convert-current` 的 C++/S0/S1 20/20，并把验证推进到真实库 S1。

> 2026-12-12 状态：08/16/17 已修复，`convert-current` 四态为 20 passed / 0 failed；A1–A6 已完成。下一阶段的主要阻塞是五库审批 `PENDING` 与真实库 driver。

| 编号 | 任务 | 产出 | 涉及文件 | 验收 |
| --- | --- | --- | --- | --- |
| A1 | 修 `08_template_max` 浮点输出 | 提示词/生成规则，S1 输出为 `7 2.5` | `xdtranc/engine.py` | 单例复跑 stdout 完全一致 |
| A2 | 修 `16_set_unique` 集合 API | 生成/修复规则固定 `ArrayList.add` | `xdtranc/engine.py` | S0 编译通过 |
| A3 | 修 `17_shared_ptr_poly` 继承覆盖 | `virtual`/override 映射为 `public open func` | `xdtranc/engine.py` | S0 编译通过 |
| A4 | 补回归单测 | 3 条规则的单测 | `xdtranc/tests/test_engine.py` | `python -m unittest` 通过 |
| A5 | 全量复跑并留档 | 新的 `convert-full` 结果与失败归因 | `outputs/benchmark/convert-full/**`、`benchmark/config.convert.json` | 20 例逐例有 S0/S1 结论 |
| A6 | 更新根 README 基线数字 | 仅写真实结果 | `README.md` | 数字与 `results.json` 一致 |

A 线不修改：`benchmark/run.py`、`benchmark/pairs/**`、`xdtranc/validation/**`、`desktop/**`。

## 4. 线 B（对方）：配对测试与验收指标（P0-5）

目标：把“`cjpm test` 退出码 0”升级为“C++ 与仓颉同输入、同输出”的配对验证，产出四态与可复算失败率。

| 编号 | 任务 | 产出 | 涉及文件 | 验收标准 | 前置 |
| --- | --- | --- | --- | --- | --- |
| B1 | 验证数据模型与注册表 | `CaseSpec`、`CaseResult`、注册表加载 | `xdtranc/validation/models.py`、`registry.py`（新增） | 能从 `case.json` + `report.json` 构建 20 个条目；有单测 | 无 |
| B2 | 配对运行器 | 运行仓颉 target 与 C++ 基线，支持 stdin/argv/timeout | `xdtranc/validation/runner.py`（新增） | 剥离 ANSI 和 `cjpm run finished` 后比较 stdout/退出码；超时=blocked | 有 convert 产物 |
| B3 | 指标计算 | `test_failure_rate`、四态计数、聚合 | `xdtranc/validation/metrics.py`（新增） | `failed/(passed+failed)`，分母 0 返回 null；missing/blocked 不进分母 | B1 |
| B4 | 报告生成 | `validation-report.json` + `.md` | `xdtranc/validation/report.py`（新增） | 逐例状态、原因、原始 stdout/exit；汇总与 `results.json` 可交叉核对 | B2/B3 |
| B5 | 接入 benchmark 运行器 | `--validation` 开关，保持原输出兼容 | `benchmark/run.py` | 不加开关时行为不变；加开关后生成验证报告 | B4 |
| B6 | 20 例配对定义 | 每例的 stdin/argv/expected/timeout | `benchmark/pairs/**`（新增，或扩展 `case.json` 并向后兼容） | 20 例均有定义或显式 `missing` 原因 | B5 |
| B7 | 文档与测试 | 指标口径说明 + 单测 | `docs/acceptance-metrics.md`、`xdtranc/validation/tests/**` | 口径可手工复算；`unittest` 全绿 | B1-B6 |

B 线不修改：`xdtranc/engine.py`、`xdtranc/tests/test_engine.py`、`outputs/benchmark/convert-full/**`、`README.md`、`desktop/**`。

### B 线的离线开发输入

为了让 B 不依赖模型密钥就能开工，仓库提供 3 个真实转换产物作为夹具：

```text
benchmark/fixtures/convert-smoke/_work/cases/
  01_sum_loop/target/ + report.json
  05_class_inherit/target/ + report.json
  20_multi_file/target/ + report.json
```

B 用它们端到端跑通 runner 和报告，再等 A 的 `convert-full` 产物做 20 例联调。夹具只含生成的 `target` 与报告，不含可执行文件和密钥。

## 5. 文件所有权矩阵

| 路径 | A 线 | B 线 | 规则 |
| --- | --- | --- | --- |
| `xdtranc/engine.py` | 写 | 只读 | B 需要新字段时提 issue，由 A 加 |
| `xdtranc/tests/test_engine.py` | 写 | 只读 | |
| `benchmark/config.convert.json` | 写 | 只读 | |
| `benchmark/run.py` | 只读 | 写 | A 只调用，不改 |
| `benchmark/cases/**/case.json` | 只读 | 写（仅增量字段） | 新字段必须可选、向后兼容 |
| `benchmark/pairs/**` | 禁入 | 写 | 新增目录 |
| `xdtranc/validation/**` | 禁入 | 写 | 新增目录 |
| `outputs/benchmark/convert-full/**` | 写 | 只读 | A 产出，B 消费 |
| `docs/acceptance-metrics.md` | 只读 | 写 | |
| `README.md` | 写 | 只读 | 基线数字只由 A 更新 |
| `desktop/**` | 禁入 | 禁入 | 本轮不动 |
| `real-projects/**` | 禁入 | 禁入 | 真实项目源码，已加入 `.gitignore`，不得上传/外发 |

## 6. 共享接口契约（冻结）

`report.json` 顶层字段（B 只能读）：

```text
mode, status, source_lines, chunk_count, compile, tests,
compile_error_line_ratio, test_failure_rate, formal_acceptance,
unsupported, snapshots, limitations, target_lines
```

`case.json` 现有字段（B 可增量扩展，但不可改名）：

```text
id, title, level, features, sources, include_dirs, expected, argv
```

B 新增字段建议：`stdin`、`timeout_seconds`、`blocked_reason`。全部可选，缺省时按现有行为处理。

生成产物约定：

```text
outputs/<run>/target/src/*.cj      # 仓颉源码
outputs/<run>/target/cjpm.toml     # 构建配置
outputs/<run>/report.json          # engine 报告
```

四态定义：

| 状态 | 含义 | 是否计入分母 |
| --- | --- | --- |
| `passed` | 实际运行且 stdout/退出码一致 | 是 |
| `failed` | 实际运行但不一致 | 是 |
| `missing` | 没有配对定义或没有生成产物 | 否 |
| `blocked` | 工具缺失、超时、构建阻断，无法判定 | 否 |

## 7. 分支与合并

| 线 | 分支 | 合并目标 |
| --- | --- | --- |
| A | `feat/convert-quality` | `main` |
| B | `feat/validation-pipeline` | `main` |

- 双方都从最新的 `origin/main` 切分支。
- 先合并的一方合并后，另一方先 `git rebase origin/main` 再提 PR。
- PR 描述必须包含：改了什么、跑了什么命令、真实输出摘要、未完成项。
- 禁止在 PR 中提交 `outputs/desktop-runs`、`node_modules`、密钥或真实源码授权范围外的内容。

## 8. 联调节奏

1. **B 先行**：用 `outputs/benchmark/convert-smoke` 的 3 例产物开发 runner 和报告，不依赖 A。
2. **A 产出**：完成 A1-A5 后，把新的 `convert-full` 结果推到 A 分支。
3. **B 全量**：B 拉取 A 的产物，跑 20 例验证，双方核对同一份 `validation-report.json`。
4. **合并顺序**：A 先合（引擎与基线稳定），B rebase 后合（验证器依赖稳定产物）。

## 9. 风险与边界

- B 若没有仓颉 SDK，不得把任何用例标为 `passed`；用 fake 可执行文件只能验证 runner 逻辑，真实用例标 `blocked` 并写明原因。
- A 修复 08 时若改变浮点格式，会影响其他用例输出，必须全量复跑，不能只跑单例。
- 任何一方都不得把 `formal_acceptance` 改为 `true`；五库授权和课题方口径未完成前，它必须保持 `false`。
- `real-projects/` 下的真实源码只在本地使用，B 线不读取、不引用、不复制其中任何路径或符号；如确需真实库联调，由 A 在获授权后提供脱敏产物。
