---
name: feilong-iteration-skill
description: >-
  Evolve Agent Skills with measurable regression checks and a small entry point.
  Mode A: evolve an existing Skill after 3 comparable tasks or 2 same-cause
  corrections recorded in the ledger.
  Mode B: use batched dual-buffer iteration when the user requests iteration mode / 迭代模式.
  Exclusions: Do not use for one-off tasks, pure Q&A, or creating a brand-new Skill
  from scratch without an iteration loop (use a standard skill creator instead).
license: MIT
---

# Feilong Iteration Skill · 飞龙迭代 Skill

## 核心术语

- **主线**按固定生效版本持续交付。
- **沙盒**只读历史证据，在隔离工作区改版与评测。
- **批界**是相邻两批之间没有在途写冲突的切换点。
- **换班**是在单执行智能体连跑满 5 批后清空上下文，由新会话接手，防止上下文腐化和规则遗忘。
- **哨兵**是零模型调用的本地异常巡检脚本。

## 两种模式

- **模式 A · 日常 Skill 自进化**。每次完整交付或用户纠正时，用 `scripts/ledger.py record`
  追加到持久化账本 `.feilong/ledger.jsonl`。用 `task_key` 判同类，`cause_key` 判同因。
  用 `scripts/ledger.py check --skill <name>` 确定性检查是否达到 3 次同类或 2 次同因。
  复盘后登记已处理事件。命令与字段见[普通重复任务](references/ordinary-tasks.md)。
- **模式 B · 双缓冲热迭代**。先冻结批次口径，沙盒改版期间主线持续交付。
  每批收口后，沙盒只改一处有证据的主要瓶颈，或记“本批免改”。

## 控熵铁律

- 篇幅变长或规则变多本身不计为优化。每轮只处理一个有证据的主要瓶颈。
- 执行 Deletion Test。删掉某条规则或某层抽象后，若复杂度随之消失且能力仍完整，就移除它。
- 每个 Skill 入口最多 100 行、8 KB。本入口执行更严的 90 行、7500 字节。
- 线上生产指针永远只指向唯一生效版本。隔离沙盒中的候选通过验收并原子切换后才生效，
  此前不承担任何线上流量。迁移调用方并清理旧实现，保留上一有效快照用于回滚。

## 审批红线

普通业务规则和脚本可在授权下于批界自动热换。修改本迭代 Skill 入口自身、变更外发或删除权限、
扩大外部写入权限或降低质量门禁，必须人工确认。

## 四条能力路由

**1. 跨会话记账与回归 A/B**。先查账本阈值，再冻结配对样本和评分条件。
改版后跑 A/B，用多轮采样抑制模型随机噪声。

```sh
python scripts/ledger.py check --ledger examples/sample-runs/ledger.jsonl --skill doc-migrator
python scripts/eval_ab.py --baseline examples/sample-runs/eval_baseline.json --candidate examples/sample-runs/eval_candidate.json --max-regression 2.0
```

采样与门禁见[评测与验证](references/evals-and-verification.md)。

**2. 防幻觉自检与合规**。先核对结论对应的证据，再检查入口合规。证据缺失标为未验。

```sh
python scripts/preflight_verify.py --evidence examples/sample-runs/verify_receipt.json
python scripts/validate_skill.py .
```

**3. 失败全链路归因**。先取原始要求、同次运行记录与验收结果，
从交付、执行和独立验收定位首个偏差。
将同一环节的预期与实际证据摘录为可比较文本，再用单变量对照复现。

```sh
git diff --no-index -- evidence/expected.txt evidence/observed.txt
```

取证与归因顺序见[普通重复任务](references/ordinary-tasks.md)。

**4. 双缓冲热换、哨兵止血与看板**。先试跑哨兵。通过验收的候选只在批界原子切换。
满 5 批换班，并运行计分卡和看板。

```sh
python scripts/watch_batch_anomalies.py --runs-dir examples/sample-runs --config examples/sentinel_config.example.json --once
python scripts/scorecard_5batch.py --runs-dir examples/sample-runs --window-size 5
python scripts/render_dashboard.py --runs-dir examples/sample-runs --output output/dashboard.html
```

阈值、止血与指针操作见[双缓冲工程手册](references/dual-buffer-iteration.md)，部署见[多端安装](references/cross-agent-install.md)。

## 收口

汇报改动、已实测提效、未验证事项与具体回滚方式。回滚时用同一入口原子切回上一有效快照。
仅在同口径质量守门通过且有可比较的测量时，记录“已实测提效”。
