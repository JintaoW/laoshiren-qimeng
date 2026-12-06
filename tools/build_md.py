"""把 work/ocr/*.json 结构化为 Markdown。

规则：
- 顶部页眉（页眉线 + 页码）按纵向位置剔除；营销水印按文本模式剔除
- 段落靠「首行缩进」判定；跨页时若下一页首行不缩进且上段无句末标点则续接
- 章标题 / 一、二、 / 1. 2. 三级标题；左右同时内缩的连续行视为引文块
- 每页起始插入 <!-- p印刷页码 --> 隐藏标记
"""
import argparse
import json
import os
import re
from pathlib import Path
from statistics import median

ROOT = Path(__file__).resolve().parent.parent
OCR = ROOT / "work" / "ocr"

# 调试：设 MD_DEBUG_MERGE=1 时打印「缩进行却被并入上一段」的每一处，用于全库核查断段。
DEBUG_MERGE = os.environ.get("MD_DEBUG_MERGE") == "1"

HEADER_Y_RATIO = 0.145
# 页眉文字兜底：个别页扫描偏移使页眉落到 0.15 附近，躲过上面的纵向阈值。
# 只在页面顶部 22% 内按文本模式剔除，正文首行最低在 0.154，不会误伤。
HEADER_TEXT = re.compile(r"^(第[一二三四五六七八九十]+章|老实人启蒙$)")
HEADER_TEXT_Y_RATIO = 0.22
PRINTED_OFFSET = 17
WATERMARK = re.compile(r"微信公众号|老庄日记|微信搜索|免费分享|请勿买卖|仅供学习|学习交流|本文由公众号")
PART_TITLE = re.compile(r"^[上下][：:]\s*(理论篇|应用篇)$")
TERMINAL = "。！？…”』」）.!?：；"
# 段落可以在页末合法收尾的标点；冒号、分号、逗号结尾一律视为未完，需跨页续接
CROSS_STOP = "。！？…”』」）.!?"
CH_RE = re.compile(r"^第[一二三四五六七八九十百]+章")
SEC_RE = re.compile(r"^[一二三四五六七八九十]+、")
SUB_RE = re.compile(r"^\d{1,2}[.、]\s*\S")
# 列举项起始：圈号、阿拉伯编号、第X，、其X，、首先/其次/再次/最后。
# 原书每个列举项独立成段（首行缩进两字），但引导句常以冒号收尾，而冒号不在
# CROSS_STOP 内，prev_open 会把它并进上一段。见 AGENTS.md 第九节。
ITEM_RE = re.compile(
    r"^([①②③④⑤⑥⑦⑧⑨⑩⑪⑫⑬⑭⑮⑯⑰⑱⑲⑳]|\d{1,2}[.、]"
    r"|第[一二三四五六七八九十]+，|其[一二三四五六七八九十]+，"
    r"|首先，|其次，|再次，|最后，)"
)
# 页内断段：本行缩进，且上段以这些标点收尾，才算新段。冒号、分号也在内——
# 原书常用冒号引出下一段（引导句、对话提示语），而 CROSS_STOP 不含它们。
PARA_STOP = "。！？…”』」）.!?：；"
PUNCT_MAP = {",": "，", ";": "；", ":": "：", "!": "！", "?": "？"}


_LINE_FIXES = None


def line_fixes():
    """行级订正：OCR 把整行读成乱码时，先把该行文字改回来，再判段落。

    与 fixes.json 的区别：fixes.json 作用在渲染后的文本上，改得动字，改不动
    分段；这里作用在 OCR 行上，段落判定的依据（行末标点、首行缩进）随之正确。
    """
    global _LINE_FIXES
    if _LINE_FIXES is None:
        p = ROOT / "work" / "line_fixes.json"
        _LINE_FIXES = json.loads(p.read_text(encoding="utf-8")) if p.exists() else []
    return _LINE_FIXES


def load(page: int):
    p = OCR / f"p-{page:03d}.json"
    if not p.exists():
        return None
    doc = json.loads(p.read_text(encoding="utf-8"))
    for fx in line_fixes():
        if fx["page"] != page:
            continue
        for L in doc["lines"]:
            if fx["from"] in L["text"]:
                L["text"] = L["text"].replace(fx["from"], fx["to"])
    return doc


def norm_text(s: str) -> str:
    s = s.strip()
    if re.search(r"[\u4e00-\u9fff]", s):
        s = "".join(PUNCT_MAP.get(ch, ch) for ch in s)
        s = s.replace("(", "（").replace(")", "）")
        s = re.sub(r"(?<=[\u4e00-\u9fff，。；：！？、“”‘’（）])\s+(?=[\u4e00-\u9fff])", "", s)
    return s


