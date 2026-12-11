#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""章节流转状态机（三省六部·写作版）。

借鉴 GitHub 项目 cft0808/edict 的 kanban_update.py：状态转移写死在表里，
非法跳转直接拒绝并记日志，每次流转落账可复盘。对应
references/governance/edict-pipeline.md 第二节的状态机。

状态：Draft → Planned → Reviewed → Writing → Audited → Done → Synced
旁支：Blocked（可回原状态）、Cancelled（终止）

用法：
    python3 edict_flow.py new --chapter 10 --title "章名" [--note "接旨要点"]
    python3 edict_flow.py state --chapter 10 --to Planned [--note "章纲在案"]
    python3 edict_flow.py reject --chapter 10 --items "1) 承接缺失 2) 钩子太虚"
    python3 edict_flow.py approve --chapter 10 [--note "六项通过"]
    python3 edict_flow.py progress --chapter 10 --doing "正在读角色档案"
    python3 edict_flow.py methods --chapter 10 --set M03,M07,M08
    python3 edict_flow.py state --chapter 10 --to Audited --words 1523 --gate 7,1,0
    python3 edict_flow.py status [--chapter 10]
    python3 edict_flow.py check
    python3 edict_flow.py cancel --chapter 10 --note "方向作废"

退出码：0 成功；1 参数/IO 错误；2 非法流转或校验不通过。
"""
import argparse
import json
import os
import re
import sys
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_ROOT = os.path.join(os.path.dirname(HERE), "references", "story-state")
LEDGER_REL = os.path.join("flow", "ledger.json")
METHOD_INDEX = os.path.join(os.path.dirname(HERE), "references", "methods", "_index.json")
MAX_METHODS = 3

STATES = ["Draft", "Planned", "Reviewed", "Writing", "Audited", "Done", "Synced"]
SIDE_STATES = ["Blocked", "Cancelled"]

# 合法转移：from -> {to: 允许的备注说明}
TRANSITIONS = {
    "Draft": {"Planned": "章纲在案", "Cancelled": "接旨后作废", "Blocked": "缺设定待确认"},
    "Planned": {"Reviewed": "门下准奏", "Planned": "门下封驳（轮次+1）", "Cancelled": "作废", "Blocked": "缺设定待确认"},
    "Reviewed": {"Writing": "开始落笔", "Blocked": "备料受阻", "Cancelled": "作废"},
    "Writing": {"Audited": "审计通过", "Writing": "退回重写", "Blocked": "卡稿", "Cancelled": "作废"},
    "Audited": {"Done": "交付", "Writing": "审计未过退回重写", "Cancelled": "作废"},
    "Done": {"Synced": "状态库已同步"},
    "Synced": {},
    "Blocked": set(STATES) - {"Draft", "Synced"},
    "Cancelled": set(),
}
TRANSITIONS["Cancelled"] = set()
# Blocked 只能回到被阻塞前的状态，见 resolve_blocked()

MAX_ROUNDS = 3
MIN_WORDS = 1300


def now():
    return datetime.now().strftime("%Y-%m-%dT%H:%M:%S")


def ledger_path(root):
    return os.path.join(root, LEDGER_REL)


def load(root):
    p = ledger_path(root)
    if not os.path.exists(p):
        return {"chapters": {}, "created_at": now(), "updated_at": now()}
    with open(p, "r", encoding="utf-8") as f:
        data = json.load(f)
    data.setdefault("chapters", {})
    return data


def save(root, data):
    p = ledger_path(root)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    data["updated_at"] = now()
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")
    os.replace(tmp, p)


def key_of(chapter, rev):
    return f"ch{chapter:03d}" if not rev else f"ch{chapter:03d}_r{rev}"


def get_record(data, chapter, rev, create=False):
    k = key_of(chapter, rev)
    rec = data["chapters"].get(k)
    if rec is None and not create:
        return None, k
    return rec, k


def method_ids():
    """读取方法库索引里的合法卡号；索引缺失时返回 None（不阻塞流转）。"""
    if not os.path.exists(METHOD_INDEX):
        return None
    try:
        with open(METHOD_INDEX, "r", encoding="utf-8") as f:
            data = json.load(f)
        return {c["id"] for c in data.get("cards", [])}
    except (json.JSONDecodeError, KeyError):
        return None


def parse_methods(raw):
    """把 "M03,M07 M08" 解析成 ["M03","M07","M08"]，并校验卡号真实存在。"""
    items = [x.strip().upper() for x in re.split(r"[,，\s;；]+", raw or "") if x.strip()]
    seen = []
    for x in items:
        if not re.fullmatch(r"M\d{2}", x):
            die(f"方法卡号格式不对：{x}（应形如 M03）", 1)
        if x not in seen:
            seen.append(x)
    if len(seen) > MAX_METHODS:
        die(f"声明了 {len(seen)} 张方法卡，一章最多 {MAX_METHODS} 张。方法不是清单，挑多了等于没用。", 1)
    valid = method_ids()
    if valid is not None:
        bad = [x for x in seen if x not in valid]
        if bad:
            die(f"方法库里没有这些卡：{'、'.join(bad)}。先 python3 scripts/method_pick.py --list 确认。", 1)
    return seen


def die(msg, code=2):
    print(f"✗ {msg}", file=sys.stderr)
    sys.exit(code)


def record_flow(rec, frm, to, note):
    rec.setdefault("flow_log", []).append(
        {"at": now(), "from": frm, "to": to, "note": note or ""}
    )
    rec["state"] = to
    rec["updated_at"] = now()


def cmd_new(args, root):
    data = load(root)
    rec, k = get_record(data, args.chapter, args.rev)
    if rec is not None:
        die(f"{k} 已存在（当前 {rec['state']}）。要修订已交付章节请用 --rev 递增。")
    rec = {
        "chapter": args.chapter,
        "rev": args.rev,
        "title": args.title,
        "state": "Draft",
        "review_round": 0,
        "rejects": [],
        "residual": [],
        "words": 0,
        "gate": None,
        "methods": parse_methods(getattr(args, "methods", "")),
        "doing": "",
        "blocked_from": None,
        "created_at": now(),
        "updated_at": now(),
        "flow_log": [{"at": now(), "from": "-", "to": "Draft", "note": args.note or "接旨"}],
    }
    data["chapters"][k] = rec
    save(root, data)
    print(f"✓ {k} 建立：{args.title}（Draft）")
    return 0


def cmd_state(args, root):
    data = load(root)
    rec, k = get_record(data, args.chapter, args.rev)
    if rec is None:
        die(f"未找到 {k}，先 new。", 1)
    frm, to = rec["state"], args.to

    if to == frm and to != "Planned" and to != "Writing":
        die(f"{k} 已在 {to}，无需转移。")

    allowed = TRANSITIONS.get(frm, set())
    if to not in allowed:
        allowed_txt = "/".join(sorted(allowed)) or "无（终态）"
        die(f"非法流转：{frm} → {to}（{k}）。允许：{allowed_txt}")

    # 封驳自环必须走 reject 命令，保证轮次与意见留痕
    if frm == "Planned" and to == "Planned":
        die("封驳请用 reject --items，不能直接 state 回 Planned。")

    if frm == "Reviewed" and to == "Writing" and rec["review_round"] == 0 and not rec.get("approved"):
        die("门下从未审议（review_round=0 且无准奏记录），不能进入 Writing。先 approve 或 reject。")

    # 方法库联动：章纲必须声明本章用哪几张方法卡，门下才受理
    if to in ("Reviewed", "Writing") and not rec.get("methods"):
        die(
            f"{k} 未声明本章方法卡。先 python3 scripts/method_pick.py 挑 2-3 张，"
            f"再 methods --chapter {args.chapter} --set M03,M07。",
            2,
        )

    if to == "Audited":
        g = args.gate or rec.get("gate")
        if not g:
            die("进入 Audited 必须提供 --gate pass,warn,fail（gate_check.py 的统计）。")
        if int(g[2]) > 0:
            die(f"gate 仍有 {g[2]} 项 FAIL，不能标 Audited。")
        rec["gate"] = {"pass": int(g[0]), "warn": int(g[1]), "fail": int(g[2])}
        if args.words:
            rec["words"] = args.words
        if rec["words"] and rec["words"] < MIN_WORDS:
            die(f"实测 {rec['words']} 字 < 下限 {MIN_WORDS}，不能进 Audited。")

    if to == "Done" and rec["state"] != "Audited":
        die("交付前必须处于 Audited。")

    if frm == "Blocked":
        prev = rec.get("blocked_from")
        if prev and to != prev and to != "Cancelled":
            die(f"解除阻塞只能回到 {prev}，若要改道请 cancel 后重开。")
        rec["blocked_from"] = None

    if to == "Blocked":
        rec["blocked_from"] = frm

    record_flow(rec, frm, to, args.note or TRANSITIONS[frm].get(to, ""))
    if to == "Reviewed":
        rec["approved"] = True
        rec["approved_at"] = now()
    if args.words:
        rec["words"] = args.words
    save(root, data)
    print(f"✓ {k}：{frm} → {to}（第 {rec['review_round']} 轮）")
    return 0


def cmd_reject(args, root):
    data = load(root)
    rec, k = get_record(data, args.chapter, args.rev)
    if rec is None:
        die(f"未找到 {k}。", 1)
    if rec["state"] != "Planned":
        die(f"封驳只能发生在 Planned（当前 {rec['state']}）。")
    items = [re.sub(r"^\s*\d+[)）.、]\s*", "", x.strip())
             for x in args.items.replace("\n", ";").split(";")]
    items = [x for x in items if x]
    if not items:
        die("封驳必须写清改什么（--items），不许空手打回。")
    if rec["review_round"] >= MAX_ROUNDS:
        die(f"已达 {MAX_ROUNDS} 轮上限，按规则强制准奏：改用 approve --force。")

    rec["review_round"] += 1
    rec["rejects"].append({"at": now(), "round": rec["review_round"], "items": items})
    if rec["review_round"] >= MAX_ROUNDS:
        rec["residual"].extend(items)
        note = f"❌ 封驳（第{rec['review_round']}轮，强制放行，遗留 {len(items)} 项）"
        print(f"! 第 {MAX_ROUNDS} 轮封驳：下次必须 approve --force，遗留项已记 residual。")
    else:
        note = f"❌ 封驳（第{rec['review_round']}轮）：" + "；".join(items)
    record_flow(rec, "Planned", "Planned", note)
    save(root, data)
    print(f"✓ {k} 封驳第 {rec['review_round']} 轮，共 {len(items)} 条修改项")
    for i, it in enumerate(items, 1):
        print(f"  {i}. {it}")
    return 0


def cmd_approve(args, root):
    data = load(root)
    rec, k = get_record(data, args.chapter, args.rev)
    if rec is None:
        die(f"未找到 {k}。", 1)
    if rec["state"] != "Planned":
        die(f"准奏只能发生在 Planned（当前 {rec['state']}）。")
    if rec["review_round"] >= MAX_ROUNDS and not args.force:
        die(f"已封驳 {MAX_ROUNDS} 轮，须 approve --force（强制放行并保留遗留项）。")
    if not rec.get("methods"):
        die(
            f"{k} 未声明本章方法卡，门下不予受理。先 methods --chapter {args.chapter} --set M03,M07。",
            2,
        )
    record_flow(
        rec,
        "Planned",
        "Reviewed",
        (args.note or f"✅ 准奏（第{rec['review_round']}轮）")
        + f"；方法：{'/'.join(rec['methods'])}",
    )
    rec["approved"] = True
    rec["approved_at"] = now()
    save(root, data)
    print(f"✓ {k}：Planned → Reviewed（审议 {rec['review_round']} 轮）")
    return 0


def cmd_methods(args, root):
    data = load(root)
    rec, k = get_record(data, args.chapter, args.rev)
    if rec is None:
        die(f"未找到 {k}。", 1)
    if rec["state"] in ("Done", "Synced", "Cancelled"):
        die(f"{k} 已 {rec['state']}，不再改方法声明；要改请开 --rev。")
    if args.set:
        rec["methods"] = parse_methods(args.set)
    if args.add:
        merged = list(rec.get("methods") or []) + parse_methods(args.add)
        seen = []
        for x in merged:
            if x not in seen:
                seen.append(x)
        if len(seen) > MAX_METHODS:
            die(f"加上后共 {len(seen)} 张，超过上限 {MAX_METHODS}。先 --set 重挑。", 1)
        rec["methods"] = seen
    if not args.set and not args.add:
        print(json.dumps(rec.get("methods") or [], ensure_ascii=False))
        return 0
    rec["updated_at"] = now()
    save(root, data)
    print(f"✓ {k} 本章方法：{'/'.join(rec['methods']) or '（空）'}")
    return 0


def cmd_progress(args, root):
    data = load(root)
    rec, k = get_record(data, args.chapter, args.rev)
    if rec is None:
        die(f"未找到 {k}。", 1)
    rec["doing"] = args.doing
    rec["progress_at"] = now()
    save(root, data)
    print(f"· {k} 进展：{args.doing}")
    return 0


def cmd_cancel(args, root):
    data = load(root)
    rec, k = get_record(data, args.chapter, args.rev)
    if rec is None:
        die(f"未找到 {k}。", 1)
    frm = rec["state"]
    if frm in ("Cancelled", "Synced"):
        die(f"{k} 已是 {frm}，不能作废。")
    record_flow(rec, frm, "Cancelled", args.note or "作废")
    save(root, data)
    print(f"✓ {k}：{frm} → Cancelled")
    return 0


def cmd_status(args, root):
    data = load(root)
    chapters = data["chapters"]
    if args.chapter:
        rec, k = get_record(data, args.chapter, args.rev)
        if rec is None:
            die(f"未找到 {k}。", 1)
        print(json.dumps(rec, ensure_ascii=False, indent=2))
        return 0
    if not chapters:
        print("台账为空。新书尚未开章。")
        return 0
    order = {s: i for i, s in enumerate(STATES + SIDE_STATES)}
    rows = sorted(chapters.items(), key=lambda kv: (kv[1]["chapter"], kv[1]["rev"]))
    print(f"{'KEY':<14}{'章节':<6}{'状态':<10}{'轮次':<5}{'字数':<7}{'章名'}")
    for k, r in rows:
        print(
            f"{k:<14}{r['chapter']:<6}{r['state']:<10}"
            f"{r['review_round']:<5}{r['words']:<7}{r['title']}"
        )
        if r.get("doing"):
            print(f"{'':<14}└ 进展：{r['doing']}")
        if r.get("methods"):
            print(f"{'':<14}└ 方法：{'/'.join(r['methods'])}")
    done = sum(1 for r in chapters.values() if r["state"] in ("Done", "Synced"))
    words = sum(r["words"] for r in chapters.values())
    print(f"\n已完成 {done} 章，累计 {words} 字。")
    return 0


def cmd_check(args, root):
    data = load(root)
    problems = []
    for k, rec in data["chapters"].items():
        state = rec["state"]
        # 1) 日志里的每一步都必须合法
        for step in rec.get("flow_log", []):
            frm, to = step["from"], step["to"]
            if frm in ("-", ""):
                continue
            if to not in TRANSITIONS.get(frm, set()):
                problems.append(f"{k}: 日志含非法转移 {frm} → {to}")
        # 2) 轮次上限
        if rec["review_round"] > MAX_ROUNDS:
            problems.append(f"{k}: review_round={rec['review_round']} 超过 {MAX_ROUNDS}")
        # 3) 终态字数
        if state in ("Audited", "Done", "Synced"):
            if rec["words"] < MIN_WORDS:
                problems.append(f"{k}: {state} 但字数 {rec['words']} < {MIN_WORDS}")
            g = rec.get("gate")
            if not g or g["fail"] > 0:
                problems.append(f"{k}: {state} 但 gate 未清（{g}）")
        # 4) 跳审
        if state in ("Writing", "Audited", "Done", "Synced") and rec["review_round"] == 0 and not rec.get("approved"):
            problems.append(f"{k}: 已进入 {state} 但从未经门下审议")
        # 5) 卡在 Blocked 却无来源
        if state == "Blocked" and not rec.get("blocked_from"):
            problems.append(f"{k}: Blocked 但未记录 blocked_from")
        # 6) 方法库联动：进入写作及其之后，必须声明 1-3 张方法卡
        methods = rec.get("methods") or []
        if state in ("Writing", "Audited", "Done", "Synced"):
            if not methods:
                problems.append(f"{k}: {state} 但未声明本章方法卡（methods）")
            elif len(methods) > MAX_METHODS:
                problems.append(f"{k}: 声明了 {len(methods)} 张方法卡，上限 {MAX_METHODS}")
        valid = method_ids()
        if valid is not None:
            bad = [m for m in methods if m not in valid]
            if bad:
                problems.append(f"{k}: 引用了不存在的方法卡 {'、'.join(bad)}")
    if problems:
        print("✗ 台账校验未通过：")
        for p in problems:
            print(f"  - {p}")
        return 2
    print(f"✓ 台账校验通过（{len(data['chapters'])} 条记录）")
    return 0


def build_parser():
    p = argparse.ArgumentParser(description="章节流转状态机（三省六部写作版）")
    p.add_argument("--root", default=DEFAULT_ROOT, help="故事状态库根目录")
    sub = p.add_subparsers(dest="cmd", required=True)

    n = sub.add_parser("new", help="接旨：建立章节记录")
    n.add_argument("--chapter", type=int, required=True)
    n.add_argument("--title", required=True)
    n.add_argument("--rev", type=int, default=0)
    n.add_argument("--note", default="")
    n.add_argument("--methods", default="", help="本章方法卡，如 M03,M07（最多 3 张）")
    n.set_defaults(func=cmd_new)

    s = sub.add_parser("state", help="流转状态")
    s.add_argument("--chapter", type=int, required=True)
    s.add_argument("--to", required=True, choices=STATES + SIDE_STATES)
    s.add_argument("--rev", type=int, default=0)
    s.add_argument("--note", default="")
    s.add_argument("--words", type=int, default=0)
    s.add_argument("--gate", help="pass,warn,fail 三个整数，如 7,1,0")
    s.set_defaults(func=cmd_state)

    r = sub.add_parser("reject", help="门下封驳")
    r.add_argument("--chapter", type=int, required=True)
    r.add_argument("--items", required=True, help="修改项，分号分隔")
    r.add_argument("--rev", type=int, default=0)
    r.set_defaults(func=cmd_reject)

    a = sub.add_parser("approve", help="门下准奏")
    a.add_argument("--chapter", type=int, required=True)
    a.add_argument("--rev", type=int, default=0)
    a.add_argument("--note", default="")
    a.add_argument("--force", action="store_true")
    a.set_defaults(func=cmd_approve)

    m = sub.add_parser("methods", help="声明本章使用的方法卡（联动方法库）")
    m.add_argument("--chapter", type=int, required=True)
    m.add_argument("--rev", type=int, default=0)
    m.add_argument("--set", default="", help="覆盖设置，如 M03,M07")
    m.add_argument("--add", default="", help="追加一张，如 M08")
    m.set_defaults(func=cmd_methods)

    g = sub.add_parser("progress", help="记一条当前在做什么")
    g.add_argument("--chapter", type=int, required=True)
    g.add_argument("--doing", required=True)
    g.add_argument("--rev", type=int, default=0)
    g.set_defaults(func=cmd_progress)

    c = sub.add_parser("cancel", help="作废")
    c.add_argument("--chapter", type=int, required=True)
    c.add_argument("--rev", type=int, default=0)
    c.add_argument("--note", default="")
    c.set_defaults(func=cmd_cancel)

    st = sub.add_parser("status", help="查看台账")
    st.add_argument("--chapter", type=int)
    st.add_argument("--rev", type=int, default=0)
    st.set_defaults(func=cmd_status)

    ck = sub.add_parser("check", help="校验台账合法性")
    ck.set_defaults(func=cmd_check)
    return p


def main():
    args = build_parser().parse_args()
    if getattr(args, "gate", None):
        try:
            parts = [int(x) for x in args.gate.split(",")]
            if len(parts) != 3:
                raise ValueError
        except ValueError:
            die("--gate 格式应为 pass,warn,fail", 1)
        args.gate = parts
    return args.func(args, args.root)


if __name__ == "__main__":
    sys.exit(main())