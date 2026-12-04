# Feilong Iteration Skill

**English** · [简体中文](README.zh-CN.md) · [MIT License](LICENSE)

## Why Feilong Iteration Skill?

Feilong combines entropy control for self-improving Agent Skills, uninterrupted
double-buffered iteration, and an evidence gate. The main worker ships batches
using a pinned Skill version while an isolated worker tests a candidate. A
passing candidate takes effect at the next batch boundary.

Among the projects credited below, Feilong’s distinctive combination is making
both a strict instruction budget and live batch-by-batch upgrades part of the
same open-source workflow. An A/B regression gate, a local anomaly watcher,
and a five-batch trend window supply the evidence for each decision.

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
python scripts/scorecard_5batch.py --runs-dir examples/sample-runs --window-size 5
python scripts/eval_ab.py --baseline examples/sample-runs/eval_baseline.json --candidate examples/sample-runs/eval_candidate.json
python scripts/watch_batch_anomalies.py --runs-dir examples/sample-runs --config examples/sentinel_config.example.json --once
python scripts/preflight_verify.py --evidence examples/sample-runs/verify_receipt.json
python scripts/render_dashboard.py --runs-dir examples/sample-runs --baseline examples/sample-runs/eval_baseline.json --candidate examples/sample-runs/eval_candidate.json --output output/dashboard.html
```

Open `output/dashboard.html` in a browser to inspect the sample trend and A/B results offline.
The sample runs exercise the verification tools. Use the operating guide to wire
the worker handoff and version switch into your own batch runner.

## Install and use

The [installation guide](references/cross-agent-install.md) covers Codex CLI,
Claude Code, Gemini CLI, Cursor, and OpenCode. Invoke the Skill for a new Skill’s
first self-check, after three comparable tasks or two corrections with the same
cause, or when you want iteration mode for a long batched task.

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
