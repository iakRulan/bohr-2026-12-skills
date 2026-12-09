# 科研写作 Skills：证据校准的去防御性写作

三个可被 Agent 调用的 Skill，围绕同一条标准：**一句限定是否保留，只看研究材料有没有给它依据。**
无据的疑虑、先设立再否认的稻草人主张、空泛退让要去掉；设计边界、阴性结果、研究明确报告的限制、作者建议、引文与忠实译文要保住。

| 目录 | Skill | 用途 |
|---|---|---|
| [`dw01-evidence-bounded-drafting/`](dw01-evidence-bounded-drafting/) | `evidence-bounded-discussion-drafting` | 从研究记录和带来源状态的提纲起草讨论，起草时就不写无据退让 |
| [`dw02-defensive-hedge-cleanup/`](dw02-defensive-hedge-cleanup/) | `defensive-hedge-cleanup` | 对照研究记录清理成稿中的冗余防御性表达，最小必要修改，逐条给出改动依据 |
| [`dw03-writing-task-boundary/`](dw03-writing-task-boundary/) | `writing-turn-boundary-router` | 多轮写作会话中逐轮识别动作、对象、版本与授权范围，决定何时介入、何时照原意交付 |

每个目录都是独立可用的 Skill 包：入口 `SKILL.md`，判断标准在 `references/`，离线辅助脚本 `scripts/dwkit.py`（仅 Python 标准库），使用说明见各目录 `README.md`，设计与验证说明见 `SUBMISSION.md`。

示例材料均为自编合成内容，不对应任何真实研究。

为玻尔AI产品挑战赛 2026 年 12 月赛（学术写作赛道）而作。MIT 许可。
