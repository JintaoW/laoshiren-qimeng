"""生成离线阅读版：把所有章节渲染成单一 HTML，再经 Edge 无头浏览器打印为 PDF。

用法：
    python tools/build_pdf.py            # 只生成 work/print.html
    python tools/build_pdf.py --pdf      # 再打印成 PDF（带页脚页码）

版式：ISO B5（176×250mm），正文仿宋，提要引文楷体，标题黑体；封面 → 版权页 → 目次 → 序言 → 正文。
页脚页码由 Chromium 打印模板生成，只印在正文段，第一章首页为第 1 页；
封面、版权页、目次、序言均不编页码，合书后按正文页码装订。
页码注释 <!-- pXXX --> 保留在 HTML 里，浏览器不渲染，PDF 中不可见。
"""
import base64
import json
import re
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

import markdown

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"
WORK = ROOT / "work"
EDGE = Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe")

PARTS = [
    (None, None, [("preface", "序言　我们是认真的")]),
    ("上篇　理论篇", "part1", [
        ("ch01", "第一章　老实人的四大心理特征"),
        ("ch02", "第二章　老实人的五大行为表现"),
        ("ch03", "第三章　老实人的三种类型"),
        ("ch04", "第四章　老实人为什么常常吃不开"),
        ("ch05", "第五章　老实人不该放弃的优势"),
    ]),
    ("下篇　应用篇", "part2", [
        ("ch06", "第六章　怎样理解与领导接近"),
        ("ch07", "第七章　我们是否应该百分之百地说实话"),
        ("ch08", "第八章　怎样理解“拉关系”"),
        ("ch09", "第九章　怎样理解夸奖别人"),
        ("ch10", "第十章　怎样学会强硬"),
        ("ch11", "第十一章　怎样理解掩饰自己"),
        ("ch12", "第十二章　怎样理解表现自己"),
    ]),
]

APPENDIX = ("errata", "附录　整理勘误")

# 章末只剩一两行、独占一页的章，轻微压缩行距把尾巴收回上一页。
# 视觉上 1.64 与全书 1.68 的差别不可辨，但每页可多容半行，全章累计足够。
# 11pt 后重新实测：ch04 末页原只剩两行，压到 1.64 后整章由 31 页收到 30 页、
# 末页 14 行；ch11 末页 31 行本就占满，不再需要。此值随字号走，改字号必须重测。
TIGHT = {"ch04"}

EXTS = ["attr_list", "md_in_html", "tables", "admonition", "toc"]

