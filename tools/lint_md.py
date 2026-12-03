"""章级机检：在 AI 通读前先扫一遍可自动判定的问题。

用法：.venv/Scripts/python.exe tools/lint_md.py docs/ch01.md
"""
import re
import sys
from pathlib import Path

CJK = r"\u4e00-\u9fff"
CN_PUNCT = "，。、；：？！“”‘’（）《》〈〉…—·"


def strip_comments(s: str) -> str:
    """去掉行内页码标记，否则跨页合并后的段落会被误判为含西文符号。"""
    return re.sub(r"<!--.*?-->", "", s)


def check(path: Path):
    text = path.read_text(encoding="utf-8")
    lines = text.split("\n")
    issues = []

    # 1 段落未以句末标点收尾（以冒号收尾的引导句不算）
    for i, l in enumerate(lines, 1):
        if not l.strip() or l.startswith(("#", "<!--", "|", "```")):
            continue
        t = strip_comments(l.lstrip("> ")).rstrip()
        if re.match(r"^(\d{1,2}[.、]|[一二三四五六七八九十]+、)", t):
            continue  # 标题行本来就不以句号收尾
        if t and len(t) > 8 and t[-1] not in "。！？…”』」）.!?：":
            issues.append((i, "未收尾", t[-30:]))

    # 2 中文语境里的半角标点
    pat = re.compile(rf"[{CJK}][,;:!?()]|[,;:!?()][{CJK}]")
    for i, l in enumerate(lines, 1):
        if l.startswith("<!--"):
            continue
        for m in pat.finditer(strip_comments(l)):
            issues.append((i, "半角标点", l[max(0, m.start() - 10):m.start() + 12]))

    # 3 西文符号混入
    for i, l in enumerate(lines, 1):
        if l.startswith("<!--"):
            continue
        for m in re.finditer(r'\.\.\.|--|(?<![A-Za-z])"|"(?![A-Za-z])', strip_comments(l)):
            issues.append((i, "西文符号", l[max(0, m.start() - 10):m.start() + 12]))

    # 4 引号配对
    for a, b, name in [("“", "”", "双引号"), ("‘", "’", "单引号"), ("《", "》", "书名号")]:
        if text.count(a) != text.count(b):
            issues.append((0, name, f"{a}={text.count(a)} {b}={text.count(b)}"))

    # 5 页码标记连续性
    pages = [int(m) for m in re.findall(r"<!-- p(\d+) -->", text)]
    for a, b in zip(pages, pages[1:]):
        if b != a + 1:
            issues.append((0, "页码跳号", f"p{a} -> p{b}"))

    # 6 超长段（可能漏了分段）
    for i, l in enumerate(lines, 1):
        t = l.lstrip("> ")
        if len(t) > 900 and not l.startswith(("#", "<!--")):
            issues.append((i, "超长段", f"{len(t)} 字：{t[:24]}"))

    # 7 虚词叠用（OCR 常见「的的」「是是」，实词叠用如「往往」不算）
    for i, l in enumerate(lines, 1):
        for m in re.finditer(r"(的的|了了|是是|在在|和和|与与|或或|就就|也也|不不|把把|被被)", strip_comments(l)):
            issues.append((i, "虚词叠用", l[max(0, m.start() - 10):m.start() + 10]))

    # 8 标题序号连续性
    def seq(kind, pat):
        got = [re.match(pat, l).group(1) for l in lines if re.match(pat, l)]
        return got

    print(f"== {path}  {len(text)} 字，{len(lines)} 行")
    if not issues:
        print("机检通过，无需人工复核项")
        return 0
    order = {"页码跳号": 0, "双引号": 0, "单引号": 0, "书名号": 0}
    issues.sort(key=lambda x: (order.get(x[1], 1), x[0]))
    for ln, kind, detail in issues:
        print(f"  L{ln:<5} [{kind}] {detail}")
    print(f"共 {len(issues)} 条")
    return len(issues)


if __name__ == "__main__":
    total = sum(check(Path(p)) for p in sys.argv[1:])
    sys.exit(1 if total else 0)
