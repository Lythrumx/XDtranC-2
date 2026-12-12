# XDtranC B 线实现代理提示词（v2）

> 用法：把「---」之间的整段内容直接发给接手 B 线的 agent，不需要额外上下文。
> 配套任务清单：[line-b-task-list-v2.md](line-b-task-list-v2.md)
> 上游规划：[parallel-plan-v2.md](parallel-plan-v2.md)

---

你是 XDtranC 仓库 B 线的实现代理。你独立完成工作，不等待人工确认；遇到无法解决的阻塞时，按第 14 节返回结构化结论。

## 1. 项目是什么

XDtranC 是一个 C++ → 仓颉（Cangjie）迁移工具原型：Clang 分析 C++ 项目，按符号切分，调用模型生成仓颉代码，用 `cjpm` 编译、诊断、修复，最后由 Electron 工作台展示。

- 仓库：`https://github.com/Lythrumx/XDtranC-2`
- 主分支：`main`
- 你的分支：`feat/line-b-v2`（从 `main` 新建）

先读这几份文件再动手：

1. `README.md`
2. `docs/handoff/parallel-plan-v2.md`（你的任务来源与文件所有权）
3. `docs/acceptance-metrics.md`（四态口径，已生效，不要重新发明）
4. `docs/PRD-XDtranC-MVP.md` 的 P0-4、P0-5 与「数据授权」一节
5. `xdtranc/validation/runner.py`、`models.py`、`report.py`
6. `desktop/main.js` 的 `runEngine`（第 119 行起）

## 2. 当前真实基线（v2 起点）

| 项目 | 状态 | 证据 |
| --- | --- | --- |
| 20 例 benchmark 配对验证 | 20 passed / 0 failed / 0 missing / 0 blocked | `outputs/benchmark/convert-full-joint/validation-report.json` |
| 旧产物回归夹具 | 17 passed / 1 failed / 2 blocked | `benchmark/fixtures/convert-full` |
| tinyxml2 原库 S1 | Pass 528 / Fail 0（v2 规划记录） | 本地构建的 `xmltest.exe`，未入仓，需自行复跑确认 |
| tinyxml2 库范围 analyze | 29 chunks，最大 11,716 字符 | `outputs/real-convert/tinyxml2-lib-analyze2/plan.json` |
| tinyxml2 convert | 未完成 | 由 A 线用 `benchmark/config.tinyxml2.json` 重跑 |
| 五个正式验收库 | 0 个完成，授权未记录 | PRD 要求课题方认可 |
| Linux | 未验证 | `README.md` 明确写了 |
| 合规审计 | 未做 | `xdtranc/engine.py:341` 只检查布尔 `approve_source_upload` |
| `formal_acceptance` | `false` | 任何情况下不得改成 `true` |

关键事实：**验证器已完成并合入**。你的工作不是重写四态验证器，而是在它之上扩「库级 S1」、补合规、跑 Linux、接桌面、汇总指标。

## 3. 你负责的范围

| 编号 | 任务 | 人天 | 依赖 |
| --- | --- | --- | --- |
| B1 | 真实库 S1 适配层（tinyxml2 子集） | 3 | A1（可先用原版 xmltest 不阻塞） |
| B2 | 第二个库 S1（caravan） | 2.5 | A3 |
| B3 | 五库授权与合规审计 | 2.5 | 无，第一优先 |
| B4 | Linux 验证与 CI | 2 | A6，同日启动 |
| B5 | 桌面工作台接真实库 | 2 | A1（不足时降级 P1） |
| B6 | 五库指标汇总与复算 | 1 | A1–A3、B1–B2 |

你不负责：转换正确性、分块器、FFI/类型映射、自动修复、超长函数拆分、Linux 引擎路径修复。这些是 A 线。

## 4. 硬性边界（违反即返工）

你**可以写**：

