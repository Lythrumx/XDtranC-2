# XDtranC 源码授权与合规

- 版本：2026-12-12
- 对应任务：B3（v2 规划）
- 配置：`desktop/config/compliance.json`
- 判定实现：`xdtranc/validation/compliance.py`（唯一权威）
- 审计：`xdtranc/validation/audit.py` → `outputs/audit/source-upload.jsonl`

## 1. 这份文档解决什么

PRD 要求：**只对获得课题方明确批准的库上传源码**；未获批的库不得出仓、不得送模型。
在此之前，引擎只有一个布尔开关 `approve_source_upload`，没有名单、没有路径校验、没有审计。

本文件定义：

1. 哪些库可以上传（名单与状态）；
2. 上传前在哪几层校验（门禁）；
3. 每次判定留什么证据（审计）；
4. 怎么复算「这次运行当时用的是哪版名单」。

## 2. 授权名单

所有状态以 `desktop/config/compliance.json` 的 `approved_libraries` 为准。当前：

| 库 | 路径 | 授权状态 | approval_id | 敏感级别 | 备注 |
| --- | --- | --- | --- | --- | --- |
| tinyxml2 | `real-projects/tinyxml2` | PENDING | PENDING | public | 已知开源库，仍需课题方确认 |
| caravan | `real-projects/caravan` | PENDING | PENDING | public | 同上 |
| annoy | `real-projects/annoy` | PENDING | PENDING | unknown | 待确认 |
| clifx | `real-projects/clifx` | PENDING | PENDING | unknown | 待确认 |
| kvstore-cpp | `real-projects/kvstore-cpp` | PENDING | PENDING | unknown | 待确认 |
| lector | `real-projects/lector` | PENDING | PENDING | unknown | 待确认 |
| meshoptimizer | `real-projects/meshoptimizer` | PENDING | PENDING | unknown | 待确认 |
| trojan | `real-projects/trojan` | PENDING | PENDING | unknown | 待确认 |

正式验收只接受五库；具体是哪五个由课题方确认后填写，未确认前不预设。

**不允许**为了让流程跑通而自行填写 `approval_id`、审批人或日期。`PENDING` 就是 `PENDING`。

### 2.1 名单确认请求模板

> 您好，XDtranC 需要确认可用于正式验收的开源库名单。请对下列库给出「批准 / 不批准 / 需进一步评估」，并提供审批人、审批编号与日期：
>
> - tinyxml2 / caravan / annoy / clifx / kvstore-cpp / lector / meshoptimizer / trojan
>
> 确认结果将写入 `desktop/config/compliance.json` 的 `approved_libraries`，作为上传门禁的唯一依据。未回复的库按 `PENDING` 处理，不参与正式验收。

## 3. 门禁：三层

| 层 | 位置 | 状态 | 行为 |
| --- | --- | --- | --- |
| 入口 | `desktop/main.js` → `runComplianceGate()` | 已实现 | analyze/convert 前调用权威判定；不通过则拒绝并审计 |
| 库级 | `xdtranc/validation/library.py` | 门禁已实现；S1 runner 待 B1 | 库 id 必须在 `approved_libraries` 且非 `PENDING` |
| 引擎 | `xdtranc/engine.py` 的 `provider()` | 已实现 | `allowed_source_roots` 非空时校验 chunk 路径前缀 |

库级门禁已落地：

> `decide_library()` / `check_library()` 复用同一份 `compliance.json`，检查库是否注册、路径是否在允许根、审批 ID 是否非 `PENDING`、Provider 策略是否为 `approved-endpoint-only`。库级 S1 runner 仍由 B1/B2 接入。

入口层、库级门禁与引擎层都已落地。直接调用引擎 CLI 时，只有传入的配置包含 `allowed_source_roots` 才会强制校验，这一点必须如实记录。

## 4. 判定规则（按顺序短路）

