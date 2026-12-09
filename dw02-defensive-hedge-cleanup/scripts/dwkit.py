#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""dwkit: offline helpers for evidence-bounded scientific writing tasks.

Standard library only (Python >= 3.8). Nothing here calls the network or a model.
Every subcommand prints plain text (or JSON with --json) so an agent can read it.

Subcommands
  inventory [ROOT ...]          list input files, sha256, JSON keys, contract files
  find FILE TERM                find JSON paths whose key/value contains TERM (e.g. P02)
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

# ----------------------------------------------------------------------------
# text loading
# ----------------------------------------------------------------------------

def _read(path):
    if path == "-":
        return sys.stdin.read()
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
        r"一定程度上", r"某种程度上", r"或许", r"似乎", r"也许", r"可能在", r"尚(不能|无法|难以)(完全)?(确定|证实|说明)",
        r"有待(进一步)?(验证|研究|确认|证实|探讨)", r"仍需(进一步)?(验证|研究|确认)", r"进一步(的)?研究(仍)?(是)?(必要|需要)",
        r"初步(的|地)?", r"在一定条件下", r"未必", r"不一定",
        r"\bto (some|a certain) (extent|degree)\b", r"\bsomewhat\b", r"\bperhaps\b", r"\bpossibly\b", r"\bappears? to\b",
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
NEGATION_MODAL_EN = [r"\bnot\b", r"\bno\b", r"\bnever\b", r"\bwithout\b", r"\bnor\b", r"n't\b", r"\bmay\b",
                     r"\bmight\b", r"\bcould\b", r"\bpossibl\w*\b", r"\bperhaps\b", r"\bappear\w*\b", r"\bseem\w*\b",
                     r"\byet\b", r"\bunclear\b", r"\buncertain\w*\b"]

_FW = str.maketrans("０１２３４５６７８９．％，－＋\u2212", "0123456789.%,-+-")
_NUM = re.compile(r"(?<![A-Za-z0-9.])[<>≤≥=±~～]?\s*(?:(?<![0-9])-)?\d+(?:[.,]\d+)*(?:\s*%|\s*‰)?")


def numbers(text):
    t = text.translate(_FW)
    # the confidence level of an interval ("95% CI", "95%置信区间") is a convention, not a result
    t = re.sub(r"\b(?:90|95|99)\s*%\s*(?=CI\b|C\.I\.|confidence|置信)", " ", t, flags=re.I)
    found = []
    for m in _NUM.finditer(t):
        tok = re.sub(r"\s+", "", m.group(0))
        # signs are dropped: direction is often written in words ("下降 0.8%" vs "-0.8%")
        tok = tok.lstrip("<>≤≥=~～±+-")
        tok = tok.replace(",", "") if re.fullmatch(r"-?\d{1,3}(,\d{3})+(\.\d+)?%?", tok) else tok
        tok = tok.rstrip("%‰")  # "0.5%" and "0.5 个百分点" compare equal
        if tok and tok not in ("-",):
            found.append(tok)
    return found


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


# ----------------------------------------------------------------------------
# commands
# ----------------------------------------------------------------------------

CONTRACT_NAMES = re.compile(
    r"(case\.json|input\.json|task-instruction|output-requirements|output-contract|execution-contract|"
    r"resources\.ya?ml|instructions?\.(md|txt)|README\.md|LICENSES?\.md)$", re.I)


