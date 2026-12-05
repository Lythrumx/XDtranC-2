# tinyxml2 真实库 S0 报告（2026-12-04）

## 输入

- 源码：`real-projects/tinyxml2`，官方仓库 commit `8224e42`，zlib 许可
- 配置：`benchmark/config.tinyxml2.json`
- 批准：`DEV-PUBLIC-TINYXML2-20261203`（public-source-dev，`formal_acceptance=false`）
- 产物：`outputs/real-convert/tinyxml2-lib-convert-fix4`（被 gitignore，不提交）

## 结果

| 指标 | 值 |
| --- | --- |
| 源文件行数 | 8386 |
| 分片数 | 57 |
| 生成目标行数 | 3215 |
| 编译 | **failed** |
| 错误数 | **8**（修复前 242） |
| S0 编译错误行占比 | **0.22%**（约 7 / 3215） |
| S1 运行验证 | 未测（编译失败） |
| `formal_acceptance` | false |

## 本轮修复

1. **顶层类型单独分片**：原实现会把多个类/枚举合并进一个 chunk，模型只生成第一个声明。
   现在 `class/struct/union/enum` 不再与其它声明合并（`_add_chunks` 的 `standalone_type`）。
2. **大类型强制拆分**：超过 4000 字符的类走 skeleton + extend 拆分，避免模型对整类
   返回空实现。`XMLDocument`、`XMLPrinter` 由此首次生成类定义。
3. **空输出显式化**：模型返回只有 `package migration` 时写入 `XDTRANCC_EMPTY_CHUNK` 注释
   并记入 `unsupported`，不再静默产出空文件。
4. **`@When` 规则**：禁止在函数体内使用 `@When[...]`，C++ 断言宏改写为普通检查。
5. **repair 上下文**：只发送诊断涉及的文件，不再因整个项目超过 60000 字符直接转人工。

效果：编译错误从 242 降到 8，`XMLDocument` / `XMLPrinter` / `StrPair` / `MemPool` 均有定义。

## 剩余 8 个错误

全部是跨 chunk 的 API 契约不一致，不是分片边界问题：

- `StrPair.GetStr()` 不存在（`XMLNode.Value` 调用）
- `StrPair.SetStr(str: String, flags: Int32)` 重载不存在
- `XMLNode.DeleteNode(...)`、`XMLDocument.MarkInUse(...)` 未生成
- `Option<String>` 链式推断失败，`isSome` / `getOrThrow` 被当成未声明标识符

根因是生成时每个 chunk 只看到全局符号名，没有看到其它 chunk 的真实仓颉签名。下一步应在
prompt 中注入已生成 chunk 的公开签名（或先冻结类型契约再生成成员），而不是继续逐条手修。

## 结论

- 8.32% → 0.22% 是分片修复带来的真实下降，但**编译仍未通过**，不能写成达标。
- S1 未测，`formal_acceptance=false`。
- 下一步：签名契约注入，解决剩余 8 个错误后重跑，再计算 S1。
