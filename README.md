# Feilong Iteration Skill · 飞龙迭代 Skill

**English** · [简体中文](README.zh-CN.md) · [MIT License](LICENSE)

## Why Feilong Iteration Skill?

Feilong combines entropy control for self-improving Agent Skills, uninterrupted
double-buffered iteration, and an evidence gate. The main worker ships batches
using a pinned Skill version while an isolated worker tests a candidate. A
passing candidate takes effect at the next batch boundary.

飞龙为 Agent Skills 提供基于证据的日常自进化与双缓冲热迭代。主线按批固定版本，隔离沙盒负责改版与回归验证。

Among the projects credited below, Feilong’s distinctive combination is making
both a strict instruction budget and live batch-by-batch upgrades part of the
same open-source workflow. An A/B regression gate, a local anomaly watcher,
and a five-batch trend window supply the evidence for each decision.

## Two modes

- **Mode A · 日常自进化**. Review an existing Skill after the ledger records three comparable deliveries or two corrections with the same cause.
- **Mode B · 双缓冲热迭代**. When the user requests iteration mode (迭代模式), define the batch boundaries and keep shipping while the sandbox addresses one bottleneck per batch or records a skip.

**v1.1 highlights** include a persistent trigger ledger, noise-tolerant A/B checks with repeated sampling, and mandatory human approval for changes to the iteration Skill entry point, external permissions, or quality gates as specified in the operating guide.

## Architecture

```mermaid
flowchart LR
    A["Main worker · pin version per batch"] --> B["Close batch · save evidence"]
    B --> C["Start next batch"]
    C --> A
    B --> D["Isolated sandbox · one change or skip"]
    D --> E["A/B regression gate + preflight"]
    E -->|Pass| F["Atomic swap at batch boundary"]
    E -->|Fail| G["Retain active version"]
    F --> C
    F -->|Rollback| G
    B --> H["Local zero-token watcher"]
    H -->|Severe anomaly| I["Triage · contain and recover"]
    I --> C
    D -->|Every five batches| J["Retire worker · start fresh"]
    J --> D
    B -->|Five complete batches| K["Trend scorecard and offline dashboard"]
    E --> K
```

## 60-second quickstart

From the repository root, run these commands with Python 3.

```sh
python scripts/validate_skill.py .
python scripts/ledger.py check --ledger examples/sample-runs/ledger.jsonl --skill doc-migrator
python scripts/scorecard_5batch.py --runs-dir examples/sample-runs --window-size 5
python scripts/eval_ab.py --baseline examples/sample-runs/eval_baseline.json --candidate examples/sample-runs/eval_candidate.json --max-regression 2.0
python scripts/watch_batch_anomalies.py --runs-dir examples/sample-runs --config examples/sentinel_config.example.json --once
python scripts/preflight_verify.py --evidence examples/sample-runs/verify_receipt.json
python scripts/render_dashboard.py --runs-dir examples/sample-runs --baseline examples/sample-runs/eval_baseline.json --candidate examples/sample-runs/eval_candidate.json --output output/dashboard.html
```

The ledger command requires the companion CLI and sample ledger, which are pending.
For repeated A/B sampling, aggregate the trial evidence before running the evaluator.

Open `output/dashboard.html` in a browser to inspect the sample trend and A/B results offline.
The sample runs exercise the verification tools. Use the operating guide to wire
the worker handoff and version switch into your own batch runner.

## Install and use

The [installation guide](references/cross-agent-install.md) covers Codex CLI,
Claude Code, Gemini CLI, Cursor, and OpenCode. Use Mode A for repeat-task review
and Mode B for a long-running batched task with requested iteration mode.

- [Skill entry point](SKILL.md)
- [Ordinary repeat-task review](references/ordinary-tasks.md)
- [Double-buffered batch operations](references/dual-buffer-iteration.md)
- [A/B evaluation and evidence checks](references/evals-and-verification.md)

## Acknowledgments

- Verification before completion and learning from repeated failures. [DYNO-SOFT/self-improving-loop](https://github.com/DYNO-SOFT/self-improving-loop)
- Reusable skills derived from failed trajectories. [sentient-agi/EvoSkill](https://github.com/sentient-agi/EvoSkill)
- Measurable iterations for Skill prompts. [lendtrain/autoresearch-for-skills](https://github.com/lendtrain/autoresearch-for-skills)
- Reflective optimization driven by execution feedback. [gepa-ai/gepa](https://github.com/gepa-ai/gepa)
- Portable agent workflows and reusable Skills. [affaan-m/everything-claude-code](https://github.com/affaan-m/everything-claude-code)
