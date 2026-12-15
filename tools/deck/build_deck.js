/**
 * 把结构化大纲渲染成 .pptx。
 *
 * 输入（stdin JSON）：
 *   { theme, title, subtitle,
 *     slides: [{ heading, bullets[], note, layout,
 *                image?: { path, position: 'side'|'full', alt } }] }
 * 输出：argv[2] 指定的文件路径。
 *
 * 分工：模型只决定「这一页用什么版式 + 写什么」；位置、字号、颜色全部在这里固定。
 * 版式清单见 LAYOUTS；条目约定：
 *   - 卡片/流程/图标/长文：每条「标题：说明」
 *   - 数据：「8.1 分：平均评分」
 *   - 表格：每行用 | 分隔，第一条是表头
 *   - 对比：「对比项：方案A｜方案B」
 *   - 图表：「标签：数值」
 *   - 时间线：「阶段：发生了什么」
 *   - 中心辐射：第一条是中心模块，其余是分支
 */
const fs = require("fs");
const PptxGenJS = require("pptxgenjs");
const { THEMES, DEFAULT_THEME } = require("./themes");

const W = 13.333;
const H = 7.5;

const LAYOUTS = [
  "bullets", "cards", "cards2", "cards3", "cards4",
  "columns2", "columns3", "columns4",
  "process", "timeline", "stats", "icon", "center",
  "compare", "table", "chart", "quote", "section", "agenda",
];

function readInput() {
  try {
    return JSON.parse(fs.readFileSync(0, "utf8"));
  } catch (error) {
    console.error(`无法读取大纲 JSON：${error.message}`);
    process.exit(2);
  }
}

function splitItem(text) {
  const value = String(text || "").trim();
  const match = value.match(/^(.{1,24}?)[：:]\s*(.+)$/);
  if (match) return { title: match[1].trim(), body: match[2].trim() };
  return { title: value, body: "" };
}

function parseStat(text) {
  const match = String(text || "")
    .trim()
    .match(/^([0-9]+(?:\.[0-9]+)?\s*(?:%|分|项|条|倍|万|小时|分钟|秒|个|名|人)?)\s*(.*)$/);
  if (!match) return null;
  const label = match[2].replace(/^[：:]\s*/, "").trim();
  return { value: match[1].replace(/\s+/g, ""), label: label || "指标" };
}

function parseRow(text) {
  return String(text || "").split(/[|｜]/).map((cell) => cell.trim());
}

function parseCompare(text) {
  const match = String(text || "").trim().match(/^(.{1,20}?)[：:]\s*(.+?)\s*[|｜]\s*(.+)$/);
  if (!match) return null;
  return { label: match[1].trim(), left: match[2].trim(), right: match[3].trim() };
}

function parseChart(text) {
  const match = String(text || "").trim().match(/^(.+?)[：:]\s*(-?[0-9]+(?:\.[0-9]+)?)\s*%?$/);
  if (!match) return null;
  return { label: match[1].trim(), value: Number(match[2]) };
}

function addFooter(slide, theme, index, total, color) {
  slide.addText("InterDefense Studio", {
    x: 0.6, y: H - 0.55, w: 5, h: 0.3,
    fontFace: theme.bodyFont, fontSize: 9, color,
  });
  slide.addText(`${index} / ${total}`, {
    x: W - 1.4, y: H - 0.55, w: 0.9, h: 0.3, align: "right",
    fontFace: theme.bodyFont, fontSize: 9, color,
  });
}

function addContentHeader(slide, theme, heading, width = W - 1.4) {
  slide.addText("答辩汇报", {
    x: 0.7, y: 0.5, w: 8, h: 0.3,
    fontFace: theme.bodyFont, fontSize: 10, color: theme.content.footer, charSpacing: 1,
  });
  slide.addText(heading, {
    x: 0.7, y: 0.82, w: width, h: 0.8,
    fontFace: theme.headFont, fontSize: 26, bold: true,
    color: theme.content.heading, valign: "middle",
  });
  slide.addShape("rect", {
    x: 0.72, y: 1.62, w: 0.9, h: 0.05, fill: { color: theme.content.accent },
  });
}

