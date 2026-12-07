# -*- coding: utf-8 -*-
"""浏览器冒烟测试用的假面试官：不调模型，返回固定问题与报告。"""


class FakeAgent:
    def configured(self):
        return True

    def reply(self, session, emit, cancel, directory=None):
        answered = sum(1 for message in session.get("messages", [])
                       if message.get("role") == "user")
        text = ("请先做一个自我介绍。" if answered == 0
                else "你刚才提到的项目，具体负责哪部分？")
        emit("reply.delta", {"text": text})
        return text

    def report(self, session, emit, cancel, directory):
        return {
            "overall": 7.5,
            "summary": "表达清楚，继续补充量化证据。",
            "dimension_scores": {
                "技术正确性": 8.0,
                "深度与原理": 7.0,
                "工程与场景思考": 7.0,
                "表达与结构": 8.0,
            },
            "strengths": ["结构清楚"],
            "weaknesses": ["缺少指标"],
            "recommendations": ["补充量化数据"],
            "per_question": [
                {
                    "question": "请先做一个自我介绍。",
                    "技术正确性": 8,
                    "深度与原理": 7,
                    "工程与场景思考": 7,
                    "表达与结构": 8,
                    "evidence": "我做过一个 RAG 知识库项目。",
                    "suggestion": "补充项目和指标。",
                    "evidence_verified": True,
                }
            ],
            "scoring_version": 4,
        }
