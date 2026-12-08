import { useCallback, useState } from "react";

import { api, apiBlob, apiUploadMany } from "../api";

type Slide = { heading: string; bullets: string[]; note: string; layout?: string };
type Outline = { title: string; subtitle: string; slides: Slide[] };

const ACCEPT = ".docx,.pptx,.pdf,.txt,.md";

// 与 backend/slides.py 的 LAYOUTS、tools/deck/build_deck.js 的分支对应
const LAYOUTS = [
  { id: "bullets", label: "要点" },
  { id: "cards", label: "卡片" },
  { id: "process", label: "流程" },
  { id: "stats", label: "数据" },
  { id: "section", label: "章节页" },
  { id: "agenda", label: "目录页" },
];

// 与 tools/deck/themes.js 对应；只做配色差异，版式一致
const THEMES = [
  { id: "classic", name: "经典深绿", colors: ["#172C2C", "#6F8F6F", "#F7F8F5"] },
  { id: "blue", name: "科技蓝", colors: ["#0A1A33", "#006EFF", "#2BAEFF"] },
  { id: "red", name: "中国红", colors: ["#7B0B11", "#D21305", "#FFFBF8"] },
  { id: "neon", name: "科技霓虹", colors: ["#0B1E20", "#0EEAD5", "#45F8B5"] },
  { id: "paper", name: "学术简约", colors: ["#1F2A33", "#3B5B7A", "#FFFFFF"] },
  { id: "mono", name: "黑白极简", colors: ["#111111", "#9A9A9A", "#FFFFFF"] },
  { id: "warm", name: "暖色汇报", colors: ["#3A2F28", "#B4643C", "#FBF7F0"] },
];

/**
 * 从讲稿生成 PPT 初稿。
 *
 * 分两步：先出大纲，用户可以逐页修改，再渲染成 .pptx。
 * 不直接一步生成文件——模型理解错了得能改，这和摘要卡是同一条原则。
 */