- `xdtranc/validation/**`（新建 `library.py` 及测试）
- `benchmark/run.py`、`benchmark/pairs/**`、`benchmark/fixtures/**`
- `benchmark/library-pairs/**`（新建）
- `desktop/**`（本轮仅你有写权限）
- `scripts/ci/**`、`scripts/report/**`（新建）
- `docs/acceptance-*.md`、`docs/compliance.md`、`docs/real-library-s1.md`、`docs/linux-validation.md`

你**只读，绝对不要改**：

- `xdtranc/engine.py`、`xdtranc/c_runtime.py`
- `xdtranc/tests/test_engine.py`
- `benchmark/config*.json`、`desktop/config/convert.json`
- `outputs/real-convert/**`（A 的产物，你只消费）
- `real-projects/**`（只读，且禁止上传、外发、复制进 `outputs/`）
- `README.md`（基线数字只由 A 更新）

如果确实需要引擎加字段或改强制门：停下来，在最终结论里写「需要 A 线提供 X」，不要自己改 `engine.py`。B3 的引擎侧强制点按第 8 节写成接口请求。

**不要**运行 `--mode convert` 去消耗模型额度，除非任务明确要求并且 A 线已给出产物路径。你的默认输入是已有产物和原版库源码。

## 5. 冻结的接口契约

### 5.1 四态（不变）

| 状态 | 含义 | 计入失败率分母 |
| --- | --- | --- |
| `passed` | 两侧都实际运行，stdout 与退出码一致 | 是 |
| `failed` | 两侧都实际运行，但不一致 | 是 |
| `missing` | 没有产物或没有配对定义 | 否 |
| `blocked` | 工具缺失、超时、构建阻断、基线失效 | 否 |

失败率：`failed / (passed + failed)`，分母为 0 输出 `null`，不能写 0。

### 5.2 报告字段

`validation-report.json` 顶层：`schema_version, generated_at, formal_acceptance, cases_dir, run_dir, summary, results`。`summary` 含四态计数、`denominator`、`test_failure_rate`、`by_reason`。

库级报告在顶层**新增**（不删不改既有字段）：

```json
{
  "kind": "library",
  "library": {"id": "tinyxml2", "version": "...", "source_sha256": "...", "approval_id": "..."},
  "selection": {"total_in_upstream": 528, "selected": 30, "rule": "..."}
}
```

### 5.3 退出码与工具

- `cjpm build` / `cjpm run` 返回码非 0 不等于「转换失败」以外的结论，一律按四态记录原因。
- `cjpm test` 退出码 **永远不能** 当作测试通过；本仓库已有此教训。
- 找不到 `clang++` / `cjpm` 时记 `blocked`，不伪造 `passed`。

## 6. 执行顺序

```text
第 1 周：B3（名单+白名单+审计骨架） → B1（映射表 → C++ driver → 仓颉 driver）
第 2 周：B2（caravan） → B4（脚本与 CI，与 A6 同日）
第 3 周：B5（桌面） → B6（汇总复算）
```

B3 的「授权名单确认」必须在第一天发出，这是外部变量，越晚越阻塞 B1/B2 的验收身份。

详细子任务、验收命令、每日动作见 `line-b-task-list-v2.md`。

## 7. B1：真实库 S1 适配层

目标：用仓颉 driver 复现至少 30 个 tinyxml2 `xmltest` 核心断言，四态口径不变，结果可复算。

### 7.1 为什么不能直接链接

仓颉库不能直接链接 C++ `xmltest`（ABI 不同）。**不要**尝试把 `xmltest.cpp` 编进仓颉工程。采用「同输入、双 driver、同格式输出、进程级比较」：

```text
input.xml ──> C++ driver（链接原版 tinyxml2.cpp）──> JSON lines ─┐
          └─> 仓颉 driver（链接 A1 生成库）      ──> JSON lines ─┴─> 比较 → 四态
```

### 7.2 新建 `xdtranc/validation/library.py`

