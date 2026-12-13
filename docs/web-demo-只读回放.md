# 网页版工作台（只读回放）

- 更新时间：2026-12-12
- 定位：**只读回放**。不调用模型、不编译、不提交任务；数据全部来自已有产物目录。
- 状态：技术原型演示材料。`formal_acceptance = false`，五库验收**未启动**。

## 1. 目录与交付

| 路径 | 角色 |
| --- | --- |
| `web-demo/index.html`、`web-demo/styles.css`、`web-demo/app.js` | 网页版源码（单页，无外部依赖，无 CDN） |
| `web-demo/tools/build_data.py` | 数据管线：把缓存样本导出为只读数据集 |
| `web-demo/data/data.js`、`web-demo/data/samples.json` | 生成的数据集（`data.js` 供 `file://` 直接打开，`samples.json` 供程序读取） |
| `outputs/web-demo/` | 交付快照（复制自源码目录，用于预览与产物展示） |

## 2. 运行方式

两种都可以，均不需要后端：

```bash
# 方式一：本地预览服务（推荐）
python -m http.server 8123 --directory outputs/web-demo
# 打开 http://127.0.0.1:8123/

# 方式二：直接双击打开（数据内嵌，无需服务）
outputs/web-demo/index.html
```

## 3. 重建数据

样本数据来自既有产物，不重新转换：

```bash
python web-demo/tools/build_data.py
```

脚本只做三件事：读 `plan.json` / `report.json` / `target/src/*.cj`、清洗 ANSI、按下面的口径校正测试状态。

## 4. 样本清单（5 个，状态为真实现状）

| 样本 | 分块 | C++ 行 | 仓颉行 | 编译 | 测试 |
| --- | ---: | ---: | ---: | --- | --- |
| `cart-split-demo3` | 4 | 206 | 241 | 通过 | **15/15 真实通过** |
| `inventory-contract2` | 2 | 500 | 507 | 通过 | 未运行（`TOTAL: 0`） |
| `cart-contract2` | 1 | 206 | 244 | 通过 | 未运行（`TOTAL: 0`） |
| `inventory-repair-demo` | 2 | 500 | 487 | 通过 | 未运行（`TOTAL: 0`） |
| `tinyxml2-fill3-20261212` | 60 | 8386 | 3925 | **失败（126 错）** | 未运行 |

只有 `cart-split-demo3` 可以说“测试通过”，其余样本只能说“编译通过、测试未运行”。`inventory-repair-demo` 展示的是“诊断 → 补丁（改动 0.58%）→ 编译通过”，不是测试通过。

## 5. 测试口径校正（重要）

`inventory-contract2`、`cart-contract2` 由**旧引擎**生成，`report.json` 的 `tests.status` 写作 `passed`，但 stdout 实际是 `TOTAL: 0`（等于一条用例都没跑）。

本页不沿用该字段，改为按 stdout 重新判定：

| stdout | 显示 |
| --- | --- |
| `TOTAL: 0` | 未运行（`no_tests_executed`） |
| `TOTAL: n>0` 且 `FAILED: 0` | 通过（n） |
| 存在 `FAILED: n>0` | 失败 |
| 找不到 `TOTAL` | 未运行（无法判定） |

页面顶部会显示“口径校正”提示，原始字段仍保留在数据里可对照。**禁止把 `TOTAL: 0` 说成测试通过。**

## 6. 页面模块

| 标签页 | 内容 |
| --- | --- |
| 双栏对照 | 左 C++（`plan.chunk.text`）、右仓颉（`chunk_XXXX.cj`），按块切换，含行号 |
| 分块表 | 每块的源文件、行范围、本块定义数、跨块引用数、仓颉行数、占位标记 |
| 契约视图 | 该块 `defines` / `externals`（采样 + 总数）/ `units` |
| 修复闭环 | 补丁摘要、被消除的错误、修复后剩余诊断、修复前后并排对照（仅 `inventory-repair-demo`） |
| 编译 / 测试日志 | 原始 stdout / stderr（ANSI 已清洗） |
| 边界与标注 | `limitations`、`unsupported`、口径提示、`formal_acceptance` 声明 |

## 7. 验证

```bash
# JS 语法
node --check web-demo/app.js

# 真实渲染：遍历全部样本 × 标签页，校验分块行数与测试口径；失败时返回非 0 退出码
node web-demo/tools/render_check.js
```

预期输出 `FAILS: none`，并覆盖：`inventory/cart-contract2/修复闭环` 显示“未运行”、`cart-split-demo3` 为 15/15、`tinyxml2` 编译失败且含 TODO 占位。

## 8. 明确不做

- 不做登录、不做任务提交、不做后端服务。
- 不现场跑真实转换、不现场编译。
- 不伪造数据；不把未运行说成通过；不谈“五库已满足”。

## 9. 与桌面端的关系

Electron 桌面端（`desktop/`）已退出主路径并冻结：保留作为交互与信息架构参考，不再投入时间，不作为本轮交付物。网页版是 demo 载体。
