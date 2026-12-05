# tinyxml2 真实库 S0 报告（2026-12-05）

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
| 生成目标行数 | 3313 |
| 编译 | **failed** |
| 错误数 | **8**（修复前 242） |
| S0 编译错误行占比 | **0.24%**（约 8 / 3313） |
| S1 运行验证 | 未测（编译失败） |
| `formal_acceptance` | false |

## 本轮修复

1. **顶层类型单独分片**：原实现把多个类/枚举合并进一个 chunk，模型只生成第一个声明。
   现在 `class/struct/union/enum` 不再与其它声明合并。
2. **大类型强制拆分**：超过 4000 字符的类走 skeleton + extend，`XMLDocument`、`XMLPrinter`
   首次生成类定义。
3. **空输出显式化**：模型只返回 `package migration` 时写入 `XDTRANCC_EMPTY_CHUNK`，
   不再静默产出空文件。
4. **`@When` 规则**：禁止函数体内的 `@When[...]`，C++ 断言改为普通检查。
5. **repair 上下文**：只发送诊断涉及的文件，并附带其它文件的公开签名摘要，
   不再因整个项目超过 60000 字符直接转人工。

效果：编译错误从 242 降到 8；`StrPair.GetStr` 等缺失成员被补上。

## 剩余 8 个错误：返回类型不一致

剩余错误已不是分片边界问题，而是**同一语义方法在不同 chunk 被赋予不同返回类型**：

| 方法 | 所在 chunk | 返回类型 |
| --- | --- | --- |
| `XMLAttribute.Name()` | chunk_0013 | `CPointer<UInt8>` |
| `XMLElement.Name()` | chunk_0045 | `CString` |
| `XMLAttribute.Value()` | chunk_0043 | `CString` |
| `XMLNode.Value()` | chunk_0008 | `Option<String>` |

由此派生 `CPointer != String`、`CString != String`、`Option` 泛型推断失败等 8 个错误。
继续逐条手修只会把冲突转移到下一个调用点（本轮已验证：修掉 `GetStr` 后错误从
chunk_0008/0013 转移到 chunk_0014）。

## 结论

- 8.32% → 0.24% 是分片修复带来的真实下降，但**编译仍未通过**，不能写成达标。
- S1 未测，`formal_acceptance=false`。
- 下一步不是继续打补丁，而是**冻结类型契约**：从 C++ 头文件提取每个类的公共方法返回类型，
  生成 `contracts.json`，在所有 chunk 的 prompt 中强制同一签名；或先只生成骨架（类型 +
  方法签名），确认编译通过后再填实现。
