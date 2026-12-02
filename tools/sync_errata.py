"""把根目录 errata.md 同步成站点页 docs/errata.md（加一段整理者按语）。

改 errata.md 后跑一次本脚本，站点页即更新；不要直接改 docs/errata.md。
用法：.venv/Scripts/python.exe tools/sync_errata.py
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "errata.md"
DST = ROOT / "docs" / "errata.md"

NOTE = (
    "> 本页为整理者所加，非原书内容。正文中此类疑误一律照原样保留，"
    "未按本表改动；「建议写法」仅供读者参考。\n"
)

# 站点与 PDF 的附录标题统一，根目录 errata.md 仍用「原书疑误记录」作底稿标题
SITE_TITLE = "# 附录　整理勘误"


def main() -> None:
    text = SRC.read_text(encoding="utf-8")
    lines = text.split("\n", 1)
    if not lines[0].startswith("# "):
        raise SystemExit("errata.md 首行应为一级标题")
    body = lines[1].lstrip("\n")
    # 站点页用按语代替原说明，避免两段意思重复
    body = body.replace(
        "本表只记录**原书排版本身的疑误**，正文一律照原样保留，不做修改。"
        "表中「建议写法」仅供读者参考。\n\n", ""
    )
    # 内部「处理原则」含工作路径与判定记录，站点页换成简短说明
    idx = body.find("## 处理原则")
    if idx >= 0:
        body = body[:idx] + (
            "## 说明\n\n"
            "本表随整理进度增补。表中所列一律不改正文，避免以今律古、以编校者之意改作者之文；"
            "只有扫描识别造成的字形错误才在正文订正，且逐条核对原书扫描图。\n"
        )
    out = SITE_TITLE + "\n\n" + NOTE + "\n" + body
    DST.write_text(out, encoding="utf-8")
    print(DST, DST.stat().st_size)


if __name__ == "__main__":
    main()
