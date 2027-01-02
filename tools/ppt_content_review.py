"""只读核对原始讲稿与未归一化的大纲。只依赖标准库，不调用模型。"""
import argparse
import json
import re
import sys
import unicodedata
from decimal import Decimal
from pathlib import Path

# 基线 3c12de3。共享渲染规则变更后，请用边界样本重新核对。
LIMITS = {
    "section": 1, "quote": 1, "cards": 4, "cards2": 2, "cards3": 3, "cards4": 4,
    "columns2": 2, "columns3": 3, "columns4": 4, "process": 4, "timeline": 5,
    "stats": 4, "icon": 3, "center": 5, "agenda": 6, "chart": 8,
}
GENERIC = {"背景", "研究背景", "问题", "方法", "结果", "结论", "研究方法", "实验结果", "讨论",
           "总结", "展望", "数据分析", "结果分析", "项目介绍", "引言", "研究意义", "目录",
           "results", "conclusion", "introduction", "methods", "background"}
NUMBER = re.compile(
    r"(?<![\d.])(?P<num>[+−-]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?|\.\d+)"
    r"\s*(?P<unit>个百分点|千克|分钟|小时|毫秒|公里|万元|万人|%|秒|人|个|组|项|次|页|元|分|例|条|步|倍|年|天|米|所|kg|ms|GB|MB)?"
)
NEGATION = re.compile(r"并没有|没有|并非|不是|不可|不应|不得|不会|不能|未能|禁止|无法|不(?!同)|未|无")
SPLIT = re.compile(r"[。！？!?；;，,、\n]+")
MARK = re.compile(r"\*\*([^*\n]+?)\*\*")


def compact(text):
    return "".join(text.split())


def quantities(text):
    pairs = {}
    for match in NUMBER.finditer(unicodedata.normalize("NFKC", text)):
        value = Decimal(match["num"].replace(",", "").replace("−", "-"))
        unit = match["unit"] or ""
        pairs[(value, unit)] = compact(match[0])
    return pairs


def check_polarity(original, claim):
    """仅对相同或近似的短语给出候选。缺失整句话时不能可靠推断。"""
    if not original or not claim:
        return False
    parts = [compact(x) for x in SPLIT.split(original) if x.strip()]
    for phrase in SPLIT.split(compact(claim)):
        clean = NEGATION.sub("", phrase)
        if len(clean) < 2 or any(phrase in part and bool(NEGATION.search(part)) == bool(NEGATION.search(phrase))
                                 for part in parts):
            continue
        for part in parts:
            if bool(NEGATION.search(part)) == bool(NEGATION.search(phrase)):
                continue
            other = NEGATION.sub("", part)
            if len(other) < 2:
                continue
            # 只匹配否定词之后的谓语，避免把相同主语当作同一判断。
            negative, positive = (part, clean) if NEGATION.search(part) else (phrase, other)
            predicate = NEGATION.split(negative, maxsplit=1)[1]
            if clean == other or (len(predicate) >= 3 and predicate in positive):
                return True
            if any(predicate[i:i + 4] in positive for i in range(len(predicate) - 3)):
                return True
    return False


def source_index(source):
    lines = source.splitlines()
    flat = [compact(line) for line in lines]
    return "".join(flat), [i for i, line in enumerate(flat, 1) for _ in line]