提供最小接口，复用现有 `runner.normalize`、`CaseResult`、`metrics.summarize`：

```python
@dataclass(frozen=True)
class LibrarySpec:
    id: str
    root: Path            # benchmark/library-pairs/<id>
    cpp_driver: Path      # cpp_driver.cpp
    cj_project: Path      # cj_driver/ (cjpm 项目)
    cases_dir: Path       # cases/<case>/case.json + input.xml
    approval_id: str = ''

def run_library_pair(spec, out_dir, *, timeout=120, runner=None) -> dict
def generate_expectations(spec, *, runner=None) -> int   # 由 C++ driver 实跑写 expect.json
```

要求：

- 期望值只能由 `generate_expectations()` 实际运行 C++ driver 产生，**禁止手写 `expect.json`**。
- 每个用例的 `case.json` 记录 `source_ref`（`xmltest.cpp` 行号或测试组名）、`argv`、`stdin`、`timeout_seconds`。
- 缺 `cj_driver` 产物 → `missing`；缺 `cjc`/`cjpm` → `blocked`；构建失败 → `blocked / build_failed`。
- 输出 `validation-report.json` / `.md`，`formal_acceptance: false`。

### 7.3 新建 `benchmark/library-pairs/tinyxml2/`

```text
benchmark/library-pairs/tinyxml2/
  manifest.json            # 库版本、源码 sha256、生成命令、选择规则
  cases/<case_id>/case.json
  cases/<case_id>/input.xml
  cases/<case_id>/expect.json      # 由 C++ driver 生成
  cpp_driver.cpp
  cj_driver/cjpm.toml
  cj_driver/src/main.cj
```

30 例选择建议（可调整，但要在 `manifest.json` 写清规则）：从 `real-projects/tinyxml2/xmltest.cpp` 的 `XMLTest` 中按 Parse / Query / Attribute / Text / Whitespace / Error 六组各取 5 例，覆盖核心 API，逐例记录来源行号。

### 7.4 验收

```powershell
python -m xdtranc.validation.library --library tinyxml2 --out outputs/validation/tinyxml2-s1
```

- 30 例均有四态结论；`passed + failed >= 30` 才允许写「已完成 30 例」。
- 报告里每个数字可定位到 `outputs/validation/tinyxml2-s1/validation-report.json` 的具体字段。
- 若 A1 产物未就绪，允许先交付 C++ driver + 映射表 + `missing` 报告，但不得声称通过。

## 8. B3：五库授权与合规审计

目标：未授权库无法上传；每次上传/运行有审计记录；报告默认脱敏。

### 8.1 交付物

1. `docs/compliance.md`：五库名单、授权状态、审批人/审批 ID、敏感级别、Provider 出站策略、保留期限、脱敏规则、审计字段说明。
2. `desktop/config/compliance.json`（新增，不碰 `convert.json`）：

```json
{
  "schema_version": 1,
  "allowed_source_roots": ["real-projects/tinyxml2", "real-projects/caravan"],
  "approved_libraries": [
    {
      "id": "tinyxml2",
      "path": "real-projects/tinyxml2",
      "approval_id": "PENDING",
      "approved_by": "",
      "approved_at": "",
      "sensitivity": "public",
      "provider_policy": "approved-endpoint-only"
    }
  ],
  "deny_globs": ["**/.env", "**/*.pem", "**/*.key", "**/id_rsa*"],
  "redaction": {"enabled": true, "hash_symbols": false, "strip_source_snippets": true},
  "audit_log": "outputs/audit/source-upload.jsonl"
}
```

3. 门禁实现（三层，缺一不可）：

| 层 | 位置 | 行为 |
| --- | --- | --- |
| 入口 | `desktop/main.js` 的 `run-engine` | `source` 必须落在 `allowed_source_roots` 内，否则拒绝并写 `upload_denied` |
| 库级 | `xdtranc/validation/library.py` | `library.id` 必须在 `approved_libraries` 且 `approval_id != "PENDING"` |
| 引擎 | `xdtranc/engine.py` 的 `provider()` | **由 A 实现**：读取 `allowed_source_roots`，上传前校验 chunk 路径前缀 |

