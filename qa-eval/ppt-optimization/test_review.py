"""执行 python -B qa-eval/ppt-optimization/test_review.py。"""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
import unittest

HERE = Path(__file__).resolve().parent
TOOLS = HERE.parents[1] / "tools"
sys.path.insert(0, str(TOOLS))
from ppt_content_review import review


def one(note="甲组用时54秒。", bullet="甲组用时54秒", heading="甲组用时较短", **kw):
    return {"slides": [dict(heading=heading, note=note, bullets=[bullet], **kw)]}


def codes(source="甲组用时54秒。", **kw):
    return {i["code"] for i in review(source, one(**kw))["issues"]}


class Review(unittest.TestCase):
    def test_readonly_and_deterministic(self):
        x = one(background={"type": "theme"}, image={"asset_id": "demo_001"})
        copy = deepcopy(x)
        self.assertEqual(review("稿", x), review("稿", x))
        self.assertEqual(x, copy)

    def test_title_only(self):
        d = one()
        d["slides"] *= 2
        data = review("稿", d)
        self.assertEqual(data["ghost_deck"][1], {"page": 3, "index": 1, "heading": "甲组用时较短"})
        self.assertTrue(any(i["code"] == "heading.repeat" for i in data["issues"]))

    def test_title(self):
        for text, expected in [("", "missing"), ("结果", "generic"), ("结论是什么？", "question"),
                               ("字"*21, "length")]:
            self.assertIn("heading."+expected, codes(heading=text))

    def test_multiline(self):
        data = review("背景\n甲组\n用时 54 秒。", one())
        self.assertEqual(data["pages"][0]["source_lines"], [2, 3])
        self.assertFalse(data["issues"])

    def test_missing_note(self):
        self.assertIn("note.missing", codes(note=""))
        self.assertIn("note.unmatched", codes(note="疑似改写。"))
        self.assertIn("note.multiple", codes(source="甲组用时54秒。"*2))

    def test_numeric_context(self):
        self.assertIn("number.note", codes(source="甲组用时54秒。乙组用时62秒。", bullet="甲组用时62秒"))
        self.assertIn("number.source", codes(bullet="甲组用时5秒"))
        self.assertIn("number.source", codes(bullet="甲组用时54分钟"))
        self.assertIn("number.source", codes(heading="用时45秒"))
        self.assertIn("number.source", codes(note="甲组用时5秒。"))

    def test_numeric_formats(self):
        self.assertFalse(codes("比例为-1.5%，合计1,200人", note="比例为-1.5%，合计1,200人", bullet="−1.50% 和 1200人"))
        self.assertIn("number.source", codes("占比10%", note="占比10%", bullet="占比-10%"))
        self.assertIn("number.source", codes("占比10%", note="占比10%", bullet="占比10人"))

    def test_negation(self):
        for src, different in [("索引不提供公开下载", "公开下载索引"), ("没有随机分配", "按随机分配"),
                               ("提供公开下载", "不提供公开下载"), ("没有随机分配", "随机分配"),
                               ("不提供公开下载", "提供公开下载")]:
            with self.subTest(src=src, different=different):
                self.assertIn("negation.review", codes(src, note=src, bullet=different))
                self.assertNotIn("negation.review", codes(src, note=src, bullet=src))

    def test_shared_subject(self):
        src = "带编号的一组并没有更快"
        self.assertNotIn("negation.review", codes(src, note=src, bullet="带编号的一组找对的人更多"))

    def test_different_is_not_negation(self):
        src = "小组并列呈现两种说法"
        self.assertNotIn("negation.review", codes(src, note=src, bullet="处理不同说法时需并列呈现"))

    def test_note_negation(self):
        self.assertIn("negation.review", codes("没有随机分配", note="随机分配。"))

    def test_marker(self):
        self.assertFalse(codes(bullet="用时**54秒**"))
        self.assertIn("emphasis.syntax", codes(bullet="未**闭合"))
        self.assertIn("emphasis.count", codes(bullet="**甲**和**乙**与**丙**"))

    def test_caps(self):
        for length in (79, 80, 81):
            self.assertEqual("capacity.limit" in codes(bullet="甲"*length), length > 80)
        d = one()
        d["slides"] *= 16
        self.assertTrue(any(i["page"] == 0 for i in review("稿", d)["issues"]))

    def test_layout(self):
        for layout, expected in [("cards2", True), ("columns3", False), ("quote", True)]:
            d = one(layout=layout)
            d["slides"][0]["bullets"] *= 3
            self.assertEqual(any(i["code"] == "capacity.layout" for i in review("稿", d)["issues"]), expected)
        self.assertIn("chart.parse", codes(bullet="超时：10秒", layout="chart"))

    def test_invalid(self):
        for d in [None, [], {}, {"slides": []}, {"slides": [None]}, one(bullet={"text": "对象"})]:
            with self.assertRaises(ValueError):
                review("稿", d)
        with self.assertRaises(ValueError):
            review("   ", one())

    def test_fixtures(self):
        for key, expected in [("S1", None), ("S2", "heading.generic"), ("S3", "capacity.limit"),
                              ("S4", "capacity.layout")]:
            folder = HERE / "samples" / key
            data = review((folder / "source.txt").read_text(encoding="utf8"),
                          json.loads((folder / "outline.json").read_bytes()))
            self.assertEqual([x["code"] for x in data["issues"]], [expected] if expected else [])
            self.assertEqual([p["source_lines"] for p in data["pages"]], [[i, i] for i in [1, 3, 5, 7]])

    def test_cli(self):
        p = HERE / "samples" / "S1"
        cmd = [sys.executable, "-B", str(TOOLS / "ppt_content_review.py"), "--source", str(p/"source.txt"),
               "--outline", str(p/"outline.json"), "--ghost-only"]
        self.assertEqual(len(json.loads(subprocess.check_output(cmd))), 4)
        cmd[-2] = str(p/"source.txt")
        res = subprocess.run(cmd, capture_output=True)
        self.assertEqual(res.returncode, 2)
        self.assertIn("JSON", json.loads(res.stderr)["error"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