CSS = """
/* 奇偶页镜像：内侧（装订侧）23mm，外侧 19mm，版心仍为 134mm */
@page { size: 176mm 250mm; margin: 20mm 19mm 20mm 23mm; }
@page :left { margin-left: 19mm; margin-right: 23mm; }
* { box-sizing: border-box; }
body {
  font-family: "FangSong", "STFangsong", "仿宋", serif;
  font-size: 11pt; line-height: 1.68; color: #000; margin: 0;
  text-align: justify; text-justify: inter-ideograph;
}
/* ---------- 封面 ---------- */
.cover {
  page-break-after: always; text-align: center;
  height: 210mm; display: flex; flex-direction: column;
}
.cover .head { padding-top: 38mm; }
.cover .title {
  font-family: "SimHei", "Heiti SC", sans-serif; font-size: 34pt;
  letter-spacing: 7pt; margin-bottom: 8mm;
}
.cover .sub { font-size: 13pt; letter-spacing: 2pt; color: #333; }
.cover .sub .lat { letter-spacing: 0; }
.cover .mid { margin-top: 52mm; font-size: 12.5pt; line-height: 2.4; color: #111; }
.cover .pub {
  margin-top: auto; padding-bottom: 6mm;
  font-family: "SimHei", "Heiti SC", sans-serif;
  font-size: 13pt; letter-spacing: 3pt;
}
/* ---------- 版权页 ---------- */
.copyright {
  page-break-after: auto; padding-top: 7mm;
  font-size: 10.5pt; line-height: 1.9;
}
.copyright .crtitle {
  font-family: "SimHei", sans-serif; font-size: 18pt; text-align: center;
  letter-spacing: 2pt; margin: 0 0 5mm;
}
.copyright .cip {
  font-size: 9pt; line-height: 1.7; color: #555;
  margin-bottom: 5mm; padding-bottom: 1.5mm; border-bottom: 0.4pt solid #ccc;
}
.copyright table.credits { border: none; width: 100%; margin: 0; }
.copyright table.credits td {
  border: none; padding: 0.06em 0; font-size: 10pt;
  line-height: 1.6; vertical-align: top;
}
.copyright table.credits td.k {
  box-sizing: content-box; padding-right: 0.6em;
  white-space: pre; color: #000;
}
.copyright table.credits td.v { padding-left: 0; }
.copyright .legal {
  display: flex; justify-content: space-between;
  font-size: 9pt; margin-top: 5.5mm; padding-top: 2.5mm;
  border-top: 0.5pt solid #999;
}
.copyright .colophon {
  margin-top: 3mm; font-size: 9pt; color: #555; line-height: 1.85;
  text-align: justify;
}
/* ---------- 目次 ---------- */
.toc { page-break-after: always; padding-top: 6mm; }
.toc h1 {
  font-family: "SimHei", sans-serif; font-size: 18pt; text-align: center;
  margin: 0 0 10mm; letter-spacing: 5pt;
  padding-top: 0; page-break-before: avoid; page-break-after: avoid;
}
.toc ul { list-style: none; padding: 0; margin: 0; }
.toc li { margin: 0.14em 0; font-size: 11pt; line-height: 1.45; }
.toc li.lv1 { margin-top: 0.42em; display: flex; align-items: baseline; }
.toc li.lv1 .tt { font-family: "SimHei", sans-serif; }
.toc li.lv1 a { font-family: "SimHei", sans-serif; }
.toc li.lv1 .dots, .toc li.lv2 .dots {
  flex: 1 1 auto; margin: 0 0.3em 0 0.45em; border-bottom: 0.6pt dotted #aaa;
  position: relative; top: -0.22em;
}
.toc li.lv1 .pn { font-family: "SimSun", serif; font-size: 10pt; }
.toc li.lv2 {
  padding-left: 2.2em; font-size: 10.2pt; color: #333;
  display: flex; align-items: baseline; margin-top: 0.04em; line-height: 1.4;
}
.toc li.lv2 .dots { border-bottom-color: #c4c4c4; margin-left: 0.4em; }
.toc li.lv2 .pn { font-family: "SimSun", serif; font-size: 9.5pt; color: #444; }
.toc li.part {
  font-family: "SimHei", sans-serif; font-size: 11.5pt; letter-spacing: 1pt;
  margin: 0.95em 0 0.4em; color: #000;
}
.toc a { color: inherit; text-decoration: none; }
/* ---------- 正文 ---------- */
h1 {
  font-family: "SimHei", "Heiti SC", sans-serif; font-size: 24pt;
  text-align: center; margin: 0 0 11mm; padding-top: 14mm;
  letter-spacing: 2.5pt; page-break-before: always; page-break-after: avoid;
}
h2 {
  font-family: "SimHei", sans-serif; font-size: 14.5pt;
  margin: 1.6em 0 0.6em; page-break-after: avoid; letter-spacing: 0.5pt;
}
h3 {
  font-family: "SimHei", sans-serif; font-size: 12pt;
  margin: 1.25em 0 0.45em; page-break-after: avoid;
}
p { text-indent: 2em; margin: 0.28em 0; orphans: 2; widows: 2; }
/* 补白页：让篇／章／附录从奇数页（右页）起排，供双面打印装订。
   Chromium 不认 break-before: right，只能自己塞一张整页空块：
   前后各断一页，块本身只占 1px，必得一张只有页脚页码的空白页。 */
.recto-fill { break-before: page; break-after: page; page-break-before: always;
  page-break-after: always; height: 1px; }
/* 章末孤页的对策：给该章套 section.tight，行距略收（值见 TIGHT 注释）。 */
section.tight { line-height: 1.64; }
blockquote {
  margin: 1em 0 1.2em; padding: 0.6em 1em 0.6em 1.1em;
  border-left: 2.5pt solid #8a6a4f; background: #faf7f4;
  font-family: "KaiTi", "STKaiti", "楷体", serif;
  font-size: 10pt; line-height: 1.6; color: #222;
  /* 提要／引文块不跨页：跨页时后半截落在下页顶部，读者会误认成空行断段。
     全书最长块约 7 行，整块下移的留白可控。 */
  break-inside: avoid; page-break-inside: avoid;
}
blockquote p { text-indent: 0; margin: 0.2em 0; }
/* 书单与署名块只在序言出现。正文改 11pt 后序言多出一行落到次页（只剩「JR 人才
   调查中心」一行），收紧这两处把署名收回一页；正文行距仍 1.68，未动。 */
.booklist { padding-left: 2em; line-height: 1.55; margin: 0.15em 0 0.5em; }
.booklist p { text-indent: 0; margin: 0; }
.signature { text-align: right; margin: 1em 1.4em 0 0; }
.signature p { text-indent: 0; margin: 0.1em 0; line-height: 1.5; }
.appendix table { table-layout: fixed; }
.appendix th, .appendix td { word-break: break-all; }
table { border-collapse: collapse; width: 100%; font-size: 9pt; margin: 0.9em 0; }
tr { break-inside: avoid; page-break-inside: avoid; }
th, td { border: 0.5pt solid #999; padding: 0.32em 0.45em; text-indent: 0; }
th { background: #f2eee9; font-family: "SimHei", sans-serif; font-weight: normal; }
td { line-height: 1.5; }
hr { border: none; border-top: 0.5pt solid #ccc; margin: 1.2em 0; }
a { color: #000; text-decoration: none; }
"""

