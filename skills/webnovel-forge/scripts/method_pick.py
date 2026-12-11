#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""写作方法库检索器。

按症状 / 阶段 / 章型挑方法卡，或直接打印某张卡。

用法：
  python3 scripts/method_pick.py --symptom "打脸不响 爽点"
  python3 scripts/method_pick.py --stage Writing --chapter-type 打脸章
  python3 scripts/method_pick.py --card M03          # 打印整张卡
  python3 scripts/method_pick.py --list              # 列出全部卡
  python3 scripts/method_pick.py --check             # 校验索引与正文一致
  python3 scripts/method_pick.py --coverage          # 校验接口表是否覆盖全部卡
  python3 scripts/method_pick.py --symptom 说水 --json
"""

import argparse
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
METHODS_DIR = os.path.join(HERE, "..", "references", "methods")
INDEX_JSON = os.path.join(METHODS_DIR, "_index.json")

STAGES = ["Draft", "Planned", "Reviewed", "Writing", "Audited", "Done", "Synced"]


def load_index():
    with open(INDEX_JSON, encoding="utf-8") as f:
        return json.load(f)


def card_text(card):
    return " ".join(
        [
            card.get("id", ""),
            card.get("name", ""),
            " ".join(card.get("tags", [])),
            " ".join(card.get("symptoms", [])),
            card.get("one_line", ""),
        ]
    )


def bigrams(s):
    s = re.sub(r"\s+", "", s)
    return {s[i : i + 2] for i in range(len(s) - 1)} if len(s) > 1 else {s}


def score(query, card):
    tokens = [t for t in re.split(r"[\s,，、;；/]+", query) if t]
    text = card_text(card)
    hit = 0
    for t in tokens:
        if t and t in text:
            # 症状命中权重最高
            hit += 3 if t in " ".join(card.get("symptoms", [])) else 2
    if hit:
        return hit
    q, c = bigrams(query), bigrams(text)
    if not q:
        return 0
    overlap = len(q & c)
    return overlap / len(q) if overlap >= 2 else 0


def filter_cards(cards, stage=None, chapter_type=None):
    out = []
    for c in cards:
        if stage and stage not in c.get("stage", []):
            continue
        if chapter_type:
            types = c.get("chapter_types", [])
            if "任意" not in types and chapter_type not in types:
                continue
        out.append(c)
    return out


def print_card(meta):
    path = os.path.join(METHODS_DIR, meta["file"])
    if not os.path.exists(path):
        print(f"[ERROR] 找不到方法卡文件：{path}", file=sys.stderr)
        return 1
    with open(path, encoding="utf-8") as f:
        content = f.read()
    pattern = re.compile(r"^## " + re.escape(meta["id"]) + r".*?(?=^## |\Z)", re.S | re.M)
    m = pattern.search(content)
    if not m:
        print(f"[ERROR] {meta['file']} 里没有 {meta['id']} 这一节", file=sys.stderr)
        return 1
    print(f"# 方法卡 {meta['id']}（{meta['file']}）\n")
    print(m.group(0).strip())
    print(f"\n- 适用阶段：{'/'.join(meta.get('stage', []))}")
    print(f"- 适用章型：{'/'.join(meta.get('chapter_types', []))}")
    return 0


def cmd_check(data):
    problems = []
    ids = [c["id"] for c in data["cards"]]
    if len(ids) != len(set(ids)):
        problems.append("card id 有重复")
    for c in data["cards"]:
        path = os.path.join(METHODS_DIR, c["file"])
        if not os.path.exists(path):
            problems.append(f"{c['id']} 文件缺失：{c['file']}")
            continue
        with open(path, encoding="utf-8") as f:
            body = f.read()
        if not re.search(r"^## " + re.escape(c["id"]) + r"\s", body, re.M):
            problems.append(f"{c['id']} 在 {c['file']} 里没有对应小节")
        if not c.get("one_line"):
            problems.append(f"{c['id']} 缺 one_line")
        if not c.get("symptoms"):
            problems.append(f"{c['id']} 缺 symptoms")
        for s in c.get("stage", []):
            if s not in STAGES:
                problems.append(f"{c['id']} 阶段名非法：{s}")
    idx_md = os.path.join(METHODS_DIR, "_index.md")
    if os.path.exists(idx_md):
        with open(idx_md, encoding="utf-8") as f:
            md = f.read()
        for i in ids:
            if i not in md:
                problems.append(f"_index.md 未收录 {i}")
    if problems:
        print("方法库校验失败：")
        for p in problems:
            print("  -", p)
        return 1
    print(f"方法库校验通过：{len(ids)} 张卡，索引与正文一致（v{data.get('_version')}）。")
    return 0


def cmd_coverage(data):
    """接口表（_wiring.md）是否把每张卡都安排到了某个模块。"""
    path = os.path.join(METHODS_DIR, "_wiring.md")
    if not os.path.exists(path):
        print(f"[ERROR] 缺少接口表：{path}", file=sys.stderr)
        return 2
    with open(path, encoding="utf-8") as f:
        wiring = f.read()
    ids = [c["id"] for c in data["cards"]]
    cited = set(re.findall(r"M\d{2}(?:-M\d{2})?", wiring))

    # 展开区间写法（M06-M10）
    covered = set()
    for token in cited:
        if "-" in token:
            a, b = token.split("-")
            for i in range(int(a[1:]), int(b[1:]) + 1):
                covered.add(f"M{i:02d}")
        else:
            covered.add(token)

    missing = [i for i in ids if i not in covered]
    extra = sorted(covered - set(ids))
    if missing or extra:
        print("接口表覆盖校验失败：")
        for i in missing:
            print(f"  - {i} 未被任何模块引用（_wiring.md 需要写明谁在用）")
        for i in extra:
            print(f"  - {i} 在接口表出现，但方法库没有这张卡")
        print(f"\n当前覆盖 {len(ids) - len(missing)}/{len(ids)}。")
        return 1
    print(f"接口表覆盖校验通过：{len(ids)}/{len(ids)} 张卡均已安排到模块。")
    return 0


def main():
    ap = argparse.ArgumentParser(description="写作方法库检索")
    ap.add_argument("--symptom", "-s", help="症状或关键词，空格分隔多个")
    ap.add_argument("--stage", help="阶段：Draft/Planned/Writing/Audited/...")
    ap.add_argument("--chapter-type", "-t", help="章型，如 打脸章")
    ap.add_argument("--card", "-c", help="打印指定卡，如 M03")
    ap.add_argument("--limit", "-n", type=int, default=3)
    ap.add_argument("--list", "-l", action="store_true")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--coverage", action="store_true")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    if not os.path.exists(INDEX_JSON):
        print(f"[ERROR] 缺少索引：{INDEX_JSON}", file=sys.stderr)
        return 2

    data = load_index()
    cards = data["cards"]

    if args.check:
        return cmd_check(data)

    if args.coverage:
        return cmd_coverage(data)

    if args.card:
        cid = args.card.strip().upper()
        meta = next((c for c in cards if c["id"] == cid), None)
        if not meta:
            print(f"[ERROR] 没有 {cid} 这张卡", file=sys.stderr)
            return 1
        return print_card(meta)

    if args.list:
        for c in cards:
            print(f"{c['id']}  {c['name']}  [{','.join(c['stage'])}]  {c['one_line']}")
        return 0

    picked = filter_cards(cards, args.stage, args.chapter_type)

    if args.symptom:
        scored = [(score(args.symptom, c), c) for c in picked]
        scored = [(s, c) for s, c in scored if s > 0]
        scored.sort(key=lambda x: (-x[0], x[1]["id"]))
        picked = [c for _, c in scored]

    if not picked:
        print("没有匹配的方法卡。换个说法，或去掉 --stage / --chapter-type 重试。")
        return 0

    picked = picked[: max(1, args.limit)]

    if args.json:
        print(json.dumps({"query": args.symptom, "stage": args.stage, "cards": picked}, ensure_ascii=False, indent=2))
        return 0

    print(f"挑出 {len(picked)} 张卡（本章最多用 3 张，多了等于没用）：\n")
    for c in picked:
        print(f"- {c['id']} {c['name']}")
        print(f"  做法：{c['one_line']}")
        print(f"  文件：references/methods/{c['file']}（`--card {c['id']}` 看全文）")
    print("\n把编号写进章纲的 `本章方法` 字段，再按卡的验收项逐条过。")
    return 0


if __name__ == "__main__":
    sys.exit(main())