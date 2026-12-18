# -*- coding: utf-8 -*-
"""中国大学MOOC 课程文档转笔记：结构解析、类型识别、按小节合并与任务接口。"""
import time
from pathlib import Path

from fastapi.testclient import TestClient

import tools.icourse163_to_notes as course_tool
from backend.app import create_app


class FakeAgent:
    def configured(self):
        return True


def test_extract_term_id_and_clean_text():
    assert course_tool.extract_term_id("https://www.icourse163.org/learn/CCIT-1?tid=12345#/learn/content") == "12345"
    assert course_tool.extract_term_id("https://www.icourse163.org/course/X?x=1&tid=99") == "99"
    assert course_tool.extract_term_id("1488407457") == "1488407457"
    try:
        course_tool.extract_term_id("https://www.icourse163.org/course/X")
    except ValueError:
        pass
    else:
        raise AssertionError("缺少 tid 应报错")
    cleaned = course_tool.clean_document_text(
        "正文第一行\n中国大学MOOC\n中国大学MO\n12\n\n\n正文第二行\n")
    assert "中国大学" not in cleaned and "12" not in cleaned
    assert "正文第一行" in cleaned and "正文第二行" in cleaned


def test_dwr_fields_and_flexible_document_detection(monkeypatch):
    dwr = ('dwr.engine._remoteHandleCallback(\'1\',\'0\',{textOrigUrl:'
           '"http://eds-doc.example/a.pdf",textUrl:"",htmlContent:"",htmlUrl:"",'
           'videoUrl:null});')
    monkeypatch.setattr(course_tool, "_dwr_learn_vo", lambda *args, **kwargs: dwr)
    # contentType 3 / 未知 contentType 都能通过返回里的 PDF 字段识别为文档
    for content_type in (3, 9):
        result = course_tool.resolve_unit_kind(
            {"id": 100, "contentId": 200, "contentType": content_type}, {"NTESSTUDYSI": "x"})
        assert result["kind"] == "document" and result["format"] == "pdf"
        assert result["url"] == "http://eds-doc.example/a.pdf"
    html_dwr = 's0={htmlContent:"<p>富文本正文</p>",htmlUrl:"",textOrigUrl:"",textUrl:""};'
    monkeypatch.setattr(course_tool, "_dwr_learn_vo", lambda *args, **kwargs: html_dwr)
    result = course_tool.resolve_unit_kind(
        {"id": 100, "contentId": 200, "contentType": 7}, {"NTESSTUDYSI": "x"})
    assert result["kind"] == "document" and result["format"] == "html"
    assert "富文本正文" in course_tool._strip_tags(result["html"])
    assert course_tool.resolve_unit_kind({"id": 1, "contentType": 1}, {})["kind"] == "video"
    assert course_tool.resolve_unit_kind({"id": 1, "contentType": 6}, {})["kind"] == "discussion"