COVER = """
<div class="cover">
  <div class="head">
    <div class="title">老实人启蒙</div>
    <div class="sub"><span class="lat">JR</span> 人际自助丛书之六</div>
  </div>
  <div class="mid">
    薛凯　陆亚　著<br>
    方洲　主编
  </div>
  <div class="pub">中国城市出版社</div>
</div>
"""

COPYRIGHT = """
<div class="copyright">
  <div class="crtitle">老实人启蒙</div>
  <div class="cip">
    <b>图书在版编目（CIP）数据</b><br>
    老实人启蒙／方洲主编．—北京：中国城市出版社，1999.6<br>
    ISBN 7-5074-1128-1/G·428<br>
    Ⅰ．老…　Ⅱ．方…　Ⅲ．个人—修养—通俗读物　Ⅳ．B825<br>
    中国版本图书馆 CIP 数据核字（99）第 22275 号
  </div>
  <table class="credits">
    <tr><td class="k">主　　　　编</td><td>方洲</td></tr>
    <tr><td class="k">课题研究　　</td><td>李元麾　李平收</td></tr>
    <tr><td class="k">作　　　　者</td><td>薛凯　陆亚</td></tr>
    <tr><td class="k">丛　　　　书</td><td>JR 人际自助丛书之六</td></tr>
    <tr><td class="k">责任　编辑　</td><td>张惠平</td></tr>
    <tr><td class="k">封面　设计　</td><td>李法明</td></tr>
    <tr><td class="k">责任设计编辑</td><td>张建军</td></tr>
    <tr><td class="k">版式　设计　</td><td>关惠娟</td></tr>
    <tr><td class="k">出版　发行　</td><td>中国城市出版社</td></tr>
    <tr><td class="k">地　　　　址</td><td>北京市朝阳区和平里西街 21 号　邮编 100013</td></tr>
    <tr><td class="k">电　　　　话</td><td>64235833　64281366　传真 64238264</td></tr>
    <tr><td class="k">经　　　　销</td><td>新华书店</td></tr>
    <tr><td class="k">印　　　　刷</td><td>北京媛明印刷厂</td></tr>
    <tr><td class="k">版　　　　次</td><td>1999 年 6 月第 1 版　1999 年 8 月第 2 次印刷</td></tr>
    <tr><td class="k">印　　　　数</td><td>11001—15000 册　定价 17.80 元</td></tr>
    <tr><td class="k">字　　　　数</td><td>268 千字　开本 850×1168 毫米 1/32　印张 12</td></tr>
    <tr><td class="k">书　　　　号</td><td>ISBN 7-5074-1128-1</td></tr>
  </table>
  <div class="legal">
    <span>版权所有，翻印必究</span><span>如有质量问题，本社负责退换</span>
  </div>
  <div class="colophon">
    本电子版据原书扫描件逐页识别整理。文字、标点、分篇分章一仍其旧，原书排印疑误不改，
    仅订正识别过程中产生的明显字形错误。整理中所见原书疑误另见书末附录，备查而不入正文。
  </div>
</div>
"""


