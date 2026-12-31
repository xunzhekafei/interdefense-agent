"""只读检查本地 PPTX。页号从 1 开始，输出 JSON 供后端使用。"""
import argparse
import json
import sys
from collections import Counter
from importlib.metadata import version
from pathlib import Path
from time import perf_counter

from power_pptx import Presentation, audit


def inspect_deck(path, crosscheck=False):
    """计时仅覆盖读入、audit 与结果转换。交叉验证不计入耗时。"""
    path = Path(path)
    start = perf_counter()
    prs = Presentation(str(path))
    report = audit(prs).to_dict()
    for key in ("lint_issues", "font_warnings", "size_warnings", "broken_pictures"):
        for item in report[key]:
            item["slide"] += 1
    report["empty_slides"] = [s + 1 for s in report["empty_slides"]]
    report["elapsed_ms"] = round((perf_counter() - start) * 1000, 3)
    report["file"] = path.name
    report["power_pptx"] = version("power-pptx")
    report["counts"] = dict(Counter(i["code"] for i in report["lint_issues"]))
    if crosscheck:
        by_slide = [{"slide": n, **issue.to_dict()}
                    for n, slide in enumerate(prs.slides, 1)
                    for issue in slide.lint().issues]
        report["lint_matches_audit"] = by_slide == report["lint_issues"]
        if not report["lint_matches_audit"]:
            report["separate_lint"] = by_slide
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("paths", type=Path, nargs="+", help="PPTX 文件或目录（非递归）")
    parser.add_argument("--out", type=Path, help="写入新的 .json 报告，默认输出到终端")
    parser.add_argument("--crosscheck", action="store_true", help="用逐页 lint 复核")
    parser.add_argument("--fail-on-error", action="store_true", help="发现 error 时返回 1")
    args = parser.parse_args()
    files = []
    for src in args.paths:
        entries = sorted(src.iterdir()) if src.is_dir() else [src]
        matches = [f for f in entries if f.is_file() and f.suffix.lower() == ".pptx"
                   and not f.name.startswith("~$")]
        if not matches:
            parser.error(f"没有找到 PPTX 文件 {src}")
        files.extend(matches)
    if args.out and (args.out.suffix.lower() != ".json" or args.out.exists()):
        parser.error("请指定未使用的 .json 路径，避免覆盖文件")
    results, errors = [], []
    for f in files:
        try:
            results.append(inspect_deck(f, args.crosscheck))
        except Exception as exc:
            errors.append({"file": f.name, "error": f"{type(exc).__name__} {exc}"})
    data = json.dumps({"decks": results, "read_errors": errors}, ensure_ascii=False, indent=2)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        with args.out.open("x", encoding="utf-8") as stream:
            stream.write(data + "\n")
        for r in results:
            print(r["file"], r["total_slides"], "页", r["counts"], r["elapsed_ms"], "ms")
        for e in errors:
            print(e["file"], e["error"], file=sys.stderr)
    else:
        print(data)
    if errors or any(r.get("lint_matches_audit") is False for r in results):
        return 2
    return int(args.fail_on_error and any(r["has_errors"] for r in results))


if __name__ == "__main__":
    sys.exit(main())
