"""裁出指定印刷页中包含某段文字的横条原图，供人工核对。

用法：
  python tools/probe.py 148 劳人筋骨
  python tools/probe.py 149 记住 --pad 120
"""
import json
import sys
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
PAGES = ROOT / "work" / "pages"
OCR = ROOT / "work" / "ocr"


def main():
    page = int(sys.argv[1])
    query = sys.argv[2]
    pad = 24
    if "--pad" in sys.argv:
        pad = int(sys.argv[sys.argv.index("--pad") + 1])
    pdf = page + 17
    data = json.loads((OCR / f"p-{pdf:03d}.json").read_text(encoding="utf-8"))
    img = Image.open(PAGES / f"p-{pdf:03d}.png").convert("L")
    lines = data["lines"]
    hit = [l for l in lines if query in l["text"]]
    if not hit:
        # 退化：按字逐个找含任一字的行，取最接近的一段
        hit = [l for l in lines if sum(ch in l["text"] for ch in query) >= max(2, len(query) // 2)]
    if not hit:
        print("NOT FOUND")
        return
    y0 = min(l["y0"] for l in hit) - pad
    y1 = max(l["y1"] for l in hit) + pad
    y0 = max(0, y0)
    y1 = min(img.height, y1)
    crop = img.crop((0, y0, img.width, y1))
    scale = 2 if crop.width < 1400 else 1
    if "--scale" in sys.argv:
        scale = float(sys.argv[sys.argv.index("--scale") + 1])
    if scale > 1:
        crop = crop.resize((int(crop.width * scale), int(crop.height * scale)), Image.LANCZOS)
    out = ROOT / "work" / f"probe_p{page}_{abs(hash(query)) % 10000}.png"
    crop.save(out)
    print(out)
    for l in hit:
        print(f'  [{l["score"]:.2f}] {l["text"]}')


if __name__ == "__main__":
    main()
