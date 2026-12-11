#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""综漫同人创作系统·中文字数实测脚本。

统计规则：
- 中文汉字数（cjk）：Unicode CJK 统一表意文字（\u4e00-\u9fff）及扩展区。
  中文标点、英文单词、数字、空白均不计入。
- 总可见字符数（visible）：去除空白后的全部可见字符数（含标点/英文/数字）。

用法：
    python3 count_words.py <文件路径> [--min N]
      --min N：低于 N 个中文汉字时退出码为 2；未指定时恒为 0。
"""
import argparse
import re
import sys

CJK_RE = re.compile(
    r"[\u4e00-\u9fff\u3400-\u4dbf\u20000-\u2a6df\u2a700-\u2ebef]"
)


def count_cjk(text: str) -> int:
    return len(CJK_RE.findall(text))


def count_visible(text: str) -> int:
    return len(re.sub(r"\s", "", text))


def main() -> int:
    parser = argparse.ArgumentParser(description="统计文本的中文汉字数与总可见字符数")
    parser.add_argument("file", help="待统计的正文文件路径（UTF-8）")
    parser.add_argument("--min", type=int, default=0, help="中文汉字数下限，未达则退出码 2")
    args = parser.parse_args()

    try:
        with open(args.file, "r", encoding="utf-8") as f:
            text = f.read()
    except OSError as exc:
        print(f"读取失败: {exc}", file=sys.stderr)
        return 1

    cjk = count_cjk(text)
    visible = count_visible(text)
    print(f"中文汉字数: {cjk}")
    print(f"总可见字符数: {visible}")

    if args.min and cjk < args.min:
        print(f"未达标：中文汉字数 {cjk} < 下限 {args.min}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
