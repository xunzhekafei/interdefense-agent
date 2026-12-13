# -*- coding: utf-8 -*-
"""陈述单元切分：合并不能吞标题，比赛名不能把封面误判成「创新」段。"""
from script_units import segment


def test_merging_never_includes_heading_markup():
    script = (
        "## 第 1 页\n短\n\n"
        "## 第 2 页\n这是一段足够长的正文，用来测试合并逻辑不会跨过标题。\n\n"
        "## 第 3 页\n也短\n"
    )
    units = segment(script, max_units=1)
    assert units
    assert all("##" not in unit["text"] for unit in units)


def test_competition_name_does_not_mark_cover_as_innovation():
    script = "中国国际大学生创新大赛\n三航科普支教项目\n覆盖 312 所乡村学校。"
    units = segment(script)
    assert units
    assert units[0]["section"] != "创新"
