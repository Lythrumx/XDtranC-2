# tinyxml2 真实库 S0 报告（2026-12-04）

## 输入

- 源码：`real-projects/tinyxml2`，官方仓库 commit `8224e42`，zlib 许可
- 配置：`benchmark/config.tinyxml2.json`
- 批准：`DEV-PUBLIC-TINYXML2-20261203`（public-source-dev，`formal_acceptance=false`）
- 产物：`outputs/real-convert/tinyxml2-lib-convert-fix2`（被 gitignore，不提交）

## 结果

| 指标 | 值 |
| --- | --- |
| 源文件行数 | 8386 |
| 分片数 | 32 |
| 生成目标行数 | 2753 |
| 编译 | **failed** |
| cjc 错误数 | 242（全量输出 259 条） |
| 去重错误行数 | 229 |
| S0 编译错误行占比 | **229 / 2753 = 8.32%** |
| S1 运行验证 | 未测（编译失败） |
| `formal_acceptance` | false |

测量方式：把 target 复制到 ASCII 路径（cjpm/cjc 无法处理含中文的路径），执行
`cjc -p src --error-count-limit all`，解析 `文件:行:列` 后按行去重，再除以 `report.json`
的 `target_lines`。

## 根因

分片边界切在类体内部，导致类型定义缺失：

- `tinyxml2.h` 的 `StrPair`（chunk 22）、`XMLDocument`（chunk 24）、`XMLPrinter`（chunk 27）
  起始行落在 `class` 体内，模型只生成了 `extend X { ... }`，没有生成 `class X` 头。
- chunk 23 生成的 `XMLNode` 又引用 `XMLDocument`/`StrPair`/`MemPool`，形成连锁
  `undeclared type name`。

错误分布集中在：`chunk_0019` 53、`chunk_0003` 46、`chunk_0023` 32、`chunk_0024` 23、
`chunk_0013` 21。

## 结论

- 8.32% 低于 PRD 的 15%，但这是**编译失败状态下的错误行占比**，不能写成“达标”；
  编译未通过，S1 无法测量，正式验收仍为 false。
- 下一步应修分片边界：若 chunk 起点落在类体内，向前扩展到 `class` 头；或在 chunk
  契约中显式注入被引用类型的定义外壳。修完后重跑，再计算 S0 与 S1。
