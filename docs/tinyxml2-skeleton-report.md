# tinyxml2 骨架先行报告（2026-12-05）

## 目标

先只生成类型声明、字段、方法签名（方法体 `throw Exception("TODO")`），确认签名自洽、
编译通过后，再逐片段填实现，避免“实现阶段互相覆盖签名”。

## 结果

| 指标 | 值 |
| --- | --- |
| 分片数 | 57 |
| 骨架行数 | 1145 |
| 编译 | **passed** |
| 错误数 | **0** |
| 产物 | `outputs/real-convert/tinyxml2-skeleton4/target`（gitignore） |
| 人工修补 | 7 处（见下） |

## 引擎改动

1. **跳过前置声明**：`class X;` / `struct X;` 不再作为类型 unit，避免与完整定义重复。
2. **骨架模式**（`skeleton_only: true`）：
   - `fragment == skeleton` 的片段只输出 `class X` 声明、字段、init、方法签名；
   - 成员片段只输出 `extend X { 方法签名 }`，禁止 class/字段/init/继承；
   - 方法体统一 `throw Exception("TODO")`。
3. **签名累积注入**：每个片段生成后提取签名，注入后续片段的 prompt，强制返回类型一致。
4. **repair 签名索引**：repair 只发诊断文件，另附其它文件的公开签名摘要。

## 人工修补的 7 处

骨架生成后仍有 8 个错误，人工修到 0：

| 文件 | 问题 | 修补 |
| --- | --- | --- |
| chunk_0008 | `static DeleteNode` 与非静态同名 | 去掉 `static` |
| chunk_0014 | `static DeleteAttribute` 与非静态同名 | 去掉 `static` |
| chunk_0031 | `XMLText` 有未实现抽象成员 | 加 `abstract` |
| chunk_0048 | `CloseElement` 无法 override | 删除该行 |
| chunk_0019 | `extend XMLDocument` 重复 `DeleteNode` | 删除该方法 |
| chunk_0003 | `VArray<Entity, $5>` 不支持 | 改 `Array<Entity>` |
| chunk_0003 | `Entity.value` 是 `Rune`，赋值 `UInt8` 常量 | 改 `r'"'` / `r'\''` |

前 5 处可固化为生成规则；后 2 处是 C++ 字面量与仓颉类型的映射细节。

## 结论

- 骨架阶段编译通过，证明“先冻结签名、再填实现”的路径可行。
- 下一步实现填实模式：以骨架文件为唯一签名来源，逐片段生成实现并替换
  `throw Exception("TODO")`，每填一批编译一次。
- 骨架编译通过不等于功能通过；S1 仍未测，`formal_acceptance=false`。
