#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
文风指纹量化（R2 取源指纹 / R5 取新剧本指纹并比对）。

把文风拆成可测量的数值，避免"感觉像"式的主观判断。
零依赖、纯标准库、跨平台。中文采用二元切分（bigram）替代分词，
保证源文本与新文本用同一算法，偏差可比。

用法：
  python fingerprint.py <文件> [--json out.json] [--name 标签] [--encoding utf-8]
  python fingerprint.py source.md --json src.json --name 源
  python fingerprint.py output.md --json new.json --name 新
"""

import argparse
import json
import re
import sys
from collections import Counter

from extract_stats import collect_speakers, is_pure_cjk_name

SENT_SPLIT = re.compile(r"[。！？!?…；;]+")
LINE_SPLIT = re.compile(r"[\r\n]+")
DIALOGUE = re.compile(r"^\s*([^\s：:：【】]{1,10})\s*[：:]\s*(.+)$")
QUOTED = re.compile(r"[“\"'‘].+[”\"'’]")

# 剧本中的声明行/提示行，不是台词，不计入对话占比
EXCLUDE_SPEAKERS = {
    "人物", "场景", "地点", "时间", "转场", "场次", "镜头",
    "画面", "音效", "BGM", "口播", "旁白", "字幕",
}
CJK_RE = re.compile(r"[\u4e00-\u9fff]")
WORD_RE = re.compile(r"[A-Za-z]+")

STOP_CHARS = set(
    "的了是在你我他她它们这那就都也很个而与或把被让给对从到为以其于上下中里后前时着过得地"
)

MODAL_ENDINGS = "啊呀吧呢嘛哦啦咧咯喽呗呵"
FILLERS = ["那个", "就是", "然后", "其实", "说实话", "话说", "你看", "我跟你说",
           "怎么说", "反正", "不过", "而且", "所以"]
COLLOQ_WORDS = ["咋", "啥", "甭", "挺", "特", "贼", "忒", "咱", "啥", "咋", "呗", "嘛"]


def read_text(path, encoding="utf-8"):
    with open(path, "r", encoding=encoding, errors="replace") as f:
        return f.read()


def sentences(text):
    """按句末标点切句，返回非空句（去空白后的字符串与字数）。"""
    out = []
    for para in LINE_SPLIT.split(text):
        for piece in SENT_SPLIT.split(para):
            s = re.sub(r"\s+", "", piece)
            if s:
                out.append(s)
    return out


MARKER_PATTERNS = [
    re.compile(r"第\s*\d+\s*[场镜集][^\n]*"),
    re.compile(r"场\s*\d+\s*[^\n]*"),
    re.compile(r"镜头\s*\d+[-－]\d+"),
    re.compile(r"\d{1,2}:\d{2}(:\d{2})?"),
    re.compile(r"—+\s*转场[：:][^—]*—+"),
    re.compile(r"【[^】]*】"),
    re.compile(r"^\s*(人物|场景|地点|时间|画面|音效|BGM|口播)\s*[：:][^\n]*", re.M),
    re.compile(r"[△▲\*•]"),
]


def strip_markers(text):
    """剔除格式标记，只留正文。避免场号/转场/钩子标注污染文风指标。"""
    for p in MARKER_PATTERNS:
        text = p.sub("", text)
    return text


def normalize_punctuation(text):
    """标点归一化：ASCII `...` → 中文 `…`，避免密度统计口径不一。"""
    return text.replace("...", "…")


def bigrams(text):
    s = "".join(CJK_RE.findall(re.sub(r"\s+", "", text)))
    grams = []
    for i in range(len(s) - 1):
        g = s[i:i + 2]
        if g[0] in STOP_CHARS or g[1] in STOP_CHARS:
            continue
        grams.append(g)
    return grams


def colloquial_score(sents, raw_chars):
    """口语度 0-100：语气词/口语插入/儿化/口语词/短句/反问 加权。"""
    if not sents:
        return 0.0
    raw = 0
    for s in sents:
        if s and s[-1] in MODAL_ENDINGS:
            raw += 3
        if "儿" in s:
            raw += 2
        for f in FILLERS:
            if f in s:
                raw += 2
                break
        for w in COLLOQ_WORDS:
            if w in s:
                raw += 2
                break
        if len(s) <= 6:
            raw += 1
        if "吗" in s or "呢" in s or "?" in s or "？" in s:
            raw += 1
    return round(min(100.0, raw / len(sents) * 20), 1)


def dialogue_line_count(lines):
    """统计对话行，支持两种格式：
    1) 人名：台词（同行，标准格式）
    2) 人名独占一行 + 下一行台词（非标准格式，常见于业余稿件）
    人名行本身不计入对话行，台词行才计。"""
    if not lines:
        return 0
    scene_idxs = []  # 文本文件无场次标记，传空集合即可
    speakers = collect_speakers(lines, scene_idxs)
    dlg = 0
    i = 0
    while i < len(lines):
        l = lines[i]
        m = DIALOGUE.match(l)
        if (m and m.group(1) not in EXCLUDE_SPEAKERS) or QUOTED.search(l):
            dlg += 1
            i += 1
            continue
        s = l.strip()
        if s in speakers and i + 1 < len(lines):
            # 跳过空行找下一行
            j = i + 1
            while j < len(lines) and not lines[j].strip():
                j += 1
            if j < len(lines):
                nxt = lines[j]
                ns = nxt.strip()
                nxt_is_name = ns in speakers and is_pure_cjk_name(ns)
                if ns and not nxt_is_name:
                    dlg += 1
                    i = j + 1
                    continue
        i += 1
    return dlg


def density(text, ch, per=1000):
    n = len(re.sub(r"\s+", "", text))
    if n == 0:
        return 0.0
    return round(text.count(ch) / n * per, 2)


def analyze(path, name="", encoding="utf-8"):
    raw = read_text(path, encoding)
    body = normalize_punctuation(strip_markers(raw))
    sents = sentences(body)
    lines = [l for l in LINE_SPLIT.split(body) if l.strip()]
    lens = [len(s) for s in sents]

    avg = round(sum(lens) / len(lens), 2) if lens else 0.0
    var = round(sum((x - avg) ** 2 for x in lens) / len(lens), 2) if lens else 0.0
    short_ratio = round(sum(1 for x in lens if x <= 8) / len(lens), 3) if lens else 0.0

    dlg = dialogue_line_count(lines)
    dialogue_ratio = round(dlg / len(lines), 3) if lines else 0.0

    grams = bigrams(body)
    top = Counter(grams).most_common(30)
    ttr = round(len(set(grams)) / len(grams), 3) if grams else 0.0

    paras = [p for p in re.split(r"\n\s*\n", body) if p.strip()]
    para_avg = round(sum(len(re.sub(r"\s+", "", p)) for p in paras) / len(paras), 1) if paras else 0.0

    total_chars = len(re.sub(r"\s+", "", raw))
    body_chars = len(re.sub(r"\s+", "", body))

    return {
        "name": name or path,
        "file": path,
        "total_chars": total_chars,
        "body_chars": body_chars,
        "sentence_count": len(sents),
        "avg_sentence_len": avg,
        "sentence_len_var": var,
        "short_sentence_ratio": short_ratio,
        "dialogue_ratio": dialogue_ratio,
        "colloquial_score": colloquial_score(sents, total_chars),
        "exclamation_density": density(body, "！") + density(body, "!"),
        "ellipsis_density": density(body, "…"),
        "question_density": density(body, "？") + density(body, "?"),
        "dash_density": density(body, "—"),
        "type_token_ratio": ttr,
        "paragraph_avg_len": para_avg,
        "top_words": [{"word": w, "count": c} for w, c in top],
    }


def report(f):
    print(f"文风指纹：{f['name']}")
    print(f"  文件：{f['file']}   字数：{f['total_chars']}"
          f"   正文：{f.get('body_chars', f['total_chars'])}   句数：{f['sentence_count']}")
    print("  （指标基于剔除场号/转场/钩子标注后的正文计算）")
    print("\n客观指标")
    print(f"  平均句长        {f['avg_sentence_len']} 字")
    print(f"  句长方差        {f['sentence_len_var']}")
    print(f"  短句占比(<=8字) {f['short_sentence_ratio']}")
    print(f"  对话占比        {f['dialogue_ratio']}")
    print(f"  口语度          {f['colloquial_score']} / 100")
    print(f"  感叹号密度      {f['exclamation_density']} /千字")
    print(f"  省略号密度      {f['ellipsis_density']} /千字")
    print(f"  问号密度        {f['question_density']} /千字")
    print(f"  破折号密度      {f['dash_density']} /千字")
    print(f"  词汇丰富度(TTR) {f['type_token_ratio']}")
    print(f"  段落平均字数    {f['paragraph_avg_len']}")
    print("\n高频词 Top 15")
    for w in f["top_words"][:15]:
        print(f"  {w['word']}  x{w['count']}")
    print("\n主观指标（需 AI 补充）")
    print("  视角人称 / 叙述时态 / 高频句式 / 称谓习惯 / 禁忌词 —— 见 style-fingerprint.md")


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

    ap = argparse.ArgumentParser(description="文风指纹量化")
    ap.add_argument("file")
    ap.add_argument("--json", dest="json_out", default=None)
    ap.add_argument("--name", default="")
    ap.add_argument("--encoding", default="utf-8")
    args = ap.parse_args()

    f = analyze(args.file, args.name, args.encoding)
    report(f)

    if args.json_out:
        with open(args.json_out, "w", encoding="utf-8") as f2:
            json.dump(f, f2, ensure_ascii=False, indent=2)
        print(f"\nJSON 已写入：{args.json_out}")


if __name__ == "__main__":
    main()
