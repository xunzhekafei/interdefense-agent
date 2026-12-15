# -*- coding: utf-8 -*-
"""PPT 大纲与渲染：规范化、规则兜底、目录条目清理、渲染链路。"""
import io
import shutil
import zipfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.app import create_app
from backend.slides import (BUILD_SCRIPT, DECK_DIR, SlideError, fallback_outline,
                            normalize_outline, preview_pages, render_pptx,
                            strip_directory_entries)

SCRIPT = """## 研究背景
大学生在做课程汇报前普遍缺少练习机会，问题往往到正式场合才暴露。

## 研究方法
我设计了一个基于大语言模型的追问系统，先用规则把讲稿切成陈述单元。

## 实验结果
系统在 15 名同学上做了测试，平均报告评分 8.1 分。

## 创新点
把追问锚定到讲稿的具体段落，而不是只针对上一句话。
"""


def _has_node() -> bool:
    return shutil.which("node") is not None and (DECK_DIR / "node_modules" / "pptxgenjs").is_dir()


def test_normalize_caps_and_drops_empty():
    raw = {
        "title": "T",
        "slides": [
            {"heading": "一", "bullets": ["a"] * 10, "note": "n"},
            {"heading": "", "bullets": [], "note": "空页"},
            "不是对象",
        ],
    }
    outline = normalize_outline(raw, "")
    assert outline["title"] == "T"
    assert len(outline["slides"]) == 1
    assert len(outline["slides"][0]["bullets"]) == 6


def test_fallback_outline_groups_sections():
    outline = fallback_outline(SCRIPT, "测试讲稿")
    assert [slide["heading"] for slide in outline["slides"]] == ["背景", "方法", "结果", "创新"]
    assert all(slide["note"] for slide in outline["slides"])
    assert all(len(slide["bullets"]) <= 4 for slide in outline["slides"])


def test_fallback_rejects_empty_script():
    with pytest.raises(SlideError):
        fallback_outline("   ", "")


def test_fallback_notes_keep_sentences_apart():
    """备注由多个单元拼成，英文句子不能粘成 hands.Annotate 这种形式。"""
    outline = fallback_outline(
        "## 方法\nDetect pointing hands.\nAnnotate boxes and two keypoints.\n", "")
    note = outline["slides"][0]["note"]
    assert "hands.Annotate" not in note
    assert "Detect pointing hands." in note
    assert "Annotate boxes" in note


def test_strip_directory_entries():
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("ppt/", "")
        archive.writestr("ppt/presentation.xml", "<x/>")
    cleaned = strip_directory_entries(buffer.getvalue())
    names = zipfile.ZipFile(io.BytesIO(cleaned)).namelist()
    assert names == ["ppt/presentation.xml"]


@pytest.mark.skipif(not _has_node(), reason="需要本机 Node 与 tools/deck/node_modules")
def test_render_produces_editable_pptx_with_notes(tmp_path):
    from pptx import Presentation

    outline = fallback_outline(SCRIPT, "测试讲稿")
    data = render_pptx(outline)
    path = tmp_path / "deck.pptx"
    path.write_bytes(data)

    assert zipfile.ZipFile(io.BytesIO(data)).namelist() == [
        name for name in zipfile.ZipFile(io.BytesIO(data)).namelist()
        if not name.endswith("/")
    ]
    prs = Presentation(str(path))
    assert len(prs.slides) == len(outline["slides"]) + 2     # 封面 + 内容 + 结束页
    notes = [slide.notes_slide.notes_text_frame.text for slide in prs.slides
             if slide.has_notes_slide]
    assert any(text.strip() for text in notes)


class FakeAgent:
    def configured(self):
        return True


def test_outline_route_falls_back_without_model(tmp_path):
    with TestClient(create_app(tmp_path, FakeAgent(), recognizer=None)) as client:
        response = client.post("/api/slides/outline",
                               json={"text": SCRIPT, "title": "测试讲稿"})
        assert response.status_code == 200
        outline = response.json()["outline"]
        assert [slide["heading"] for slide in outline["slides"]] == ["背景", "方法", "结果", "创新"]


