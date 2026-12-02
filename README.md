# 老实人启蒙

《老实人启蒙》全文整理本。原书由方洲主编，薛凯、陆亚著，中国城市出版社 1999 年 6 月第 1 版，ISBN 7-5074-1128-1，属「JR 人际自助丛书」之六。

在线阅读：<https://laoshiren-qimeng.readthedocs.io/>

## 这是什么

原书早已绝版，市面难寻。这里是一份由扫描件逐页识别、人工校对的电子整理本，同时提供网页版与可打印的离线 PDF。

- **网页版**：MkDocs + Material 构建，带中文分词搜索，可全文检索
- **离线 PDF**：ISO B5 开本（176×250mm），仿宋正文、楷体提要，含目录、书签与页码，可直接打印装订
- **整理勘误**：整理过程中发现的 121 处原书排印疑误，单列一表，正文一律照原样保留

## 整理原则

只做还原，不做改写。

1. 文字、标点、分行一仍其旧，不润色、不缩写、不补写
2. 原书自身的错字、病句、标点异常一律保留，只记入[整理勘误](errata.md)，不改正文
3. 仅订正扫描识别过程中产生的明显字形错误，逐条留档
4. 判定疑误以整句语义为准，不凭字形相近或今日用语习惯断案

## 目录结构

```
docs/            站点正文（Markdown）
  index.md       首页与出版信息
  preface.md     序言
  part1/         上篇　理论篇（第一至五章）
  part2/         下篇　应用篇（第六至十二章）
  errata.md      整理勘误（由根目录 errata.md 生成）
  files/         离线阅读版 PDF
  stylesheets/   阅读版式
tools/           识别、结构化、机检、PDF 生成脚本
errata.md        整理勘误底稿
mkdocs.yml       站点配置
requirements.txt 依赖清单
```

## 本地构建

需要 Python 3.11 以上。

```bash
python -m venv .venv
.venv/Scripts/pip install -r requirements.txt   # Windows
# source .venv/bin/activate && pip install -r requirements.txt   # macOS / Linux

mkdocs serve      # 本地预览 http://127.0.0.1:8000
mkdocs build      # 生成静态站点到 site/
```

`tools/` 下的脚本用于从原书扫描件重建文本与 PDF，依赖 OCR 引擎与本机浏览器，不属于站点构建所需，未列入 `requirements.txt`。

## 许可

整理成果采用 [CC BY-NC-ND 4.0](https://creativecommons.org/licenses/by-nc-nd/4.0/deed.zh-hans) 许可：可自由复制、发行，须署名、非商业、禁止演绎。原书文字著作权归原权利人所有，详见 [LICENSE](LICENSE)。