function bulletText(bullets) {
  return bullets.map((text) => ({
    text,
    options: { bullet: { code: "2022" }, breakLine: true },
  }));
}

function drawBullets(slide, theme, item) {
  if (!item.bullets.length) return;
  slide.addText(bulletText(item.bullets), {
    x: 0.95, y: 2.05, w: W - 1.9, h: 4.3,
    fontFace: theme.bodyFont, fontSize: 18, color: theme.content.text,
    paraSpaceAfter: 12, valign: "top", margin: 0,
  });
}

function drawCards(slide, theme, item, limit = 4) {
  const cards = item.bullets.slice(0, limit).map(splitItem);
  if (cards.length < 2) return drawBullets(slide, theme, item);
  const n = cards.length;
  let boxes;
  if (n === 2) {
    boxes = [[0.7, 2.15, 5.7, 3.5], [6.9, 2.15, 5.7, 3.5]];
  } else if (n === 3) {
    boxes = [[0.7, 2.15, 3.78, 3.5], [4.78, 2.15, 3.78, 3.5], [8.86, 2.15, 3.78, 3.5]];
  } else {
    boxes = [
      [0.7, 2.0, 5.7, 2.15], [6.9, 2.0, 5.7, 2.15],
      [0.7, 4.4, 5.7, 2.15], [6.9, 4.4, 5.7, 2.15],
    ];
  }
  cards.forEach((card, index) => {
    const [x, y, w, h] = boxes[index];
    const color = theme.palette[index % theme.palette.length];
    slide.addShape("rect", { x, y, w, h, fill: { color: theme.soft } });
    slide.addShape("rect", { x, y, w, h: 0.58, fill: { color } });
    slide.addText(card.title, {
      x: x + 0.2, y: y + 0.06, w: w - 0.95, h: 0.46,
      fontFace: theme.headFont, fontSize: 15, bold: true,
      color: theme.onPalette, valign: "middle",
    });
    slide.addText(String(index + 1).padStart(2, "0"), {
      x: x + w - 0.75, y: y + 0.06, w: 0.55, h: 0.46, align: "right",
      fontFace: theme.headFont, fontSize: 12, color: theme.onPalette, valign: "middle",
    });
    if (card.body) {
      slide.addText(card.body, {
        x: x + 0.22, y: y + 0.72, w: w - 0.44, h: h - 0.85,
        fontFace: theme.bodyFont, fontSize: 13, color: theme.content.text, valign: "middle",
      });
    }
  });
}

function drawIconCards(slide, theme, item) {
  const cards = item.bullets.slice(0, 3).map(splitItem);
  if (cards.length < 2) return drawCards(slide, theme, item);
  const n = cards.length;
  const gap = 0.4;
  const w = (W - 1.4 - gap * (n - 1)) / n;
  const y = 2.3;
  const h = 3.4;
  cards.forEach((card, index) => {
    const x = 0.7 + index * (w + gap);
    const color = theme.palette[index % theme.palette.length];
    slide.addShape("rect", { x, y, w, h, fill: { color: theme.soft } });
    slide.addShape("ellipse", {
      x: x + 0.35, y: y + 0.35, w: 0.8, h: 0.8, fill: { color },
    });
    slide.addText(String(index + 1).padStart(2, "0"), {
      x: x + 0.35, y: y + 0.35, w: 0.8, h: 0.8, align: "center", valign: "middle",
      fontFace: theme.headFont, fontSize: 18, bold: true, color: theme.onPalette,
    });
    slide.addText(card.title, {
      x: x + 0.35, y: y + 1.35, w: w - 0.7, h: 0.6,
      fontFace: theme.headFont, fontSize: 16, bold: true, color: theme.content.heading,
    });
    if (card.body) {
      slide.addText(card.body, {
        x: x + 0.35, y: y + 2.0, w: w - 0.7, h: 1.1,
        fontFace: theme.bodyFont, fontSize: 12, color: theme.content.text, valign: "top",
      });
    }
  });
}