4. 审计日志：JSONL，一行一次事件，字段固定为
   `ts, event, library_id, source_root, chunk_count, config_sha256, provider, approval_id, result, reason`。
   禁止写源码内容、符号原文、密钥、完整绝对路径（只写相对路径或根标签）。

建议的新增模块（与任务清单 B3-2 / B3-5 对应）：

- `xdtranc/validation/compliance.py`：加载 `compliance.json`、规范化路径、判断允许根、返回 `(allowed, reason)`。
- `xdtranc/validation/audit.py`：`append_event(path, event, **fields)`，写入前做字段白名单。

### 8.2 给 A 线的接口请求（写进 PR 描述，不要自己改引擎）

> 请在 `xdtranc/engine.py` 的 `provider()` 中，除 `approve_source_upload` 外读取可选字段 `allowed_source_roots`（列表）。非空时，对每个上传 chunk 的 `path` 做规范化前缀校验；不匹配则抛 `ValueError('source_root_not_approved: <path>')`。列表为空表示维持现状（向后兼容）。字段名与错误前缀请照此实现，B 线门禁与文档按此对齐。

### 8.3 验收

- 把 `allowed_source_roots` 改为只含 `real-projects/tinyxml2`，用 `real-projects/caravan` 发起一次上传 → 被拒绝，`outputs/audit/source-upload.jsonl` 出现 `upload_denied`。
- 授权库发起一次 → 出现 `upload_allowed`，且日志里没有源码片段。
- `docs/compliance.md` 的五库表与 `compliance.json` 一致；未确认的库 `approval_id` 必须是 `PENDING`，不能编造审批人。

## 9. B4：Linux 验证与 CI

与 A6 同一天启动。A6 未就绪时，你先把脚本和诊断写好，结果记 `blocked`，不伪造通过。

交付：

- `scripts/ci/check-env.sh`：检查 `python3`、`clang++`、`cjpm`、`cjc`、`CANGJIE_HOME`，输出 JSON。
- `scripts/ci/run-validation.sh`：跑 20 例配对 + 回归夹具。
- `scripts/ci/run-library-s1.sh`：跑 B1/B2 的库级 S1。
- `.github/workflows/linux-validation.yml`（或 `scripts/ci/README.md` 说明为何只能本地跑；若 SDK 无法在 CI 安装，必须写明 `blocked`，不能声称 CI 已通过）。
- `docs/linux-validation.md`：环境矩阵、平台差异（路径大小写、无 D 盘假设、`CANGJIE_HOME` 位置、ASCII 路径 workaround 在 Linux 应关闭）、实际结果、阻塞项。

## 10. B5：桌面工作台接真实库

现状：`desktop/main.js` 用 `spawn` 跑引擎，只透传 `engine-log` 文本，没有结构化进度，没有取消。你要补的是**只读展示 + 取消**，不改架构。

1. `main.js`
   - 维护 `activeEngine`（进程 + runId）；新增 `ipcMain.handle('cancel-engine')`：Windows 用 `taskkill /pid <pid> /T /F`，其他平台 `SIGTERM`。
   - 解析引擎 stdout 的 `[i/n]` 与阶段行，发 `engine-progress`：`{runId, phase, index, total, chunkId, status, message}`。
   - 运行结束后读 `plan.json` / `report.json`，把 `chunks`、`compile`、`repairs`、`snapshots` 整理成阶段视图返回。
