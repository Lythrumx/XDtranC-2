# Benchmark v0

20 个可编译、可运行、输出确定的 C++17 样本，用于建立“可比较的基线”，而不是宣称转换成功率。

## 覆盖

| 层级 | 样本 |
| --- | --- |
| 基础 | 循环、vector 统计、字符串反转、map 词频、lambda 排序、枚举、递归、set、二分 |
| 中级 | 类继承/虚函数、unique_ptr/RAII、异常、模板、文件 IO、结构体比较、矩阵、队列/栈、shared_ptr、stringstream |
| 进阶 | 多文件 + 头文件 + 跨文件调用 |

每个 case 目录包含：

- `case.json`：元数据、源文件列表、include 目录、预期 stdout
- 源码文件

## 运行

```powershell
# 默认：C++ 自检 + engine analyze
python benchmark/run.py --out outputs/benchmark/baseline

# 只跑部分样本
python benchmark/run.py --case 05_class_inherit --case 20_multi_file

# 真实转换（需要 Provider 配置，会调用模型）
python benchmark/run.py --mode convert --config <你的引擎配置.json> `
  --out outputs/benchmark/convert-v0

# 转换后执行 C++/仓颉配对验证
python benchmark/run.py --mode convert --config <你的引擎配置.json> --validation

# 只跑配对验证，消费已有产物（不调用模型）
python -m xdtranc.validation --cases benchmark/cases `
  --run outputs/benchmark/convert-full `
  --out outputs/benchmark/validation-full
```

C++ 自检会编译每个样本、运行并比对 `case.json` 的 `expected`，确保样本本身有效。

convert 模式的 S1 判定：

1. `cjpm build` 通过（S0）
2. `cjpm run` 执行生成的程序
3. 剥离 ANSI 和 `cjpm run finished` 尾部后，stdout 与 `case.json.expected` 完全一致

`benchmark/config.convert.json` 使用 `repair_rounds: 0`，测的是首轮转换，不含自动修复。

`--validation` 会额外执行配对验证：C++ 基线程序与生成的仓颉程序使用同一输入，
剥离 ANSI 和 `cjpm run finished` 尾部后比较 stdout 与退出码。
四态、失败率口径和手工复算方式见 `docs/acceptance-metrics.md`。
不加 `--validation` 时，原有输出字段和行为不变。

如果 shell 的 PATH 没有 Cangjie SDK，runner 会自动尝试 `D:\Cangjie\1.0.6\cangjie`，并把 `bin`、`tools/bin` 和 runtime lib 目录加入子进程 PATH；也可以通过 `CANGJIE_HOME` 指定其他安装位置。

## 产物

- `summary.md`：汇总、逐例表格、失败详情
- `results.csv` / `results.json`：机器可读结果
- `validation-report.json` / `validation-report.md`：`--validation` 的配对验证报告
- `_work/`：每个 case 的 `plan.json`、`report.json` 和临时可执行文件（不作为交付物展示）

## 当前基线

| 运行 | 样本 | C++ 自检 | S0 编译 | S1 输出 | 配对验证 |
| --- | --- | --- | --- | --- | --- |
| `baseline` | 20 | 20/20 | - | - | - |
| `convert-smoke` | 3 | 3/3 | 3/3 | 3/3 | 3/3 |
| `convert-full`（旧产物） | 20 | 20/20 | 18/20 | 17/20 | 17 passed / 1 failed / 2 blocked |
| `convert-full-joint`（引擎更新后） | 20 | 20/20 | 20/20 | 20/20 | 20/20 |
| `convert-current`（2026-12-12） | 20 | 20/20 | 20/20 | 20/20 | 20/20 |

`benchmark/fixtures/convert-full/_work/cases/` 是旧 `convert-full` 产物的冻结副本，
只含 `target/src`、`cjpm.toml` 和 `report.json`，用于在没有模型端点时离线复算
17/1/2 的回归结果。`benchmark/fixtures/convert-smoke/` 保留 3 例 smoke 夹具。

`convert-smoke` 覆盖：

- `01_sum_loop`：基础循环，13.8 秒
- `05_class_inherit`：类继承/虚函数，18.6 秒
- `20_multi_file`：多文件调用，15.7 秒（3 个片段）

`analyze` 只验证解析与切分，不代表转换成功率。20 例 convert 已在 `convert-current` 达到 S0/S1 全部通过；下一步是真实库 S1 适配（tinyxml2/caravan）和 Linux 复跑，不再把 20 例微基准当作正式验收结论。

## 新增样本

在 `benchmark/tools/scaffold_cases.py` 的 `CASES` 中追加：

```python
{
    'id': '21_xxx',
    'title': '说明',
    'level': 'basic',
    'features': ['...'],
    'files': {'main.cpp': '...'},
    'sources': ['main.cpp'],
    'include_dirs': [],
    'expected': '...\n',
}
```

然后运行 `python benchmark/tools/scaffold_cases.py`。
