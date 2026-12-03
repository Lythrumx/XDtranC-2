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
| `failed` | 两者实际运行不一致，或生成 target 构建失败/运行错误；属于可判定的转换失败 | 是 |
| `missing` | 没有生成产物（缺 `target/src`），或没有配对定义 | 否 |
| `blocked` | 仅限工具缺失、构建/运行超时、C++ 基线本身失效，无法判定 | 否 |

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

## 4. 什么情况算 `blocked` / `failed`

`blocked` 只留给“验证器自己无法判定”的情况：

- `tool_missing:clang++`：找不到 C++ 编译器。
- `tool_missing:cjpm`：找不到仓颉 SDK 的 `cjpm`。
- `cpp_compile_timeout` / `cpp_run_timeout`：C++ 基线超时。
- `cpp_compile_failed` / `cpp_baseline_invalid` / `cpp_baseline_mismatch`：C++ 基线本身失效。
  这时不能用 `case.json.expected` 冒充实际运行。
- `build_timeout` / `run_timeout`：仓颉构建或运行超时。
- `tool_error:cjpm_build`：启动 `cjpm` 本身出错（不是生成的仓颉代码编译错误）。
- `declared_blocked:<reason>`：配对定义里显式声明无法判定。

以下属于可判定的转换失败，必须计入 `failed` 与失败率分母：

- `build_failed`：生成的仓颉 target 构建失败，例如 `append` 不是成员、父类函数未 `open`。
- `run_error`：生成的仓颉 target 无法执行。
- `nonzero_exit` / `output_mismatch` / `output_and_exit_mismatch`：运行结果与 C++ 基线不一致。

构建失败不是“无法判定”，而是“生成代码不可编译”，所以不能算 `blocked`。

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
3. 这是生成代码的编译错误，可判定为转换失败，因此该例是 `failed`，原因 `build_failed`，计入分母。

## 7. 当前基线（2026-12-03）

### 7.1 离线夹具复算（`convert-full` 20 例，2026-12-03）

命令：

```bash
bash scripts/ci/run-validation.sh --cxx <g++> --timeout 300
```

| 状态 | 数量 |
| --- | --- |
| passed | 17 |
| failed | 3 |
| missing | 0 |
| blocked | 0 |
| total | 20 |

- 失败率分母：20
- `test_failure_rate`：**0.15**
- `formal_acceptance`：false

失败明细：

- `08_template_max`：`failed / output_mismatch`，期望 `7 2.5`，实际 `7 2.500000`。
- `16_set_unique`：`failed / build_failed`，`ArrayList.append` 不是 Cangjie 1.0.6 成员。
- `17_shared_ptr_poly`：`failed / build_failed`，父类 `id()` 未标 `open`，子类 `override` 非法。

**两个指标不要混写：**

| 指标 | 当前值 | 口径 |
| --- | --- | --- |
| P0-5 逐用例失败率 | `3 / 20 = 0.15` | `failed / (passed + failed)`，单位是“用例” |
| PRD 的 15% | 未测（`null`） | S0 编译错误行占比，单位是“代码行” |

`0.15` 与 `15%` 只是数值巧合，不能写成“刚好达标”；S0 错误行占比需要 A 线提供真实 convert 报告后计算。

### 7.2 真实 A1/A3 联调

尚未开始，当前不填造 20/20：

- A1 `tinyxml2-lib-convert` 仍待重跑/产出可用结果。
- A3 `caravan` 来源待确认，保持 `missing`。
- 本节等真实产物到位后再补，不把上面的离线夹具结果当作真实库联调。

`formal_acceptance` 仍为 `false`：离线夹具只验证验证器和判定口径，不代表五库授权或课题方验收完成。

## 8. 产物与边界

- 报告：`validation-report.json`（机器可读）、`validation-report.md`（人工核对）。
- 离线夹具：`benchmark/fixtures/convert-full/_work/cases/**/target`，共 20 例，
  只含生成源码、`cjpm.toml` 和 `report.json`，不含可执行文件或密钥。
- 本目录不修改 `xdtranc/engine.py`、`README.md`、`outputs/benchmark/convert-full/**`。
- Windows 下 `cjpm` 1.0.6 无法处理非 ASCII 路径，验证器会自动把 target 复制到
  ASCII 临时目录构建，并把日志路径回写为原始 target 路径。
