"""面试评分：证据校验、问答切分、逐题评分与确定性汇总。"""

import json
import os
import pathlib
import re

from interview_spec import (DEFAULT_ROUNDS, DIMENSION_NAMES, SCORING_VERSION,
                            SKIP_REASONS, classify_answer, weighted_overall)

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


def _score_means(items: list[dict]) -> dict[str, float]:
    """从逐题评分算各维度均分；汇总模型只负责文字，不再负责分数。"""
    means: dict[str, float] = {}
    for name in DIMENSION_NAMES:
        values = [float(item[name]) for item in items
                  if isinstance(item.get(name), (int, float))
                  and not isinstance(item.get(name), bool)]
        if values:
            means[name] = round(sum(values) / len(values), 2)
    return means


def _interview_report(ctx, args: dict) -> dict:
    """面试评分：解析完整问答记录 → 逐题并行评分（分批发，遵守并发上限）→ 汇总报告。"""
    role = str(args.get("role", "技术岗")).strip() or "技术岗"

    # Web 端手里本来就有结构化的 messages，直接传 qa 过来，不必再让模型解析一遍。
    # 实测 Kimi 在低推理强度下会把不同题目的回答张冠李戴（四道题全填同一段回答），
    # 后面的评分再准也救不回来——结构化输入从源头消掉这个失败模式。
    qa: list[dict] = []
    raw_qa = args.get("qa")
    if isinstance(raw_qa, list):
        for item in raw_qa:
            if not isinstance(item, dict):
                continue
            question = str(item.get("question", "")).strip()
            answer = str(item.get("answer", "")).strip()
            if question and answer:
                qa.append({"question": question, "answer": answer})
        if raw_qa and not qa:
            raise WorkflowInputError("args.qa 里没有有效的问答对")

    if qa:
        ctx.phase("解析")
    else:
        transcript = str(args.get("transcript", "")).strip()
        if not transcript:
            source = str(args.get("transcript_file", "")).strip()
            if not source:
                # 什么都没提供（对话被压缩过是常见情况）→ 自动挑存档重建，
                # 不让模型自己去啃几十 KB 的大文件（那会触发压缩死循环）。
                # 链式压缩时最新的存档可能只剩摘要，所以在最近 6 份里优先挑"消息足够多"的那份
                archives = sorted(ARCHIVE_DIR.glob("*.txt"))[-6:]
                best = None
                for path in reversed(archives):          # 从新到旧
                    try:
                        if len(json.loads(path.read_text(encoding="utf-8"))) >= 20:
                            best = path
                            break
                    except Exception:
                        continue
                if best is None and archives:
                    best = archives[-1]                  # 都不够多就用最新的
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
        # 分段解析：整段记录一次解析会超输出上限（实测 parse 输出被截断→"没有找到 JSON 对象"）。
        # 默认解析全部；只有显式 include_all=False 才退回旧行为（只保留最后 8 段）。
        chunks = _split_transcript(transcript)
        if args.get("include_all") is False:
            chunks = chunks[-REPORT_MAX_PARALLEL:]
        parsed_chunks = []
        for start in range(0, len(chunks), REPORT_MAX_PARALLEL):
            parsed_chunks.extend(ctx.parallel([
                (lambda chunk=chunk, index=index: ctx.agent(
                    f"把下面这段面试问答记录整理成结构化问答对（第 {index + 1}/{len(chunks)} 段；"
                    "面试官的追问和候选人的回答都要保留，一轮追问算一题。"
                    f"若候选人回答带「{VOICE_MARK}」标注，请在 answer 里**原样保留**这个标注，"
                    "它会影响后面的评分口径）：\n\n" + chunk,
                    schema=INTERVIEW_QA_SCHEMA, label=f"parse:{index}"))
                for index, chunk in enumerate(chunks[start:start + REPORT_MAX_PARALLEL], start)
            ]))
        qa = [item for parsed in parsed_chunks for item in parsed.get("qa", [])]
        if not qa:
            # 解析不出内容时必须报错，绝不能拿空列表让汇总模型编一份假报告
            raise WorkflowInputError(
                "没能从记录里解析出任何问答对——记录可能为空或不是面试对话；"
                "如果对话被压缩过，改用 transcript_file 指向 .transcripts/ 里最新的存档重试")

    # 误触、重复题目、问候、主动跳过和反问环节不计分。15 轮里出现 1-2 次
    # 这种输入，原来的做法是给 0 分并直接拉低均分，候选人的真实水平被淹没。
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

    def score_answer(_value, item, index):
        prompt = (
            f"你是{role}方向的资深面试官，给下面这道题的候选人回答打分"
            f"（每个维度 0-10 的整数）：\n\n问题：{item['question']}\n\n"
            f"候选人回答：{item['answer']}\n\n"
            # 没有锚点时，同一份回答重复打分会在 7.4–8.1 之间漂（实测 std 0.31）；
            # 加上分档描述后 std 降到 0.15，且优秀/空洞的区分度没变（8.0 vs 2.4）。
            "评分标尺（每个维度分别判断：先定档，再在档内给分，不要凭印象）：\n"
            "技术正确性：\n"
            "- 9-10：事实、概念、方案没有硬伤，术语准确，能说明边界；**不要求给出量化数字**。\n"
            "- 7-8：整体正确，但有个别模糊或小错误。\n"
            "深度与原理：\n"
            "- 9-10：讲清机制、因果关系、取舍，能解释为什么；有推导或量化更好。\n"
            "- 7-8：原理基本清楚，但停留在复述或缺少关键推导。\n"
            "工程与场景思考：\n"
            "- 9-10：给出规模、成本、失败与回滚等具体工程细节，最好有基线或数字。\n"
            "- 7-8：有工程意识，但细节或边界有缺口。\n"
            "表达与结构：\n"
            "- 9-10：结论先行、层次清楚、简洁，追问接得住；**回答长不加分**。\n"
            "- 7-8：结构基本清楚，但有冗余或重点不突出。\n"
            "通用低档（四个维度都适用）：\n"
            "- 5-6：方向对，但停留在表面或复述定义，缺少个人实践与证据。\n"
            "- 3-4：有明显错误或空洞表述，几乎没有可验证的信息。\n"
            "- 0-2：核心概念错误，或基本没有回答。\n"
            "同一份回答重复评分时应落在同一档、分数基本一致；"
            "不确定时按证据不足下调，不要按印象上调；"
            "不要因为回答很长、覆盖点多就整体上调。\n\n"
            f"注意：带「{VOICE_MARK}」标注的回答是语音识别转出来的文字，"
            "其中的技术名词拼写、同音字多半是识别错误而不是候选人说错——"
            "**这类拼写问题不要计入「技术正确性」**；但概念、原理、方案上的错误照常扣分。"
            "evidence 字段必须是候选人回答里的**逐字原文**：只摘录，不改写、"
            "不概括、不加「候选人说」之类的前缀；不要跨轮拼接；引用面试官的问题不算。"
            "suggestion 给具体改进建议。"
        )
        correction = ""
        scored = None
        for attempt in range(EVIDENCE_MAX_RETRIES + 1):
            # 首次沿用 score:N（日志和测试都按这个找），重试才加后缀。
            # journal 的缓存键包含 prompt，所以同标签不同 prompt 不会串。
            label = f"score:{index}" if attempt == 0 else f"score:{index}:retry{attempt}"
            scored = ctx.agent(
                prompt + correction, schema=INTERVIEW_SCORE_SCHEMA,
                label=label, phase="逐题评分")
            passed, quote, reason = validate_evidence(
                scored.get("evidence", ""), item["answer"])
            if passed:
                scored["evidence"] = quote       # 只留纯原话，去掉框架词
                scored["evidence_verified"] = True
                break
            correction = (
                f"\n\n上一次输出的 evidence 是：「{scored.get('evidence', '')}」，"
                f"它{reason}。请重新输出：evidence 只能摘录候选人回答里的连续原文，"
                "不要改写、不要概括、不要加前缀。")
        else:
            # 重试耗尽：保留分数，但明确标记证据没通过核验
            scored["evidence_verified"] = False
        return {"question": item["question"], **scored}

    scored_questions: list = []
    total_questions = len(qa)

    def emit_scored(local_index, value, offset=0):
        # 每评完一题就推一次：报告要跑两三分钟，让用户先看到前面几题。
        # 这是展示事件，失败不影响评分（_gather 已经吞掉回调异常）。
        ctx.task.event("report.question", index=offset + local_index,
                       total=total_questions, item=value)

    for start in range(0, len(qa), REPORT_MAX_PARALLEL):  # 分批发，避免超过并发上限
        batch = qa[start:start + REPORT_MAX_PARALLEL]
        scored_questions.extend(ctx.pipeline(
            batch, score_answer,
            on_done=lambda i, v, offset=start: emit_scored(i, v, offset)))

    # 全 0 分的逐题结果视为无效作答：既不进 per_question，也不拉低均分。
    valid_questions = []
    invalid_questions = []
    for item in scored_questions:
        if any(float(item.get(name, 0) or 0) > 0 for name in DIMENSION_NAMES):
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

    # 分数由代码算，不用模型返回的那个：不同 prompt / 模型会在 0-10、0-100、
    # 0-5 之间乱跳（评测实测出现过 1.875 / 27.5 / 67.5），而且汇总模型自己也会
    # 算错均分。汇总模型只负责优势/短板/建议，数字统一由这里写进报告。
    dimension_scores = _score_means(scored_questions)
    overall = weighted_overall(dimension_scores)
    if overall is None:
        raise WorkflowInputError("逐题评分缺少维度分，无法计算总分")

    ctx.phase("汇总")
    skipped_note = ""
    if skipped_questions:
        reasons = "、".join(sorted({item["reason_text"] for item in skipped_questions}))
        skipped_note = (f"\n\n另有 {len(skipped_questions)} 轮没有有效作答（{reasons}），"
                        "已从均分中剔除；可以在报告里提醒候选人，但不要按 0 分计入。")
    score_line = (
        f"本场共 {len(scored_questions)} 题计分"
        + (f"、{len(skipped_questions)} 题未计分" if skipped_questions else "")
        + "："
        + "、".join(f"{name} {dimension_scores.get(name, 0):.2f}"
                    for name in DIMENSION_NAMES)
        + f"；加权总分 {overall:.2f}（0–10 分制）。"
    )
    report = ctx.agent(
        f"根据下面的逐题评分，汇总一份{role}模拟面试报告：给出优势、短板和改进建议"
        "（建议要可执行、按优先级排序）。"
        "分数已经由代码算好，见下方【代码计算结果】；不要自己重算或改动分数，"
        "summary 只写定性总结，不要重复具体分数和题数——系统会自动把统计行放在正文前。"
        + skipped_note
        + f"\n\n【代码计算结果（必须原样使用）】\n{score_line}\n"
        + json.dumps(scored_questions, ensure_ascii=False),
        schema=INTERVIEW_REPORT_SCHEMA, label="summary")
    # 结构化字段以代码计算为准；summary 前补一行确定性统计，避免正文和数字漂移。
    report["dimension_scores"] = dimension_scores
    report["overall"] = overall
    summary = str(report.get("summary", "")).strip()
    report["summary"] = f"{score_line}\n\n{summary}" if summary else score_line
    return {**report, "per_question": scored_questions,
            "skipped_questions": skipped_questions,
            "target_rounds": target_rounds,
            "scoring_version": SCORING_VERSION}