def md_path(name):
    """章节 md 路径；篇首页放在子目录的 index.md。"""
    p = DOCS / f"{name}.md"
    return p if p.exists() else DOCS / name / "index.md"


def render(name):
    text = md_path(name).read_text(encoding="utf-8")
    md = markdown.Markdown(extensions=EXTS)
    return md.convert(text)


def headings():
    """{章 key: [本节 h2 标题, ...]}，按原文顺序。"""
    out = {}
    for _, _, cs in PARTS:
        for key, _t in cs:
            md = md_path(key).read_text(encoding="utf-8")
            out[key] = [m.strip() for m in re.findall(r"^## (.+)$", md, re.M)]
    return out


def toc_row(anchor, title, pn, level):
    if pn:
        return (f'<li class="lv{level}"><span class="tt">{title}</span>'
                f'<span class="dots"></span><span class="pn">{pn}</span></li>')
    return f'<li class="lv{level}"><a href="#{anchor}">{title}</a></li>'


def unit_order():
    """正文里各单元的排列顺序：篇首页、各章、附录。补白按这个次序累加位移。"""
    out = []
    for _part, pkey, chapters in PARTS:
        if pkey:
            out.append(pkey)
        out.extend(k for k, _t in chapters if k != "preface")
    out.append(APPENDIX[0])
    return out


def build_html(pages=None, blanks=None):
    """生成四段 HTML：封面版权页、目次、序言、正文。

    pages 为 {章 key: 页码} 与 {"章 key#n": 本节页码}，用于在目次里填页码；
    取不到页码的条目（如序言）不画点线、不印页码。
    blanks 为需要在前面补一张空白页的单元（篇／章／附录的 key），
    使这些单元一律从物理奇数页起排。
    """
    pages = pages or {}
    blanks = blanks or set()
    hs = headings()
    body, toc = [], []
    for part, pkey, chapters in PARTS:
        if pkey:
            html = render(pkey)
            html = html.replace("<h1>", f'<h1 id="{pkey}">', 1)
            body.append((pkey, html))
            toc.append(toc_row(pkey, part, pages.get(pkey), 1))
        for key, title in chapters:
            if key == "preface":
                toc.append(toc_row(key, title, None, 1))
                continue
            html = render(key)
            html = html.replace("<h1>", f'<h1 id="{key}">', 1)
            if key in TIGHT:
                html = f'<section class="tight">{html}</section>'
            body.append((key, html))
            toc.append(toc_row(key, title, pages.get(key), 1))
            for i, h in enumerate(hs[key]):
                a = f"{key}#{i}"
                toc.append(toc_row(a, h, pages.get(a), 2))

    akey, atitle = APPENDIX
    ahtml = re.sub(r"<h1[^>]*>.*?</h1>", f'<h1 id="{akey}">{atitle}</h1>',
                   render(akey), count=1, flags=re.S)
    # 四列表格给定列宽，否则自动布局会按最长内容挤压「页码」列
    cols = ('<colgroup><col style="width:13%"><col style="width:31%">'
            '<col style="width:29%"><col style="width:27%"></colgroup>')
    ahtml = ahtml.replace("<table>", "<table>" + cols)
    body.append((akey, f'<div class="appendix">{ahtml}</div>'))
    toc.append(toc_row(akey, atitle, pages.get(akey), 1))

    fill = '<div class="recto-fill"></div>'
    body_html = "".join((fill if k in blanks else "") + h for k, h in body)

    toc_html = '<div class="toc"><h1>目　次</h1><ul>\n' + "\n".join(toc) + "\n</ul></div>"

    head = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<title>老实人启蒙</title>
