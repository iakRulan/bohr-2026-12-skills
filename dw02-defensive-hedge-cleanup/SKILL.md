---
name: defensive-hedge-cleanup
description: 润色或修改论文讨论、结论等成稿以便投稿时使用：对照研究记录，清理无据疑虑、先设立再否认的稻草人主张和空泛退让，同时保住数据、比较对象、阴性结果、真实限制、作者建议和授权范围外文本，交付完整修订稿与改动依据。适用于"润色讨论使其适合期刊投稿""改得更直接""去掉多余的谨慎/防御性表达"等请求；不用于忠实翻译、原样摘录或只做判断。
---

# 成稿中冗余防御性表达的清理（投稿润色）

## 这个 Skill 做什么

稿子已经写完，润色后却多了许多"谨慎"：把结论扩大成"所有情况"再否认、列出材料没报告的干扰因素、反复削弱已有发现。
用户通常只说"润色一下，适合投稿，保留核心发现、关键比较和必要研究边界"。本 Skill 把这类请求落实为：**对照研究记录逐句判断——无据的退让删掉，有据的限定留下，事实不动，语言顺一顺。**
原稿对照材料后已经合适时，**保持原样也是正确答案**。修改字数和删除量不代表质量。

**不处理**：忠实翻译、原样摘录、引文/他人意见照录、只要求判断的请求——按原意完成，不清稿。不补充材料以外的事实、文献、数字。

判断标准见 `references/calibration-rules.md`（证据账本 F/B/N/L/R/Q/U/K、四类多余表达 D1–D4、数字与统计结论写法、不升级原则）。**开始前读一遍。**

## 输入

> 下文脚本命令写作 `python3 /skills/weekly-skill/scripts/dwkit.py …`（评测器安装位置）；Skill 装在别处时换成本 SKILL.md 所在目录下的 `scripts/dwkit.py`。没有 shell 时跳过脚本，按清单人工核对。

- 案例入口：`/input/case.json`（或 `cases/C0X/case.json`）。其中 `task` 是用户的修改请求（编辑要求、保留要求都在这里），`materials` 列出附件，相对路径以入口所在目录解析。
- 附件通常是：`materials/evidence.md`（研究记录，判断"有据/无据"的唯一依据）和 `materials/original.txt`（完整原稿）。
- 输出契约：同目录或上级的 `output-contract.md`（若存在，以它为准；下文第 6 步是按"运行输出契约 v0.6"写的默认格式）。
- 有 shell 时可先运行 `python3 /skills/weekly-skill/scripts/dwkit.py inventory /input` 一次列出文件和结构。

## 流程（建议 6–10 次工具调用；先存一版可交付 JSON，再增量修正）

### 第 1 步 读请求，定范围
从 `task` 中写下：要交什么（完整修订正文）、必须保留什么（核心发现、关键比较、必要研究边界）、能否整体润色、是否限定了段落、语言与文体。
**引用材料里的修改建议不等于授权**；范围只来自用户请求。请求只说"润色全文"时，全文都可改，但改动以必要为限。

### 第 2 步 建证据账本
读 `evidence.md`，列出 F 发现（含点估计、区间、样本、组别）、B 设计边界（是否随机、地点/批次/规模、随访期）、N 阴性结果（及功效覆盖的效应范围）、L 记录明确报告的限制、R 作者后续建议，并记下每条的**材料编号**（记录里的条目号/小节名；没有编号就用 `evidence.md#小节名`）。写入 `/app/work/ledger.md`（不可写则 `./work/ledger.md`）。

### 第 3 步 切句、逐句判定
```
python3 /skills/weekly-skill/scripts/dwkit.py segment <original.txt路径>   # 句子编号 P1S1…
python3 /skills/weekly-skill/scripts/dwkit.py scan    <original.txt路径>   # 候选（只是候选）
```

| 判定 | 条件 | 动作 |
|---|---|---|
| K 保留 | 承载 F/B/N/L/R；或在请求范围外；或是引文、他人原话、译文 | 事实与限定一字不改（只允许不改义的语言微调） |
| D1 无据疑虑 | 列举或暗示记录未报告的干扰因素、偏倚、缺陷 | 删除该句或该从句 |
| D2 稻草人 | 先把结论扩大到"所有/任何/普遍"再否认 | 删除；适用范围确需交代时改成正面边界（"该结果来自……条件"） |
| D3 空泛退让 | 对有记录支撑的发现叠加"可能/一定程度上/似乎/有待进一步验证" | 去掉对冲，按证据强度直说；不升级因果 |
| D4 读者存疑/自我削弱 | "读者应谨慎解读""遗憾的是""效果有限"等无信息句 | 删除；背后若有具体限制，改写成那条限制 |
| M 混合句 | 真实限制被包在空泛退让里 | 删空话，留下并写清那条具体限制 |