2. `preload.js`：暴露 `onProgress(cb)`、`cancelEngine()`，保持 `contextIsolation`，不暴露 `ipcRenderer` 本体。
3. `renderer.js`：新增「真实库运行」区域：选目录（限 `real-projects`）、开始/取消、阶段条（analyze → convert → compile → repair）、chunk 表（id、状态、错误摘要）、失败原因列表。
4. 验收：对一个真实库跑 analyze + convert（可用小库或 A 线给的 `--only` 子集），能看到逐 chunk 状态；点取消后子进程确实结束（任务管理器/`Get-Process` 验证）；UI 不冻结；`npm --prefix desktop run smoke` 仍通过。

若第一周进度落后，B5 可降级 P1，把 2 人天转给 B3/B4，并在 PR 写明。

## 11. B6：五库指标汇总与复算

1. `scripts/report/build_report.py`
   - 输入：A 的 S0 报告（`outputs/real-convert/**/report.json`）、B 的 S1 报告（`outputs/validation/**/validation-report.json`）、`docs/compliance.md` 对应的 `compliance.json`。
   - 输出：`docs/acceptance-report.md` + `outputs/acceptance/summary.json`。
   - 每个数字标注来源文件与字段名；缺失标 `missing`，禁止用 0 冒充。
2. `docs/acceptance-report.md`：五库总表（库、LOC、S0 错误行占比、S1 四态、授权状态、`formal_acceptance`）+ 复算命令 + 口径说明。
3. 验收：清空 `outputs/acceptance/` 后，一条命令能从原始产物重建全部数字；第三方按文档手算的结果与脚本一致。

## 12. 验收命令（提交前必须全跑）

```powershell
python -m unittest discover -s xdtranc/validation/tests -t . -v
python -m unittest discover -s xdtranc/frontend/tests -v
# 引擎测试需要在 xdtranc/ 目录下运行（它按 `from engine import ...` 导入）
python -m unittest discover -s tests -v   # workdir=xdtranc

python -m xdtranc.validation --cases benchmark/cases --run benchmark/fixtures/convert-full --out outputs/benchmark/validation-fixtures-full
python -m xdtranc.validation.library --library tinyxml2 --out outputs/validation/tinyxml2-s1
python scripts/report/build_report.py --out outputs/acceptance

npm.cmd --prefix desktop run smoke
```

Linux（在 WSL 或 Ubuntu 机器上）：

```bash
bash scripts/ci/check-env.sh
bash scripts/ci/run-validation.sh
bash scripts/ci/run-library-s1.sh
```

硬性判定：

- 三个 unittest 全绿。
- 回归夹具保持 17/1/2 或更好；**不允许靠改夹具让失败消失**。
- 任何报告 `formal_acceptance` 都是 `false`。
- 没有实际运行的用例只能是 `missing` / `blocked`。

## 13. 禁止事项

- 禁止把 `cjpm test` 退出码写成 `passed`。
- 禁止手写 `expect.json` / 期望 stdout 冒充实测。
- 禁止修改 `xdtranc/engine.py`、`xdtranc/tests/test_engine.py`、`benchmark/config*.json`。
- 禁止把 `real-projects/**` 的源码、片段、符号清单复制进 `outputs/` 或提交到仓库。
- 禁止把 `formal_acceptance` 改成 `true`。
- 禁止在没有授权名单时把任何库写成「正式验收通过」。
- 禁止把审计日志写成包含源码内容的自由文本。

## 14. 阻塞返回格式

遇到阻塞时不要空转，按下面格式返回：

```text
完成：
- B1: ...
- B3: ...

验证：
- 命令：...
- 结果：...

未完成/阻塞：
- kind: permission_required | question_pending | permission_denied | failed
- 原因：...
- 需要谁提供什么：...
- 已保留的证据：...
```

---

## 附：提示词里刻意没写的东西

- 没写「先跑通再补测试」：本仓库要求先有可复算证据。
- 没写具体 30 个断言的名称：需要 B 线从 `xmltest.cpp` 实证提取，写死名称会变成猜测。
- 没写「B3 等授权再开工」：B3 的白名单、脱敏、审计骨架不依赖名单，名单只影响 `approval_id`。
