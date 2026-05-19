from __future__ import annotations

import argparse
import html
import json
import re
from pathlib import Path


CATEGORY_META = {
    "identity": ("身份 bbox", "#16a34a", "rgba(22, 163, 74, .14)"),
    "choice": ("选择题 bbox", "#2563eb", "rgba(37, 99, 235, .12)"),
    "fill_blank": ("填空题 bbox", "#dc2626", "rgba(220, 38, 38, .12)"),
    "calculation": ("计算题 bbox", "#0891b2", "rgba(8, 145, 178, .12)"),
    "short_answer": ("简答题 bbox", "#9333ea", "rgba(147, 51, 234, .12)"),
    "diagram": ("作图 bbox", "#7c3aed", "rgba(124, 58, 237, .12)"),
    "other": ("其他 bbox", "#f59e0b", "rgba(245, 158, 11, .16)"),
}


def pct_style(bbox: list[float]) -> str:
    x1, y1, x2, y2 = bbox
    return (
        f"left:{x1 * 100:.4f}%;"
        f"top:{y1 * 100:.4f}%;"
        f"width:{(x2 - x1) * 100:.4f}%;"
        f"height:{(y2 - y1) * 100:.4f}%;"
    )


def item_category(item: dict) -> str:
    cat = item.get("category") or item.get("type") or "other"
    return cat if cat in CATEGORY_META else "other"


def page_aspect_ratio(page: dict) -> str:
    try:
        width = float(page.get("image_width") or 0)
        height = float(page.get("image_height") or 0)
    except (TypeError, ValueError):
        width = height = 0
    if width > 0 and height > 0:
        return f"{width:g} / {height:g}"
    return "var(--default-page-aspect-ratio)"


def parse_pages(source_html: Path) -> tuple[str, list[dict]]:
    text = source_html.read_text(encoding="utf-8")
    title_match = re.search(r"<title>(.*?)</title>", text, re.S)
    title = re.sub(r"\s+", " ", title_match.group(1)).strip() if title_match else source_html.stem
    pages: list[dict] = []
    section_re = re.compile(r'<section class="page" data-page="(\d+)"([^>]*)>(.*?)</section>', re.S)
    for m in section_re.finditer(text):
        page_no = int(m.group(1))
        attrs = m.group(2)
        inner = m.group(3)
        src = re.search(r'<img class="page-bg" src="([^"]+)"', inner)
        alt = re.search(r'<img class="page-bg"[^>]* alt="([^"]*)"', inner)
        iw = re.search(r'data-image-width="([^"]+)"', attrs)
        ih = re.search(r'data-image-height="([^"]+)"', attrs)
        pages.append(
            {
                "page": page_no,
                "src": src.group(1) if src else "",
                "alt": alt.group(1) if alt else f"PDF 第 {page_no} 页高清底图",
                "image_width": iw.group(1) if iw else "",
                "image_height": ih.group(1) if ih else "",
            }
        )
    if not pages:
        raise SystemExit(f"No .page sections found in {source_html}")
    return title, pages


def load_bbox(files: list[Path]) -> dict[int, list[dict]]:
    by_page = {}
    for path in files:
        data = json.loads(path.read_text(encoding="utf-8"))
        by_page[int(data["page"])] = data["items"]
    return by_page


def answer_class(item: dict, text: str) -> str:
    cat = item_category(item)
    if cat in {"choice", "fill_blank"} and "\n" not in text:
        return f"answer-node compact cat-{cat}"
    return f"answer-node long cat-{cat}"


FRACTION_RE = re.compile(r"(?<![\w²³^])([+-]?(?:\d*[A-Za-z]+(?:\^\d+)?|\d+))/(\d+)(?![\w²³])")
POWER_RE = re.compile(r"([A-Za-z])\^(\d+)")
SUBQUESTION_RE = re.compile(r"^\((\d+)\)\s*(.*)$")


def render_power_html(text: str) -> str:
    parts: list[str] = []
    pos = 0
    for match in POWER_RE.finditer(text):
        parts.append(html.escape(text[pos:match.start()]))
        base = html.escape(match.group(1))
        exponent = html.escape(match.group(2))
        parts.append(f"{base}<sup>{exponent}</sup>")
        pos = match.end()
    parts.append(html.escape(text[pos:]))
    return "".join(parts)


