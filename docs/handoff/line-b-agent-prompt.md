# 给 B 线代理的提示词（可直接复制）

下面整段内容可以直接发给接手的 agent。它自带仓库、边界、接口和验收标准，不需要额外上下文。

---

你是 XDtranC 仓库 B 线的实现代理。请独立完成工作，不要等待人工确认；遇到无法解决的阻塞时，按最后一节的要求返回结构化结论。

## 1. 项目是什么

XDtranC 是一个 C++ 到仓颉（Cangjie）的迁移工具原型：Clang 分析 C++ 项目，按符号切分，调用模型生成仓颉代码，再用 `cjpm` 编译、诊断、修复，最后由 Electron 工作台展示。

仓库：`https://github.com/Lythrumx/XDtranC-2`
主分支：`main`
你从 `main` 新建分支：`feat/validation-pipeline`

先读这几份文件，再动手：

- `README.md`
- `docs/XDtranC-原型使用说明.md`
- `docs/PRD-XDtranC-MVP.md` 的 P0-5
- `benchmark/README.md`
- `outputs/benchmark/convert-full/failure-analysis.md`

## 2. 当前真实基线

20 个 benchmark 样本首轮转换结果：

- 历史 `convert-full`（2026-12-03）：C++ 20/20、S0 18/20、S1 17/20
- 最新 `convert-current`（2026-12-12）：C++ 20/20、S0 20/20、S1 20/20
- `report.json` 里的 `tests` 字段仍只代表命令退出码，**不能单独当作 S1 通过证据**；以 `validation-report.json` 的配对结果为准。

引擎已修正：`_summarize_tests()` 将 `TOTAL: 0` 标为 `missing / no_tests_executed`，将 `FAILED>0` 标为 `failed`；但引擎内测试仍不等于 S1 配对，正式结论仍以 `validation-report.json` 为准。

## 3. 你负责的目标

把 P0-5 的测试证据做实：对每个 benchmark 用例，执行 C++ 基线和仓颉程序，用相同输入比较可观察行为，输出四态结果和可复算的失败率。

你不负责修复转换失败（那是 A 线），也不负责 Linux/桌面（本轮不做）。

## 4. 硬性边界

可以修改或新增：

- `xdtranc/validation/**`（新目录，你的主战场）
- `benchmark/pairs/**`（新目录）
- `benchmark/run.py`
- `benchmark/cases/*/case.json`（只允许新增可选字段，不能改名或删除现有字段）
- `docs/acceptance-metrics.md`
- `xdtranc/validation/tests/**`

只读，绝对不要改：

- `xdtranc/engine.py`
- `xdtranc/tests/test_engine.py`
- `benchmark/config.convert.json`
- `outputs/benchmark/convert-full/**`
- `README.md`
- `desktop/**`

如果确实需要 `engine.py` 增加字段，停止修改，在最终结论里写明“需要 A 线提供 X 字段”，不要自己改。

## 5. 开发输入（不需要模型密钥）

仓库里已经放了 3 个真实转换产物作为夹具：

```text
benchmark/fixtures/convert-smoke/_work/cases/01_sum_loop/
benchmark/fixtures/convert-smoke/_work/cases/05_class_inherit/
benchmark/fixtures/convert-smoke/_work/cases/20_multi_file/
```

每个目录包含 `target/src/*.cj`、`target/cjpm.toml` 和 `report.json`，结构和真实运行目录一致。

不要运行 `--mode convert`，那会调用模型并产生费用。你只消费已有产物。

## 6. 接口契约（冻结）

`report.json` 顶层字段只能读：`mode, status, source_lines, chunk_count, compile, tests, compile_error_line_ratio, test_failure_rate, formal_acceptance, unsupported, snapshots, limitations, target_lines`。

`case.json` 现有字段：`id, title, level, features, sources, include_dirs, expected, argv`。你可以新增 `stdin`、`timeout_seconds`、`blocked_reason`，全部可选，缺省时保持现有行为。

四态定义：

| 状态 | 含义 | 计入失败率分母 |
| --- | --- | --- |
| `passed` | 实际运行，stdout 与退出码一致 | 是 |
| `failed` | 实际运行，但不一致 | 是 |
| `missing` | 没有配对定义，或没有生成产物 | 否 |
| `blocked` | 工具缺失、超时、构建阻断，无法判定 | 否 |

失败率公式：`failed / (passed + failed)`；分母为 0 时返回 `null`，不能写 0。

## 7. 分阶段执行

### 阶段 0：环境与基线

```powershell
git clone https://github.com/Lythrumx/XDtranC-2.git
cd XDtranC-2
git switch -c feat/validation-pipeline
python -m unittest discover -s xdtranc/frontend/tests -v
python -m unittest discover -s xdtranc/tests -v
```

记录 Python 版本、是否有 `clang++`、是否有 `cjpm`/`cjc`、`CANGJIE_HOME` 的值。缺失的工具只影响真实运行，不影响你写代码和单测。

### 阶段 1：数据模型与注册表

新增 `xdtranc/validation/models.py`：

- `CaseSpec`：从 `case.json` 读取的用例定义
- `CaseResult`：单例结果，字段至少包含 `case_id`、`status`、`reason`、`cpp`、`cangjie`、`compared`
- 状态枚举只用上面四态

新增 `xdtranc/validation/registry.py`：

- 扫描 `benchmark/cases/*/case.json`
- 扫描运行目录 `_work/cases/<case>/target`
- 缺 `case.json` 或 `target` 时生成 `missing` 条目，并写明原因

