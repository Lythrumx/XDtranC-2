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

## 4. 离线片段审计（不调用模型）

在本机官方 tinyxml2 源码上直接跑 `inspect_project`：

| budget | 片段数 | oversize | 最大片段 |
| --- | ---: | ---: | ---: |
| 12000 | 49 | 1 | 93,770 |
| 8000 | 52 | 2 | 93,770 |

8000 预算下仍超预算的两个片段：

- `xmltest.cpp:302-2865`，`main`，**93,770 字符**：C++ 测试 main 是单个顶层函数，当前 chunker 不会拆函数体。
- `tinyxml2.h:1262-1700`，`XMLElement` 类骨架，**11,126 字符**：类骨架/字段/声明不能简单拆成多个独立 `.cj` 文件。

结论：`chunk_budget=8000` 只能让**可拆的类/成员单元**变小，不能解决单个超大函数体。`main` 这一片段在 32768 输出下仍可能被截断或漂移；真实重跑前需要明确选择：

1. 将 `xmltest.cpp` 测试 main 排除出填实范围（保留 C++ 基线测试，不声称 Cangjie 测试通过）；
2. 为超大函数体增加“分段生成 + 同一文件内拼接”的 fill 子模式；
3. 先接受这一片段，用 32768 重跑并观察是否仍截断，再决定是否投入 1/2。

当前没有把 `main` 静默跳过，也没有伪造拆分；这是重跑前必须解决或显式接受的限制。

## 5. 兼容性

- 旧的严格行为仍可用：配置 `"signature_check": "strict"`。
- 旧的 `S0/S1` 与 `test_failure_rate` 口径不变。
- 本轮未执行真实模型调用；只完成参数、切分与判定逻辑，真实 57/48 片段结果由 A 线重跑后填写。

## 6. 2026-12-12 骨架前置已通过

- `tinyxml2-skeleton10-20261212`：60 块、988 行、S0 编译通过（`compile.status=passed`、`compile.returncode=0`、`status=needs_review`），已满足 fill 的“骨架先通过”前置。
- 确定性归一化已内建：剥离 `import std.ffi`、`const`→`let`、枚举生成、继承 `open`/可见性/缺失基类方法/静态冲突；详见 `docs/分片与FFI边界策略.md` 第 1.1 节。
- `tests.status=missing (no_tests_executed)`：骨架方法体仍为 `throw Exception("TODO")`，不代表测试通过。

fill 命令（替换旧的 skeleton5 前置）：

```bash
python xdtranc/engine.py real-projects/tinyxml2 \
  outputs/real-convert/tinyxml2-fill3-20261212 \
  --mode convert \
  --config benchmark/config.tinyxml2.json \
  --budget 8000 \
  --fill-from outputs/real-convert/tinyxml2-skeleton10-20261212
```

注意：`xmltest.cpp:302-2865` 的 93,770 字符 `main` 仍是未解决的超预算片段，第 4 节的三种选择仍然有效。

## 7. 2026-12-12 首次真实 fill 已执行（结论：填充完成、编译失败）

产物目录：`outputs/real-convert/tinyxml2-fill3-20261212/`（本地预演产物，未提交）。

执行命令与第 6 节一致（`--fill-from tinyxml2-skeleton10-20261212`）。真实结果：

| 项 | 值 |
| --- | --- |
| `status` | `blocked` |
| `fill.chunks` / `fill.filled` | 59 / **59** |
| `fill.signature_drift` | **0** |
| `fill.missing_skeleton` | 0 |
| `fill.todo_remaining` | 15（超预算/占位片段保留） |
| `target_lines` | 988（骨架）→ **3925**（填充后） |
| `compile.status` | **failed**，`returncode=1`，`126 errors generated, 8 errors printed` |
| `tests.status` | `not_run` |
| `unsupported` | 140（骨架）→ 121 |

编译错误集中在 **C 指针 / 内存 FFI 的仓颉侧 API 语义**，原始报错示例（`chunk_0004.cj`、`chunk_0007.cj`）：

1. `missing argument prefix 'count:' for named parameter` —— `LibC.malloc<UInt8>(length + 1)`：仓颉的 `malloc` 要求命名参数。
2. `invalid binary operator '!=' on type 'CPointer<UInt8>' and 'CPointer<UInt8>'` —— 指针不能直接 `!=`。
3. `undeclared identifier 'offset'` —— `p = p.offset(1)`：`CPointer` 没有该成员写法。

结论（与第 3 节预期一致，已证实）：

- 模型能**按骨架契约把 TODO 换成实现**：59/59 填充、公开函数签名漂移 0，说明“契约约束下的填实”这一步本身是可用的。
- 但 `filled=59` **不等于可用**：放宽到 API 级检查后编译错误上升，`status=blocked`、`tests=not_run`。**不能把 filled 数当通过数**。
- 真实门槛从“骨架能否编译”转移到了“填出的实现是否符合仓颉 FFI 语义”。

后续 hardening 方向（尚未实现，按性价比排序）：

1. 生成后确定性归一化扩展（与第 1.1 节同层）：
   - `LibC.malloc(n)` / `calloc` / `realloc` → 补命名参数（`count:` 等）；
   - `p.offset(k)` → `unsafe { p + k }`；
   - 指针比较 `a != b` / `a == b` → 等价表达式（`isNull` / `equals`）；
   - `*p` 解引用 → `p.read()`。
2. 提示词层同步加入这些 FFI 映射硬约束，与引擎层归一化双保险。
3. 失败片段如实记为 failed，不因 `filled` 数好看而回填通过。

对外口径：tinyxml2 目前是“**骨架编译通过、填实暴露 FFI 语义差异（126 错）**”，属公开技术预演，**不计入五库**，`formal_acceptance` 仍为 `false`。