def render_inline_html(text: str) -> str:
    parts: list[str] = []
    pos = 0
    for match in FRACTION_RE.finditer(text):
        parts.append(render_power_html(text[pos:match.start()]))
        numerator = render_power_html(match.group(1))
        denominator = html.escape(match.group(2))
        parts.append(f'<span class="frac"><span class="frac-num">{numerator}</span><span class="frac-den">{denominator}</span></span>')
        pos = match.end()
    parts.append(render_power_html(text[pos:]))
    return "".join(parts)


def render_answer_html(text: str) -> str:
    lines = text.splitlines()
    if lines and SUBQUESTION_RE.match(lines[0]):
        match = SUBQUESTION_RE.match(lines[0])
        assert match is not None
        label = f"({match.group(1)})"
        body_lines = [match.group(2), *lines[1:]]
        body = "<br>".join(render_inline_html(line) for line in body_lines)
        return (
            '<span class="subanswer">'
            f'<span class="subanswer-label">{html.escape(label)}</span>'
            f'<span class="subanswer-body">{body}</span>'
            "</span>"
        )
    return render_inline_html(text)


def normalize_answer_entry(raw_value: object, fallback_style: str) -> dict[str, object]:
    if isinstance(raw_value, dict):
        text = str(raw_value.get("text", ""))
        entry_html = raw_value.get("html")
        style = str(raw_value.get("style") or fallback_style)
        return {
            "text": text,
            "html": str(entry_html) if entry_html is not None else render_answer_html(text),
            "style": style,
            "hidden": bool(raw_value.get("hidden", False)),
        }
    text = str(raw_value)
    return {
        "text": text,
        "html": render_answer_html(text),
        "style": fallback_style,
        "hidden": False,
    }


