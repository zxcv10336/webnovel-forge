#!/usr/bin/env python3
"""
去AI味规则库联网更新脚本。

用法：
  python3 update_anti_ai.py --version              显示当前版本
  python3 update_anti_ai.py --check                校验规则库完整性
  python3 update_anti_ai.py --merge <文件>         合并增量规则（自动备份+版本号+1+写日志）
  python3 update_anti_ai.py --rollback             回滚到上一版本

合并文件格式（Markdown，两个段落）：
  # 增量规则
  [将追加到 rules.md 的 Markdown 内容]
  # 增量模式
  [将追加到 patterns.md 的 Markdown 内容]

联网更新工作流（由 Agent 执行）：
  1. 用搜索工具检索最新 AI 写作特征 / 去AI味方法
  2. 整理为增量规则文件（去重、按本脚本格式排版）
  3. 运行本脚本 --merge 合并
  4. 运行 --check 校验
"""

import argparse
import json
import os
import re
import shutil
import sys
from datetime import date

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
SKILL_ROOT = os.path.dirname(SCRIPT_DIR)
ANTI_AI_DIR = os.path.join(SKILL_ROOT, "references", "anti-ai")
RULES_FILE = os.path.join(ANTI_AI_DIR, "rules.md")
PATTERNS_FILE = os.path.join(ANTI_AI_DIR, "patterns.md")
META_FILE = os.path.join(ANTI_AI_DIR, "_meta.json")
LOG_FILE = os.path.join(ANTI_AI_DIR, "update-log.md")
BACKUP_DIR = os.path.join(ANTI_AI_DIR, ".backup")

FOOTER_RULES = "> 本规则库可联网更新。更新方法：运行 `python3 scripts/update_anti_ai.py --merge <新规则文件>`，或在对话中说\"更新去AI味规则\"触发联网更新工作流。"
FOOTER_PATTERNS = "> 本模式库可联网更新。新增模式编号顺延（P09、P10……），格式与上方一致。"


def load_meta():
    with open(META_FILE, "r", encoding="utf-8") as f:
        return json.load(f)