<style>{CSS}</style>
</head>
<body>
"""
    outs = {
        "front": COVER + COPYRIGHT,
        "toc": toc_html,
        "preface": render("preface"),
        "main": body_html,
    }
    paths = {}
    for name, content in outs.items():
        p = WORK / f"print_{name}.html"
        p.write_text(head + content + "\n</body>\n</html>\n", encoding="utf-8")
        print(p, p.stat().st_size)
        paths[name] = p
    return paths


FOOTER = (
    '<div style="width:100%;font-family:SimSun,serif;font-size:9.5pt;color:#222;'
    'text-align:center;margin:0 0 7mm 0;"><span class="pageNumber"></span></div>'
)
HEADER = '<div style="display:none;"></div>'


def cdp_pdf(src: Path, dst: Path, port: int = 9411, footer: bool = True):
    """用 Edge 无头模式的 CDP 接口打印；footer 控制是否印页码。"""
    proc = subprocess.Popen(
        [str(EDGE), "--headless=new", "--disable-gpu", "--no-first-run",
         "--no-default-browser-check", f"--remote-debugging-port={port}",
         "about:blank"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    try:
        base = f"http://127.0.0.1:{port}"
        for _ in range(80):
            try:
                urllib.request.urlopen(base + "/json/version", timeout=1).read()
                break
            except Exception:
                time.sleep(0.25)
        else:
            raise RuntimeError("Edge 调试端口未就绪")

        req = urllib.request.Request(
            base + "/json/new?" + urllib.parse.quote(src.as_uri(), safe=":/?=&%"),
            method="PUT",
        )
        target = json.loads(urllib.request.urlopen(req, timeout=5).read())

        import websocket

        ws = websocket.create_connection(target["webSocketDebuggerUrl"],
                                         max_size=None, timeout=90)
        state = {"mid": 0}

        def send(method, params=None):
            state["mid"] += 1
            mid = state["mid"]
            ws.send(json.dumps({"id": mid, "method": method, "params": params or {}}))
            while True:
                msg = json.loads(ws.recv())
                if msg.get("id") == mid:
                    if "error" in msg:
                        raise RuntimeError(msg["error"])
                    return msg.get("result", {})

        send("Page.enable")
        send("Page.navigate", {"url": src.as_uri()})
        deadline = time.time() + 60
        while time.time() < deadline:
            try:
                msg = json.loads(ws.recv())
            except Exception:
                break
            if msg.get("method") == "Page.loadEventFired":
                break
        time.sleep(0.8)

        res = send("Page.printToPDF", {
            "displayHeaderFooter": footer,
            "headerTemplate": HEADER,
            "footerTemplate": FOOTER,
            "printBackground": True,
            "preferCSSPageSize": True,
            "scale": 1.0,
        })
        dst.write_bytes(base64.b64decode(res["data"]))
        ws.close()
        print(dst, dst.exists())
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except Exception:
            proc.kill()


def locate_pages(pdf: Path):
    """读正文 PDF，按出现顺序定位各章标题与各节标题所在页（正文首页为第 1 页）。

    用 pdftohtml 的 XML 取字体信息，只保留黑体（标题字体）的行，拼成一条
    「标题流」，再按顺序查找。正文与提要都是仿宋、楷体，不会混进来，可避开
    提要里「一、踏踏实实；二、……」这类列举造成的误判。
    """
    hs = headings()
    items = []
    for part, pkey, cs in PARTS:
        if pkey:
            items.append((pkey, part))
        for key, title in cs:
            if key == "preface":
                continue
            items.append((key, title))
            for i, h in enumerate(hs[key]):
                items.append((f"{key}#{i}", h))
    items.append(APPENDIX)

    out = subprocess.run(["pdftohtml", "-xml", "-stdout", str(pdf)],
                         capture_output=True)
    xml = out.stdout.decode("utf-8", errors="ignore")
    fonts = {
        m.group(1): (int(m.group(2)), m.group(3))
        for m in re.finditer(
            r'<fontspec id="(\d+)" size="(\d+)" family="([^"]*)"', xml)
    }

    def heads_of(seg):
        buf = []
        for m in re.finditer(r'<text[^>]*font="(\d+)"[^>]*>(.*?)</text>', seg):
            size, family = fonts.get(m.group(1), (0, ""))
            if "SimHei" in family and size >= 16:
                buf.append(m.group(2))
        return re.sub(r"\s+", "", "".join(buf))

    found, ptr = {}, 0
    for m in re.finditer(r'<page number="(\d+)"[^>]*>(.*?)</page>', xml, re.S):
        page, t = int(m.group(1)), heads_of(m.group(2))
        pos = 0
        while ptr < len(items):
            key, title = items[ptr]
            probe = re.sub(r"\s+", "", title)
            j = t.find(probe, pos)
            if j < 0:
                break
            found[key] = page
            pos = j + len(probe)
            ptr += 1

    missing = [k for k, _ in items if k not in found]
    return found, missing


def plan_recto(base_pages, order):
    """按第一遍（无补白）的页码，算出补白单元与每个单元的累计位移。

    补白只在单元前插一页，其后各单元整体后移一页，故用累计位移即可定位置；
    返回 (要补白的单元集合, {单元 key: 该单元在补白后的位移})。
    """
    blanks, shift_by_unit, shift = set(), {}, 0
    for key in order:
        if key not in base_pages:
            continue
        # 补白插在本单元之前，本单元自身也要后移，故位移先算后记
        if (base_pages[key] + shift) % 2 == 0:
            blanks.add(key)
            shift += 1
        shift_by_unit[key] = shift
    return blanks, shift_by_unit


def unit_titles():
    """key → 该单元的完整标题（篇名、章名、附录名），用作奇数页页眉。"""
    out = {}
    for part, pkey, chapters in PARTS:
        if pkey:
            out[pkey] = part
        for key, title in chapters:
            if key != "preface":
                out[key] = title
    out[APPENDIX[0]] = APPENDIX[1]
    return out


HDR_CSS = """
@page { size: 176mm 250mm; margin: 0; }
body { margin: 0; }
.pg { position: relative; width: 176mm; height: 249.9mm;
      break-after: page; page-break-after: always; }