CSS = r"""
* { box-sizing: border-box; }
:root {
  --page-width: 794px;
  --sidebar-width: 276px;
  --default-page-aspect-ratio: 595.4 / 841.9;
  --paper-shadow: 0 2px 14px rgba(0,0,0,.18);
}
body {
  margin: 0;
  min-height: 100vh;
  background: #e7e7e7;
  color: #111;
  font-family: "Microsoft YaHei", "Noto Sans CJK SC", Arial, sans-serif;
}
.side-toolbar {
  position: fixed;
  left: 0;
  top: 0;
  bottom: 0;
  z-index: 30;
  width: var(--sidebar-width);
  overflow: auto;
  padding: 14px 14px 20px;
  border-right: 1px solid #d0d0d0;
  background: rgba(255, 255, 255, .97);
  box-shadow: 2px 0 10px rgba(0,0,0,.08);
}
.side-toolbar h1 { margin: 0 0 10px; font-size: 15px; line-height: 1.35; }
.tool-section { padding: 10px 0; border-top: 1px solid #e5e7eb; }
.tool-section h2 { margin: 0 0 8px; font-size: 13px; }
.tool-section details {
  margin-top: 8px;
  border: 1px solid #e5e7eb;
  border-radius: 6px;
  background: #fafafa;
}
.tool-section summary {
  padding: 6px 8px;
  color: #334155;
  cursor: pointer;
  font-size: 13px;
  user-select: none;
}
.details-body {
  padding: 6px 8px 8px;
  border-top: 1px solid #e5e7eb;
}
.tool-section label, .inline-control {
  display: flex;
  align-items: center;
  gap: 7px;
  min-height: 26px;
  font-size: 13px;
}
.tool-section input[type="checkbox"] { margin: 0; }
.swatch {
  width: 14px;
  height: 10px;
  border-radius: 2px;
  border: 2px solid currentColor;
  background: rgba(255,255,255,.4);
}
.document {
  width: min(var(--page-width), calc(100vw - var(--sidebar-width) - 48px));
  margin: 24px auto 48px;
  margin-left: calc(var(--sidebar-width) + max(24px, (100vw - var(--sidebar-width) - var(--page-width)) / 2));
}
.page {
  position: relative;
  width: 100%;
  aspect-ratio: var(--page-aspect-ratio, var(--default-page-aspect-ratio));
  margin: 0 0 24px;
  overflow: hidden;
  background: #fff;
  box-shadow: var(--paper-shadow);
}
.page-bg {
  position: absolute;
  inset: 0;
  z-index: 0;
  width: 100%;
  height: 100%;
  object-fit: contain;
  user-select: none;
  pointer-events: none;
}
.edit-layer, .bbox-layer, .answer-text-layer, .diagram-layer { position: absolute; inset: 0; }
.edit-layer { z-index: 2; }
.bbox-layer { z-index: 4; pointer-events: none; }
.answer-text-layer { z-index: 6; pointer-events: none; }
.diagram-layer { z-index: 7; pointer-events: none; }
.bbox {
  position: absolute;
  display: none;
  border: 2px solid var(--bbox-color);
  border-radius: 3px;
  background: var(--bbox-bg);
  pointer-events: auto;
}
body.show-bbox-identity .bbox.identity,
body.show-bbox-choice .bbox.choice,
body.show-bbox-fill_blank .bbox.fill_blank,
body.show-bbox-calculation .bbox.calculation,
body.show-bbox-short_answer .bbox.short_answer,
body.show-bbox-diagram .bbox.diagram,
body.show-bbox-other .bbox.other { display: block; }
.bbox::after {
  content: attr(data-label);
  position: absolute;
  left: -2px;
  top: -22px;
  max-width: 220px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  padding: 2px 5px;
  border-radius: 3px;
  color: #fff;
  background: var(--bbox-color);
  font-size: 12px;
  line-height: 1.2;
  opacity: 0;
}
.bbox:hover::after { opacity: 1; }
.answer-node,
.diagram-node {
  position: absolute;
  overflow: visible;
  padding: 1px 3px;
  color: #075985;
  font-family: "Microsoft YaHei", "Noto Sans CJK SC", Arial, sans-serif;
  line-height: 1.16;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
  pointer-events: auto;
  background: transparent;
  border: 1px solid transparent;
  border-radius: 2px;
  cursor: move;
}
.diagram-node {
  padding: 0;
}
.answer-node.compact {
  display: flex;
  align-items: center;
  justify-content: flex-start;
  text-align: left;
  white-space: nowrap;
  overflow-wrap: normal;
  font-size: 14px;
}
.answer-node.cat-fill_blank {
  white-space: nowrap;
  overflow-wrap: normal;
  width: max-content;
  min-width: var(--bbox-width, auto);
}
.answer-node.long { font-size: 10px; }
.answer-node.cat-calculation { line-height: 1.65; }
.frac {
  display: inline-grid;
  grid-template-rows: auto auto;
  align-items: center;
  justify-items: center;
  min-width: .9em;
  margin: 0 .08em;
  vertical-align: middle;
  line-height: 1;
}
.frac-num,
.frac-den {
  display: block;
  padding: 0 .12em;
  font-size: .86em;
  line-height: .95;
}
.frac-num {
  border-bottom: 1px solid currentColor;
}
.subanswer {
  display: inline-grid;
  grid-template-columns: max-content max-content;
  column-gap: .35em;
  align-items: start;
  white-space: normal;
}
.subanswer-label {
  grid-column: 1;
}
.subanswer-body {
  grid-column: 2;
  white-space: nowrap;
}
.answer-node.selected,
.diagram-node.selected {
  border-color: #075985;
  box-shadow: 0 0 0 2px rgba(7, 89, 133, .22);
  background: transparent;
}
.answer-node.hidden-answer,
.diagram-node.hidden-answer { display: none; }
body.hide-answer-text .answer-text-layer { display: none; }
select, button, input[type="number"], input[type="color"] { font: inherit; }
select { width: 100%; min-height: 28px; }
.button-row { display: flex; gap: 6px; flex-wrap: wrap; }
.resize-row {
  display: grid;
  grid-template-columns: 34px 1fr 1fr;
  gap: 6px;
  align-items: center;
  margin-top: 7px;
  font-size: 13px;
}
.resize-row .button-row { flex-wrap: nowrap; }
.color-grid {
  display: grid;
  grid-template-columns: 1fr auto;
  gap: 7px;
  align-items: center;
  margin-top: 8px;
  font-size: 13px;
}
.primary-actions {
  margin-top: 10px;
}
button {
  min-height: 28px;
  padding: 3px 8px;
  border: 1px solid #cbd5e1;
  border-radius: 5px;
  background: #fff;
  cursor: pointer;
}
button:hover { background: #f8fafc; }
.nudge-grid {
  display: grid;
  grid-template-columns: repeat(3, 42px);
  gap: 4px;
  align-items: center;
}
.status { margin-top: 8px; min-height: 18px; color: #64748b; font-size: 12px; }
.persist-note {
  margin-top: 8px;
  padding: 7px;
  border: 1px solid #e2e8f0;
  border-radius: 6px;
  background: #f8fafc;
  color: #475569;
  font-size: 12px;
  line-height: 1.45;
}
.persist-note code {
  display: block;
  margin-top: 4px;
  padding: 4px;
  overflow-wrap: anywhere;
  color: #0f172a;
  background: #fff;
  border: 1px solid #e2e8f0;
  border-radius: 4px;
}
@media print {
  .side-toolbar { display: none; }
  .document { width: var(--page-width); margin: 0; }
  .page { margin: 0; box-shadow: none; page-break-after: always; }
  .answer-node, .diagram-node { background: transparent; border-color: transparent; }
}
"""


