---
name: pdf-homework-answer-html
description: 将待填写的 PDF 作业、试卷、讲义或数学练习转为高清分页底图 HTML，并生成填写区 bbox JSON、答案 JSON 和可交互答案图层 HTML。Use when Codex needs to create an editable answer-overlay HTML for a worksheet PDF in a homework directory, including bbox annotation, answer generation, answer-layer rendering, toolbar adjustment, and JSON export persistence.
---

# PDF 作业答案 HTML 制作

## 输入与产物

输入：
- 一个待填写 PDF 文件。
- 一个作业目录，用于保存所有中间文件和最终产物。

最终产物：
- `*_highres.html`：高清分页底图 HTML。
- `page_XX_fill_bboxes.json`：每页填写区 bbox。
- `*_answers.json`：答案与可选持久化状态。
- `*_answer.html` 或覆盖后的 `*_highres.html`：带答案图层、工具栏和导出 JSON 功能的最终 HTML。

完成后返回最终 HTML 的绝对路径，并建议用户在浏览器中打开检查、拖动调整、改色、改字号/行距，并用“导出答案 JSON”保存可复现状态。

## 工作流

1. **准备作业目录**
   - 将 PDF 路径和作业目录解析为绝对路径。
   - 所有输出都写入作业目录，图片资源放入 HTML 同名 assets 目录。

2. **先使用 `pdf-to-highres-html`**
   - 调用已有 `pdf-to-highres-html` skill，将 PDF 渲染为 300 DPI 分页图片底图 HTML。
   - 产物应包含每页 `.page`、`.page-bg` 和空 `.edit-layer`。

3. **抽取 PDF 文本与坐标作为辅助**
   - 对非扫描或文字层可用的 PDF，优先用 PyMuPDF 抽取页面文本、题号、文字行 bbox 和页面尺寸，作为解题输入和 bbox 粗定位辅助。
   - 示例命令只使用占位路径，不记录个人目录或具体作业名：

```bash
python3 -c 'import fitz
doc = fitz.open("/path/to/input.pdf")
for page_index, page in enumerate(doc, 1):
    print("PAGE", page_index, page.rect.width, page.rect.height)
    for block in page.get_text("dict")["blocks"]:
        for line in block.get("lines", []):
            text = "".join(span["text"] for span in line["spans"]).strip()
            if text:
                print([round(v, 1) for v in line["bbox"]], text)'
```

   - PDF 文本坐标只用于粗定位和理解题目结构；最终 bbox 仍以高清页面上的真实填写位置为准。
   - 如果 PDF 是扫描件、文本抽取为空、坐标明显错乱或公式碎片化严重，则退回以高清图视觉标注为主。

4. **标注填写区 bbox**
   - 推荐使用“PDF 文本坐标粗定位 + 高清页面视觉确认”：文本坐标用于定位题号、题干、选项和大题区域；高清图用于确认横线、括号、方框、表格空格、图形题和非文本作答区。
   - 遇到图形、数轴、幻方、拼图、表格、扫描/抽取缺失区域时，可裁剪或查看局部高清图确认语义与填写位置；临时截图不作为固定产物，也不要求固定命名。
   - 每页输出一个 `page_XX_fill_bboxes.json`。
   - 坐标使用相对于页面宽高的 normalized `bbox_xyxy: [x1, y1, x2, y2]`。
   - 分类只能使用：
     - `identity`：姓名、课程班、学号等署名信息；不生成答案。
     - `choice`：选择题，只填 `A/B/C/D`。
     - `fill_blank`：填空题，单行字符串，只写空里应填内容。
     - `calculation`：计算题，多行字符串，每行以 `=` 开头。
     - `short_answer`：简答/应用/说明题，单行或多行字符串。
     - `diagram`：作图、数轴、集合图、图中填点/填数/连线等非纯文本作答。
     - `other`：以上均不适用时使用。
   - bbox 只表示真实填写区域；有横线、括号、方框、表格空单元格或图中待填位置时，必须贴合该位置。
   - 选择题若没有填写提示，bbox 放在题目序号左侧并与序号相邻。
   - 填空题每个空都独立标 bbox；表格题每个空单元格独立标 bbox；解答题若有多个小问，必须拆成多个 bbox。
   - `diagram` 阶段只输出 bbox 定位，不要求生成图形。
   - 详细规则见 `references/bbox_and_answer_rules.md`。

5. **生成答案 JSON**
   - 跳过 `identity`。
   - 让每个非身份 bbox 的 `id` 对应一个答案。
   - 可先基于 PDF 文本抽取结果形成解题输入骨架，再结合局部视觉信息补全图形题、表格题、排版影响语义的题目。
   - 不强制先完整解题再标注 bbox；如果任务只要求填写层，可分阶段生成或留空答案。
   - 首次生成时推荐使用简单字符串值，例如 `"p1_q5": "2m + 4"`。
   - 不要为了适配 bbox 删除必要推理；渲染层允许超出 bbox。
   - 简答题若对应小问，答案以 `(1) `、`(2) ` 等开头。
   - `diagram` 的答案使用中文自然语言描述作图方案，程序化脚本不会把它渲染为普通文本。