@pytest.mark.skipif(not _has_node(), reason="需要本机 Node 与 tools/deck/node_modules")
def test_slides_route_returns_pptx(tmp_path):
    with TestClient(create_app(tmp_path, FakeAgent(), recognizer=None)) as client:
        outline = client.post("/api/slides/outline",
                              json={"text": SCRIPT, "title": "测试讲稿"}).json()["outline"]
        response = client.post("/api/slides", json={"outline": outline})
        assert response.status_code == 200
        assert response.headers["content-type"].startswith(
            "application/vnd.openxmlformats-officedocument.presentationml")
        assert response.content[:2] == b"PK"


def test_slides_route_rejects_empty_outline(tmp_path):
    with TestClient(create_app(tmp_path, FakeAgent(), recognizer=None)) as client:
        response = client.post("/api/slides", json={"outline": {"title": "x", "slides": []}})
        assert response.status_code == 400


@pytest.mark.skipif(not _has_node(), reason="需要本机 Node 与 tools/deck/node_modules")
@pytest.mark.parametrize("theme", ["classic", "paper", "mono", "warm", "neon", "blue", "red"])
def test_every_theme_renders(tmp_path, theme):
    from pptx import Presentation

    outline = fallback_outline(SCRIPT, "主题测试")
    data = render_pptx(outline, theme)
    path = tmp_path / f"{theme}.pptx"
    path.write_bytes(data)
    assert len(Presentation(str(path)).slides) == len(outline["slides"]) + 2


@pytest.mark.skipif(not _has_node(), reason="需要本机 Node 与 tools/deck/node_modules")
def test_unknown_theme_falls_back(tmp_path):
    outline = fallback_outline(SCRIPT, "主题测试")
    assert render_pptx(outline, "不存在的主题")[:2] == b"PK"


def test_normalize_validates_layout():
    raw = {"slides": [
        {"heading": "A", "bullets": ["x"], "note": "", "layout": "cards"},
        {"heading": "B", "bullets": ["y"], "note": "", "layout": "不存在的版式"},
    ]}
    outline = normalize_outline(raw, "")
    assert [slide["layout"] for slide in outline["slides"]] == ["cards", "bullets"]


@pytest.mark.skipif(not _has_node(), reason="需要本机 Node 与 tools/deck/node_modules")
def test_all_layouts_render_and_keep_notes():
    from pptx import Presentation

    outline = normalize_outline({
        "title": "版式测试",
        "slides": [
            {"heading": "目录", "layout": "agenda", "note": "开场",
             "bullets": ["一：说明", "二：说明", "三：说明"]},
            {"heading": "第一章", "layout": "section", "note": "过渡", "bullets": ["引导语"]},
            {"heading": "三块", "layout": "cards", "note": "卡片",
             "bullets": ["甲：一", "乙：二", "丙：三"]},
            {"heading": "流程", "layout": "process", "note": "步骤",
             "bullets": ["一：做", "二：做", "三：做"]},
            {"heading": "数据", "layout": "stats", "note": "指标",
             "bullets": ["8.1 分：平均评分", "40%：提速"]},
            {"heading": "要点", "layout": "bullets", "note": "普通", "bullets": ["一条要点"]},
        ],
    }, "版式测试")

    prs = Presentation(io.BytesIO(render_pptx(outline, "classic")))
    assert len(prs.slides) == 8
    notes = [slide.notes_slide.notes_text_frame.text for slide in prs.slides
             if slide.has_notes_slide]
    assert "卡片" in notes and "指标" in notes
    # 数据页标签不应带前导冒号
    stats_text = [shape.text_frame.text for shape in prs.slides[5].shapes
                  if shape.has_text_frame]
    assert "平均评分" in stats_text


def test_layouts_cover_the_module_library():
    from backend.slides import LAYOUTS

    expected = {
        "bullets", "cards", "cards2", "cards3", "cards4",
        "columns2", "columns3", "columns4",
        "process", "timeline", "stats", "icon", "center",
        "compare", "table", "chart", "quote", "section", "agenda",
    }
    assert expected <= set(LAYOUTS)
    assert len(LAYOUTS) >= 15