.pg:last-child { break-after: auto; page-break-after: auto; }
.hd { position: absolute; top: 9.4mm; height: 6mm; line-height: 6mm;
      font-family: "SimSun", "Songti SC", "宋体", serif;
      font-size: 9pt; text-align: center; white-space: nowrap; }
.rl { position: absolute; top: 15.4mm; height: 0.14mm; background: #000; }
.odd .hd, .odd .rl { left: 23mm; width: 134mm; }
.even .hd, .even .rl { left: 19mm; width: 134mm; }
"""


def build_header_layer(pairs, out: Path):
    """画页眉图层：每张纸只印一行页眉与横线，供 pypdf 叠到正文页上。

    pairs 为 [(页眉文字, "odd"/"even")]，同文同奇偶只画一次，返回
    {(文字, 奇偶): 图层页序号}。用 Edge 打印，字体与正文同一套、天然嵌入。
    不设背景色，printBackground 也画不出白底，叠上去不遮正文。
    """
    uniq = []
    for text, side in pairs:
        if (text, side) not in uniq:
            uniq.append((text, side))
    pages = []
    for text, side in uniq:
        pages.append(
            f'<div class="pg {side}"><div class="hd">{text}</div>'
            f'<div class="rl"></div></div>')
    html = ("<!DOCTYPE html>\n<html lang=\"zh-CN\">\n<head>\n<meta charset=\"utf-8\">\n"
            f"<style>{HDR_CSS}</style>\n</head>\n<body>\n" + "\n".join(pages) +
            "\n</body>\n</html>\n")
    out.write_text(html, encoding="utf-8")
    cdp_pdf(out, WORK / "_hdr.pdf", port=9416, footer=False)
    idx = {k: i for i, k in enumerate(uniq)}
    return idx, len(uniq)


def _import_deep(writer, obj, memo):
    """把一个（可能跨文档的）对象连同其子树整体搬进 writer，返回间接引用。

    只搬一份，所有页共用同一个引用：页眉若用 merge_page 叠加，pypdf 会为每页
    复制一套字体子集，266 页凭空多出 4 MB。搬成共享引用后体积不增反降。
    """
    from pypdf.generic import (NameObject, DictionaryObject, ArrayObject,
                               DecodedStreamObject, IndirectObject, StreamObject)

    if isinstance(obj, IndirectObject):
        return _import_deep(writer, obj.get_object(), memo)
    oid = id(obj)
    if oid in memo:
        return memo[oid]
    if isinstance(obj, StreamObject):
        s = DecodedStreamObject()
        s.set_data(obj.get_data())
        ref = writer._add_object(s)
        memo[oid] = ref
        for k, v in obj.items():
            if k in ("/Length", "/Filter", "/DecodeParms"):
                continue
            s[NameObject(k)] = _import_deep(writer, v, memo)
        return ref
    if isinstance(obj, DictionaryObject):
        ref = writer._add_object(DictionaryObject())
        memo[oid] = ref
        d = ref.get_object()
        for k, v in obj.items():
            d[NameObject(k)] = _import_deep(writer, v, memo)
        return ref
    if isinstance(obj, ArrayObject):
        return ArrayObject([_import_deep(writer, v, memo) for v in obj])
    return obj


def _header_assets(writer, layer, idx):
    """按图层页建立「页眉内容流」与共享字体资源，返回 (字体表, 流表)。

    图层各页的字体名可能与被叠页重名（都叫 /F1 之类），统一改名 /HD0、/HD1，
    内容流与资源表同步替换。
    """
    from pypdf.generic import DecodedStreamObject

    memo, font_refs, rename = {}, {}, {}
    rep = layer.pages[0]
    for i, name in enumerate(rep["/Resources"]["/Font"].keys()):
        new = f"/HD{i}"
        rename[name] = new
        font_refs[new] = _import_deep(writer, rep["/Resources"]["/Font"][name], memo)

    streams = {}
    for i in idx.values():
        data = layer.pages[i].get_contents().get_data()
        for old, new in rename.items():
            data = data.replace(old.encode(), new.encode())
        s = DecodedStreamObject()
        s.set_data(b"q\n" + data + b"\nQ\n")
        streams[i] = writer._add_object(s)
    return font_refs, streams


def apply_headers(main_pdf: Path, pages, order, blanks, out: Path):
    """给正文每页加页眉：奇数页印本页所属单元的标题，偶数页印书名。

    补白页（只有页码、无字）不加页眉；前置段（封面至序言）不在本文件内。
    """
    from pypdf import PdfReader, PdfWriter
    from pypdf.generic import NameObject, DictionaryObject, ArrayObject

    titles = unit_titles()
    starts = sorted((pages[k], titles[k]) for k in order if k in pages)
    openers = {s for s, _ in starts}
    reader = PdfReader(str(main_pdf))
    n = len(reader.pages)

    def unit_at(pno):
        cur = starts[0][1]
        for start, title in starts:
            if start <= pno:
                cur = title
        return cur

    pairs, plan = [], {}
    for pno in range(1, n + 1):
        body = (reader.pages[pno - 1].extract_text() or "").strip()
        # 补白页只剩页码
        if not re.sub(r"[\d\s]", "", body):
            continue
        # 篇／章／附录的首页不印页眉：该页已有大字标题，再印一遍是重复
        if pno in openers:
            continue
        if pno % 2:
            side, text = "odd", unit_at(pno)
        else:
            side, text = "even", "老实人启蒙"
        pairs.append((text, side))
        plan[pno] = (text, side)

    idx, count = build_header_layer(pairs, WORK / "print_header.html")
    layer = PdfReader(str(WORK / "_hdr.pdf"))
    if len(layer.pages) != count:
        raise RuntimeError(f"页眉图层页数不符：{len(layer.pages)} ≠ {count}")

    writer = PdfWriter()
    writer.append(str(main_pdf))
    font_refs, streams = _header_assets(writer, layer, idx)
    for pno, key in plan.items():
        page = writer.pages[pno - 1]
        res = page[NameObject("/Resources")]
        fonts = res.get("/Font")
        if fonts is None:
            fonts = DictionaryObject()
        for new, ref in font_refs.items():
            fonts[NameObject(new)] = ref
        res[NameObject("/Font")] = fonts
        # 页眉流放在本页原有内容之前：此时 CTM 为初始单位矩阵，坐标才对得准
        page[NameObject("/Contents")] = ArrayObject(
            [streams[idx[key]], page.raw_get("/Contents")])
    with open(out, "wb") as f:
        writer.write(f)
    print("页眉：", len(plan), "页，图层", count, "张；补白页",
          sum(1 for b in blanks), "处未印")




def main():
    if "--pdf" not in sys.argv:
        build_html()
        return

    order = unit_order()
    # 第一遍：不补白，取各单元的自然位置
    build_html({}, set())
    cdp_pdf(WORK / "print_main.html", WORK / "_main.pdf", port=9412, footer=True)
    base, missing = locate_pages(WORK / "_main.pdf")
    if missing:
        print("目次页码未定位：", missing)

    blanks, shift_by_unit = plan_recto(base, order)
    # 目次页码要按补白后的位置填：单元内的小节随所属单元一起后移
    pages = {k: v + shift_by_unit.get(k.split("#")[0], 0) for k, v in base.items()}
    print("补白单元：", sorted(blanks) or "无")

    # 第二遍：带补白重印，再定位一次核对是否与推算一致
    build_html(pages, blanks)
    cdp_pdf(WORK / "print_main.html", WORK / "_main.pdf", port=9412, footer=True)
    actual, missing2 = locate_pages(WORK / "_main.pdf")
    drift = {k: (pages[k], actual[k]) for k in pages if actual.get(k) != pages[k]}
    if missing2 or drift:
        print("警告：补白后页码与推算不符", "未定位", missing2, "偏差", drift)
    pages = actual or pages

    starts = {k: pages[k] for k in order if k in pages}
    print("篇／章／附录首页（正文页）：", starts)
    bad = [k for k, v in starts.items() if v % 2 == 0]
    if bad:
        print("警告：以下单元仍落在偶数页，不宜双面打印：", bad)

    paths = build_html(pages, blanks)
    cdp_pdf(paths["front"], WORK / "_front.pdf", port=9411, footer=False)
    cdp_pdf(paths["toc"], WORK / "_toc.pdf", port=9413, footer=False)
    cdp_pdf(paths["preface"], WORK / "_pre.pdf", port=9414, footer=False)

    from pypdf import PdfReader, PdfWriter

    seg = [WORK / "_front.pdf", WORK / "_toc.pdf", WORK / "_pre.pdf", WORK / "_main.pdf"]
    apply_headers(seg[3], pages, order, blanks, WORK / "_main_hdr.pdf")
    seg[3] = WORK / "_main_hdr.pdf"
    readers = [PdfReader(str(p)) for p in seg]
    counts = [len(r.pages) for r in readers]
    mb = readers[0].pages[0].mediabox
    pw, ph = float(mb.width), float(mb.height)

    writer = PdfWriter()
    for p in seg[:3]:
        writer.append(str(p))

    n_front, n_toc, n_pre = counts[0], counts[1], counts[2]
    # 前置页数取偶：正文（上篇首页）落在物理奇数页，才能与镜像边距的装订方向一致。
    # 奇数时在序言后补一页空白（书末空白页的常见位置）。
    blank_before = (n_front + n_toc + n_pre) % 2
    if blank_before:
        writer.add_blank_page(width=pw, height=ph)
    writer.append(str(seg[3]))
    # 全书总页数取偶，末页留白供印刷装订
    blank_after = len(writer.pages) % 2
    if blank_after:
        writer.add_blank_page(width=pw, height=ph)

    base = n_front + n_toc + n_pre + blank_before
    hs = headings()
    writer.add_outline_item(title="封面", page_number=0)
    writer.add_outline_item(title="版权页", page_number=1)
    writer.add_outline_item(title="目次", page_number=n_front)
    writer.add_outline_item(title="序言　我们是认真的", page_number=n_front + n_toc)
    for part, pkey, cs in PARTS:
        part_item = None
        if pkey and pkey in pages:
            part_item = writer.add_outline_item(title=part, page_number=base + pages[pkey] - 1)
        for key, title in cs:
            if key == "preface" or key not in pages:
                continue
            ch_item = writer.add_outline_item(
                title=title, page_number=base + pages[key] - 1, parent=part_item)
            for i, h in enumerate(hs.get(key, [])):
                a = f"{key}#{i}"
                if a in pages:
                    writer.add_outline_item(
                        title=h, page_number=base + pages[a] - 1, parent=ch_item)

    if APPENDIX[0] in pages:
        writer.add_outline_item(
            title=APPENDIX[1], page_number=base + pages[APPENDIX[0]] - 1)

    writer.add_metadata({
        "/Title": "老实人启蒙",
        "/Author": "薛凯　陆亚",
        "/Subject": "JR 人际自助丛书之六（中国城市出版社 1999 年版）OCR 整理本",
        "/Keywords": "老实人，人际交往，处世，方洲，JR 人际自助丛书",
        "/Creator": "MkDocs + Edge CDP + pypdf",
    })

    # 直接写到站内副本路径。根目录不再留构建产物：两份 PDF 一旧一新，最容易发错。
    out = ROOT / "docs" / "files" / "老实人启蒙_离线阅读版.pdf"
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "wb") as f:
        writer.write(f)
    print(out, "总页数", len(writer.pages), "正文", counts[3], "前置", base,
          "补白", blank_before, blank_after)


if __name__ == "__main__":
    main()
