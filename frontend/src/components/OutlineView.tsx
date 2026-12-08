import { useState } from "react";

import { api, apiBlob } from "../api";
import {
  LAYOUT_GROUPS,
  layoutLabel,
  type OutlineSlide,
  type SlideOutline,
} from "../slideOptions";

/**
 * 大纲预览页：顶部结构总览表 + 单页编辑器。
 *
 * 不把所有页的编辑框堆在一条长页面上——那样页面会很长、左侧导航也被带走。
 * 这里一次只编辑一页，表格用来总览和跳转。
 */
export default function OutlineView({
  outline,
  theme,
  onChange,
  onBack,
  onOpenLayouts,
}: {
  outline: SlideOutline;
  theme: string;
  onChange: (outline: SlideOutline) => void;
  onBack: () => void;
  onOpenLayouts: () => void;
}) {
  const [selected, setSelected] = useState(0);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  // 预览：后端把同一份大纲真实渲染成逐页 JPEG
  const [pages, setPages] = useState<string[] | null>(null);
  const [previewIndex, setPreviewIndex] = useState(0);
  const [previewBusy, setPreviewBusy] = useState(false);

  const slides = outline.slides;
  const index = Math.min(selected, Math.max(0, slides.length - 1));
  const slide = slides[index];

  const patch = (changes: Partial<OutlineSlide>) => {
    onChange({
      ...outline,
      slides: slides.map((item, i) => (i === index ? { ...item, ...changes } : item)),
    });
  };

  const move = (delta: number) => {
    const target = index + delta;
    if (target < 0 || target >= slides.length) return;
    const next = [...slides];
    [next[index], next[target]] = [next[target], next[index]];
    onChange({ ...outline, slides: next });
    setSelected(target);
  };

  const remove = () => {
    if (slides.length <= 1) return;
    onChange({ ...outline, slides: slides.filter((_, i) => i !== index) });
    setSelected(Math.max(0, index - 1));
  };

  const add = () => {
    const next = [...slides, {
      heading: "新的一页", bullets: [""], note: "", layout: "bullets",
    }];
    onChange({ ...outline, slides: next });
    setSelected(next.length - 1);
  };

  const preview = async () => {
    if (previewBusy) return;
    setPreviewBusy(true);
    setError("");
    try {
      const result = await api<{ count: number; pages: string[] }>(
        "/slides/preview", { outline, title: outline.title, theme }, 240_000,
      );
      setPages(result.pages.map((page) => `data:image/jpeg;base64,${page}`));
      setPreviewIndex(0);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "生成预览失败");
    } finally {
      setPreviewBusy(false);
    }
  };

  const download = async () => {
    if (busy) return;
    setBusy(true);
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
      setBusy(false);
    }
  };

  return (
    <div className="outline-page">
      <div className="outline-head">
        <div>
          <span className="eyebrow">OUTLINE REVIEW</span>
          <h2>大纲预览</h2>
          <p>共 {slides.length} 页。点表格里的任意一行切换编辑；版式可以逐页修改。</p>
        </div>
        <div className="outline-top-actions">
          <button type="button" className="secondary" onClick={onBack}>返回修改讲稿</button>
          <button type="button" className="secondary" onClick={preview} disabled={previewBusy || !slides.length}>
            {previewBusy ? "正在生成预览…" : "预览 PPT"}
          </button>
          <button type="button" className="primary" onClick={download} disabled={busy || !slides.length}>
            {busy ? "正在生成 PPT…" : "下载 .pptx"}
          </button>
        </div>
      </div>

      <div className="outline-meta">
        <label>
          标题
          <input
            value={outline.title}
            onChange={(e) => onChange({ ...outline, title: e.target.value })}
            maxLength={80}
          />
        </label>
        <label>
          副标题 <span className="optional">选填</span>
          <input
            value={outline.subtitle}
            onChange={(e) => onChange({ ...outline, subtitle: e.target.value })}
            maxLength={120}
          />
        </label>
      </div>

      <div className="overview-wrap">
        <table className="overview-table">
          <thead>
            <tr>
              <th style={{ width: 48 }}>#</th>
              <th>标题</th>
              <th style={{ width: 130 }}>版式</th>
              <th style={{ width: 64 }}>要点</th>
            </tr>
          </thead>
          <tbody>
            {slides.map((item, i) => (
              <tr
                key={i}
                className={i === index ? "active" : ""}
                onClick={() => setSelected(i)}
              >
                <td>{String(i + 1).padStart(2, "0")}</td>
                <td>{item.heading || "（无标题）"}</td>
                <td><span className="layout-tag">{layoutLabel(item.layout)}</span></td>
                <td>{item.bullets.filter(Boolean).length}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {slide && (
        <section className="outline-editor">
          <div className="editor-head">
            <span>第 {index + 1} / {slides.length} 页</span>
            <div className="editor-tools">
              <button type="button" onClick={onOpenLayouts}>版式示例</button>
              <button type="button" onClick={() => move(-1)} disabled={index === 0}>上移</button>
              <button type="button" onClick={() => move(1)} disabled={index === slides.length - 1}>下移</button>
              <button type="button" onClick={remove} disabled={slides.length <= 1}>删除</button>
            </div>
          </div>

          <label>
            标题
            <input
              value={slide.heading}
              onChange={(e) => patch({ heading: e.target.value })}
              maxLength={60}
            />
          </label>

          <label>
            版式
            <select
              value={slide.layout ?? "bullets"}
              onChange={(e) => patch({ layout: e.target.value })}
            >
              {LAYOUT_GROUPS.map((group) => (
                <optgroup key={group.label} label={group.label}>
                  {group.items.map((item) => (
                    <option key={item.id} value={item.id}>{item.label}</option>
                  ))}
                </optgroup>
              ))}
            </select>
          </label>

          <label>
            要点 <span className="optional">一行一条；卡片/流程写「标题：说明」，表格用 | 分隔</span>
            <textarea
              value={slide.bullets.join("\n")}
              onChange={(e) => patch({ bullets: e.target.value.split("\n") })}
              rows={6}
            />
          </label>

          <label>
            演讲备注 <span className="optional">放讲稿原句</span>
            <textarea
              value={slide.note}
              onChange={(e) => patch({ note: e.target.value })}
              rows={3}
            />
          </label>

          <div className="editor-nav">
            <button
              type="button"
              className="secondary"
              onClick={() => setSelected(Math.max(0, index - 1))}
              disabled={index === 0}
            >上一页</button>
            <button
              type="button"
              className="secondary"
              onClick={() => setSelected(Math.min(slides.length - 1, index + 1))}
              disabled={index === slides.length - 1}
            >下一页</button>
            <button type="button" className="secondary" onClick={add}>添加一页</button>
          </div>
        </section>
      )}

      {error && <p className="script-note error">{error}</p>}

      {pages && (
        <div className="preview-modal" role="dialog" aria-modal="true" onClick={() => setPages(null)}>
          <div className="preview-window" onClick={(e) => e.stopPropagation()}>
            <div className="preview-bar">
              <span>预览 {previewIndex + 1} / {pages.length}</span>
              <button type="button" aria-label="关闭预览" onClick={() => setPages(null)}>×</button>
            </div>
            <img src={pages[previewIndex]} alt={`第 ${previewIndex + 1} 页预览`} />
            <div className="preview-nav">
              <button
                type="button"
                className="secondary"
                onClick={() => setPreviewIndex((i) => Math.max(0, i - 1))}
                disabled={previewIndex === 0}
              >上一页</button>
              <button
                type="button"
                className="secondary"
                onClick={() => setPreviewIndex((i) => Math.min(pages.length - 1, i + 1))}
                disabled={previewIndex === pages.length - 1}
              >下一页</button>
              <span className="optional">预览为实际渲染结果，字体差异可能略有不同</span>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
