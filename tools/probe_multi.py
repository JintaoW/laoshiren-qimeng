"""把同一页的多处疑点裁图纵向拼成一张，便于一次核对。

用法：python tools/probe_multi.py 179 "有架子" "它确隐"
"""
import json
import sys
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
PAGES = ROOT / "work" / "pages"
OCR = ROOT / "work" / "ocr"


def main():
    page = int(sys.argv[1])
    queries = sys.argv[2:]
    pdf = page + 17
    data = json.loads((OCR / f"p-{pdf:03d}.json").read_text(encoding="utf-8"))
    img = Image.open(PAGES / f"p-{pdf:03d}.png").convert("L")
    crops = []
    for q in queries:
        hit = [l for l in data["lines"] if q in l["text"]]
        if not hit:
            print(f"MISS {q}")
            continue
        y0 = max(0, min(l["y0"] for l in hit) - 18)
        y1 = min(img.height, max(l["y1"] for l in hit) + 18)
        crops.append((q, img.crop((0, y0, img.width, y1))))
    if not crops:
        return
    w = max(c.width for _, c in crops) * 2
    total = sum(c.height * 2 + 46 for _, c in crops)
    out = Image.new("L", (w, total), 255)
    d = ImageDraw.Draw(out)
    y = 0
    for q, c in crops:
        d.text((8, y + 6), q, fill=0)
        y += 24
        out.paste(c.resize((c.width * 2, c.height * 2), Image.LANCZOS), (0, y))
        y += c.height * 2 + 22
    p = ROOT / "work" / f"probe_m_p{page}.png"
    out.save(p)
    print(p)


if __name__ == "__main__":
    main()
