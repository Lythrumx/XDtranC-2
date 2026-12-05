# tinyxml2 编译与 S1 报告（2026-12-05）

## 结果

| 阶段 | 结果 |
| --- | --- |
| `cjpm build` | **success**（exit 0，384 warnings） |
| `cjpm run` | 启动成功，抛 `Exception: TODO` |
| S1 | **run_error**（StrPair.init 未实现） |
| 目标行数 | 1823 |
| S0 编译错误 | 0 |

运行栈：

```text
Exception: TODO
 at migration.StrPair::init() (chunk_0022.cj:21)
 at migration.XMLDocument::init(Bool) (chunk_0039.cj:8)
 at migration.main() (chunk_0049.cj:4)
```

这是**第一次**让 tinyxml2 生成代码编译通过并跑到 `main`。S1 失败的原因是
StrPair 等片段仍是骨架（`throw Exception("TODO")`），不是编译或链接问题。

## 关键发现：仓颉 `extend` 成员对类内部不可见

实验（`cjc -p .`）：

```cangjie
// a.cj
public class A {
    public func bar(): Int64 { return this.foo() }
}
// b.cj
extend A { public func foo(): Int64 { return 42 } }
```

结果：`'foo' is not a member of class 'A'`；而外部 `a.foo()` 正常。
把 extend 放进 `a.cj` 同一文件，`this.foo()` **仍然**报错。

结论：**`extend` 只能从类型外部调用，类内部看不到 extend 成员**。
因此“骨架 = class + 跨片段 extend”的拆分方式在仓颉里不可行：类内调用必然断。

验证修复：把 `chunk_0020`、`chunk_0044` 的 `extend XMLPrinter` 方法合并进
`chunk_0043` 的类体后，编译错误从 8 降到 2，再修两处语法后 **0 错误**。

## 对引擎的结论

1. 同一类型的 skeleton 片段与成员片段**必须输出到同一个文件**（同一个 class 体），
   不能拆成 extend 跨文件。
2. 大类型（XMLPrinter 约 1000 行 C++）若不能单文件生成，需要改为
   “类只留字段 + 顶层函数实现”的组合方式，或提高单次输出上限后整类生成。
3. 当前 `--fill-from` 的签名漂移检查仍然有价值，但它保护不了“extend 不可见”这个结构性问题。

## 下一步

1. 改分片：按 `container` 聚合文件名，同一类型的片段合并写入一个 `.cj`。
2. 提高 `max_output_tokens` 到 32768，减少大类被截断。
3. 重跑填实，目标是消除剩余 TODO（当前 321 处），让 S1 从 `run_error` 变成真实通过。
