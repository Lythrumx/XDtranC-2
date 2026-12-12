# XDtranC B 线任务清单 v2

- 版本：2026-12-03
- 对应规划：[parallel-plan-v2.md](parallel-plan-v2.md)
- 对应提示词：[line-b-agent-prompt-v2.md](line-b-agent-prompt-v2.md)
- 总量：B1–B6 共 **13 人天**
- 口径：1 人天 = 6 小时有效编码 + 验证，不含模型等待

## 0. 使用方式

- 每条子任务都能单独勾选完成，完成标准是「有可复算证据」，不是「代码写了」。
- 标 `[P0]` 的是第一周必须起步的项；标 `[BLOCKED-BY]` 的写明依赖谁。
- 任何未实际运行的结论只能记 `missing` / `blocked`，`formal_acceptance` 永远是 `false`。

## 1. 总览

| 编号 | 任务 | 人天 | 依赖 | 首日动作 | 完成证据 |
| --- | --- | --- | --- | --- | --- |
| B3 | 五库授权与合规审计 | 2.5 | 无 | 发名单确认 + 建 compliance.json | 未授权库被拒 + 审计 JSONL |
| B1 | tinyxml2 库级 S1 | 3 | A1（可先做映射） | 读 xmltest.cpp 出映射表 | 30 例四态报告 |
| B2 | caravan 库级 S1 | 2.5 | A3 | 复用 B1 适配层 | 第二份四态报告 |
| B4 | Linux 验证与 CI | 2 | A6（同日启动） | 写 check-env.sh | Linux 脚本 + 差异报告 |
| B5 | 桌面接真实库 | 2 | A1（可降级 P1） | 加 cancel-engine | 逐 chunk 状态 + 取消生效 |
| B6 | 五库指标汇总 | 1 | A1–A3、B1–B2 | 定报告模板 | 一键复算一致 |

依赖图：

```text
B3 ──────────────┐
                 ├──> B6
B1 ──> B2 ───────┤
B4 ──────────────┘
B1 ──> B5
```

## 2. B3：五库授权与合规审计（2.5 人天，第一优先）

> 进展（2026-12-12）：配置、判定模块、审计、桌面入口门禁、引擎层 `allowed_source_roots`、库级 `library.py` 门禁、单测、文档已落地。
> 仍待外部输入：课题方五库名单与审批 ID；B1/B2 的库级 S1 runner 接入。
> 已完成部分见 `docs/compliance.md` 与 `outputs/audit/source-upload.jsonl`。

### B3-1 授权名单确认 `[P0]`（0.25）

- [x] 从 PRD / 课题方材料整理五库候选：`tinyxml2`、`caravan`、`annoy`、`meshoptimizer`、`clop`/`clifx`/`lector`/`kvstore-cpp`/`trojan` 中按课题方口径确认。
- [x] 产出 `docs/compliance.md` 的「名单确认表」：库名、用途、授权状态（`APPROVED` / `PENDING` / `REJECTED`）、审批人、审批 ID、日期。
- [ ] 给课题方发一份确认请求（模板写进文档附录），明确回复截止时间（建议第 1 周周三）。
- [x] 未回复的库一律 `PENDING`，不得推断为已授权。

验收：文档里每个库都有状态，没有空白格；`PENDING` 的库在后续任务里不能标「正式验收」。

### B3-2 合规配置（0.5）

- [x] 新增 `desktop/config/compliance.json`（字段见提示词 8.1），不改 `desktop/config/convert.json`。
- [x] `allowed_source_roots` 先只放已确认库；`deny_globs` 覆盖 `.env`、`*.pem`、`*.key`、`id_rsa*`。
- [x] `approved_libraries[].approval_id` 未确认时写 `PENDING`，`approved_by` / `approved_at` 留空。
- [x] 写一个只读校验函数（放 `xdtranc/validation/compliance.py`）：加载配置、规范化路径、判断是否在允许根内、返回 `(allowed, reason)`。

验收：单测覆盖「在根内 / 在根外 / 路径穿越 `../` / 大小写差异」四种情况。

### B3-3 上传白名单门禁（0.75）

- [x] `desktop/main.js` 的 `run-engine`：`source` 解析后必须落在 `allowed_source_roots` 内，否则抛错并写 `upload_denied` 审计。
- [x] `xdtranc/validation/library.py`：库 id 必须在 `approved_libraries` 且 `approval_id != "PENDING"`；库级 S1 runner 仍待 B1/B2 接入。
- [x] 给 A 线提接口请求（提示词 8.2），在 PR 描述里单列，不自己改 `engine.py`。
- [x] 引擎层 `provider()` 已支持 `allowed_source_roots` 并接入 chunk 路径校验。
- [x] 门禁失败的错误信息只含相对路径与库 id，不含源码。