export default function SlidesView() {
  const [text, setText] = useState("");
  const [title, setTitle] = useState("");
  const [structure, setStructure] = useState("");
  const [theme, setTheme] = useState("classic");
  const [outline, setOutline] = useState<Outline | null>(null);
  const [busy, setBusy] = useState<"" | "import" | "outline" | "pptx">("");
  const [error, setError] = useState("");
  const [note, setNote] = useState("");

  const upload = useCallback(async (files: File[]) => {
    if (!files.length) return;
    setBusy("import");
    setError("");
    setNote("");
    try {
      const result = await apiUploadMany<{
        text: string;
        filename: string;
        files: { filename: string; chars: number }[];
        chars: number;
        truncated: boolean;
      }>("/import-script", files);
      setText(result.text);
      if (!title.trim()) {
        const base = result.files?.[0]?.filename ?? result.filename;
        setTitle(base.replace(/\.[^.]+$/, "").trim().slice(0, 120));
      }
      const label = files.length > 1 ? `${files.length} 个文件` : `《${result.filename}》`;
      setNote(
        `已导入${label}，共 ${result.chars} 字` +
          (result.truncated ? "（超出 2 万字，已截断）" : ""),
      );
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "导入失败");
    } finally {
      setBusy("");
    }
  }, [title]);

  const generateOutline = async () => {
    if (text.trim().length < 50) {
      setError("讲稿太短了：至少粘贴一段正文（50 字以上）");
      return;
    }
    setBusy("outline");
    setError("");
    try {
      const result = await api<{ outline: Outline }>("/slides/outline", {
        text: text.trim(),
        title: title.trim(),
        structure: structure.trim(),
      }, 180_000);                                 // 模型整理大纲可能要十几秒
      setOutline(result.outline);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "生成大纲失败");
    } finally {
      setBusy("");
    }
  };

  const download = async () => {
    if (!outline) return;
    setBusy("pptx");
    setError("");
    try {
      const blob = await apiBlob("/slides", { outline, title: outline.title, theme });
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = `${outline.title || "答辩汇报"}.pptx`;
      document.body.appendChild(anchor);
      anchor.click();
      anchor.remove();
      URL.revokeObjectURL(url);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "生成 PPT 失败");
    } finally {
      setBusy("");
    }
  };

  const patchSlide = (index: number, patch: Partial<Slide>) => {
    setOutline((current) => {
      if (!current) return current;
      const slides = current.slides.map((slide, i) =>
        i === index ? { ...slide, ...patch } : slide);
      return { ...current, slides };
    });
  };

  const removeSlide = (index: number) => {
    setOutline((current) => current && {
      ...current,
      slides: current.slides.filter((_, i) => i !== index),
    });
  };

  const moveSlide = (index: number, delta: number) => {
    setOutline((current) => {
      if (!current) return current;
      const target = index + delta;
      if (target < 0 || target >= current.slides.length) return current;
      const slides = [...current.slides];
      [slides[index], slides[target]] = [slides[target], slides[index]];
      return { ...current, slides };
    });
  };

  const addSlide = () => {
    setOutline((current) => current && {
      ...current,
      slides: [...current.slides, {
        heading: "新的一页", bullets: [], note: "", layout: "bullets",
      }],
    });
  };

  return (
    <div className="slides-page">
      <div className="slides-head">
        <div>
          <span className="eyebrow">FROM SCRIPT TO SLIDES</span>
          <h2>从讲稿生成 PPT 初稿</h2>
          <p>
            先把讲稿整理成可编辑的大纲，确认后再生成 .pptx；每页备注会带上讲稿原句。
          </p>
        </div>
      </div>

      <section className="slides-section">
        <div className="script-actions">
          <label className={busy === "import" ? "file-button busy" : "file-button"}>
            {busy === "import" ? "正在解析…" : "上传讲稿文件"}
            <input
              type="file"
              multiple
              accept={ACCEPT}
              disabled={busy !== ""}
              onChange={(e) => {
                const files = Array.from(e.target.files ?? []);
                if (files.length) void upload(files);
                e.target.value = "";
              }}
            />
          </label>
          <span className="optional">
            支持 .docx / .pptx / .pdf / .txt / .md，可多选；也可以直接粘贴
          </span>
        </div>
        {note && <p className="script-note">{note}</p>}

        <label>
          讲稿正文
          <textarea
            value={text}
            onChange={(e) => setText(e.target.value)}
            maxLength={20000}
            rows={8}
            placeholder="粘贴讲稿，或点上方上传文件。多份材料可以一起上传，会按顺序拼接。"
          />
        </label>
        <label>
          标题 <span className="optional">选填，默认取文件名</span>
          <input
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            maxLength={120}
            placeholder="例如：基于 RAG 的课程问答系统"
          />
        </label>
        <label>
          结构要求 <span className="optional">选填</span>
          <textarea
            value={structure}
            onChange={(e) => setStructure(e.target.value)}
            maxLength={500}
            rows={3}
            placeholder="例如：10 页；背景 2 页；结果多讲两页；最后一页讲局限。留空则按讲稿章节组织。"
          />
        </label>
        <div className="theme-field">
          <span className="theme-label">PPT 风格</span>
          <div className="theme-grid">
            {THEMES.map((item) => (
              <button
                type="button"
                key={item.id}
                className={theme === item.id ? "theme-card active" : "theme-card"}
                onClick={() => setTheme(item.id)}
                aria-pressed={theme === item.id}
              >
                <span className="theme-swatches">
                  {item.colors.map((color) => (
                    <span key={color} style={{ background: color }} />
                  ))}
                </span>
                <strong>{item.name}</strong>
              </button>
            ))}
          </div>
        </div>
        <button
          className="primary start-button"
          onClick={generateOutline}
          disabled={busy !== "" || text.trim().length < 50}
        >
          {busy === "outline" ? "正在整理大纲…" : "生成大纲"} <span>↗</span>
        </button>
        {error && <p className="script-note error">{error}</p>}
      </section>

      {outline && (
        <section className="slides-section outline-section">
          <div className="outline-head">
            <h3>大纲（可以直接修改）</h3>
            <span className="optional">共 {outline.slides.length} 页</span>
          </div>
          <label>
            标题
            <input
              value={outline.title}
              onChange={(e) => setOutline({ ...outline, title: e.target.value })}
              maxLength={80}
            />
          </label>
          <label>
            副标题 <span className="optional">选填</span>
            <input
              value={outline.subtitle}
              onChange={(e) => setOutline({ ...outline, subtitle: e.target.value })}
              maxLength={120}
            />
          </label>

          {outline.slides.map((slide, index) => (
            <article className="outline-slide" key={index}>
              <div className="outline-slide-head">
                <span className="unit-badge">{String(index + 1).padStart(2, "0")}</span>
                <input
                  className="outline-heading"
                  value={slide.heading}
                  onChange={(e) => patchSlide(index, { heading: e.target.value })}
                  maxLength={60}
                  aria-label={`第 ${index + 1} 页标题`}
                />
                <select
                  className="outline-layout"
                  value={slide.layout ?? "bullets"}
                  onChange={(e) => patchSlide(index, { layout: e.target.value })}
                  aria-label={`第 ${index + 1} 页版式`}
                >
                  {LAYOUTS.map((option) => (
                    <option key={option.id} value={option.id}>{option.label}</option>
                  ))}
                </select>
                <div className="outline-tools">
                  <button type="button" onClick={() => moveSlide(index, -1)} disabled={index === 0}>
                    ↑
                  </button>
                  <button
                    type="button"
                    onClick={() => moveSlide(index, 1)}
                    disabled={index === outline.slides.length - 1}
                  >
                    ↓
                  </button>
                  <button type="button" onClick={() => removeSlide(index)}>删除</button>
                </div>
              </div>
              <label>
                要点 <span className="optional">一行一条</span>
                <textarea
                  value={slide.bullets.join("\n")}
                  onChange={(e) => patchSlide(index, { bullets: e.target.value.split("\n") })}
                  rows={3}
                />
              </label>
              <label>
                演讲备注 <span className="optional">放讲稿原句</span>
                <textarea
                  value={slide.note}
                  onChange={(e) => patchSlide(index, { note: e.target.value })}
                  rows={2}
                />
              </label>
            </article>
          ))}

          <div className="outline-actions">
            <button type="button" className="secondary" onClick={addSlide}>
              添加一页
            </button>
            <button
              type="button"
              className="primary"
              onClick={download}
              disabled={busy !== "" || outline.slides.length === 0}
            >
              {busy === "pptx" ? "正在生成 PPT…" : "下载 .pptx"}
            </button>
          </div>
          {error && <p className="script-note error">{error}</p>}
        </section>
      )}
    </div>
  );
}
