# 普通重复任务闭环

## 开工与触发

查当前 Skill、最近同类任务及其原始证据。记录上次可复用的做法，以及这次必须重新核实的条件。每次完整交付或收到用户纠正时追加对应事件并检查阈值。同类完整任务满 3 次或同因纠正满 2 次就复盘。已证实的错误当次修正，每次复盘处理一个主要瓶颈。

## 持久化触发账本

`.feilong/ledger.jsonl` 使用 UTF-8，每行一个 JSON 对象，跨会话追加写入。原始证据保存在其原有位置，账本只记录可定位的引用。

| 字段 | 定义 |
| --- | --- |
| `event_type` | `delivery` 表示完整交付，`correction` 表示纠正或可核实的返工，`review` 表示对指定分组完成复盘。 |
| `skill` | Skill 的稳定名称。 |
| `task_key` | 由任务目标、输入类型和验收口径共同确定的稳定分组键。 |
| `cause_key` | 已有证据支持的共同根因键。尚未查实根因时留空。 |
| `summary` | 交付结果、纠正内容或复盘结论的简述。 |
| `timestamp` | 事件发生时间，使用含时区的 ISO 8601 格式。 |
| `evidence` | 可复核的回执、原始反馈或复盘结果引用。 |

`check` 按 `skill` 检查，自对应分组上一次 `review` 后开始累计。交付事件按 `task_key` 分组，纠正事件按非空 `cause_key` 分组。不同任务可因同一根因进入同一纠正分组。同一事件只计一次，跨会话重试沿用原证据引用。复盘结束后用 `mark-reviewed` 为已处理的分组追加 `review`，未处理分组继续累计。

以下是账本 CLI 接口示例，需配套脚本与样例账本就绪后运行。省略 `--ledger` 时使用默认账本。

```sh
python scripts/ledger.py record --event-type delivery --skill doc-migrator --task-key markdown-import --summary "Completed Markdown import" --evidence runs/import-003/receipt.json
python scripts/ledger.py record --event-type correction --skill doc-migrator --task-key markdown-import --cause-key heading-normalization --summary "Corrected heading normalization" --evidence runs/import-003/correction.json
python scripts/ledger.py check --skill doc-migrator
python scripts/ledger.py check --ledger examples/sample-runs/ledger.jsonl --skill doc-migrator
python scripts/ledger.py mark-reviewed --skill doc-migrator --task-key markdown-import --summary "Reviewed import deliveries" --evidence runs/review-001/receipt.json
python scripts/ledger.py mark-reviewed --skill doc-migrator --cause-key heading-normalization --summary "Reviewed heading corrections" --evidence runs/review-001/receipt.json
```

## 从失败全链路归因

| 视角 | 核实的问题 | 优先证据 |
| --- | --- | --- |
| 用户或交付 | 原目标、验收条件和结果差在哪一步分叉？ | 原始要求、可见产物、实际反馈 |
| 执行 | 输入、上下文、决定、工具调用和状态转移中，哪个环节首先偏离？ | 同次运行输入、时间线、日志、产物 |
| 独立验收 | 复用原样本能否重现？相同改动对正常样本有何影响？ | 最小复现、基线对照、通过与失败样本 |

按输入 → 理解 → 执行 → 状态 → 交付 → 验收串联证据。区分直接事实、推断和待验证假设。找到第一个可重现的偏差，再检查后续错误是否由它传播。某个环节缺证据，就明确缺口和可执行的验证方法。

## 单变量改版与收尾

1. 冻结基线、失败样本和代表性正常样本。预先定义成功条件、质量底线以及时间或资源指标。
2. 只修改直接针对根因的一条规则、一段流程或一处工具行为。做 Deletion Test，合并重复规则，迁移消费者并移除失效分支。
3. 用相同输入和评分条件运行 A/B。出现回归或证据缺口时保留有效版本，记录结果。
4. 在真实入口完成可执行验收，保存原始退出状态、产物及其对应结论。参照[评测与验证](evals-and-verification.md)跑合规校验与收尾前防幻觉自检。
5. 报告“已改”的范围，以及是否“已实测提效”。后者需要可比测量且质量通过。未运行或无法重现的部分标为“未验”，并给出原因。