def clean_lines(doc):
    h = doc["height"]
    w = doc["width"]
    out = []
    for L in doc["lines"]:
        t = norm_text(L["text"])
        if (
            not t
            or L["y1"] < h * HEADER_Y_RATIO
            or WATERMARK.search(t)
            or PART_TITLE.match(t)
            or (L["y1"] < h * HEADER_TEXT_Y_RATIO and HEADER_TEXT.match(t))
        ):
            continue
        # 页眉区漏网的孤立页码（奇偶页左右位置不同，只按纵向位置判断）
        if re.fullmatch(r"\d{1,4}", t) and L["y1"] < h * 0.2:
            continue
        out.append({**L, "text": t, "h": L["y1"] - L["y0"]})
    # 同一物理行内的多段文字按 x 排序，避免「第三章」与章名颠倒
    out.sort(key=lambda z: (z["y0"], z["x0"]))
    # 行高远小于正文的碎行是扫描污点（如「2#」「9」「21∴4」），先剔除，
    # 否则会被当成独立文字并入正文。判据：高度不足正文 55%，且不含汉字、不超过 3 字。
    hs = [z["h"] for z in out if len(z["text"]) >= 6]
    body = median(hs) if hs else 50
    out = [
        z
        for z in out
        if not (
            z["h"] < body * 0.55
            and len(z["text"]) <= 3
            and not re.search(r"[\u4e00-\u9fff]", z["text"])
        )
    ]
    tol = body * 0.5
    out.sort(key=lambda z: (round(z["y0"] / tol), z["x0"]))
    return out


def page_metrics(lines):
    left = min(L["x0"] for L in lines)
    right = max(L["x1"] for L in lines)
    cw = median([(L["x1"] - L["x0"]) / max(len(L["text"]), 1) for L in lines]) or 50
    return left, right, cw


