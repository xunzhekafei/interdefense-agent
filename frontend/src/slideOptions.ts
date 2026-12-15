/** 生成 PPT 用的共享类型与选项：输入页、大纲页都用这里。 */

export type SlideImage = {
  source: "ai" | "upload";
  prompt?: string;
  /** 用户补充的配图要点：生成描述时优先参考 */
  focus?: string;
  /** 要出现在画面里的短标签（顿号或换行分隔） */
  labels?: string;
  /** 生成后由后端返回；未生成前为空字符串，预览/下载时后端会忽略 */
  asset_id: string;
  position: "side" | "full";
  alt?: string;
};

export type SlideAsset = {
  id: string;
  url: string;
  width: number;
  height: number;
  bytes: number;
  source: string;
  prompt?: string;
  created_at?: string;
};

export type OutlineSlide = {
  heading: string;
  bullets: string[];
  note: string;
  layout?: string;
  image?: SlideImage;
};

export type SlideOutline = {
  title: string;
  subtitle: string;
  slides: OutlineSlide[];
};

// 与 tools/deck/themes.js 对应
export const THEMES = [
  { id: "classic", name: "经典深绿", colors: ["#172C2C", "#6F8F6F", "#F7F8F5"] },
  { id: "blue", name: "科技蓝", colors: ["#0A1A33", "#006EFF", "#2BAEFF"] },
  { id: "red", name: "中国红", colors: ["#7B0B11", "#D21305", "#FFFBF8"] },
  { id: "neon", name: "科技霓虹", colors: ["#0B1E20", "#0EEAD5", "#45F8B5"] },
  { id: "paper", name: "学术简约", colors: ["#1F2A33", "#3B5B7A", "#FFFFFF"] },
  { id: "mono", name: "黑白极简", colors: ["#111111", "#9A9A9A", "#FFFFFF"] },
  { id: "warm", name: "暖色汇报", colors: ["#3A2F28", "#B4643C", "#FBF7F0"] },
];

// 与 backend/slides.py 的 LAYOUTS、tools/deck/build_deck.js 的分支对应
export const LAYOUT_GROUPS = [
  { label: "基础", items: [{ id: "bullets", label: "要点" }] },
  {
    label: "并列模块",
    items: [
      { id: "cards", label: "卡片（自动 2–4）" },
      { id: "cards2", label: "两块卡片" },
      { id: "cards3", label: "三块卡片" },
      { id: "cards4", label: "四块卡片" },
    ],
  },
  {
    label: "长文分栏",
    items: [
      { id: "columns2", label: "两栏长文" },
      { id: "columns3", label: "三栏长文" },
      { id: "columns4", label: "四栏长文" },
    ],
  },
  {
    label: "流程与阶段",
    items: [
      { id: "process", label: "流程步骤" },
      { id: "timeline", label: "时间线" },
    ],
  },
  {
    label: "数据",
    items: [
      { id: "stats", label: "数据指标" },
      { id: "chart", label: "柱状图" },
    ],
  },
  {
    label: "结构关系",
    items: [
      { id: "icon", label: "图标卡片" },
      { id: "center", label: "中心辐射" },
      { id: "compare", label: "对比表" },
      { id: "table", label: "表格" },
    ],
  },
  {
    label: "特殊页",
    items: [
      { id: "quote", label: "金句页" },
      { id: "section", label: "章节分隔页" },
      { id: "agenda", label: "目录页" },
    ],
  },
];

export const LAYOUT_LABELS: Record<string, string> = Object.fromEntries(
  LAYOUT_GROUPS.flatMap((group) => group.items.map((item) => [item.id, item.label])),
);

export function layoutLabel(id?: string): string {
  return LAYOUT_LABELS[id ?? "bullets"] ?? id ?? "要点";
}