验收：未授权库发起一次运行 → 被拒绝；`outputs/audit/source-upload.jsonl` 有 `upload_denied` 且 reason 明确。

### B3-4 脱敏规则（0.5）

- [x] 定义报告/日志脱敏口径：只写相对路径、文件 hash、符号计数；不写源码片段、完整绝对路径、密钥。
- [ ] `validation/report.py` 输出前过滤：`source_root` 只保留根标签（如 `real-projects/tinyxml2`），不写用户目录。
- [x] `docs/compliance.md` 写明「哪些字段允许出仓、哪些只能本地保留」。

验收：随机抽一份报告，`grep` 用户目录路径、`.env` 值、源码行内容均为 0 命中。

### B3-5 审计日志（0.5）

- [x] 新增 `xdtranc/validation/audit.py`：`append_event(path, event, **fields)`，JSONL，字段固定（提示词 8.1）。
- [ ] 事件覆盖：`upload_allowed`、`upload_denied`、`run_start`、`run_end`（前两个已接，后两个待 B5 运行生命周期接入）。
- [x] 写入前做字段白名单，未知字段丢弃，防止源码内容混入。
- [x] `config_sha256` 记录合规配置指纹，便于复算「当时用的是哪版名单」。

验收：连续跑两次，JSONL 行数与事件数一致；字段集合与文档一致；无源码内容。

### B3-6 合规文档与测试（0.5→已含在上述）

- [x] `docs/compliance.md` 定稿：五库表、Provider 出站策略、保留期限、审计字段、复算方法。
- [x] 新增 `xdtranc/validation/tests/test_compliance.py`：白名单、脱敏、审计字段三类用例（13 例通过）。
- [ ] PR 里写清楚「引擎侧强制点待 A 提供」，不假装三层已完成。

## 3. B1：tinyxml2 库级 S1（3 人天）

> 前置：A1 的 convert 产物用于仓颉 driver；但映射表和 C++ driver 不依赖 A1，第一天就能开工。

### B1-1 映射表（0.5）

- [ ] 读 `real-projects/tinyxml2/xmltest.cpp`，按测试组归类：Parse / Query / Attribute / Text / Whitespace / Error。
- [ ] 每组选 5 个可数据驱动的断言，共 30 个；记录 `source_ref`（行号或测试组+断言名）。
- [ ] 产出 `benchmark/library-pairs/tinyxml2/manifest.json` 的 `selection` 段：总数 528、选中 30、规则、排除原因。
- [ ] 明确不可数据驱动的断言（依赖全局状态、文件系统副作用）并写排除理由。

验收：30 个候选都能对应到 `xmltest.cpp` 的具体位置，没有「凭印象」。

### B1-2 用例数据（0.5）

- [ ] 建 `benchmark/library-pairs/tinyxml2/cases/<id>/case.json`：`id, source_ref, argv, stdin, timeout_seconds`。
- [ ] 建 `input.xml`：每个用例一个最小可复现输入。
- [ ] `expect.json` 先留空，由 B1-3 的 C++ driver 实跑生成，禁止手写。

验收：30 个目录齐全；`case.json` 字段与 `CaseSpec` 兼容。

### B1-3 C++ 参考 driver（1）

- [ ] `benchmark/library-pairs/tinyxml2/cpp_driver.cpp`：链接原版 `real-projects/tinyxml2/tinyxml2.cpp`，读 `input.xml`，执行 `source_ref` 对应断言，输出一行 JSON。
- [ ] 输出格式固定：`{"case_id":..., "ok":true/false, "value":..., "error":...}`，字段顺序无关。
- [ ] `generate_expectations()` 调用它，把结果写入各 `expect.json`，并在 `manifest.json` 记录生成命令与源码 sha256。
- [ ] 编译脚本写入 `scripts/ci/build-library-driver.ps1`（Windows）与 `.sh`（Linux）。

验收：同一输入连跑两次，输出一致；`expect.json` 的 `generated_by` 字段指向本次命令。

### B1-4 仓颉 driver（0.75）

