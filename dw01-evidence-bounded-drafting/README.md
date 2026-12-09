# evidence-bounded-discussion-drafting

根据研究记录与带来源状态的提纲起草论文讨论：发现写清楚、限定有依据，不把待核实问题写成缺陷。

## 安装

把本目录整体复制到 Agent 的 Skill 目录即可，无需安装依赖：

- 比赛评测器：自动安装到 `/skills/weekly-skill/`。
- Claude Code：`~/.claude/skills/evidence-bounded-discussion-drafting/`（或项目内 `.claude/skills/evidence-bounded-discussion-drafting/`）。
- 其他支持 SKILL.md 的 Agent：放到其 Skill 目录，入口为 `SKILL.md`。

脚本 `scripts/dwkit.py` 只用 Python 3.8+ 标准库，离线运行，不读写网络、不需要任何账号或密钥。

## 调用

在任务开始时让 Agent 加载本 Skill，例如：

> 请先完整读取 `evidence-bounded-discussion-drafting` Skill（SKILL.md 及其 references），然后根据 /input 中的研究记录、讨论提纲和要求起草讨论正文。

Skill 会自行寻找输入（`/input/case.json`、`cases/C0X/input.json`、`/input/materials/`、`common/` 下的说明与输出契约），找不到时以用户提供的文件为准。

常用脚本命令（在 Skill 目录下执行，或写全路径）：

```
python3 scripts/dwkit.py inventory [目录...] [--names-only]  # 列出输入文件、哈希、JSON 结构、契约文件（不预览 requests.json）
python3 scripts/dwkit.py segment 文件 [--key a.b]      # 句子编号 P1S1…
python3 scripts/dwkit.py scan 文件                     # 候选防御性表达（只是候选）
python3 scripts/dwkit.py compare 原稿 改稿 --evidence 记录… [--only P2] [--locked P3] [--faithful]
python3 scripts/dwkit.py verify 草稿 --evidence 记录…   # 草稿数字/边界词对照记录
python3 scripts/dwkit.py count 文件                    # 中文字数、英文词数、段落与句子数
python3 scripts/dwkit.py find 文件.json P02            # 在 JSON 中按编号定位文字
python3 scripts/dwkit.py log 步骤 "说明" --files 文件    # 追加运行记录到 /app/work/run_log.jsonl
```

## 限制

- `scan` 依靠中英文词表标出**候选**，既会漏标也会误标；是否删除必须对照研究记录判断。Skill 规则明确：阴性结果、设计边界、记录报告的限制、引文与忠实译文不因匹配而删除。
- 句子切分基于中英文标点的启发式规则，遇到特殊编号、公式或缩写时可能切分不准；此时以原文自然句为准。
- `compare --faithful` 的跨语言否定/对冲计数只是粗略信号，不能代替逐句对照。
- 只处理中文与英文材料；不联网、不补充外部文献。

## 失败情形与处理

| 现象 | 处理 |
|---|---|
| `inventory` 未找到文件 | 传入实际目录：`inventory /path/to/case` |
| `--key` 报 key not found | 报错信息会列出可用键；先用 `find` 定位 |
| 没有 shell / Python | 按 `references/calibration-rules.md` 第 4 节清单人工核对，流程不变 |
| 运行预算不足 | 按 SKILL.md：先交完整可用版本，再增量修正 |

## 自查

交付前对照 `references/calibration-rules.md` 第 4 节清单；有 shell 时 `compare`/`verify` 输出中的"数字丢失""边界词减少""范围越界"应为空或逐项有解释。

## 复用到新案例

Skill 不包含任何固定案例的内容或答案。换一份新材料时，只需给出研究记录、原稿/提纲和要求（或放在 `/input/` 下），流程与规则不变。

## 许可

MIT，见 `LICENSE`。示例材料均为自编合成内容。
