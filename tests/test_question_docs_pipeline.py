# -*- coding: utf-8 -*-
"""从文档固定流程生成题目：切分、角色映射、过滤与均匀抽样。"""
from pathlib import Path

from tools import generate_questions_from_docs as gen


def test_clean_markdown_strips_bilibili_metadata():
    text = (
        "\ufeff# 标题\n\n"
        "> 来源：https://www.bilibili.com/video/BV1\n"
        "> 时长：10:00\n"
        "> 转写方式：平台字幕\n"
        "> 分集笔记汇总：已完成 1/1 集\n\n"
        "## 第 1 部分\n\n- 正文\n"
    )
    cleaned = gen.clean_markdown(text)
    assert "来源：" not in cleaned and "转写方式" not in cleaned
    assert "分集笔记汇总" not in cleaned
    assert "## 第 1 部分" in cleaned and "正文" in cleaned


def test_split_units_by_episode_and_single_doc():
    text = (
        "# 总标题\n\n"
        "## 第 1 集 · 第一讲\n\n- 内容一\n\n"
        "## 第 2 集 · 第二讲\n\n- 内容二\n"
    )
    units = gen.split_units(text, Path("course.md"))
    assert [u["label"] for u in units] == ["第1集", "第2集"]
    assert "内容一" in units[0]["text"] and "内容二" in units[1]["text"]
    assert units[0]["title"] == "第一讲"

    single = gen.split_units("# 单集\n\n正文", Path("single.md"))
    assert len(single) == 1 and single[0]["label"] == ""


def test_chunk_unit_skips_failed_placeholder_and_tiny_text():
    assert gen.chunk_unit("## 第 99 集\n\n> 处理失败：没有字幕") == []
    assert gen.chunk_unit("太短") == []
    long_text = "这是一个足够长的知识点段落。" * 30
    chunks = gen.chunk_unit(long_text, max_chars=200, min_chars=50)
    assert chunks and all(len(chunk) >= 50 for chunk in chunks)
    default_chunks = gen.chunk_unit("这是一个知识点段落。" * 400)
    assert default_chunks and all(len(chunk) <= 2000 for chunk in default_chunks)


def test_role_resolution_and_role_map(tmp_path):
    root = Path("/tmp/课程")
    path = root / "iOS" / "第1集.md"
    assert gen.resolve_role(path, root, "auto", dict(gen.ROLE_BY_DIR)) == "iOS 工程师"
    assert gen.resolve_role(path, root, "产品经理", dict(gen.ROLE_BY_DIR)) == "产品经理"
    unknown = root / "未确认岗位" / "机器学习.md"
    assert gen.resolve_role(unknown, root, "auto", dict(gen.ROLE_BY_DIR)) == ""
    node = root / "node.js" / "Node课程.md"
    assert gen.resolve_role(node, root, "auto", dict(gen.ROLE_BY_DIR)) == "Node.js 工程师"
    mapping = dict(gen.ROLE_BY_DIR)
    mapping["机器学习.md"] = "算法工程师"
    assert gen.resolve_role(unknown, root, "auto", mapping) == "算法工程师"


def test_build_chunks_groups_roles_and_skips_unmapped(tmp_path):
    (tmp_path / "iOS").mkdir()
    (tmp_path / "未确认岗位").mkdir()
    (tmp_path / "iOS" / "课程.md").write_text(
        "# 课程（共 2 集）\n\n"
        "## 第 1 集 · A\n\n" + ("第一集知识点说明。" * 30) + "\n\n"
        "## 第 2 集 · B\n\n" + ("第二集知识点说明。" * 30) + "\n",
        encoding="utf-8",
    )
    (tmp_path / "未确认岗位" / "待定.md").write_text("内容" * 100, encoding="utf-8")
    files = gen.collect_files([str(tmp_path)])
    chunks, skipped = gen.build_chunks(files, "auto", gen.load_role_map(""), 3500, 40)
    assert {c["role"] for c in chunks} == {"iOS 工程师"}
    assert {c["unit_label"] for c in chunks} == {"第1集", "第2集"}
    assert any(item["path"].endswith("待定.md") for item in skipped)


