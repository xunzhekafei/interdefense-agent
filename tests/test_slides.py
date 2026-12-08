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
                            normalize_outline, render_pptx, strip_directory_entries)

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
