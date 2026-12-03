# convert-smoke 夹具

这 3 个用例（`01_sum_loop`、`05_class_inherit`、`20_multi_file`）提供与真实运行目录一致的目录结构：

```text
_work/cases/<case>/target/{cjpm.toml,src/*.cj}
_work/cases/<case>/report.json
```

它们用于验证 `xdtranc.validation` 的端到端流程，不参与 benchmark 通过率统计。

## 来源说明

仓库当前没有提交这 3 个用例的真实模型转换产物，因此这里的 `target` 是**手写的等价夹具**，不是模型输出，`report.json` 也是占位数据。请勿把它们当作转换质量证据。

真实联调时，用 A 线 `benchmark/run.py --mode convert` 产生的 `_work/cases/**` 覆盖本目录即可；验证器只读取 `target`，不依赖 `report.json`。

## 工具链

本机若没有 `clang++` 或 `cjpm`，这些用例会被标记为 `blocked`（工具缺失），而不是 `passed`。
