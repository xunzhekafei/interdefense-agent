"""面试评分：证据校验、问答切分、逐题评分与确定性汇总。"""

import json
import os
import pathlib
import re

from interview_spec import (DEFAULT_ROUNDS, DIMENSION_NAMES, MIN_SCORED_ROUNDS,
                            SCORING_VERSION, SKIP_REASONS, bands_for, classify_answer,
                            dimension_names, dimensions_for, rubric_for, weighted_overall)
from script_summary import focus_checks as check_focus
from script_units import (coverage as unit_coverage, resolve_refs, unit_of_question,
                          unit_of_quote)

from .errors import WorkflowInputError


ROOT = pathlib.Path(__file__).resolve().parent.parent
ARCHIVE_DIR = ROOT / ".transcripts"
# 报告分批与 workflow 并发共用同一个环境变量；这里独立读取，避免依赖 agent.py。
try:
    REPORT_MAX_PARALLEL = max(1, int(os.environ.get("WORKFLOW_MAX_PARALLEL", "8")))
except ValueError:
    REPORT_MAX_PARALLEL = 8


INTERVIEW_SCORE_DIMENSIONS = DIMENSION_NAMES

# 语音转写的回答在打分时会带上这个标注：本地 ASR 会把技术名词听错
# （实测「风控反欺诈」→「分控反击诈」、「CatBoost 做建模」→「CADBoost 做节目」），
# 那不算候选人说错。标注由 Web 端按 input_mode 打上，CLI 里没有。
VOICE_MARK = "语音转写"

INTERVIEW_QA_SCHEMA = {
    "type": "object",
    "properties": {"qa": {"type": "array", "items": {
        "type": "object",
        "properties": {"question": {"type": "string"}, "answer": {"type": "string"}},
        "required": ["question", "answer"]}}},
    "required": ["qa"],
}
INTERVIEW_SCORE_SCHEMA = {
    "type": "object",
    "properties": {
        **{dimension: {"type": "number"} for dimension in INTERVIEW_SCORE_DIMENSIONS},
        "evidence": {"type": "string"},
        "suggestion": {"type": "string"},
    },
    "required": [*INTERVIEW_SCORE_DIMENSIONS, "evidence", "suggestion"],
}


def score_dimensions(scene: str = "") -> tuple:
    """对应场景的评分维度（答辩/汇报是另一套四维）。"""
    return tuple(dimension_names(scene))


def score_schema(dims: tuple) -> dict:
    """逐题评分 schema：维度名随场景变化。"""
    return {
        "type": "object",
        "properties": {
            **{name: {"type": "number"} for name in dims},
            "evidence": {"type": "string"},
            "suggestion": {"type": "string"},
        },
        "required": [*dims, "evidence", "suggestion"],
    }


def report_schema(dims: tuple) -> dict:
    """汇总报告 schema：dimension_scores 的键随场景变化。"""
    return {
        "type": "object",
        "properties": {
            "overall": {"type": "number", "minimum": 0, "maximum": 10},
            "dimension_scores": {
                "type": "object",
                "properties": {name: {"type": "number", "minimum": 0, "maximum": 10}
                               for name in dims},
                "required": list(dims)},
            "strengths": {"type": "array", "items": {"type": "string"}},
            "weaknesses": {"type": "array", "items": {"type": "string"}},
            "recommendations": {"type": "array", "items": {"type": "string"}},
            "summary": {"type": "string"},
        },
        "required": ["overall", "dimension_scores", "strengths",
                     "weaknesses", "recommendations", "summary"],
    }


# ---- 评分证据的原话校验 ----
# 报告里的 evidence 必须是候选人回答的逐字原文。模型经常改写、概括，或者把
# 面试官的问题当成候选人的话——「有依据的反馈」就变成了摆设。
# 非法证据先带修正提示重试；重试耗尽就标记未通过，但保留分数，不让整份报告失败。
EVIDENCE_MAX_RETRIES = 2
_EVIDENCE_QUOTE_PATTERNS = (
    re.compile(r"「(.+?)」"),
    re.compile(r"『(.+?)』"),
    re.compile(r"“(.+?)”"),
    re.compile(r'"(.+?)"'),
)
_EVIDENCE_PREFIXES = (
    "候选人说：", "候选人回答：", "候选人表示：", "候选人提到：",
    "他回答：", "他说：", "原话：", "证据：", "回答：",
)


