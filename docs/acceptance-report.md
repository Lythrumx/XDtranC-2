# XDtranC 五库验收总表

- 生成时间：2026-12-03T21:13:21
- 合规配置：`desktop/config/compliance.json`
- `formal_acceptance`: **false**

| 库 | LOC | S0 编译错误行占比 | S1 passed / failed / missing / blocked | 授权 | S0 来源 | S1 来源 |
| --- | --- | --- | --- | --- | --- | --- |
| tinyxml2 | missing | missing | missing / missing / missing / missing | PENDING | missing | missing |
| caravan | missing | missing | missing / missing / missing / missing | PENDING | missing | missing |

缺失的产物写 `missing` / `null`，不写 0；`formal_acceptance` 永远为 `false`。

## 复算

```powershell
python scripts/report/build_report.py --out outputs/acceptance
```

- `summary.json` 中每个指标带 `source`（产物相对路径）与 `field`（字段名）。
- S0 输入：`outputs/real-convert/**/report.json`。
- S1 输入：`outputs/validation/**/validation-report.json`。
- 授权：`desktop/config/compliance.json` 的 `approval_id`。

## 口径

- 四态：`passed`/`failed` 计入失败率分母；`missing`/`blocked` 不计。
- `test_failure_rate = failed / (passed + failed)`，分母为 0 时为 `null`。
- 未运行、缺产物、缺工具只能记 `missing` / `blocked`。
