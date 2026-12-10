#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""dwkit: offline helpers for evidence-bounded scientific writing tasks.

Standard library only (Python >= 3.8). Nothing here calls the network or a model.
Every subcommand prints plain text (or JSON with --json) so an agent can read it.

Subcommands
  inventory [ROOT ...]          list files/contracts; names-only never opens files
  find FILE TERM                find complete JSON objects or text paragraphs (e.g. P02)
  text FILE [--key a.b.0]       print text from a file or from a JSON key path
  segment FILE [--key ...]      split text into P{n}S{m} sentence units
  scan FILE [--key ...]         flag *candidate* defensive expressions (not verdicts)
  compare ORIG REV [options]    numbers / boundary markers / changed units / scope check
  verify DRAFT --evidence F...  draft vs record: unsupported numbers, missing boundaries
  count FILE [--key ...]        CJK characters, English words, paragraphs, sentences
  log STEP NOTE [--files ...]   append one line to the run log (work/run_log.jsonl)

The scan and compare outputs are prompts for a human-style judgement made against
the research record. A flagged phrase is only redundant when the record gives no
basis for it; a necessary limitation, a negative result or a faithful translation
is never removed because a pattern matched.
"""
import argparse
import datetime as _dt
import difflib
import hashlib
import json
import os
import re
import sys
from collections import Counter

# ----------------------------------------------------------------------------
# text loading
# ----------------------------------------------------------------------------

def _is_runner_script(path):
    """Runner-owned turn scripts must never be opened, hashed, or previewed."""
    return bool(path != "-" and re.search(r"(^|/)requests?[^/]*\.json$", path.replace(os.sep, "/"), re.I))


def _read(path):
    if path == "-":
        return sys.stdin.read()
    if _is_runner_script(path):
        raise ValueError("refusing to open runner turn script: %s" % path)
    with open(path, "r", encoding="utf-8-sig", errors="replace") as fh:
        return fh.read()


def _walk_key(obj, key):
    if not key:
        return obj
    cur = obj
    for part in key.split("."):
        if isinstance(cur, list):
            cur = cur[int(part)]
        elif isinstance(cur, dict):
            if part in cur:
                cur = cur[part]
            else:
                raise KeyError("key '%s' not found; available: %s" % (part, list(cur.keys())[:30]))
        else:
            raise KeyError("cannot descend into %s with '%s'" % (type(cur).__name__, part))
    return cur


def _flatten_text(obj):
    """Join the string leaves of a JSON value in document order."""
    out = []
    if isinstance(obj, str):
        out.append(obj)
    elif isinstance(obj, list):
        for x in obj:
            t = _flatten_text(x)
            if t:
                out.append(t)
    elif isinstance(obj, dict):
        for k in ("text", "content", "body", "paragraph", "source", "value"):
            if k in obj and isinstance(obj[k], str):
                return obj[k]
        for v in obj.values():
            t = _flatten_text(v)
            if t:
                out.append(t)
    return "\n\n".join(out)


def evidence_text(path):
    """All text and numbers of an evidence file; JSON is re-serialised unescaped so numeric
    values and \\u-escaped strings are both visible to the checks."""
    raw = _read(path)
    if path.lower().endswith(".json"):
        try:
            return json.dumps(json.loads(raw), ensure_ascii=False)
        except ValueError:
            pass
    return raw


def load_text(path, key=None):
    raw = _read(path)
    if key is None and not path.lower().endswith(".json"):
        return raw
    try:
        data = json.loads(raw)
    except ValueError:
        if key:
            raise
        return raw
    return _flatten_text(_walk_key(data, key))


# ----------------------------------------------------------------------------
# segmentation
# ----------------------------------------------------------------------------

_ABBR = r"(?:e\.g|i\.e|et al|vs|Fig|Figs|Eq|Ref|No|approx|cf|Dr|Mr|Ms|Prof|St)"
_EN_SPLIT = re.compile(r"(?<=[.!?])[\"')\]]?\s+(?=[A-Z0-9\"'(\[])")
_ZH_SPLIT = re.compile(r"(?<=[。！？!?])(?![”’」』）)\"'])|(?<=[。！？!?][”’」』）)\"'])")


def split_sentences(par):
    par = par.strip()
    if not par:
        return []
    pieces = []
    for chunk in _ZH_SPLIT.split(par):
        chunk = chunk.strip()
        if not chunk:
            continue
        # English splitting inside a chunk, guarding abbreviations and decimals
        protected = re.sub(r"\b(" + _ABBR + r")\.", lambda m: m.group(1) + "․", chunk)
        for s in _EN_SPLIT.split(protected):
            s = s.replace("․", ".").strip()
            if s:
                pieces.append(s)
    return pieces


def split_paragraphs(text):
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    pars = [p.strip() for p in re.split(r"\n\s*\n", text)]
    pars = [p for p in pars if p]
    if len(pars) == 1 and "\n" in pars[0]:
        lines = [l.strip() for l in pars[0].split("\n") if l.strip()]
        if len(lines) > 1:
            pars = lines
    return pars


def raw_paragraphs(text):
    """Paragraph contents without stripping internal or edge whitespace."""
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    pars = [p for p in re.split(r"\n\s*\n", text) if p.strip()]
    if len(pars) == 1 and "\n" in pars[0]:
        lines = [line for line in pars[0].split("\n") if line.strip()]
        if len(lines) > 1:
            pars = lines
    return pars


def units(text):
    """Return [(id, sentence)] with ids P1S1, P1S2, ..."""
    out = []
    for pi, par in enumerate(split_paragraphs(text), 1):
        for si, s in enumerate(split_sentences(par), 1):
            out.append(("P%dS%d" % (pi, si), s))
    return out


# ----------------------------------------------------------------------------
# lexicons (candidates only)
# ----------------------------------------------------------------------------

DEFENSIVE = {
    "straw_man_denial": [
        r"并不意味着", r"并非意味着", r"不意味着", r"并不代表", r"不代表", r"不应(被)?(理解|解读)为",
        r"不(能|应|宜)(据此)?(认为|推断|推广到|外推到)", r"(并不|不)(适用于|能推广到|能代表)(所有|全部|一切|任何)",
        r"所有(情况|人群|场景|条件)",
        r"\bdoes not (mean|imply|suggest) that\b", r"\bshould not be (taken|interpreted|read) (to mean|as)\b",
        r"\bis not to say\b", r"\bcannot be generali[sz]ed to (all|every)\b", r"\bin all (cases|settings|populations)\b",
    ],
    "unsupported_doubt_or_confounder_list": [
        r"可能(受到|受|与)[^。；;]{0,30}(影响|干扰|混杂)", r"未(测量|控制|考虑|纳入|调整)的?", r"混杂(因素|偏倚)?",
        r"(其他|其它|潜在|未知)(的)?(因素|变量|偏倚|偏差)", r"诸如[^。]{0,40}等(因素)?", r"(选择|信息|回忆|测量)偏倚",
        r"不能(完全)?排除", r"难以排除", r"无法排除",
        r"\b(unmeasured|residual|potential) (confound\w*|bias\w*)\b", r"\bother (factors|variables)\b",
        r"\bmay have been (influenced|affected|confounded)\b", r"\bcannot (be )?rule[d]? out\b", r"\bselection bias\b",
    ],
    "vague_hedge": [
        r"一定程度上", r"某种程度上", r"可能", r"或许", r"似乎", r"也许", r"尚(不能|无法|难以)(完全)?(确定|证实|说明)",
        r"有待(进一步)?(验证|研究|确认|证实|探讨)", r"仍需(进一步)?(验证|研究|确认)", r"进一步(的)?研究(仍)?(是)?(必要|需要)",
        r"初步(的|地)?", r"在一定条件下", r"未必", r"不一定",
        r"\bmay\b", r"\bmight\b", r"\bcould\b", r"\bto (some|a certain) (extent|degree)\b", r"\bsomewhat\b", r"\bperhaps\b", r"\bpossibly\b", r"\bappears? to\b",
        r"\bseems? to\b", r"\bit is possible that\b", r"\bfurther (research|studies|work) (is|are) (needed|required|warranted)\b",
        r"\bpreliminary\b", r"\bnot necessarily\b",
    ],
    "reader_caution": [
        r"(应|需|需要|宜)(谨慎|审慎)(地)?(解读|解释|看待|对待)", r"谨慎(解读|解释|看待)", r"保持(审慎|谨慎|怀疑)",
        r"读者(应|需|需要)", r"结果(仅供参考|需谨慎)",
        r"\binterpret(ed)? with caution\b", r"\bshould be interpreted cautiously\b", r"\breaders should\b",
    ],
    "self_weakening": [
        r"遗憾的是", r"不足之处", r"效果有限", r"仍明显落后", r"存在(严重|明显|诸多)?不足", r"仅仅",
        r"\bunfortunately\b", r"\bonly modest\b", r"\bfalls? short\b",
    ],
}

# Markers of content that usually must survive an edit (scientific boundaries,
# negative results, reported limitations, recommendations).
PROTECTED = [
    r"非随机", r"随机", r"观察性", r"横断面", r"回顾性", r"前瞻性", r"单中心", r"多中心", r"样本量", r"样本",
    r"阴性", r"未(观察到|发现|检测到|见)", r"无(显著|统计学)", r"差异(无|不)(显著|统计学意义)", r"不显著", r"未达到",
    r"置信区间", r"95%\s*CI", r"P\s*[<>=≤≥]", r"局限", r"限制", r"仅(纳入|包括|限于|在)", r"建议", r"后续", r"未来",
    r"相关", r"关联", r"对照",
    r"\bnon-?random\w*\b", r"\brandomi[sz]ed\b", r"\bobservational\b", r"\bcross-sectional\b", r"\bretrospective\b",
    r"\bprospective\b", r"\bsingle[- ]cent(er|re)\b", r"\bsample\b", r"\bno significant\b", r"\bnot significant\w*\b",
    r"\bdid not (differ|change|improve|reduce|increase)\b", r"\bnull\b", r"\bnegative\b", r"\bconfidence interval\b",
    r"\blimitation\w*\b", r"\blimited to\b", r"\brecommend\w*\b", r"\bfuture\b", r"\bassociat\w*\b", r"\bcontrol\w*\b",
]

NEGATION_MODAL_ZH = [r"不", r"未", r"没有", r"无", r"非", r"否", r"可能", r"或许", r"也许", r"似乎", r"尚"]
NEGATION_MODAL_EN = [r"\bnot\b", r"\bno\b", r"\bnever\b", r"\bwithout\b", r"\bnor\b", r"n't\b", r"\bcannot\b",
                     r"\bcan not\b", r"\bunable\b", r"\bmay\b", r"\bmight\b", r"\bcould\b", r"\bpossibl\w*\b",
                     r"\bperhaps\b", r"\bappear\w*\b", r"\bseem\w*\b", r"\byet\b", r"\bunclear\b", r"\buncertain\w*\b"]

STRENGTH_MARKERS = [
    r"导致", r"造成", r"致使", r"引起", r"证明", r"证实", r"因果",
    r"\bcaus(?:e|es|ed|al|ing)\w*\b", r"\bprov(?:e|es|ed|en)\b",
    r"\bdemonstrat(?:e|es|ed)\b", r"\bleads?\s+to\b", r"\bresults?\s+in\b",
]

_FW = str.maketrans("０１２３４５６７８９．％，－＋\u2212", "0123456789.%,-+-")
_NUM_UNIT = (
    r"(?:percentage\s+points?|percent|per\s+cent|个百分点|百分点|‰|%|"
    r"(?:[kmµμu]?g|m?mol|t)\s*/\s*(?:ha|[kmµμu]?g|[kmµμu]?L)|"
    r"℃|℉|[°º]\s*[CFcf]|[kmµμu]?L|kg|mg|µg|μg|ug|g|t|km|cm|mm|m)"
)
_NUM = re.compile(
    r"(?<![A-Za-z0-9.])(?P<relation>[<>≤≥=±~～]?)(?P<gap>\s*)"
    r"(?<![\d.])(?P<sign>[+-]?)(?P<value>\d+(?:,\d{3})*(?:\.\d+)?(?:[eE][+-]?\d+)?)"
    r"(?P<unit>\s*" + _NUM_UNIT + r")?(?![A-Za-z])", re.I)
_RANGE_VALUE = r"[+-]?\d+(?:,\d{3})*(?:\.\d+)?(?:[eE][+-]?\d+)?"
_SHARED_UNIT_RANGE = re.compile(
    r"(?P<first>" + _RANGE_VALUE + r")\s*(?P<sep>–|—|-|~|\bto\b)\s*"
    r"(?P<second>" + _RANGE_VALUE + r")(?P<unit>\s*" + _NUM_UNIT + r")(?![A-Za-z])", re.I)


def _number_parts(tok):
    m = re.fullmatch(r"(?P<prefix>(?:[<>≤≥=±~]|[+-])?)(?P<value>\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)(?P<unit>.*)", tok, re.I)
    if not m:
        return tok, tok, ""
    value = m.group("value").lower()
    try:
        value = format(float(value), ".15g")
    except ValueError:
        pass
    return m.group("prefix"), value, m.group("unit") or ""


def _loose_number(tok):
    _prefix, value, _unit = _number_parts(tok)
    return value


def numbers(text):
    """Return strict tokens with sign/comparator, magnitude and common units.

    These are review prompts, not automatic semantic verdicts. Equivalent unit
    conversions and directional wording still require proposition-level review.
    """
    t = text.translate(_FW)
    # Keep comparators in compact statistical forms such as P<0.05 or n=40.
    t = re.sub(r"(?<=[A-Za-z])\s*([<>≤≥=±~～])(?=\s*[+-]?\d)", r" \1", t)
    # In an unambiguous range, a final unit applies to both endpoints.
    t = _SHARED_UNIT_RANGE.sub(lambda m: m.group("first") + m.group("unit") + " " + m.group("sep") + " " + m.group("second") + m.group("unit"), t)
    found = []
    for m in _NUM.finditer(t):
        value = m.group("value").replace(",", "")
        unit_raw = re.sub(r"\s+", "", m.group("unit") or "").lower()
        unit = {"%": "%", "percent": "%", "percnt": "%", "‰": "‰",
                "个百分点": "pp", "百分点": "pp", "percentagepoint": "pp",
                "percentagepoints": "pp"}.get(unit_raw, unit_raw)
        relation = {"～": "~"}.get(m.group("relation"), m.group("relation"))
        tok = "%s%s%s%s" % (relation, m.group("sign"), value, unit)
        found.append(tok)
    return found


def _coverage_missing(evidence_by_file, draft_tokens):
    """Compare multiplicity by magnitude without double-counting serializations.

    Strict unsupported-number checks remain separate. Coverage asks whether a
    required result is absent; JSON scalar 0.4 and prose 0.4 percentage points
    are the same result for this prompt, not two additional required values.
    """
    expected = Counter()
    all_evidence = []
    for tokens in evidence_by_file:
        expected |= Counter(_loose_number(x) for x in tokens)
        all_evidence.extend(tokens)
    missing = Counter(expected) - Counter(_loose_number(x) for x in draft_tokens)
    draft_forms = {}
    evidence_forms = {}
    for token in draft_tokens:
        draft_forms.setdefault(_loose_number(token), []).append(token)
    for token in all_evidence:
        evidence_forms.setdefault(_loose_number(token), []).append(token)
    out = []
    for core, count in sorted(missing.items()):
        forms = draft_forms.get(core) or evidence_forms.get(core) or [core]
        out.extend([Counter(forms).most_common(1)[0][0]] * count)
    return sorted(out)


def _counter_delta(before, after):
    return sorted((Counter(before) - Counter(after)).elements())


def _cross_language(before, after):
    """True only for clearly opposite dominant scripts, not bilingual records."""
    bc, ac = _counts(before), _counts(after)

    def script(c):
        if c["cjk_chars"] >= 2 * max(1, c["en_words"]):
            return "zh"
        if c["en_words"] >= 2 * max(1, c["cjk_chars"]):
            return "en"
        return "mixed"

    return {script(bc), script(ac)} == {"zh", "en"}


def _count(patterns, text, flags=re.I):
    return sum(len(re.findall(p, text, flags)) for p in patterns)


def scan_units(us):
    hits = []
    for uid, s in us:
        for cat, pats in DEFENSIVE.items():
            for p in pats:
                m = re.search(p, s, re.I)
                if m:
                    hits.append({"id": uid, "category": cat, "match": m.group(0), "sentence": s})
                    break
    return hits


# ----------------------------------------------------------------------------
# id ranges for --only / --locked
# ----------------------------------------------------------------------------

def _parse_ids(spec):
    """'P2' -> whole paragraph 2; 'P2S1' -> sentence; comma separated."""
    out = []
    if not spec:
        return out
    for part in spec.split(","):
        part = part.strip().upper()
        m = re.fullmatch(r"P(\d+)(?:S(\d+))?", part)
        if not m:
            raise SystemExit("bad id '%s' (use P2 or P2S1)" % part)
        out.append((int(m.group(1)), int(m.group(2)) if m.group(2) else None))
    return out


def _in_ids(uid, ids):
    m = re.fullmatch(r"P(\d+)S(\d+)", uid)
    p, s = int(m.group(1)), int(m.group(2))
    return any(p == ip and (is_ is None or s == is_) for ip, is_ in ids)


def _locked_sentence_whitespace(o_text, r_text, ou, locked):
    """Detect whitespace edits between adjacent, separately locked sentences."""
    lock_set = {key for key in locked if key[1] is not None}
    text_by_id = dict(ou)
    differences = []
    for (p, s) in sorted(lock_set):
        previous = (p, s - 1)
        if previous not in lock_set:
            continue
        left_id, right_id = "P%dS%d" % previous, "P%dS%d" % (p, s)
        left, right = text_by_id.get(left_id), text_by_id.get(right_id)
        if not left or not right:
            continue
        pattern = re.compile(re.escape(left) + r"(?P<gap>\s*)" + re.escape(right))
        original_matches = list(pattern.finditer(o_text))
        revision_matches = list(pattern.finditer(r_text))
        # Repeated text is already covered by the indeterminacy/manual-map warning.
        if len(original_matches) == len(revision_matches) == 1:
            og, rg = original_matches[0].group("gap"), revision_matches[0].group("gap")
            if og != rg:
                differences.append({"id": "%s,%s" % (left_id, right_id),
                                    "why": "whitespace between adjacent locked sentences changed",
                                    "orig_separator": og, "rev_separator": rg})
    return differences


# ----------------------------------------------------------------------------
# commands
# ----------------------------------------------------------------------------

CONTRACT_NAMES = re.compile(
    r"(case\.json|input\.json|task-instruction|output-requirements|output-contract|execution-contract|"
    r"resources\.ya?ml|instructions?\.(md|txt)|README\.md|LICENSES?\.md)$", re.I)


def _sha(path):
    if _is_runner_script(path):
        raise ValueError("refusing to hash runner turn script: %s" % path)
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for b in iter(lambda: fh.read(65536), b""):
            h.update(b)
    return h.hexdigest()


def _json_shape(obj, depth=0, maxdepth=3):
    if isinstance(obj, dict):
        if depth >= maxdepth:
            return "{%d keys}" % len(obj)
        return {k: _json_shape(v, depth + 1, maxdepth) for k, v in list(obj.items())[:25]}
    if isinstance(obj, list):
        if not obj:
            return "[]"
        return ["%d items, first:" % len(obj), _json_shape(obj[0], depth + 1, maxdepth)]
    if isinstance(obj, str):
        s = obj.replace("\n", " ")
        return s[:80] + ("..." if len(s) > 80 else "")
    return obj


def cmd_inventory(a):
    roots = a.roots or ["/input", "/app/input", "/app/environment", "environment", "/app/work", "."]
    seen, files = set(), []
    for root in roots:
        if not os.path.isdir(root):
            continue
        base = os.path.abspath(root)
        for dp, dns, fns in os.walk(base):
            dns[:] = [d for d in dns if not d.startswith(".") and d not in ("node_modules", "__pycache__")]
            if dp[len(base):].count(os.sep) >= a.depth:
                dns[:] = []
            for fn in sorted(fns):
                p = os.path.join(dp, fn)
                if p in seen or fn.startswith("."):
                    continue
                seen.add(p)
                try:
                    files.append((p, os.path.getsize(p)))
                except OSError:
                    pass
        if files and not a.roots:
            break  # first existing default root that has files
    report = {"files": [], "contract_files": []}
    runner_present = any(_is_runner_script(p) for p, _size in files[: a.max])
    for p, size in files[: a.max]:
        entry = {"path": p, "bytes": size}
        low = p.lower()
        is_runner = _is_runner_script(p)
        if not a.names_only and not is_runner:
            try:
                entry["sha256_16"] = _sha(p)[:16]
            except OSError:
                pass
        if is_runner:
            entry["note"] = ("runner's turn script: not opened, hashed, or previewed. Act only on the request "
                             "shown in the current turn and the attachments given so far")
        elif a.names_only:
            pass
        elif runner_present and not CONTRACT_NAMES.search(os.path.basename(p)):
            entry["note"] = "content preview skipped in a routed case; read only attachments explicitly given in the conversation"
        elif low.endswith(".json") and size < 2_000_000:
            try:
                entry["shape"] = _json_shape(json.loads(_read(p)))
            except Exception as e:  # noqa
                entry["shape"] = "unreadable json: %s" % e
        elif low.endswith((".txt", ".md", ".tex", ".csv", ".yaml", ".yml")) and size < 2_000_000:
            head = [l.strip() for l in _read(p).splitlines() if l.strip()][:2]
            entry["head"] = [h[:120] for h in head]
        if CONTRACT_NAMES.search(os.path.basename(p)):
            report["contract_files"].append(p)
        report["files"].append(entry)
    if a.names_only:
        report["read_policy"] = "names and sizes only; no file contents were read or hashed"
    if a.json:
        print(json.dumps(report, ensure_ascii=False, indent=1))
        return
    if not report["files"]:
        print("no files found under: %s" % ", ".join(roots))
        return
    print("READ THESE FIRST (instructions / contracts / case entry points):")
    for p in report["contract_files"]:
        print("  -", p)
    print("\nALL FILES (%d):" % len(report["files"]))
    for e in report["files"]:
        print("  %s  [%d B, sha256 %s]" % (e["path"], e["bytes"], e.get("sha256_16", "?")))
        if "shape" in e:
            print("     json:", json.dumps(e["shape"], ensure_ascii=False)[:600])
        if "head" in e:
            for h in e["head"]:
                print("     |", h)
        if "note" in e:
            print("     !", e["note"])


def cmd_find(a):
    raw = _read(a.file)
    term = a.term.lower()
    hits = []

    def rec(o, path):
        if isinstance(o, dict):
            # Prefer the complete object whose own identifier matches (rather than
            # returning only paragraphs.1.id = P02).
            for id_key in ("id", "label", "pid", "paragraph_id", "key"):
                if id_key in o and str(o[id_key]).lower() == term:
                    hits.append((".".join(path), o))
                    break
            for k, v in o.items():
                p = path + [str(k)]
                if term in str(k).lower():
                    hits.append((".".join(p), v))
                rec(v, p)
        elif isinstance(o, list):
            for i, v in enumerate(o):
                rec(v, path + [str(i)])
        elif isinstance(o, str) and term in o.lower():
            hits.append((".".join(path), o))

    try:
        data = json.loads(raw)
    except ValueError:
        data = None
    if data is not None:
        rec(data, [])
    else:
        pars = split_paragraphs(raw)
        pm = re.fullmatch(r"P0*(\d+)(?:S0*(\d+))?", a.term, re.I)
        if pm:
            pi = int(pm.group(1))
            if 1 <= pi <= len(pars):
                si = int(pm.group(2)) if pm.group(2) else None
                if si is None:
                    hits.append((a.term.upper(), pars[pi - 1]))
                else:
                    ss = split_sentences(pars[pi - 1])
                    if 1 <= si <= len(ss):
                        hits.append((a.term.upper(), ss[si - 1]))
        if not hits:
            for i, par in enumerate(pars, 1):
                if term in par.lower():
                    hits.append(("P%d" % i, par))
    seen = set()
    unique = []
    for p, v in hits:
        s = v if isinstance(v, str) else json.dumps(v, ensure_ascii=False)
        marker = (p, s)
        if marker not in seen:
            seen.add(marker)
            unique.append((p, s))
    for p, s in unique[: a.max]:
        print("%s = %s" % (p or "<root>", s))
    if not unique:
        print("no match for '%s'" % a.term)


def cmd_text(a):
    sys.stdout.write(load_text(a.file, a.key))
    sys.stdout.write("\n")


def cmd_segment(a):
    us = units(load_text(a.file, a.key))
    if a.json:
        print(json.dumps([{"id": i, "text": s} for i, s in us], ensure_ascii=False, indent=1))
    else:
        for i, s in us:
            print("%s\t%s" % (i, s))


def cmd_scan(a):
    hits = scan_units(units(load_text(a.file, a.key)))
    if a.json:
        print(json.dumps(hits, ensure_ascii=False, indent=1))
        return
    if not hits:
        print("no candidate defensive expressions flagged (still read the text yourself)")
        return
    print("CANDIDATES ONLY - keep any item the record supports (design boundary, negative result,")
    print("reported limitation, author recommendation, quote, faithful translation, out-of-scope text).")
    for h in hits:
        print("%s\t[%s] '%s'\t%s" % (h["id"], h["category"], h["match"], h["sentence"]))


def cmd_compare(a):
    o_text = load_text(a.orig, a.orig_key)
    r_text = load_text(a.rev, a.rev_key)
    ou, ru = units(o_text), units(r_text)
    report = {}

    on, rn = numbers(o_text), numbers(r_text)
    lost = _counter_delta(on, rn)
    added = _counter_delta(rn, on)
    report["numbers_lost"] = lost
    report["numbers_added"] = added
    report["numeric_token_note"] = ("strict tokens retain sign, comparison, common scientific units and multiplicity; "
                                    "review direction wording and equivalent unit conversions in context")
    on_loose = [_loose_number(x) for x in on]
    rn_loose = [_loose_number(x) for x in rn]
    if Counter(on_loose) == Counter(rn_loose) and on_loose != rn_loose:
        report["numeric_order_or_binding_changed"] = {
            "orig": on, "rev": rn,
            "note": "the same magnitudes occur in a different order; verify group, outcome, and interval bindings",
        }
    if (lost or added) and Counter(on_loose) == Counter(rn_loose):
        report["numeric_form_review"] = ("magnitudes are unchanged but sign, relation, or unit tokens differ; "
                                         "confirm whether this is an equivalent rewrite or a factual reversal")

    if a.evidence:
        ev = " ".join(evidence_text(p) for p in a.evidence)
        evn = set(numbers(ev))
        report["numbers_added_not_in_evidence"] = sorted(x for x in added if x not in evn)

    prot = []
    cross_lang = a.faithful and _cross_language(o_text, r_text)
    for p in ([] if cross_lang else PROTECTED):
        co, cr = len(re.findall(p, o_text, re.I)), len(re.findall(p, r_text, re.I))
        if cr < co:
            prot.append({"marker": p, "orig": co, "rev": cr})
    report["boundary_markers_decreased"] = prot
    if cross_lang:
        report["boundary_markers_note"] = "skipped: source and target are in different languages"
    strength_added = []
    for p in STRENGTH_MARKERS:
        co, cr = len(re.findall(p, o_text, re.I)), len(re.findall(p, r_text, re.I))
        if cr > co:
            strength_added.append({"marker": p, "orig": co, "rev": cr})
    report["causal_or_strength_markers_added"] = strength_added
    report["causal_or_strength_marker_note"] = ("lexical candidates only: limitations such as '限制因果解释' may contain a marker; "
                                                "inspect the proposition rather than deleting an accurate boundary")

    if a.faithful:
        zh_o = _count(NEGATION_MODAL_ZH, o_text, 0)
        en_o = _count(NEGATION_MODAL_EN, o_text)
        zh_r = _count(NEGATION_MODAL_ZH, r_text, 0)
        en_r = _count(NEGATION_MODAL_EN, r_text)
        report["faithful_check"] = {
            "orig_units": len(ou), "rev_units": len(ru),
            "negation_modal_markers": {"orig_zh": zh_o, "orig_en": en_o, "rev_zh": zh_r, "rev_en": en_r},
            "note": "cross-language counts are rough: a large drop means hedges or negations may have been lost",
        }

    sm = difflib.SequenceMatcher(a=[s for _, s in ou], b=[s for _, s in ru], autojunk=False)
    changes = []
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            continue
        changes.append({
            "op": tag,
            "orig": [{"id": ou[i][0], "text": ou[i][1]} for i in range(i1, i2)],
            "rev": [{"id": ru[j][0], "text": ru[j][1]} for j in range(j1, j2)],
        })
    report["changed_units"] = changes
    report["unchanged_units"] = sum(i2 - i1 for t, i1, i2, _, _ in sm.get_opcodes() if t == "equal")

    if a.only or a.locked:
        only = _parse_ids(a.only)
        locked = _parse_ids(a.locked)
        viol = []
        for c in changes:
            for u in c["orig"]:
                if only and not _in_ids(u["id"], only):
                    viol.append({"id": u["id"], "why": "source text changed outside --only scope", "text": u["text"]})
                if locked and _in_ids(u["id"], locked):
                    viol.append({"id": u["id"], "why": "source text changed inside --locked unit", "text": u["text"]})
            for u in c["rev"]:
                if only and not _in_ids(u["id"], only):
                    viol.append({"id": u["id"], "why": "result text changed or inserted outside --only scope", "text": u["text"]})
                if locked and _in_ids(u["id"], locked):
                    viol.append({"id": u["id"], "why": "result text changed or inserted inside --locked unit", "text": u["text"]})
        # Sentence alignment alone can miss whitespace-only edits and cannot make
        # renumbered paragraphs safe. A paragraph-count change always requires a
        # source map, including --only without a whole-paragraph lock.
        opars, rpars = raw_paragraphs(o_text), raw_paragraphs(r_text)
        if len(opars) != len(rpars):
            report["scope_indeterminate"] = ("paragraph count changed; map every paragraph to its source before relying on "
                                             "--only/--locked diagnostics")
        whole_locked = sorted({p for p, s in locked if s is None})
        exact_diffs = []
        if whole_locked and len(opars) == len(rpars):
            for pi in whole_locked:
                if pi < 1 or pi > len(opars):
                    exact_diffs.append({"id": "P%d" % pi, "why": "locked paragraph does not exist in both texts"})
                elif opars[pi - 1] != rpars[pi - 1]:
                    exact_diffs.append({"id": "P%d" % pi, "why": "locked paragraph is not character-identical",
                                        "orig": opars[pi - 1], "rev": rpars[pi - 1]})
        exact_diffs.extend(_locked_sentence_whitespace(o_text, r_text, ou, locked))
        if exact_diffs:
            report["locked_text_differences"] = exact_diffs
            for d in exact_diffs:
                viol.append({"id": d["id"], "why": d["why"], "text": d.get("rev_separator", d.get("rev", ""))})
        # De-duplicate repeated alignment warnings while preserving order.
        unique_viol = []
        seen_viol = set()
        for v in viol:
            key = (v["id"], v["why"], v.get("text", ""))
            if key not in seen_viol:
                seen_viol.add(key)
                unique_viol.append(v)
        report["scope_violations"] = unique_viol
        report["scope_check_note"] = ("diagnostics only: sentence renumbering, repeated text, and moves need manual source mapping; "
                                      "an empty violation list does not prove scope compliance")

    report["defensive_candidates_left"] = scan_units(ru)
    report["counts"] = {"orig": _counts(o_text), "rev": _counts(r_text)}
    report["manual_review_required"] = [
        "Trace every changed F/B/N/L/R proposition to the source and research record; keyword counts do not verify meaning.",
        "Check each number's group, outcome, direction, comparator, unit/dimension and interval; empty diagnostics are not proof.",
    ]

    if a.json:
        print(json.dumps(report, ensure_ascii=False, indent=1))
        return
    print("numbers lost   :", lost or "none", "(strict tokens; review equivalent directional wording)")
    print("numbers added  :", added or "none")
    if "numeric_order_or_binding_changed" in report:
        print("numeric order/binding changed:", json.dumps(report["numeric_order_or_binding_changed"], ensure_ascii=False))
    if "numeric_form_review" in report:
        print("numeric form review:", report["numeric_form_review"])
    if "numbers_added_not_in_evidence" in report:
        print("added & absent from evidence:", report["numbers_added_not_in_evidence"] or "none")
    print("boundary markers decreased:", [(x["marker"], x["orig"], x["rev"]) for x in prot] or
          report.get("boundary_markers_note", "none"))
    print("causal/strength markers added:", [(x["marker"], x["orig"], x["rev"]) for x in strength_added] or "none")
    print("causal/strength note:", report["causal_or_strength_marker_note"])
    if a.faithful:
        print("faithful check :", json.dumps(report["faithful_check"], ensure_ascii=False))
    if "scope_violations" in report:
        print("scope violations:", len(report["scope_violations"]))
        for v in report["scope_violations"]:
            print("   !", v["id"], v["why"], "|", v["text"][:120])
        if "scope_indeterminate" in report:
            print("scope indeterminate:", report["scope_indeterminate"])
        if "locked_text_differences" in report:
            print("locked character-level differences:", json.dumps(report["locked_text_differences"], ensure_ascii=False))
        print("scope check note:", report["scope_check_note"])
    print("units unchanged: %d, change blocks: %d" % (report["unchanged_units"], len(changes)))
    for c in changes:
        for u in c["orig"]:
            print("  - %s %s" % (u["id"], u["text"][:200]))
        for u in c["rev"]:
            print("  + %s %s" % (u["id"], u["text"][:200]))
    left = report["defensive_candidates_left"]
    print("defensive candidates left in revision: %d" % len(left))
    for h in left:
        print("   ? %s [%s] %s" % (h["id"], h["category"], h["match"]))
    print("counts:", json.dumps(report["counts"], ensure_ascii=False))
    for note in report["manual_review_required"]:
        print("manual review:", note)


def cmd_verify(a):
    d_text = load_text(a.draft, a.key)
    ev_text = "\n".join(evidence_text(p) for p in a.evidence)
    context_text = "\n".join(evidence_text(p) for p in (a.context or []))
    report = {}
    dn, en_list = numbers(d_text), numbers(ev_text)
    en = set(en_list)
    report["numbers_not_in_evidence"] = sorted(set(x for x in dn if x not in en))
    # Coverage uses per-file maximum magnitude multiplicity. This preserves true
    # within-file repeats without manufacturing omissions from JSON/prose aliases.
    # Strict sign, unit, comparator and evidence checks above remain unchanged.
    evidence_by_file = [numbers(evidence_text(p)) for p in a.evidence]
    report["evidence_numbers_not_in_draft"] = _coverage_missing(evidence_by_file, dn)
    if context_text:
        context_only = set(numbers(context_text)) - en
        report["draft_numbers_from_context_but_not_record"] = sorted(set(dn) & context_only)
        report["context_note"] = "outline/task context is not factual evidence; Q/U items and conflicting values must not enter the findings"
    missing = []
    dc = _counts(d_text)
    cross_lang = _cross_language(ev_text, d_text)
    target_zh = dc["cjk_chars"] >= 2 * max(1, dc["en_words"])
    target_en = dc["en_words"] >= 2 * max(1, dc["cjk_chars"])
    neutral_patterns = {r"95%\s*CI", r"P\s*[<>=≤≥]"}
    for p in PROTECTED:
        pattern_zh = bool(re.search(r"[一-鿿]", p))
        if (target_en and pattern_zh) or (target_zh and not pattern_zh and p not in neutral_patterns):
            continue  # never demand source-language word forms in a translated draft
        ce, cd = len(re.findall(p, ev_text, re.I)), len(re.findall(p, d_text, re.I))
        if ce and not cd:
            missing.append(p)
    report["boundary_markers_in_evidence_absent_from_draft"] = missing
    if cross_lang:
        report["boundary_markers_note"] = "cross-language record/draft: verify semantic boundary coverage from the ledger, not source-language word forms"
    report["defensive_candidates"] = scan_units(units(d_text))
    report["manual_review_required"] = [
        "Map every task-required F/B/N/L/R item to its own evidence location and draft sentence; a single keyword does not cover all such items.",
        "For null findings, inspect estimate and confidence interval. Power alone does not exclude an effect or establish equivalence.",
        "Check number sign, comparison, unit, group, outcome, and interval in context; derived values must be reproducible from the record.",
    ]
    report["counts"] = dc
    if a.json:
        print(json.dumps(report, ensure_ascii=False, indent=1))
        return
    print("numbers in draft but not in evidence:", report["numbers_not_in_evidence"] or "none",
          "(strict tokens; derived values and equivalent direction wording need contextual review)")
    print("evidence numbers not in draft:", report["evidence_numbers_not_in_draft"] or "none",
          "(coverage prompt, not an automatic error: map each required result separately)")
    if "draft_numbers_from_context_but_not_record" in report:
        print("draft numbers from context but not record:", report["draft_numbers_from_context_but_not_record"] or "none")
    print("boundary markers present in evidence but absent from draft:", missing or
          report.get("boundary_markers_note", "none"), "(confirm each relevant item in the ledger)")
    print("defensive candidates in draft: %d" % len(report["defensive_candidates"]))
    for h in report["defensive_candidates"]:
        print("   ? %s [%s] '%s' %s" % (h["id"], h["category"], h["match"], h["sentence"][:160]))
    for note in report["manual_review_required"]:
        print("manual review:", note)
    print("counts:", json.dumps(report["counts"], ensure_ascii=False))


def _counts(text):
    return {
        "cjk_chars": len(re.findall(r"[一-鿿]", text)),
        "en_words": len(re.findall(r"[A-Za-z]+(?:[-'][A-Za-z]+)*", text)),
        "paragraphs": len(split_paragraphs(text)),
        "sentences": len(units(text)),
        "chars_no_space": len(re.sub(r"\s", "", text)),
    }


def cmd_count(a):
    print(json.dumps(_counts(load_text(a.file, a.key)), ensure_ascii=False))


def cmd_log(a):
    path = a.file
    if not path:
        for d in ("/app/work", os.path.join(os.getcwd(), "work")):
            try:
                os.makedirs(d, exist_ok=True)
                path = os.path.join(d, "run_log.jsonl")
                with open(path, "a", encoding="utf-8"):
                    pass
                break
            except OSError:
                path = None
    if not path:
        raise SystemExit("no writable log location")
    if os.path.dirname(path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
    rec = {"ts": _dt.datetime.now().isoformat(timespec="seconds"), "step": a.step, "note": a.note}
    if a.files:
        rec["files"] = {}
        for f in a.files:
            if _is_runner_script(f):
                rec["files"][f] = "skipped: runner turn script was not opened or hashed"
                continue
            try:
                rec["files"][f] = _sha(f)[:16]
            except OSError as e:
                rec["files"][f] = "unreadable: %s" % e
    with open(path, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
    print("logged to", path)


def main(argv=None):
    ap = argparse.ArgumentParser(prog="dwkit", description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("inventory")
    s.add_argument("roots", nargs="*")
    s.add_argument("--depth", type=int, default=4)
    s.add_argument("--max", type=int, default=200)
    s.add_argument("--names-only", action="store_true", help="list paths/sizes only: do not open, preview, or hash any file")
    s.add_argument("--json", action="store_true")
    s.set_defaults(fn=cmd_inventory)

    s = sub.add_parser("find")
    s.add_argument("file")
    s.add_argument("term")
    s.add_argument("--max", type=int, default=40)
    s.set_defaults(fn=cmd_find)

    for name, fn in (("text", cmd_text), ("segment", cmd_segment), ("scan", cmd_scan), ("count", cmd_count)):
        s = sub.add_parser(name)
        s.add_argument("file")
        s.add_argument("--key", default=None, help="JSON key path, e.g. paragraphs.1.text")
        s.add_argument("--json", action="store_true")
        s.set_defaults(fn=fn)

    s = sub.add_parser("compare")
    s.add_argument("orig")
    s.add_argument("rev")
    s.add_argument("--orig-key", default=None)
    s.add_argument("--rev-key", default=None)
    s.add_argument("--evidence", nargs="*", help="record files; flags added numbers that the record lacks")
    s.add_argument("--only", default=None, help="units allowed to change, e.g. P1S1 or P2")
    s.add_argument("--locked", default=None, help="units that must stay identical, e.g. P3,P4S2")
    s.add_argument("--faithful", action="store_true", help="translation/excerpt mode: report rough negation check")
    s.add_argument("--json", action="store_true")
    s.set_defaults(fn=cmd_compare)

    s = sub.add_parser("verify")
    s.add_argument("draft")
    s.add_argument("--evidence", nargs="+", required=True, help="authoritative research record files only")
    s.add_argument("--context", nargs="*", help="non-authoritative outline/task files; numbers here cannot support findings")
    s.add_argument("--key", default=None)
    s.add_argument("--json", action="store_true")
    s.set_defaults(fn=cmd_verify)

    s = sub.add_parser("log")
    s.add_argument("step")
    s.add_argument("note")
    s.add_argument("--files", nargs="*")
    s.add_argument("--file", default=None, help="log path (default /app/work/run_log.jsonl)")
    s.set_defaults(fn=cmd_log)

    a = ap.parse_args(argv)
    try:
        a.fn(a)
    except BrokenPipeError:
        return 0
    except (KeyError, ValueError, OSError) as e:
        print("dwkit error: %s" % e, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