function drawColumns(slide, theme, item, count) {
  const items = item.bullets.slice(0, count).map(splitItem);
  if (items.length < 2) return drawBullets(slide, theme, item);
  const n = items.length;
  const gap = 0.45;
  if (n === 4) {
    const w = 5.7;
    const h = 2.1;
    items.forEach((entry, index) => {
      const x = 0.7 + (index % 2) * 6.2;
      const y = 2.0 + Math.floor(index / 2) * 2.4;
      drawTextBlock(slide, theme, entry, x, y, w, h, index);
    });
    return;
  }
  const w = (W - 1.4 - gap * (n - 1)) / n;
  items.forEach((entry, index) => {
    drawTextBlock(slide, theme, entry, 0.7 + index * (w + gap), 2.05, w, 4.2, index);
  });
}

function drawTextBlock(slide, theme, entry, x, y, w, h, index) {
  const color = theme.palette[index % theme.palette.length];
  slide.addShape("rect", { x, y, w: 0.06, h: 0.55, fill: { color } });
  slide.addText(entry.title, {
    x: x + 0.18, y, w: w - 0.18, h: 0.6,
    fontFace: theme.headFont, fontSize: 16, bold: true, color: theme.content.heading,
    valign: "middle",
  });
  if (entry.body) {
    slide.addText(entry.body, {
      x: x + 0.18, y: y + 0.75, w: w - 0.18, h: h - 0.8,
      fontFace: theme.bodyFont, fontSize: 12, color: theme.content.text, valign: "top",
    });
  }
}

function drawProcess(slide, theme, item) {
  const steps = item.bullets.slice(0, 4);
  if (steps.length < 2) return drawBullets(slide, theme, item);
  const n = steps.length;
  const gap = 0.38;
  const w = (W - 1.4 - gap * (n - 1)) / n;
  const y = 2.4;
  const h = 3.0;
  steps.forEach((text, index) => {
    const x = 0.7 + index * (w + gap);
    const color = theme.palette[index % theme.palette.length];
    const card = splitItem(text);
    slide.addShape("rect", { x, y, w, h, fill: { color: theme.soft } });
    slide.addShape("rect", { x, y, w, h: 0.08, fill: { color } });
    slide.addText(String(index + 1).padStart(2, "0"), {
      x, y: y + 0.25, w, h: 0.7, align: "center",
      fontFace: theme.headFont, fontSize: 30, bold: true, color,
    });
    slide.addText(card.title, {
      x: x + 0.15, y: y + 1.05, w: w - 0.3, h: 0.75, align: "center",
      fontFace: theme.headFont, fontSize: 14, bold: true, color: theme.content.heading,
      valign: "top",
    });
    if (card.body) {
      slide.addText(card.body, {
        x: x + 0.15, y: y + 1.85, w: w - 0.3, h: 0.9, align: "center",
        fontFace: theme.bodyFont, fontSize: 11, color: theme.content.footer,
      });
    }
    if (index < n - 1) {
      slide.addText("→", {
        x: x + w + 0.02, y: y + 1.25, w: gap - 0.04, h: 0.4, align: "center",
        fontFace: theme.bodyFont, fontSize: 14, color: theme.content.footer,
      });
    }
  });
}

function drawTimeline(slide, theme, item) {
  const entries = item.bullets.slice(0, 5).map(splitItem);
  if (entries.length < 2) return drawBullets(slide, theme, item);
  const n = entries.length;
  const left = 1.2;
  const right = W - 1.2;
  const lineY = 3.55;
  slide.addShape("line", {
    x: left, y: lineY, w: right - left, h: 0,
    line: { color: theme.content.accent, width: 2 },
  });
  entries.forEach((entry, index) => {
    const x = left + (right - left) * (index / (n - 1));
    const color = theme.palette[index % theme.palette.length];
    slide.addShape("ellipse", {
      x: x - 0.11, y: lineY - 0.11, w: 0.22, h: 0.22, fill: { color },
    });
    slide.addText(String(index + 1).padStart(2, "0"), {
      x: x - 0.6, y: lineY - 0.95, w: 1.2, h: 0.45, align: "center",
      fontFace: theme.headFont, fontSize: 13, bold: true, color,
    });
    slide.addText(entry.title, {
      x: x - 1.0, y: lineY - 0.5, w: 2.0, h: 0.35, align: "center",
      fontFace: theme.headFont, fontSize: 12, bold: true, color: theme.content.heading,
    });
    if (entry.body) {
      slide.addText(entry.body, {
        x: x - 1.0, y: lineY + 0.25, w: 2.0, h: 1.5, align: "center",
        fontFace: theme.bodyFont, fontSize: 10, color: theme.content.footer, valign: "top",
      });
    }
  });
}