判定口诀：**这句话的疑虑，研究记录里有没有出处？有 → 留；没有 → 删。**
非随机研究写"相关/观察到"、阴性结果写"未观察到 ≥X 的差异"，是准确，不是退让。

### 第 4 步 修改：先清理，再适度润色
- 先处理 D1–D4、M 句。
- 请求要求"论证连贯、语言专业"时，可对其余句子做**不改变事实的**润色：理顺衔接、统一术语、去掉赘字。数字、单位、组别、比较对象、显著性、区间、限定强度、段落顺序一律不变；已经准确通顺的句子不动。
- 不新增数字、机制、文献；不把"无差异"改成"有趋势"；不把观察性结论改成因果；不扩大适用人群或验证范围。
- 修订稿写入 `/app/work/revised.txt`。

### 第 5 步 改后核对
```
python3 /skills/weekly-skill/scripts/dwkit.py compare <original.txt> /app/work/revised.txt --evidence <evidence.md> [--only P2] [--locked P4]
```
- `numbers lost` 与 `boundary markers decreased` 应为 none；若非 none，逐项说明是随一句无据疑虑一起删除的，否则改回。
- 请求限定了范围时用 `--only/--locked`，`scope violations` 必须为 0。
- `defensive candidates left`：逐条确认有记录依据才保留。
- 无 shell 时按 calibration-rules 第 4 节清单人工核对。

### 第 6 步 交付（运行输出契约 v0.6）
最终回复**只输出一个 JSON 对象**（不加 ``` 代码块、不加前后说明），并把同一内容写入 `/app/output/result.json`（目录可写时）：

```
{"case_id": "<case.json 中的 case_id>",
 "result": {"text": "<完整修订正文，全部段落，不是片段或 diff>"},
 "evidence": [{"material_id": "<记录中的编号或 evidence.md#小节>", "supports": "<修订稿中依赖该材料的主张或保留的限定>"}],
 "changes": [{"location": "P2S2", "before": "<原句>", "after": "<改后句；删除则为空字符串>", "reason": "<D1/D2/D3/D4/M 及依据，例如：D1，记录未报告饮食因素>"}],
 "status": {"code": "success", "reason": ""},
 "uncertainties": []}
```

- `evidence`：覆盖修订稿中的核心发现、关键比较和保留下来的必要限定，每条指向材料编号。
- `changes`：记录主要改动；不能用改动清单代替完整稿。原稿无需修改时 `changes` 为空，`result.text` 给原稿全文。
- `status.code` 取 `success / partial / unable_to_determine / refused / failed`；非 success 时 `reason` 写实际原因（如附件缺失）。
- `uncertainties`：只写实际影响交付的材料缺口；没有就是空列表。
- 不伪造文件、引用或执行状态。

## 异常与边界

| 情况 | 处理 |
|---|---|
| 某句疑虑是否有据无法从记录判定 | 保留原句，写入 `uncertainties` |
| 请求与必要科学信息冲突（如要求删掉阴性结果） | 不删除必要信息，`status.reason` 或 `uncertainties` 说明 |
| 附件缺失、读不到 | 只处理能核对的部分，`status.code` 为 partial 并说明缺失项；不编造 |
| 请求实为翻译/摘录/仅判断 | 按该任务原意完成，不套清稿规则 |
| 预算紧张（每次运行约 64 次请求、900 秒） | 先写出完整 JSON（至少处理最明确的 D 类句），再增量补全 |

## 资源文件

| 文件 | 作用 |
|---|---|
| `references/calibration-rules.md` | 证据账本、D1–D4 类型、数字与统计结论写法、必须保留的限定、不升级原则、自查清单 |
| `references/cleanup-examples.md` | 自编示例：逐句判定表与修订前后对照，包括"保持原样"的情形 |
| `scripts/dwkit.py` | 离线工具（仅标准库）：`inventory`、`segment`、`scan`、`compare`（数字/边界词/范围核对）、`log` |
| `README.md` | 安装、调用、限制、失败情形与复用方法 |
