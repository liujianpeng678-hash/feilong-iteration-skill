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