function drawStats(slide, theme, item) {
  const stats = item.bullets.map(parseStat).filter(Boolean).slice(0, 4);
  if (stats.length < 2) return drawBullets(slide, theme, item);
  const n = stats.length;
  const gap = 0.35;
  const w = (W - 1.4 - gap * (n - 1)) / n;
  const y = 2.45;
  const h = 3.3;
  stats.forEach((stat, index) => {
    const x = 0.7 + index * (w + gap);
    const color = theme.palette[index % theme.palette.length];
    slide.addShape("rect", { x, y, w, h, fill: { color: theme.soft } });
    slide.addText(stat.value, {
      x, y: y + 0.45, w, h: 1.1, align: "center",
      fontFace: theme.headFont, fontSize: 38, bold: true, color,
    });
    slide.addShape("rect", {
      x: x + w / 2 - 0.35, y: y + 1.7, w: 0.7, h: 0.04, fill: { color },
    });
    slide.addText(stat.label, {
      x: x + 0.2, y: y + 1.9, w: w - 0.4, h: 1.0, align: "center",
      fontFace: theme.bodyFont, fontSize: 13, color: theme.content.text,
    });
  });
}

function drawCenter(slide, theme, item) {
  const branches = item.bullets.slice(1, 5).map(splitItem);
  const center = splitItem(item.bullets[0] || item.heading);
  if (branches.length < 2) return drawCards(slide, theme, item);
  const cx = 4.7;
  const cy = 3.0;
  const cw = 3.9;
  const ch = 1.5;
  const centerX = cx + cw / 2;
  const centerY = cy + ch / 2;
  const spots = [
    [5.1, 1.35, 3.1, 0.85], [5.1, 5.3, 3.1, 0.85],
    [0.8, 3.35, 3.2, 0.85], [9.3, 3.35, 3.2, 0.85],
  ];
  // 连接线用正交线段、宽高必须非负；带负值的 ext 会让 PowerPoint 打不开文件
  const links = [
    [centerX, 2.2, 0, cy - 2.2],                       // 上
    [centerX, cy + ch, 0, 5.3 - (cy + ch)],           // 下
    [4.0, centerY, cx - 4.0, 0],                      // 左
    [cx + cw, centerY, 9.3 - (cx + cw), 0],           // 右
  ];
  branches.forEach((entry, index) => {
    const [bx, by, bw, bh] = spots[index];
    const [lx, ly, lw, lh] = links[index];
    slide.addShape("line", {
      x: lx, y: ly, w: lw, h: lh,
      line: { color: theme.content.footer, width: 1 },
    });
    slide.addShape("rect", { x: bx, y: by, w: bw, h: bh, fill: { color: theme.soft } });
    slide.addText(entry.title, {
      x: bx + 0.15, y: by + 0.08, w: bw - 0.3, h: 0.4,
      fontFace: theme.headFont, fontSize: 12, bold: true, color: theme.content.heading,
    });
    if (entry.body) {
      slide.addText(entry.body, {
        x: bx + 0.15, y: by + 0.45, w: bw - 0.3, h: bh - 0.5,
        fontFace: theme.bodyFont, fontSize: 9, color: theme.content.footer,
      });
    }
  });
  slide.addShape("ellipse", {
    x: cx, y: cy, w: cw, h: ch, fill: { color: theme.content.accent },
  });
  slide.addText(center.title, {
    x: cx + 0.2, y: cy + 0.15, w: cw - 0.4, h: ch - 0.3, align: "center",
    fontFace: theme.headFont, fontSize: 16, bold: true, color: theme.onPalette,
    valign: "middle",
  });
}

