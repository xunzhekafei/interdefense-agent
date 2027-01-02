"""将一次复测的输入、导出和审计结果汇成逐页记录。"""
import argparse
import csv
import json
import statistics
import sys
from collections import Counter
from pathlib import Path

from pptx import Presentation

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from ppt_content_review import review


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def save(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def summary(folder, result):
    result.mkdir(parents=True, exist_ok=False)
    run = read(folder / "run.json")
    rows = run["runs"]
    auditing = read(folder / "audit.json")
    preview = read(folder / "preview.json")
    cases = sorted((HERE / "samples").glob("S?"))
    title_sets = ["# 标题串读复核表", "", "先独立写下问题、方法、发现和限制。两人完成后再对照原稿，记录分歧。"]
    reports = {}
    for case in cases:
        text = (case / "source.txt").read_text(encoding="utf8")
        data = review(text, read(case / "outline.json"))
        reports[case.name] = data
        title_sets.extend(["", f"## {case.name}", ""])
        title_sets.extend(f"- 第 {p['page']} 页　{p['heading']}" for p in data["ghost_deck"])
        title_sets.extend(["", "复述与疑问　____", ""])
    save(result / "content.json", reports)
    (result / "ghost-deck.md").write_text("\n".join(title_sets).strip() + "\n", encoding="utf8")
    old = ROOT / "ppt-eval/research/work/W2"
    checks = {}
    for item in ("S1-A", "S2-A", "S3-B", "S1-D", "S2-D", "S3-D"):
        text = (old / f"{item[:2]}.txt").read_text(encoding="utf8")
        checks[item] = review(text, read(old / item / "outline.json"))["issues"]
    save(result / "previous-cases.json", checks)
    all_decks = auditing["decks"]
    by_name = {p["name"]: p for p in preview}
    totals = Counter()
    with (result / "warnings.csv").open("w", newline="", encoding="utf-8-sig") as fp:
        writer = csv.writer(fp)
        writer.writerow(["文件", "页码", "类别", "对象", "文本或字体", "对比度", "质检阈值", "处置建议"])
        for entry in all_decks:
            name = entry["file"]
            prs = Presentation(folder / "decks" / name)
            for issue in entry["lint_issues"]:
                page = issue["slide"]
                code = issue["code"]
                totals[code] += 1
                names = issue.get("shapes", [])
                text = " / ".join(sh.text for sh in prs.slides[page-1].shapes
                                  if sh.has_text_frame and sh.name in names and sh.text)
                if code == "LowContrast":
                    if text in ("InterDefense Studio", "答辩汇报") or " / " in text:
                        suggestion = "按当前背景复测页眉、页脚或页码的小字颜色，未豁免。"
                    else:
                        suggestion = "对照实际填充或遮罩核实文字颜色，未豁免。"
                elif code == "ShapeCollision" and name.startswith("S4-") and page == 4 and set(names) == {"Image 0", "Shape 0"}:
                    suggestion = "整页图与遮罩有意叠放。单独核对正文是否完整。"
                else:
                    suggestion = "需在导出的文件中逐项核实。"
                writer.writerow([name, page, code, " / ".join(names), text,
                                 round(issue["ratio"], 3) if "ratio" in issue else "",
                                 issue.get("threshold", ""), suggestion])
            for warning in entry["font_warnings"]:
                totals["font_warnings"] += 1
                writer.writerow([name, warning["slide"], "font_warnings", "", warning["font"], "", "",
                                 "核对目标机字体及替换情况，字体提示本身不能证明显示错误。"])
    with (result / "matrix.csv").open("w", encoding="utf-8-sig", newline="") as fp:
        writer = csv.writer(fp)
        writer.writerow(["样例和主题", "导出毫秒", "页数", "改字后重开页数", "原文备注数", "图表数据条数",
                         "图表合计", "配图页展示条数/输入条数", "预览毫秒", "读取状态"])
        for row in rows:
            values = row.get("chart_values", [])
            ratios = " / ".join(f"p{x['page']} {sum(x['shown'])}/{len(x['shown'])}" for x in row.get("image_lines", []))
            writer.writerow([row["name"], row.get("render_ms"), row.get("slides"), row.get("edit_reopen"),
                             row.get("notes_matched"), len(values) or "", sum(values) if values else "",
                             ratios, by_name.get(row["name"], {}).get("export_ms", ""), row.get("error", "已读取")])
    subset = [p for p in preview if p["name"] in {x["name"] for x in rows}]
    elapsed = [p["render_ms"] for p in rows if "render_ms" in p]
    save(result / "summary.json", dict(
        commit=run["base"], exports=len(elapsed), attempted=len(rows),
        p50_first_ten_ms=statistics.median(elapsed[:10]) if len(elapsed) >= 10 else None,
        p50_render_ms=statistics.median(elapsed) if elapsed else None,
        editable_pages=sum(p.get("edit_reopen", 0) for p in rows),
        rendered_pages=sum(p["pages"] for p in subset),
        preview_median_ms=statistics.median(p["export_ms"] for p in subset) if subset else None,
        shape_count=sum(p["boxes"] for p in subset), height_warnings=sum(len(p["high"]) for p in subset),
        audit_count=len(all_decks), audit_problems=dict(totals), audit_errors=sum(p["has_errors"] for p in all_decks),
        crosscheck_ok=sum(bool(p["lint_matches_audit"]) for p in all_decks), read_errors=auditing["read_errors"]))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("result", type=Path)
    opt = parser.parse_args()
    summary(opt.run, opt.result)
