# 契约分块修复报告

- 日期：2026-12-03
- 范围：修复 inventory 暴露的“按行切分截断 `main`”问题
- 未改动：模型选择、测试配对、快照语义、非 ASCII 路径兼容层

## 1. 问题

旧实现按字符预算逐行切分：

```text
inventory.cpp 共 500 行，预算 12000 字符
chunk 1 = 1–386
chunk 2 = 387–500   ← 从 main 的 lifecycle_1 测试体内截断
```

结果：

- chunk 1 缺少 `main`
- chunk 2 缺少 `main` 的开头、测试列表初始化与执行逻辑
- 两个片段都无法独立构成可执行入口，编译报 `'main' is missing`

同时发现 cart 的 `using Test` 写在 `main` 内部，旧元数据按全文首个匹配，把整个 `main` 单元误标成 `Test`，导致契约误判为“不包含 main”。

## 2. 实现

### 2.1 顶层声明切分

`_top_level_units()`（[engine.py](../../xdtranc/engine.py#L62)）：

- 逐行剥离注释、字符串和字符字面量
- 维护花括号深度
- 仅在深度 0 且行以 `;`、`}` 或预处理指令结束时关闭一个顶层单元
- 注释/空行归入后续声明，不单独成片段
- 文件结尾未闭合的声明标记 `incomplete`

`_add_chunks()`（[engine.py](../../xdtranc/engine.py#L82)）：

- 按预算合并相邻顶层单元，单元不拆分
- 单条声明超过预算时独立成片并标记 `oversize`，不再从中间切断
- 包含 `main` 的片段标记 `entry`

### 2.2 符号契约

`_unit_meta()`（[engine.py](../../xdtranc/engine.py#L41)）只解析声明头，识别类型、别名、函数和变量；`_attach_contracts()`（[engine.py](../../xdtranc/engine.py#L108)）为每个片段生成：

- `defines`：本片段必须定义的顶层符号（含签名）
- `externals`：其它片段已定义、禁止重复声明的符号
- `entry`：本片段是否包含 `main`

转换提示词（[engine.py](../../xdtranc/engine.py#L258)）明确要求：

- 只实现本片段的 `defines`
- 不重复 `externals`
- 含 `main` 的片段完整实现入口与测试；不含的片段禁止生成 `main`
- 跨片段按签名引用
- 仓颉异常使用 `error.message`；直接使用全局 `println/eprintln`（1.0.6 中不能从 `std.env` 导入）

## 3. 验证

### 3.1 单元测试

```text
Ran 13 tests
OK
```

新增：

- `test_top_level_chunk_keeps_main`：小预算下 `main` 仍保持完整
- `test_contract_externals`：外部符号契约正确，且不把自己列为外部依赖

### 3.2 inventory

| 项目 | 结果 |
|---|---|
| 片段 | 2 个：1–136（类型/辅助函数）、137–500（完整 `main`） |
| `main` 单元 | 12246 字符，超过预算但未拆分，标记 `oversize` |
| `cjpm build` | `passed` |
| 实际运行 | **47/47 PASS** |
| 编译警告 | 6 条 unused variable |

### 3.3 cart 回归

| 项目 | 结果 |
|---|---|
| 片段 | 1 个（整文件） |
| `cjpm build` | `passed` |
| 实际运行 | **15/15 PASS** |
| 编译警告 | 2 条 unused variable |

### 3.4 迭代记录

第一次 inventory 运行（`inventory-contract/`）编译失败，原因是模型按提示使用了：

```cangjie
import std.env.{println, eprintln}
```

但 1.0.6 中 `println/eprintln` 是全局函数，不能从 `std.env` 导入。修正提示词后第二次运行（`inventory-contract2/`）通过。

## 4. 限制

- 符号契约是名称/签名级，不含调用图、宏展开、模板实例化或命名空间语义。
- 单条声明超过预算时不拆分；本次 `main` 依赖配置 `max_output_tokens=16384` 才完整输出。
- 模板、宏、运算符重载等复杂声明可能被 `_unit_meta` 误分类为 `anonymous`。
- 多片段生成仍可能出现类型/签名不一致；契约降低概率，不提供形式化保证。
- 48 个内联测试全部通过，但仍不是 PRD 要求的逐用例配对与失败率协议。

## 5. 文件索引

- `inventory-plan/`：新分块的分析结果（2 片段、main 完整）
- `inventory-contract/`：第一次失败运行（`std.env` 导入错误）
- `inventory-contract2/`：成功运行（build passed，47/47）
- `cart-contract/`：契约元数据误判导致的失败运行
- `cart-contract2/`：成功回归（build passed，15/15）
- `logs/inventory-contract-build.log`、`logs/inventory-contract-run.log`
- `logs/cart-contract-build.log`、`logs/cart-contract-run.log`