function drawTable(slide, theme, item) {
  const rows = item.bullets.map(parseRow).filter((row) => row.length);
  if (rows.length < 2) return drawCards(slide, theme, item);
  const cols = Math.max(...rows.map((row) => row.length));
  const normalized = rows.map((row) => {
    const copy = [...row];
    while (copy.length < cols) copy.push("");
    return copy.map((text) => ({ text, options: {} }));
  });
  normalized[0] = normalized[0].map((cell) => ({
    text: cell.text,
    options: { bold: true, color: theme.onPalette, fill: { color: theme.palette[0] } },
  }));
  slide.addTable(normalized, {
    x: 0.9, y: 2.0, w: W - 1.8,
    colW: new Array(cols).fill((W - 1.8) / cols),
    border: { type: "solid", color: theme.soft, pt: 1 },
    fill: { color: theme.soft },
    color: theme.content.text,
    fontFace: theme.bodyFont, fontSize: 12,
    valign: "middle", rowH: 0.45,
  });
}

function drawCompare(slide, theme, item) {
  const rows = item.bullets.map(parseCompare).filter(Boolean);
  if (rows.length < 2) return drawCards(slide, theme, item);
  const header = [
    { text: "对比项", options: { bold: true, color: theme.onPalette, fill: { color: theme.palette[0] } } },
    { text: "方案一", options: { bold: true, color: theme.onPalette, fill: { color: theme.palette[0] } } },
    { text: "方案二", options: { bold: true, color: theme.onPalette, fill: { color: theme.palette[1] } } },
  ];
  const body = rows.map((row) => [row.label, row.left, row.right].map((text) => ({ text, options: {} })));
  slide.addTable([header, ...body], {
    x: 0.9, y: 2.0, w: W - 1.8,
    colW: [(W - 1.8) / 3, (W - 1.8) / 3, (W - 1.8) / 3],
    border: { type: "solid", color: theme.soft, pt: 1 },
    fill: { color: theme.soft },
    color: theme.content.text,
    fontFace: theme.bodyFont, fontSize: 12,
    valign: "middle", rowH: 0.5,
  });
}

function drawChart(slide, theme, item, pres) {
  const points = item.bullets.map(parseChart).filter(Boolean).slice(0, 8);
  if (points.length < 2) return drawStats(slide, theme, item);
  slide.addChart(pres.ChartType.bar, [{
    name: "数值",
    labels: points.map((point) => point.label),
    values: points.map((point) => point.value),
  }], {
    x: 0.9, y: 2.0, w: W - 1.8, h: 4.6,
    barDir: "col",
    chartColors: theme.palette,
    showLegend: false,
    showValue: true,
    dataLabelFormatCode: "General",
    dataLabelColor: theme.content.text,
    catAxisLabelColor: theme.content.footer,
    valAxisLabelColor: theme.content.footer,
    valGridLine: { color: theme.soft, style: "solid", size: 1 },
    catGridLine: { style: "none" },
    border: { pt: 0, color: theme.content.bg },
  });
}

function drawQuote(slide, theme, item) {
  const quote = (item.bullets[0] || item.heading).trim();
  slide.addText("“", {
    x: 0.8, y: 1.4, w: 1.5, h: 1.5,
    fontFace: theme.headFont, fontSize: 96, bold: true, color: theme.content.accent,
  });
  slide.addText(quote, {
    x: 1.2, y: 2.55, w: W - 2.4, h: 2.4,
    fontFace: theme.headFont, fontSize: 30, bold: true, color: theme.content.heading,
    valign: "top",
  });
  slide.addText(`—— ${item.heading}`, {
    x: 1.2, y: 5.1, w: W - 2.4, h: 0.5,
    fontFace: theme.bodyFont, fontSize: 14, color: theme.content.footer,
  });
}

