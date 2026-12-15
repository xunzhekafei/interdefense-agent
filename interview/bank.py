"""面试题库检索：加载 interview/data/*.json，按关键词/岗位/类别检索。"""

import json
import pathlib
import random
import re

from anthropic import beta_tool


ROOT = pathlib.Path(__file__).resolve().parent.parent
QUESTION_BANK_PATH = ROOT / "interview" / "data" / "ai_questions.json"
_QUESTION_CACHE: list | None = None


def _text_terms(text: str) -> set:
    """切词：ASCII 词保留整词；中文没有空格，拆成相邻 2 字的二元组。"""
    terms = set(re.findall(r"[a-z0-9_]{3,}", text.lower()))
    for run in re.findall(r"[一-鿿]+", text):
        terms.update(run[i:i + 2] for i in range(len(run) - 1))
    return terms


def _load_question_bank() -> list:
    """加载题库目录下所有 *.json（多数据源：英文 InterviewForge + 中文 GitHub 题库）。"""
    global _QUESTION_CACHE
    if _QUESTION_CACHE is None:
        records: list = []
        bank_dir = QUESTION_BANK_PATH.parent
        files = sorted(bank_dir.glob("*.json")) if bank_dir.is_dir() else []
        for path in files:
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                if isinstance(data, list):
                    records.extend(data)
            except Exception as error:
                print(f"[题库] {path.name} 读取失败：{error}")
        _QUESTION_CACHE = records
        if records:
            print(f"[题库] 已加载 {len(records)} 道题（{len(files)} 个数据文件）")
    return _QUESTION_CACHE


def _bank_values(bank: list, field: str, limit: int = 12) -> list[str]:
    """题库里某个字段实际出现过的取值——检索落空时回给模型，好过让它瞎猜。"""
    values: list[str] = []
    for record in bank:
        value = str(record.get(field, "")).strip()
        if value and value not in values:
            values.append(value)
    return sorted(values)[:limit]


@beta_tool
def search_questions(query: str, category: str = "", level: str = "", role: str = "",
                     stage: str = "", limit: int = 5) -> str:
    """从本地面试题库检索题目。岗位覆盖 AI、前端、后端、Android、iOS、DevOps、
    数据工程、PHP、Node、算法与产品经理，中英文题目都有。
    检索到英文题后自己翻译/改写成中文向候选人提问。

    **面试时一定要带 role**，否则会跨岗位混题（前端题库有 6000 多道，会淹没 AI 题目）。

    Args:
        query: 关键词，中文（如 "Transformer 注意力机制"、"css 盒模型"）
            或英文（如 "model deployment latency"）均可。
        category: 类别过滤（子串匹配）。英文题库如 "System Design"；中文 AI 题库如 "高效微调篇"；
            前端题库如 "js"、"css"、"html"、"软技能"。
        level: 难度过滤，如 "Level 1"。**只有英文题库有这个字段**，中文题库全是空的，
            传了会一道都搜不到——中文题用提问方式控制难度。
        role: 岗位过滤。取值："AI/ML Engineer"、"Data Scientist"、"Data Analyst"、
            "AI Agent 开发"、"大模型算法工程师"、"前端工程师"、"后端开发工程师"、
            "Android 工程师"、"iOS 工程师"、"DevOps 工程师"、"数据工程师"、
            "PHP 工程师"、"Node.js 工程师"、"算法工程师"、"产品经理"。
        stage: 面试阶段过滤。传 "Stage 3" 可筛出行为面/团队协作题（中英文题库都适用）。
        limit: 返回条数（默认 5，最多 10）。
    """
    bank = _load_question_bank()
    if not bank:
        return ("错误：题库为空——先运行 python interview/import_dataset.py <原始CSV路径> 导入英文题，"
                "再运行 python interview/import_github_bank.py 导入中文与前端题、"
                "python interview/import_role_banks.py 导入新增岗位题；"
                "英文原始数据在 https://hf-mirror.com/datasets/Davichick/InterviewForge_GenDS")
    terms = _text_terms(query) if query.strip() else set()
    candidates = []
    for record in bank:
        if category and category.lower() not in record.get("category", "").lower():
            continue
        if level and level.lower() not in record.get("level", "").lower():
            continue
        if role and role.lower() not in record.get("role", "").lower():
            continue
        if stage and stage.lower() not in record.get("stage", "").lower():
            continue
        # 只拿题干和关键词打分。role/category/stage 已经在上面当过滤器用过了，
        # 再参与打分会让筛选词反过来淹没结果：query 里只要有「前端」这个二元组，
        # 该岗位下几千道题全部命中得 1 分，真实匹配被稀释。
        score = sum(1 for term in terms
                    if term in f"{record.get('question','')} "
                               f"{' '.join(record.get('keywords', []))}".lower()) if terms else 1
        if score:
            candidates.append((score, record))
    if not candidates:
        hints = []
        for field, value in (("role", role), ("category", category), ("level", level), ("stage", stage)):
            if value:
                hints.append(f"题库里 {field} 的取值：{'、'.join(_bank_values(bank, field))}")
        if not hints:
            hints.append("换个更具体的关键词，或换一种语言（中英文题目都有）试试")
        return (f"没有找到匹配的题目（query={query!r} category={category!r} "
                f"level={level!r} role={role!r} stage={stage!r}）。\n" + "\n".join(hints))
    candidates.sort(key=lambda item: -item[0])
    limit = max(1, min(int(limit), 10))
    lines = []
    for _score, record in candidates[:limit]:
        keywords = record.get("keywords", [])[:6]
        lines.append(
            f"- [{record.get('role','')} | {record.get('category','')} | {record.get('level','')}] "
            f"{record.get('question','')}"
            + (f"\n  关键词：{', '.join(keywords)}" if keywords else "")
        )
    return (f"找到 {len(candidates)} 道匹配，返回前 {min(limit, len(candidates))} 道：\n\n"
            + "\n\n".join(lines))


# ---------------- 固定题目练习 ----------------

def fixed_question_roles() -> list[dict]:
    """题库里可用的岗位与题量（固定题目练习用）。"""
    bank = _load_question_bank()
    counts: dict[str, int] = {}
    for record in bank:
        role = str(record.get("role", "")).strip()
        question = str(record.get("question", "")).strip()
        if role and question:
            counts[role] = counts.get(role, 0) + 1
    return [{"role": role, "count": count}
            for role, count in sorted(counts.items(), key=lambda item: (-item[1], item[0]))]


def pick_fixed_questions(role: str, count: int) -> list[dict]:
    """按岗位随机抽固定题目；去重后尽量抽满 count 道。"""
    role = str(role or "").strip()
    bank = _load_question_bank()
    seen = set()
    candidates = []
    for record in bank:
        if str(record.get("role", "")).strip() != role:
            continue
        question = str(record.get("question", "")).strip()
        if not question or question in seen:
            continue
        seen.add(question)
        candidates.append({
            "question": question[:1200],
            "role": role,
            "category": str(record.get("category", "")).strip()[:80],
            "level": str(record.get("level", "")).strip()[:40],
        })
    if not candidates:
        return []
    count = max(1, min(int(count or 10), len(candidates), 50))
    return random.sample(candidates, count)