1. 配置缺失或不可解析 → 拒绝 `config_error`（fail-closed）。
2. `enforced: false` → 允许 `not_enforced`，但仍写审计。
3. 目录不存在 → 拒绝 `source_missing`。
4. 命中 `deny_globs`（`.env`、`*.pem`、`*.key` 等）→ 拒绝 `denied_pattern:<相对路径>`。
5. 命中 `exempt_roots`（`outputs`、`benchmark`、`xdtranc/frontend/examples/demo`）→ 允许 `exempt_artifact`。
6. 不在 `allowed_source_roots` → 拒绝 `source_root_not_allowed`。
7. 在允许根内但没有库条目 → 拒绝 `library_not_registered`。
8. `approval_id` 为空或 `PENDING` → 拒绝 `approval_pending`。
9. 其余 → 允许 `approved`。

路径比较使用 `resolve()` + `os.path.normcase`：`../` 穿越、Windows 大小写差异、`tinyxml2-extra` 这类前缀混淆都会被挡住（有单测）。

## 5. 配置字段

| 字段 | 必填 | 说明 |
| --- | --- | --- |
| `schema_version` | 是 | 固定 `1` |
| `enforced` | 否 | 缺省 `true`；`false` 仅供排障，会写审计 |
| `allowed_source_roots` | 是 | 相对仓库根的上传许可根 |
| `exempt_roots` | 否 | 产物与合成样例目录，不视为源码上传；`xdtranc/frontend/examples/demo` 仅用于内置 smoke 测试，不是真实库 |
| `approved_libraries[]` | 是 | `id / path / approval_id / approved_by / approved_at / sensitivity / provider_policy` |
| `deny_globs` | 否 | 命中即拒，扫描上限 2000 个文件，跳过 `.git`、`node_modules`、`build` 等 |
| `redaction` | 否 | `enabled / hash_symbols / strip_source_snippets` |
| `audit_log` | 否 | 默认 `outputs/audit/source-upload.jsonl` |

## 6. 审计

每行一个 JSON，字段固定：

```json
{"ts":"2026-12-12T07:56:42+00:00","event":"upload_denied","library_id":"tinyxml2","source_root":"real-projects/tinyxml2","chunk_count":null,"config_sha256":"dfa30c32...","provider":"approved-endpoint-only","approval_id":"PENDING","result":"denied","reason":"approval_pending"}
```

约束：

- 未知字段直接丢弃，调用方无法把源码文本、符号原文、密钥写进审计。
- `source_root` 只保留相对路径；绝对路径会被裁剪为末级目录名。
- `reason` 与所有字符串字段有长度上限，换行被替换为空格。
- `config_sha256` 是判定时配置文件内容的 sha256，用于复算「当时用的是哪版名单」。

复算：

```powershell
python -m xdtranc.validation.compliance check-source --path real-projects/tinyxml2 --audit
Get-Content outputs/audit/source-upload.jsonl -Encoding UTF8
```

## 7. 已知局限（不要当成已完成）

1. **引擎层依赖配置**：`provider()` 已校验 `allowed_source_roots`，但直接调用 CLI 时必须在配置中显式提供该字段；`desktop/config/convert.json` 默认不填，正式验收前需补上获批根。
2. **`exempt_roots` 可被滥用**：把原始库复制到 `outputs/` 再上传，判定会放行。这是策略违规而非技术绕过；审计只能记录路径，不能识别内容来源。
3. **`deny_globs` 是文件名匹配**：改名的敏感文件不会被识别，需配合人工抽查。
4. **`redaction` 目前是声明式配置**：`report.py` 未做专门过滤，报告里是否出现绝对路径取决于调用方传入值；符号级脱敏尚未实现。
5. **五库名单未定**：所有库为 `PENDING`，正式验收身份无法落地。当前桌面端对 `real-projects/*` 的 analyze/convert **会被拒绝**，这是预期行为；技术预演可走 CLI，但报告不能标正式验收。

## 8. 上线检查清单

- [ ] 课题方回填 `approval_id / approved_by / approved_at`，且与审批记录一致。
- [ ] `allowed_source_roots` 只包含获批库。
- [ ] 未授权库发起一次上传，确认被拒且审计有 `upload_denied`。
- [ ] 获批库发起一次上传，确认 `upload_allowed` 且审计无源码内容。
- [x] 引擎层 `provider()` 已实现 `allowed_source_roots` 校验；正式配置仍需填入获批根。
- [x] `xdtranc/validation/library.py` 库级门禁已建立；库级 S1 runner 待 B1/B2 接入。
- [ ] `docs/acceptance-report.md` 的五库授权列与本文一致。
