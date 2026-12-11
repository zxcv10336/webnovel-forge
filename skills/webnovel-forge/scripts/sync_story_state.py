#!/usr/bin/env python3
"""
故事状态库联动同步脚本
每写完一章后，将本章内容联动同步到故事状态库各模块。

用法:
  python3 sync_story_state.py --status
  python3 sync_story_state.py --check
  python3 sync_story_state.py --add-chapter <文件> --chapter N --title "名"
  python3 sync_story_state.py --add-character --name "名" --id xxx --world xxx --chapter N
  python3 sync_story_state.py --update-character --id xxx --chapter N --char-status "状态"
  python3 sync_story_state.py --add-plot-event --chapter N --event "事件"
  python3 sync_story_state.py --add-foreshadow --chapter N --content "伏笔" --type "埋设"
  python3 sync_story_state.py --add-turning-point --chapter N --event "转折点"
  python3 sync_story_state.py --add-world-delta --chapter N --content "衍生设定"
"""

import argparse
import json
import os
import re
import sys
from datetime import date

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
SKILL_DIR = os.path.dirname(SCRIPT_DIR)
STATE_DIR = os.path.join(SKILL_DIR, "references", "story-state")
CHAPTERS_DIR = os.path.join(STATE_DIR, "chapters")
CHARACTERS_DIR = os.path.join(STATE_DIR, "characters")
PLOT_DIR = os.path.join(STATE_DIR, "plot")
META_FILE = os.path.join(STATE_DIR, "_meta.json")
CHAPTERS_INDEX = os.path.join(CHAPTERS_DIR, "_index.md")
CHARACTERS_INDEX = os.path.join(CHARACTERS_DIR, "_index.md")
CHARACTER_TEMPLATE = os.path.join(CHARACTERS_DIR, "_template.md")
TIMELINE_FILE = os.path.join(PLOT_DIR, "timeline.md")
FORESHADOW_FILE = os.path.join(PLOT_DIR, "foreshadowing.md")
TURNING_POINTS_FILE = os.path.join(PLOT_DIR, "turning-points.md")
WORLD_DELTA_FILE = os.path.join(STATE_DIR, "world-delta.md")


def load_meta():
    with open(META_FILE, "r", encoding="utf-8") as f:
        return json.load(f)


