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
```

C++ 自检会编译每个样本、运行并比对 `case.json` 的 `expected`，确保样本本身有效。

convert 模式的 S1 判定：

1. `cjpm build` 通过（S0）
2. `cjpm run` 执行生成的程序
3. 剥离 ANSI 和 `cjpm run finished` 尾部后，stdout 与 `case.json.expected` 完全一致

`benchmark/config.convert.json` 使用 `repair_rounds: 0`，测的是首轮转换，不含自动修复。

如果 shell 的 PATH 没有 Cangjie SDK，runner 会自动尝试 `D:\Cangjie\1.0.6\cangjie`，并把 `bin`、`tools/bin` 和 runtime lib 目录加入子进程 PATH；也可以通过 `CANGJIE_HOME` 指定其他安装位置。

## 产物

- `summary.md`：汇总、逐例表格、失败详情
- `results.csv` / `results.json`：机器可读结果
- `_work/`：每个 case 的 `plan.json`、`report.json` 和临时可执行文件（不作为交付物展示）

## 当前基线

| 运行 | 样本 | C++ 自检 | S0 编译 | S1 输出 |
| --- | --- | --- | --- | --- |
| `baseline` | 20 | 20/20 | - | - |
| `convert-smoke` | 3 | 3/3 | 3/3 | 3/3 |

`convert-smoke` 覆盖：

- `01_sum_loop`：基础循环，13.8 秒
- `05_class_inherit`：类继承/虚函数，18.6 秒
- `20_multi_file`：多文件调用，15.7 秒（3 个片段）

`analyze` 只验证解析与切分，不代表转换成功率。下一步是把 convert 扩到全部 20 个样本，形成完整的 S0/S1 基线，并按失败类别统计。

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