def _normalize_evidence(text: str) -> str:
    return re.sub(r"\s+", "", text or "")


def _extract_evidence_quote(evidence: str) -> str:
    """有引号取引号内最长的内容；没有就去掉「候选人说：」这类前缀。"""
    text = (evidence or "").strip()
    quotes = [match.group(1) for pattern in _EVIDENCE_QUOTE_PATTERNS
              for match in pattern.finditer(text)]
    if quotes:
        return max(quotes, key=len).strip()
    for prefix in _EVIDENCE_PREFIXES:
        if text.startswith(prefix):
            text = text[len(prefix):].strip()
            break
    return text.strip("。；;，, ")


def validate_evidence(evidence: str, answer: str) -> tuple[bool, str, str]:
    """返回 (是否通过, 取出的原话, 失败原因)。

    通过时第二个值是纯原话——调用方应替换模型写的 evidence，
    这样报告里不会残留「候选人说：」之类的框架词。
    """
    quote = _extract_evidence_quote(evidence)
    if not quote:
        return False, "", "证据为空"
    normalized = _normalize_evidence(quote)
    if len(normalized) < 2:
        return False, quote, "证据太短"
    if normalized not in _normalize_evidence(answer):
        return False, quote, "不是候选人回答的逐字原文"
    return True, quote, ""


def validate_evidence_any(evidence: str, answers: list) -> tuple[bool, str, str]:
    """多轮场景：原话可以来自任意一轮候选人回答。"""
    quote = _extract_evidence_quote(evidence)
    if not quote:
        return False, "", "证据为空"
    normalized = _normalize_evidence(quote)
    if len(normalized) < 2:
        return False, quote, "证据太短"
    if any(normalized in _normalize_evidence(answer) for answer in answers):
        return True, quote, ""
    return False, quote, "不是任何一轮候选人回答的逐字原文"


INTERVIEW_REPORT_SCHEMA = {
    "type": "object",
    "properties": {
        "overall": {"type": "number", "minimum": 0, "maximum": 10,
                    "description": "总分，0-10 分制，等于四个维度分按权重加权求和"},
        "dimension_scores": {
            "type": "object",
            "properties": {dimension: {"type": "number", "minimum": 0, "maximum": 10}
                           for dimension in INTERVIEW_SCORE_DIMENSIONS},
            "required": list(INTERVIEW_SCORE_DIMENSIONS)},
        "strengths": {"type": "array", "items": {"type": "string"}},
        "weaknesses": {"type": "array", "items": {"type": "string"}},
        "recommendations": {"type": "array", "items": {"type": "string"}},
        "summary": {"type": "string"},
    },
    "required": ["overall", "dimension_scores", "strengths",
                 "weaknesses", "recommendations", "summary"],
}


def _render_transcript_file(path_text: str, tail: int = 0) -> str:
    """从压缩器存档（.transcripts/*.txt，消息 JSON 列表）重建对话文本。

    tail <= 0 时使用全部消息；长面试（30/50 轮）默认不能只取最后 80 条。
    """
    path = pathlib.Path(path_text)
    if not path.is_absolute():
        path = ROOT / path_text
    path = path.resolve()
    if not path.is_relative_to(ROOT.resolve()):
        raise WorkflowInputError(f"记录文件路径越界：{path_text}")
    if not path.is_file():
        raise WorkflowInputError(f"找不到记录文件：{path_text}")
    try:
        messages = json.loads(path.read_text(encoding="utf-8"))
    except Exception as error:
        raise WorkflowInputError(f"记录文件解析失败（应为消息 JSON 列表）：{error}")
    if not isinstance(messages, list):
        raise WorkflowInputError("记录文件格式不对：应为消息列表")
    lines = []
    selected = messages if tail <= 0 else messages[-max(1, int(tail)):]
    for message in selected:
        role = "面试官" if message.get("role") == "assistant" else "候选人"
        content = message.get("content")
        if isinstance(content, str):
            text = content
        elif isinstance(content, list):
            text = "\n".join(
                str(block.get("text", "")) for block in content
                if isinstance(block, dict) and block.get("type") == "text")
        else:
            text = ""
        if text.strip():
            lines.append(f"{role}：{text.strip()}")
    return "\n\n".join(lines)


