# tinyxml2 填实模式（fill-from-skeleton）

- 更新时间：2026-12-05
- 前置：`cbd8b4f` 的 skeleton 产物
  - 57 chunks，1145 行，编译 0 错误
  - 产物路径：`outputs/real-convert/tinyxml2-skeleton4/target`（本地产物，不提交）
  - S1 未测，`formal_acceptance=false`

## 1. 用法

骨架 target 必须包含 `src/chunk_XXXX.cj` 和 `cjpm.toml`。填实输出必须使用新目录：

```bash
python xdtranc/engine.py real-projects/tinyxml2 \
  outputs/real-convert/tinyxml2-fill1 \
  --mode convert \
  --config benchmark/config.tinyxml2.json \
  --fill-from outputs/real-convert/tinyxml2-skeleton4
```

`--fill-from` 可以指向 skeleton 运行目录（自动取其中的 `target/`），也可以直接指向 `.../target`。

也可以把路径写进配置，适合 `benchmark/run.py` 的 convert 流程：

```json
{
  "skeleton_only": false,
  "fill_from": "outputs/real-convert/tinyxml2-skeleton4/target"
}
```

`fill_from` 存在时优先于 `skeleton_only`；不会再走“只生成骨架”。

## 2. 逐片段契约

1. 引擎先复制 skeleton 到 `output/target`，并在 `output/skeleton` 保留一份只读快照。
2. 每个 chunk 读取同名的 `src/chunk_XXXX.cj`，prompt 带上：
   - 原 C++ 片段；
   - 冻结的骨架全文；
   - 已生成签名摘要；
   - “只替换 `throw Exception("TODO")` 方法体，package/class/extend/字段/init/签名/可见性逐行保留”的硬约束。
3. 模型返回完整文件，不是只返回方法体。
4. 生成后做签名漂移检查：骨架中的 `class/extend/func/init/var/let` 行必须仍在生成文件中。
   - 有漂移：该 chunk 回退为 skeleton 文件，记录 `signature_drift`，不静默改接口。
   - 无漂移：写入填实文件，`filled += 1`。
5. 全部 chunk 处理完后照常 `cjpm build`；`report.json` 的 `fill` 字段记录
   `chunks / filled / signature_drift / missing_skeleton / todo_remaining`。

## 3. 报告字段

```json
{
  "mode": "convert",
  "skeleton_source": ".../tinyxml2-skeleton4/target",
  "fill": {
    "chunks": 57,
    "filled": 57,
    "signature_drift": 0,
    "missing_skeleton": 0,
    "todo_remaining": 0
  },
  "compile": {"status": "passed"},
  "tests": {"status": "not_run"},
  "formal_acceptance": false
}
```

`fill.filled` 不是“功能通过”；它只表示该片段已从骨架替换为模型实现，并且签名未漂移。S1 仍要靠配对验证单独计算。

## 4. 边界

- 不自动修改 skeleton 的签名；漂移时回退而不是修复。
- 不把 `TODO` 当通过：`todo_remaining > 0` 会出现在报告里，需人工或后续填实。
- 不自动执行 repair；`repair_rounds` 仍由配置控制。
- 不改变验证口径：`formal_acceptance=false`，直到真实 S1 和五库授权完成。
- 本机没有模型端点，本轮只做 engine 逻辑与合成骨架测试，不声称真实 tinyxml2 填实已跑通。
