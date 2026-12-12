# 配对验证与验收指标口径

版本：2026-12-03
适用：`xdtranc/validation`、`benchmark/pairs`、`benchmark/run.py --validation`

## 1. 为什么需要配对验证

原基线把 `cjpm test` 的退出码直接写成 `tests=passed`。但生成项目里并没有测试用例：
`cjpm test` 输出 `TOTAL: 0`，退出码仍是 0。这是“未运行算通过”，不能作为验收证据。

配对验证把口径改成：**同一份输入，C++ 基线程序与生成的仓颉程序都实际运行，stdout 和退出码一致才算 `passed`。**

## 2. 四态定义

| 状态 | 含义 | 计入失败率分母 |
| --- | --- | --- |
| `passed` | C++ 与仓颉都实际运行，stdout 与退出码都一致 | 是 |
| `failed` | 两者都实际运行，但 stdout 或退出码不一致 | 是 |
| `missing` | 没有生成产物（缺 `target/src`），或没有配对定义 | 否 |
| `blocked` | 工具缺失、超时、构建阻断、C++ 基线失效，无法判定 | 否 |

硬性规则：

- 没有实际运行并比较通过的一律不写 `passed`。
- `missing` / `blocked` 不计入分母。
- `formal_acceptance` 永远保持 `false`，直到完成五库授权和课题方口径。

## 3. 失败率公式

```text
test_failure_rate = failed / (passed + failed)
```

- 分母只含 `passed + failed`。
- 分母为 0 时输出 `null`，不能写 0。
- 报告同时给出四态计数和按原因聚合，便于区分“转换失败”和“无法判定”。

## 4. 什么情况算 `blocked`

- `tool_missing:clang++`：找不到 C++ 编译器。
- `tool_missing:cjpm`：找不到仓颉 SDK 的 `cjpm`。
- `cpp_compile_timeout` / `cpp_run_timeout`：C++ 基线超时。
- `cpp_compile_failed` / `cpp_baseline_invalid` / `cpp_baseline_mismatch`：C++ 基线本身失效。
  这时不能用 `case.json.expected` 冒充实际运行。
- `build_failed`：生成的仓颉 target 构建失败，无法进入运行比较。
- `build_timeout` / `run_timeout`：仓颉构建或运行超时。
- `declared_blocked:<reason>`：配对定义里显式声明无法判定。

其中 `build_failed` 说明转换产物有问题，但验证器不能据此判定“行为不一致”，因此不计入 `failed`。
转换质量问题应在 A 线的 S0/S1 指标里单独跟踪。

## 5. 运行方式

```powershell
# 只跑验证（消费已有 convert 产物）
python -m xdtranc.validation `
  --cases benchmark/cases `
  --run outputs/benchmark/convert-full `
  --out outputs/benchmark/validation-full

# 3 例离线夹具（无需模型端点）
python -m xdtranc.validation `
  --cases benchmark/cases `
  --run benchmark/fixtures/convert-smoke `
  --out outputs/benchmark/validation-smoke

# 20 例离线夹具（A 线 convert 产物的冻结副本）
python -m xdtranc.validation `
  --cases benchmark/cases `
  --run benchmark/fixtures/convert-full `
  --out outputs/benchmark/validation-fixtures-full
