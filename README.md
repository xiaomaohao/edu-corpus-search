# 中华人民共和国重要教育文献检索库

《中华人民共和国重要教育文献》（1949–2008，四卷）与《教育文献法令汇编》
（1949–1963，十二分册）的全文检索站。纯静态：构建期由 OCR 记录库生成
5,684 个文献页，[Pagefind](https://pagefind.app) 提供浏览器端全文检索与
多维筛选（主题 26 类 / 年代 / 卷册 / 文种 / 有无文号）。

- 线上地址：https://xiaomaohao.github.io/edu-corpus-search/
- 数据源：`data/records/*.jsonl`（记录含标题、目录题、日期、发文机关、文种、
  文号、原书分类、印本页码、主题标签及其证据状态）
- 构建：`python scripts/build_site.py --out site_public && npx pagefind --site site_public`
- 部署：push 到 main 即由 GitHub Actions 自动构建发布

文本为 OCR 产物并归一化为简体呈现（原件含繁体），引用请以纸质版或扫描件核对。
供学术研究使用。
