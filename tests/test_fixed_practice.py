# -*- coding: utf-8 -*-
"""固定题目练习：按岗位抽题、不调用模型出题、答完统一评分。"""
import json
import time

import pytest
from fastapi.testclient import TestClient

import backend.service as service_module
import interview.bank as bank
from backend.app import create_app
from backend.service import InterviewService


class FakeAgent:
    def configured(self):
        return True

    def reply(self, session, emit, cancel, directory=None):
        return "模型不应被调用"

    def report(self, session, emit, cancel, directory):
        return {"overall": 8.0, "dimension_scores": {"技术正确性": 8.0}}


QUESTIONS = [
    {"question": f"测试题 {index}", "role": "测试工程师", "category": "基础",
     "level": "", "lang": "zh"}
    for index in range(1, 6)
]


def _use_bank(tmp_path, monkeypatch):
    path = tmp_path / "bank.json"
    path.write_text(json.dumps(QUESTIONS, ensure_ascii=False), encoding="utf-8")
    monkeypatch.setattr(bank, "QUESTION_BANK_PATH", path)
    monkeypatch.setattr(bank, "_QUESTION_CACHE", None)


def test_fixed_roles_and_pick(tmp_path, monkeypatch):
    _use_bank(tmp_path, monkeypatch)
    assert bank.fixed_question_roles() == [{"role": "测试工程师", "count": 5}]
    picked = bank.pick_fixed_questions("测试工程师", 3)
    assert len(picked) == 3
    assert len({item["question"] for item in picked}) == 3
    assert bank.pick_fixed_questions("不存在的岗位", 3) == []


def test_fixed_session_asks_questions_without_model_and_scores(tmp_path, monkeypatch):
    _use_bank(tmp_path, monkeypatch)
    service = InterviewService(tmp_path, FakeAgent())
    session = service.create("甲", "测试工程师", "", practice_mode="fixed", fixed_count=2)
    assert session["practice_mode"] == "fixed"
    assert session["rounds"] == 2
    assert len(session["fixed_questions"]) == 2

    service.submit(session["id"], "start", request_id="req-start-1")
    state = service.store.get(session["id"])
    assert state["messages"][-1]["role"] == "assistant"
    first_question = state["messages"][-1]["text"]
    assert first_question in {q["question"] for q in state["fixed_questions"]}

    service.submit(session["id"], "answer", text="第一题回答", request_id="req-ans-1")
    state = service.store.get(session["id"])
    assert [m["role"] for m in state["messages"]] == ["assistant", "user", "assistant"]
    assert state["messages"][1]["text"] == "第一题回答"

    service.submit(session["id"], "answer", text="第二题回答", request_id="req-ans-2")
    state = service.store.get(session["id"])
    assert state["messages"][-1]["role"] == "assistant"
    assert "全部题目已答完" in state["messages"][-1]["text"]

    service.submit(session["id"], "finish", request_id="req-finish-1")
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        state = service.store.get(session["id"])
        if not state.get("active_turn"):
            break
        time.sleep(0.02)
    assert state["report"]["overall"] == 8.0
    service.close()


def test_fixed_session_api(tmp_path, monkeypatch):
    monkeypatch.setattr(service_module, "pick_fixed_questions", lambda role, count: [
        {"question": "Q1", "role": role, "category": "", "level": ""},
        {"question": "Q2", "role": role, "category": "", "level": ""},
    ])
    with TestClient(create_app(tmp_path, FakeAgent(), recognizer=None)) as client:
        created = client.post("/api/sessions", json={
            "candidate": "甲", "role": "测试工程师", "scene": "interview",
            "practice_mode": "fixed", "fixed_count": 2,
        })
        assert created.status_code == 201
        body = created.json()
        assert body["practice_mode"] == "fixed"
        assert body["rounds"] == 2