def parse_page(pno, doc):
    """返回该页的块列表：[{kind, text, page, indent, big}]"""
    lines = clean_lines(doc)
    if not lines:
        return []
    left, right, cw = page_metrics(lines)
    body_h = median([L["h"] for L in lines if len(L["text"]) >= 8] or [50])
    blocks = []
    i = 0
    while i < len(lines):
        L = lines[i]
        t = L["text"]
        big = L["h"] > body_h * 1.2 and len(t) >= 2

        if CH_RE.match(t) and big:
            parts, j = [t], i + 1
            while j < len(lines) and lines[j]["h"] > body_h * 1.15 and lines[j]["y0"] - lines[j - 1]["y1"] < body_h * 1.5:
                parts.append(lines[j]["text"])
                j += 1
            # 「第X章」后固定用全角空格，其余部分（章名可能被 OCR 拆成多行）直接相接。
            # 不能按 parts 逐个 join：有的页把「第七章我们是否应该」排成一行。
            head = CH_RE.match(parts[0]).group(0)
            rest = parts[0][len(head):] + "".join(parts[1:])
            blocks.append({"kind": "h1", "text": head + "\u3000" + rest, "page": pno})
            i = j
            continue

        # 二级标题：靠序号前缀 + 相对缩进，或字号明显大于正文（整页缩进排版时前者失效）
        if SEC_RE.match(t) and len(t) <= 24 and (
            L["x0"] > left + cw * 0.8 or L["h"] > body_h * 1.15
        ):
            parts, j = [t], i + 1
            while j < len(lines) and lines[j]["h"] > body_h * 1.1 and lines[j]["x0"] <= left + cw * 1.2:
                parts.append(lines[j]["text"])
                j += 1
            blocks.append({"kind": "h2", "text": "".join(parts), "page": pno})
            i = j
            continue

        # 三级标题：短行、折行标题，或与下一行间距明显大于正文行距（原书标题多留白）
        if SUB_RE.match(t) and not t.endswith(("。", "；")) and L["h"] <= body_h * 1.25 and len(t) <= 40:
            short_line = L["x1"] < right - cw * 1.8
            spaced = i + 1 < len(lines) and (lines[i + 1]["y0"] - L["y0"]) > body_h * 1.6
            cont = (
                i + 1 < len(lines)
                and len(lines[i + 1]["text"]) <= 12
                and abs(lines[i + 1]["h"] - L["h"]) < body_h * 0.3
                and not re.match(r"^[。，；：、！？”]", lines[i + 1]["text"])
                and not lines[i + 1]["text"].endswith("。")
            )
            if short_line or cont or spaced:
                parts, j = [t], i + 1
                while (
                    j < len(lines)
                    and abs(lines[j]["h"] - L["h"]) < body_h * 0.3
                    and lines[j]["y0"] - lines[j - 1]["y0"] < body_h * 1.7
                    and len(lines[j]["text"]) <= 20
                    and not re.match(r"^[。，；：、！？”]", lines[j]["text"])
                    and not lines[j]["text"].endswith("。")
                ):
                    parts.append(lines[j]["text"])
                    j += 1
                blocks.append({"kind": "h3", "text": "".join(parts), "page": pno})
                i = j
                continue

        # 引文块：连续行均左右内缩
        if L["x0"] > left + cw * 1.6 and L["x1"] < right - cw * 1.2:
            seg, j = [t], i + 1
            while (
                j < len(lines)
                and lines[j]["x0"] > left + cw * 0.8
                and lines[j]["x1"] < right - cw * 0.8
                and not (SUB_RE.match(lines[j]["text"]) and lines[j]["h"] > body_h * 1.05)
            ):
                seg.append(lines[j]["text"])
                j += 1
            # 块已成，再核真伪。原书的短对白（第二章「你的梅剧团在哪里？」「在北平。」
            # 「酒井哑然了。」）每行都是新段首行、缩进两字、行本身很短，几何上与
            # 左右内缩的引文块一模一样，曾因此被误判成提要块、PDF 里变成楷体。
            # 三条硬证据，占一条才算引文块：
            #   1) 首行缩进超过三字——整块内缩两字再加首行缩进两字；
            #   2) 所有行都缩进超过三字——居中排的诗；
            #   3) 至少一行排到右边距两字以内——说明右内缩是版心留白，不是行短。
            lead_deep = L["x0"] - left > cw * 3.0
            span = range(i, j)
            all_deep = all(lines[k]["x0"] - left > cw * 3.0 for k in span)
            full_row = any(lines[k]["x1"] > right - cw * 2.0 for k in span)
            if len(seg) >= 3 and (lead_deep or all_deep or full_row) or (
                lead_deep and len(seg) == 2
            ):
                blocks.append({"kind": "bq", "text": "".join(seg), "page": pno})
                i = j
                continue

        indent = L["x0"] - left > cw * 0.8
        # 页内合并：只有「本行缩进 + 上段已用标点收尾」才是新段，其余一律续行。
        # 例外一：「数字.」编号项一律另起。引导句常以冒号收尾，冒号不在
        # CROSS_STOP 内，页内沿用会把「1.」并进引导句，后面的「2.」
        # 「3.」再被 Markdown 当成有序列表重置编号。见 AGENTS.md 第八节。
        # 例外二：任何缩进的列举项（①、第一，、首先，）同样另起，见第九节。
        # 例外三：缩进且上段已用标点收尾，是原书的新段起点。上段以字收尾
        # （如「犹」被换行劈开）则仍视为续行，不能断。
        # 例外四（2026-12-04 补）：OCR 常把行末句号吞掉，上一行于是「以字收尾」，
        # 下一行明明缩进两字却被迫并入（第二章「还有些老实人」、第七章「不认识。」）。
        # 故：缩进深度超过 1.6 字、且上一行本身不缩进时，判为新段——真正的续行
        # 是接排顶格的，不会缩进两字；而引文块内各行都缩进，上一行也缩进，不受此条影响。
        deep = L["x0"] - left > cw * 1.6
        prev_line_indent = i > 0 and (lines[i - 1]["x0"] - left > cw * 0.8)
        item_break = indent and ITEM_RE.match(t)
        prev_closed = bool(blocks) and blocks[-1]["text"].endswith(tuple(PARA_STOP))
        new_para = indent and (prev_closed or (deep and not prev_line_indent))
        if DEBUG_MERGE and indent and blocks and not prev_closed and not new_para and blocks[-1]["kind"] == "p":
            print(f"[页内并入] p{pno} 缩进行并入上段：{t[:26]}")
        if (
            blocks
            and blocks[-1]["kind"] == "p"
            and not SUB_RE.match(t)
            and not item_break
            and not new_para
        ):
            blocks[-1]["text"] += t
        else:
            blocks.append({"kind": "p", "text": t, "page": pno, "indent": indent})
        i += 1
    return blocks


