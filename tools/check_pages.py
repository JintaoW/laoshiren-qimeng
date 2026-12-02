"""页级体检：找出 OCR 漏行、置信度偏低、字数异常的页面。

- 漏行：相邻两行纵向间距明显大于本页正常行距（1.6 倍）
- 低置信：单行置信度 < 阈值
- 字数异常：整页字数偏离全书页均值
"""
import argparse
import json
import statistics
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OCR = ROOT / "work" / "ocr"
HEADER_Y_RATIO = 0.145


def load(p):
    return json.loads(p.read_text(encoding="utf-8"))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("start", type=int)
    ap.add_argument("end", type=int)
    ap.add_argument("--conf", type=float, default=0.90)
    ap.add_argument("--ratio", type=float, default=1.6)
    args = ap.parse_args()

    counts = {}
    pages = []
    for pno in range(args.start, args.end + 1):
        p = OCR / f"p-{pno:03d}.json"
        if not p.exists():
            continue
        d = load(p)
        h = d["height"]
        lines = [L for L in d["lines"] if L["y1"] >= h * HEADER_Y_RATIO]
        lines.sort(key=lambda z: z["y0"])
        counts[pno] = sum(len(L["text"]) for L in lines)
        pages.append((pno, lines, h))
    mean = statistics.mean(counts.values()) if counts else 0

    for pno, lines, h in pages:
        issues = []
        pits = [b["y0"] - a["y0"] for a, b in zip(lines, lines[1:])]
        if pits:
            pitch = statistics.median(pits)
            left = min(L["x0"] for L in lines)
            body_h = statistics.median([L["y1"] - L["y0"] for L in lines if len(L["text"]) >= 8] or [50])
            for a, b in zip(lines, lines[1:]):
                gap = b["y0"] - a["y0"]
                if not pitch or gap <= pitch * args.ratio:
                    continue
                # 排除正常分段：上一行以句末标点收尾，或本行是缩进起段
                if a["text"].endswith(("。", "！", "？", "”", "…”", "：")):
                    continue
                if b["x0"] - left > body_h * 0.5:
                    continue
                # 排除标题页的大字号间隔
                if (a["y1"] - a["y0"]) > body_h * 1.3 or (b["y1"] - b["y0"]) > body_h * 1.3:
                    continue
                issues.append(
                    f"疑似漏行 y={a['y0']:.0f}->{b['y0']:.0f} 间距{gap:.0f}(行距{pitch:.0f})：…{a['text'][-12:]}"
                )
        for L in lines:
            if L["score"] < args.conf:
                issues.append(f"低置信 {L['score']:.2f}：{L['text'][:24]}")
        if mean and (counts[pno] < mean * 0.55 or counts[pno] > mean * 1.45):
            issues.append(f"字数异常：{counts[pno]}（均值{mean:.0f}）")
        if issues:
            print(f"── p{pno:03d}（印刷页 {pno - 17}）")
            for s in issues:
                print("   " + s)


if __name__ == "__main__":
    main()