- [ ] `benchmark/library-pairs/tinyxml2/cj_driver/` 建 cjpm 项目，依赖 A1 生成的库（路径写进 `cjpm.toml`，不复制源码）。
- [ ] 实现 30 个断言的等价操作，输出与 C++ driver 相同的 JSON 行。
- [ ] 找不到 A1 产物时构建失败 → 记 `blocked / build_failed`，不改期望值。

验收：`cjpm build` 通过；单例运行输出可被 `library.py` 解析。

### B1-5 `library.py` 与报告（0.25）

- [ ] 实现 `LibrarySpec`、`run_library_pair()`、`generate_expectations()`，复用现有四态与 `summarize()`。
- [ ] 报告顶层加 `kind: "library"` 与 `library` 段；`formal_acceptance: false`。
- [ ] CLI：`python -m xdtranc.validation.library --library tinyxml2 --out outputs/validation/tinyxml2-s1`。
- [ ] 单测：缺产物 → `missing`；缺 SDK → `blocked`；期望不一致 → `failed`；一致 → `passed`。

验收：报告 30 例全部有四态结论；`passed + failed >= 30` 才允许写「已完成」。

## 4. B2：caravan 库级 S1（2.5 人天）

### B2-1 库结构适配（0.75）

- [ ] 读 `real-projects/caravan/{include,src,test}`，确认测试入口与可数据驱动范围。
- [ ] `benchmark/library-pairs/caravan/manifest.json`：版本、源码 hash、选择规则。
- [ ] 目标 15–20 例（caravan 规模小于 tinyxml2），不足部分写 `missing` 并说明原因，不凑数。

### B2-2 双 driver（1）

- [ ] C++ driver 链接 `real-projects/caravan/src` 原版实现。
- [ ] 仓颉 driver 依赖 A3 的 S0 产物；API 形状以 A3 冻结的 `public` 清单为准。
- [ ] 若 A3 的 API 形状不稳定，先交 C++ driver + 映射表，仓颉侧记 `blocked / upstream_api_unstable`。

### B2-3 报告与交叉核对（0.75）

- [ ] 输出 `outputs/validation/caravan-s1/validation-report.json`。
- [ ] 与 A3 的 S0 报告做交叉核对：S0 编译通过但 S1 构建失败 → 记录差异原因，不互相掩盖。
- [ ] `docs/real-library-s1.md` 增加 caravan 段：用例数、四态、阻塞项、与 tinyxml2 的差异。

验收：第二份报告可独立复算；与 A3 的差异有书面解释。

## 5. B4：Linux 验证与 CI（2 人天）

> 依赖裁决：v2 规划第 6 节要求「A6/B4 同一天启动」，但第 3 节节奏把 A6 放在第 3 周。按「同日启动」执行更稳：
> A6 应提前到第 2 周 D6，与 B4-1 同日；若 A6 无法提前，B4 的 D6–D9 只交脚本/CI 骨架，
> **真实 Linux 运行顺延到第 3 周 D11 与 A6 同日**，期间结论一律记 `blocked`，不算 B4 完成。

### B4-1 环境检查（0.5）

- [ ] `scripts/ci/check-env.sh`：`python3`、`clang++`、`cjpm`、`cjc`、`CANGJIE_HOME`，输出 JSON（`found: true/false, version, path`）。
- [ ] 退出码：全部就绪 0，缺关键工具 1（不静默）。

### B4-2 验证脚本（0.75）

- [ ] `scripts/ci/run-validation.sh`：20 例配对 + `benchmark/fixtures/convert-full` 回归。
- [ ] `scripts/ci/run-library-s1.sh`：B1/B2 库级 S1，缺产物自动 `missing`。
- [ ] 脚本统一 `set -euo pipefail`，输出目录参数化，不写死 Windows 路径。

### B4-3 CI（0.5）

- [ ] 优先 GitHub Actions `ubuntu-latest`；若仓颉 SDK 无法在 CI 安装，写 `.github/workflows/linux-validation.yml` 的 `check-env` 步骤 + `docs/linux-validation.md` 说明为何只能本地跑。
- [ ] 任何情况下不得写「CI 已通过」而没有实际运行记录。

### B4-4 平台差异报告（0.25）

- [ ] `docs/linux-validation.md`：路径大小写、无 D 盘假设、`CANGJIE_HOME`、ASCII 路径 workaround 在 Linux 应关闭、动态库路径。
- [ ] 记录实际命令、实际输出摘要、阻塞项与责任线（A6/B4）。

