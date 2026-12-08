/**
 * 把结构化大纲渲染成 .pptx。
 *
 *   输入：stdin 上的 JSON
 *        { theme, title, subtitle, slides: [{ heading, bullets[], note }] }
 *   输出：argv[2] 指定的文件路径
 *
 * 为什么用 pptxgenjs 而不是手写 OOXML：这是 Anthropic 官方 pptx skill 推荐的做法，
 * 生成的是原生、可在 PowerPoint 里继续编辑的文本，而不是图片化幻灯片。
 * 排版保持确定性：模型只提供大纲，所有位置/颜色/字号都在这里固定；主题只换色板。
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
  pres.layout = "LAYOUT_WIDE";                 // 13.333 x 7.5，必须先于 addSlide 设置
  pres.author = "InterDefense Studio";
  pres.company = "InterDefense Studio";
  pres.title = title;
  pres.subject = subtitle;
  pres.theme = { headFontFace: theme.headFont, bodyFontFace: theme.bodyFont };

  const total = slides.length + 2;

  // 封面
  const cover = pres.addSlide();
  cover.background = { color: theme.cover.bg };
  cover.addShape(pres.ShapeType.rect, {
    x: 0, y: 4.15, w: W, h: 0.05, fill: { color: theme.cover.rule },
  });
  cover.addText(title, {
    x: 0.9, y: 2.3, w: W - 1.8, h: 1.4,
    fontFace: theme.headFont, fontSize: 34, bold: true, color: theme.cover.title,
    valign: "bottom",
  });
  if (subtitle) {
    cover.addText(subtitle, {
      x: 0.9, y: 3.75, w: W - 1.8, h: 0.5,
      fontFace: theme.bodyFont, fontSize: 15, color: theme.cover.subtitle,
    });
  }
  cover.addText("答辩复盘 · InterDefense Studio", {
    x: 0.9, y: H - 0.8, w: 6, h: 0.3,
    fontFace: theme.bodyFont, fontSize: 10, color: theme.cover.footer,
  });

  // 内容页
  slides.forEach((item, index) => {
    const slide = pres.addSlide();
    const heading = String(item.heading || `第 ${index + 1} 部分`).trim();
    const bullets = (Array.isArray(item.bullets) ? item.bullets : [])
      .map((text) => String(text || "").trim())
      .filter(Boolean)
      .slice(0, 6);
    const note = String(item.note || "").trim();

    slide.background = { color: theme.content.bg };
    slide.addShape(pres.ShapeType.rect, {
      x: 0.55, y: 1.0, w: 0.09, h: 0.62, fill: { color: theme.content.accent },
    });
    slide.addText(heading, {
      x: 0.8, y: 0.9, w: W - 1.6, h: 0.9,
      fontFace: theme.headFont, fontSize: 26, bold: true, color: theme.content.heading,
      valign: "middle",
    });
    if (bullets.length) {
      slide.addText(
        bullets.map((text) => ({
          text,
          options: { bullet: { code: "2022" }, breakLine: true },
        })),
        {
          x: 0.95, y: 2.05, w: W - 1.9, h: 4.4,
          fontFace: theme.bodyFont, fontSize: 18, color: theme.content.text,
          paraSpaceAfter: 12, valign: "top", margin: 0,
        },
      );
    }
    if (note) slide.addNotes(note);
    slide.addText("InterDefense Studio", {
      x: 0.6, y: H - 0.55, w: 5, h: 0.3,
      fontFace: theme.bodyFont, fontSize: 9, color: theme.content.footer,
    });
    slide.addText(`${index + 2} / ${total}`, {
      x: W - 1.4, y: H - 0.55, w: 0.9, h: 0.3, align: "right",
      fontFace: theme.bodyFont, fontSize: 9, color: theme.content.footer,
    });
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
