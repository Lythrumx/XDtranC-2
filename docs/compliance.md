# 数据授权与合规审计（B3）

- 更新时间：2026-12-03
- 状态：骨架已实现，**0 个库完成正式授权**，`formal_acceptance: false`
- 配置：`desktop/config/compliance.json`
- 审计：`outputs/audit/source-upload.jsonl`（本地运行产物，不提交）

## 1. 五库授权状态

五库名单由课题方提供；当前仓库只确认 `tinyxml2` 与 `caravan` 两个路径，其余三个**不编造名称**，等课题方补充。

| 库 | 路径 | 授权状态 | approval_id | 敏感级别 | Provider 出站策略 |
| --- | --- | --- | --- | --- | --- |
| tinyxml2 | `real-projects/tinyxml2` | PENDING | `PENDING` | public | approved-endpoint-only |
| caravan | `real-projects/caravan` | PENDING | `PENDING` | unknown | approved-endpoint-only |
| 待课题方提供 #3 | — | PENDING | `PENDING` | — | — |
| 待课题方提供 #4 | — | PENDING | `PENDING` | — | — |
| 待课题方提供 #5 | — | PENDING | `PENDING` | — | — |

`approval_id: "PENDING"` 表示只能做技术预演，不能写成“正式验收通过”。`approved_by` / `approved_at` 为空，表示没有编造审批人。

`allowed_source_roots` 默认只含 `xdtranc/frontend/examples/demo` 与 `real-projects/tinyxml2`；`real-projects/caravan` 仍是 `PENDING`，未列入允许根，入口会直接拒绝。等课题方给出 `approval_id` 后，再同时更新允许根与库级状态。

## 2. 三层门禁

| 层 | 位置 | 当前行为 |
| --- | --- | --- |
| 入口 | `desktop/main.js` 的 `run-engine` + `desktop/compliance.js` | `source` 必须是 `allowed_source_roots` 下的真实路径；符号链接按 `realpath` 解析；命中 `deny_globs` 拒绝；`convert` 还要求库已授权，`PENDING` 直接拒绝；拒绝时写 `upload_denied` |
| 库级 | `xdtranc/validation/compliance.py` 的 `check_library()` | `library.id` 必须存在且 `approval_id != PENDING`；否则 `library_not_approved` / `library_approval_pending` |
| 引擎 | `xdtranc/engine.py` 的 `provider()` | **A 线未实现**，见第 5 节接口请求 |

入口门禁对 `analyze` 也生效（源码可读性），但只有 `convert` 会写 `upload_allowed`，且要求 `approval_id != PENDING`。`xdtranc/frontend/examples/demo` 是合成样例，单独列入允许根并以 `library_id=synthetic` 放行，保证 `npm run smoke` 不被真实库授权阻塞。默认两个真实库都是 `PENDING`，所以真实库 `convert` 会被拒绝；要演示 `upload_allowed`，必须先在 `compliance.json` 填一个有效 `approval_id`。

## 3. 审计日志

- 路径：`outputs/audit/source-upload.jsonl`，一行一个 JSON 对象。
- 字段固定为：`ts, event, library_id, source_root, chunk_count, config_sha256, provider, approval_id, result, reason`。
- 不写源码内容、符号原文、密钥、完整绝对路径；`source_root` 只写相对根标签，绝对路径值会被清空。
- `reason` 只接受 `[A-Za-z0-9_.:-]` 形式的稳定原因码；其他内容写成 `invalid_reason`，避免把源码片段带进日志。
- `event` 当前使用：`upload_allowed`、`upload_denied`。
- `config_sha256` 是本次 `compliance.json` 的 SHA-256，用于把审计行绑定到具体配置版本。

示例（本地生成，不提交）：

```json
{"ts":"2026-12-03T12:00:00+00:00","event":"upload_denied","library_id":"caravan","source_root":"","chunk_count":0,"config_sha256":"...","provider":"gpt-6.2-sol","approval_id":"PENDING","result":"denied","reason":"source_root_not_approved"}
```

## 4. 脱敏与保留

- `redaction.strip_source_snippets: true`：审计与报告默认不写源码片段。
- `redaction.hash_symbols: false`：符号名暂不改写；正式验收前由课题方决定是否开启。
- `deny_globs`：`.env`、`*.pem`、`*.key`、`id_rsa*` 一律拒绝。
- 保留期限：课题方未确认，状态为 `PENDING`；当前只保留本地运行日志，不提交仓库。
- Provider 出站：仅限 `approved-endpoint-only`；禁止未经授权自动云端兜底。

## 5. 给 A 线的接口请求

> 请在 `xdtranc/engine.py` 的 `provider()` 中，除 `approve_source_upload` 外读取可选字段 `allowed_source_roots`（列表）。非空时，对每个上传 chunk 的 `path` 做规范化前缀校验；不匹配则抛 `ValueError('source_root_not_approved: <path>')`。列表为空表示维持现状（向后兼容）。字段名与错误前缀请照此实现，B 线门禁与文档按此对齐。

## 6. 验证

```powershell
python -m unittest discover -s xdtranc/validation/tests -v
node desktop/tests/compliance.test.js
```

预期：

- 允许根内路径 → `allowed=True`，`library_id=tinyxml2`。
- `real-projects/caravan` 不在允许根 → `source_root_not_approved`。
- `.env` / `id_rsa` → `source_path_denied`。
- 工作区外路径 → `source_outside_workspace`。
- `approval_id=PENDING` → `library_approval_pending`。
- 审计 JSONL 只含固定字段，`SECRET`、`api_key`、`C:\secret` 不落盘。

真实库入口验收依赖 `real-projects/tinyxml2` 与 `real-projects/caravan`；当前工作区没有这两个目录，因此“用 caravan 发起上传被拒”的 Electron 实跑记为 `blocked`，但 Node/Python 门禁已用临时目录覆盖同一逻辑。

## 7. 本轮验证记录（2026-12-03）

- `python -m unittest discover -s xdtranc/validation/tests -v`（Python 3.11.9）→ **Ran 31, OK**。
- `node desktop/tests/compliance.test.js` → **compliance JS tests OK**。
- `node --check desktop/main.js`、`node --check desktop/compliance.js` → 语法检查通过。
- `xdtranc/tests` 在 `xdtranc/` 目录下运行 → **Ran 22, OK**；从仓库根直接 `discover -s xdtranc/tests` 会因既有 `from engine import ...` 失败，属于基线导入方式，不是本次改动。
- 本机默认 Python 3.7.6 无法导入 `xdtranc/validation/runner.py` 的 `typing.Protocol`（既有代码要求 3.8+），因此 B3 测试使用 Python 3.11.9。
- `desktop/node_modules` 不存在，Electron smoke 与真实库入口实跑记为 `blocked`；Python/Node 门禁已用临时目录覆盖拒绝、脱敏、审计逻辑。
