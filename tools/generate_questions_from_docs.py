# -*- coding: utf-8 -*-
"""从知识文档生成原创面试题（候选题库）。

用法示例：
    python tools/generate_questions_from_docs.py \
        --input D:/docs/handbook/docs/00-foundations D:/docs/handbook/docs/01-storage \
        --role "数据工程师" --source-name "data-engineering-handbook" --license MIT \
        --count 30 --output interview/data/data_engineering_docs.json

只把文档当知识依据：让模型换一种问法生成原创题，不照抄原句；生成后按规范化题干
与现有题库去重。输出字段沿用题库格式（question/role/category/level/lang/source 等）。
"""
import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

SCHEMA = {
    "type": "object",
    "properties": {
        "questions": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "question": {"type": "string"},
                    "category": {"type": "string"},
                    "difficulty": {"type": "string", "enum": ["基础", "进阶", "深入"]},
                    "keywords": {"type": "array", "items": {"type": "string"}},
                },
                "required": ["question", "category", "difficulty", "keywords"],
            },
        }
    },
    "required": ["questions"],
}

SKIP_NAMES = {
    "README.md", "readme.md", "CONTRIBUTING.md", "CHANGELOG.md", "SECURITY.md",
    "GOVERNANCE.md", "CODE_OF_CONDUCT.md", "SUMMARY.md",
}


def normalize(text: str) -> str:
    return re.sub(r"[\W_]+", "", str(text or "")).lower()


def collect_files(inputs: list[str]) -> list[Path]:
    files: list[Path] = []
    for raw in inputs:
        path = Path(raw)
        if path.is_file():
            files.append(path)
        elif path.is_dir():
            for item in sorted(path.rglob("*.md")):
                if item.name in SKIP_NAMES or ".git" in item.parts:
                    continue
                files.append(item)
        else:
            raise SystemExit(f"找不到输入路径：{path}")
    return files


def chunk_text(text: str, max_chars: int = 3500) -> list[str]:
    """按空行/标题切成适合模型上下文的小段。"""
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    chunks: list[str] = []
    current = ""
    for paragraph in paragraphs:
        if len(paragraph) > max_chars:
            if current:
                chunks.append(current)
                current = ""
            for start in range(0, len(paragraph), max_chars):
                chunks.append(paragraph[start:start + max_chars])
            continue
        if len(current) + len(paragraph) + 2 > max_chars:
            chunks.append(current)
            current = paragraph
        else:
            current = f"{current}\n\n{paragraph}" if current else paragraph
    if current:
        chunks.append(current)
    return [chunk for chunk in chunks if len(chunk.strip()) >= 200]


def load_existing() -> list[dict]:
    try:
        from interview import bank
        return bank._load_question_bank()
    except Exception:
        return []


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", nargs="+", required=True)
    parser.add_argument("--role", required=True)
    parser.add_argument("--source-name", required=True)
    parser.add_argument("--license", default="")
    parser.add_argument("--output", required=True)
    parser.add_argument("--count", type=int, default=30)
    parser.add_argument("--per-chunk", type=int, default=6)
    parser.add_argument("--max-chars", type=int, default=3500)
    args = parser.parse_args()

    import agent

    files = collect_files(args.input)
    if not files:
        raise SystemExit("没有找到可用的 Markdown 文档")
    chunks: list[tuple[str, str]] = []
    for path in files:
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        for chunk in chunk_text(text, args.max_chars):
            chunks.append((path.stem, chunk))
    existing = load_existing()
    seen = {normalize(item.get("question", "")) for item in existing}
    existing_role_questions = [
        str(item.get("question", ""))[:100]
        for item in existing if str(item.get("role", "")).strip() == args.role
    ][:60]

    records: list[dict] = []
    for index, (doc_name, chunk) in enumerate(chunks):
        if len(records) >= args.count:
            break
        want = min(args.per_chunk, args.count - len(records))
        avoid = "\n".join(f"- {q}" for q in existing_role_questions)
        prompt = (
            f"你是「{args.role}」岗位面试题命题人。请根据下面的知识文档节选，提炼知识点，"
            f"命制 {want} 道适合中文口头面试练习的原创题目。\n"
            "要求：\n"
            "- 只根据资料内容出题，不要编造资料里没有的具体数字或事实；\n"
            "- 用自然中文提问，考察理解、原理、取舍和场景应用；不要出选择题/填空题；\n"
            "- 不要照抄资料原句，也不要只把标题改成问句；同一道题只问一个核心点；\n"
            "- category 用简短分类（如 数据建模、存储、处理、调度、质量、安全、并发、框架）；\n"
            "- difficulty 取 基础 / 进阶 / 深入；keywords 给 2–4 个关键词；\n"
            "- 如果资料不足以出题，少给几道或返回空数组，不要凑数。\n"
            + (f"\n已有题库中同岗位题目（避免重复或近似）：\n{avoid}\n" if avoid else "")
            + f"\n资料文件：{doc_name}\n资料节选：\n{chunk}"
        )
        try:
            result = agent._workflow_agent_call(
                prompt, SCHEMA, f"doc-q:{index}",
                {"agents": 0, "tokens": 0})
        except Exception as error:
            print(f"[跳过] 第 {index + 1}/{len(chunks)} 段生成失败：{error}")
            continue
        for item in (result or {}).get("questions") or []:
            if not isinstance(item, dict):
                continue
            question = re.sub(r"\s+", " ", str(item.get("question") or "")).strip()
            if len(question) < 8 or len(question) > 300:
                continue
            key = normalize(question)
            if not key or key in seen:
                continue
            seen.add(key)
            keywords = [str(word).strip() for word in (item.get("keywords") or [])
                        if str(word).strip()][:6]
            records.append({
                "question": question,
                "keywords": keywords,
                "role": args.role,
                "category": str(item.get("category") or "").strip()[:40],
                "level": "",
                "difficulty": str(item.get("difficulty") or "").strip()[:10],
                "stage": "",
                "lang": "zh",
                "source": f"doc:{args.source_name}",
                "license": args.license,
                "doc": doc_name,
            })
            if len(records) >= args.count:
                break
        print(f"[进度] {index + 1}/{len(chunks)} 段 → 已收集 {len(records)} 题")
    if not records:
        raise SystemExit("没有生成任何题目")
    output = Path(args.output)
    if not output.is_absolute():
        output = ROOT / output
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(records, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"已生成 {len(records)} 道题 → {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