def test_even_indices_spreads_over_long_course():
    picks = gen.even_indices(100, 5)
    assert len(picks) == 5 and picks[0] == 0 and picks[-1] == 99
    assert picks == sorted(set(picks))


def test_sample_chunk_indices_covers_every_document():
    chunks = (
        [{"doc": "a.md"}] * 255
        + [{"doc": "b.md"}] * 147
        + [{"doc": "c.md"}] * 100
        + [{"doc": "d.md"}] * 60
        + [{"doc": "e.md"}] * 18
    )
    picks = gen.sample_chunk_indices(chunks, 20)
    assert len(picks) == 20 and len(set(picks)) == 20
    assert {chunks[i]["doc"] for i in picks} == {"a.md", "b.md", "c.md", "d.md", "e.md"}
    # 提前停止时（前 11 个块）也必须已经覆盖所有文件
    assert {chunks[i]["doc"] for i in picks[:11]} == {"a.md", "b.md", "c.md", "d.md", "e.md"}
    # 名额与篇幅大致成比例：a 最多，e 分到 1 个
    counts = {doc: sum(1 for i in picks if chunks[i]["doc"] == doc)
              for doc in ("a.md", "b.md", "c.md", "d.md", "e.md")}
    assert counts["a.md"] > counts["b.md"] > counts["e.md"] == 1
    assert gen.sample_chunk_indices([{"doc": "a.md"}] * 10, 5) == gen.even_indices(10, 5)
    assert len(gen.sample_chunk_indices(chunks, 4)) == 4


def test_clean_item_rejects_meta_and_choice_questions():
    chunk = {"doc": "iOS/课程.md", "unit_label": "第1集", "unit_title": "GCD"}
    base = {"category": "并发", "difficulty": "进阶", "keywords": ["GCD", "死锁"]}
    ok = gen.clean_item({**base, "question": "向当前串行队列同步派发任务为什么会导致死锁？"},
                        "iOS 工程师", chunk, "video-notes", "测试许可")
    assert ok and ok["role"] == "iOS 工程师" and ok["section"] == "第1集 · GCD"
    assert gen.clean_item({**base, "question": "本视频中老师讲了哪几种队列？"},
                          "iOS 工程师", chunk, "video-notes", "") is None
    assert gen.clean_item({**base, "question": "以下哪项是串行队列的特点？A. 并发执行 B. 顺序执行"},
                          "iOS 工程师", chunk, "video-notes", "") is None


def _role_index(question, keywords):
    return [{
        "raw": question,
        "norm": gen.normalize(question),
        "terms": gen.text_terms(question),
        "keywords": gen.keyword_tokens(keywords),
    }]


def test_duplicate_gate_blocks_reworded_duplicate_and_allows_rephrase():
    base = "向当前串行队列同步派发任务为什么会导致死锁？"
    keywords = ["GCD", "串行队列", "死锁", "dispatch_sync"]
    index = _role_index(base, keywords)
    # 几乎只是加了语气词：near 拦截
    assert gen.duplicate_reason("向当前串行队列同步派发任务为什么一定会导致死锁呢？",
                                keywords, set(), index) == "near"
    # 换了问法、表达更不同：允许类似题目进入
    assert gen.duplicate_reason("为什么在正在执行的串行队列里同步提交任务会引发死锁？",
                                keywords, set(), index) == ""
    # 关键词有重叠但考察角度不同：放行
    assert gen.duplicate_reason("GCD 中串行队列和并发队列在任务执行方式上有什么区别？",
                                ["GCD", "串行队列", "并发队列"], set(), index) == ""


def test_keyword_gate_rejects_high_overlap_question():
    base = "GCD 的同步函数和异步函数有什么区别？"
    keywords = ["GCD", "同步函数", "异步函数"]
    index = _role_index(base, keywords)
    reason = gen.duplicate_reason("GCD 的同步函数和异步函数的区别是什么？",
                                  keywords, set(), index)
    assert reason == "keyword"