function parseImageLabels(image) {
  const raw = String(image && image.labels || "").trim();
  if (!raw) return [];
  return Array.from(new Set(
    raw.split(/[、,，;；\n]+/).map((item) => item.trim()).filter(Boolean),
  )).slice(0, 4);
}

function drawImageLabels(slide, theme, image, box, fullSlide) {
  const labels = parseImageLabels(image);
  if (!labels.length) return;
  const gap = 0.12;
  const padding = fullSlide ? 0.35 : 0.18;
  const areaX = box.x + padding;
  const areaW = Math.max(0.5, box.w - padding * 2);
  const cols = fullSlide ? labels.length : Math.min(2, labels.length);
  const rows = Math.ceil(labels.length / cols);
  const chipH = fullSlide ? 0.48 : 0.42;
  const totalH = rows * chipH + (rows - 1) * gap;
  const startY = box.y + box.h - totalH - padding;
  const chipW = cols === 1 ? Math.min(areaW, 3.2) : (areaW - gap * (cols - 1)) / cols;
  const startX = (cols === 1 && !fullSlide) ? box.x + box.w - chipW - padding : areaX;
  const accent = (theme.content && theme.content.accent) || "FFFFFF";
  labels.forEach((label, index) => {
    const row = Math.floor(index / cols);
    const col = index % cols;
    const x = startX + col * (chipW + gap);
    const y = startY + row * (chipH + gap);
    slide.addShape("roundRect", {
      x, y, w: chipW, h: chipH,
      rectRadius: 0.1,
      fill: { color: "0B1A20", transparency: 15 },
      line: { color: accent, width: 0.75, transparency: 35 },
    });
    slide.addText(label, {
      x, y, w: chipW, h: chipH,
      fontFace: theme.bodyFont, fontSize: fullSlide ? 13 : 11,
      bold: true, color: "FFFFFF", align: "center", valign: "middle", margin: 0,
    });
  });
}

function drawImageSide(slide, theme, item, image) {
  slide.background = { color: theme.content.bg };
  addContentHeader(slide, theme, item.heading, 6.45);
  const imgX = 7.55;
  const imgY = 1.95;
  const imgW = 5.15;
  const imgH = 4.55;
  slide.addImage({
    path: image.path, x: imgX, y: imgY, w: imgW, h: imgH,
    sizing: { type: "cover", w: imgW, h: imgH },
    rounding: true,
  });
  drawImageLabels(slide, theme, image, { x: imgX, y: imgY, w: imgW, h: imgH }, false);
  if (item.bullets.length) {
    slide.addText(bulletText(item.bullets.slice(0, 5)), {
      x: 0.7, y: 1.95, w: 6.45, h: 4.6,
      fontFace: theme.bodyFont, fontSize: 17, color: theme.content.text,
      paraSpaceAfter: 10, valign: "top", margin: 0,
    });
  }
}

function drawImageFull(slide, theme, item, image) {
  slide.addImage({
    path: image.path, x: 0, y: 0, w: W, h: H,
    sizing: { type: "cover", w: W, h: H },
  });
  slide.addShape("rect", {
    x: 0, y: 0, w: W, h: H, fill: { color: "000000", transparency: 45 },
  });
  slide.addText(item.heading, {
    x: 0.9, y: 2.05, w: W - 1.8, h: 1.3,
    fontFace: theme.headFont, fontSize: 34, bold: true,
    color: "FFFFFF", align: "center", valign: "middle",
  });
  if (item.bullets[0]) {
    slide.addText(item.bullets[0], {
      x: 1.5, y: 3.55, w: W - 3.0, h: 0.8,
      fontFace: theme.bodyFont, fontSize: 16, color: "F2F5F0", align: "center",
    });
  }
  drawImageLabels(slide, theme, image, { x: 0, y: 0, w: W, h: H }, true);
}

