# 回归评测与证据核验

在仓库根目录运行示例。样例数据演示验证流程，实际交付使用本次运行生成的证据。

## 编写基线与候选结果

1. 选取历史失败、代表性正常流程及边界场景。给每个样本固定 ID、输入、期望和评分依据，评测前冻结评分口径。将关键正确性和质量门槛设为放行条件。
2. 以 `examples/sample-runs/eval_baseline.json` 和 `examples/sample-runs/eval_candidate.json` 为结构模板，复制到独立结果位置。保留配对 ID、字段类型和计量单位，按实际观测填值。记录输入或版本及原始输出的证据引用。
3. 在相同输入和验收条件下分别运行现行版本与候选。固定影响结果的模型、依赖、配置、随机种子或重复次数，记录不可控差异。失败样本要计入，缺测要补跑。
4. 运行配对评测。脚本拒绝时拦截晋升，查看退步样本与必要的硬门槛。只有质量守门通过且同口径收益实测达标时，才登记提效。

```sh
python scripts/eval_ab.py --baseline examples/sample-runs/eval_baseline.json --candidate examples/sample-runs/eval_candidate.json
```

## 多轮采样与噪声容差

每个样本建议在基线和候选各运行至少 3 次，使用相同的重复次数和配对条件。在原始证据中用 `runs` 数组保存每轮的通过状态、得分与耗时，并用 `trials` 记录总轮数。保留失败轮次，汇总前补齐缺测。

先冻结每个样本的通过率门槛和关键失败条件。汇总时按门槛和关键失败条件生成 `passed`，取各轮得分的中位数作为 `score`，取耗时中位数作为 `duration_sec`。当前评测脚本读取这些汇总字段，原始 `runs` 或 `trials` 由调用方先汇总。命令的 `--min-pass-rate` 控制候选汇总样本的整体通过率。

基线通过而候选失败、候选整体通过率低于门槛，或任一样本的中位数得分下降超过容差，均属于硬性退步，必须拦截。通过率门槛守住且降分落在容差内时，记录为待观察波动。仅凭容差内的变化不足以判定提效。

```sh
python scripts/eval_ab.py --baseline runs/ab/baseline-summary.json --candidate runs/ab/candidate-summary.json --min-pass-rate 1.0 --max-regression 2.0
```

退出码 `0` 表示未触发硬性退步，仍需区分报告中的通过与无显著收益，并按证据决定是否放行。退出码 `2` 表示评测拒绝或参数、输入有误，查看报告或错误输出定位原因。

## 收尾前防幻觉自检闸门

按 `examples/sample-runs/verify_receipt.json` 的实际结构编写核验记录。每条完成、运行通过、提效或生效的陈述都应能找到对应的实际运行、正确版本和可复核产物。用真实入口的退出状态和输出支撑测试结论，用目标环境的独立观察支撑生效结论。用户验收需要实际回执。

```sh
python scripts/preflight_verify.py --evidence examples/sample-runs/verify_receipt.json
```

脚本标记缺证或矛盾时补做核验，或将对应结论标为未验并写明原因。闸门通过后，仍需由交付者检查证据内容是否支持当前陈述。

## 控熵与合规

```sh
python scripts/validate_skill.py .
```

检查开放 Agent Skills frontmatter、入口体积和相对链接。每个入口最多 100 行、8 KB。本项目入口另执行 90 行、7500 字节硬门槛，以 UTF-8 文件实测值为准。各节保留自然换行。通过 Deletion Test 删除冗余，把细则放到引用文档，并复核所有调用已迁入唯一生效版本。
