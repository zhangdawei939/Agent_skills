---
name: pdf
description: 读取、检查、拆分、合并和生成 PDF。文本提取用 pdftotext，排版/元信息用 pdfinfo，扫描件与复杂版面转 Markdown 用 markitdown MCP，生成 PDF 用 LibreOffice 从 docx/pptx/xlsx 转换。
---

# PDF 工作流

## 读取

- 纯文本：`pdftotext -layout <in.pdf> -`
- 页数与元信息：`pdfinfo <in.pdf>`
- 指定页提取：`pdftotext -f <first> -l <last> -layout <in.pdf> -`
- 扫描件、表格版式、或需要保留结构时，调用 `markitdown` 的 `convert_to_markdown` 工具，参数传绝对路径。
- 需要页图时：`pdftoppm -png -r 150 <in.pdf> <prefix>`，再用图片查看。

## 生成

- 优先用 `docx` / `pptx` / `excel` skill 生成源文件，再转换：
  `soffice --headless --convert-to pdf --outdir <dir> <file>`
- 已有 PDF 需要拆分/合并时优先用 Python（pypdf）；不要用截图拼 PDF。

## 规则

- 不覆盖用户已有文件；输出到用户指定目录，未指定时放在源文件同目录。
- 报告页数、提取字符数或输出路径，方便用户核对。
