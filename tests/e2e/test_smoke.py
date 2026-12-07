# -*- coding: utf-8 -*-
"""浏览器冒烟：登录、建面试、一轮问答、生成报告。"""
import re

import pytest

pytest.importorskip("playwright.sync_api")
from playwright.sync_api import expect  # noqa: E402

pytestmark = pytest.mark.e2e


def login(page, base: str, password: str = "e2e-pass-123"):
    page.goto(base)
    page.get_by_label("用户名").fill("e2e")
    page.get_by_label("密码").fill(password)
    page.get_by_role("button", name="登录").click()


def start_interview(page, base: str):
    login(page, base)
    expect(page.get_by_role("button", name=re.compile("新建面试"))).to_be_visible()
    page.get_by_role("button", name=re.compile("新建面试")).click()
    page.get_by_label("怎么称呼你").fill("E2E 候选人")
    page.get_by_role("button", name=re.compile("进入面试室")).click()
    page.get_by_role("button", name=re.compile("开始面试")).click()
    expect(page.get_by_text("请先做一个自我介绍。")).to_be_visible(timeout=15_000)


def answer_once(page):
    page.get_by_label("你的回答").fill("我做过一个 RAG 知识库项目。")
    page.get_by_role("button", name=re.compile("发送回答")).click()
    expect(page.get_by_text("你刚才提到的项目，具体负责哪部分？")).to_be_visible(timeout=15_000)


def test_anonymous_sees_login(page, live_server):
    page.goto(live_server)
    expect(page.get_by_role("heading", name="面试练习室")).to_be_visible()
    expect(page.get_by_label("用户名")).to_be_visible()


def test_wrong_password_shows_error(page, live_server):
    login(page, live_server, "wrong-password")
    expect(page.get_by_role("alert")).to_contain_text("用户名或密码错误")


def test_correct_login_shows_setup(page, live_server):
    login(page, live_server)
    expect(page.get_by_role("button", name=re.compile("新建面试"))).to_be_visible()


def test_create_interview_and_answer(page, live_server):
    start_interview(page, live_server)
    answer_once(page)


def test_finish_generates_report(page, live_server):
    start_interview(page, live_server)
    answer_once(page)
    page.get_by_role("button", name=re.compile("结束并生成报告")).click()
    open_report = page.get_by_role("button", name=re.compile("查看我的报告|^报告$")).first
    expect(open_report).to_be_visible(timeout=15_000)
    open_report.click()
    expect(page.get_by_text("综合评分")).to_be_visible(timeout=15_000)
    expect(page.get_by_text("逐题复盘")).to_be_visible()