```

`--run` 支持两种形式：

- 运行目录：`<run>/_work/cases/<id>/target`
- 直接指向 cases 目录：`<cases>/<id>/target`

`benchmark/run.py` 增加可选开关：

```powershell
python benchmark/run.py --mode convert --config benchmark/config.convert.json --validation
```

- 不加 `--validation` 时，原有输出字段和行为不变。
- 加开关后，在运行目录下额外生成 `validation-report.json` 和 `validation-report.md`。
- 指定 `--case` 时只验证这些用例。

## 6. 如何手工复算一次报告

以 `08_template_max` 为例：

1. 在 `benchmark/cases/08_template_max` 用 `clang++ -std=c++17 -O2 main.cpp -o main.exe` 编译并运行，
   得到 stdout `7 2.5`，与 `case.json.expected` 一致。
2. 在 `outputs/benchmark/convert-full/_work/cases/08_template_max/target` 执行 `cjpm run`，
   得到 stdout `7 2.500000`。
3. 两者的规范化 stdout 不一致（ANSI 和 `cjpm run finished` 尾部已剥离），
   因此该例是 `failed`，原因 `output_mismatch`，计入分母。

再以 `16_set_unique` 为例：

1. C++ 基线通过。
2. 仓颉 target 执行 `cjpm build` 失败：`'append' is not a member of class 'ArrayList<Int64>'`。
3. 因为没有进入运行比较，该例是 `blocked`，原因 `build_failed`，不计入分母。

## 7. 当前基线（2026-12-03）

### 7.1 离线夹具复算（旧 convert 产物，含 3 个已知失败）

命令：

```powershell
python -m xdtranc.validation --cases benchmark/cases --run benchmark/fixtures/convert-full --out outputs/benchmark/validation-fixtures-full
```

| 状态 | 数量 |
| --- | --- |
| passed | 17 |
| failed | 1 |
| missing | 0 |
| blocked | 2 |
| total | 20 |

- 失败率分母：18
- `test_failure_rate`：0.0556
- `formal_acceptance`：false

失败明细：

- `08_template_max`：`failed / output_mismatch`，期望 `7 2.5`，实际 `7 2.500000`。
- `16_set_unique`：`blocked / build_failed`，`ArrayList.append` 不存在。
- `17_shared_ptr_poly`：`blocked / build_failed`，基类函数缺少 `public open`。

这组夹具刻意保留失败产物，用于回归验证“验证器能识别失败”，不是当前转换质量。

### 7.2 引擎更新后的全量真实联调

命令：

```powershell
python benchmark/run.py --mode convert --config benchmark/config.convert.json --validation --out outputs/benchmark/convert-full-joint
```

结果：

| 指标 | 结果 |
| --- | --- |
| C++ 自检 | 20/20 |
| S0 `cjpm build` | 20/20 |
| S1 stdout 一致 | 20/20 |
| 配对 passed | 20 |
| 配对 failed | 0 |
| 配对 missing | 0 |
| 配对 blocked | 0 |
| 失败率分母 | 20 |
| `test_failure_rate` | 0.0 |

### 7.3 2026-12-12 当前复跑

命令：

```powershell
python benchmark/run.py --mode convert --config benchmark/config.convert.json --out outputs/benchmark/convert-current --timeout 300
python -m xdtranc.validation --cases benchmark/cases --run outputs/benchmark/convert-current --out outputs/benchmark/convert-current --timeout 300
```

结果：C++ 20/20、S0 20/20、S1 20/20；四态为 **20 passed / 0 failed / 0 missing / 0 blocked**，`test_failure_rate=0.0`，`formal_acceptance=false`（微基准不是五库正式验收）。

证据：[summary.md](../outputs/benchmark/convert-current/summary.md)、[validation-report.md](../outputs/benchmark/convert-current/validation-report.md)。

旧基线的三个失败已由引擎侧修复：

- `08_template_max`：生成代码显式格式化为 `7 2.5`。
- `16_set_unique`：改为手写插入排序去重，不再使用 `ArrayList.append`。
- `17_shared_ptr_poly`：基类生成 `public open func id()`。

`formal_acceptance` 仍为 `false`：这只说明 20 个 benchmark 样本的配对行为一致，
不代表五库授权和课题方验收已经完成。

## 8. 产物与边界

- 报告：`validation-report.json`（机器可读）、`validation-report.md`（人工核对）。
- 离线夹具：`benchmark/fixtures/convert-full/_work/cases/**/target`，共 20 例，
  只含生成源码、`cjpm.toml` 和 `report.json`，不含可执行文件或密钥。
- 本目录不修改 `xdtranc/engine.py`、`README.md`、`outputs/benchmark/convert-full/**`。
- Windows 下 `cjpm` 1.0.6 无法处理非 ASCII 路径，验证器会自动把 target 复制到
  ASCII 临时目录构建，并把日志路径回写为原始 target 路径。

## 9. 2026-12-12 引擎归一化后的全量回归

命令：

```powershell
python benchmark/run.py --mode convert --config benchmark/config.convert.json --validation --out outputs/benchmark/convert-current-20261212 --timeout 300
```

首次结果：20 例中 `17 passed / 3 failed`。失败 3 例为 `01_sum_loop`、`02_vector_stats`、
`03_string_reverse`，原因 `output_and_exit_mismatch`，根因是
`URLError: <urlopen error [WinError 10060]>`（Provider 连接超时），转换阶段没有产出
`.cj` 文件，不是语义回归。

复跑失败 3 例：

```powershell
python benchmark/run.py --mode convert --config benchmark/config.convert.json --validation --out outputs/benchmark/convert-current-20261212-retry3 --timeout 300 --case 01_sum_loop --case 02_vector_stats --case 03_string_reverse
```

复跑结果：`3 passed / 0 failed`，`test_failure_rate = 0.0`。

合并口径：17 + 3 = **20 passed / 0 failed**，确认 2026-12-12 的确定性归一化
（枚举生成、继承 `open`/可见性/缺失基类方法、`std.ffi` 剥离、`const` 归一为 `let`）
未引入行为回归。

产物：

- `outputs/benchmark/convert-current-20261212/`：首次全量结果（保留 17/20 与网络失败明细）
- `outputs/benchmark/convert-current-20261212-retry3/`：失败 3 例复跑结果
- `outputs/benchmark/convert-current/`：引擎归一化改动前的历史 20/20 基线

注意：首次的 `17 passed / 3 failed` 记录必须保留原始样貌，用于说明验证器能识别真实失败；
不要手工改写成 20/20。
