# -*- coding: utf-8 -*-
"""从知识文档 / 视频课程笔记生成原创面试题（固定流程）。

固定流程：
    收集 Markdown → 清洗元数据 → 按「第 N 集」拆单元 → 按长度/段落切块
    → 按岗位均匀抽样 → 逐块让模型提炼原创题 → 规则校验与去重
    → 输出候选 JSON（可人工审核后直接放入 interview/data/）。

用法示例：
    # 仅统计：看清每个岗位有多少文件/集数/知识块，不调用模型
    python tools/generate_questions_from_docs.py \
        --input "D:/刘宇童/2026软件创新大赛/视频转写内容" --dry-run

    # 单岗位文档生成
    python tools/generate_questions_from_docs.py \
        --input D:/docs/handbook/docs --role "数据工程师" \
        --source-name data-engineering-handbook --license MIT \
        --count 30 --output interview/data/data_engineering_docs.json

    # 课程目录按子文件夹自动映射岗位（可加 --role-map 覆盖 / 映射未确认目录）
    python tools/generate_questions_from_docs.py \
        --input "D:/刘宇童/2026软件创新大赛/视频转写内容" \
        --role auto --count 100 \
        --output interview/data/video_courses_docs.json

只把文档当知识依据：让模型换一种问法生成原创题，不照抄原句；生成后按规范化题干
与近似重复双重去重，并过滤选择题、资料指代题等不适合口述面试的题目。
"""
import argparse
import difflib
import hashlib
import json
import math
import re
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

PROMPT_VERSION = "fixed-pipeline-v2"
CACHE_DIR = ROOT / ".web-data" / "question-gen-cache"

# 课程目录默认映射；值为空字符串表示「不猜测岗位、默认跳过」，用 --role-map 指定
ROLE_BY_DIR = {
    "iOS": "iOS 工程师",
    "Android": "Android 工程师",
    "安卓": "Android 工程师",
    "产品经理": "产品经理",
    "算法工程师": "算法工程师",
    "agent开发": "AI Agent 开发",
    "Agent开发": "AI Agent 开发",
    "数据分析": "数据工程师",
    "PHP": "PHP 工程师",
    "devops": "DevOps 工程师",
    "DevOps": "DevOps 工程师",
    "node.js": "Node.js 工程师",
    "Node.js": "Node.js 工程师",
    "未确认岗位": "",
}

SKIP_NAMES = {
    "README.md", "readme.md", "CONTRIBUTING.md", "CHANGELOG.md", "SECURITY.md",
    "GOVERNANCE.md", "CODE_OF_CONDUCT.md", "SUMMARY.md",
}

DIFFICULTIES = {"基础", "进阶", "深入"}

# 不适合口述面试 / 会泄露“在考资料”的题干特征
BAD_QUESTION_PATTERNS = [
    re.compile(r"(本视频|本讲|本集|本课|该视频|这一集|老师|课件|PPT|讲师)"),
    re.compile(r"(根据|依据|结合)(上述|以上|这篇|本文|资料|文档|视频|课程|内容)"),
    re.compile(r"(资料中|文档中|文中|课程中|上述资料|上述文档)"),
    re.compile(r"(选择题|填空题|判断题)"),
    re.compile(r"(以下|下列)(哪|哪一|哪几)"),
    re.compile(r"(?:^|\s)[A-D][.、:：]\s*\S*.*?(?:\s|^)[A-D][.、:：]\s*"),
    re.compile(r"^\s*[A-D][.、:：]\s*"),
]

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


def normalize(text: str) -> str:
    return re.sub(r"[\W_]+", "", str(text or "")).lower()


def clean_markdown(text: str) -> str:
    """去掉 B 站/转写工具注入的标题元数据，保留正文小节。"""
    text = str(text or "").lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
    lines = []
    for line in text.split("\n"):
        stripped = line.strip()
        if re.match(r"^>\s*(来源|分集|时长|转写方式)\s*[:：]", stripped):
            continue
        if stripped.startswith("> 分集笔记汇总："):
            continue
        lines.append(line.rstrip())
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()


