import { useCallback, useEffect, useState } from "react";

import {
  deleteSlideProject,
  getSlideProject,
  listSlideProjects,
  type SlideProject,
  type SlideProjectSummary,
} from "../api";
import { THEMES } from "../slideOptions";

function themeName(id: string): string {
  return THEMES.find((item) => item.id === id)?.name ?? id;
}

function formatTime(value: string): string {
  if (!value) return "";
  return value.replace("T", " ").slice(0, 16);
}

/** PPT 大纲历史：生成过的大纲都会自动保存，可回来继续改。 */
export default function SlideHistoryView({
  onOpen,
  onNew,
}: {
  onOpen: (project: SlideProject) => void;
  onNew: () => void;
}) {
  const [items, setItems] = useState<SlideProjectSummary[] | null>(null);
  const [error, setError] = useState("");
  const [busyId, setBusyId] = useState("");

  const load = useCallback(async () => {
    setError("");
    try {
      setItems(await listSlideProjects());
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "读取历史大纲失败");
      setItems([]);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const open = async (id: string) => {
    if (busyId) return;
    setBusyId(id);
    setError("");
    try {
      onOpen(await getSlideProject(id));
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "打开大纲失败");
    } finally {
      setBusyId("");
    }
  };

  const remove = async (id: string, title: string) => {
    if (busyId) return;
    if (!window.confirm(`删除「${title || "未命名答辩"}」的大纲？删除后不能恢复。`)) return;
    setBusyId(id);
    setError("");
    try {
      await deleteSlideProject(id);
      await load();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "删除失败");
    } finally {
      setBusyId("");
    }
  };

  return (
    <div className="slides-page">
      <div className="slides-head">
        <div>
          <span className="eyebrow">SLIDE OUTLINE HISTORY</span>
          <h2>PPT 大纲记录</h2>
          <p>生成过的大纲会自动保存；打开后可以继续改标题、要点、版式、配图，再预览或下载。</p>
        </div>
        <button type="button" className="primary" onClick={onNew}>
          ＋ 新建一份
        </button>
      </div>

      {error && <p className="script-note error">{error}</p>}

      {items === null ? (
        <p className="script-note">正在读取…</p>
      ) : items.length === 0 ? (
        <section className="slides-section">
          <p className="script-note">还没有保存过 PPT 大纲。去「生成 PPT」上传讲稿生成第一份吧。</p>
        </section>
      ) : (
        <div className="project-list">
          {items.map((item) => (
            <article className="project-card" key={item.id}>
              <div className="project-main">
                <h3>{item.title || "未命名答辩"}</h3>
                <div className="project-meta">
                  <span className="layout-tag">{themeName(item.theme)}</span>
                  <span>{item.slide_count} 页</span>
                  {item.has_images && <span className="image-tag">含配图</span>}
                  <span className="optional">更新于 {formatTime(item.updated_at)}</span>
                </div>
              </div>
              <div className="project-actions">
                <button
                  type="button"
                  className="primary"
                  onClick={() => void open(item.id)}
                  disabled={busyId !== ""}
                >
                  {busyId === item.id ? "正在打开…" : "继续编辑"}
                </button>
                <button
                  type="button"
                  className="secondary"
                  onClick={() => void remove(item.id, item.title)}
                  disabled={busyId !== ""}
                >
                  删除
                </button>
              </div>
            </article>
          ))}
        </div>
      )}
    </div>
  );
}
