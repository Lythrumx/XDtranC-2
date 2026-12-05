# tinyxml2 填实硬化（fill3 前置）

- 更新时间：2026-12-05
- 基于：`origin/main` 的 `6a8820c`（含 `1a3a5b9` fill-from 与 `5ad1399` 首轮报告）

## 1. 三项改动

| 项 | 改动 |
| --- | --- |
| 输出上限 | `max_output_tokens` 16384 → **32768**；provider 默认值也改为 32768 |
| 大片段 | `chunk_budget` = **8000**，骨架与 fill 使用同一预算切分；fill 前检查骨架 chunk 是否齐全 |
| 漂移检查 | 默认 `signature_check: "api"`：只要求**公开函数名 + 参数个数**保留；返回类型、参数名/类型、字段、私有方法可改写；`"strict"` 保留旧的逐行检查 |

改动位置：

- `xdtranc/engine.py`
  - `provider()`：`max_tokens` 默认 32768
  - `run()`：骨架阶段读取 `chunk_budget`
  - `_api_signature_keys()` / `_signature_drift(..., mode)`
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

## 3. 预期变化

- 片段数应多于首轮 48；单次整文件重写更小，减少方法被省略。
- `signature_drift` 应明显下降：返回类型改写、参数名改写、私有方法删除不再触发回退。
- `fill.todo_remaining` 仍需看真实结果；API 级检查放宽后，编译错误可能上升，不能只看 filled 数。
- `formal_acceptance` 仍为 `false`；S0 0.44% 是编译错误行占比，不是逐用例失败率。

## 4. 兼容性

- 旧的严格行为仍可用：配置 `"signature_check": "strict"`。
- 旧的 `S0/S1` 与 `test_failure_rate` 口径不变。
- 本轮未执行真实模型调用；只完成参数、切分与判定逻辑，真实 57/48 片段结果由 A 线重跑后填写。