@pytest.mark.skipif(not _has_node(), reason="需要本机 Node 与 tools/deck/node_modules")
def test_every_layout_renders(monkeypatch):
    import backend.slides as slides_module
    from backend.slides import LAYOUTS, normalize_outline, render_pptx

    monkeypatch.setattr(slides_module, "MAX_SLIDES", 30)
    samples = {
        "table": ["列一|列二", "甲|乙"],
        "compare": ["方式：题库｜讲稿", "依据：印象｜原话"],
        "chart": ["优秀：8.1", "空洞：2.6"],
        "agenda": ["一：说明", "二：说明", "三：说明"],
        "quote": ["准备不是记住答案，而是讲清思路。"],
        "center": ["中心", "分支一：说明", "分支二：说明"],
        "timeline": ["9 月：导入", "10 月：评分"],
    }
    raw = {"title": "全版式",
           "slides": [{"heading": name, "layout": name,
                       "bullets": samples.get(name, ["甲：一", "乙：二"]),
                       "note": ""} for name in LAYOUTS]}
    outline = normalize_outline(raw, "全版式")
    assert [slide["layout"] for slide in outline["slides"]] == list(LAYOUTS)

    from pptx import Presentation
    prs = Presentation(io.BytesIO(render_pptx(outline, "classic")))
    assert len(prs.slides) == len(LAYOUTS) + 2


def test_preview_route_returns_pages(tmp_path, monkeypatch):
    import base64

    import backend.app as app_module

    monkeypatch.setattr(
        app_module, "preview_pages",
        lambda outline, theme: [b"\xff\xd8one", b"\xff\xd8two"],
    )
    with TestClient(create_app(tmp_path, FakeAgent(), recognizer=None)) as client:
        outline = client.post("/api/slides/outline",
                              json={"text": SCRIPT, "title": "预览"}).json()["outline"]
        response = client.post("/api/slides/preview", json={"outline": outline})
        assert response.status_code == 200
        body = response.json()
        assert body["count"] == 2
        assert base64.b64decode(body["pages"][0]) == b"\xff\xd8one"


def test_preview_without_converter_is_rejected(monkeypatch):
    import backend.slides as module

    # which 被整体替换会影响 Node 查找，先固定 Node 路径
    monkeypatch.setattr(module, "_node_binary", lambda: "node")
    monkeypatch.setattr(module.sys, "platform", "linux")
    monkeypatch.setattr(module.shutil, "which", lambda name: None)
    outline = fallback_outline(SCRIPT, "预览")
    with pytest.raises(SlideError, match="PowerPoint|LibreOffice"):
        module.preview_pages(outline)


@pytest.mark.skipif(not (_has_node() and shutil.which("powershell")),
                    reason="需要 Node 与本机 PowerPoint")
def test_preview_pages_with_powerpoint():
    import sys

    if sys.platform != "win32":
        pytest.skip("只在 Windows 上验证 PowerPoint 导出")
    outline = fallback_outline(SCRIPT, "预览")
    pages = preview_pages(outline)
    assert len(pages) == len(outline["slides"]) + 2
    assert all(page[:2] == b"\xff\xd8" for page in pages)


@pytest.mark.skipif(not _has_node(), reason="需要 Node 与 pptxgenjs")
def test_image_layouts_render_picture_and_notes(tmp_path):
    """side / full 两种配图位置都要真的把图片嵌进 pptx。"""
    from PIL import Image
    from pptx import Presentation

    image = tmp_path / "pic.jpg"
    Image.new("RGB", (320, 240), (30, 90, 120)).save(image, "JPEG")
    for position in ("side", "full"):
        outline = {
            "title": "配图测试", "subtitle": "",
            "slides": [{
                "heading": "项目定位", "bullets": ["要点一", "要点二"],
                "note": "讲稿备注", "layout": "bullets",
                "image": {"path": str(image), "position": position,
                          "labels": "数字麦、屏幕触摸"},
            }],
        }
        data = render_pptx(outline, "blue")
        deck = Presentation(io.BytesIO(data))
        slide = deck.slides[1]
        pictures = [shape for shape in slide.shapes if shape.shape_type == 13]
        assert len(pictures) == 1
        texts = [shape.text_frame.text for shape in slide.shapes
                 if getattr(shape, "has_text_frame", False)]
        assert "数字麦" in texts and "屏幕触摸" in texts
        assert slide.notes_slide.notes_text_frame.text == "讲稿备注"
