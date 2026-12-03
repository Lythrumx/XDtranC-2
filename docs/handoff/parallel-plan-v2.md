# XDtranC 双线并行任务拆分 v2

版本：2026-12-03
相对 v1 的变化：B 线的 P0-5 验证器已完成并合入；A 线的 3 个 benchmark 失败已收敛；
本轮从「benchmark 调优」转向「真实库、Linux、合规、桌面」。

## 1. 当前真实基线（v2 起点）

| 项目 | 状态 | 证据 |
| --- | --- | --- |
| benchmark 配对验证 | 20 passed / 0 failed / 0 missing / 0 blocked | `outputs/benchmark/convert-full-joint/validation-report.json` |
| 旧产物回归夹具 | 17 passed / 1 failed / 2 blocked | `benchmark/fixtures/convert-full`，可离线复算 |
| tinyxml2 原库 S1 | Pass 528 / Fail 0 | `build-real/xmltest.exe` |
| tinyxml2 库范围 analyze | 29 chunks，最大 11,716 字符 | `outputs/real-convert/tinyxml2-lib-analyze2/plan.json` |
| tinyxml2 convert | 未完成（上次被 20k 上下文预算拦截） | 待用 `benchmark/config.tinyxml2.json` 重跑 |
| 五个正式验收库 | 0 个完成，授权未记录 | PRD 要求课题方认可 |
| Linux | 未验证 | README 明确未完成 |
| 合规审计 | 未做 | 当前 `approve_source_upload` 直接放行 |
| `formal_acceptance` | false | 不得提前改 true |

## 2. 剩余 backlog 与工作量估算

| 任务 | 人天 | 主要依赖 | 建议归属 |
| --- | --- | --- | --- |
| tinyxml2 库转换与 S0 指标 | 2 | 已有 analyze 产物 | A |
| 引擎真实库失败收敛（分块/契约/FFI/类型） | 4 | tinyxml2 S0 报告 | A |
| 第二个真实库 S0（caravan） | 2 | A2 的通用规则 | A |
| 自动修复有效性（repair_rounds 1/3） | 2 | 稳定的 S0 | A |
| 超长函数拆分（当前 unsupported） | 1.5 | 分块器 | A |
| Linux 引擎工具链适配 | 1.5 | — | A |
| tinyxml2 库级 S1 适配层 | 3 | tinyxml2 转换产物 | B |
| 第二个库 S1（caravan） | 2.5 | A3 产物 | B |
| 五库授权与合规审计 | 2.5 | 课题方名单 | B |
| Linux 验证与 CI | 2 | A6 适配 | B |
| 桌面工作台接真实库（进度/阶段/问题/取消） | 2 | engine 的 plan/report | B |
| 五库指标汇总与复算脚本 | 1 | A1-A3、B1-B2 | B |
| **合计** | **26** | A 13 / B 13 | |

估算口径：1 人天 = 6 小时有效编码 + 验证；不含模型等待时间。

## 3. 线 A：真实库转换与 S0

目标：让至少两个真实库在首轮 `repair_rounds=0` 下拿到可复算的 S0 指标，
并把失败收敛为引擎规则，而不是逐例打补丁。

| 编号 | 任务 | 产出 | 涉及文件 | 验收 | 依赖 |
| --- | --- | --- | --- | --- | --- |
| A1 | tinyxml2 库转换与 S0（先过 preflight） | `report.json`：编译错误行占比、unsupported、逐 chunk 结果；批准记录 | `outputs/real-convert/tinyxml2-lib-convert/**`、`config/approvals/tinyxml2.json` | 29 chunks 全部有 S0 结论；错误行占比可计算；`python scripts/preflight_convert.py --config benchmark/config.tinyxml2.json` 退出 0 | 无 |
| A2 | 真实库失败收敛 | 分块/契约/FFI/类型映射修复 + 单测 | `xdtranc/engine.py`、`c_runtime.py`、`tests/test_engine.py` | 每类失败有最小复现和单测；S0 错误行占比下降 | A1 |
| A3 | 第二个库 S0（caravan） | 第二份 S0 报告，验证规则不是单库特例 | `outputs/real-convert/caravan-*/**` | 5,064 行、12 文件的库能完整 analyze + convert | A2 |
| A4 | 自动修复有效性 | `repair_rounds=1/3` 对比报告：修复率、复发率、回滚 | `xdtranc/engine.py`、`outputs/real-convert/*-repair/**` | 修复后 S0 提升可量化；失败可回滚 | A2 |
| A5 | 超长函数拆分 | 把当前 `unsupported` 的大函数拆成可合并辅助函数 | 分块器 + 单测 | 93KB 级函数不再整片 `unsupported` | A2 |
| A6 | Linux 引擎适配 | cjpm/clang 跨平台路径发现、大小写、无 D 盘假设 | `xdtranc/engine.py`、`c_runtime.py` | Linux 上 analyze + 单例 convert 跑通 | 无 |

A 线不修改：`benchmark/run.py`、`benchmark/pairs/**`、`xdtranc/validation/**`、`desktop/**`、`docs/acceptance-metrics.md`。

## 4. 线 B：行为验收、合规与交付面

目标：把「benchmark 配对」升级为「真实库配对」，同时补上五库授权、Linux 验证和桌面可见性。