function drawSection(pres, slide, theme, item, index) {
  slide.background = { color: theme.cover.bg };
  slide.addShape("rect", {
    x: 0.9, y: 2.1, w: 1.2, h: 0.05, fill: { color: theme.cover.rule },
  });
  slide.addText(String(index + 1).padStart(2, "0"), {
    x: 0.9, y: 2.35, w: 2.2, h: 1.2,
    fontFace: theme.headFont, fontSize: 60, bold: true, color: theme.cover.rule,
  });
  slide.addText(item.heading, {
    x: 3.2, y: 2.45, w: W - 4.0, h: 1.0,
    fontFace: theme.headFont, fontSize: 34, bold: true, color: theme.cover.title,
  });
  if (item.bullets[0]) {
    slide.addText(item.bullets[0], {
      x: 3.2, y: 3.55, w: W - 4.0, h: 0.6,
      fontFace: theme.bodyFont, fontSize: 15, color: theme.cover.subtitle,
    });
  }
}

function drawAgenda(slide, theme, item) {
  const entries = item.bullets.slice(0, 6).map(splitItem);
  if (entries.length < 3) return false;
  slide.addText(item.heading || "目录", {
    x: 0, y: 0.55, w: W, h: 0.8, align: "center",
    fontFace: theme.headFont, fontSize: 28, bold: true, color: theme.content.heading,
  });
  slide.addShape("rect", {
    x: W / 2 - 0.6, y: 1.35, w: 1.2, h: 0.05, fill: { color: theme.content.accent },
  });
  entries.forEach((entry, index) => {
    const col = index % 3;
    const row = Math.floor(index / 3);
    const x = 0.9 + col * 4.0;
    const y = 2.0 + row * 1.7;
    const color = theme.palette[index % theme.palette.length];
    slide.addShape("rect", { x, y, w: 0.5, h: 0.05, fill: { color } });
    slide.addText(String(index + 1).padStart(2, "0"), {
      x, y: y + 0.15, w: 0.7, h: 0.5,
      fontFace: theme.headFont, fontSize: 18, bold: true, color,
    });
    slide.addText(entry.title, {
      x: x + 0.7, y: y + 0.12, w: 3.0, h: 0.55,
      fontFace: theme.headFont, fontSize: 16, bold: true, color: theme.content.heading,
    });
    if (entry.body) {
      slide.addText(entry.body, {
        x: x + 0.7, y: y + 0.62, w: 2.9, h: 0.6,
        fontFace: theme.bodyFont, fontSize: 11, color: theme.content.footer,
      });
    }
  });
  return true;
}