def collect_files(inputs: list[str]) -> list[tuple[Path, Path]]:
    """返回 (文件路径, 用于解析岗位的根目录)。"""
    found: list[tuple[Path, Path]] = []
    seen: set[Path] = set()
    for raw in inputs:
        path = Path(raw)
        if path.is_file():
            item = (path, path.parent)
            if item[0] not in seen:
                seen.add(item[0])
                found.append(item)
        elif path.is_dir():
            for item in sorted(path.rglob("*.md")):
                if item.name in SKIP_NAMES or ".git" in item.parts:
                    continue
                if item not in seen:
                    seen.add(item)
                    found.append((item, path))
        else:
            raise SystemExit(f"找不到输入路径：{path}")
    return found


def load_role_map(path: str = "") -> dict[str, str]:
    mapping = dict(ROLE_BY_DIR)
    if not path:
        return mapping
    raw = Path(path)
    if not raw.is_absolute():
        raw = ROOT / raw
    if not raw.is_file():
        raise SystemExit(f"找不到角色映射文件：{raw}")
    try:
        custom = json.loads(raw.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise SystemExit(f"角色映射文件读取失败：{error}") from error
    if not isinstance(custom, dict):
        raise SystemExit("角色映射文件必须是 JSON 对象：{\"目录/文件名\": \"岗位\"}")
    for key, value in custom.items():
        mapping[str(key)] = str(value or "").strip()
    return mapping


def resolve_role(path: Path, root: Path, explicit_role: str,
                 role_map: dict[str, str]) -> str:
    role = str(explicit_role or "auto").strip()
    if role and role.lower() != "auto":
        return role
    try:
        rel = path.relative_to(root).as_posix()
    except ValueError:
        rel = path.name
    candidates = [rel, path.name, path.stem, root.name]
    if "/" in rel:
        candidates.append(rel.split("/", 1)[0])
    for key in candidates:
        if key in role_map:
            return str(role_map[key] or "").strip()
    return ""


EPISODE_RE = re.compile(r"^##\s+第\s*(\d+)\s*集(?:\s*[·:：\-]?\s*(.*))?$")


def split_units(text: str, path: Path) -> list[dict]:
    """按「## 第 N 集」拆成单元；没有集标题时整份文档作为一个单元。"""
    lines = text.split("\n")
    marks: list[tuple[int, str, str]] = []
    for index, line in enumerate(lines):
        match = EPISODE_RE.match(line.strip())
        if match:
            number = match.group(1)
            title = (match.group(2) or "").strip()
            marks.append((index, number, title or f"第 {number} 集"))
    if not marks:
        return [{"label": "", "title": path.stem, "text": text}]
    units = []
    for i, (start, number, title) in enumerate(marks):
        end = marks[i + 1][0] if i + 1 < len(marks) else len(lines)
        body = "\n".join(lines[start:end]).strip()
        units.append({"label": f"第{number}集", "title": title, "text": body})
    return units


def raw_chunks(text: str, max_chars: int = 2000) -> list[str]:
    """按空行/标题切成不超过 max_chars 的小段。"""
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    chunks: list[str] = []
    current = ""

    def flush() -> None:
        nonlocal current
        if current.strip():
            chunks.append(current.strip())
        current = ""

    for paragraph in paragraphs:
        if len(paragraph) > max_chars:
            flush()
            for start in range(0, len(paragraph), max_chars):
                piece = paragraph[start:start + max_chars].strip()
                if piece:
                    chunks.append(piece)
            continue
        if current and len(current) + len(paragraph) + 2 > max_chars:
            flush()
            current = paragraph
        else:
            current = f"{current}\n\n{paragraph}" if current else paragraph
    flush()
    return chunks


def chunk_unit(text: str, max_chars: int = 2000, min_chars: int = 160) -> list[str]:
    # 分集失败占位（没有正文）不送模型
    if "处理失败" in text and len(text) < 300:
        return []
    chunks = raw_chunks(text, max_chars)
    return [chunk for chunk in chunks if len(chunk) >= min_chars]


def build_chunks(files: list[tuple[Path, Path]], explicit_role: str,
                 role_map: dict[str, str], max_chars: int,
                 min_chars: int) -> tuple[list[dict], list[dict]]:
    chunks: list[dict] = []
    skipped: list[dict] = []
    for path, root in files:
        role = resolve_role(path, root, explicit_role, role_map)
        try:
            rel = path.relative_to(root).as_posix()
        except ValueError:
            rel = path.name
        if not role:
            skipped.append({"path": rel, "reason": "未映射岗位"})
            continue
        try:
            text = clean_markdown(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError) as error:
            skipped.append({"path": rel, "reason": f"读取失败：{error}"})
            continue
        if not text.strip():
            skipped.append({"path": rel, "reason": "空文档"})
            continue
        units = split_units(text, path)
        unit_count = 0
        for unit_index, unit in enumerate(units):
            pieces = chunk_unit(unit["text"], max_chars, min_chars)
            if not pieces:
                continue
            unit_count += 1
            for chunk_index, piece in enumerate(pieces):
                chunks.append({
                    "role": role,
                    "path": path,
                    "rel": rel,
                    "doc": rel,
                    "unit_label": unit["label"],
                    "unit_title": unit["title"],
                    "unit_index": unit_index,
                    "chunk_index": chunk_index,
                    "text": piece,
                })
        if unit_count == 0:
            skipped.append({"path": rel, "reason": "没有可用正文"})
    return chunks, skipped


def even_indices(total: int, limit: int) -> list[int]:
    """按等间距选下标，保证长课程/多集文档不会被前面的章节占满。"""
    if total <= 0 or limit <= 0:
        return []
    if limit >= total:
        return list(range(total))
    if limit == 1:
        return [0]
    picked = {round(i * (total - 1) / (limit - 1)) for i in range(limit)}
    return sorted(picked)


def sample_chunk_indices(chunks: list[dict], limit: int) -> list[int]:
    """跨文件按知识块数量比例分配抽样名额，再在文件内等间距抽取。

    只在全部知识块上做等间距抽样时，靠前的超长文件会占满名额，后面的文件
    即使有很大篇幅也抽不到。这里先给每个文件至少 1 个名额，其余名额按
    知识块数量比例分配（最大余数法），保证多文件批次都能覆盖到。
    """
    total = len(chunks)
    if total <= 0 or limit <= 0:
        return []
    if limit >= total:
        return list(range(total))
    doc_indices: dict[str, list[int]] = {}
    for index, chunk in enumerate(chunks):
        key = chunk.get("doc") or chunk.get("rel") or ""
        doc_indices.setdefault(key, []).append(index)
    groups = list(doc_indices.values())
    if len(groups) == 1:
        return even_indices(total, limit)
    if limit < len(groups):
        # 名额比文件还少：优先覆盖知识块最多的文件，各抽 1 块。
        ordered = sorted(groups, key=len, reverse=True)[:limit]
        return sorted(group[len(group) // 2] for group in ordered)
    quotas = [max(1, int(limit * len(group) / total)) for group in groups]
    remainders = [limit * len(group) / total - quota for group, quota in zip(groups, quotas)]
    while sum(quotas) < limit:
        candidates = [i for i, group in enumerate(groups) if quotas[i] < len(group)]
        if not candidates:
            break
        pick = max(candidates, key=lambda i: (remainders[i], len(groups[i])))
        quotas[pick] += 1
        remainders[pick] = -1.0
    while sum(quotas) > limit:
        candidates = [i for i in range(len(groups)) if quotas[i] > 1]
        if not candidates:
            break
        pick = min(candidates, key=lambda i: (remainders[i], len(groups[i])))
        quotas[pick] -= 1
        remainders[pick] = -1.0
    per_doc: list[list[int]] = []
    for group, quota in zip(groups, quotas):
        per_doc.append([group[i] for i in even_indices(len(group), quota)])
    # 按文件轮转输出顺序：生成到目标题量会提前停止，轮转能保证前几轮就覆盖所有文件。
    ordered: list[int] = []
    round_index = 0
    while any(round_index < len(picks) for picks in per_doc):
        for picks in per_doc:
            if round_index < len(picks):
                ordered.append(picks[round_index])
        round_index += 1
    return ordered


def load_existing() -> list[dict]:
    try:
        from interview import bank
        return bank._load_question_bank()
    except Exception:
        return []


def text_terms(text: str) -> set[str]:
    """用于关键词/内容相似度判断的中文二元组 + 英文单词集合。"""
    raw = str(text or "").lower()
    terms = set(re.findall(r"[a-z0-9_]{2,}", raw))
    for run in re.findall(r"[一-鿿]+", raw):
        if len(run) == 1:
            terms.add(run)
        else:
            terms.update(run[index:index + 2] for index in range(len(run) - 1))
    return terms


def keyword_tokens(keywords) -> set[str]:
    tokens = set()
    for word in keywords or []:
        norm = normalize(word)
        if norm:
            tokens.add(norm)
    return tokens


def build_role_context(role: str, existing: list[dict]) -> dict:
    role_records = [item for item in existing
                    if str(item.get("role", "")).strip() == role]
    categories = Counter(
        str(item.get("category", "")).strip()
        for item in role_records if str(item.get("category", "")).strip())
    questions = []
    index = []
    for item in role_records:
        question = str(item.get("question", "")).strip()
        if not question:
            continue
        questions.append(question)
        norm = normalize(question)
        if not norm:
            continue
        index.append({
            "raw": question,
            "norm": norm,
            "terms": text_terms(question),
            "keywords": keyword_tokens(item.get("keywords")),
        })
    return {
        "questions": questions,
        "categories": [name for name, _count in categories.most_common(12)],
        "index": index,
    }


def build_prompt(role: str, want: int, chunk: dict, context: dict) -> str:
    avoid = "\n".join(f"- {q[:100]}" for q in context["questions"][:60])
    category_hint = "、".join(context["categories"][:10])
    section = ""
    if chunk.get("unit_label"):
        section = f"\n所属分集：{chunk['unit_label']} · {chunk.get('unit_title', '')}"
    return (
        f"你是「{role}」岗位面试题命题人。请根据下面的知识资料节选，提炼知识点，"
        f"命制最多 {want} 道适合中文口头面试练习的原创题目。\n"
        "要求：\n"
        "- 只根据资料内容出题，不要编造资料里没有的具体数字、事实或结论；\n"
        "- 用自然中文直接向候选人提问，考察理解、原理、对比、取舍、排错和场景应用；\n"
        "- 不要出选择题、填空题、判断题；不要照抄资料原句，也不要只把标题改成问句；\n"
        "- 题目必须能脱离资料独立理解，禁止出现「本视频 / 本讲 / 老师 / 课件 / "
        "根据资料 / 上述内容」等指代；\n"
        "- 资料充足时尽量给出接近上限的不同题目，覆盖资料中不同知识点或角度，不要只围绕一两个点重复出题；\n"
        "- 同一道题只问一个核心点；题干控制在 12–200 字；\n"
        "- category 用简短主题分类"
        + (f"，优先参考已有分类：{category_hint}；也可自拟更贴切的分类" if category_hint else
           "（如 并发、框架、数据建模、存储、算法、工程化）")
        + "；\n"
        "- difficulty 取 基础 / 进阶 / 深入；keywords 给 2–4 个关键词；\n"
        "- 如果资料不足以出题，少出几道或返回空数组，不要凑数。\n"
        + (f"\n已有同岗位题目（避免重复或近似）：\n{avoid}\n" if avoid else "")
        + f"\n资料文件：{chunk['doc']}{section}\n资料节选：\n{chunk['text']}"
    )


def clean_item(item: dict, role: str, chunk: dict, source_name: str,
               license_text: str) -> dict | None:
    if not isinstance(item, dict):
        return None
    question = re.sub(r"\s+", " ", str(item.get("question") or "")).strip()
    if len(question) < 8 or len(question) > 300:
        return None
    if any(pattern.search(question) for pattern in BAD_QUESTION_PATTERNS):
        return None
    category = re.sub(r"\s+", " ", str(item.get("category") or "")).strip()[:40] or "综合"
    difficulty = str(item.get("difficulty") or "").strip()
    if difficulty not in DIFFICULTIES:
        difficulty = "进阶"
    keywords: list[str] = []
    for raw_word in item.get("keywords") or []:
        word = str(raw_word).strip()
        if word and word not in keywords:
            keywords.append(word)
    keywords = keywords[:4] or [category]
    record = {
        "question": question,
        "keywords": keywords,
        "role": role,
        "category": category,
        "level": "",
        "difficulty": difficulty,
        "stage": "",
        "lang": "zh",
        "source": f"doc:{source_name}",
        "license": license_text,
        "doc": chunk["doc"],
    }
    if chunk.get("unit_label"):
        record["section"] = f"{chunk['unit_label']} · {chunk.get('unit_title', '')}".strip(" ·")[:120]
    return record


def duplicate_reason(question: str, keywords, seen_norm: set[str],
                    role_index: list[dict]) -> str:
    """内容去重门：返回 exact / near / keyword；允许同主题但不同表述的相似题。

    - exact：规范化题干完全一致；
    - near：题干规范化后 SequenceMatcher ≥ 0.88（几乎只是换标点/语气）；
    - keyword：关键词高度重合（Jaccard ≥ 0.8）且题干词/文本也高度相似（术语 Jaccard ≥ 0.72
      或文本相似度 ≥ 0.8），用于拦住换一种说法但仍是同一道题的重复；
      仅关键词相同但问法/角度不同则放行。
    """
    key = normalize(question)
    if not key or key in seen_norm:
        return "exact"
    q_terms = text_terms(question)
    cand_keywords = keyword_tokens(keywords)
    for entry in role_index:
        other = entry["norm"]
        other_terms = entry["terms"]
        ratio = None
        if abs(len(other) - len(key)) <= max(20, int(len(key) * 0.5)):
            ratio = difflib.SequenceMatcher(None, key, other).ratio()
            if ratio >= 0.88:
                return "near"
        other_keywords = entry["keywords"]
        if not cand_keywords or not other_keywords:
            continue
        union = cand_keywords | other_keywords
        keyword_overlap = len(cand_keywords & other_keywords) / len(union) if union else 0
        if keyword_overlap < 0.8:
            continue
        term_union = q_terms | other_terms
        term_overlap = len(q_terms & other_terms) / len(term_union) if term_union else 0
        if ratio is None:
            ratio = difflib.SequenceMatcher(None, key, other).ratio()
        if term_overlap >= 0.72 or ratio >= 0.8:
            return "keyword"
    return ""


def cache_key(prompt: str) -> str:
    payload = json.dumps({"version": PROMPT_VERSION, "prompt": prompt},
                         ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def cached_call(prompt: str, role: str, want: int, chunk: dict, index: int) -> list | None:
    import agent

    key = cache_key(prompt)
    cache_file = CACHE_DIR / f"{key}.json"
    if cache_file.is_file():
        try:
            data = json.loads(cache_file.read_text(encoding="utf-8"))
            if isinstance(data, dict) and isinstance(data.get("questions"), list):
                return data["questions"]
        except (OSError, ValueError):
            pass
    result = agent._workflow_agent_call(
        prompt, SCHEMA, f"doc-q:{role}:{index}", {"agents": 0, "tokens": 0})
    questions = (result or {}).get("questions")
    if not isinstance(questions, list):
        return None
    try:
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        cache_file.write_text(
            json.dumps({"questions": questions}, ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass
    return questions


def print_inventory(chunks: list[dict], skipped: list[dict],
                    count: int, per_chunk: int, max_chunks: int) -> None:
    by_role: dict[str, list[dict]] = defaultdict(list)
    for chunk in chunks:
        by_role[chunk["role"]].append(chunk)
    files_by_role: dict[str, set[str]] = defaultdict(set)
    units_by_role: dict[str, set[tuple[str, str]]] = defaultdict(set)
    for chunk in chunks:
        files_by_role[chunk["role"]].add(chunk["doc"])
        units_by_role[chunk["role"]].add((chunk["doc"], chunk["unit_label"] or chunk["doc"]))

    print(f"可用知识块：{len(chunks)} 个，涉及岗位 {len(by_role)} 个")
    total_chunks = max(1, len(chunks))
    planned_total = 0
    for role, role_chunks in sorted(by_role.items(), key=lambda kv: -len(kv[1])):
        # 多岗位目录按块数比例分配目标题量；单岗位则全部使用 --count
        if len(by_role) <= 1:
            target = count
        else:
            target = max(1, round(count * len(role_chunks) / total_chunks))
        auto_limit = max(1, math.ceil(target / max(1, per_chunk)) * 2)
        limit = min(len(role_chunks), max_chunks or auto_limit)
        planned_total += limit
        print(
            f"  - {role}: {len(files_by_role[role])} 个文件 / "
            f"{len(units_by_role[role])} 个分集(单元) / {len(role_chunks)} 个知识块；"
            f"目标约 {target} 题，计划调用 {limit} 次（每次最多 {per_chunk} 题）"
        )
    if skipped:
        reasons = Counter(item["reason"] for item in skipped)
        print(f"跳过文件 {len(skipped)} 个：" + "、".join(f"{k} {v}" for k, v in reasons.items()))
        for item in skipped[:8]:
            print(f"  - {item['path']}（{item['reason']}）")
        if len(skipped) > 8:
            print(f"  ... 其余 {len(skipped) - 8} 个")


def main() -> int:
    parser = argparse.ArgumentParser(description="从 Markdown 笔记固定流程生成面试题")
    parser.add_argument("--input", nargs="+", required=True)
    parser.add_argument("--role", default="auto",
                        help="岗位名；默认 auto，按目录映射自动判断")
    parser.add_argument("--role-map", default="",
                        help="可选 JSON 文件：{\"目录或文件名\": \"岗位\"}，覆盖默认映射")
    parser.add_argument("--source-name", default="video-notes")
    parser.add_argument("--license", default="用户提供的视频转写笔记")
    parser.add_argument("--output", default="")
    parser.add_argument("--count", type=int, default=30)
    parser.add_argument("--per-chunk", type=int, default=10,
                        help="每个知识块最多出多少题（默认 10）")
    parser.add_argument("--max-chars", type=int, default=2000,
                        help="每个知识块的最大字数（默认 2000）")
    parser.add_argument("--min-chars", type=int, default=160)
    parser.add_argument("--max-chunks", type=int, default=0,
                        help="每个岗位最多调用模型多少次；0=按目标题量自动估算")
    parser.add_argument("--dry-run", action="store_true", help="只统计文件/分集/知识块，不调用模型")
    parser.add_argument("--ignore-source-prefix", action="append", default=[],
                        help="去重时忽略 source 以这些前缀开头的已有题（可重复/逗号分隔，用于重跑某批题）")
    args = parser.parse_args()

    files = collect_files(args.input)
    if not files:
        raise SystemExit("没有找到可用的 Markdown 文档")
    role_map = load_role_map(args.role_map)
    chunks, skipped = build_chunks(
        files, args.role, role_map, max(500, args.max_chars), max(0, args.min_chars))
    if not chunks:
        print_inventory(chunks, skipped, args.count, args.per_chunk, args.max_chunks)
        raise SystemExit("没有可用的知识块（检查 --role / --role-map）")

    if args.dry_run:
        print(f"输入文件：{len(files)} 个")
        print_inventory(chunks, skipped, args.count, args.per_chunk, args.max_chunks)
        return 0

    if not args.output:
        raise SystemExit("生成题目需要 --output 指定输出 JSON 路径")

    ignore_prefixes = []
    for raw_prefix in args.ignore_source_prefix:
        for prefix in str(raw_prefix or "").split(","):
            if prefix.strip():
                ignore_prefixes.append(prefix.strip())
    existing = load_existing()
    if ignore_prefixes:
        existing = [item for item in existing
                    if not any(str(item.get("source", "")).startswith(prefix)
                               for prefix in ignore_prefixes)]
    contexts = {role: build_role_context(role, existing)
                for role in {chunk["role"] for chunk in chunks}}
    role_indexes = {role: list(context["index"]) for role, context in contexts.items()}
    seen: set[str] = {normalize(item.get("question", "")) for item in existing}
    filter_stats: Counter = Counter()
    records: list[dict] = []
    generated_by_role: Counter = Counter()

    by_role: dict[str, list[dict]] = defaultdict(list)
    for chunk in chunks:
        by_role[chunk["role"]].append(chunk)
    total_chunks = max(1, len(chunks))

    call_index = 0
    for role, role_chunks in sorted(by_role.items(), key=lambda kv: -len(kv[1])):
        if len(by_role) <= 1:
            target = max(1, int(args.count))
        else:
            target = max(1, round(args.count * len(role_chunks) / total_chunks))
        auto_limit = max(1, math.ceil(target / max(1, args.per_chunk)) * 2)
        limit = min(len(role_chunks), args.max_chunks or auto_limit)
        indices = sample_chunk_indices(role_chunks, limit)
        print(f"[岗位] {role}：目标 {target} 题，均匀抽选 {len(indices)}/{len(role_chunks)} 个知识块")
        for picked, chunk_index in enumerate(indices, 1):
            if generated_by_role[role] >= target:
                break
            chunk = role_chunks[chunk_index]
            want = min(max(1, args.per_chunk), target - generated_by_role[role])
            context = contexts[role]
            prompt = build_prompt(role, want, chunk, context)
            call_index += 1
            raw_questions = None
            last_error = None
            for attempt in range(1, 4):
                try:
                    raw_questions = cached_call(prompt, role, want, chunk, call_index)
                    last_error = None
                except Exception as error:
                    raw_questions = None
                    last_error = error
                if raw_questions is not None:
                    break
                if attempt < 3:
                    print(f"[重试] {role} 第 {picked}/{len(indices)} 块第 {attempt} 次失败"
                          f"{'：' + str(last_error) if last_error else '（空响应）'}，稍后重试")
                    time.sleep(2 * attempt)
            if raw_questions is None:
                print(f"[跳过] {role} 第 {picked}/{len(indices)} 块生成失败"
                      f"{'：' + str(last_error) if last_error else '（空响应）'}")
                continue
            for item in raw_questions or []:
                if generated_by_role[role] >= target:
                    break
                record = clean_item(item, role, chunk, args.source_name, args.license)
                if not record:
                    filter_stats["quality"] += 1
                    continue
                reason = duplicate_reason(record["question"], record["keywords"],
                                          seen, role_indexes[role])
                if reason:
                    filter_stats[reason] += 1
                    continue
                key = normalize(record["question"])
                seen.add(key)
                role_indexes[role].append({
                    "raw": record["question"], "norm": key,
                    "terms": text_terms(record["question"]),
                    "keywords": keyword_tokens(record["keywords"]),
                })
                records.append(record)
                generated_by_role[role] += 1
            print(
                f"[进度] {role} {picked}/{len(indices)} 块 "
                f"({chunk.get('unit_label') or chunk['doc']}) → "
                f"本岗位 {generated_by_role[role]}/{target} 题，累计 {len(records)} 题"
            )

    if not records:
        raise SystemExit("没有生成任何题目（可能都被去重/质量规则过滤了，检查日志）")
    output = Path(args.output)
    if not output.is_absolute():
        output = ROOT / output
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(records, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"已生成 {len(records)} 道题 → {output}")
    by_out_role = Counter(item["role"] for item in records)
    for role, number in by_out_role.most_common():
        print(f"  - {role}: {number} 道")
    if filter_stats:
        print("过滤统计：" + "、".join(f"{key} {value}" for key, value in filter_stats.items()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