def test_discover_and_process_course_merges_lesson_documents(tmp_path, monkeypatch):
    term = {
        "courseName": "测试课程",
        "chapters": [{
            "id": 1, "name": "单元1",
            "lessons": [
                {"id": 11, "name": "1.1 有文档的小节", "units": [
                    {"id": 101, "name": "1.1-PPT", "contentType": 3, "contentId": 201, "visible": 1},
                    {"id": 102, "name": "1.1-案例", "contentType": 3, "contentId": 202, "visible": 1},
                    {"id": 103, "name": "1.1-视频", "contentType": 1, "contentId": 203, "visible": 1},
                    {"id": 104, "name": "1.1-讨论", "contentType": 6, "contentId": 204, "visible": 1},
                    {"id": 105, "name": "1.1-压缩包", "contentType": 4, "contentId": 205, "visible": 1},
                ]},
                {"id": 12, "name": "1.2 只有视频", "units": [
                    {"id": 106, "name": "1.2-视频", "contentType": 1, "contentId": 206, "visible": 1},
                ]},
            ],
        }],
    }
    monkeypatch.setattr(course_tool, "fetch_course_term", lambda term_id, cookies: term)

    def fake_resolve(unit, cookies):
        ctype = unit.get("contentType")
        if ctype == 1:
            return {"kind": "video"}
        if ctype == 6:
            return {"kind": "discussion"}
        if ctype == 3:
            return {"kind": "document", "format": "pdf", "url": f"https://x/{unit['name']}.pdf"}
        return {"kind": "other"}

    monkeypatch.setattr(course_tool, "resolve_unit_kind", fake_resolve)
    cookie_file = tmp_path / "icourse163.txt"
    cookie_file.write_text("# Netscape HTTP Cookie File\n.icourse163.org\tTRUE\t/\tFALSE\t0\tNTESSTUDYSI\tabc\n"
                           ".icourse163.org\tTRUE\t/\tFALSE\t0\tSTUDY_INFO\tdef\n", encoding="utf-8")

    def fake_text(doc, cookies):
        if "PPT" in doc["name"]:
            return "PPT里的知识点：Node.js 是单线程事件循环。"
        return "案例里的知识点：使用 require 引入模块。"

    monkeypatch.setattr(course_tool, "fetch_document_text", fake_text)
    monkeypatch.setattr(course_tool, "summarize_lesson_documents",
                        lambda course, lesson, docs, **kw: "### 合并笔记\n\n- 知识点合并")

    plan_seen, lessons_seen = [], []
    result = course_tool.process_course(
        "https://www.icourse163.org/learn/X?tid=1",
        cookie_file, tmp_path / "notes",
        progress=lambda *a: None,
        on_plan=lambda p: plan_seen.append(p),
        on_lesson=lambda item: lessons_seen.append(item))
    assert plan_seen and plan_seen[0]["course"] == "测试课程"
    assert plan_seen[0]["lessons_total"] == 2
    assert plan_seen[0]["lessons_with_documents"] == 1
    assert plan_seen[0]["documents_total"] == 2
    assert plan_seen[0]["skipped"]["video"] == 2
    assert plan_seen[0]["skipped"]["discussion"] == 1
    assert plan_seen[0]["skipped"]["other"] == 1
    assert len(plan_seen[0]["lessons"]) == 1
    assert plan_seen[0]["lessons"][0]["documents"] == ["1.1-PPT", "1.1-案例"]
    assert result["done"] == 1 and len(result["lessons"]) == 1
    note = result["lessons"][0]["notes"]
    assert "1.1 有文档的小节" in note and "PPT / 案例" not in note
    assert "1.1-PPT" in note and "1.1-案例" in note and "### 合并笔记" in note
    assert result["lessons"][0]["output"] and Path(result["lessons"][0]["output"]).is_file()
    assert len(lessons_seen) == 1 and lessons_seen[0]["status"] == "done"


def _wait_course_done(client, job_id, timeout=5):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        job = client.get(f"/api/course-jobs/{job_id}").json()
        if job["status"] in ("done", "error", "cancelled"):
            return job
        time.sleep(0.02)
    raise AssertionError("课程任务超时")


