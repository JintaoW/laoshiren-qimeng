"""按章节批量生成 docs/*.md。

章节范围以原书目录为准：PDF 页 = 印刷页 + 17。

序言（docs/preface.md）含手写 HTML 版式，不由本脚本生成，故不在章表内。
第五章只到 PDF 183 页（印刷 166 页）：PDF 184 起是下篇开篇，归 docs/part2/index.md。
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_md as B  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent

CHAPTERS = [
    ("ch01", 20, 47, "第一章　老实人的四大心理特征"),
    ("ch02", 48, 91, "第二章　老实人的五大行为表现"),
    ("ch03", 92, 117, "第三章　老实人的三种类型"),
    ("ch04", 118, 159, "第四章　老实人为什么常常吃不开"),
    ("ch05", 160, 183, "第五章　老实人不该放弃的优势"),
    ("ch06", 185, 213, "第六章　怎样理解与领导接近"),
    ("ch07", 214, 235, "第七章　我们是否应该百分之百地说实话"),
    ("ch08", 236, 264, "第八章　怎样理解“拉关系”"),
    ("ch09", 265, 291, "第九章　怎样理解夸奖别人"),
    ("ch10", 292, 323, "第十章　怎样学会强硬"),
    ("ch11", 324, 353, "第十一章　怎样理解掩饰自己"),
    ("ch12", 354, 384, "第十二章　怎样理解表现自己"),
]


def main(only: str | None = None):
    for slug, start, end, title in CHAPTERS:
        if only and slug != only:
            continue
        blocks = B.build(range(start, end + 1))
        text = B.render(blocks, title)
        text = B.apply_fixes(text, quiet=True)
        dst = ROOT / "docs" / f"{slug}.md"
        dst.write_text(text, encoding="utf-8")
        h2 = sum(1 for b in blocks if b["kind"] == "h2")
        h3 = sum(1 for b in blocks if b["kind"] == "h3")
        bq = sum(1 for b in blocks if b["kind"] == "bq")
        print(f"{slug:8s} {start:3d}-{end:3d}  {len(text):6d} 字  h2={h2:2d} h3={h3:2d} 引文={bq:2d}")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else None)
