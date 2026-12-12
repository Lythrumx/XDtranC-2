# 分片与 C 运行时 FFI 边界策略

## 1. 分片策略

真实项目不能按“整个 namespace 一个片段”发送给模型。

当前引擎采用：

- **namespace 展开**：递归进入 `namespace X { ... }`，保留 `scope` 元数据，片段仍输出 `package migration`。
- **类骨架 + extend**：大类拆成 `class` 骨架和若干 `extend` 成员片段。
  - 骨架保留字段、构造、声明和 C++ 访问语义。
  - 非虚、非 override 的内联方法进入 `extend`。
  - `virtual`、`override`、`final` 成员保留在类骨架；Cangjie `extend` 不允许 `override`。
  - 被 `extend` 使用的字段必须包内可见；生成 `private` 会失败，无法放宽时标记 `unsupported`。
- **超大函数**：超过预算的单函数不调用模型，生成 `XDTRANCC_UNSUPPORTED_OVERSIZE` 占位并记入 `unsupported`，避免截断或伪造。
- **契约**：每个片段携带 `defines` / `externals`，跨片段按签名引用。

## 2. C 运行时边界

C 运行时不是可一键替换的语法糖。策略分三类：

### direct

可证明等价时使用仓颉标准库映射：

- `strlen` / `strcmp` / `strstr` / `strchr`
- `memcpy` / `memset`（长度和重叠语义可证明时）
- `printf` / `stdout`（仅标准输出，格式串需显式翻译）
- `isspace` / `isalpha` / `isdigit` 等 ASCII ctype

### ffi

必须显式声明或包装，保持参数、所有权和错误语义：

- `snprintf` / `vsnprintf` / `sscanf`
- `fopen` / `fclose` / `fread` / `fwrite` / `fseek` / `ftell` / `FILE*`
- `malloc` / `calloc` / `realloc` / `free`
- `strcpy` / `strncpy`
- `errno` / `strerror`
- `exit` / `abort`

没有完成 FFI 包装前，生成器必须把边界写入 `unsupported`，不能假装实现。

### unsupported

ABI 或可变参数状态无法直接映射：

- `va_list` / `va_start` / `va_arg` / `va_end`

这类符号必须显式报 `unsupported`，不能生成 C 风格伪代码。

## 3. 报告字段

`plan.json` / `report.json` 包含：

```json
{
  "ffi_boundaries": [
    {
      "symbol": "snprintf",
      "category": "format",
      "strategy": "ffi",
      "guidance": "...",
      "line": 82
    }
  ],
  "ffi_summary": [
    {
      "category": "variadic",
      "strategy": "unsupported",
      "symbols": ["va_list", "va_start", "va_end"]
    }
  ]
}
```

每个迁移片段还会带 `ffi` 列表，模型提示会附上对应的边界规则。

## 4. 当前限制

- 目前建立的是**边界策略与生成约束**，还没有自动生成可链接的 `foreign func` 存根。
- `extend` 不能覆盖父类方法，因此虚函数仍保留在类骨架中；这会让部分大类骨架偏大。
- 超大函数只标记 `unsupported`，尚未自动拆成可合并的辅助函数。
- 真实项目仍需要用 `compile_commands.json` 和 Clang 严格模式验证。

## 5. 验证

```powershell
Push-Location xdtranc
python -m unittest discover -s tests -v
Pop-Location
```

基线：TinyXML2 的 `analyze-split-v4` 已将 7 个巨型分片展开为 57 个带 `scope` / `container` / `fragment` 的片段（12 个类骨架、26 个成员片段），并识别出 27 个 C 运行时边界符号。`cart` 的 `cart-split-demo3` 已用同一套类拆分逻辑验证 4 段、241 行、15/15。
