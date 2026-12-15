# -*- coding: utf-8 -*-
"""固定题目练习：按岗位抽题、不调用模型出题、答完统一评分。"""
import json
import time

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
