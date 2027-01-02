"""Render QA fixtures through the project's own normalizer, storage, asset store and renderer."""
import argparse
import io
import json
import re
import statistics
import subprocess
import sys
import tempfile
import time
import zipfile
from copy import deepcopy
from pathlib import Path

from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
from backend import slides
from backend.sessions import SessionStore
from backend.slide_assets import SlideAssetStore


def save(path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def inspect(data, source):
    deck = Presentation(io.BytesIO(data))
    counts = {"slides": len(deck.slides), "text": 0, "table": 0, "chart": 0, "picture": 0}
    notes, visible, chart_data, changed = [], [], [], []
    for number, slide in enumerate(deck.slides, 1):
        text = []
        for shape in slide.shapes:
            if shape.has_chart:
                counts["chart"] += 1
                chart_data.extend(list(shape.chart.series[0].values))
            if shape.has_table:
                counts["table"] += 1
            if shape.shape_type == MSO_SHAPE_TYPE.PICTURE:
                counts["picture"] += 1
            if shape.has_text_frame and shape.text:
                counts["text"] += 1
                text.append(shape.text)
        if 2 <= number <= 1 + len(source["slides"]):
            original = source["slides"][number-2]
            notes.append(slide.notes_slide.notes_text_frame.text.strip() == original["note"].strip())
            if original.get("image"):
                visible.append({"page": number, "shown": [b in "\n".join(text) for b in original["bullets"]]})
        editable = next((s for s in slide.shapes if s.has_text_frame and s.text.strip()), None)
        if editable is not None:
            editable.text = f"复核-{number}"
            changed.append(number)
    stream = io.BytesIO()
    deck.save(stream)
    again = Presentation(stream)
    editable_pages = sum(any(s.has_text_frame and s.text == f"复核-{n}" for s in again.slides[n-1].shapes)
                         for n in changed)
    return dict(counts, edit_reopen=editable_pages, notes_matched=sum(notes),
                image_lines=visible, chart_values=chart_data)


def shareable(data):
    """只处理测试副本。去除文件属性及渲染器写入的本地路径，不改动可见内容。"""
    output = io.BytesIO()
    changes = 0
    with zipfile.ZipFile(io.BytesIO(data)) as src, zipfile.ZipFile(output, "w") as dst:
        for entry in src.namelist():
            if entry.endswith("/"):
                continue
            raw = src.read(entry)
            if entry.endswith(".xlsx"):
                raw, count = shareable(raw)
                changes += count
            if entry == "docProps/core.xml":
                raw = b'<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties"/>'
            if entry.endswith(".xml"):
                raw, count = re.subn(rb'descr="(?:[A-Za-z]:[\\/]|/|file:)[^"]*"', b'descr="Sample image"', raw)
                changes += count
            if entry.endswith((".xml", ".rels")) and re.search(
                rb'(?:[A-Za-z]:[\\/]Users[\\/]|[\\/]AppData[\\/]|/home/|/tmp/|file:///|TargetMode="External")',
                raw, re.I
            ):
                raise ValueError("发现本地路径或外部引用，已阻止输出。")
            dst.writestr(zipfile.ZipInfo(entry), raw, compress_type=zipfile.ZIP_DEFLATED)
    return output.getvalue(), changes


def run(out):
    out.mkdir(parents=True, exist_ok=False)
    decks = out / "decks"
    decks.mkdir()
    meta = {"base": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
            "python": sys.version.split()[0],
            "node": subprocess.check_output(["node", "-v"], text=True).strip(), "runs": []}
    assets = {}
    with tempfile.TemporaryDirectory() as work:
        folder = Path(work)
        store = SessionStore(folder / "qa.sqlite")
        library = SlideAssetStore(folder)
        try:
            for name in ("icon-512", "maskable-512"):
                raw = (ROOT / "frontend" / "public" / "icons" / f"{name}.png").read_bytes()
                assets[name] = library.save_bytes("qa", raw, source="upload")["id"]
            fixtures = {}
            for sample in sorted((HERE / "samples").glob("S?")):
                raw = json.loads((sample / "outline.json").read_text(encoding="utf-8"))
                source = (sample / "source.txt").read_text(encoding="utf-8")
                auto = slides.fallback_outline(source, raw["title"])
                save(out / f"{sample.name}-fallback.json", auto)
                for item in raw["slides"]:
                    if item.get("image"):
                        img = item["image"]
                        img["asset_id"] = assets[img["asset_id"]]
                normal = slides.normalize_outline(raw, allow_image_draft=True)
                project = store.create_slide_project("qa", normal, script=source)
                reopened = store.get_slide_project(project["id"], "qa")
                assert reopened["outline"] == normal and reopened["script"] == source
                resolved = library.resolve_outline(slides.normalize_outline(reopened["outline"]), "qa")
                fixtures[sample.name] = (raw, resolved)
            for theme in ("classic", "paper", "blue", "mono", "warm", "neon", "red"):
                for label, (original, outline) in fixtures.items():
                    name = f"{label}-{theme}"
                    row = {"name": name, "history_match_normalized": True,
                           "before": [len(x["bullets"]) for x in original["slides"]],
                           "normalized": [len(x["bullets"]) for x in outline["slides"]]}
                    start = time.perf_counter()
                    try:
                        data = slides.render_pptx(outline, theme)
                        row["render_ms"] = round((time.perf_counter()-start)*1000, 2)
                        data, row["local_descriptions_removed"] = shareable(data)
                        (decks / (name + ".pptx")).write_bytes(data)
                        row.update(inspect(data, original))
                    except slides.SlideError as exc:
                        row["error"] = str(exc).splitlines()[0]
                    meta["runs"].append(row)
                    save(out / "run.json", meta)
            original, _ = fixtures["S3"]
            direct, _ = shareable(slides.render_pptx(original))
            (out / "S3-before-normalization.pptx").write_bytes(direct)
            meta["direct_chart"] = inspect(direct, original)["chart_values"]
            probe = deepcopy(fixtures["S1"][0])
            first = probe["slides"][0]
            first.update(background={"type": "gradient", "scrim": 0.55}, bullets=["核对**来源**", "文"*81])
            first["heading"] = "标题" * 31
            norm = slides.normalize_outline(probe, allow_image_draft=True)
            store.update_slide_project(project["id"], "qa", outline=norm, theme="paper")
            history = store.get_slide_project(project["id"], "qa")["outline"]
            got = history["slides"][0]
            raw_text = slides.render_pptx(history, "paper")
            visible_text = "\n".join(s.text for s in Presentation(io.BytesIO(raw_text)).slides[1].shapes if s.has_text_frame)
            meta["probe"] = {
                "heading_chars": [len(first["heading"]), len(got["heading"])],
                "bullet_chars": [len(first["bullets"][1]), len(got["bullets"][1])],
                "background_kept": got.get("background") == first["background"],
                "marker_kept": got["bullets"][0] == first["bullets"][0],
                "literal_stars_in_pptx": "**来源**" in visible_text}
            meta["full_probe"] = []
            _, image_deck = fixtures["S4"]
            for count in (2, 3, 4):
                sample = deepcopy(image_deck)
                image_slide = sample["slides"][2]
                image_slide["bullets"] = image_slide["bullets"][:count]
                content = slides.render_pptx(sample)
                pic_result = inspect(content, sample)["image_lines"][-1]
                meta["full_probe"].append({"input": count, "visible": sum(pic_result["shown"])})
            bad = {"slides": [{"heading": "例", "image": {"asset_id": "absent-asset"}}]}
            try:
                library.resolve_outline(bad, "qa")
            except ValueError as error:
                meta["missing_asset"] = str(error)
            save(out / "run.json", meta)
        finally:
            store.close()
            library.close()
    print("Exports", len(meta["runs"]), "first 10 median ms", statistics.median(
        row["render_ms"] for row in meta["runs"][:10] if "render_ms" in row))
    print("Probe", meta["probe"])
    print("Errors", [r["name"] for r in meta["runs"] if "error" in r])
    if any("error" in row for row in meta["runs"]):
        raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="新目录，避免覆盖先前的结果")
    run(parser.parse_args().output.resolve())