| 编号 | 任务 | 产出 | 涉及文件 | 验收 | 依赖 |
| --- | --- | --- | --- | --- | --- |
| B1 | 真实库 S1 适配层 | 库级 driver 生成/测试套件映射；tinyxml2 的 `xmltest` 子集配对报告 | `xdtranc/validation/library.py`、`docs/real-library-s1.md` | 用仓颉 driver 复现至少 30 个 xmltest 核心断言；四态口径不变 | A1 |
| B2 | 第二个库 S1（caravan） | 第二份 S1 报告，与 A3 交叉核对 | `xdtranc/validation/**`、`benchmark/library-pairs/**` | 测试用例实际运行，失败可复算 | A3 |
| B3 | 五库授权与合规审计 | 库名单/授权记录、上传白名单、脱敏规则、审计日志 | `docs/compliance.md`、`desktop/config/*.json`、validation 审计字段 | 未授权库无法上传；每次上传有审计记录 | 无（先做） |
| B4 | Linux 验证与 CI | validation + benchmark 的 Linux 运行脚本与平台差异报告 | `scripts/ci/**`、`docs/linux-validation.md` | Linux 上 20 例配对与真实库 S1 可复算 | A6 |
| B5 | 桌面工作台接真实库 | 进度、阶段、问题列表、取消；消费 plan/report | `desktop/renderer.js`、`main.js`、`preload.js` | 真实库转换可看到逐 chunk 状态与失败原因 | A1 |
| B6 | 五库指标汇总与复算 | 统一报告模板、一键复算脚本、演示材料 | `docs/acceptance-report.md`、`scripts/report/**` | 第三方按文档能从原始产物复算出全部数字 | A1-A3、B1-B2 |

B 线不修改：`xdtranc/engine.py`、`xdtranc/tests/test_engine.py`、`README.md`、`real-projects/**`（只读，且不得上传）。

## 5. 工作量对照

| 线 | 任务 | 人天 |
| --- | --- | --- |
| A | A1 + A2 + A3 + A4 + A5 + A6 | 2 + 4 + 2 + 2 + 1.5 + 1.5 = **13** |
| B | B1 + B2 + B3 + B4 + B5 + B6 | 3 + 2.5 + 2.5 + 2 + 2 + 1 = **13** |

两线都包含「1 个新库 + 1 个复用库 + 1 个平台/交付面」的同类结构，难度相当：
A 的难点在转换正确性，B 的难点在测试映射与合规。

## 6. 依赖与汇合

```text
A1 ──> B1 ──> B5
 │       │
A2 ──> A3 ──> A4
 │       │
 │       └──> B2
 │
A5
A6 ──> B4

B3（独立，先做）──> B6
```

- **第 1 周**：A1/A2 + B3/B1 并行。B 先用原版 `xmltest` 设计映射，不阻塞 A1。
- **第 2 周**：A3/A4/A5 + B2/B4 并行。第二个库同一天启动，A 出产物、B 出测试。
- **第 3 周**：A6 + B5/B6 收口；B 汇总五库报告，A 只修阻塞项。
- **合并顺序**：A 的引擎改动先合；B rebase 后合验证与文档。

## 7. 文件所有权（v2）

| 路径 | A | B | 规则 |
| --- | --- | --- | --- |
| `xdtranc/engine.py`、`c_runtime.py` | 写 | 只读 | 接口变更先同步 |
| `xdtranc/tests/test_engine.py` | 写 | 只读 | |
| `xdtranc/validation/**` | 只读 | 写 | B 的验证与库级适配 |
| `benchmark/run.py`、`pairs/**`、`fixtures/**` | 只读 | 写 | |
| `benchmark/config*.json` | 写 | 只读 | 新增配置需说明差异 |
| `outputs/real-convert/**` | 写 | 只读 | A 产出，B 消费 |
| `docs/acceptance-*.md`、`docs/compliance.md` | 只读 | 写 | |
| `docs/real-library-s1.md`、`docs/linux-validation.md` | 只读 | 写 | |
| `desktop/**` | 禁入 | 写 | 本轮仅 B |
| `real-projects/**` | 只读 | 只读 | 禁止上传/外发 |
| `README.md` | 写 | 只读 | 基线数字只由 A 更新 |

## 8. 风险与前置

1. **五库授权未落地**：A1/A3/B1/B2 只能定位为技术预演，不能宣称正式验收。
   建议 B3 第一周就发起名单确认，避免第三周才发现库不能用。
2. **S1 的 ABI 问题**：仓颉库不能直接被 C++ `xmltest` 链接，B1 必须走仓颉 driver 或 C ABI；
   若 A2 未保证 API 形状稳定，B1 会返工。约定：A1 产物冻结 `public` API 清单后再开 B1。
3. **桌面工作台**：`desktop/` 是单体 Electron，B5 只做只读展示与取消，不改架构；
   若第一周进度落后，B5 可降级为 P1，把 2 人天转给 B3/B4。
4. **Linux**：A6/B4 必须同一天开始，否则 B 的 CI 会等 A 的路径修复。
5. **不得伪造**：任何未实际运行的库标 `missing`/`blocked`；`formal_acceptance` 保持 `false`。

## 9. 立即可执行

- **A**：用 `benchmark/config.tinyxml2.json` 重跑 29 chunks 的 convert，产出首份真实 S0 报告。
- **B**：先做 B3 的授权清单与上传白名单（不依赖模型），同时用原版 `xmltest` 设计 B1 的映射表。
