# pdf-homework-answer-html

将待填写的 PDF 作业、试卷、讲义或数学练习转换为高清分页底图 HTML，并生成填写区 bbox JSON、答案 JSON 和可交互答案图层 HTML。适用于需要稳定保留 PDF 版式、公式和表格视觉效果，同时在上层叠加答案、批注或后续可调整内容的场景。

## 功能特性

- 生成每页高清底图 HTML，保持 PDF 原始版式稳定。
- 标注填写区 bbox，支持选择题、填空题、计算题、简答题、作图题等分类。
- 生成答案 JSON，并渲染为可交互答案图层。
- 支持答案位置、宽高、字号、行距、颜色等调整。
- 支持导出答案 JSON，保留人工调整后的可复现状态。
- 支持最终逐页视觉复核，要求问题修正回写到答案 JSON，而不是直接修改生成 HTML。

## 依赖

本技能依赖高清底图转换技能：

- [LazyBusyYang/pdf-to-highres-html](https://github.com/LazyBusyYang/pdf-to-highres-html)

使用前请先安装并确保 Codex 能发现 `pdf-to-highres-html` 技能。

Python 运行环境需要可导入 `fitz`（PyMuPDF），用于 PDF 页面渲染和文本/坐标辅助抽取。

## 产物

典型输出包括：

- `*_highres.html`：高清分页底图 HTML。
- `page_XX_fill_bboxes.json`：每页填写区 bbox。
- `*_answers.json`：答案与可选持久化状态。
- `*_answer.html`：带答案图层、工具栏和导出 JSON 功能的最终 HTML。

## 使用方式

在 Codex 中可以这样触发：

```text
使用 pdf-homework-answer-html 技能，给 /path/to/homework.pdf 这个 PDF 作业生成可交互答案 HTML。
```

技能会先调用 `pdf-to-highres-html` 生成高清分页底图，再完成 bbox、答案 JSON 和最终答案 HTML 的制作。

## 设计原则

- 不修改底图图片，所有答案和标注都在上层图层完成。
- bbox 只表示真实填写区域，不作为硬性裁剪框。
- 最终 HTML 是生成产物，布局修正应回写到 `*_answers.json` 的 `html/style`。
- 除非用户明确要求，不能用 `hidden` 隐藏答案来规避视觉问题。

## License

MIT License. See [LICENSE](LICENSE).