验收：在 Ubuntu/WSL 上跑一次，报告里的命令可原样复现；阻塞项有 owner。

## 6. B5：桌面工作台接真实库（2 人天）

### B5-1 主进程（0.75）

- [ ] `main.js` 维护 `activeEngine`；新增 `cancel-engine`：Windows `taskkill /pid <pid> /T /F`，其他 `SIGTERM`。
- [ ] 解析 stdout 的 `[i/n]` 与阶段行，发 `engine-progress` 结构化事件。
- [ ] 运行结束读 `plan.json` / `report.json`，整理 `chunks`、`compile`、`repairs`、`snapshots` 为阶段视图。
- [ ] `preload.js` 暴露 `onProgress`、`cancelEngine`，不暴露 `ipcRenderer` 本体。

### B5-2 渲染层（1）

- [ ] `renderer.js` 新增「真实库运行」区域：选目录（限 `real-projects`）、开始/取消、阶段条、chunk 表、失败原因列表。
- [ ] chunk 表字段：id、状态（pending/running/ok/failed/unsupported）、错误摘要、耗时。
- [ ] 取消后按钮复位，日志保留，状态标「已取消」而不是「失败」。
- [ ] 不改现有布局与样式体系，只加区块。

### B5-3 验证（0.25）

- [ ] 对真实库跑 analyze + convert（可用 `--only` 子集），看到逐 chunk 状态。
- [ ] 点取消后 `Get-Process python` 无残留；UI 不冻结。
- [ ] `npm.cmd --prefix desktop run smoke` 通过。

验收：录一段操作路径写进 PR（命令 + 截图/日志摘要），不写「目测正常」。

## 7. B6：五库指标汇总与复算（1 人天）

### B6-1 汇总脚本（0.5）

- [ ] `scripts/report/build_report.py`：读 S0 报告、S1 报告、`compliance.json`，输出 `outputs/acceptance/summary.json` 与 `docs/acceptance-report.md`。
- [ ] 每个数字带 `source`（文件路径 + 字段名）；缺失字段输出 `null` 并标 `missing`，不写 0。
- [ ] 支持 `--only tinyxml2` 与 `--out`，便于单库复算。

### B6-2 报告与复算（0.5）

- [ ] `docs/acceptance-report.md`：五库总表、口径、复算步骤、`formal_acceptance: false`。
- [ ] 「第三方复算」段：从原始产物手算一个库的一个指标，与脚本结果对照。
- [ ] 清空 `outputs/acceptance/` 后重跑，输出逐字节可重建（时间戳字段除外）。

验收：换一台机器按文档执行，数字一致；不一致的地方能定位到具体产物。

## 8. 周节奏与每日动作

### 第 1 周（B3 + B1 起步）

| 天 | 上午 | 下午 |
| --- | --- | --- |
| D1 | B3-1 发名单确认；B3-2 建 compliance.json | B1-1 读 xmltest.cpp 出映射表 v0 |
| D2 | B3-3 入口门禁 + 给 A 的接口请求 | B1-2 建 30 个用例目录与输入 |
| D3 | B3-4 脱敏 + B3-5 审计 | B1-3 C++ driver 骨架 |
| D4 | B3-6 文档与单测 | B1-3 期望值生成跑通 |
| D5 | B1-4 仓颉 driver（等 A1 产物则先搭工程） | 周结：B3 可演示拒绝+审计；B1 映射表冻结 |

### 第 2 周（B2 + B4）

| 天 | 上午 | 下午 |
| --- | --- | --- |
| D6 | B1-5 报告收口；B2-1 caravan 结构 | B4-1 环境检查脚本 |
| D7 | B2-2 C++ driver | B4-2 验证脚本 |
| D8 | B2-2 仓颉 driver | B4-3 CI / 本地说明 |
| D9 | B2-3 报告 + 与 A3 交叉核对 | B4-4 差异报告（真实运行若等 A6，标 `blocked`） |
| D10 | 补 B1/B2 缺口 | 周结：两份 S1 报告 + Linux 脚本就绪 |

### 第 3 周（B5 + B6）

| 天 | 上午 | 下午 |
| --- | --- | --- |
| D11 | B5-1 主进程 + 取消 | B5-2 渲染层骨架 |
| D12 | B5-2 chunk 表 + 失败原因 | B5-3 验证 |
| D13 | B6-1 汇总脚本 | B6-2 报告与复算 |
| D14 | 全量验收命令回归 | PR 描述、阻塞清单、演示材料 |
| D15 | 缓冲 / 修阻塞 | 交付 |

