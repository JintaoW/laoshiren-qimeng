"""可复现校验：从 OCR 重新结构化 12 章，与 docs/ 逐字节比对。

用法：.venv/Scripts/python.exe tools/check_repro.py

docs/chNN.md 是脚本产物，不是手稿。凡改正文，只能走两条路：
  1. OCR 错字 → 写进 work/fixes.json，由 apply_fixes() 应用；
  2. 结构化规则错 → 改 build_md.py。
直接手改 docs/ 会让成品与脚本脱钩，下次重生成就丢，本脚本就是用来拦住这种漂移的。

依赖 work/（原图与 OCR，不在版本库内），干净克隆上跑不了。
"""
import difflib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import build_md as B

# (章名, 起始 PDF 页, 结束 PDF 页)
SPECS = [
    ("ch01", 20, 47), ("ch02", 48, 91), ("ch03", 92, 117), ("ch04", 118, 159),
    ("ch05", 160, 183), ("ch06", 185, 213), ("ch07", 214, 235), ("ch08", 236, 264),
    ("ch09", 265, 291), ("ch10", 292, 323), ("ch11", 324, 353), ("ch12", 354, 384),
]


def build_chapter(name: str, start: int, end: int) -> str:
    blocks = B.build(range(start, end + 1))
    h1 = next((b["text"] for b in blocks if b["kind"] == "h1"), "")
    return B.apply_fixes(B.render(blocks, h1), quiet=True)


def main() -> int:
    bad = 0
    for name, start, end in SPECS:
        path = B.ROOT / "docs" / f"{name}.md"
        want = path.read_text(encoding="utf-8")
        got = build_chapter(name, start, end)
        if got == want:
            print(f"{name}  一致")
            continue
        bad += 1
        print(f"{name}  不一致：")
        diff = list(
            difflib.unified_diff(
                want.split("\n"), got.split("\n"), fromfile="docs", tofile="脚本", lineterm="", n=0
            )
        )
        for line in [x for x in diff if x[:1] in "+-" and not x.startswith(("+++", "---"))][:8]:
            print(f"    {line[:120]}")
    print(f"\n{len(SPECS) - bad}/{len(SPECS)} 章可复现")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
