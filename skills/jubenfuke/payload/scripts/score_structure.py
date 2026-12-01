#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
结构吻合度评分（R5 第 1 项，半自动）。

R5 三项里，文风指纹和雷同检测都有脚本兜底，唯独结构吻合度此前纯手工打分，
同一份稿子不同时候跑会得出不同分数。本脚本把其中**可客观计算的部分**自动化，
**语义判断部分**输出比对材料交 AI 判定（标准见 references/fidelity-rubric.md）。

评分构成（满分 100）：
  自动项 25 分
    - 场次数一致            15
    - 人物数量匹配          10
  待判项 75 分（脚本给材料，AI 打分）
    - 开场钩子类型匹配      15
    - 反转位对应            20
    - 结尾钩子类型匹配      10
    - 钩子位落地            15   （各场是否都有钩子，语义判定）
    - 篇幅与节奏分布        15

用法：
  python score_structure.py <蓝图md> <产出剧本md> [--json out.json] [--encoding utf-8]
  python score_structure.py 01-blueprint.md 03-script.md

产出文件名按模式而定：A/C → 03-script.md，B → 03-restore.md，D → 03-formatted.md。
B/D 模式属 F1 还原档，本脚本不适用，改做完整性核对。
"""

import argparse
import json
import re
import sys

from extract_stats import split_scenes, read_text, count_chars, analyze as analyze_stats

HOOK_RE = re.compile(r"【本场钩子[：:]\s*([^】]*)】")
CHAR_LINE_RE = re.compile(r"^\s*人物[：:]\s*(.+)$")

# Markdown 散文格式的蓝图字段抓取正则
MD_TOTAL_SCENES = [
    re.compile(r"\*?\*?总场数\*?\*?\s*[：:]\s*(\d+)\s*场?"),
    re.compile(r"扩展结构\s*[（(]\s*(\d+)\s*场\s*[)）]"),
    re.compile(r"\*?\*?(\d+)\s*场\*?\*?\s*[（(]?扩展"),
    re.compile(r"结构走法[^\n]*?(\d+)\s*场"),
]
MD_HOOK_OPENING = re.compile(r"钩子位[^\n]*?[：:]\s*([^\n]+)")
MD_ENDING_HOOK = re.compile(r"结尾类型[^\n]*?[：:]\s*([^\n]+)")
MD_REVERSAL = re.compile(r"反转位[^\n]*?[：:—]\s*([^\n]+)")
MD_PACING = re.compile(r"曲线形态\s*\*?\*?([^*\n]+)\*?\*?")
# 功能位表格行：| **被守护者** | ... |  或  | 被守护者 | ...
MD_ROLE = re.compile(r"\|\s*\*{0,2}([^|*]+?)\*{0,2}\s*\|")


def parse_blueprint(text):
    """从蓝图 md 中抠出评分所需字段。支持 YAML 模板格式 与 Markdown 散文格式。
    不做完整解析，容错优先，抓到什么算什么，抓不到返回 None。"""

    def grab(pat, cast=str, default=None):
        m = re.search(pat, text)
        if not m:
            return default
        v = m.group(1).strip()
        if not v or v in ("-", "—", "null", "None"):
            return default
        try:
            return cast(v)
        except Exception:
            return default

    # YAML 模板格式优先
    total_scenes = grab(r"total_scenes:\s*(\d+)", int)
    if total_scenes is None:
        for pat in MD_TOTAL_SCENES:
            total_scenes = grab(pat, int)
            if total_scenes is not None:
                break

    hook_opening = grab(r"hook_opening:\s*(.+)")
    if hook_opening is None:
        hook_opening = grab(MD_HOOK_OPENING)

    ending_hook = grab(r"ending_hook:\s*(.+)")
    if ending_hook is None:
        ending_hook = grab(MD_ENDING_HOOK)

    pacing_template = grab(r"pacing_template:\s*([^\n]+)")
    if pacing_template is None:
        pacing_template = grab(MD_PACING)

    # 反转位
    reversals = [
        (int(a), b.strip())
        for a, b in re.findall(r"\{\s*scene:\s*(\d+)\s*,\s*type:\s*([^}]+)\}", text)
    ]
    if not reversals:
        # 从"反转位"行抓"场 N"，限制只从该行抓，不污染
        md_rev = grab(MD_REVERSAL)
        if md_rev:
            for m in re.finditer(r"场\s*(\d+)", md_rev):
                # 抓该场后的描述（到下一个"场"或行末）
                start = m.end()
                rest = md_rev[start:]
                nxt = re.search(r"场\s*\d+", rest)
                desc = rest[:nxt.start()] if nxt else rest
                desc = desc.strip(" —:：-，，「」『』")
                reversals.append((int(m.group(1)), desc if desc else "见蓝图原文"))

    # 角色功能位：YAML 列表优先，再退到 Markdown 表格
    roles = [s.strip() for s in re.findall(r"\{\s*slot:\s*([^,}]+)\s*,", text)]
    if not roles:
        # 只从「人物功能位表」抓——判定：表头同时含"功能"和"弧光"
        # 避免误抓场次功能表（其"功能"列是长描述，非功能位名）
        lines = text.splitlines()
        func_col_idx = -1
        for ln in lines:
            if not ln.strip().startswith("|"):
                if func_col_idx >= 0:
                    # 表格结束
                    func_col_idx = -1
                continue
            if "---" in ln:
                continue
            cells = [c.strip() for c in ln.strip().strip("|").split("|")]
            if func_col_idx < 0:
                # 找表头：同时含"功能"和"弧光"才是人物功能位表
                has_func = any("功能" in c for c in cells)
                has_arc = any("弧光" in c for c in cells)
                if has_func and has_arc:
                    for i, c in enumerate(cells):
                        if "功能" in c:
                            func_col_idx = i
                            break
            elif func_col_idx < len(cells):
                val = cells[func_col_idx].strip("* ")
                # 功能位名是短词（≤10 字），过滤长描述行
                if val and len(val) <= 10 and not val.startswith("---"):
                    roles.append(val)

    return {
        "total_scenes": total_scenes,
        "hook_opening": hook_opening,
        "ending_hook": ending_hook,
        "pacing_template": pacing_template,
        "reversals": reversals,
        "roles": roles,
    }


def parse_output(path, encoding="utf-8"):
    raw = read_text(path, encoding)
    lines = raw.splitlines()
    scenes = split_scenes(lines)

    chars_per_scene = []
    hooks_per_scene = []
    for num, s, e in scenes:
        seg = "\n".join(lines[s:e])
        chars_per_scene.append(count_chars(seg))
        hooks_per_scene.append(HOOK_RE.findall(seg))

    # 人物：优先认"人物："声明行；没有则退到 extract_stats 抓说话人
    people = set()
    for l in lines:
        m = CHAR_LINE_RE.match(l)
        if m:
            for c in re.split(r"[、,，/]", m.group(1)):
                c = c.strip()
                if c:
                    people.add(c)
    if not people:
        # 从台词说话人提取（支持"人名：台词"与"人名独行+下行台词"两种格式）
        stats = analyze_stats(path, encoding)
        for sp in stats.get("speakers", []):
            people.add(sp["name"])

    return {
        "scene_count": len(scenes),
        "chars_per_scene": chars_per_scene,
        "hooks_per_scene": hooks_per_scene,
        "characters": sorted(people),
        "total_chars": count_chars(raw),
    }


def score(bp, out):
    auto = []
    pending = []

    # --- 自动项 1：场次数一致（15）---
    want = bp.get("total_scenes")
    got = out["scene_count"]
    if want is None:
        auto.append(("场次数一致", 15, 0, "蓝图未填 total_scenes，无法自动评分"))
    else:
        d = abs(got - want)
        s = 15 if d <= 1 else (8 if d <= 2 else 0)
        auto.append(("场次数一致", 15, s, f"蓝图 {want} 场 / 产出 {got} 场，偏差 {d}"))

    # --- 自动项 2：人物数量匹配（10）---
    roles = bp.get("roles") or []
    people = out["characters"]
    if not roles:
        auto.append(("人物数量匹配", 10, 0, "蓝图未填 roles，无法自动评分"))
    else:
        # 按 rubric「每个功能位有人承担得满分，缺一个扣 5」：
        # 脚本无法判断谁承担哪个功能位，用「人数是否够覆盖功能位」做近似
        missing = len(roles) - len(people)
        s = 10 if missing <= 0 else max(0, 10 - 5 * missing)
        auto.append(("人物功能位齐备", 10, s,
                     f"蓝图 {len(roles)} 个功能位 / 产出 {len(people)} 人"
                     + (f"，缺 {missing} 个" if missing > 0 else "，均有承担")))

    # --- 待判项 1：开场钩子类型（15）---
    first_hook = out["hooks_per_scene"][0] if out["hooks_per_scene"] else []
    pending.append(("开场钩子类型匹配", 15, {
        "蓝图": bp.get("hook_opening") or "（未填）",
        "产出第1场钩子": first_hook[0] if first_hook else "（剧本无【本场钩子】标注，需读第1场内容判定）",
    }))

    # --- 待判项 2：反转位对应（20）---
    hooks_flat = []
    for i, hs in enumerate(out["hooks_per_scene"], 1):
        if hs:
            hooks_flat.append(f"{i}:{hs[0]}")
    pending.append(("反转位对应", 20, {
        "蓝图反转位": [f"第{sc}场 {t}" for sc, t in bp.get("reversals", [])] or "（未填）",
        "产出各场钩子": hooks_flat or "（剧本无【本场钩子】标注，需逐场读剧本判定反转位是否落地）",
        "判分口径": "每个反转位吻合得 5 分，缺失一个扣 10 分",
    }))

    # --- 待判项 3：结尾钩子类型（10）---
    last_hook = out["hooks_per_scene"][-1] if out["hooks_per_scene"] else []
    pending.append(("结尾钩子类型匹配", 10, {
        "蓝图": bp.get("ending_hook") or "（未填）",
        "产出末场钩子": last_hook[0] if last_hook else "（剧本无【本场钩子】标注，需读末场内容判定）",
    }))

    # --- 待判项 4：钩子位落地（15，从自动项降级为待判）---
    # 剧本格式不该强制带【本场钩子】标注，改由 AI 读剧本逐场判定
    pending.append(("钩子位落地", 15, {
        "产出场次数": out["scene_count"],
        "产出各场字数": out["chars_per_scene"],
        "判分口径": "逐场判定是否有钩子（开场冲突/笑点/反转/悬念），覆盖≥80%得满分",
    }))

    # --- 待判项 5：篇幅与节奏分布（15）---
    pending.append(("篇幅与节奏分布", 15, {
        "蓝图节奏公式": bp.get("pacing_template") or "（未填）",
        "产出各场字数": out["chars_per_scene"],
        "产出总字数": out["total_chars"],
        "判分口径": "各幕占比偏差 ≤5% 满分，≤10% 得 8，否则 0",
    }))

    return auto, pending


def report(auto, pending, bp_file, out_file):
    auto_got = sum(x[2] for x in auto)
    auto_max = sum(x[1] for x in auto)
    pend_max = sum(x[1] for x in pending)

    print("结构吻合度评分（半自动）")
    print(f"  蓝图：{bp_file}")
    print(f"  产出：{out_file}\n")

    print("自动项（脚本计算）")
    for name, mx, got, note in auto:
        print(f"  [{got:>2}/{mx}] {name}")
        print(f"         {note}")
    print(f"\n  自动得分：{auto_got} / {auto_max}")

    print(f"\n待判项（{pend_max} 分，需 AI 按 fidelity-rubric.md 判定）")
    for i, (name, mx, mat) in enumerate(pending, 1):
        print(f"\n  {i}. {name}（{mx} 分）")
        for k, v in mat.items():
            print(f"     {k}：{v}")

    print(f"\n总分上限：{auto_got} + {pend_max} = {auto_got + pend_max} / 100")
    print("实际总分 = 自动得分 + 上述待判项得分，填入 05-replica-report.md")

    uninformed = [n for n, mx, g, note in auto if "未填" in note or "无法" in note]
    if uninformed:
        print(f"\n提示：蓝图缺字段导致 {len(uninformed)} 项无法自动评分：{uninformed}")
        print("      补齐蓝图后可重跑以获得完整自动评分。")


def merge_locked(bp, locked_text):
    """从 02-blueprint-locked.md 抓 R3 调整项，覆盖 01 的对应字段。
    02 通常只记 R3 决策（场次数调整、扩展结构），不复述 01 的所有字段。"""
    # 场次数：02 的扩展结构优先
    for pat in MD_TOTAL_SCENES:
        m = re.search(pat, locked_text)
        if m:
            try:
                bp["total_scenes"] = int(m.group(1))
                break
            except Exception:
                pass
    # 反转位：02 若有"反转位"行也覆盖
    md_rev = re.search(MD_REVERSAL, locked_text)
    if md_rev:
        rev = []
        for m in re.finditer(r"场\s*(\d+)", md_rev.group(1)):
            start = m.end()
            rest = md_rev.group(1)[start:]
            nxt = re.search(r"场\s*\d+", rest)
            desc = rest[:nxt.start()] if nxt else rest
            desc = desc.strip(" —:：-，，「」『』")
            rev.append((int(m.group(1)), desc if desc else "见02蓝图"))
        if rev:
            bp["reversals"] = rev
    return bp


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

    ap = argparse.ArgumentParser(description="结构吻合度半自动评分")
    ap.add_argument("blueprint")
    ap.add_argument("output")
    ap.add_argument("--json", dest="json_out", default=None)
    ap.add_argument("--encoding", default="utf-8")
    args = ap.parse_args()

    bp = parse_blueprint(read_text(args.blueprint, args.encoding))
    # 自动检测同目录 02-blueprint-locked.md，合并 R3 调整项
    import os
    bp_dir = os.path.dirname(os.path.abspath(args.blueprint))
    locked_path = os.path.join(bp_dir, "02-blueprint-locked.md")
    if os.path.exists(locked_path) and os.path.abspath(locked_path) != os.path.abspath(args.blueprint):
        bp = merge_locked(bp, read_text(locked_path, args.encoding))
        print(f"（已合并 02-blueprint-locked.md 的 R3 调整项）\n")
    out = parse_output(args.output, args.encoding)
    auto, pending = score(bp, out)
    report(auto, pending, args.blueprint, args.output)

    if args.json_out:
        payload = {
            "blueprint": args.blueprint,
            "output": args.output,
            "auto": [{"name": n, "max": m, "got": g, "note": note} for n, m, g, note in auto],
            "pending": [{"name": n, "max": m, "material": mat} for n, m, mat in pending],
            "auto_score": sum(x[2] for x in auto),
            "auto_max": sum(x[1] for x in auto),
            "pending_max": sum(x[1] for x in pending),
        }
        with open(args.json_out, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)
        print(f"\nJSON 已写入：{args.json_out}")


if __name__ == "__main__":
    main()
