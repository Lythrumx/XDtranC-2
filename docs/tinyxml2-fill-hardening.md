# tinyxml2 填实硬化（fill3 前置）

- 更新时间：2026-12-05
- 基于：`origin/main` 的 `6a8820c`（含 `1a3a5b9` fill-from 与 `5ad1399` 首轮报告）

## 1. 三项改动

| 项 | 改动 |
| --- | --- |
| 输出上限 | `max_output_tokens` 16384 → **32768**；provider 默认值也改为 32768 |
| 大片段 | `chunk_budget` = **8000**，骨架与 fill 使用同一预算切分；超大 `main` 用 14 段语句级 fill 拼回同一个 `.cj`；fill 前检查骨架 chunk 是否齐全 |
| 漂移检查 | 默认 `signature_check: "api"`：只要求**公开函数名 + 参数个数**保留；返回类型、参数名/类型、字段、私有方法可改写；`"strict"` 保留旧的逐行检查 |

改动位置：

- `xdtranc/engine.py`
  - `provider()`：`max_tokens` 默认 32768
  - `run()`：骨架阶段读取 `chunk_budget`
  - `_api_signature_keys()` / `_signature_drift(..., mode)`
  - `_function_body_bounds()` / `_oversized_segments()` / `_segmented_main_fill()`：超大 main 的语句级拆分与拼接
- `benchmark/config.tinyxml2.json`
  - `max_output_tokens: 32768`
  - `chunk_budget: 8000`
  - `signature_check: "api"`

## 2. 重跑顺序

**必须先用 8000 重新生成骨架**，否则旧 48 片段骨架与新的 8000 预算 chunk 对不上：

```bash
python xdtranc/engine.py real-projects/tinyxml2 \
  outputs/real-convert/tinyxml2-skeleton5 \
  --mode convert \
  --config benchmark/config.tinyxml2.json \
  --budget 8000
```

再用同一预算填实：

```bash
python xdtranc/engine.py real-projects/tinyxml2 \
  outputs/real-convert/tinyxml2-fill3 \
  --mode convert \
  --config benchmark/config.tinyxml2.json \
  --budget 8000 \
  --fill-from outputs/real-convert/tinyxml2-skeleton5
```

`chunk_budget` 同时约束骨架与 fill。fill 启动时会检查当前计划需要的 `chunk_XXXX.cj` 是否都在骨架里；缺文件直接报错，不会静默跳过。旧 48 片段骨架与 8000 预算不一致，必须先重新生成。

骨架阶段遇到超大的 `main` 会写入 `main(args: Array<String>): Int64` 的 TODO 占位文件；fill 阶段把它按顶层语句切成 14 段（本机 tinyxml2 实测最大 7,962 字符），逐段调用模型后拼回同一个文件。任一段失败则保留骨架 TODO，并在 `unsupported` 记录 `segmented_main_failed`。

## 3. 预期变化

- 片段数应多于首轮 48；单次整文件重写更小，减少方法被省略。
- 超大 `main` 不再整段调用模型，`fill.segmented` 应为 1、`fill.segments` 为 14（本机实测），最大单段 7,962 字符。
- `signature_drift` 应明显下降：返回类型改写、参数名改写、私有方法删除不再触发回退。
- `fill.todo_remaining` 仍需看真实结果；API 级检查放宽后，编译错误可能上升，不能只看 filled 数。
- `fill.oversize_kept` 记录无法拆的类骨架；它保留 TODO，不覆盖 skeleton（source-map 为 `oversize-kept-skeleton`）。
- `formal_acceptance` 仍为 `false`；S0 0.44% 是编译错误行占比，不是逐用例失败率。

## 4. 离线片段审计（不调用模型）

在本机官方 tinyxml2 源码上直接跑 `inspect_project`：

| budget | 片段数 | oversize | 最大片段 |
| --- | ---: | ---: | ---: |
| 12000 | 49 | 1 | 93,770 |
| 8000 | 52 | 2 | 93,770 |

8000 预算下仍超预算的两个片段：

- `xmltest.cpp:302-2865`，`main`，**93,770 字符 / 14 段**：现在走 `_segmented_main_fill`，每段 ≤8,000 字符，拼回一个 `main` 文件。
- `tinyxml2.h:1262-1700`，`XMLElement` 类骨架，**11,126 字符**：类骨架/字段/声明不能简单拆成多个独立 `.cj` 文件；当前 fill 会保留骨架，不覆盖、不伪造。

结论：超大 **顶层 main** 已有语句级填实路径；超大 **类骨架** 仍只能保留 TODO/记录 `fill.oversize_kept`。真实首轮 48 片段、25 filled、23 drift、321 TODO、8 errors、S0 0.44% 仍是旧结果；分段路径尚未在真实模型上重跑。

## 5. 兼容性

- 旧的严格行为仍可用：配置 `"signature_check": "strict"`。
- 旧的 `S0/S1` 与 `test_failure_rate` 口径不变。
- 分段填实只处理 `contract.entry` 的顶层 `main`；普通函数体内的巨型代码块仍可能无法安全拆分。
- 骨架占位 main 固定为 `main(args: Array<String>): Int64`，C++ `argc/argv` 需映射到 `args.size` / `args[...]`；这是模型分段时的提示，不是已由真实结果验证的语义。
- 本轮未执行真实模型调用；只完成参数、切分、拼接与判定逻辑，真实 57/48 片段结果由 A 线重跑后填写。
