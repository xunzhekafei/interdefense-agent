/**
 * 把结构化大纲渲染成 .pptx。
 *
 * 输入（stdin JSON）：
 *   { theme, title, subtitle,
 *     slides: [{ heading, bullets[], note, layout }] }
 * 输出：argv[2] 指定的文件路径。
 *
 * 版式分工：
 *   - 模型只决定「这一页用什么版式 + 写什么」；
 *   - 位置、字号、配色全部在这里固定，保证输出稳定；
 *   - 版式：bullets 要点 / cards 卡片 / process 流程 / stats 数据 /
 *           section 章节页 / agenda 目录
 *
 * 为什么用 pptxgenjs：Anthropic 官方 pptx skill 推荐的做法，生成的是原生、
 * 可在 PowerPoint 里继续编辑的文本，而不是图片化幻灯片。
 */
const fs = require("fs");
const PptxGenJS = require("pptxgenjs");
const { THEMES, DEFAULT_THEME } = require("./themes");

const W = 13.333;
const H = 7.5;

function readInput() {
  try {
    return JSON.parse(fs.readFileSync(0, "utf8"));
  } catch (error) {
    console.error(`无法读取大纲 JSON：${error.message}`);
    process.exit(2);
  }
}

/** 「标题：说明」拆成两段；没有冒号就整句当标题。 */
function splitItem(text) {
  const value = String(text || "").trim();
  const match = value.match(/^(.{1,24}?)[：:]\s*(.+)$/);
  if (match) return { title: match[1].trim(), body: match[2].trim() };
  return { title: value, body: "" };
}

/** 从「8.1 分，平均报告评分」这类要点里拆出数字与说明；拆不出来返回 null。 */
function parseStat(text) {
  const match = String(text || "")
    .trim()
    .match(/^([0-9]+(?:\.[0-9]+)?\s*(?:%|分|项|条|倍|万|小时|分钟|秒|个|名|人)?)\s*(.*)$/);
  if (!match) return null;
  const label = match[2].replace(/^[：:]\s*/, "").trim();
  return { value: match[1].replace(/\s+/g, ""), label: label || "指标" };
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

function addContentHeader(slide, theme, heading, kicker) {
  slide.addText(kicker, {
    x: 0.7, y: 0.5, w: 8, h: 0.3,
    fontFace: theme.bodyFont, fontSize: 10, color: theme.content.footer, charSpacing: 1,
  });
  slide.addText(heading, {
    x: 0.7, y: 0.82, w: W - 1.4, h: 0.8,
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

function drawCards(slide, theme, item) {
  const cards = item.bullets.slice(0, 4).map(splitItem);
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
  const cols = 3;
  const width = 3.6;
  entries.forEach((entry, index) => {
    const col = index % cols;
    const row = Math.floor(index / cols);
    const x = 0.9 + col * 4.0;
    const y = 2.0 + row * 1.7;
    const color = theme.palette[index % theme.palette.length];
    slide.addShape("rect", { x, y, w: 0.5, h: 0.05, fill: { color } });
    slide.addText(String(index + 1).padStart(2, "0"), {
      x, y: y + 0.15, w: 0.7, h: 0.5,
      fontFace: theme.headFont, fontSize: 18, bold: true, color,
    });
    slide.addText(entry.title, {
      x: x + 0.7, y: y + 0.12, w: width - 0.7, h: 0.55,
      fontFace: theme.headFont, fontSize: 16, bold: true, color: theme.content.heading,
    });
    if (entry.body) {
      slide.addText(entry.body, {
        x: x + 0.7, y: y + 0.62, w: width - 0.8, h: 0.6,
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
    const layout = ["bullets", "cards", "process", "stats", "section", "agenda"]
      .includes(item.layout) ? item.layout : "bullets";
    const normalized = { heading, bullets };

    if (layout === "section") {
      drawSection(pres, slide, theme, normalized, index);
      addFooter(slide, theme, index + 2, total, theme.cover.footer);
    } else if (layout === "agenda" && drawAgenda(slide, theme, normalized)) {
      slide.background = { color: theme.content.bg };
      addFooter(slide, theme, index + 2, total, theme.content.footer);
    } else {
      slide.background = { color: theme.content.bg };
      addContentHeader(slide, theme, heading, "答辩汇报");
      if (layout === "cards") drawCards(slide, theme, normalized);
      else if (layout === "process") drawProcess(slide, theme, normalized);
      else if (layout === "stats") drawStats(slide, theme, normalized);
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