def test_course_job_api_and_persistence(tmp_path, monkeypatch):
    def fake_process(course_url, cookies_file, output_dir, **kwargs):
        on_plan = kwargs.get("on_plan")
        on_lesson = kwargs.get("on_lesson")
        if on_plan:
            on_plan({
                "course": "课程A", "term_id": "123", "chapters": 1,
                "lessons_total": 2, "lessons_with_documents": 2,
                "documents_total": 3, "skipped": {"video": 1, "discussion": 2, "other": 0},
                "lessons": [
                    {"index": 1, "chapter": "单元1", "lesson": "1.1 简介", "document_count": 2,
                     "documents": ["1.1-PPT", "1.1-案例"]},
                    {"index": 2, "chapter": "单元1", "lesson": "1.2 安装", "document_count": 1,
                     "documents": ["1.2-PPT"]},
                ],
            })
        output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)
        notes = {}
        for index, lesson in ((1, "1.1 简介"), (2, "1.2 安装")):
            path = output_dir / f"0{index}_{lesson}.md"
            content = f"# {lesson}\n\n### 知识点{index}"
            path.write_text(content, encoding="utf-8")
            notes[index] = content
            if on_lesson:
                on_lesson({
                    "index": index, "chapter": "单元1", "lesson": lesson, "title": lesson,
                    "status": "done", "error": None, "notes": content,
                    "output": str(path), "file": path.name, "document_count": 1,
                    "documents": ["文档"],
                })
        return {
            "title": "课程A", "course": "课程A", "term_id": "123",
            "chapters": 1, "lessons_total": 2, "documents_total": 3,
            "skipped": {"video": 1, "discussion": 2, "other": 0},
            "lessons": [
                {"index": 1, "chapter": "单元1", "lesson": "1.1 简介", "title": "1.1 简介",
                 "status": "done", "error": None, "notes": notes[1], "file": "01_1.1 简介.md",
                 "document_count": 2, "documents": ["1.1-PPT", "1.1-案例"]},
                {"index": 2, "chapter": "单元1", "lesson": "1.2 安装", "title": "1.2 安装",
                 "status": "done", "error": None, "notes": notes[2], "file": "02_1.2 安装.md",
                 "document_count": 1, "documents": ["1.2-PPT"]},
            ],
            "total": 2, "done": 2, "failed": 0,
        }

    monkeypatch.setattr("tools.icourse163_to_notes.process_course", fake_process)
    data_dir = tmp_path / "data"
    app1 = create_app(data_dir, FakeAgent(), recognizer=None)
    with TestClient(app1) as client:
        # 没有 Cookie 文件时拒绝提交
        denied = client.post("/api/course-jobs", data={
            "url": "https://www.icourse163.org/learn/X?tid=123"})
        assert denied.status_code == 400
        cookie_dir = data_dir / "course-cookies"
        cookie_dir.mkdir(parents=True, exist_ok=True)
        (cookie_dir / "icourse163.txt").write_text(
            "# Netscape HTTP Cookie File\n.icourse163.org\tTRUE\t/\tFALSE\t0\tNTESSTUDYSI\tabc\n",
            encoding="utf-8")
        assert client.post("/api/course-jobs", data={
            "url": "https://example.com/course?tid=1"}).status_code == 400
        assert client.post("/api/course-jobs", data={
            "url": "https://www.icourse163.org/learn/X"}).status_code == 400

        created = client.post("/api/course-jobs", data={
            "url": "https://www.icourse163.org/learn/CCIT-1?tid=123"})
        assert created.status_code == 200
        job_id = created.json()["id"]
        job = _wait_course_done(client, job_id)
        assert job["status"] == "done"
        assert job["course_title"] == "课程A"
        assert job["documents_total"] == 3 and job["lessons_total"] == 2
        assert job["skipped"]["video"] == 1 and job["skipped"]["discussion"] == 2
        assert [item["status"] for item in job["lessons"]] == ["done", "done"]
        assert all(item["notes"] == "" for item in job["lessons"])
        lesson = client.get(f"/api/course-jobs/{job_id}/lessons/1").json()
        assert "知识点1" in lesson["notes"]
        all_lessons = client.get(f"/api/course-jobs/{job_id}/lessons").json()["lessons"]
        assert len(all_lessons) == 2 and "知识点2" in all_lessons[1]["notes"]

    app2 = create_app(data_dir, FakeAgent(), recognizer=None)
    with TestClient(app2) as client:
        restored = client.get(f"/api/course-jobs/{job_id}").json()
        assert restored["status"] == "done" and restored["course_title"] == "课程A"
        lesson = client.get(f"/api/course-jobs/{job_id}/lessons/1").json()
        assert "知识点1" in lesson["notes"]


def test_course_cookie_login_endpoint(tmp_path, monkeypatch):
    import tools.icourse163_cookie_login as login_tool

    def fake_login(output=None, timeout_seconds=300, progress=None, start_url=""):
        progress and progress("等待微信扫码登录…")
        Path(output).parent.mkdir(parents=True, exist_ok=True)
        Path(output).write_text("# Netscape HTTP Cookie File\n.icourse163.org\tTRUE\t/\tFALSE\t0\tNTESSTUDYSI\tabc\n",
                                encoding="utf-8")
        return {"output": str(output), "count": 3}

    monkeypatch.setattr(login_tool, "login_and_export", fake_login)
    with TestClient(create_app(tmp_path, FakeAgent(), recognizer=None)) as client:
        started = client.post("/api/course-cookies/icourse163/login")
        assert started.status_code == 200
        deadline = time.monotonic() + 5
        status = {}
        while time.monotonic() < deadline:
            status = client.get("/api/course-cookies/icourse163/status").json()
            if status["status"] in ("done", "error"):
                break
            time.sleep(0.02)
        assert status["status"] == "done" and status["saved"] is True
