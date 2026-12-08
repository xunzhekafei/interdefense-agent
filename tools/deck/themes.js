/**
 * 内置 PPT 主题。
 *
 * 只做配色、字体和封面/正文/结尾的气质差异，版式保持一致——目标是「顺手」，
 * 不是做一套设计系统。新增主题只要在这里加一组颜色，并在后端 THEME_IDS 里登记。
 *
 * 颜色都是十六进制字符串、不带 #（pptxgenjs 的要求）。
 */
const THEMES = {
  classic: {
    name: "经典深绿",
    palette: ["2F4A3D", "6F8F6F", "4C6B5A", "9ABE78"],
    soft: "EDF1E8",
    onPalette: "FFFFFF",
    headFont: "Microsoft YaHei",
    bodyFont: "Microsoft YaHei",
    cover: { bg: "172C2C", title: "EAF1EC", subtitle: "B7C9C1", footer: "92AAA2", rule: "6F8F6F" },
    content: { bg: "F7F8F5", heading: "172C2C", text: "243B3B", accent: "6F8F6F", footer: "6B7A72" },
    end: { bg: "172C2C", title: "EAF1EC", subtitle: "B7C9C1" },
  },
  paper: {
    name: "学术简约",
    palette: ["3B5B7A", "5B7FA3", "2C4A66", "7A9BB8"],
    soft: "EEF3F8",
    onPalette: "FFFFFF",
    headFont: "Microsoft YaHei",
    bodyFont: "Microsoft YaHei",
    cover: { bg: "FFFFFF", title: "1F2A33", subtitle: "5B6B77", footer: "8A98A3", rule: "3B5B7A" },
    content: { bg: "FFFFFF", heading: "1F2A33", text: "2B3A44", accent: "3B5B7A", footer: "8A98A3" },
    end: { bg: "1F2A33", title: "FFFFFF", subtitle: "C9D3DB" },
  },
  mono: {
    name: "黑白极简",
    palette: ["111111", "333333", "555555", "777777"],
    soft: "F2F2F2",
    onPalette: "FFFFFF",
    headFont: "Microsoft YaHei",
    bodyFont: "Microsoft YaHei",
    cover: { bg: "111111", title: "FFFFFF", subtitle: "C9C9C9", footer: "8A8A8A", rule: "9A9A9A" },
    content: { bg: "FFFFFF", heading: "111111", text: "2B2B2B", accent: "111111", footer: "8A8A8A" },
    end: { bg: "111111", title: "FFFFFF", subtitle: "C9C9C9" },
  },
  neon: {
    name: "科技霓虹",
    palette: ["0EEAD5", "45F8B5", "08AA9B", "6DF2E1"],
    soft: "0F2A2C",
    onPalette: "0B1E20",
    headFont: "Microsoft YaHei",
    bodyFont: "Microsoft YaHei",
    cover: { bg: "0B1E20", title: "E8FFFB", subtitle: "9FE8DC", footer: "6FA89F", rule: "0EEAD5" },
    content: { bg: "0B1E20", heading: "E8FFFB", text: "CFE9E3", accent: "0EEAD5", footer: "6FA89F" },
    end: { bg: "061214", title: "E8FFFB", subtitle: "9FE8DC" },
  },
  blue: {
    name: "科技蓝",
    palette: ["006EFF", "2BAEFF", "2542C5", "73E3FF"],
    soft: "EAF2FF",
    onPalette: "FFFFFF",
    headFont: "Microsoft YaHei",
    bodyFont: "Microsoft YaHei",
    cover: { bg: "0A1A33", title: "EAF3FF", subtitle: "9DBBDE", footer: "6C89AD", rule: "2BAEFF" },
    content: { bg: "F5F9FF", heading: "0A1A33", text: "1E3350", accent: "006EFF", footer: "6C89AD" },
    end: { bg: "0A1A33", title: "EAF3FF", subtitle: "9DBBDE" },
  },
  red: {
    name: "中国红",
    palette: ["D21305", "E04B3F", "9E0C03", "F2A79E"],
    soft: "FBEDE9",
    onPalette: "FFFFFF",
    headFont: "Microsoft YaHei",
    bodyFont: "Microsoft YaHei",
    cover: { bg: "7B0B11", title: "FFF6F0", subtitle: "F0C9BF", footer: "C99A90", rule: "D21305" },
    content: { bg: "FFFBF8", heading: "5B0B0B", text: "3A1A16", accent: "D21305", footer: "A8756B" },
    end: { bg: "5B0B0B", title: "FFF6F0", subtitle: "F0C9BF" },
  },
  warm: {
    name: "暖色汇报",
    palette: ["B4643C", "D08A5A", "8A4A2B", "E0B48C"],
    soft: "F6EDE4",
    onPalette: "FFFFFF",
    headFont: "Microsoft YaHei",
    bodyFont: "Microsoft YaHei",
    cover: { bg: "FBF7F0", title: "3A2F28", subtitle: "6B5A4E", footer: "8A7768", rule: "B4643C" },
    content: { bg: "FBF7F0", heading: "3A2F28", text: "4A3C33", accent: "B4643C", footer: "8A7768" },
    end: { bg: "3A2F28", title: "FBF7F0", subtitle: "D8C7B8" },
  },
};

const DEFAULT_THEME = "classic";

module.exports = { THEMES, DEFAULT_THEME };