def test_fixed_rejects_extra_answer_after_all_answered(tmp_path, monkeypatch):
    _use_bank(tmp_path, monkeypatch)
    service = InterviewService(tmp_path, FakeAgent())
    try:
        session = service.create("甲", "测试工程师", "", practice_mode="fixed", fixed_count=2)
        service.submit(session["id"], "start", request_id="start-1")
        service.submit(session["id"], "answer", text="第一题回答", request_id="a-1")
        service.submit(session["id"], "answer", text="第二题回答", request_id="a-2")
        with pytest.raises(ValueError, match="全部题目已答完"):
            service.submit(session["id"], "answer", text="多余回答", request_id="a-3")
        state = service.store.get(session["id"])
        assert sum(1 for m in state["messages"]
                   if m["role"] == "user" and m["status"] == "completed") == 2
    finally:
        service.close()


def test_fixed_voice_mode_emits_reply_completed_for_questions(tmp_path, monkeypatch):
    _use_bank(tmp_path, monkeypatch)
    service = InterviewService(tmp_path, FakeAgent())
    try:
        session = service.create("甲", "测试工程师", "", mode="voice",
                                 practice_mode="fixed", fixed_count=2)
        events = []
        service.listen(session["id"], events.append)
        service.submit(session["id"], "start", request_id="start-1")
        spoken = [e["data"]["text"] for e in events if e.get("type") == "reply.completed"]
        state = service.store.get(session["id"])
        assert spoken == [state["messages"][0]["text"]]

        events.clear()
        service.submit(session["id"], "answer", text="回答一", request_id="a-1")
        spoken = [e["data"]["text"] for e in events if e.get("type") == "reply.completed"]
        state = service.store.get(session["id"])
        assert spoken == [state["messages"][-1]["text"]]
    finally:
        service.close()


class FlakyReportAgent(FakeAgent):
    def __init__(self):
        self.fail = True
        self.calls = 0

    def report(self, session, emit, cancel, directory):
        self.calls += 1
        if self.fail:
            raise RuntimeError("评分失败")
        return super().report(session, emit, cancel, directory)


def _wait_idle(service, session_id, timeout=5):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        state = service.store.get(session_id)
        if not state.get("active_turn") and state.get("status") != "scoring":
            return state
        time.sleep(0.02)
    raise AssertionError("等待评分结束超时")


def test_failed_report_refunds_quota_and_retry_uses_one(tmp_path, monkeypatch):
    _use_bank(tmp_path, monkeypatch)
    monkeypatch.setattr(
        service_module, "env_int",
        lambda name, default: 1 if name == "DAILY_REPORT_LIMIT" else default)
    agent = FlakyReportAgent()
    service = InterviewService(tmp_path, agent)
    try:
        session = service.create("甲", "测试工程师", "", owner="user-1",
                                 practice_mode="fixed", fixed_count=1)
        service.submit(session["id"], "start", request_id="s-1")
        service.submit(session["id"], "answer", text="我的回答", request_id="a-1")
        service.submit(session["id"], "finish", request_id="f-1")
        state = _wait_idle(service, session["id"])
        assert state.get("report") is None and state.get("error")
        assert service.store.quota_used("user-1", "reports") == 0

        agent.fail = False
        service.submit(session["id"], "retry", request_id="r-1")
        state = _wait_idle(service, session["id"])
        assert state["report"]["overall"] == 8.0
        assert service.store.quota_used("user-1", "reports") == 1
        assert agent.calls == 2
    finally:
        service.close()


def test_fixed_summary_lists_practice_mode(tmp_path, monkeypatch):
    monkeypatch.setattr(service_module, "pick_fixed_questions", lambda role, count: [
        {"question": "Q1", "role": role, "category": "", "level": ""},
    ])
    with TestClient(create_app(tmp_path, FakeAgent(), recognizer=None)) as client:
        created = client.post("/api/sessions", json={
            "candidate": "甲", "role": "测试工程师", "scene": "interview",
            "practice_mode": "fixed", "fixed_count": 1,
        })
        assert created.status_code == 201
        listed = client.get("/api/sessions").json()
        assert any(item["id"] == created.json()["id"]
                   and item.get("practice_mode") == "fixed" for item in listed)
