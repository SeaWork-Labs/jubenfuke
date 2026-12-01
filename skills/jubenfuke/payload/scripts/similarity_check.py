#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
雷同检测（R5 红线，必须跑）。

在「源材料」与「复刻产出」之间查找连续相同的字符片段，
按长度与覆盖率判定：通过 / 警告 / 红线。
比对前默认剔除格式标记（场号、时间码、转场、动作符、钩子标注）并忽略所有空白，
避免靠换行与格式差异逃避检测。

判定规则（见 references/fidelity-rubric.md）：
  - 任意片段 >= --redline（默认 20）字       → 红线
  - 整段雷同率 > 15%                        → 红线
  - 命中片段数 >= 3 处                       → 红线
  - 命中 1-2 处且长度 < 红线阈值              → 警告（人工判是否通用表达）
  - 无命中                                   → 通过

还原稿豁免：
  B 成片扒剧 / D 格式复刻属于 F1 档位，产出必然与源一致，跑本检测必然触发红线，
  属于逻辑死锁。这两个模式须加 --exempt，脚本只输出统计不做判定，
  R5 改做「完整性核对」：源材料每个信息单元是否都在产出中，缺一处即不合格。

退出码：0 通过或豁免 / 1 警告 / 2 红线（便于脚本化拦截）

用法：
  python similarity_check.py <源文件> <新剧本> [--min 12] [--redline 20] [--json out.json]
  python similarity_check.py source.md output.md --min 12
  python similarity_check.py source.md restore.md --exempt    # B/D 模式
"""

import argparse
import json
import re
import sys

MARKER_PATTERNS = [
    re.compile(r"第\s*\d+\s*[场镜集][^\n]*"),
    re.compile(r"场\s*\d+\s*[^\n]*"),
    re.compile(r"镜头\s*\d+[-－]\d+"),
    re.compile(r"\d{1,2}:\d{2}(:\d{2})?"),
    re.compile(r"—+\s*转场[：:][^—]*—+"),
    re.compile(r"【[^】]*】"),
    re.compile(r"[△▲\*•]"),
]

COMMON_PHRASES = [
    "我不知道你在说什么", "你听我解释", "这不可能", "怎么回事",
]


def read_text(path, encoding="utf-8"):
    with open(path, "r", encoding=encoding, errors="replace") as f:
        return f.read()


def clean(text, ignore_markers=True):
    if ignore_markers:
        for p in MARKER_PATTERNS:
            text = p.sub("", text)
    return re.sub(r"\s+", "", text)


def find_common(source, target, min_len):
    """返回 [(起始位置, 长度, 片段)]，片段为极大匹配（不重叠）。"""
    n = min_len
    if len(source) < n or len(target) < n:
        return []
    index = set()
    for i in range(len(source) - n + 1):
        index.add(source[i:i + n])

    matches = []
    i = 0
    last = len(target) - n + 1
    while i < last:
        if target[i:i + n] in index:
            L = n
            while i + L + 1 <= len(target) and source.find(target[i:i + L + 1]) != -1:
                L += 1
            matches.append((i, L, target[i:i + L]))
            i += L
        else:
            i += 1
    return matches


def is_common_phrase(seg):
    return any(p in seg for p in COMMON_PHRASES)


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

    ap = argparse.ArgumentParser(description="复刻雷同检测")
    ap.add_argument("source")
    ap.add_argument("target")
    ap.add_argument("--min", dest="min_len", type=int, default=12,
                    help="触发警告的连续相同字数，默认 12")
    ap.add_argument("--redline", type=int, default=20,
                    help="触发红线的连续相同字数，默认 20")
    ap.add_argument("--ratio", type=float, default=15.0,
                    help="触发红线的整段雷同率百分比，默认 15")
    ap.add_argument("--json", dest="json_out", default=None)
    ap.add_argument("--no-ignore-markers", action="store_true",
                    help="不剔除格式标记（更严格，但格式差异会造成误报）")
    ap.add_argument("--exempt", action="store_true",
                    help="还原稿豁免：B/D 模式（F1 档位）产出必然与源一致，"
                         "仅输出统计不做红线判定，R5 改做完整性核对")
    ap.add_argument("--encoding", default="utf-8")
    args = ap.parse_args()

    src_raw = read_text(args.source, args.encoding)
    tgt_raw = read_text(args.target, args.encoding)
    src = clean(src_raw, not args.no_ignore_markers)
    tgt = clean(tgt_raw, not args.no_ignore_markers)

    matches = find_common(src, tgt, args.min_len)
    covered = sum(m[1] for m in matches)
    ratio = round(covered / len(tgt) * 100, 2) if tgt else 0.0
    max_len = max((m[1] for m in matches), default=0)

    print("雷同检测报告")
    print(f"  源文件：{args.source}（{len(src)} 字，已清洗）")
    print(f"  目标：  {args.target}（{len(tgt)} 字，已清洗）")
    print(f"  阈值：  警告 >= {args.min_len} 字 / 红线 >= {args.redline} 字 / 雷同率红线 > {args.ratio}%")
    print(f"\n命中片段：{len(matches)} 处")
    print(f"最长连续相同：{max_len} 字")
    print(f"整段雷同率：{ratio}%")

    if matches:
        print("\n片段清单（按长度降序，最多 15 条）：")
        ordered = sorted(matches, key=lambda x: -x[1])[:15]
        for pos, L, seg in ordered:
            flag = " [疑似通用表达]" if is_common_phrase(seg) else ""
            show = seg if len(seg) <= 60 else seg[:60] + "…"
            print(f"  [{L}字 @ {pos}] {show}{flag}")

    redline = False
    reasons = []
    if max_len >= args.redline:
        redline = True
        reasons.append(f"存在 >= {args.redline} 字的连续相同片段（最长 {max_len} 字）")
    if ratio > args.ratio:
        redline = True
        reasons.append(f"整段雷同率 {ratio}% 超过 {args.ratio}%")
    if len(matches) >= 3:
        redline = True
        reasons.append(f"命中片段 {len(matches)} 处（>=3 处）")

    print()
    if args.exempt:
        print("判定：还原稿豁免（--exempt）")
        print("  B/D 模式（F1 档位）产出必然与源一致，雷同属预期结果，不构成违规。")
        print("  R5 改做完整性核对：逐条比对源材料每个信息单元是否都在产出中，缺一处即不合格。")
        print("  上方统计仅为信息记录，不参与质量判定。")
        code = 0
    elif redline:
        print("判定：红线 —— 必须重写，不得进入 R6")
        for r in reasons:
            print(f"  - {r}")
        code = 2
    elif matches:
        print("判定：警告 —— 需人工确认为通用表达，否则重写")
        print("  提示：通用口语（如『我不知道』）可放行，实质性表达须重写")
        code = 1
    else:
        print("判定：通过 —— 未发现超过阈值的连续相同片段")
        code = 0

    if args.json_out:
        payload = {
            "source": args.source,
            "target": args.target,
            "min_len": args.min_len,
            "redline_len": args.redline,
            "ratio_threshold": args.ratio,
            "match_count": len(matches),
            "max_match_len": max_len,
            "coverage_ratio": ratio,
            "verdict": ("exempt" if args.exempt
                        else "redline" if redline
                        else "warning" if matches else "pass"),
            "reasons": reasons,
            "matches": [{"pos": p, "len": L, "text": s} for p, L, s in matches],
        }
        with open(args.json_out, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)
        print(f"\nJSON 已写入：{args.json_out}")

    sys.exit(code)


if __name__ == "__main__":
    main()
