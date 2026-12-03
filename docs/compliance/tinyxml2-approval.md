# tinyxml2 公开开发样本批准记录

状态：有效
批准编号：`DEV-PUBLIC-TINYXML2-20261203`
批准人：`project-owner`（项目负责人角色，未记录个人姓名）
批准日期：2026-12-03
机器可读记录：[config/approvals/tinyxml2.json](../../config/approvals/tinyxml2.json)

## 1. 定性

tinyxml2 是 zlib 许可的公开开源库，官方来源 `https://github.com/leethomason/tinyxml2`。按 PRD 第 6 节“开发、测试只用合成样例或明确获准的公开代码”，将其定性为：

- **公开开发样本**，不是五个正式验收库之一。
- 只用于本地开发、本地测试和经批准的 Provider 转换。
- 不得用于 `formal_acceptance`、五库完成度或任何正式验收指标。

## 2. 允许范围

| 项 | 允许值 |
| --- | --- |
| 本地路径 | `real-projects/tinyxml2` |
| 用途 | 本地开发、本地测试、Provider 转换 |
| Provider | `4router`，仅限 `https://4router.net/v1/chat/completions` |
| 敏感级别 | `public` |
| 许可证 | `zlib`，分发衍生代码时保留原许可声明 |

## 3. 禁止事项

- 不得把 tinyxml2 计入五库完成数，也不得把 `formal_acceptance` 改成 `true`。
- 不得把 `real-projects/tinyxml2` 的源码或生成产物推送到公开仓库。
- 不得把 Provider 的保留期或训练条款写成已知；未知就标 `unknown`。
- 不得用本项目批准记录替代课题方对五库的来源授权。
- 不得把该批准扩展到 caravan 或其他真实库；每个库单独记录。

## 4. 运行时门禁

engine 在 `--mode convert` 和 `--mode repair` 读取配置后，只要发现 `approval_ref`，就会自动调用预检；预检不通过时直接退出 2，不会发起模型调用。不需要依赖人工记得先跑脚本。

也可以手动预检：

```powershell
python scripts/preflight_convert.py --config benchmark/config.tinyxml2.json
```

预检会校验：

- `benchmark/config.tinyxml2.json` 里的 `approval_id` 与本记录一致；
- `approval_kind=public-source-dev`、`revoked=false`；
- `approve_source_upload=true` 只在批准范围内允许；
- Provider endpoint 与批准记录一致；
- 本地路径存在且不是符号链接逃逸；
- 不读取、不打印源码内容和密钥。

任一不满足时退出码 2，不允许发起模型调用。

## 5. 与 B 线 compliance 的衔接

B 线 `feat/line-b-v2` 的 `desktop/config/compliance.json` 目前把 tinyxml2 标为 `approval_id: PENDING`，桌面入口会拒绝转换。合并该分支时必须同步：

```json
{
  "id": "tinyxml2",
  "path": "real-projects/tinyxml2",
  "approval_id": "DEV-PUBLIC-TINYXML2-20261203",
  "approved_by": "project-owner",
  "approved_at": "2026-12-03",
  "approval_kind": "public-source-dev",
  "sensitivity": "public",
  "provider_policy": "approved-endpoint-only"
}
```

并让门禁接受 `public-source-dev`，同时保持 `formal_acceptance=false`。在合并前，桌面入口仍会拒绝 tinyxml2，这是预期行为，不能视为回归。

## 6. 撤销

把 `config/approvals/tinyxml2.json` 的 `revoked` 改为 `true`，或删除该文件。预检脚本会立即拒绝运行；已生成的产物保留，但不得继续用于新的转换或对外演示。