def _split_transcript_lines(text: str, max_chars: int = 6000) -> list[str]:
    """按行把长记录切成若干段（不切在行中间，**也不切在代码块中间**）。

    代码块那条尤其要紧：候选人写代码时如果被从中间切断，那一段的评分会看到
    「代码到此中断」，把完整正确的实现判成没写完。实测出现过——一段正确的
    手写 AUC 在 `for k in range(i, j + 1):` 之后被切开，实际代码里的
    rank_sum 累加、循环推进和 return 全在下一段里，却被判成「三样都缺」。
    代码块本身超过 max_chars 时不强切（宁可这一段大一点）。
    """
    chunks: list[str] = []
    current: list[str] = []
    size = 0
    in_fence = False          # 进入本行之前是否处在未闭合的代码块里
    for line in text.splitlines():
        opens_or_closes = line.lstrip().startswith("```")
        if size + len(line) + 1 > max_chars and current and not in_fence:
            chunks.append("\n".join(current))
            current, size = [], 0
        current.append(line)
        size += len(line) + 1
        if opens_or_closes:
            in_fence = not in_fence
    if current:
        chunks.append("\n".join(current))
    return chunks or [""]


_QA_MARKER = re.compile(r"(?m)^(面试官|候选人)(?:（[^）\n]*）)?：")


def _split_transcript_qa(text: str, max_chars: int = 6000) -> list[str] | None:
    """按「面试官/候选人」边界切段，保证一个问题和一个回答不被拆到两段。

    返回 None 表示没有足够的问答边界（例如任意文本或只有一道题），
    交给 _split_transcript_lines 的通用行切分。
    """
    markers = list(_QA_MARKER.finditer(text))
    if not markers:
        return None
    blocks: list[str] = []
    current: str | None = None
    for index, marker in enumerate(markers):
        end = markers[index + 1].start() if index + 1 < len(markers) else len(text)
        segment = text[marker.start():end].strip("\n")
        if marker.group(1) == "面试官" or current is None:
            if current is not None:
                blocks.append(current)
            current = segment
        else:
            current += "\n\n" + segment
    if current is not None:
        blocks.append(current)
    if len(blocks) < 2:
        return None

    chunks: list[str] = []
    current_lines: list[str] = []
    size = 0
    for block in blocks:
        # 单个问答超过上限时整块保留，绝不把一个回答从中间切开。
        if current_lines and size + len(block) + 2 > max_chars:
            chunks.append("\n\n".join(current_lines))
            current_lines, size = [], 0
        current_lines.append(block)
        size += len(block) + 2
    if current_lines:
        chunks.append("\n\n".join(current_lines))
    return chunks or None


def _split_transcript(text: str, max_chars: int = 6000) -> list[str]:
    """优先按问答边界切分；没有边界时退回通用行切分。"""
    return _split_transcript_qa(text, max_chars) or _split_transcript_lines(text, max_chars)


def _score_means(items: list[dict], dims=None) -> dict[str, float]:
    """从逐题评分算各维度均分；汇总模型只负责文字，不再负责分数。"""
    names = DIMENSION_NAMES if dims is None else dims
    means: dict[str, float] = {}
    for name in names:
        values = [float(item[name]) for item in items
                  if isinstance(item.get(name), (int, float))
                  and not isinstance(item.get(name), bool)]
        if values:
            means[name] = round(sum(values) / len(values), 2)
    return means