def save_meta(meta):
    with open(META_FILE, "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)
        f.write("\n")


def cmd_status(args):
    meta = load_meta()
    print("=== 故事状态 ===")
    print(f"当前卷: 第 {meta['current_volume']} 卷")
    print(f"当前章: 第 {meta['current_chapter']} 章")
    print(f"最后更新: {meta['last_updated'] or '尚未更新'}")
    print(f"章节总数: {meta['total_chapters']}")
    print(f"角色总数: {meta['total_characters']}")
    print(f"活跃伏笔: {meta['active_foreshadowing']}")
    print(f"已回收伏笔: {meta['resolved_foreshadowing']}")
    print(f"情节事件总数: {meta['total_plot_events']}")


def cmd_check(args):
    meta = load_meta()
    errors = []
    # 检查章节文件数与meta一致
    ch_files = [f for f in os.listdir(CHAPTERS_DIR) if f.startswith("ch") and f.endswith(".md")]
    if len(ch_files) != meta["total_chapters"]:
        errors.append(f"章节文件数({len(ch_files)})与meta计数({meta['total_chapters']})不一致")
    # 检查角色文件数
    char_files = [f for f in os.listdir(CHARACTERS_DIR) if f.endswith(".md") and f != "_template.md" and f != "_index.md"]
    if len(char_files) != meta["total_characters"]:
        errors.append(f"角色文件数({len(char_files)})与meta计数({meta['total_characters']})不一致")
    # 检查伏笔数
    with open(FORESHADOW_FILE, "r", encoding="utf-8") as f:
        fcontent = f.read()
    active = len(re.findall(r"\| F\d+ \|.*\| 埋设 \||\| F\d+ \|.*\| 推进 \|", fcontent))
    resolved = len(re.findall(r"\| F\d+ \|.*\| 回收 \|", fcontent))
    if active != meta["active_foreshadowing"]:
        errors.append(f"活跃伏笔数({active})与meta计数({meta['active_foreshadowing']})不一致")
    if resolved != meta["resolved_foreshadowing"]:
        errors.append(f"已回收伏笔数({resolved})与meta计数({meta['resolved_foreshadowing']})不一致")

    if errors:
        print("CHECK FAILED:")
        for e in errors:
            print(f"  ❌ {e}")
        sys.exit(1)
    else:
        print("CHECK OK: 故事状态库各模块一致。")


def cmd_add_chapter(args):
    ch_num = args.chapter
    ch_file = os.path.join(CHAPTERS_DIR, f"ch{ch_num:03d}.md")
    # 读取正文
    with open(args.add_chapter, "r", encoding="utf-8") as f:
        body = f.read().strip()
    # 构建章节文件
    content = f"""# 第 {ch_num} 章《{args.title}》

> 入库日期：{date.today().isoformat()} ｜ 字数：{args.word_count or '待统计'} ｜ 出场角色：{args.characters or '—'}

## 章纲

（本章章纲摘要，由Agent从章纲模板提取）

## 正文

{body}

## 本章结束状态（延续契约）

- 角色最终位置/状态：
- 未完成线索：
- 结尾钩子：

## 本章伏笔

- 新埋：{args.new_foreshadow or 0} 个
- 推进：
- 回收：
"""
    with open(ch_file, "w", encoding="utf-8") as f:
        f.write(content)

    # 更新章节索引
    with open(CHAPTERS_INDEX, "r", encoding="utf-8") as f:
        idx = f.read()
    row = f"| 第{ch_num}章 | {args.title} | 已成稿 | {args.word_count or '—'} | {len(args.characters.split(',')) if args.characters else 0} | {args.new_foreshadow or 0} | 0 | [ch{ch_num:03d}.md](chapters/ch{ch_num:03d}.md) |"
    # 替换占位行或追加
    if "（暂无章节）" in idx:
        idx = idx.replace("| — | （暂无章节） | — | — | — | — | — | — |", row)
    else:
        idx = idx.rstrip() + "\n" + row + "\n"
    with open(CHAPTERS_INDEX, "w", encoding="utf-8") as f:
        f.write(idx)

    # 更新meta
    meta = load_meta()
    meta["current_chapter"] = ch_num
    meta["last_updated"] = date.today().isoformat()
    meta["total_chapters"] += 1
    save_meta(meta)

    print(f"✅ 第 {ch_num} 章《{args.title}》已入库: {ch_file}")


def cmd_add_character(args):
    char_id = args.id
    filepath = os.path.join(CHARACTERS_DIR, f"{char_id}.md")
    if os.path.exists(filepath):
        print(f"⚠️ 角色 {char_id} 已存在，跳过创建")
        return

    # 从模板创建，去掉模板说明头部
    with open(CHARACTER_TEMPLATE, "r", encoding="utf-8") as f:
        raw = f.read()
    match = re.search(r"(# 角色名.*)", raw, re.DOTALL)
    content = match.group(1) if match else raw
    content = content.replace("# 角色名（角色id: xxx）", f"# {args.name}（角色id: {char_id}）")
    content = content.replace("> 最后更新：第 0 章 ｜ 所属世界：xxx ｜ 首次登场：第 0 章",
                              f"> 最后更新：第 {args.chapter} 章 ｜ 所属世界：{args.world} ｜ 首次登场：第 {args.chapter} 章")
    content = content.replace("- 身份/定位：", f"- 身份/定位：{args.role or ''}")
    if args.char_status:
        content = content.replace("- 身体状态（伤势/能力变化）：", f"- 身体状态（伤势/能力变化）：{args.char_status}")

    with open(filepath, "w", encoding="utf-8") as f:
        f.write(content)

    # 更新角色索引
    with open(CHARACTERS_INDEX, "r", encoding="utf-8") as f:
        idx = f.read()
    row = f"| {char_id} | {args.name} | {args.world} | 第{args.chapter}章 | 第{args.chapter}章 | {args.role or '—'} | {args.char_status or '—'} | [{char_id}.md](characters/{char_id}.md) |"
    if "（暂无角色）" in idx:
        idx = idx.replace("| — | （暂无角色） | — | — | — | — | — | — |", row)
    else:
        idx = idx.rstrip() + "\n" + row + "\n"
    with open(CHARACTERS_INDEX, "w", encoding="utf-8") as f:
        f.write(idx)

    # 更新meta
    meta = load_meta()
    meta["total_characters"] += 1
    save_meta(meta)

    print(f"✅ 角色 {args.name}（{char_id}）已创建: {filepath}")


def cmd_update_character(args):
    char_id = args.id
    filepath = os.path.join(CHARACTERS_DIR, f"{char_id}.md")
    if not os.path.exists(filepath):
        print(f"❌ 角色 {char_id} 不存在")
        sys.exit(1)

    with open(filepath, "r", encoding="utf-8") as f:
        content = f.read()

    # 更新最后更新章号
    content = re.sub(r"> 最后更新：第 \d+ 章", f"> 最后更新：第 {args.chapter} 章", content)

    # 追加出场记录
    appearance_row = f"| 第{args.chapter}章 | — | 出场 | {args.state_change or '—'} | {args.action or '—'} |"
    appearance_section = re.search(r"(## 出场记录\n\n\|.*?\n\|.*?\n)(.*?)(?=\n## |\Z)", content, re.DOTALL)
    if appearance_section:
        existing = appearance_section.group(2).strip()
        if existing and "暂无" not in existing:
            content = content[:appearance_section.end(2)] + "\n" + appearance_row + content[appearance_section.end(2):]
        else:
            content = content.replace(existing + "\n", appearance_row + "\n", 1)

    # 更新当前状态字段
    if args.char_status:
        content = re.sub(r"(- 身体状态（伤势/能力变化）：).*", f"\\g<1>{args.char_status}", content)
    if args.location:
        content = re.sub(r"(- 位置：).*", f"\\g<1>{args.location}", content)

    with open(filepath, "w", encoding="utf-8") as f:
        f.write(content)

    # 更新角色索引的最后出场
    with open(CHARACTERS_INDEX, "r", encoding="utf-8") as f:
        idx = f.read()
    idx = re.sub(rf"(\| {re.escape(char_id)} \|[^|]*\|[^|]*\|[^|]*\|) 第\d+章 \|", f"\\g<1> 第{args.chapter}章 |", idx)
    if args.char_status:
        idx = re.sub(rf"(\| {re.escape(char_id)} \|[^|]*\|[^|]*\|[^|]*\|[^|]*\|[^|]*\|[^|]*\|) [^|]* \|", f"\\g<1> {args.char_status} |", idx)
    with open(CHARACTERS_INDEX, "w", encoding="utf-8") as f:
        f.write(idx)

    print(f"✅ 角色 {char_id} 已更新至第 {args.chapter} 章状态")


def cmd_add_plot_event(args):
    row = f"| 第{args.chapter}章 | {args.event} | {args.characters or '—'} | {args.type or '主线推进'} | {args.consequence or '—'} |"
    with open(TIMELINE_FILE, "r", encoding="utf-8") as f:
        content = f.read()
    if "（暂无事件）" in content:
        content = content.replace("| — | （暂无事件） | — | — | — |", row)
    else:
        content = content.rstrip() + "\n" + row + "\n"
    with open(TIMELINE_FILE, "w", encoding="utf-8") as f:
        f.write(content)

    meta = load_meta()
    meta["total_plot_events"] += 1
    save_meta(meta)
    print(f"✅ 情节事件已追加到时间线（第{args.chapter}章）")


def cmd_add_foreshadow(args):
    # 按实际条目数生成ID
    with open(FORESHADOW_FILE, "r", encoding="utf-8") as f:
        fcontent = f.read()
    existing_ids = re.findall(r"\| (F\d+) \|", fcontent)
    next_num = len(existing_ids) + 1
    fid = args.id or f"F{next_num:03d}"

    ftype = args.type or "埋设"
    if ftype == "回收":
        # 从活跃表移到已回收表
        row = f"| {fid} | {args.content} | 第{args.chapter}章 | 第{args.chapter}章 | {args.resolution or '—'} | {args.characters or '—'} |"
        with open(FORESHADOW_FILE, "r", encoding="utf-8") as f:
            content = f.read()
        # 从活跃表删除
        content = re.sub(rf"\| {re.escape(fid)} \|.*\n", "", content)
        # 追加到已回收表
        if "（暂无已回收伏笔）" in content:
            content = content.replace("| — | （暂无已回收伏笔） | — | — | — | — |", row)
        else:
            # 在已回收表的最后一行后追加
            resolved_section = re.search(r"(## 已回收伏笔\n\n\|.*?\n\|.*?\n)(.*?)(?=\n## |\Z)", content, re.DOTALL)
            if resolved_section:
                content = content[:resolved_section.end(2)] + "\n" + row + content[resolved_section.end(2):]
        with open(FORESHADOW_FILE, "w", encoding="utf-8") as f:
            f.write(content)
        meta = load_meta()
        meta["active_foreshadowing"] = max(0, meta["active_foreshadowing"] - 1)
        meta["resolved_foreshadowing"] += 1
        save_meta(meta)
    else:
        # 埋设或推进，加入活跃表
        row = f"| {fid} | {args.content} | 第{args.chapter}章 | 第{args.chapter}章 | {args.expected_chapter or '—'} | {args.characters or '—'} | {ftype} |"
        with open(FORESHADOW_FILE, "r", encoding="utf-8") as f:
            content = f.read()
        if "（暂无活跃伏笔）" in content:
            content = content.replace("| — | （暂无活跃伏笔） | — | — | — | — | — |", row)
        else:
            active_section = re.search(r"(## 未回收伏笔（活跃）\n\n\|.*?\n\|.*?\n)(.*?)(?=\n## |\Z)", content, re.DOTALL)
            if active_section:
                content = content[:active_section.end(2)] + "\n" + row + content[active_section.end(2):]
        with open(FORESHADOW_FILE, "w", encoding="utf-8") as f:
            f.write(content)
        if ftype == "埋设":
            meta = load_meta()
            meta["active_foreshadowing"] += 1
            save_meta(meta)

    print(f"✅ 伏笔 {fid} 已{ftype}（第{args.chapter}章）")


def cmd_add_turning_point(args):
    with open(TURNING_POINTS_FILE, "r", encoding="utf-8") as f:
        content = f.read()
    existing = re.findall(r"\| (T\d+) \|", content)
    tid = f"T{len(existing) + 1:03d}"
    row = f"| {tid} | 第{args.chapter}章 | {args.event} | {args.before or '—'} | {args.after or '—'} | {args.scope or '卷级'} |"
    if "（暂无转折点）" in content:
        content = content.replace("| — | — | （暂无转折点） | — | — | — |", row)
    else:
        content = content.rstrip() + "\n" + row + "\n"
    with open(TURNING_POINTS_FILE, "w", encoding="utf-8") as f:
        f.write(content)
    print(f"✅ 转折点 {tid} 已记录（第{args.chapter}章）")


def cmd_add_world_delta(args):
    category = args.category or "其他衍生设定"
    with open(WORLD_DELTA_FILE, "r", encoding="utf-8") as f:
        content = f.read()
    # 在对应分类下追加
    section_pattern = rf"(## {re.escape(category)}\n\n)(.*?)(?=\n## |\Z)"
    match = re.search(section_pattern, content, re.DOTALL)
    if match:
        entry = f"- （第{args.chapter}章）{args.content}"
        existing = match.group(2).strip()
        if existing.startswith("- （"):
            content = content[:match.end(2)] + "\n" + entry + content[match.end(2):]
        else:
            content = content.replace(match.group(2), entry + "\n", 1)
    # 追加到设定变更记录
    change_row = f"| 第{args.chapter}章 | {category} | {args.content} | 本章新增 |"
    if "| — | — | — | — |" in content:
        content = content.replace("| — | — | — | — |", change_row)
    else:
        content = content.rstrip() + "\n" + change_row + "\n"
    with open(WORLD_DELTA_FILE, "w", encoding="utf-8") as f:
        f.write(content)
    print(f"✅ 衍生设定已追加到 world-delta.md（第{args.chapter}章）")


def main():
    parser = argparse.ArgumentParser(description="故事状态库联动同步脚本")
    parser.add_argument("--status", action="store_true", help="显示当前故事状态")
    parser.add_argument("--check", action="store_true", help="校验各库一致性")
    parser.add_argument("--add-chapter", type=str, help="章节正文文件路径")
    parser.add_argument("--chapter", type=int, help="章号")
    parser.add_argument("--title", type=str, help="章节名")
    parser.add_argument("--word-count", type=int, help="字数")
    parser.add_argument("--characters", type=str, help="出场角色（逗号分隔）")
    parser.add_argument("--new-foreshadow", type=int, help="本章新埋伏笔数")
    parser.add_argument("--add-character", action="store_true")
    parser.add_argument("--name", type=str)
    parser.add_argument("--id", type=str)
    parser.add_argument("--world", type=str)
    parser.add_argument("--role", type=str)
    parser.add_argument("--char-status", type=str, dest="char_status")
    parser.add_argument("--update-character", action="store_true")
    parser.add_argument("--location", type=str)
    parser.add_argument("--action", type=str)
    parser.add_argument("--state-change", type=str, dest="state_change")
    parser.add_argument("--add-plot-event", action="store_true")
    parser.add_argument("--event", type=str)
    parser.add_argument("--type", type=str)
    parser.add_argument("--consequence", type=str)
    parser.add_argument("--add-foreshadow", action="store_true")
    parser.add_argument("--content", type=str)
    parser.add_argument("--expected-chapter", type=int, dest="expected_chapter")
    parser.add_argument("--resolution", type=str)
    parser.add_argument("--add-turning-point", action="store_true")
    parser.add_argument("--before", type=str)
    parser.add_argument("--after", type=str)
    parser.add_argument("--scope", type=str)
    parser.add_argument("--add-world-delta", action="store_true")
    parser.add_argument("--category", type=str)

    args = parser.parse_args()

    if args.status:
        cmd_status(args)
    elif args.check:
        cmd_check(args)
    elif args.add_chapter:
        cmd_add_chapter(args)
    elif args.add_character:
        cmd_add_character(args)
    elif args.update_character:
        cmd_update_character(args)
    elif args.add_plot_event:
        cmd_add_plot_event(args)
    elif args.add_foreshadow:
        cmd_add_foreshadow(args)
    elif args.add_turning_point:
        cmd_add_turning_point(args)
    elif args.add_world_delta:
        cmd_add_world_delta(args)
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
