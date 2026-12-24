#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""交付前机器闸门（刑部·可机器判的那部分）。

把"我觉得还行"换成计数：字数、禁用句式、标点密度、短句成灾、段落均衡、
结尾形态、数字量词清单、对偶密度。语义项（支线、伏笔、OOC、逻辑来源）
机器判不了，输出里单列为「需人工确认」，不假装通过。

规则来自 references/governance/gate-rules.json，可单独改阈值而不动代码。

用法：
    python3 gate_check.py <正文文件> [--min 1300] [--json] [--rules 规则文件]

退出码：0 无 FAIL；2 存在 FAIL；1 读取/参数错误。
"""
import argparse
import json
import os
import re
import statistics
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_RULES = os.path.join(
    os.path.dirname(HERE), "references", "governance", "gate-rules.json"
)

CJK_RE = re.compile(r"[\u4e00-\u9fff\u3400-\u4dbf\u20000-\u2a6df\u2a700-\u2ebef]")
DASH = "——"
QUOTE_OPEN = "“"

DEFAULT = {
    "min_words": 1300,
    "banned_phrases": [
        {"name": "不是X是Y", "pattern": "不是[^。！？\n]{0,18}?[，,]?\\s*(?:而是|却是|偏偏是)", "level": "fail"},
        {"name": "章节编号自指", "pattern": "(?:第[一二三四五六七八九十百零0-9]+[章节]|本章|上一章|下一章|前一章)", "level": "fail"},
        {"name": "AI套话收尾", "pattern": "(?:这一切[，,]?才?刚刚开始|属于他的(?:故事|时代)[，,]?[就才]?此?展开|命运的齿轮|从此[，,]?[他她]的人生|而这[，,]?仅仅是个开始)", "level": "fail"},
        {"name": "空泛总结词", "pattern": "(?:综上所述|总而言之|值得注意的是|不难看出|由此可见|毋庸置疑|值得一提的是|换句话说)", "level": "fail"},
        {"name": "模板连接词", "pattern": "(?:与此同时|首先[，,].{0,40}?其次|一方面.{0,30}?另一方面)", "level": "warn"},
        {"name": "学术黑话", "pattern": "(?:褶皱|拓扑|熵增|范式|锚点|闭环|颗粒度|底层逻辑|元叙事)", "level": "warn"},
        {"name": "过度模糊时间", "pattern": "(?:过了一会儿|没多久|不久之后|不知过了多久)", "level": "warn"},
    ],
    "max_dash_per_para": 1,
    "max_dash_per_1000": 8,
    "max_colon_per_para": 2,
    "max_short_para_run": 5,
    "short_para_chars": 12,
    "min_para_cv": 0.35,
    "ending_ban": "(?:陷入(?:了)?沉思|接下来(?:会发生|该)什么|一切(?:才)?刚刚开始|未来可期|故事还在继续)",
    "ending_min_quotes_para_chars": 80,
    "parallel_min_len": 6,
    "parallel_warn_count": 3,
    "parallel_para_pairs": 3,
    "jargon_per_chapter": 1,
    "max_dialogue_run": 4,
    "max_sequence_starts": 3,
}


def load_rules(path):
    rules = json.loads(json.dumps(DEFAULT))
    if path and os.path.exists(path):
        with open(path, "r", encoding="utf-8") as f:
            rules.update(json.load(f))
    return rules


def extract_body(text):
    """从章节文件里只取正文：去掉章纲、延续契约、伏笔等流程性区块。

    章节库文件的结构是「# 第N章 → 元信息 → ## 章纲 → ## 正文 → ## 本章结束状态 → ## 本章伏笔」，
    闸门只该审正文，否则标题、章纲里的"第一章""本章"会被误判成叙事结构词。
    """
    marker = re.search(r"^##\s*正文\s*$", text, re.M)
    body = text[marker.end():] if marker else text
    cut = re.search(r"^##\s*(?:本章结束状态|本章伏笔|延续契约|章纲|章节备注)", body, re.M)
    if cut:
        body = body[:cut.start()]
    lines = []
    for line in body.splitlines():
        if line.startswith("# ") or line.startswith("> 入库日期"):
            continue
        lines.append(line)
    return "\n".join(lines).strip()


def paragraphs(text):
    return [p.strip() for p in re.split(r"\n\s*\n|\n", text) if p.strip()]


def count_cjk(text):
    return len(CJK_RE.findall(text))


class Report:
    def __init__(self):
        self.items = []

    def add(self, level, name, detail):
        self.items.append({"level": level, "name": name, "detail": detail})

    def count(self, level):
        return sum(1 for i in self.items if i["level"] == level)

    def ok(self):
        return self.count("FAIL") == 0


def check_banned(text, rules, rep, allow_work=False):
    hits = []
    for rule in rules["banned_phrases"]:
        found = re.findall(rule["pattern"], text)
        if found:
            samples = []
            for m in re.finditer(rule["pattern"], text):
                s = text[max(0, m.start() - 6): m.end() + 6].replace("\n", " ")
                samples.append(s)
                if len(samples) >= 3:
                    break
            hits.append((rule, len(found), samples))
    if not hits:
        rep.add("PASS", "禁用句式", "未命中")
        return
    for rule, n, samples in hits:
        level = rule["level"].upper()
        # 章节编号自指：正文全域零容忍。默认一律 FAIL；
        # 只有开了 --allow-work-chapter，且语境明确在聊另一部作品（原作/小说/书里）时才降级为提示。
        if rule["name"] == "章节编号自指":
            contexts = []
            for m in re.finditer(rule["pattern"], text):
                contexts.append(text[max(0, m.start() - 8): m.end() + 10].replace("\n", " "))
            if not contexts:
                rep.add("PASS", "禁用句式·章节编号自指", "未命中")
                continue
            ok_ctx, bad = [], []
            for m in re.finditer(rule["pattern"], text):
                s0 = max(text.rfind(c, 0, m.start()) for c in "。！？\n") + 1
                ends = [text.find(c, m.end()) for c in "。！？\n"]
                ends = [e for e in ends if e != -1]
                s1 = min(ends) if ends else len(text)
                around = text[s0:s1]
                ctx = text[max(0, m.start() - 8): m.end() + 10].replace("\n", " ")
                if allow_work and re.search(r"(?:原作|原著|小说|书里|作品中|这本|番剧|漫画|游戏|设定|剧情|节奏|作者|读者)", around):
                    ok_ctx.append(ctx)
                else:
                    bad.append(ctx)
            if bad:
                rep.add("FAIL", "章节编号自指（人物/叙述知道自己在第几章）", f"{len(bad)} 处，例：{' / '.join(bad[:3])}")
            if ok_ctx:
                rep.add("WARN", "章节编号·疑似原作引用", f"{len(ok_ctx)} 处，人工确认是否在聊另一部作品：{' / '.join(ok_ctx[:2])}")
            continue
        rep.add(level, f"禁用句式·{rule['name']}", f"{n} 处，例：{' / '.join(samples)}")


def check_punctuation(paras, rules, rep, cjk):
    dashes = [(i + 1, p.count(DASH)) for i, p in enumerate(paras) if p.count(DASH) > rules["max_dash_per_para"]]
    if dashes:
        rep.add("WARN", "破折号过密", f"{len(dashes)} 段超 {rules['max_dash_per_para']} 个，如第 {dashes[0][0]} 段 {dashes[0][1]} 个")
    else:
        rep.add("PASS", "破折号密度", "正常")

    total = sum(p.count(DASH) for p in paras)
    per1000 = total * 1000 / max(cjk, 1)
    if per1000 > rules["max_dash_per_1000"]:
        rep.add("WARN", "破折号总量", f"每千字 {per1000:.1f} 个，上限 {rules['max_dash_per_1000']}")
    else:
        rep.add("PASS", "破折号总量", f"每千字 {per1000:.1f} 个")

    colons = [(i + 1, p.count("：")) for i, p in enumerate(paras) if p.count("：") > rules["max_colon_per_para"]]
    if colons:
        rep.add("WARN", "冒号嵌套", f"{len(colons)} 段超 {rules['max_colon_per_para']} 个，如第 {colons[0][0]} 段 {colons[0][1]} 个")
    else:
        rep.add("PASS", "冒号密度", "正常")


def check_short_run(paras, rules, rep):
    run, best, at = 0, 0, 0
    for i, p in enumerate(paras):
        if count_cjk(p) < rules["short_para_chars"]:
            run += 1
            if run > best:
                best, at = run, i - run + 2
        else:
            run = 0
    if best > rules["max_short_para_run"]:
        rep.add("WARN", "短句成灾", f"连续 {best} 个短段（第 {at} 段起），上限 {rules['max_short_para_run']}")
    else:
        rep.add("PASS", "段落节奏", f"最长连续短段 {best}")


def check_para_cv(paras, rules, rep):
    lens = [count_cjk(p) for p in paras if count_cjk(p) > 0]
    if len(lens) < 6:
        rep.add("PASS", "段落均衡", "样本不足，跳过")
        return
    mean = statistics.mean(lens)
    cv = statistics.pstdev(lens) / mean if mean else 0
    if cv < rules["min_para_cv"]:
        rep.add("WARN", "段落过匀", f"段落长度变异系数 {cv:.2f} < {rules['min_para_cv']}，AI 指纹常见")
    else:
        rep.add("PASS", "段落均衡", f"变异系数 {cv:.2f}")


def check_ending(paras, rules, rep, text):
    last = paras[-1] if paras else ""
    if not last:
        rep.add("FAIL", "结尾形态", "正文为空")
        return
    if re.search(rules["ending_ban"], last):
        rep.add("FAIL", "结尾形态", f"命中空泛收尾：{last[:40]}")
    elif len(CJK_RE.findall(last)) > rules["ending_min_quotes_para_chars"] and QUOTE_OPEN not in last:
        rep.add("WARN", "结尾形态", f"末段 {len(last)} 字且无对白，容易写成总结")
    else:
        rep.add("PASS", "结尾形态", "落在具体处")

    # 连续多章同款结尾：需与近章比对，机器只能给出末句原文供人工看
    tail = re.split(r"(?<=[。！？])", last)
    tail = [t for t in tail if t.strip()]
    if tail:
        rep.add("INFO", "末句原文", tail[-1].strip()[:60])


def check_parallel(paras, rules, rep):
    flagged, samples, total_pairs = [], [], 0
    need = rules.get("parallel_para_pairs", 3)
    min_len = rules["parallel_min_len"]
    for i, p in enumerate(paras):
        if QUOTE_OPEN in p:
            continue
        clauses = [c.strip() for c in re.split(r"[，。！？；]", p) if c.strip()]
        pairs = [(a, b) for a, b in zip(clauses, clauses[1:])
                 if len(a) >= min_len and abs(len(a) - len(b)) <= 1]
        total_pairs += len(pairs)
        if len(pairs) >= need:
            flagged.append((i + 1, len(pairs)))
            if len(samples) < 2:
                samples.append(f"第{i+1}段：" + "，".join(pairs[0]))
    if flagged:
        rep.add("WARN", "对偶成瘾", f"{len(flagged)} 段整段靠等长句撑，如 {' / '.join(samples)}")
    else:
        rep.add("PASS", "对偶密度", f"等长相邻分句 {total_pairs} 处，无成段堆叠")


def check_dialogue_pile(paras, rules, rep):
    """短对话堆砌：连续多段都是一句引号对白，中间没有动作/场景（番茄作家课堂官方口径）。

    例外不判：系统面板、念信/读纸条、短信弹幕、喊口号 —— 这些本身长段落、
    或带「】」「：」等非对白标记，天然不会连成一片纯对白短段。
    """
    import re as _re
    limit = rules.get("max_dialogue_run", 4)
    run, best, at = 0, 0, 0
    for i, p in enumerate(paras):
        one_line_dialogue = (
            (QUOTE_OPEN in p or '"' in p)
            and count_cjk(p) <= 30
            and (p.count(QUOTE_OPEN) == 1 or (p.count('"') == 2 and QUOTE_OPEN not in p))
            and not _re.search(r"(?:系统|面板|提示|任务|奖励|【|】|：)", p)
        )
        if one_line_dialogue:
            run += 1
            if run > best:
                best, at = run, i - run + 2
        else:
            run = 0
    if best > limit:
        rep.add("WARN", "短对话堆砌", f"连续 {best} 个单句对白段（第 {at} 段起），上限 {limit}；中间要穿插动作、神态或场景")
    else:
        rep.add("PASS", "短对话节奏", f"最长连续单句对白 {best}")


def check_sequence_starts(paras, rules, rep):
    """流水账连接词：段落以「接着/然后/后来/随后/紧接着」起头，串场式叙述。"""
    import re as _re
    limit = rules.get("max_sequence_starts", 3)
    pat = _re.compile(r"^\s*(?:接着|然后|后来|随后|紧接着|再后来|之后)")
    hits = [(i + 1, p[:12]) for i, p in enumerate(paras) if pat.match(p)]
    if len(hits) > limit:
        samples = " / ".join(f"第{i}段「{t}…」" for i, t in hits[:3])
        rep.add("WARN", "流水账连接词", f"{len(hits)} 段以接着/然后/后来起头（上限 {limit}）：{samples}")
    else:
        rep.add("PASS", "流水账连接词", f"{len(hits)} 段，可接受")


def collect_numbers(text, rep):
    text_nums = re.findall(r"[一二三四五六七八九十百千万两0-9]+(?:个|名|人|字|天|年|月|日|时|分|块|块钱|次|遍|岁|层|楼|页|遍|步|公里|米|斤)", text)
    if not text_nums:
        rep.add("INFO", "数字量词清单", "无")
        return
    uniq = []
    for t in text_nums:
        if t not in uniq:
            uniq.append(t)
    rep.add("INFO", "数字量词清单（需人工核对前后一致）", "、".join(uniq[:15]))


def check_jargon(text, rules, rep):
    terms = ["褶皱", "缝隙", "拓扑", "熵增", "范式", "闭环", "颗粒度", "底层逻辑"]
    n = sum(text.count(t) for t in terms)
    if n > rules["jargon_per_chapter"]:
        rep.add("WARN", "术语堆砌", f"{n} 处（上限 {rules['jargon_per_chapter']}）")
    else:
        rep.add("PASS", "术语堆砌", f"{n} 处")


def main():
    ap = argparse.ArgumentParser(description="交付前机器闸门")
    ap.add_argument("file")
    ap.add_argument("--min", type=int, default=None)
    ap.add_argument("--rules", default=DEFAULT_RULES)
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--whole", action="store_true", help="不抽取正文，整份文件参与检查")
    ap.add_argument("--allow-work-chapter", action="store_true", help="允许人物讨论另一部作品的章节（仍会提示，人工确认）")
    args = ap.parse_args()

    try:
        with open(args.file, "r", encoding="utf-8") as f:
            text = f.read()
    except OSError as exc:
        print(f"读取失败: {exc}", file=sys.stderr)
        return 1

    rules = load_rules(args.rules)
    min_words = args.min or rules["min_words"]
    rep = Report()

    body = text if args.whole else extract_body(text)
    if not body:
        print("正文为空（未找到 ## 正文 或正文为空白）", file=sys.stderr)
        return 1
    cjk = count_cjk(body)
    if cjk < min_words:
        rep.add("FAIL", "字数", f"{cjk} < 下限 {min_words}")
    else:
        rep.add("PASS", "字数", f"{cjk}（下限 {min_words}）")

    paras = paragraphs(body)
    check_banned(body, rules, rep, args.allow_work_chapter)
    check_punctuation(paras, rules, rep, cjk)
    check_short_run(paras, rules, rep)
    check_dialogue_pile(paras, rules, rep)
    check_sequence_starts(paras, rules, rep)
    check_para_cv(paras, rules, rep)
    check_ending(paras, rules, rep, body)
    check_parallel(paras, rules, rep)
    check_jargon(body, rules, rep)
    collect_numbers(body, rep)

    rep.add("MANUAL", "需人工确认", "承接上章钩子 / 章末钩子具体 / 伏笔动作与登记一致 / 角色口吻未漂 / 信息来源有铺垫 / 无重复桥段")

    if args.json:
        print(json.dumps({
            "file": args.file,
            "words": cjk,
            "pass": rep.count("PASS"),
            "warn": rep.count("WARN"),
            "fail": rep.count("FAIL"),
            "items": rep.items,
        }, ensure_ascii=False, indent=2))
    else:
        marks = {"PASS": "✓", "WARN": "!", "FAIL": "✗", "INFO": "·", "MANUAL": "?"}
        for it in rep.items:
            print(f"{marks.get(it['level'], '·')} [{it['level']}] {it['name']}：{it['detail']}")
        print()
        print(f"统计：PASS {rep.count('PASS')} / WARN {rep.count('WARN')} / FAIL {rep.count('FAIL')} ｜ 字数 {cjk}")
        print("进入 Audited 的条件：FAIL=0，且 MANUAL 项逐条过。")

    return 0 if rep.ok() else 2


if __name__ == "__main__":
    sys.exit(main())