def _interview_report(ctx, args: dict) -> dict:
    """评分：解析问答 → 逐题评分 → 剔除无效作答 → 汇总报告。

    答辩/汇报与求职面试用两套维度（interview_spec.SCENE_DIMENSIONS）：
    维度、权重、判断依据与分档标尺全部从那里读，这里不硬编码维度名。
    分数一律由代码从逐题分计算；汇总模型只写定性总结。
    """
    role = str(args.get("role", "技术岗")).strip() or "技术岗"
    scene = str(args.get("scene") or "interview")
    dims = score_dimensions(scene)
    weights = dimensions_for(scene)
    rubrics = rubric_for(scene)
    bands = bands_for(scene)
    examiner = ("答辩评委" if scene in ("defense", "presentation")
                else f"{role}方向的资深面试官")

    # 答辩/汇报才有陈述单元；求职面试传空列表，行为与改造前一致。
    units = [unit for unit in (args.get("units") or [])
             if isinstance(unit, dict) and unit.get("id")]
    focus = [item for item in (args.get("focus") or [])
             if isinstance(item, dict) and str(item.get("text") or "").strip()]

    # Web 端手里本来就有结构化 messages，直接传 qa 过来，不必再让模型解析一遍。
    qa: list[dict] = []
    raw_qa = args.get("qa")
    if isinstance(raw_qa, list):
        for item in raw_qa:
            if not isinstance(item, dict):
                continue
            question = str(item.get("question", "")).strip()
            answer = str(item.get("answer", "")).strip()
            if question and answer:
                qa.append({"question": question, "answer": answer,
                           "unit_ref": resolve_refs(units, item.get("unit_ref") or [])})
        if raw_qa and not qa:
            raise WorkflowInputError("args.qa 里没有有效的问答对")

    if qa:
        ctx.phase("解析")
    else:
        transcript = str(args.get("transcript", "")).strip()
        if not transcript:
            source = str(args.get("transcript_file", "")).strip()
            if not source:
                archives = sorted(ARCHIVE_DIR.glob("*.txt"))[-6:]
                best = None
                for path in reversed(archives):
                    try:
                        if len(json.loads(path.read_text(encoding="utf-8"))) >= 20:
                            best = path
                            break
                    except Exception:
                        continue
                if best is None and archives:
                    best = archives[-1]
                if best is not None:
                    source = str(best)
                    print(f"  [workflow] 未提供记录——自动使用存档：{best.name}")
            if source:
                transcript = _render_transcript_file(
                    source, int(args.get("tail", 0) or 0))
        if not transcript.strip():
            raise WorkflowInputError(
                "没有可用的问答记录——传 args.transcript（问答文本）、"
                "args.qa（结构化问答对），或传 args.transcript_file 指向 .transcripts/ 里的存档")

        ctx.phase("解析")
        chunks = _split_transcript(transcript)
        if args.get("include_all") is False:
            chunks = chunks[-REPORT_MAX_PARALLEL:]
        parsed_chunks = []
        for start in range(0, len(chunks), REPORT_MAX_PARALLEL):
            parsed_chunks.extend(ctx.parallel([
                (lambda chunk=chunk, index=index: ctx.agent(
                    f"把下面这段面试问答记录整理成结构化问答对（第 {index + 1}/{len(chunks)} 段；"
                    "面试官的追问和候选人的回答都要保留，一轮追问算一题。"
                    f"若候选人回答带「{VOICE_MARK}」标注，请在 answer 里原样保留这个标注，"
                    "它会影响后面的评分口径）：\n\n" + chunk,
                    schema=INTERVIEW_QA_SCHEMA, label=f"parse:{index}"))
                for index, chunk in enumerate(chunks[start:start + REPORT_MAX_PARALLEL], start)
            ]))
        qa = [item for parsed in parsed_chunks for item in parsed.get("qa", [])]
        if not qa:
            raise WorkflowInputError(
                "没能从记录里解析出任何问答对——记录可能为空或不是面试对话；"
                "如果对话被压缩过，改用 transcript_file 指向 .transcripts/ 里最新的存档重试")

    target_rounds = int(args.get("rounds") or DEFAULT_ROUNDS)
    scored_qa = []
    skipped_questions = []
    for item in qa:
        kind = classify_answer(item["question"], item["answer"])
        if kind == "score":
            scored_qa.append(item)
        else:
            skipped_questions.append({
                "question": item["question"],
                "answer": item["answer"],
                "reason": kind,
                "reason_text": SKIP_REASONS.get(kind, "未计分"),
            })
    if not scored_qa:
        raise WorkflowInputError(
            "没有有效回答可以评分——所有轮次都是空白、问候、重复题目或主动跳过")
    qa = scored_qa

    rubric_lines = "\n".join(f"- {name}：{rubrics.get(name, '')}" for name in dims)
    band_lines = "\n".join(f"- {span}：{desc}" for span, desc in bands)

    def score_answer(_value, item, index):
        unit_hint = ""
        refs = resolve_refs(units, item.get("unit_ref") or [])
        if refs:
            quoted = "\n".join(
                f"{unit['id']}【{unit.get('section', '其他')}】{unit.get('text', '')}"
                for unit in units if unit["id"] in refs)
            if quoted:
                unit_hint = (
                    "\n\n本轮追问锚定的陈述单元（候选人先前提交的讲稿原文，不是本轮回答）：\n"
                    + quoted +
                    "\n评分时对照这段陈述：本轮回答是否偏离、是否补充了新证据、"
                    "有没有和讲稿自相矛盾。")
        prompt = (
            f"你是{examiner}，给下面这道题的候选人回答打分"
            f"（每个维度 0-10 的整数）：\n\n问题：{item['question']}\n\n"
            f"候选人回答：{item['answer']}\n\n"
            "每个维度评什么：\n" + rubric_lines + "\n\n"
            "评分标尺（先判断落在哪一档，再在档内给分，不要凭印象）：\n"
            + band_lines + "\n"
            "同一份回答重复评分时应落在同一档、分数基本一致；"
            "不确定时按证据不足下调，不要按印象上调。\n\n"
            f"注意：带「{VOICE_MARK}」标注的回答是语音识别转出来的文字，"
            "其中的术语拼写、同音字多半是识别错误而不是候选人说错——"
            "这类识别问题不要扣分；但概念、原理、方案上的错误照常扣分。"
            "evidence 字段必须是候选人回答里的逐字原文：只摘录，不改写、"
            "不概括、不加「候选人说」之类的前缀；不要跨轮拼接；引用面试官的问题不算。"
            "suggestion 用一两句话说清「改什么、怎么改」，最多 80 字，不要写成 1/2/3 分条。"
            + unit_hint
        )
        correction = ""
        scored = None
        for attempt in range(EVIDENCE_MAX_RETRIES + 1):
            label = f"score:{index}" if attempt == 0 else f"score:{index}:retry{attempt}"
            scored = ctx.agent(
                prompt + correction, schema=score_schema(dims),
                label=label, phase="逐题评分")
            passed, quote, reason = validate_evidence(
                scored.get("evidence", ""), item["answer"])
            if passed:
                scored["evidence"] = quote
                scored["evidence_verified"] = True
                break
            correction = (
                f"\n\n上一次输出的 evidence 是：「{scored.get('evidence', '')}」，"
                f"它{reason}。请重新输出：evidence 只能摘录候选人回答里的连续原文，"
                "不要改写、不要概括、不要加前缀。")
        else:
            scored["evidence_verified"] = False
        linked = list(refs)
        if not linked:
            hit = unit_of_question(units, item["question"])
            if hit:
                linked = [hit]
        if not linked:
            hit = unit_of_quote(units, scored.get("evidence", ""))
            if hit:
                linked = [hit]
        return {"question": item["question"], "unit_ref": linked, **scored}

    scored_questions: list = []
    total_questions = len(qa)

    def emit_scored(local_index, value, offset=0):
        ctx.task.event("report.question", index=offset + local_index,
                       total=total_questions, item=value)

    for start in range(0, len(qa), REPORT_MAX_PARALLEL):
        batch = qa[start:start + REPORT_MAX_PARALLEL]
        scored_questions.extend(ctx.pipeline(
            batch, score_answer,
            on_done=lambda i, v, offset=start: emit_scored(i, v, offset)))

    # 全 0 分的逐题结果视为无效作答：不进 per_question，也不拉低均分。
    valid_questions = []
    invalid_questions = []
    for item in scored_questions:
        if any(float(item.get(name, 0) or 0) > 0 for name in dims):
            valid_questions.append(item)
        else:
            invalid_questions.append(item)
    for item in invalid_questions:
        skipped_questions.append({
            "question": item["question"],
            "answer": item.get("answer", ""),
            "reason": "invalid",
            "reason_text": SKIP_REASONS.get("invalid", "未构成有效作答"),
        })
    scored_questions = valid_questions
    if not scored_questions:
        raise WorkflowInputError(
            "评分模型没有给出任何有效分数——逐题结果全是 0 分，无法生成报告")

    # 单元覆盖与检验点由代码统计，不靠模型自评。
    unit_report = unit_coverage(units, scored_questions) if units else None
    focus_checks = check_focus(focus, scored_questions) if focus else []
    report_base = {
        "per_question": scored_questions,
        "skipped_questions": skipped_questions,
        "target_rounds": target_rounds,
        "scoring_version": SCORING_VERSION,
    }
    if unit_report is not None:
        report_base["unit_coverage"] = unit_report
        report_base["units"] = [{"id": unit["id"], "section": unit.get("section"),
                                 "text": unit.get("text")} for unit in units]
    if focus_checks:
        report_base["focus_checks"] = focus_checks

    # 证据不足时不给分，只保留逐题反馈。
    if len(scored_questions) < MIN_SCORED_ROUNDS:
        covered = unit_report["covered"] if unit_report else None
        total_units = unit_report["total"] if unit_report else 0
        lines = [f"本次只完成了 {len(scored_questions)} 题（计划约 {target_rounds} 轮），"
                 f"有效回答少于 {MIN_SCORED_ROUNDS} 题，暂不给出维度评分——"
                 "用一两次回答打四个维度分只会制造噪声。"]
        if total_units:
            lines.append(f"讲稿共切成 {total_units} 段，本场覆盖 {covered} 段。")
        lines.append("下面保留了已答题目的逐题反馈；至少答满 3 轮后再生成报告，"
                     "那时的分数才有参考价值。")
        recommendations = ["按同一份讲稿至少再答 3 轮，再生成报告。"]
        if total_units and covered is not None and covered < total_units:
            recommendations.append("讲稿段数多于练习轮数时不用逐段准备，"
                                   "优先把「方法」「结果」两段讲透。")
        return {**report_base,
                "overall": None, "dimension_scores": {}, "strengths": [],
                "weaknesses": [], "recommendations": recommendations,
                "summary": "\n".join(lines), "incomplete": True}

    dimension_means = _score_means(scored_questions, dims)
    overall = weighted_overall(dimension_means, weights)
    if overall is None:
        raise WorkflowInputError("逐题评分缺少维度分，无法计算总分")

    ctx.phase("汇总")
    skipped_note = ""
    if skipped_questions:
        reasons = "、".join(sorted({item["reason_text"] for item in skipped_questions}))
        skipped_note = (f"\n\n另有 {len(skipped_questions)} 轮没有有效作答（{reasons}），"
                        "已从均分中剔除；可以在报告里提醒候选人，但不要按 0 分计入。")
    unit_note = ""
    if unit_report and unit_report["uncovered"]:
        uncovered = unit_report["uncovered"]
        head_ids = "、".join(row["id"] for row in uncovered[:5])
        more = f" 等 {len(uncovered)} 段" if len(uncovered) > 5 else ""
        if unit_report["total"] > target_rounds:
            unit_note = (f"\n\n本次有 {len(uncovered)} 个陈述单元没有被追问到（{head_ids}{more}）。"
                         "讲稿段数多于本轮计划，覆盖不全属正常：用一句话说明覆盖面，"
                         "不要把未覆盖的编号逐条列出来。")
        else:
            unit_note = (f"\n\n本次有 {len(uncovered)} 个陈述单元没有被追问到（{head_ids}{more}）。"
                         "用一句话提醒下次补充，不要逐个列编号。")
    unchecked = [item for item in focus_checks if not item.get("checked")]
    focus_note = ""
    if unchecked:
        focus_note = (f"\n\n上一场有 {len(unchecked)} 个待检验点这一场没有被追问到："
                      + "；".join(str(item.get("text", ""))[:40] for item in unchecked[:3])
                      + "。在 summary 里如实提醒，不要假装已经检验过。")

    score_line = (
        f"本场共 {len(scored_questions)} 题计分"
        + (f"、{len(skipped_questions)} 题未计分" if skipped_questions else "")
        + "："
        + "、".join(f"{name} {dimension_means.get(name, 0):.2f}" for name in dims)
        + f"；加权总分 {overall:.2f}（0–10 分制）。"
    )
    report_kind = ("答辩复盘报告" if scene in ("defense", "presentation")
                   else "模拟面试报告")
    subject = (report_kind if scene in ("defense", "presentation")
               else f"{role}的{report_kind}")
    report = ctx.agent(
        f"根据下面的逐题评分，汇总一份{subject}：给出优势、短板和改进建议"
        "（建议要可执行、按优先级排序）。"
        "分数已经由代码算好，见下方【代码计算结果】；不要自己重算或改动分数，"
        "summary 只写定性总结，不要重复具体分数和题数——系统会自动把统计行放在正文前。"
        "优势、短板、建议各最多 4 条，每条一句话；不要用 P0/P1/P2 这类工程编号。"
        + skipped_note + unit_note + focus_note
        + f"\n\n【代码计算结果（必须原样使用）】\n{score_line}\n"
        + json.dumps(scored_questions, ensure_ascii=False),
        schema=report_schema(dims), label="summary")
    report["dimension_scores"] = dimension_means
    report["overall"] = overall
    summary = str(report.get("summary", "")).strip()
    report["summary"] = f"{score_line}\n\n{summary}" if summary else score_line
    return {**report, **report_base}