JS = r"""
const ANSWER_JSON_FILENAME = __ANSWER_JSON_FILENAME__;
const ANSWER_JSON_DIR = __ANSWER_JSON_DIR__;
const ORIGINAL_ANSWER_JSON = __ORIGINAL_ANSWER_JSON__;
const storageKey = "math-answer-overlay-state:" + location.pathname;
let selected = null;
const statusEl = document.getElementById("toolStatus");
const answerSelect = document.getElementById("answerSelect");
const visibleCheckbox = document.getElementById("selectedVisible");
const exportHint = document.getElementById("exportHint");

function pctNumber(value) {
  return Number(String(value || "0").replace("%", ""));
}
function setStatus(text) {
  statusEl.textContent = text;
}
function answerNodes() {
  return [...document.querySelectorAll(".answer-node[data-answer-id], .diagram-node[data-answer-id]")];
}
function nodeToPlainText(node) {
  if (node.classList?.contains("diagram-node")) {
    return node.dataset.answerText || node.dataset.defaultText || node.textContent || "";
  }
  if (node.nodeType === Node.TEXT_NODE) return node.nodeValue || "";
  if (node.nodeType !== Node.ELEMENT_NODE) return "";
  if (node.classList.contains("frac")) {
    const num = node.querySelector(".frac-num")?.textContent || "";
    const den = node.querySelector(".frac-den")?.textContent || "";
    return num + "/" + den;
  }
  if (node.classList.contains("subanswer")) {
    const label = node.querySelector(".subanswer-label")?.textContent || "";
    const body = node.querySelector(".subanswer-body");
    return label + (body ? " " + nodeToPlainText(body) : "");
  }
  if (node.tagName === "BR") return "\n";
  return [...node.childNodes].map(nodeToPlainText).join("");
}
function saveState() {
  const state = {};
  answerNodes().forEach((node) => {
    state[node.dataset.answerId] = {
      text: nodeToPlainText(node),
      html: node.innerHTML,
      style: node.getAttribute("style") || "",
      hidden: node.classList.contains("hidden-answer")
    };
  });
  localStorage.setItem(storageKey, JSON.stringify(state));
}
function loadState() {
  try {
    const state = JSON.parse(localStorage.getItem(storageKey) || "{}");
    answerNodes().forEach((node) => {
      const item = state[node.dataset.answerId];
      if (!item) return;
      if (item.html != null) node.innerHTML = item.html;
      if (item.style) node.setAttribute("style", item.style);
      node.classList.toggle("hidden-answer", !!item.hidden);
    });
  } catch {}
}
function selectAnswer(node) {
  if (selected) selected.classList.remove("selected");
  selected = node || null;
  if (!selected) {
    answerSelect.value = "";
    syncSelectedControls();
    setStatus("未选中答案");
    return;
  }
  selected.classList.add("selected");
  answerSelect.value = selected.dataset.answerId;
  visibleCheckbox.checked = !selected.classList.contains("hidden-answer");
  syncSelectedControls();
  setStatus("已选中 " + selected.dataset.answerId);
}
function isDiagramNode(node) {
  return !!node && node.dataset.category === "diagram";
}
function setControlDisabled(id, disabled) {
  const el = document.getElementById(id);
  if (el) el.disabled = disabled;
}
function syncSelectedControls() {
  const diagram = isDiagramNode(selected);
  ["fontMinus", "fontPlus", "lineHeightMinus", "lineHeightPlus", "textColor", "allTextColor", "applyAnswer"].forEach((id) => {
    setControlDisabled(id, diagram);
  });
}
function defaultValue(node, prop) {
  return (node.dataset.defaultStyle || "").match(new RegExp(prop + ":([^;]+)"))?.[1];
}
function resetGeometryFromDefault(node) {
  for (const prop of ["left", "top", "width", "height"]) {
    const value = defaultValue(node, prop);
    if (value) node.style[prop] = value;
  }
}
function moveSelected(dx, dy) {
  if (!selected) return;
  if (dx === 0 && dy === 0) {
    resetGeometryFromDefault(selected);
    setStatus("已将位置和尺寸重置到 bbox");
    return;
  }
  const step = Number(document.getElementById("moveStep").value || 0.3);
  selected.style.left = (pctNumber(selected.style.left) + dx * step).toFixed(4) + "%";
  selected.style.top = (pctNumber(selected.style.top) + dy * step).toFixed(4) + "%";
}
function resizeSelected(dw, dh) {
  if (!selected) return;
  const step = Number(document.getElementById("moveStep").value || 0.3);
  selected.style.width = Math.max(1, pctNumber(selected.style.width) + dw * step).toFixed(4) + "%";
  selected.style.height = Math.max(0.5, pctNumber(selected.style.height) + dh * step).toFixed(4) + "%";
}
function changeFont(delta) {
  if (!selected || isDiagramNode(selected)) return;
  const current = parseFloat(getComputedStyle(selected).fontSize);
  selected.style.fontSize = Math.max(6, current + delta) + "px";
}
function changeLineHeight(delta) {
  if (!selected || isDiagramNode(selected)) return;
  const current = parseFloat(getComputedStyle(selected).lineHeight) / parseFloat(getComputedStyle(selected).fontSize);
  const next = Math.max(0.9, Math.min(3, current + delta));
  selected.style.lineHeight = next.toFixed(2);
  setStatus("已设置 " + selected.dataset.answerId + " 行距为 " + next.toFixed(2));
}
function applyColor(color) {
  if (!selected || isDiagramNode(selected)) return;
  selected.focus();
  const sel = window.getSelection();
  if (sel && !sel.isCollapsed && selected.contains(sel.anchorNode)) {
    document.execCommand("foreColor", false, color);
  } else {
    selected.style.color = color;
  }
}
function applyAllColor(color) {
  answerNodes().filter((node) => !isDiagramNode(node)).forEach((node) => {
    node.querySelectorAll("*").forEach((el) => {
      el.style.color = "";
      if (el.tagName === "FONT") el.removeAttribute("color");
    });
    node.style.color = color;
  });
  saveState();
  setStatus("已应用全部答案颜色");
}
function exportAnswersJson() {
  saveState();
  const output = structuredClone(ORIGINAL_ANSWER_JSON);
  output.answers = output.answers || {};
  answerNodes().forEach((node) => {
    const id = node.dataset.answerId;
    const prior = output.answers[id];
    const base = prior && typeof prior === "object" && !Array.isArray(prior) ? { ...prior } : {};
    output.answers[id] = {
      ...base,
      text: nodeToPlainText(node),
      html: node.innerHTML,
      style: node.getAttribute("style") || "",
      hidden: node.classList.contains("hidden-answer")
    };
  });
  const blob = new Blob([JSON.stringify(output, null, 2) + "\n"], { type: "application/json;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = ANSWER_JSON_FILENAME;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
  if (exportHint) {
    exportHint.hidden = false;
    exportHint.querySelector("code").textContent = ANSWER_JSON_DIR;
  }
  setStatus("已导出同名答案 JSON，请覆盖到提示目录");
}

document.querySelectorAll("[data-bbox-toggle]").forEach((input) => {
  const apply = () => document.body.classList.toggle("show-bbox-" + input.dataset.bboxToggle, input.checked);
  input.addEventListener("change", apply);
  input.checked = false;
  apply();
});
document.querySelector("[data-answer-global]").addEventListener("change", (event) => {
  document.body.classList.toggle("hide-answer-text", !event.target.checked);
});

answerNodes().forEach((node) => {
  const opt = document.createElement("option");
  opt.value = node.dataset.answerId;
  opt.textContent = node.dataset.answerId;
  answerSelect.appendChild(opt);
  node.addEventListener("click", (event) => {
    event.stopPropagation();
    selectAnswer(node);
  });
  if (!isDiagramNode(node)) {
    node.addEventListener("input", () => setStatus("文本已修改，点击“应用修改”保存到本页本地状态"));
  }
});
answerSelect.addEventListener("change", () => {
  const id = answerSelect.value;
  selectAnswer(id ? document.querySelector(`[data-answer-id="${CSS.escape(id)}"]`) : null);
});
visibleCheckbox.addEventListener("change", () => {
  if (!selected) return;
  selected.classList.toggle("hidden-answer", !visibleCheckbox.checked);
  saveState();
});
document.querySelectorAll("[data-move]").forEach((button) => {
  button.addEventListener("click", () => {
    const [dx, dy] = button.dataset.move.split(",").map(Number);
    moveSelected(dx, dy);
  });
});
document.querySelectorAll("[data-resize]").forEach((button) => {
  button.addEventListener("click", () => {
    const [dw, dh] = button.dataset.resize.split(",").map(Number);
    resizeSelected(dw, dh);
  });
});
document.getElementById("fontMinus").addEventListener("click", () => changeFont(-1));
document.getElementById("fontPlus").addEventListener("click", () => changeFont(1));
document.getElementById("lineHeightMinus").addEventListener("click", () => changeLineHeight(-0.1));
document.getElementById("lineHeightPlus").addEventListener("click", () => changeLineHeight(0.1));
document.getElementById("textColor").addEventListener("input", (event) => applyColor(event.target.value));
document.getElementById("allTextColor").addEventListener("input", (event) => applyAllColor(event.target.value));
document.getElementById("exportAnswersJson").addEventListener("click", exportAnswersJson);
document.getElementById("applyAnswer").addEventListener("click", () => {
  if (!selected || isDiagramNode(selected)) return;
  saveState();
  setStatus("已应用 " + selected.dataset.answerId + " 的显示状态、位置、尺寸、字号、颜色和文本");
});
document.getElementById("resetSelected").addEventListener("click", () => {
  if (!selected) return;
  selected.setAttribute("style", selected.dataset.defaultStyle);
  if (isDiagramNode(selected)) {
    selected.innerHTML = selected.dataset.defaultHtml || selected.innerHTML;
  } else {
    selected.innerHTML = selected.dataset.defaultHtml || selected.dataset.defaultText;
  }
  selected.classList.remove("hidden-answer");
  visibleCheckbox.checked = true;
  saveState();
  setStatus("已重置 " + selected.dataset.answerId);
});

let drag = null;
document.addEventListener("pointerdown", (event) => {
  const node = event.target.closest?.("[data-answer-id]");
  if (!node) return;
  selectAnswer(node);
  const page = node.closest(".page").getBoundingClientRect();
  drag = {
    node,
    page,
    startX: event.clientX,
    startY: event.clientY,
    left: pctNumber(node.style.left),
    top: pctNumber(node.style.top)
  };
  node.setPointerCapture?.(event.pointerId);
});
document.addEventListener("pointermove", (event) => {
  if (!drag) return;
  const dx = (event.clientX - drag.startX) / drag.page.width * 100;
  const dy = (event.clientY - drag.startY) / drag.page.height * 100;
  drag.node.style.left = (drag.left + dx).toFixed(4) + "%";
  drag.node.style.top = (drag.top + dy).toFixed(4) + "%";
});
document.addEventListener("pointerup", () => { drag = null; });
document.addEventListener("click", (event) => {
  if (!event.target.closest?.(".side-toolbar") && !event.target.closest?.("[data-answer-id]")) {
    selectAnswer(null);
  }
});

loadState();
syncSelectedControls();
"""


