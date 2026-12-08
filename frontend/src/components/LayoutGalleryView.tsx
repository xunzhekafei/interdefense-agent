import { useState } from "react";

import { LAYOUT_GROUPS } from "../slideOptions";

/** 每种版式的一句话说明：解决什么问题、什么时候选它。 */
const DESCRIPTIONS: Record<string, string> = {
  bullets: "普通要点页，文字较多时用",
  cards: "2–4 块并列模块，自动排布",
  cards2: "两块并列，适合对比或双栏要点",
  cards3: "三块并列，最常见的结构",
  cards4: "四块并列（2×2）",
  columns2: "两栏长文，每栏可写一段",
  columns3: "三栏长文",
  columns4: "四栏长文（2×2）",
  process: "带箭头的步骤流程",
  timeline: "阶段时间线",
  stats: "2–4 个大数字指标",
  icon: "带序号圆标的卡片",
  center: "中心模块 + 分支结构",
  compare: "两项方案对比表",
  table: "通用表格（第一行表头）",
  chart: "柱状图（标签：数值）",
  quote: "一句话金句页",
  section: "章节分隔页",
  agenda: "目录页（2×3）",
};

/**
 * 版式画廊：把每种内容页长什么样摆出来，避免用户在下拉里盲选。
 * 示例图由同一个渲染器生成，主题固定为经典深绿。
 */
export default function LayoutGalleryView({ onBack }: { onBack: () => void }) {
  const [active, setActive] = useState<string | null>(null);

  return (
    <div className="gallery-page">
      <div className="gallery-head">
        <div>
          <span className="eyebrow">LAYOUT GALLERY</span>
          <h2>PPT 版式预览</h2>
          <p>
            19 种内容页版式，示例使用「经典深绿」主题。生成大纲后每一页都可以挑一种；
            下载的 PPT 仍可继续编辑。
          </p>
        </div>
        <button type="button" className="secondary" onClick={onBack}>返回生成 PPT</button>
      </div>

      {LAYOUT_GROUPS.map((group) => (
        <section className="gallery-group" key={group.label}>
          <h3>{group.label}</h3>
          <div className="gallery-grid">
            {group.items.map((item) => (
              <button
                type="button"
                className="gallery-card"
                key={item.id}
                onClick={() => setActive(item.id)}
              >
                <img
                  src={`/layouts/${item.id}.jpg`}
                  alt={`${item.label}版式示例`}
                  loading="lazy"
                />
                <div>
                  <strong>{item.label}</strong>
                  <small>{DESCRIPTIONS[item.id] ?? ""}</small>
                </div>
              </button>
            ))}
          </div>
        </section>
      ))}

      {active && (
        <div
          className="gallery-lightbox"
          role="dialog"
          aria-modal="true"
          onClick={() => setActive(null)}
        >
          <img src={`/layouts/${active}.jpg`} alt="版式示例大图" />
          <button type="button" aria-label="关闭预览" onClick={() => setActive(null)}>×</button>
        </div>
      )}
    </div>
  );
}