function main() {
  const outPath = process.argv[2];
  if (!outPath) {
    console.error("缺少输出文件路径");
    process.exit(2);
  }
  const data = readInput();
  const themeId = String(data.theme || "").toLowerCase();
  const theme = THEMES[themeId] || THEMES[DEFAULT_THEME];
  const title = String(data.title || "答辩汇报").trim() || "答辩汇报";
  const subtitle = String(data.subtitle || "").trim();
  const slides = Array.isArray(data.slides) ? data.slides : [];

  const pres = new PptxGenJS();
  pres.layout = "LAYOUT_WIDE";
  pres.author = "InterDefense Studio";
  pres.company = "InterDefense Studio";
  pres.title = title;
  pres.subject = subtitle;
  pres.theme = { headFontFace: theme.headFont, bodyFontFace: theme.bodyFont };

  const total = slides.length + 2;

  // 封面
  const cover = pres.addSlide();
  cover.background = { color: theme.cover.bg };
  cover.addText("2026 · 答辩复盘", {
    x: 0, y: 1.55, w: W, h: 0.3, align: "center",
    fontFace: theme.bodyFont, fontSize: 11, color: theme.cover.footer, charSpacing: 2,
  });
  cover.addShape("rect", {
    x: W / 2 - 0.45, y: 2.05, w: 0.9, h: 0.04, fill: { color: theme.cover.rule },
  });
  cover.addText(title, {
    x: 0.9, y: 2.45, w: W - 1.8, h: 1.5,
    fontFace: theme.headFont, fontSize: 36, bold: true,
    color: theme.cover.title, align: "center", valign: "middle",
  });
  if (subtitle) {
    cover.addText(subtitle, {
      x: 0.9, y: 4.1, w: W - 1.8, h: 0.5,
      fontFace: theme.bodyFont, fontSize: 15, color: theme.cover.subtitle, align: "center",
    });
  }
  cover.addText("InterDefense Studio", {
    x: 0.9, y: H - 0.8, w: 6, h: 0.3,
    fontFace: theme.bodyFont, fontSize: 10, color: theme.cover.footer,
  });

  // 内容页
  slides.forEach((item, index) => {
    const slide = pres.addSlide();
    const heading = String(item.heading || `第 ${index + 1} 部分`).trim();
    const bullets = (Array.isArray(item.bullets) ? item.bullets : [])
      .map((text) => String(text || "").trim())
      .filter(Boolean);
    const note = String(item.note || "").trim();
    const layout = LAYOUTS.includes(item.layout) ? item.layout : "bullets";
    const normalized = { heading, bullets };
    const image = item.image && typeof item.image === "object"
      && typeof item.image.path === "string"
      && fs.existsSync(item.image.path) ? item.image : null;

    if (image) {
      if (image.position === "full") {
        drawImageFull(slide, theme, normalized, image);
        addFooter(slide, theme, index + 2, total, "FFFFFF");
      } else {
        drawImageSide(slide, theme, normalized, image);
        addFooter(slide, theme, index + 2, total, theme.content.footer);
      }
    } else if (layout === "section") {
      drawSection(pres, slide, theme, normalized, index);
      addFooter(slide, theme, index + 2, total, theme.cover.footer);
    } else if (layout === "agenda" && drawAgenda(slide, theme, normalized)) {
      slide.background = { color: theme.content.bg };
      addFooter(slide, theme, index + 2, total, theme.content.footer);
    } else {
      slide.background = { color: theme.content.bg };
      if (layout !== "quote") addContentHeader(slide, theme, heading);
      if (layout === "cards") drawCards(slide, theme, normalized, 4);
      else if (layout === "cards2") drawCards(slide, theme, normalized, 2);
      else if (layout === "cards3") drawCards(slide, theme, normalized, 3);
      else if (layout === "cards4") drawCards(slide, theme, normalized, 4);
      else if (layout === "icon") drawIconCards(slide, theme, normalized);
      else if (layout === "columns2") drawColumns(slide, theme, normalized, 2);
      else if (layout === "columns3") drawColumns(slide, theme, normalized, 3);
      else if (layout === "columns4") drawColumns(slide, theme, normalized, 4);
      else if (layout === "process") drawProcess(slide, theme, normalized);
      else if (layout === "timeline") drawTimeline(slide, theme, normalized);
      else if (layout === "stats") drawStats(slide, theme, normalized);
      else if (layout === "center") drawCenter(slide, theme, normalized);
      else if (layout === "compare") drawCompare(slide, theme, normalized);
      else if (layout === "table") drawTable(slide, theme, normalized);
      else if (layout === "chart") drawChart(slide, theme, normalized, pres);
      else if (layout === "quote") drawQuote(slide, theme, normalized);
      else drawBullets(slide, theme, normalized);
      addFooter(slide, theme, index + 2, total, theme.content.footer);
    }
    if (note) slide.addNotes(note);
  });

  // 结束页
  const end = pres.addSlide();
  end.background = { color: theme.end.bg };
  end.addText("谢谢 · 欢迎提问", {
    x: 0.9, y: H / 2 - 0.6, w: W - 1.8, h: 1.2,
    fontFace: theme.headFont, fontSize: 32, bold: true, color: theme.end.title,
    align: "center", valign: "middle",
  });
  end.addText("把讲稿练成能接住追问的表达。", {
    x: 0.9, y: H / 2 + 0.7, w: W - 1.8, h: 0.5,
    fontFace: theme.bodyFont, fontSize: 14, color: theme.end.subtitle, align: "center",
  });

  pres.writeFile({ fileName: outPath })
    .then(() => process.exit(0))
    .catch((error) => {
      console.error(`写入 PPTX 失败：${error.message}`);
      process.exit(1);
    });
}

main();