def build_toolbar(title: str) -> list[str]:
    toolbar = ['<aside class="side-toolbar" aria-label="图层和答案编辑工具栏">']
    toolbar.append(f"<h1>{html.escape(title)}</h1>")
    toolbar.append('<div class="tool-section"><h2>显示</h2>')
    toolbar.append('<label><input type="checkbox" data-answer-global checked>显示全部答案</label>')
    toolbar.append('<details><summary>调试：bbox 图层</summary><div class="details-body">')
    for cat, (label, color, _bg) in CATEGORY_META.items():
        toolbar.append(
            f'<label style="color:{color}"><input type="checkbox" data-bbox-toggle="{html.escape(cat)}">'
            f'<span class="swatch"></span>{html.escape(label)}</label>'
        )
    toolbar.append("</div></details></div>")
    toolbar.append(
        """
<div class="tool-section">
  <h2>选中答案</h2>
  <select id="answerSelect" aria-label="选择答案图层">
    <option value="">选择一个答案图层</option>
  </select>
  <label><input type="checkbox" id="selectedVisible" checked>显示选中答案</label>

  <div class="resize-row">
    <span>宽度</span>
    <button data-resize="-1,0">宽-</button>
    <button data-resize="1,0">宽+</button>
  </div>
  <div class="resize-row">
    <span>高度</span>
    <button data-resize="0,-1">高-</button>
    <button data-resize="0,1">高+</button>
  </div>

  <div class="button-row" style="margin-top:8px">
    <button id="fontMinus">字号-</button>
    <button id="fontPlus">字号+</button>
  </div>
  <div class="button-row" style="margin-top:8px">
    <button id="lineHeightMinus">行距-</button>
    <button id="lineHeightPlus">行距+</button>
  </div>

  <div class="color-grid">
    <label for="textColor">选中文字/选中答案颜色</label>
    <input id="textColor" type="color" value="#075985">
  </div>
  <div class="color-grid">
    <label for="allTextColor">全部答案颜色</label>
    <input id="allTextColor" type="color" value="#075985">
  </div>

  <div class="button-row primary-actions">
    <button id="applyAnswer">应用修改</button>
    <button id="resetSelected">重置选中</button>
    <button id="exportAnswersJson">导出答案 JSON</button>
  </div>
  <div class="persist-note" id="exportHint" hidden>
    已导出同名答案 JSON。请将下载文件覆盖到：
    <code></code>
  </div>
  <div class="status" id="toolStatus">未选中答案</div>

  <details>
    <summary>调试：位移和归位</summary>
    <div class="details-body">
      <div class="inline-control">步长 <input id="moveStep" type="number" value="0.3" step="0.1" min="0.05" style="width:70px"> %</div>
      <div class="nudge-grid" aria-label="移动答案">
        <span></span><button data-move="0,-1">↑</button><span></span>
        <button data-move="-1,0">←</button><button data-move="0,0">归位</button><button data-move="1,0">→</button>
        <span></span><button data-move="0,1">↓</button><span></span>
      </div>
    </div>
  </details>
</div>
"""
    )
    toolbar.append("</aside>")
    return toolbar


