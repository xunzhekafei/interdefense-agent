import { useCallback, useState } from "react";

import { api, apiUploadMany } from "../api";
import { THEMES, type SlideOutline } from "../slideOptions";

const ACCEPT = ".docx,.pptx,.pdf,.txt,.md";

/**
 * 从讲稿生成 PPT：第一步，导入讲稿、选风格、生成大纲。
 *
 * 生成后跳到独立的大纲页（OutlineView）逐页编辑，避免在同一个页面里堆十几个编辑块。
 */
export type SlidesDraft = {
  text: string;
  title: string;
  structure: string;
  theme: string;
};

export default function SlidesView({
  draft,
  onDraftChange,
  onOutline,
  onOpenLayouts,
}: {
  draft: SlidesDraft;
  onDraftChange: (draft: SlidesDraft) => void;
  onOutline: (outline: SlideOutline, theme: string, projectId?: string) => void;
  onOpenLayouts: () => void;
}) {
  const { text, title, structure, theme } = draft;
  const update = (changes: Partial<SlidesDraft>) =>
    onDraftChange({ ...draft, ...changes });
  const [busy, setBusy] = useState<"" | "import" | "outline">("");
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
      let nextTitle = title;
      if (!title.trim()) {
        const base = result.files?.[0]?.filename ?? result.filename;
        nextTitle = base.replace(/\.[^.]+$/, "").trim().slice(0, 120);
      }
      onDraftChange({ ...draft, text: result.text, title: nextTitle });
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
  }, [draft, onDraftChange, title]);

  const generateOutline = async () => {
    if (text.trim().length < 50) {
      setError("讲稿太短了：至少粘贴一段正文（50 字以上）");
      return;
    }
    setBusy("outline");
    setError("");
    try {
      const result = await api<{ outline: SlideOutline; project_id?: string }>("/slides/outline", {
        text: text.trim(),
        title: title.trim(),
        structure: structure.trim(),
        theme,
      }, 180_000);                                 // 模型整理大纲可能要十几秒
      onOutline(result.outline, theme, result.project_id);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "生成大纲失败");
    } finally {
      setBusy("");
    }
  };

  return (
    <div className="slides-page">
      <div className="slides-head">
        <div>
          <span className="eyebrow">FROM SCRIPT TO SLIDES</span>
          <h2>从讲稿生成 PPT 初稿</h2>
          <p>
            先把讲稿整理成可编辑的大纲，逐页确认后再生成 .pptx；每页备注会带上讲稿原句。
          </p>
        </div>
        <button type="button" className="secondary" onClick={onOpenLayouts}>
          PPT 版式预览 →
        </button>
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
            onChange={(e) => update({ text: e.target.value })}
            maxLength={20000}
            rows={8}
            placeholder="粘贴讲稿，或点上方上传文件。多份材料可以一起上传，会按顺序拼接。"
          />
        </label>
        <label>
          标题 <span className="optional">选填，默认取文件名</span>
          <input
            value={title}
            onChange={(e) => update({ title: e.target.value })}
            maxLength={120}
            placeholder="例如：基于 RAG 的课程问答系统"
          />
        </label>
        <label>
          结构要求 <span className="optional">选填</span>
          <textarea
            value={structure}
            onChange={(e) => update({ structure: e.target.value })}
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
                onClick={() => update({ theme: item.id })}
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
    </div>
  );
}