def _sha(path):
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
    for p, size in files[: a.max]:
        entry = {"path": p, "bytes": size}
        try:
            entry["sha256_16"] = _sha(p)[:16]
        except OSError:
            pass
        low = p.lower()
        if re.search(r"(^|/)requests?[^/]*\.json$", low):
            entry["note"] = ("runner's turn script: not previewed. Do not open it; act only on the request "
                             "shown in the current turn and the attachments given so far")
        elif a.names_only:
            pass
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
    data = json.loads(_read(a.file))
    term = a.term.lower()
    hits = []

    def rec(o, path):
        if isinstance(o, dict):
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
    rec(data, [])
    for p, v in hits[: a.max]:
        s = v if isinstance(v, str) else json.dumps(v, ensure_ascii=False)
        print("%s = %s" % (p or "<root>", s[:300].replace("\n", " ")))
    if not hits:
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
    lost = sorted(set(on) - set(rn))
    added = sorted(set(rn) - set(on))
    report["numbers_lost"] = lost
    report["numbers_added"] = added

    if a.evidence:
        ev = " ".join(evidence_text(p) for p in a.evidence)
        evn = set(numbers(ev))
        report["numbers_added_not_in_evidence"] = sorted(x for x in added if x not in evn)

    prot = []
    cross_lang = a.faithful and abs(_counts(o_text)["cjk_chars"] - _counts(r_text)["cjk_chars"]) > 0.5 * max(
        1, _counts(o_text)["cjk_chars"], _counts(r_text)["cjk_chars"])
    for p in ([] if cross_lang else PROTECTED):
        co, cr = len(re.findall(p, o_text, re.I)), len(re.findall(p, r_text, re.I))
        if cr < co:
            prot.append({"marker": p, "orig": co, "rev": cr})
    report["boundary_markers_decreased"] = prot
    if cross_lang:
        report["boundary_markers_note"] = "skipped: source and target are in different languages"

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
                    viol.append({"id": u["id"], "why": "changed outside --only scope", "text": u["text"]})
                if locked and _in_ids(u["id"], locked):
                    viol.append({"id": u["id"], "why": "changed inside --locked unit", "text": u["text"]})
            if not c["orig"] and c["rev"] and only:
                viol.append({"id": c["rev"][0]["id"], "why": "new text inserted (check it is inside scope)",
                             "text": c["rev"][0]["text"]})
        report["scope_violations"] = viol

    report["defensive_candidates_left"] = scan_units(ru)
    report["counts"] = {"orig": _counts(o_text), "rev": _counts(r_text)}

    if a.json:
        print(json.dumps(report, ensure_ascii=False, indent=1))
        return
    print("numbers lost   :", lost or "none")
    print("numbers added  :", added or "none")
    if "numbers_added_not_in_evidence" in report:
        print("added & absent from evidence:", report["numbers_added_not_in_evidence"] or "none")
    print("boundary markers decreased:", [(x["marker"], x["orig"], x["rev"]) for x in prot] or
          report.get("boundary_markers_note", "none"))
    if a.faithful:
        print("faithful check :", json.dumps(report["faithful_check"], ensure_ascii=False))
    if "scope_violations" in report:
        print("scope violations:", len(report["scope_violations"]))
        for v in report["scope_violations"]:
            print("   !", v["id"], v["why"], "|", v["text"][:120])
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


def cmd_verify(a):
    d_text = load_text(a.draft, a.key)
    ev_text = "\n".join(evidence_text(p) for p in a.evidence)
    report = {}
    dn, en = numbers(d_text), set(numbers(ev_text))
    report["numbers_not_in_evidence"] = sorted(set(x for x in dn if x not in en))
    missing = []
    for p in PROTECTED:
        ce, cd = len(re.findall(p, ev_text, re.I)), len(re.findall(p, d_text, re.I))
        if ce and not cd:
            missing.append(p)
    report["boundary_markers_in_evidence_absent_from_draft"] = missing
    report["defensive_candidates"] = scan_units(units(d_text))
    report["counts"] = _counts(d_text)
    if a.json:
        print(json.dumps(report, ensure_ascii=False, indent=1))
        return
    print("numbers in draft but not in evidence:", report["numbers_not_in_evidence"] or "none",
          "(check each: derived values must be computable from the record)")
    print("boundary markers present in evidence but absent from draft:", missing or "none",
          "(only a prompt: confirm each relevant design boundary / negative result / limitation is stated)")
    print("defensive candidates in draft: %d" % len(report["defensive_candidates"]))
    for h in report["defensive_candidates"]:
        print("   ? %s [%s] '%s' %s" % (h["id"], h["category"], h["match"], h["sentence"][:160]))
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
    s.add_argument("--names-only", action="store_true", help="list files and hashes without previews")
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
    s.add_argument("--evidence", nargs="+", required=True, help="research record / outline / requirement files")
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