6. **生成最终答案 HTML**
   - 使用本 skill 脚本：

```bash
python scripts/generate_answer_html.py \
  --source-html <作业目录/xxx_highres.html> \
  --bbox <作业目录/page_01_fill_bboxes.json> <作业目录/page_02_fill_bboxes.json> \
  --answers <作业目录/xxx_answers.json> \
  --output <作业目录/xxx_answer.html>
```

   - 如果用户希望直接刷新原 HTML，也可把 `--output` 设为原 `xxx_highres.html`。
   - 脚本会生成非 `diagram` 答案图层、左侧工具栏、bbox 调试开关、答案移动/宽高/字号/行距/颜色调整、分数竖排、简答题悬挂缩进、答案 JSON 导出。
   - 脚本会跳过 `diagram` 文本渲染，但保留 `diagram` bbox 调试层。之后由 agent 遍历 `diagram` 类型答案，按自然语言作图方案插入 `diagram-node` 图层。
   - `diagram-node` 建议使用 SVG 或 HTML 绝对定位元素，必须带 `data-answer-id`、`data-category="diagram"`，支持移动、缩放、隐藏和导出 JSON；不要设置 `contenteditable`，不要参与文本类编辑。

7. **验证与交付**
   - 静态校验：文本答案节点数量等于非 `identity` 且非 `diagram` bbox 数量。
   - diagram 后处理校验：每个 `diagram` bbox 若有答案，应存在对应 `diagram-node`。
   - 静态校验：`choice` 值均为 `A/B/C/D`。
   - 静态校验：`calculation` 每个非空行均以 `=` 开头。
   - bbox overlay 视觉校验：bbox 不覆盖题干、不跨题、不落到错误选项或错误题号附近；填空和表格题必须贴合真实空位。
   - 最终 HTML 必须逐页做视觉复核：每页调用一次视觉能力，输入该页完整渲染结果，检查答案位置、字号、行距、遮挡、分数、幂/角标、答案是否超出页面或作答区域边界、悬挂缩进、diagram 图层位置。
   - 若最终视觉复核发现布局或渲染问题，识别问题页面和 `data-answer-id`，只修改本地 `*_answers.json` 中对应答案的 `html` 或 `style`，再重新运行生成脚本；只对受影响页面再次做视觉复核。
   - 常见修正包括：在 `html` 中人工换行或修正富文本，在 `style` 中调整 `left/top/width/height/font-size/line-height/color`。
   - 复核阶段禁止用 `hidden` 隐藏答案来规避视觉问题；除非发现答案内容本身错误，否则不修改 `text`；不得修改 `data-answer-id`、bbox `id` 或最终生成的 HTML。
   - 返回最终 HTML 路径，并提示用户：
     - 在浏览器中打开本地 HTML。
     - 如需保留调整，点击“导出答案 JSON”。
     - 将下载的同名 `*_answers.json` 覆盖到作业目录。
     - 之后重新生成 HTML 会恢复文本、样式、位置、尺寸、颜色、行距和隐藏状态。

## 持久化约定

`*_answers.json` 兼容两种形式：

```json
"p1_q5": "2m + 4"
```

或：

```json
"p1_q5": {
  "text": "2m + 4",
  "html": "2m + 4",
  "style": "left:3.3%;top:71.8%;width:15%;height:2%;font-size:14px;",
  "hidden": false
}
```

首次答案生成不要强制生成对象格式；对象格式主要由最终 HTML 的“导出答案 JSON”功能产生。bbox JSON 不承载运行态样式。agent 自动修正最终视觉复核问题时，应直接修改本地 `*_answers.json`，不要依赖浏览器覆盖本地文件。

`diagram` 也复用同一对象格式：`text` 保存自然语言作图说明，`html` 保存图形 HTML/SVG，`style` 保存位置尺寸，`hidden` 保存隐藏状态。

## 注意事项

- 不要修改底图图片；所有答案、标注和交互都在上层图层。
- bbox 是定位参考，不是硬性裁剪框。
- bbox JSON 只在 bbox 语义位置错误时修改，例如落到错题、错空、跨题或没有贴合真实填写区；长答案、字号、换行、遮挡等答案层布局问题应修改 `*_answers.json` 的 `html/style`。
- 填空题默认单行显示；如果过窄，优先调宽答案图层。
- `calculation` 默认 `line-height: 1.65`，避免竖排分数挤压。
- 答案中的简单分数和幂应按 `references/bbox_and_answer_rules.md` 的渲染约定显示：分数上下结构，`a^2`、`x^3` 等幂使用上标角标。
- 纯 `file://` HTML 不能直接覆盖本地 JSON；必须通过浏览器下载同名 JSON，再由用户或 agent 覆盖原文件。
