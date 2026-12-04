---
name: feilong-iteration-skill
description: >-
  Evolve Agent Skills with measurable regressions checks and a small entry point.
  Use for a new Skill's first self-check, after three comparable tasks or two
  corrections from the same cause, or when a user requests iteration mode (迭代模式)
  for a long-running batched task. Keep delivery running during sandbox iteration.
license: MIT
---

# Feilong Iteration Skill · 飞龙迭代 Skill

把控熵自进化、长任务一批一迭代的双缓冲不停机热换，以及实证验证引擎放进同一个工作流。

## 选择入口

- 新建 Skill 时做首轮自检。用一个有代表性的真实入口试跑，记录输入、结果和待验证事项。
- 开工先查同类经验。同类完整任务累计 3 次，或同因返工或用户纠正累计 2 次，触发普通复盘。
- 用户点名“迭代模式”且任务可长期分批时，先定批次口径，再启动主线与隔离沙盒。

## 控熵铁律

- 篇幅变长或规则变多本身不计为优化。每轮只处理一个有证据的主要瓶颈。
- 执行 Deletion Test。删掉某条规则或某层抽象后，若复杂度随之消失且能力仍完整，就移除它。
- 每个 Skill 入口最多 100 行、8 KB。本入口执行更严的 90 行、7500 字节。
- 只有一个生效版本。迁移调用方并清掉旧实现。用于原子回滚的不可变快照保持停用。

## 四条能力路由

1. **回归样本 A/B**。锁定样本、评分口径和运行条件，执行 `scripts/eval_ab.py`。
   候选出现退步时保留现行版本。见[评测与验证](references/evals-and-verification.md)。
2. **收尾前防幻觉自检**。用 `scripts/preflight_verify.py` 核对结论与实际证据，
   用 `scripts/validate_skill.py` 检查入口合规。证据缺失的结论标为未验。
3. **失败全链路归因**。从交付、执行和独立验收视角追查输入到结果的第一个偏差；
   用单变量对照验证根因。见[普通重复任务](references/ordinary-tasks.md)。
4. **长任务不停机热换**。主线每批固定版本，沙盒每批改一处或记“本批免改”。
   单执行智能体满 5 批强制换班。严重异常由零 Token 哨兵
   `scripts/watch_batch_anomalies.py` 插队止血。候选通过门禁后只在批界原子热换，
   每 5 个自然批用 `scripts/scorecard_5batch.py` 看趋势，
   再用 `scripts/render_dashboard.py` 生成离线看板。
   见[双缓冲工程手册](references/dual-buffer-iteration.md)。

跨客户端部署与快速验证见[多端安装](references/cross-agent-install.md)。

## 收口

逐条核对本轮交付和验证证据。汇报改动、已实测提效、未验证事项及回滚入口。
仅在同口径质量守门通过且有可比较的测量时，记录“已实测提效”。
