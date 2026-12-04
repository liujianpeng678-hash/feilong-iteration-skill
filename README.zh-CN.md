# Feilong Iteration Skill · 飞龙迭代 Skill

[English](README.md) · **简体中文** · [MIT 许可证](LICENSE)

## 为什么用飞龙迭代 Skill？

飞龙把 Skill 控熵自进化、双缓冲不停机热迭代和证据闸门组合到同一套流程。主线固定版本持续交付，隔离沙盒按批评估候选。通过门禁的候选在下一批开始时生效。

Feilong brings evidence-driven improvement and double-buffered iteration to Agent Skills. The main workflow pins each batch to one version while an isolated sandbox tests candidates.

在下方致谢的社区方案中，飞龙的独特组合是把严格的入口体积门禁和逐批不停机热换纳入同一套开源流程。回归 A/B、本地异常哨兵和五批趋势窗口为每次决策提供证据。

## 两种模式

- **Mode A · 日常自进化**。账本累计 3 次同类完整交付或 2 次同因纠正时，复盘已有 Skill。
- **Mode B · 双缓冲热迭代**。用户点名“迭代模式”后先定批次口径。主线持续交付，沙盒每批改一处主要瓶颈，或记“本批免改”。

**v1.1 亮点**包括持久化触发账本、多轮采样降低 A/B 随机波动，以及热换审批红线。涉及迭代 Skill 入口、外部权限和质量门禁的改动，按工程手册规定取得人工确认。

## 架构

```mermaid
flowchart LR
    A["主线工位 · 每批固定版本"] --> B["批次收口 · 保存证据"]
    B --> C["继续下一批"]
    C --> A
    B --> D["隔离沙盒 · 改一处或免改"]
    D --> E["回归 A/B 验证与收尾自检"]
    E -->|通过| F["批界原子热换"]
    E -->|失败| G["保留生效版本"]
    F --> C
    F -->|一键回滚| G
    B --> H["本地零 Token 哨兵"]
    H -->|严重异常| I["插队止血与恢复"]
    I --> C
    D -->|满五批| J["强制换班 · 新会话接手"]
    J --> D
    B -->|五个完整批次| K["趋势计分卡与离线看板"]
    E --> K
```

## 60 秒快速体验

在仓库根目录用 Python 3 运行以下命令。

```sh
python scripts/validate_skill.py .
python scripts/ledger.py check --ledger examples/sample-runs/ledger.jsonl --skill doc-migrator
python scripts/scorecard_5batch.py --runs-dir examples/sample-runs --window-size 5
python scripts/eval_ab.py --baseline examples/sample-runs/eval_baseline.json --candidate examples/sample-runs/eval_candidate.json --max-regression 2.0
python scripts/watch_batch_anomalies.py --runs-dir examples/sample-runs --config examples/sentinel_config.example.json --once
python scripts/preflight_verify.py --evidence examples/sample-runs/verify_receipt.json
python scripts/render_dashboard.py --runs-dir examples/sample-runs --baseline examples/sample-runs/eval_baseline.json --candidate examples/sample-runs/eval_candidate.json --output output/dashboard.html
```

账本命令需等待配套脚本和样例账本就绪。多轮 A/B 采样先汇总原始试跑证据，再运行评测脚本。

用浏览器打开 `output/dashboard.html`，离线查看样例趋势和 A/B 结果。样例用于体验验证工具。正式工作流的换班和版本切换按工程手册接入批处理入口。

## 安装与使用

[多端安装指南](references/cross-agent-install.md)覆盖 Codex CLI、Claude Code、Gemini CLI、Cursor 和 OpenCode。重复任务复盘用模式 A，点名“迭代模式”的长期分批任务用模式 B。

- [Skill 入口](SKILL.md)
- [普通重复任务复盘](references/ordinary-tasks.md)
- [双缓冲迭代工程手册](references/dual-buffer-iteration.md)
- [A/B 评测与证据核验](references/evals-and-verification.md)

## 致谢与灵感

- 收尾前验证和从重复失败中提炼经验。[DYNO-SOFT/self-improving-loop](https://github.com/DYNO-SOFT/self-improving-loop)
- 从失败轨迹提炼可复用技能。[sentient-agi/EvoSkill](https://github.com/sentient-agi/EvoSkill)
- 对 Skill 提示词做可量化迭代。[lendtrain/autoresearch-for-skills](https://github.com/lendtrain/autoresearch-for-skills)
- 基于执行反馈做反思式优化。[gepa-ai/gepa](https://github.com/gepa-ai/gepa)
- 跨客户端复用的智能体工作流与技能。[affaan-m/everything-claude-code](https://github.com/affaan-m/everything-claude-code)
