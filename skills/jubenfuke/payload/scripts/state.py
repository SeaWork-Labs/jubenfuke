#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
复刻项目状态机助手（轻量 state.json 驱动）。

七阶段：R0 定档 → R1 取材解析 → R2 提取蓝图 → R3 蓝图校准
       → R4 重建生成 → R5 复刻度自检 → R6 交付
每阶段结束需人工确认后推进。

用法：
  python state.py init  <项目目录> [--name 项目名]
  python state.py set   <项目目录> --mode A --carrier short --fidelity F3
  python state.py set   <项目目录> --source-type video --platform 抖音
  python state.py status <项目目录>
  python state.py next  <项目目录>
  python state.py done  <项目目录> [--state 3]
"""

import argparse
import json
import os
import sys

STATES = [
    ("R0", "定档（模式 / 载体 / 保真度 / 素材 / 平台 / 新题材）"),
    ("R1", "取材解析（清洗切片 + 结构统计 + 版权自检）"),
    ("R2", "提取蓝图（骨架 / 节奏 / 人物 / 文风 四层）"),
    ("R3", "蓝图校准（锁定项 / 可调项 / 弃用项）"),
    ("R4", "重建生成（按锁定蓝图产出剧本）"),
    ("R5", "复刻度自检（结构 / 文风 / 雷同红线）"),
    ("R6", "交付（剧本 + 蓝图 + 对照表 + 报告）"),
]

MODES = ["A", "B", "C", "D"]
CARRIERS = ["short", "long", "voice", "general"]
FIDELITY = ["F1", "F2", "F3", "F4"]
SOURCE_TYPES = ["text", "video", "subtitle", "audio", "oral"]

DEFAULT_FIDELITY = {"A": "F3", "B": "F1", "C": "F4", "D": "F1"}

CARRIER_LABEL = {
    "short": "短剧", "long": "长剧",
    "voice": "口播推文", "general": "通用",
}


def _state_path(project_dir):
    return os.path.join(project_dir, "state.json")


def _default_state(name):
    return {
        "project": name,
        "created_at": "",
        "updated_at": "",
        "current_state": 0,
        "completed_states": [],
        "mode": "A",
        "carrier": "short",
        "fidelity": "F3",
        "source_type": "",
        "platform": "",
        "theme": "",
        "blueprint_reused": "",
    }


def init(project_dir, name=None):
    os.makedirs(project_dir, exist_ok=True)
    for sub in ("blueprints", "drafts", "output"):
        os.makedirs(os.path.join(project_dir, sub), exist_ok=True)
    name = name or os.path.basename(os.path.normpath(project_dir))
    state = _default_state(name)
    with open(_state_path(project_dir), "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)
    print(f"已初始化项目：{project_dir}")
    print(f"   默认设定：模式 A 结构复刻 / 载体 短剧 / 保真度 F3")
    print(f"   状态文件：state.json（当前 R0：{STATES[0][1]}）")


def load(project_dir):
    p = _state_path(project_dir)
    if not os.path.exists(p):
        print(f"未找到 state.json，请先运行 init：{p}", file=sys.stderr)
        sys.exit(1)
    with open(p, "r", encoding="utf-8") as f:
        return json.load(f)


def save(project_dir, state):
    with open(_state_path(project_dir), "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)


def status(project_dir):
    state = load(project_dir)
    cur = state.get("current_state", 0)
    mode = state.get("mode", "A")
    print(f"项目：{state.get('project', '?')}")
    print(f"模式：{mode}  |  载体：{CARRIER_LABEL.get(state.get('carrier'), '?')}"
          f"  |  保真度：{state.get('fidelity')}")
    print(f"素材：{state.get('source_type') or '未设置'}  |  "
          f"平台：{state.get('platform') or '未设置'}  |  "
          f"题材：{state.get('theme') or '未设置'}\n")
    print("阶段进度：")
    for i, (sid, label) in enumerate(STATES):
        if i in state.get("completed_states", []):
            mark = "[x]"
        elif i == cur:
            mark = "[>]"
        else:
            mark = "[ ]"
        print(f"  {mark} {sid}  {label}")
    print(f"\n当前所处：{STATES[cur][0]} — {STATES[cur][1]}")


def set_field(project_dir, **kwargs):
    state = load(project_dir)
    validators = {
        "mode": MODES,
        "carrier": CARRIERS,
        "fidelity": FIDELITY,
        "source_type": SOURCE_TYPES,
    }
    for k, v in kwargs.items():
        if v is None:
            continue
        allowed = validators.get(k)
        if allowed and v not in allowed:
            print(f"无效值 {k}={v}，可选：{allowed}", file=sys.stderr)
            sys.exit(1)
        state[k] = v
        print(f"  - 已设置 {k} = {v}")
    # 仅当本次显式切换模式时才联动保真度，避免分次设置时静默覆盖用户手动选定的档位
    if kwargs.get("mode") and not kwargs.get("fidelity"):
        state["fidelity"] = DEFAULT_FIDELITY.get(kwargs["mode"], "F3")
        print(f"  - 保真度随模式自动设为 {state['fidelity']}")
    save(project_dir, state)


def next_state(project_dir):
    state = load(project_dir)
    cur = state.get("current_state", 0)
    if cur not in state.get("completed_states", []):
        state["completed_states"].append(cur)
    if cur + 1 < len(STATES):
        state["current_state"] = cur + 1
        print(f"已推进到 {STATES[cur + 1][0]}：{STATES[cur + 1][1]}")
    else:
        print("全部阶段完成，进入交付。")
    save(project_dir, state)


def mark_done(project_dir, state_idx):
    state = load(project_dir)
    if state_idx < 0 or state_idx >= len(STATES):
        print(f"阶段序号超出范围（0-{len(STATES) - 1}）", file=sys.stderr)
        sys.exit(1)
    if state_idx not in state.get("completed_states", []):
        state["completed_states"].append(state_idx)
    save(project_dir, state)
    print(f"已标记 {STATES[state_idx][0]} 完成。")


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

    ap = argparse.ArgumentParser(description="剧本复刻状态机助手")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_init = sub.add_parser("init")
    p_init.add_argument("project_dir")
    p_init.add_argument("--name", default=None)

    p_status = sub.add_parser("status")
    p_status.add_argument("project_dir")

    p_set = sub.add_parser("set")
    p_set.add_argument("project_dir")
    p_set.add_argument("--mode", default=None, choices=MODES)
    p_set.add_argument("--carrier", default=None, choices=CARRIERS)
    p_set.add_argument("--fidelity", default=None, choices=FIDELITY)
    p_set.add_argument("--source-type", default=None, choices=SOURCE_TYPES)
    p_set.add_argument("--platform", default=None)
    p_set.add_argument("--theme", default=None)

    p_next = sub.add_parser("next")
    p_next.add_argument("project_dir")

    p_done = sub.add_parser("done")
    p_done.add_argument("project_dir")
    p_done.add_argument("--state", type=int, default=None)

    args = ap.parse_args()

    if args.cmd == "init":
        init(args.project_dir, args.name)
    elif args.cmd == "status":
        status(args.project_dir)
    elif args.cmd == "set":
        set_field(args.project_dir, mode=args.mode, carrier=args.carrier,
                  fidelity=args.fidelity, source_type=args.source_type,
                  platform=args.platform, theme=args.theme)
    elif args.cmd == "next":
        next_state(args.project_dir)
    elif args.cmd == "done":
        mark_done(args.project_dir, args.state if args.state is not None else -1)


if __name__ == "__main__":
    main()
