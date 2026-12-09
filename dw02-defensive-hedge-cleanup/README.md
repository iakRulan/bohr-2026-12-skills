# defensive-hedge-cleanup

投稿润色时对照研究记录清理成稿中的无据疑虑、稻草人否认与空泛退让，保住数据、阴性结果、真实限制与授权范围，交付修订稿与改动依据。

## 安装

把本目录整体复制到 Agent 的 Skill 目录即可，无需安装依赖：

- 比赛评测器：自动安装到 `/skills/weekly-skill/`。
- Claude Code：`~/.claude/skills/defensive-hedge-cleanup/`（或项目内 `.claude/skills/defensive-hedge-cleanup/`）。
- 其他支持 SKILL.md 的 Agent：放到其 Skill 目录，入口为 `SKILL.md`。

脚本 `scripts/dwkit.py` 只用 Python 3.8+ 标准库，离线运行，不读写网络、不需要任何账号或密钥。

## 调用

在任务开始时让 Agent 加载本 Skill，例如：

> 请先完整读取 `defensive-hedge-cleanup` Skill（SKILL.md 及其 references），然后润色 /input 中的论文讨论，使其适合期刊投稿。

Skill 从入口 `case.json` 的 `materials` 列表、当前提供的附件和输出契约解析输入（也支持评测环境中的 `/input/case.json`）；找不到时以用户实际提供的文件为准。

常用脚本命令（在 Skill 目录下执行，或写全路径）：

```
python3 scripts/dwkit.py inventory [目录...] [--names-only]  # 列文件；names-only 不打开/预览/哈希任何文件
python3 scripts/dwkit.py segment 文件 [--key a.b]      # 句子编号 P1S1…
python3 scripts/dwkit.py scan 文件                     # 候选防御性表达（只是候选）
python3 scripts/dwkit.py compare 原稿 改稿 --evidence 记录… [--only P2] [--locked P3] [--faithful]
python3 scripts/dwkit.py verify 草稿 --evidence 权威记录… [--context 提纲/任务…]
python3 scripts/dwkit.py count 文件                    # 中文字数、英文词数、段落与句子数
python3 scripts/dwkit.py find 文件 P02                 # 在文本或 JSON 中定位完整内容
python3 scripts/dwkit.py log 步骤 "说明" --files 文件    # 追加运行记录；runner 脚本不读取
python3 -B scripts/test_dwkit.py                      # 运行 12 项标准库合成回归测试
```

## 限制

- `scan` 依靠中英文词表标出**候选**，既会漏标也会误标；是否删除必须对照研究记录判断。Skill 规则明确：阴性结果、设计边界、记录报告的限制、引文与忠实译文不因匹配而删除。
- 句子切分基于中英文标点的启发式规则，遇到特殊编号、公式或缩写时可能切分不准；此时以原文自然句为准。
- 严格数字检查保留符号、比较符、`%/‰/个百分点`及重复次数，但仍不能自动证明数字与组别、结局或区间的绑定正确；"下降 0.8"与"−0.8"等等价写法须结合句内方向复核。
- `compare --faithful` 的跨语言否定/对冲计数只是粗略信号，不能代替逐句对照。所有空告警都不是科学事实、因果强度或引文完整性的证明，必须执行 `manual_review_required`。
- 重编号、重复句和跨段移动可能使自动范围对齐不确定；出现 `scope_indeterminate` 时先人工映射，不能把空 `scope_violations` 当作范围证明。
- 只处理中文与英文材料；不联网、不补充外部文献。

## 失败情形与处理

| 现象 | 处理 |
|---|---|
| `inventory` 未找到文件 | 传入实际目录：`inventory /path/to/case` |
| `--key` 报 key not found | 报错信息会列出可用键；先用 `find` 定位 |
| 没有 shell / Python | 按 `references/calibration-rules.md` 第 4 节清单人工核对，流程不变 |
| 运行预算不足 | 先形成完整私有工作稿，在首次主响应前完成必要核对与修正 |

## 自查

交付前对照 `references/calibration-rules.md` 第 4 节清单；逐项处理 `compare` 的数字、证据强度、边界和范围提示，并完成 `manual_review_required`。等价改写可解释保留，事实错误不可因工具未报警而通过；最终 JSON 还需逐字段对照 v0.6 契约。

## 复用到新案例

Skill 不包含任何固定案例的内容或答案。换一份新材料时，只需给出研究记录、原稿/提纲和要求（或放在 `/input/` 下），流程与规则不变。

## 许可

MIT，见 `LICENSE`。示例材料均为自编合成内容。