## 9. 跨线接口清单

### B 需要 A 提供

| 编号 | 内容 | 时间 | 阻塞什么 |
| --- | --- | --- | --- |
| A→B-1 | A1 的 `tinyxml2-lib-convert` 产物 + 冻结的 `public` API 清单 | 第 1 周 D3 | B1-4 仓颉 driver |
| A→B-2 | A3 的 `caravan` S0 产物 + API 清单 | 第 2 周 D6 | B2-2 |
| A→B-3 | `engine.py` 的 `allowed_source_roots` 校验（提示词 8.2） | 第 1 周 D4 | B3 三层门禁的第三层 |
| A→B-4 | A6 的 Linux 路径修复 | 第 2 周 D6 | B4 真实运行 |

### A 需要 B 提供

| 编号 | 内容 | 时间 |
| --- | --- | --- |
| B→A-1 | 库级 S1 失败分类（编译/类型/FFI），供 A2 收敛 | 第 2 周起每周 |
| B→A-2 | 桌面需要的 `plan.json` / `report.json` 字段清单 | 第 1 周 D5 |
| B→A-3 | 合规接口请求的字段名与错误前缀 | 第 1 周 D2 |

## 10. 交付物清单

| 类型 | 路径 | 归属 |
| --- | --- | --- |
| 合规配置 | `desktop/config/compliance.json` | B3 |
| 合规文档 | `docs/compliance.md` | B3 |
| 审计日志 | `outputs/audit/source-upload.jsonl`（不提交） | B3 |
| 库级适配层 | `xdtranc/validation/library.py` | B1 |
| 库级对 | `benchmark/library-pairs/tinyxml2/**` | B1 |
| 库级对 | `benchmark/library-pairs/caravan/**` | B2 |
| S1 报告 | `outputs/validation/tinyxml2-s1/**`、`outputs/validation/caravan-s1/**` | B1/B2 |
| Linux 脚本 | `scripts/ci/**` | B4 |
| Linux 文档 | `docs/linux-validation.md` | B4 |
| 桌面改动 | `desktop/main.js`、`preload.js`、`renderer.js` | B5 |
| 汇总脚本 | `scripts/report/build_report.py` | B6 |
| 验收报告 | `docs/acceptance-report.md`、`outputs/acceptance/summary.json` | B6 |
| S1 说明 | `docs/real-library-s1.md` | B1/B2 |

不提交：`outputs/` 运行产物、`node_modules`、审计日志原文、任何源码副本。

## 11. 风险与降级

| 风险 | 触发信号 | 降级动作 |
| --- | --- | --- |
| 五库授权迟迟不定 | D3 仍无回复 | B1/B2 只做技术预演，报告写 `PENDING`，B6 不标正式验收 |
| A1 产物延迟 | D3 无 convert 报告 | B1 先交 C++ driver + 映射表 + `missing` 报告 |
| A3 产物延迟 | D6 无 caravan S0 | B2 顺延，B4 提前，B1 补用例 |
| 仓颉 driver ABI 不通 | D4 构建失败 | 退回进程级比较（本方案已如此），不改 ABI 链接 |
| 桌面工作量超预期 | D11 未完成主进程 | B5 降 P1，2 人天转 B3/B4，PR 写明 |
| Linux SDK 装不上 | D7 check-env 失败 | 出本地脚本 + `blocked` 报告，不声称 CI 通过 |
| A6 与 B4 周次冲突 | D6 A6 未启动 | 按第 5 节裁决：B4 先交骨架，真实运行顺延至 D11 |

## 12. 完成定义（DoD）

B 线整体完成需同时满足：

- [ ] B3：未授权库被拒、审计 JSONL 可复算、`docs/compliance.md` 五库状态齐全。
- [ ] B1：tinyxml2 至少 30 例四态报告，期望值由 C++ driver 生成。
- [ ] B2：caravan 第二份报告，与 A3 差异有解释。
- [ ] B4：Linux 脚本可跑，结论为通过或明确 `blocked`，无伪造。
- [ ] B5：真实库运行可见逐 chunk 状态，取消真生效。
- [ ] B6：一条命令重建五库指标，第三方可复算。
- [ ] 所有报告 `formal_acceptance: false`。
- [ ] 三个 unittest + desktop smoke 全绿。
- [ ] PR 描述含：改了什么、跑了什么、真实输出摘要、未完成项、跨线依赖。
