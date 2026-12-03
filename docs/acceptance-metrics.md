# 验收指标：配对验证（P0-5）

本文冻结 `xdtranc.validation` 的判定口径。报告里的每个数字都必须能按这里的公式手工复算。

## 1. 四态定义

| 状态 | 含义 | 计入失败率分母 |
| --- | --- | --- |
| `passed` | C++ 基线与仓颉程序都实际运行，stdout 与退出码一致 | 是 |
| `failed` | 两者都实际运行，但 stdout 或退出码不一致 | 是 |
| `missing` | 没有配对定义，或没有生成产物（`_work/cases/<case>/target`） | 否 |
| `blocked` | 工具缺失、超时、构建阻断，无法判定 | 否 |

判定顺序：

1. 缺 `case.json`、缺 `target`、`target` 缺 `cjpm.toml` 或 `.cj` → `missing`。
2. 用例在 `benchmark/pairs/<id>.json` 里声明 `blocked_reason` → `blocked`。
3. `clang++` 或 `cjpm` 不在 PATH → `blocked`（`tool_missing`）。
4. C++ 编译失败/超时、C++ 运行超时、C++ 实际 stdout 与 `case.json.expected` 不一致 → `blocked`（基线本身失效）。
5. 仓颉构建失败、运行超时、进程非零退出且无 stdout → `blocked`。
6. 仓颉实际运行完成，stdout 和退出码都与 C++ 一致 → `passed`；否则 → `failed`。

关键约束：**没有实际运行就不能是 `passed`**。`expected` 只用于校验样本基线，不能拿来冒充仓颉的运行结果。

## 2. 失败率公式

```text
test_failure_rate = failed / (passed + failed)
```

- 分母只含 `passed + failed`。
- `missing` 和 `blocked` 不进分母。
- 分母为 0 时返回 `null`（JSON `null`），**不能写 0**。
- 报告同时给出 `failure_rate_denominator`，便于核对分母。

示例：

| passed | failed | missing | blocked | 分母 | 失败率 |
| --- | --- | --- | --- | --- | --- |
| 17 | 1 | 2 | 0 | 18 | 0.0556 |
| 0 | 0 | 17 | 3 | 0 | `null` |

## 3. 哪些情况算 blocked

- `clang++` 缺失：无法建立 C++ 基线。
- `cjpm`/`cjc` 缺失：无法运行生成的仓颉程序。
- C++ 编译失败或编译/运行超时。
- C++ 实际输出与 `case.json.expected` 不一致：样本基线已失效，不能拿它判定仓颉。
- 仓颉构建失败（`cjpm run` 报编译错误且没有程序 stdout）。
- 仓颉运行超时（默认 120 秒，可由 `case.json`/pair 的 `timeout_seconds` 覆盖）。
- 用例显式声明 `blocked_reason`（例如需要交互式输入）。

`blocked` 不是失败，也不是通过。它表示“这轮没有证据”，必须在报告里单独列数。

## 4. 为什么 `cjpm test` 退出码不能代表测试通过

转换生成的仓颉项目通常没有测试用例。此时：

```text
cjpm test
TOTAL: 0
exit code: 0
```

退出码为 0 只说明 `cjpm test` 命令本身成功执行，不说明存在任何断言、也不说明程序行为正确。把退出码写成 `tests: passed` 属于“把未运行算通过”。

因此：

- `benchmark/run.py` 只有在 `cjpm test` 输出 `TOTAL: n` 且 `n > 0`、退出码为 0 时才保留 `passed`；
- 解析不到 `TOTAL` 或 `TOTAL: 0` 时写 `unverified`；
- 正式判定只看 `xdtranc.validation` 的配对结果：仓颉程序实际运行并与 C++ 基线比较。

## 5. 如何手工复算一次报告

以 smoke 运行为例：

```powershell
python -m xdtranc.validation `
  --cases benchmark/cases `
  --run benchmark/fixtures/convert-smoke `
  --out outputs/benchmark/validation-smoke
```

然后：

1. 打开 `outputs/benchmark/validation-smoke/validation-report.json`。
2. 统计 `cases[].status` 中 `passed`、`failed`、`missing`、`blocked` 的个数，应与 `summary.statuses` 一致。
3. 计算分母 `passed + failed`，应与 `summary.failure_rate_denominator` 一致。
4. 若分母为 0，`summary.test_failure_rate` 必须是 `null`；否则应等于 `failed / 分母`（保留 4 位小数）。
5. 抽查任一 `passed` 用例：`cases[].cpp.stdout`、`cases[].cangjie.stdout`、两边 `exit_code` 必须真实存在且一致。只有 `exit_code` 没有 stdout 的运行不能算通过。
6. 确认 `formal_acceptance` 始终为 `false`。

也可直接看同目录的 `validation-report.md`：汇总表、逐例表、失败原因聚合与复算说明都在里面。

## 6. 配对定义放哪里

- 现有 `case.json` 字段保持不变：`id, title, level, features, sources, include_dirs, expected, argv`。
- 可选输入放在 `benchmark/pairs/<case-id>.json`：`stdin`、`argv`、`timeout_seconds`、`blocked_reason`。
- pair 缺省时沿用 `case.json` 的现有行为（空 stdin、`case.json.argv`、120 秒）。
- C++ 的期望 stdout/exit 由验证器在运行时从编译出的基线程序采集，不手写猜测。

## 7. 目录与产物

```text
xdtranc/validation/          判定、运行、指标、报告
benchmark/pairs/             20 例输入/超时定义
benchmark/fixtures/          端到端 smoke 夹具（非模型产物）
outputs/benchmark/validation-smoke/
  validation-report.json
  validation-report.md
```

`outputs/` 是运行产物，不提交。`benchmark/fixtures/convert-smoke/README.md` 说明了夹具来源；真实联调时应被 A 线的 convert 产物覆盖。
