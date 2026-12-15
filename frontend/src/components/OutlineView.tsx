import { useEffect, useRef, useState } from "react";

import { api, apiBlob, generateSlideImage, slideImagePrompt, uploadSlideImage } from "../api";
import {
  LAYOUT_GROUPS,
  layoutLabel,
  type OutlineSlide,
  type SlideImage,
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
  const [imageBusy, setImageBusy] = useState<"" | "prompt" | "generate" | "upload">("");
  const [imageError, setImageError] = useState("");
  const [imageNote, setImageNote] = useState("");
  const outlineRef = useRef(outline);
  useEffect(() => {
    outlineRef.current = outline;
  }, [outline]);

  const slides = outline.slides;
  const index = Math.min(selected, Math.max(0, slides.length - 1));
  const slide = slides[index];
  const image = slide?.image;

  useEffect(() => {
    setImageError("");
    setImageNote("");
  }, [index]);

  const patchAt = (target: number, changes: Partial<OutlineSlide>) => {
    const current = outlineRef.current;
    const next = {
      ...current,
      slides: current.slides.map((item, i) => (i === target ? { ...item, ...changes } : item)),
    };
    outlineRef.current = next;
    onChange(next);
  };

  const patch = (changes: Partial<OutlineSlide>) => patchAt(index, changes);

  const emptyImage = (): SlideImage => ({
    source: "ai", prompt: "", focus: "", labels: "", asset_id: "", position: "side", alt: "",
  });

  const updateImage = (changes: Partial<SlideImage>) => {
    if (!slide) return;
    patchAt(index, { image: { ...(slide.image ?? emptyImage()), ...changes } });
  };

  const makeImagePrompt = async () => {
    if (!slide?.image || imageBusy) return;
    const target = index;
    const base = slide.image;
    setImageBusy("prompt");
    setImageError("");
    setImageNote("");
    try {
      const result = await slideImagePrompt({
        heading: slide.heading,
        bullets: slide.bullets.filter((item) => item.trim()),
        note: slide.note,
        theme,
        position: base.position,
        focus: base.focus ?? "",
        layout: slide.layout ?? "bullets",
        labels: base.labels ?? "",
      });
      const current = outlineRef.current.slides[target]?.image ?? base;
      patchAt(target, {
        image: {
          ...current,
          prompt: result.prompt,
          alt: result.alt || current.alt || slide.heading,
          labels: result.labels ?? current.labels ?? base.labels ?? "",
        },
      });
      if (result.configured === false) {
        setImageError("尚未配置文生图服务：可以先修改描述或改用「上传自己的图片」。");
      }
    } catch (reason) {
      setImageError(reason instanceof Error ? reason.message : "生成描述失败");
    } finally {
      setImageBusy("");
    }
  };

  const generateImage = async () => {
    const base = slide?.image;
    if (!base || imageBusy) return;
    const prompt = (base.prompt ?? "").trim();
    if (!prompt) {
      setImageError("请先生成或填写图片描述。");
      return;
    }
    const target = index;
    setImageBusy("generate");
    setImageError("");
    setImageNote("");
    try {
      const result = await generateSlideImage(prompt);
      const current = outlineRef.current.slides[target]?.image ?? base;
      patchAt(target, {
        image: {
          ...current,
          source: "ai",
          prompt,
          asset_id: result.asset.id,
          alt: current.alt || slide.heading,
        },
      });
      setImageNote(result.remaining != null
        ? `已生成。今天还可以生成 ${result.remaining} 张 AI 配图。`
        : "已生成。");
    } catch (reason) {
      setImageError(reason instanceof Error ? reason.message : "生成图片失败");
    } finally {
      setImageBusy("");
    }
  };

  const uploadImage = async (file: File) => {
    const base = slide?.image;
    if (!base || imageBusy) return;
    if (file.size > 15 * 1024 * 1024) {
      setImageError("图片超过 15 MB，请压缩后再试。");
      return;
    }
    const target = index;
    setImageBusy("upload");
    setImageError("");
    setImageNote("");
    try {
      const result = await uploadSlideImage(file);
      const current = outlineRef.current.slides[target]?.image ?? base;
      patchAt(target, {
        image: {
          ...current,
          source: "upload",
          prompt: "",
          asset_id: result.asset.id,
          alt: current.alt || slide.heading,
        },
      });
      setImageNote("图片已上传。");
    } catch (reason) {
      setImageError(reason instanceof Error ? reason.message : "上传图片失败");
    } finally {
      setImageBusy("");
    }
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
          <p>共 {slides.length} 页。点表格里的任意一行切换编辑；版式可以逐页修改。编辑内容会自动保存到「PPT 记录」。</p>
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
                <td>
                  {item.heading || "（无标题）"}
                  {item.image?.asset_id ? <span className="image-tag">图</span> : null}
                </td>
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

          <div className="image-field">
            <div className="image-head">
              <span className="image-title">
                配图 <span className="optional">默认不加图；开启后这一页用图文版式</span>
              </span>
              {image ? (
                <button
                  type="button"
                  className="secondary"
                  onClick={() => patch({ image: undefined })}
                  disabled={imageBusy !== ""}
                >
                  移除配图
                </button>
              ) : (
                <button
                  type="button"
                  className="secondary"
                  onClick={() => updateImage(emptyImage())}
                >
                  ＋ 为此页配图
                </button>
              )}
            </div>

            {image ? (
              <div className="image-panel">
                <div className="image-row">
                  <label>
                    位置
                    <select
                      value={image.position}
                      onChange={(e) => updateImage({ position: e.target.value as "side" | "full" })}
                      disabled={imageBusy !== ""}
                    >
                      <option value="side">右侧插图（左文右图）</option>
                      <option value="full">整页背景（图片 + 遮罩）</option>
                    </select>
                  </label>
                  <div className="image-source" role="group" aria-label="配图来源">
                    <button
                      type="button"
                      className={image.source === "ai" ? "active" : ""}
                      onClick={() => updateImage({ source: "ai" })}
                      disabled={imageBusy !== ""}
                    >
                      AI 生成
                    </button>
                    <button
                      type="button"
                      className={image.source === "upload" ? "active" : ""}
                      onClick={() => updateImage({ source: "upload" })}
                      disabled={imageBusy !== ""}
                    >
                      上传自己的图片
                    </button>
                  </div>
                </div>

                {image.source === "ai" ? (
                  <>
                    <label>
                      配图要点 <span className="optional">选填；告诉 AI 这页想突出什么，生成描述时会优先参考</span>
                      <textarea
                        value={image.focus ?? ""}
                        onChange={(e) => updateImage({ focus: e.target.value })}
                        rows={2}
                        maxLength={300}
                        placeholder="例如：四个技术难点并列，用四个具体的小攻关场景表现；不要泛泛的电路板和光效"
                        disabled={imageBusy === "prompt" || imageBusy === "generate"}
                      />
                    </label>
                    <label>
                      图中文字 <span className="optional">由 PPT 原生叠加在图片上（清晰可编辑）；留空时生成描述会自动提炼 2–4 个短标签</span>
                      <textarea
                        value={image.labels ?? ""}
                        onChange={(e) => updateImage({ labels: e.target.value })}
                        rows={2}
                        maxLength={200}
                        placeholder="例如：数字麦、Wi-Fi驱动、屏幕触摸、按键自启"
                        disabled={imageBusy === "prompt" || imageBusy === "generate"}
                      />
                    </label>
                    <label>
                      图片描述 <span className="optional">可修改后再生成；文字按「图中文字」逐字写入画面，其余区域不放文字</span>
                      <textarea
                        value={image.prompt ?? ""}
                        onChange={(e) => updateImage({ prompt: e.target.value })}
                        rows={4}
                        maxLength={800}
                        placeholder="点「根据本页生成描述」，或直接填写画面描述"
                        disabled={imageBusy === "prompt" || imageBusy === "generate"}
                      />
                    </label>
                    <div className="image-actions">
                      <button
                        type="button"
                        className="secondary"
                        onClick={() => void makeImagePrompt()}
                        disabled={imageBusy !== ""}
                      >
                        {imageBusy === "prompt" ? "正在生成描述…" : "根据本页生成描述"}
                      </button>
                      <button
                        type="button"
                        className="primary"
                        onClick={() => void generateImage()}
                        disabled={imageBusy !== "" || !(image.prompt ?? "").trim()}
                      >
                        {imageBusy === "generate"
                          ? "正在生成图片（约 10–30 秒）…"
                          : image.asset_id ? "按当前描述重新生成" : "生成图片"}
                      </button>
                    </div>
                  </>
                ) : (
                  <div className="image-actions">
                    <label className={imageBusy === "upload" ? "file-button busy" : "file-button"}>
                      {imageBusy === "upload" ? "正在上传…" : "选择图片"}
                      <input
                        type="file"
                        accept="image/jpeg,image/png,image/webp"
                        disabled={imageBusy !== ""}
                        onChange={(e) => {
                          const file = e.target.files?.[0];
                          if (file) void uploadImage(file);
                          e.target.value = "";
                        }}
                      />
                    </label>
                    <span className="optional">JPG / PNG / WEBP，不超过 15 MB；不占 AI 生成额度</span>
                  </div>
                )}

                {image.asset_id ? (
                  <div className="image-preview">
                    <img
                      src={`/api/slides/assets/${image.asset_id}`}
                      alt={image.alt || "本页配图"}
                    />
                    <small>
                      当前为{image.position === "full" ? "整页背景" : "右侧插图"}；
                      会出现在「预览 PPT」和下载的 .pptx 里。
                    </small>
                  </div>
                ) : null}
                {imageError && <p className="script-note error">{imageError}</p>}
                {imageNote && <p className="script-note">{imageNote}</p>}
              </div>
            ) : null}
          </div>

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
