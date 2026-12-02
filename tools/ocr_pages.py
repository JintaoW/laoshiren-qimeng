"""逐页 OCR：work/pages/*.png -> work/ocr/*.json（保留行坐标与置信度）。"""
import json
import sys
import time
from pathlib import Path

from PIL import Image
from rapidocr import RapidOCR

ROOT = Path(__file__).resolve().parent.parent
PAGES = ROOT / "work" / "pages"
OUT = ROOT / "work" / "ocr"


def main() -> None:
    start = int(sys.argv[1])
    end = int(sys.argv[2])
    OUT.mkdir(parents=True, exist_ok=True)
    engine = RapidOCR()
    done = 0
    for pno in range(start, end + 1):
        img_path = PAGES / f"p-{pno:03d}.png"
        if not img_path.exists():
            print(f"[skip] {img_path.name} 不存在")
            continue
        dst = OUT / f"p-{pno:03d}.json"
        if dst.exists():
            continue
        t0 = time.time()
        res = engine(str(img_path))
        w, h = Image.open(img_path).size
        lines = []
        boxes = [] if res.boxes is None else res.boxes
        texts = [] if res.txts is None else res.txts
        scores = [] if res.scores is None else res.scores
        for box, text, score in zip(boxes, texts, scores):
            xs = [float(p[0]) for p in box]
            ys = [float(p[1]) for p in box]
            lines.append(
                {
                    "x0": round(min(xs), 1),
                    "y0": round(min(ys), 1),
                    "x1": round(max(xs), 1),
                    "y1": round(max(ys), 1),
                    "text": text,
                    "score": round(float(score), 4),
                }
            )
        dst.write_text(
            json.dumps(
                {"page": pno, "width": w, "height": h, "lines": lines},
                ensure_ascii=False,
                indent=1,
            ),
            encoding="utf-8",
        )
        done += 1
        print(f"p{pno:03d} {len(lines):2d}行 {time.time() - t0:.1f}s", flush=True)
    print(f"完成 {done} 页")


if __name__ == "__main__":
    main()