def build(pages):
    out = []
    for pno in pages:
        doc = load(pno)
        if doc is None:
            continue
        blocks = parse_page(pno, doc)
        if not blocks:
            continue
        # 跨页续接：判据只有一条——下页首行有没有缩进。
        # 不能用「上页末段是否以句末标点收尾」：段落可以在句子中间翻页，
        # 页脚那句带句号，下页仍顶格接排，仍是同一段（第一章「因此，它代表了
        # 一种正义」即此类，2026-12-03 由用户指出）。
        # 一页开头可能连续多块都属于上页未完成的段落，需循环合并
        if out:
            prev = out[-1]
            while blocks:
                first = blocks[0]
                if prev["kind"] not in ("p", "bq") or first["kind"] not in ("p", "bq"):
                    break
                # 本页首行缩进，且上段以标点收尾 → 新段起点。
                # 首行缩进、上段却以字收尾（如「的消极情绪。」「口托辞法。」）
                # 是原书跨页把续行也缩进了，仍属同段。见第九节。
                if first.get("indent") and prev["text"].endswith(tuple(PARA_STOP)):
                    break
                if DEBUG_MERGE and first.get("indent"):
                    print(f"[跨页并入] p{pno} 缩进首行并入上段：{first['text'][:26]}")
                # 「数字.」编号项不跨页并入上一段：引导句常以冒号收尾，
                # 否则「1.」会被吞进上一页末段。见 AGENTS.md 第八节。
                # 圈号与「第一，」同理，见第九节。
                if SUB_RE.match(first["text"]) or ITEM_RE.match(first["text"]):
                    break
                # 跨页合并时段落里要留页码标记，否则页码序列断号（lint 会报跳号）。
                # 标记是 HTML 注释，正文与 PDF 均不显示。
                lastpage = prev.get("_lastpage", prev.get("page"))
                if first["page"] != lastpage:
                    prev["text"] += f"<!-- p{first['page'] - PRINTED_OFFSET} -->"
                    prev["_lastpage"] = first["page"]
                prev["text"] += first["text"]
                if first["kind"] == "bq":
                    prev["kind"] = "bq"
                blocks = blocks[1:]
            if not blocks:
                # 整页内容都并入上一页末段时，页码标记不能丢
                prev["page_end"] = pno
        if blocks:
            blocks[0]["page_start"] = True
        out.extend(blocks)

    # 章首、节首的第一段一律是提要。原书这一类段落用楷体排，与正文不同体；
    # 但它不一定左右内缩——第三章首页的章提要、「一、耿介型」的节提要都齐版心排，
    # 几何上与正文没有差别，靠缩进判不出来，只能靠「紧随 h1/h2」这个结构位置。
    # 见 AGENTS 第十一节。全书 59 个 h1/h2 首段逐一核过原图，均为楷体提要。
    for i, b in enumerate(out):
        if b["kind"] in ("h1", "h2") and i + 1 < len(out) and out[i + 1]["kind"] == "p":
            out[i + 1]["kind"] = "bq"
    return out


def render(blocks, title):
    lines = [f"# {title}", ""]
    pending_page = None
    for b in blocks:
        k, t = b["kind"], b["text"]
        if k == "h1":
            # 章标题不输出正文，其页码标记顺延到下一个块
            if b.get("page_start"):
                pending_page = b["page"]
            continue
        if b.get("page_start") or pending_page:
            pno = b["page"] if b.get("page_start") else pending_page
            pending_page = None
            lines.append(f"<!-- p{pno - PRINTED_OFFSET} -->")
        if k == "h1":
            continue  # 章标题由文件标题承担
        elif k == "h2":
            lines += ["", f"## {t}", ""]
        elif k == "h3":
            lines += ["", f"### {t}", ""]
        elif k == "bq":
            # 章首提要直接接在页标记后面，与正文页的写法一致；否则标记与提要
            # 之间会多出一个空行，读源码时看着像漏了一层结构。
            if not (lines and lines[-1].startswith("<!-- p")):
                lines.append("")
            lines += [f"> {t}", ""]
        else:
            lines += [t, ""]
        if b.get("page_end"):
            lines.append(f"<!-- p{b['page_end'] - PRINTED_OFFSET} -->")
            lines.append("")
    return "\n".join(lines).replace("\n\n\n", "\n\n")


def apply_fixes(text: str, quiet: bool = False) -> str:
    """应用 work/fixes.json 中人工核对过的订正（OCR 错误，非原书排版疑误）。"""
    p = ROOT / "work" / "fixes.json"
    if not p.exists():
        return text
    for item in json.loads(p.read_text(encoding="utf-8")):
        old, new = item["from"], item["to"]
        if old in text:
            text = text.replace(old, new)
        elif not quiet:
            print(f"[warn] 订正未命中：{old[:20]}")
    return text


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("start", type=int)
    ap.add_argument("end", type=int)
    ap.add_argument("--out", required=True)
    ap.add_argument("--title", default="")
    args = ap.parse_args()
    blocks = build(range(args.start, args.end + 1))
    h1 = next((b["text"] for b in blocks if b["kind"] == "h1"), args.title)
    text = render(blocks, args.title or h1)
    text = apply_fixes(text)
    Path(args.out).write_text(text, encoding="utf-8")
    print(f"{args.out}: {len(text)} 字，{len(blocks)} 块，标题「{args.title or h1}」")


if __name__ == "__main__":
    main()