def review(source, outline):
    """返回 JSON 可序列化的复核提示，不修改两个输入。"""
    if not isinstance(source, str) or not source.strip():
        raise ValueError("需要非空讲稿。")
    if not isinstance(outline, dict) or not isinstance(outline.get("slides"), list):
        raise ValueError("大纲必须是含 slides 数组的 JSON 对象。")
    slides = outline["slides"]
    if not slides:
        raise ValueError("大纲没有正文页。")
    result = {"version": 1, "ghost_deck": [], "pages": [], "issues": []}
    flat, lines = source_index(source)
    all_numbers = quantities(source)
    seen = {}

    def issue(page, field, code, reason):
        result["issues"].append(dict(page=page, field=field, code=code, reason=reason))

    def capacity(page, field, size, maximum):
        if size > maximum:
            issue(page, field, "capacity.limit", f"输入 {size}，基线上限 {maximum}。建议先拆页或精简，保留原稿供确认。")

    def numbers(page, field, text, reference):
        missing, elsewhere = [], []
        for (value, unit), raw in quantities(text).items():
            # 图表标签和表格列可能单独标注单位，裸值只能核对数值。
            def found(ref):
                return ((value, unit) in ref if unit else any(key[0] == value for key in ref))
            if not found(all_numbers):
                missing.append(raw)
            elif reference is not None and not found(reference):
                elsewhere.append(raw)
        for code, values, reason in [
            ("number.source", missing, "原稿未找到同值和单位"),
            ("number.note", elsewhere, "原稿其他位置有该数值，本页备注未找到"),
        ]:
            if values:
                issue(page, field, code, f"{reason}，请核对 {'、'.join(values)}。")

    capacity(0, "slides", len(slides), 15)
    for field, maximum in (("title", 80), ("subtitle", 120)):
        text = outline.get(field, "")
        if not isinstance(text, str):
            raise ValueError(f"{field} 应为字符串。")
        capacity(0, field, len(text.strip()), maximum)
        numbers(0, field, text, None)

    for index, row in enumerate(slides):
        page = index + 2
        if not isinstance(row, dict):
            raise ValueError(f"第 {page} 页需为对象。")
        for key in ("heading", "note", "layout"):
            if not isinstance(row.get(key, ""), str):
                raise ValueError(f"第 {page} 页的 {key} 应为字符串。")
        heading = row.get("heading", "").strip()
        note = row.get("note", "").strip()
        layout = row.get("layout", "bullets").strip().lower()
        bullets = row.get("bullets", [])
        if not isinstance(bullets, list) or not all(isinstance(b, str) for b in bullets):
            raise ValueError(f"第 {page} 页的 bullets 需要字符串数组。")
        result["ghost_deck"].append(dict(page=page, index=index, heading=heading))
        simple = compact(heading).casefold().strip("：:。.!！?？")
        if not simple:
            issue(page, "heading", "heading.missing", "未提供有效标题。")
        elif simple in GENERIC or re.fullmatch(r"第[一二三四五六七八九十\d]+部分", simple):
            issue(page, "heading", "heading.generic", "标题只有栏目名称，建议说明对象和发现。")
        elif heading.endswith(("?", "？")):
            issue(page, "heading", "heading.question", "疑问句尚未交代回答，请按演示目的复核。")
        if simple and simple in seen:
            issue(page, "heading", "heading.repeat", f"与第 {seen[simple]} 页标题重复，请核对两页分工。")
        seen.setdefault(simple, page)
        if len(compact(heading)) > 20:
            issue(page, "heading", "heading.length", "标题超过学术模式建议的 20 字，请复核可读性。")
        capacity(page, "heading", len(heading), 60)
        capacity(page, "note", len(note), 800)
        needle = compact(note)
        pos = flat.find(needle) if needle else -1
        location = None
        if pos >= 0:
            location = [lines[pos], lines[pos + len(needle) - 1]]
            if flat.find(needle, pos + 1) >= 0:
                issue(page, "note", "note.multiple", "原文有多处相同摘录，仅列首处。")
        else:
            issue(page, "note", "note.unmatched" if needle else "note.missing",
                  "去除空白后未找到连续原句。" if needle else "缺少原文备注。")
            if needle:
                numbers(page, "note", note, None)
                if check_polarity(source, note):
                    issue(page, "note", "negation.review", "与原稿相似短语的否定形式不同，请复核。")
        result["pages"].append(dict(page=page, source_lines=location))
        local = quantities(note) if location else None
        basis = note if location else source
        nonempty = sum(bool(b.strip()) for b in bullets)
        capacity(page, "bullets", nonempty, 6)
        image = row.get("image") or {}
        if not isinstance(image, dict):
            raise ValueError(f"第 {page} 页的 image 应为对象。")
        if image.get("asset_id"):
            limit = 1 if image.get("position") == "full" else 5
        else:
            limit = LIMITS.get(layout, 6)
        if limit < 6 and nonempty > limit:
            issue(page, "bullets", "capacity.layout",
                  f"当前版式最多显示 {limit} 条，实际 {nonempty} 条。请复查导出时有无遗漏。")
        highlights = 0
        for number, bullet in enumerate(bullets):
            field = f"bullets[{number}]"
            capacity(page, field, len(bullet.strip()), 80)
            matches = list(MARK.finditer(bullet))
            highlights += len(matches)
            if "**" in MARK.sub("", bullet) or any(not m[1].strip() for m in matches):
                issue(page, field, "emphasis.syntax", "强调符号未成对或内容为空，请手动检查。")
            if layout == "chart" and not image.get("asset_id") and bullet.strip():
                if not re.fullmatch(r".+[：:]\s*-?[0-9]+(?:\.[0-9]+)?\s*%?", bullet.strip()):
                    issue(page, field, "chart.parse", "基线图表要求“标签：数值”，此条可能被跳过。")
        if highlights > 2:
            issue(page, "bullets", "emphasis.count", f"本页有 {highlights} 处强调，建议保留最重要的一两处。")
        for field, raw in [("heading", heading)] + [(f"bullets[{n}]", b) for n, b in enumerate(bullets)]:
            text = MARK.sub(r"\1", raw)
            numbers(page, field, text, local)
            if check_polarity(basis, text):
                issue(page, field, "negation.review", "与依据中相似短语的否定形式不同，请人工对照。")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", required=True, type=Path, help="UTF-8 原稿")
    parser.add_argument("--outline", required=True, type=Path, help="原始 JSON 大纲")
    parser.add_argument("--ghost-only", action="store_true", help="仅列出标题，不显示要点和备注")
    args = parser.parse_args()
    try:
        src = args.source.read_text(encoding="utf-8-sig")
        deck = json.loads(args.outline.read_text(encoding="utf-8-sig"))
        data = review(src, deck)
    except (OSError, ValueError) as exc:
        message = ("输入文件无法读取，请检查路径与权限。" if isinstance(exc, OSError)
                   else "输入不是有效的 UTF-8 文本。" if isinstance(exc, UnicodeError)
                   else "大纲 JSON 格式错误。" if isinstance(exc, json.JSONDecodeError) else str(exc))
        print(json.dumps({"error": message}, ensure_ascii=False), file=sys.stderr)
        return 2
    print(json.dumps(data["ghost_deck"] if args.ghost_only else data, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    sys.exit(main())
