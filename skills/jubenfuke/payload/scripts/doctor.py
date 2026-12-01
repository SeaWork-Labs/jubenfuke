#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
环境体检：检查目录结构完整性、脚本语法、Python 版本。

用法：
  python doctor.py
"""

import os
import py_compile
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL_DIR = os.path.dirname(HERE)

REQUIRED_FILES = [
    "SKILL.md",
    "README.md",
    "_meta.json",
]

REQUIRED_REFS = [
    "replication-modes.md",
    "blueprint-spec.md",
    "format-templates.md",
    "fidelity-rubric.md",
    "compliance-redline.md",
    "style-fingerprint.md",
]

REQUIRED_TEMPLATES = [
    "blueprint-template.md",
    "script-template.md",
    "comparison-template.md",
]

REQUIRED_SCRIPTS = [
    "state.py",
    "prepare_input.py",
    "fingerprint.py",
    "extract_stats.py",
    "similarity_check.py",
    "score_structure.py",
    "doctor.py",
]


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

    print("剧本复刻工坊 · 环境体检")
    print(f"Skill 目录：{SKILL_DIR}\n")

    ok = True

    v = sys.version_info
    ver_ok = v >= (3, 8)
    print(f"[{'OK' if ver_ok else 'NG'}] Python 版本 {v.major}.{v.minor}.{v.micro}"
          f"{'' if ver_ok else '（需要 3.8+）'}")
    ok = ok and ver_ok

    print("\n根目录文件")
    for f in REQUIRED_FILES:
        p = os.path.join(SKILL_DIR, f)
        exists = os.path.isfile(p)
        ok = ok and exists
        print(f"  [{'OK' if exists else 'NG'}] {f}")

    print("\n参考文档")
    for f in REQUIRED_REFS:
        p = os.path.join(SKILL_DIR, "references", f)
        exists = os.path.isfile(p)
        ok = ok and exists
        print(f"  [{'OK' if exists else 'NG'}] references/{f}")

    print("\n输出模板")
    for f in REQUIRED_TEMPLATES:
        p = os.path.join(SKILL_DIR, "references", "templates", f)
        exists = os.path.isfile(p)
        ok = ok and exists
        print(f"  [{'OK' if exists else 'NG'}] references/templates/{f}")

    print("\n脚本语法")
    tmp = tempfile.mkdtemp()
    for f in REQUIRED_SCRIPTS:
        p = os.path.join(HERE, f)
        if not os.path.isfile(p):
            print(f"  [NG] scripts/{f}（缺失）")
            ok = False
            continue
        try:
            py_compile.compile(p, cfile=os.path.join(tmp, f + "c"), doraise=True)
            print(f"  [OK] scripts/{f}")
        except Exception as e:
            print(f"  [NG] scripts/{f}：{e}")
            ok = False

    print()
    if ok:
        print("体检通过，全部组件就位。")
        print("\n快速自检命令：")
        print("  python scripts/state.py init ./demo --name 演示项目")
        print("  python scripts/prepare_input.py <源文件.docx> --out 00-source.md   # 非纯文本先转码")
        print("  python scripts/extract_stats.py <源文件>")
        print("  python scripts/fingerprint.py <源文件> --json src.json --name 源")
        print("  python scripts/similarity_check.py <源文件> <新剧本> --min 12")
        print("  python scripts/similarity_check.py <源文件> <还原稿> --exempt   # B/D 模式")
        print("  python scripts/score_structure.py <蓝图md> <产出剧本md>")
    else:
        print("体检发现问题，请按上方 NG 项修复。")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