def save_meta(meta):
    with open(META_FILE, "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)
        f.write("\n")


def bump_version(version):
    parts = version.split(".")
    parts[1] = str(int(parts[1]) + 1)
    return ".".join(parts)


def cmd_version(_args):
    meta = load_meta()
    print(f"版本: {meta['version']}")
    print(f"最后更新: {meta['last_updated']}")
    print(f"来源: {meta['source']}")
    print(f"规则数: {meta['rules_count']}")
    print(f"模式数: {meta['patterns_count']}")


def cmd_check(_args):
    errors = []
    for path, name in [(RULES_FILE, "rules.md"), (PATTERNS_FILE, "patterns.md"),
                        (META_FILE, "_meta.json"), (LOG_FILE, "update-log.md")]:
        if not os.path.exists(path):
            errors.append(f"缺失文件: {name}")
    if os.path.exists(META_FILE):
        meta = load_meta()
        for key in ["version", "last_updated", "rules_count", "patterns_count"]:
            if key not in meta:
                errors.append(f"_meta.json 缺失字段: {key}")
        # 统计实际规则/模式数
        if os.path.exists(RULES_FILE):
            with open(RULES_FILE, "r", encoding="utf-8") as f:
                content = f.read()
            actual_rules = len(re.findall(r"^\| S\d+", content, re.MULTILINE))
            if actual_rules != meta.get("rules_count", 0):
                errors.append(f"规则数不一致: meta={meta['rules_count']}, 实际={actual_rules}")
        if os.path.exists(PATTERNS_FILE):
            with open(PATTERNS_FILE, "r", encoding="utf-8") as f:
                content = f.read()
            actual_patterns = len(re.findall(r"^## P\d+", content, re.MULTILINE))
            if actual_patterns != meta.get("patterns_count", 0):
                errors.append(f"模式数不一致: meta={meta['patterns_count']}, 实际={actual_patterns}")
    if errors:
        print("CHECK FAILED:")
        for e in errors:
            print(f"  - {e}")
        sys.exit(1)
    print("CHECK OK: 规则库完整，版本与计数一致。")


def backup_files():
    os.makedirs(BACKUP_DIR, exist_ok=True)
    timestamp = date.today().strftime("%Y%m%d")
    backup_subdir = os.path.join(BACKUP_DIR, timestamp)
    os.makedirs(backup_subdir, exist_ok=True)
    for src in [RULES_FILE, PATTERNS_FILE, META_FILE]:
        if os.path.exists(src):
            shutil.copy2(src, os.path.join(backup_subdir, os.path.basename(src)))
    return backup_subdir


def parse_merge_file(path):
    """解析合并文件，返回 (rules_content, patterns_content)。"""
    with open(path, "r", encoding="utf-8") as f:
        content = f.read()
    rules_match = re.search(r"#\s*增量规则\s*\n(.*?)(?=\n#\s*增量模式|\Z)", content, re.DOTALL)
    patterns_match = re.search(r"#\s*增量模式\s*\n(.*)", content, re.DOTALL)
    rules_content = rules_match.group(1).strip() if rules_match else ""
    patterns_content = patterns_match.group(1).strip() if patterns_match else ""
    return rules_content, patterns_content


def append_before_footer(filepath, new_content, footer):
    """在文件的 footer 行之前追加新内容。"""
    with open(filepath, "r", encoding="utf-8") as f:
        content = f.read()
    # 找到 footer 位置（最后一个 --- 分隔线或 footer 文本）
    footer_idx = content.rfind("---\n\n>")
    if footer_idx == -1:
        footer_idx = content.rfind(footer)
    if footer_idx == -1:
        # 没有 footer，直接追加
        content = content.rstrip() + "\n\n" + new_content + "\n"
    else:
        content = content[:footer_idx].rstrip() + "\n\n" + new_content + "\n\n" + content[footer_idx:]
    with open(filepath, "w", encoding="utf-8") as f:
        f.write(content)


def cmd_merge(args):
    merge_file = args.merge
    if not os.path.exists(merge_file):
        print(f"错误: 合并文件不存在: {merge_file}")
        sys.exit(1)

    rules_content, patterns_content = parse_merge_file(merge_file)
    if not rules_content and not patterns_content:
        print("错误: 合并文件中未找到「# 增量规则」或「# 增量模式」段落。")
        sys.exit(1)

    # 备份
    backup_dir = backup_files()
    print(f"已备份到: {backup_dir}")

    # 合并
    new_rules = 0
    new_patterns = 0
    if rules_content:
        append_before_footer(RULES_FILE, rules_content, FOOTER_RULES)
        with open(RULES_FILE, "r", encoding="utf-8") as f:
            new_rules = len(re.findall(r"^\| S\d+", f.read(), re.MULTILINE))
        print(f"rules.md 已更新，当前规则数: {new_rules}")
    if patterns_content:
        append_before_footer(PATTERNS_FILE, patterns_content, FOOTER_PATTERNS)
        with open(PATTERNS_FILE, "r", encoding="utf-8") as f:
            new_patterns = len(re.findall(r"^## P\d+", f.read(), re.MULTILINE))
        print(f"patterns.md 已更新，当前模式数: {new_patterns}")

    # 更新 meta
    meta = load_meta()
    old_version = meta["version"]
    meta["version"] = bump_version(old_version)
    meta["last_updated"] = date.today().strftime("%Y-%m-%d")
    meta["source"] = f"联网更新（合并自 {os.path.basename(merge_file)}）"
    meta["rules_count"] = new_rules or meta["rules_count"]
    meta["patterns_count"] = new_patterns or meta["patterns_count"]
    meta["backup"] = backup_dir
    save_meta(meta)

    # 写日志
    log_entry = (
        f"\n## v{meta['version']} — {meta['last_updated']}\n\n"
        f"- 来源: {meta['source']}\n"
        f"- 规则数: {meta['rules_count']}（新增 {meta['rules_count'] - (new_rules and (new_rules - len(re.findall(r'^##? S', rules_content, re.MULTILINE)) or 0))}）\n"
        f"- 模式数: {meta['patterns_count']}\n"
        f"- 备份: {backup_dir}\n"
    )
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write(log_entry)

    print(f"\n合并完成: v{old_version} → v{meta['version']}")
    print(f"运行 --check 校验一致性。")


def cmd_rollback(_args):
    meta = load_meta()
    backup_dir = meta.get("backup")
    if not backup_dir or not os.path.exists(backup_dir):
        print("错误: 没有可用的备份。")
        sys.exit(1)
    for filename in ["rules.md", "patterns.md", "_meta.json"]:
        src = os.path.join(backup_dir, filename)
        if os.path.exists(src):
            dst = os.path.join(ANTI_AI_DIR, filename)
            shutil.copy2(src, dst)
            print(f"已恢复: {filename}")
    print(f"回滚完成（来自备份: {backup_dir}）")


def main():
    parser = argparse.ArgumentParser(description="去AI味规则库更新工具")
    parser.add_argument("--version", action="store_true", help="显示当前版本")
    parser.add_argument("--check", action="store_true", help="校验规则库完整性")
    parser.add_argument("--merge", type=str, help="合并增量规则文件")
    parser.add_argument("--rollback", action="store_true", help="回滚到上一版本")
    args = parser.parse_args()

    if args.version:
        cmd_version(args)
    elif args.check:
        cmd_check(args)
    elif args.merge:
        cmd_merge(args)
    elif args.rollback:
        cmd_rollback(args)
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