def build_html(source_html: Path, bbox_files: list[Path], answers_path: Path) -> str:
    title, pages = parse_pages(source_html)
    bbox_by_page = load_bbox(bbox_files)
    answers_json = json.loads(answers_path.read_text(encoding="utf-8"))
    answers = answers_json.get("answers", {})
    script = (
        JS.replace("__ANSWER_JSON_FILENAME__", json.dumps(answers_path.name, ensure_ascii=False))
        .replace("__ANSWER_JSON_DIR__", json.dumps(str(answers_path.parent), ensure_ascii=False))
        .replace("__ORIGINAL_ANSWER_JSON__", json.dumps(answers_json, ensure_ascii=False))
    )

    body = [
        "<!doctype html>",
        '<html lang="zh-CN">',
        "<head>",
        '<meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        f"<title>{html.escape(title)}</title>",
        f"<style>{CSS}</style>",
        "</head>",
        "<body>",
        *build_toolbar(title),
        '<main class="document">',
    ]

    for page in pages:
        items = bbox_by_page.get(page["page"], [])
        body.append(
            f'<section class="page" data-page="{page["page"]}" data-image-width="{html.escape(page["image_width"])}" data-image-height="{html.escape(page["image_height"])}" style="--page-aspect-ratio:{page_aspect_ratio(page)};">'
        )
        body.append(f'  <img class="page-bg" src="{html.escape(page["src"])}" alt="{html.escape(page["alt"])}">')
        body.append('  <div class="edit-layer" aria-label="agent editable overlay layer"></div>')
        body.append('  <div class="bbox-layer" aria-label="bbox visualization layer">')
        for item in items:
            cat = item_category(item)
            _label, color, bg = CATEGORY_META.get(cat, CATEGORY_META["other"])
            data_label = item.get("question_id") or item.get("label") or item.get("id")
            body.append(
                '    <div class="bbox {cat}" data-id="{id}" data-category="{cat}" data-label="{label}" '
                'title="{title}" style="{style}--bbox-color:{color};--bbox-bg:{bg};"></div>'.format(
                    cat=html.escape(cat),
                    id=html.escape(item["id"]),
                    label=html.escape(str(data_label)),
                    title=html.escape(f'{item["id"]} | {item.get("label", "")}'),
                    style=pct_style(item["bbox_xyxy"]),
                    color=color,
                    bg=bg,
                )
            )
        body.append("  </div>")
        body.append('  <div class="answer-text-layer" aria-label="answer text overlay layer">')
        for item in items:
            cat = item_category(item)
            if cat in {"identity", "diagram"} or item["id"] not in answers:
                continue
            fallback_style = pct_style(item["bbox_xyxy"])
            answer_entry = normalize_answer_entry(answers[item["id"]], fallback_style)
            text = str(answer_entry["text"])
            rendered_text = str(answer_entry["html"])
            style = str(answer_entry["style"])
            hidden_class = " hidden-answer" if answer_entry["hidden"] else ""
            body.append(
                '    <div class="{cls}{hidden}" contenteditable="true" spellcheck="false" data-answer-id="{id}" data-category="{cat}" '
                'data-default-style="{default_style}" data-default-text="{plain}" data-default-html="{default_html}" title="{title}" style="{style}">{text}</div>'.format(
                    cls=answer_class(item, text),
                    hidden=hidden_class,
                    id=html.escape(item["id"]),
                    cat=html.escape(cat),
                    plain=html.escape(text),
                    default_style=html.escape(fallback_style),
                    default_html=html.escape(render_answer_html(text)),
                    title=html.escape(item.get("label", item["id"])),
                    style=html.escape(style),
                    text=rendered_text,
                )
            )
        body.append("  </div>")
        body.append('  <div class="diagram-layer" aria-label="diagram overlay layer"></div>')
        body.append("</section>")
    body.extend(["</main>", f"<script>{script}</script>", "</body>", "</html>"])
    return "\n".join(body)


def main() -> None:
    parser = argparse.ArgumentParser(description="从高清分页 HTML、bbox JSON、答案 JSON 生成可交互答案叠加 HTML。")
    parser.add_argument("--source-html", type=Path, default=Path("0518研究营复习课作业_highres.html"))
    parser.add_argument("--bbox", type=Path, nargs="*", default=[Path("page_01_fill_bboxes.json"), Path("page_02_fill_bboxes.json")])
    parser.add_argument("--answers", type=Path, default=Path("0518研究营复习课作业_answers.json"))
    parser.add_argument("--output", type=Path, default=Path("0518研究营复习课作业_highres.html"))
    args = parser.parse_args()

    base = Path.cwd()
    source_html = args.source_html if args.source_html.is_absolute() else base / args.source_html
    bbox_files = [p if p.is_absolute() else base / p for p in args.bbox]
    answers = args.answers if args.answers.is_absolute() else base / args.answers
    output = args.output if args.output.is_absolute() else base / args.output

    final_html = build_html(source_html, bbox_files, answers)
    output.write_text(final_html, encoding="utf-8")
    print(json.dumps({"output": str(output), "bbox_files": [str(p) for p in bbox_files], "answers": str(answers)}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