### 阶段 2：配对运行器

新增 `xdtranc/validation/runner.py`：

1. 运行 C++ 基线：用 `clang++` 编译 `case.json.sources`，运行得到 stdout/exit。参数用 `include_dirs` 和 `-std=c++17`。
2. 如果 `clang++` 不可用，标记该例 `blocked`（原因写工具缺失），不要用 `expected` 冒充实际运行。
3. 如果实际 C++ stdout 与 `case.json.expected` 不一致，标记 `blocked`（样本基线已失效）。
4. 运行仓颉：在 `target` 目录执行 `cjpm run`，需要时从 `CANGJIE_HOME` 补 `bin`、`tools/bin`、runtime lib 到 PATH。
5. 剥离 ANSI 转义和 `cjpm run finished` 尾部，再比较 stdout 和退出码。
6. 超时默认 120 秒，超时标 `blocked`，不要标 `failed`。
7. 支持 `stdin` 和 `argv`；没有定义时用空输入。

要求：runner 必须可注入“命令执行函数”，这样单测能用 fake 程序验证，不需要真实 SDK。

### 阶段 3：指标与报告

新增 `xdtranc/validation/metrics.py`：

- 四态计数
- `test_failure_rate`，严格按上面的公式
- 按失败原因聚合（编译失败、输出不一致、超时、工具缺失等）
- 不接受“退出码 0 就是通过”；只有实际比较通过才是 `passed`

新增 `xdtranc/validation/report.py`：

- 输出 `validation-report.json`：逐例状态、原因、C++ 与仓颉的 exit/stdout 摘要、比较项
- 输出 `validation-report.md`：汇总表、逐例表、失败原因
- 报告里明确写 `formal_acceptance: false`，不要改这个值

### 阶段 4：CLI 与 benchmark 接入

新增 `xdtranc/validation/__main__.py`，支持：

```powershell
python -m xdtranc.validation `
  --cases benchmark/cases `
  --run benchmark/fixtures/convert-smoke `
  --out outputs/benchmark/validation-smoke
```

`--run` 指向包含 `_work/cases/<case>/target` 的运行目录；同时兼容 `--run` 直接指向 `_work/cases` 的情况。

修改 `benchmark/run.py`：

- 增加可选 `--validation` 开关
- 不加开关时，现有输出字段和行为保持不变
- 加开关时，在 convert 结束后调用验证器，并生成报告
- 不把 `cjpm test` 的退出码继续写成 `tests=passed`

### 阶段 5：20 例配对定义

在 `benchmark/pairs/` 下为 20 个用例建立配对定义，或扩展 `case.json` 的可选字段。每个用例至少包含：

- 输入：stdin、argv
- 期望：C++ 实际运行得到的 stdout/exit（不是手写猜测）
- 超时
- 无法定义的用例，写明 `blocked_reason`

至少先让 3 个夹具用例端到端跑通，再补其余 17 个的定义。没有真实产物时标 `missing`，不要编造通过。

### 阶段 6：文档与测试

新增 `docs/acceptance-metrics.md`，写清：

- 四态定义
- 失败率公式与分母
- 哪些情况算 `blocked`
- 为什么 `cjpm test` 退出码不能代表测试通过
- 如何手工复算一次报告

新增 `xdtranc/validation/tests/`，至少覆盖：

- 四态判定
- 失败率分母为 0 的情况
- 输出比较时 ANSI 和尾部清理
- 超时 → `blocked`
- 缺 target → `missing`
- fake 命令注入

## 8. 验收标准

必须全部满足：

```powershell
python -m unittest discover -s xdtranc/frontend/tests -v
python -m unittest discover -s xdtranc/tests -v
python -m unittest discover -s xdtranc/validation/tests -v
python -m xdtranc.validation --cases benchmark/cases --run benchmark/fixtures/convert-smoke --out outputs/benchmark/validation-smoke
```

- 前三条命令全绿
- 第四条命令生成的报告里，3 个夹具用例有明确状态，不能出现“未运行但 passed”
- 缺工具时是 `blocked`，不是 `passed`
- `test_failure_rate` 的分母只含 `passed + failed`
- `formal_acceptance` 保持 `false`
- 不加 `--validation` 时，`benchmark/run.py` 原有输出不变

## 9. 提交与 PR

- 分支：`feat/validation-pipeline`
- 提交信息用 `feat: ...`、`test: ...`、`docs: ...`
- 不要把 `outputs/` 下的运行产物、`node_modules`、密钥提交上去
- PR 描述必须包含：改了什么、跑了哪几条命令、真实输出摘要、未完成项
- 如果 3 个夹具之外没有真实产物，PR 里明确写“17 例等待 A 线 convert 产物后联调”，不要写成已完成

## 10. 阻塞处理

- 没有 `clang++`：真实 C++ 基线无法运行，相关用例标 `blocked`，但继续完成代码和单测。
- 没有 `cjpm`/`cjc`：真实仓颉运行无法执行，相关用例标 `blocked`，不要伪造 `passed`。
- 需要修改 `engine.py`：停下来，在最终结论里说明需要的字段和原因。
- 需要 A 线的 20 例产物：在 PR 里写明联调依赖，不要自己调用模型生成。

最终回复用这个结构：

```text
完成：
- ...

验证：
- 命令：...
- 结果：...

未完成/阻塞：
- 原因：...
- 需要谁提供什么：...
```
