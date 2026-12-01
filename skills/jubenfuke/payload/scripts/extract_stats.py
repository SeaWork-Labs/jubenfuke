#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
结构统计（R1 客观基线）。

从源材料提取客观数据：场次/镜头切分、台词密度、角色出场频次、
时间码覆盖、篇幅分布。为 R2 提取骨架层与节奏层提供依据。

用法：
  python extract_stats.py <文件> [--json out.json] [--encoding utf-8]
"""

import argparse
import json
import re
import sys
from collections import Counter, OrderedDict

CN_DIGITS = {"零": 0, "一": 1, "二": 2, "三": 3, "四": 4, "五": 5,
             "六": 6, "七": 7, "八": 8, "九": 9, "十": 10, "百": 100}


def cn2int(s):
    """中文数字转阿拉伯数字，支持一到几百。无法解析返回 None。"""
    if not s:
        return None
    s = str(s).strip()
    if s.isdigit():
        return int(s)
    total, num = 0, 0
    for ch in s:
        if ch not in CN_DIGITS:
            return None
        v = CN_DIGITS[ch]
        if v == 100:
            total += max(num, 1) * 100
            num = 0
        elif v == 10:
            total += max(num, 1) * 10
            num = 0
        else:
            num = v
    return total + num


def norm_scene_no(raw):
    """场号归一化：中文章号转阿拉伯数字，无法解析返回空串。"""
    if raw is None:
        return ""
    s = str(raw).strip()
    if not s:
        return ""
    if s.isdigit():
        return s
    n = cn2int(s)
    return str(n) if n is not None else ""


# 场次/镜头起始行识别。按特异性从高到低排列，取首个匹配。
SCENE_PATTERNS = [
    # 镜头 3-1
    re.compile(r"^\s*镜头\s*(\d+)\s*[-－]?\s*(\d+)?"),
    # 第1场 / 1场（阿拉伯数字）
    re.compile(r"^\s*第?\s*(\d+)\s*[场镜幕]\s*[景次]?"),
    re.compile(r"^\s*场\s*(\d+)"),
    re.compile(r"^\s*场[景次]\s*(\d+)"),
    # 第一场 / 第十场（中文数字）
    re.compile(r"^\s*第\s*([一二三四五六七八九十百]+)\s*[场镜幕]"),
    # 【第一场】/【场1】
    re.compile(r"^\s*【\s*第?\s*([一二三四五六七八九十百\d]+)\s*[场镜幕][^】]*】"),
    # 场景一 / 场次一（中文数字，无"第"）
    re.compile(r"^\s*场[景次]\s*([一二三四五六七八九十]+)"),
    # 1. 内景 / 1、内景（同行需含"景"或 INT/EXT，避免误伤台词编号）
    re.compile(r"^\s*(\d+)\s*[.、]\s*(?=[^ \t]*(?:景|INT\.?|EXT\.?))"),
    # Scene 1
    re.compile(r"^\s*Scene\s*(\d+)", re.IGNORECASE),
    # 1 INT. 餐厅 - 日 / INT. 餐厅 - 日（好莱坞格式，场号可缺省）
    re.compile(r"^\s*(?:第?\s*([一二三四五六七八九十百\d]+)\s*[场镜]?\s*)?\s*(?:INT\.?|EXT\.?)",
               re.IGNORECASE),
]

# 样本过小阈值：低于此值统计指标不可靠
MIN_CHARS = 500
MIN_SCENES = 3

# Markdown 标题前缀（## 场景 1 / ### 第一场 等），匹配场次前先剥掉
MD_HEADING = re.compile(r"^\s*#{1,6}\s*")

TIMECODE = re.compile(r"(\d{1,2}):([0-5]\d)(?::([0-5]\d))?")

# 行首时间码（ASR 转写稿常见）：[00:00:01] / 00:00:01 / (00:01) / 00:01.500 -->
# 不剥掉会把 "[00" 误判成说话人（时间码里的冒号被当成「人名：台词」的分隔符）
TS_LINE = re.compile(
    r"^\s*[\[\(（【]?\s*\d{1,3}:[0-5]\d(?:[:：][0-5]\d)?(?:[.,]\d{1,3})?"
    r"\s*[\]\)）】]?\s*[-–—>]?\s*"
)

DIALOGUE = re.compile(r"^\s*([^\s：:：【】]{1,10})\s*[：:]\s*(.+)$")
ACTION_MARK = re.compile(r"^\s*[△▲\*\-•]\s*(.*)$")
HOOK_MARK = re.compile(r"【[^】]*钩子[^】]*】")

# 剧本中的声明行/提示行，不是台词，不参与说话人统计
EXCLUDE_SPEAKERS = {
    "人物", "场景", "地点", "时间", "转场", "场次", "镜头",
    "画面", "音效", "BGM", "口播", "旁白", "字幕",
}


def is_pure_cjk_name(s):
    """判断是否为纯中文短词（2-4 字，无标点无空格），用于识别人名独占行。"""
    s = s.strip()
    if not s or not (2 <= len(s) <= 4):
        return False
    return re.fullmatch(r"[\u4e00-\u9fff]+", s) is not None


def collect_speakers(lines, scene_idxs):
    """预扫描说话人：独占一行、纯中文 2-4 字、频次≥2、非场次标题、非声明行。
    用于支持「人名独占一行 + 下一行是台词」的非标准格式。"""
    sl = set(scene_idxs)
    cnt = Counter()
    for i, l in enumerate(lines):
        s = l.strip()
        if not is_pure_cjk_name(s):
            continue
        if s in EXCLUDE_SPEAKERS:
            continue
        if i in sl:
            continue
        cnt[s] += 1
    return {n for n, c in cnt.items() if c >= 2}


def read_text(path, encoding="utf-8"):
    with open(path, "r", encoding=encoding, errors="replace") as f:
        return f.read()


def count_chars(text):
    return len(re.sub(r"\s+", "", text))


def split_scenes(lines):
    """返回 [(场号, 起行, 止行)]。识别不到场号时自动编号。"""
    marks = []
    auto = 0
    for idx, line in enumerate(lines):
        # 剥掉 Markdown 标题符号再匹配：本 Skill 的产出是 md，
        # 剧本场次天然写成「## 场景 1」，带 # 前缀时原正则会全部失配
        probe = MD_HEADING.sub("", line)
        for pat in SCENE_PATTERNS:
            m = pat.match(probe)
            if m:
                num = None
                for g in m.groups():
                    if g is not None and str(g).strip():
                        num = g
                        break
                if num is None:
                    auto += 1
                    num = str(auto)
                else:
                    n = norm_scene_no(num)
                    if not n:
                        auto += 1
                        n = str(auto)
                    num = n
                marks.append((idx, num))
                break
    if not marks:
        return []
    scenes = []
    for i, (start, num) in enumerate(marks):
        end = marks[i + 1][0] if i + 1 < len(marks) else len(lines)
        scenes.append((num, start, end))
    return scenes


def analyze(path, encoding="utf-8"):
    raw = read_text(path, encoding)
    lines = raw.splitlines()
    non_empty = [l for l in lines if l.strip()]

    result = OrderedDict()
    result["file"] = path
    result["total_chars"] = count_chars(raw)
    result["total_lines"] = len(lines)
    result["non_empty_lines"] = len(non_empty)

    scenes = split_scenes(lines)
    result["scene_count"] = len(scenes)

    scene_idxs = [s[1] for s in scenes]
    sl = set(scene_idxs)
    speaker_candidates = collect_speakers(lines, scene_idxs)

    scene_rows = []
    speakers = Counter()
    dialogue_lines = 0
    action_lines = 0
    hook_lines = 0

    def stat_seg(seg, seg_start):
        """统计段内台词/动作/钩子。支持两种格式：
        1) 人名：台词（同行）  2) 人名独占一行 + 下一行台词（非标准格式）"""
        d = a = h = 0
        seg_sp = Counter()
        i = 0
        while i < len(seg):
            l = seg[i]
            if (seg_start + i) in sl:
                i += 1
                continue
            # 先剥掉行首时间码，否则 "[00:00:01] 台词" 会把 "[00" 当成说话人
            m = DIALOGUE.match(TS_LINE.sub("", l))
            if m and m.group(1) not in EXCLUDE_SPEAKERS:
                d += 1
                seg_sp[m.group(1)] += 1
                i += 1
                continue
            s = l.strip()
            if s in speaker_candidates and i + 1 < len(seg):
                j = i + 1
                while j < len(seg) and not seg[j].strip():
                    j += 1
                if j < len(seg):
                    nxt = seg[j]
                    ns = nxt.strip()
                    nxt_is_name = ns in speaker_candidates and is_pure_cjk_name(ns)
                    is_action = bool(ACTION_MARK.match(nxt))
                    is_scene = (seg_start + j) in sl
                    if ns and not nxt_is_name and not is_action and not is_scene:
                        d += 1
                        seg_sp[s] += 1
                        i = j + 1
                        continue
            if ACTION_MARK.match(l):
                a += 1
            if HOOK_MARK.search(l):
                h += 1
            i += 1
        return d, a, h, seg_sp

    for num, start, end in scenes:
        seg = lines[start:end]
        seg_text = "\n".join(seg)
        seg_chars = count_chars(seg_text)
        d, a, h, seg_sp = stat_seg(seg, start)
        scene_rows.append({
            "scene": num,
            "lines": len(seg),
            "chars": seg_chars,
            "dialogue": d,
            "action": a,
            "hooks": h,
        })
        dialogue_lines += d
        action_lines += a
        hook_lines += h
        speakers.update(seg_sp)

    if not scenes:
        d, a, h, seg_sp = stat_seg(non_empty, 0)
        dialogue_lines = d
        action_lines = a
        hook_lines = h
        speakers.update(seg_sp)

    result["dialogue_lines"] = dialogue_lines
    result["action_lines"] = action_lines
    result["hook_marks"] = hook_lines
    total_stated = dialogue_lines + action_lines
    result["dialogue_ratio"] = round(dialogue_lines / total_stated, 3) if total_stated else 0.0

    tcs = TIMECODE.findall(raw)
    result["timecode_count"] = len(tcs)

    result["speakers"] = [{"name": k, "lines": v} for k, v in speakers.most_common(30)]

    if scene_rows:
        result["scenes"] = scene_rows
        chars = [r["chars"] for r in scene_rows]
        result["scene_chars_avg"] = round(sum(chars) / len(chars), 1)
        result["scene_chars_max"] = max(chars)
        result["scene_chars_min"] = min(chars)
        result["dialogue_density"] = [r["dialogue"] for r in scene_rows]
        result["avg_dialogue_per_scene"] = round(
            sum(r["dialogue"] for r in scene_rows) / len(scene_rows), 1)
    else:
        result["scenes"] = []
        result["note"] = "未识别到场次标记，已按全文统计。建议先规范场次标题。"

    return result


def report(r):
    print(f"文件：{r['file']}")
    print(f"总字数：{r['total_chars']}  |  行数：{r['total_lines']}  |  非空行：{r['non_empty_lines']}")
    print(f"场次/镜头数：{r['scene_count']}  |  时间码：{r['timecode_count']}")
    print(f"台词行：{r['dialogue_lines']}  |  动作行：{r['action_lines']}  |  "
          f"台词占比：{r['dialogue_ratio']}")
    print(f"钩子标注：{r['hook_marks']}")

    if r["total_chars"] < MIN_CHARS or r["scene_count"] < MIN_SCENES:
        print(f"\n警告：样本过小（字数 {r['total_chars']} < {MIN_CHARS} "
              f"或 场次 {r['scene_count']} < {MIN_SCENES}）")
        print(f"      统计指标与文风指纹均不可靠，建议补到 ≥{MIN_CHARS} 字 / "
              f"≥{MIN_SCENES} 场后再提取蓝图。")

    if r.get("scenes"):
        print(f"\n场均字数：{r['scene_chars_avg']}（最大 {r['scene_chars_max']} / "
              f"最小 {r['scene_chars_min']}）")
        print(f"场均台词：{r['avg_dialogue_per_scene']} 句")
        print("\n场次明细：")
        print("  场号   字数   台词   动作   钩子")
        for s in r["scenes"]:
            print(f"  {str(s['scene']):<6}{s['chars']:<7}{s['dialogue']:<7}"
                  f"{s['action']:<7}{s['hooks']}")
        print(f"\n台词密度序列：{r['dialogue_density']}")

    if r.get("speakers"):
        print("\n说话人频次 Top：")
        for sp in r["speakers"][:10]:
            print(f"  {sp['name']}：{sp['lines']} 句")

    if r.get("note"):
        print(f"\n提示：{r['note']}")

    # 转写稿专项提示：有时间码说明是 ASR/字幕导出，无说话人则无法做人物层
    if r.get("timecode_count", 0) > 0 and not r.get("speakers"):
        print(f"\n[转写稿识别] 检测到 {r['timecode_count']} 个时间码，但无说话人标注。")
        print("  这是 ASR / 字幕导出稿的典型特征。本 Skill：")
        print("  - 时间码只计数，**不用于切场**（本 Skill 为纯文本处理器，不做字幕解析）")
        print("  - 无说话人 → 人物层（出场频次、关系网）无法自动提取")
        print("  若要做 B 成片扒剧：需人工补①场号/镜头号 ②说话人 ③音效与镜头信息")
        print("  （第③项转写稿里本就没有，只能靠听写时同步记录）")


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

    ap = argparse.ArgumentParser(description="源材料结构统计")
    ap.add_argument("file")
    ap.add_argument("--json", dest="json_out", default=None)
    ap.add_argument("--encoding", default="utf-8")
    args = ap.parse_args()

    r = analyze(args.file, args.encoding)
    report(r)

    if args.json_out:
        with open(args.json_out, "w", encoding="utf-8") as f:
            json.dump(r, f, ensure_ascii=False, indent=2)
        print(f"\nJSON 已写入：{args.json_out}")


if __name__ == "__main__":
    main()
