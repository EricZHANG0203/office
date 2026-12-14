# 选择工具

按所需保真程度和源文件内容选工具。优先已安装、能保留目标信息的方案。

| 目标 | 建议路径 |
|---|---|
| 阅读已有文本、Markdown、JSON、CSV | 直接读取，检查编码、分隔符和数据类型 |
| 普通 Office、HTML、文本 PDF 速读 | MarkItDown。文本框、隐藏表、备注、阅读顺序或表格缺失时回查原件 |
| 扫描页、复杂版式、公式、图片文字 | 本地 MinerU。看图本身无需 OCR |
| 保留版式、公式、批注或宏 | 对应原生格式编辑工具。旧版 DOC、PPT、XLS 可先转换副本，XLS 只读可用 xlrd |
| Markdown 与 Word 等格式互转 | Pandoc 或 pypandoc，核对分页、公式和图片 |
| 读写 PDF 页面、坐标、表格 | [PDF 操作](pdf.md) |

自动分派只看扩展名。已知是简单文本 PDF 时可用 [解析入口](document-parsing.md) 指定 MarkItDown。
