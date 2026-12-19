# -*- coding: utf-8 -*-
"""中国大学 MOOC（icourse163）课程文档 → 按小节合并的学习笔记。

固定流程：
    课程 URL + 登录 Cookie → 课程结构（章 → 小节 → 内容项）
    → 自动识别文档类内容（PDF / 富文本；跳视频、讨论、附件等）
    → 下载并提取文字 → 清洗水印 → 按小节合并 → 文本模型整理 Markdown。

不同课程内容类型可能不同：不按「PPT/案例」文件名硬编码，而是对非视频/非讨论的
内容项调用课程内容接口，根据返回里是否含 PDF/HTML 资源判断是不是文档。
"""
import argparse
import html as html_lib
import json
import re
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

BASE_URL = "https://www.icourse163.org"
RPC_URL = BASE_URL + "/web/j/courseBean.getLastLearnedMocTermDto.rpc"
DWR_URL = BASE_URL + "/dwr/call/plaincall/CourseBean.getLessonUnitLearnVo.dwr"
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0 Safari/537.36"
)
MARKDOWN_SCHEMA = {
    "type": "object",
    "properties": {"markdown": {"type": "string"}},
    "required": ["markdown"],
}


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S")


def _wait_control(pause_event=None, cancel_event=None) -> None:
    if cancel_event is not None and cancel_event.is_set():
        raise InterruptedError("任务已取消")
    while pause_event is not None and pause_event.is_set():
        if cancel_event is not None and cancel_event.is_set():
            raise InterruptedError("任务已取消")
        time.sleep(0.1)
    if cancel_event is not None and cancel_event.is_set():
        raise InterruptedError("任务已取消")


def extract_term_id(course_url: str) -> str:
    """从课程链接里取 tid（学期 id）；纯数字也接受。"""
    raw = str(course_url or "").strip()
    if raw.isdigit():
        return raw
    match = re.search(r"[?&]tid=(\d+)", raw)
    if match:
        return match.group(1)
    raise ValueError("课程链接里缺少 tid 参数，请复制进入课程后的完整链接（包含 ?tid=...）")


def load_cookie_file(path) -> dict[str, str]:
    cookies: dict[str, str] = {}
    p = Path(str(path or ""))
    if not p.is_file():
        raise RuntimeError("尚未登录中国大学MOOC，请先扫码登录或上传 cookies.txt")
    try:
        lines = p.read_text(encoding="utf-8", errors="ignore").splitlines()
    except OSError as error:
        raise RuntimeError(f"读取 Cookie 文件失败：{error}") from error
    for line in lines:
        if line.startswith("#HttpOnly_"):
            line = line[len("#HttpOnly_"):]
        elif not line.strip() or line.startswith("#"):
            continue
        parts = line.split("\t")
        if len(parts) >= 7 and parts[5].strip():
            cookies[parts[5].strip()] = parts[6]
    if not cookies.get("NTESSTUDYSI"):
        raise RuntimeError("登录 Cookie 缺少 NTESSTUDYSI，请重新扫码登录中国大学MOOC")
    return cookies


def _request(url: str, *, data: bytes | None = None, cookies: dict[str, str] | None = None,
             headers: dict[str, str] | None = None, timeout: int = 45) -> bytes:
    req_headers = {"User-Agent": USER_AGENT, "Referer": BASE_URL + "/"}
    if cookies:
        req_headers["Cookie"] = "; ".join(f"{key}={value}" for key, value in cookies.items())
    if data is not None:
        req_headers["Content-Type"] = "application/x-www-form-urlencoded; charset=UTF-8"
    if headers:
        req_headers.update(headers)
    request = urllib.request.Request(url, data=data, headers=req_headers)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.read()
    except urllib.error.HTTPError as error:
        raise RuntimeError(f"请求课程平台失败（HTTP {error.code}），登录可能已过期，请重新扫码登录") from error
    except Exception as error:
        text = str(error)
        if "timed out" in text.lower() or "timeout" in text.lower():
            raise RuntimeError("请求课程平台超时，请检查网络后重试") from error
        if "resolve" in text.lower() or "getaddrinfo" in text.lower():
            raise RuntimeError("网络连接失败：无法解析课程平台域名，请检查网络后重试") from error
        raise RuntimeError(f"请求课程平台失败：{text[:160]}") from error


def fetch_course_term(term_id: str, cookies: dict[str, str]) -> dict:
    csrf = cookies.get("NTESSTUDYSI", "")
    if not csrf:
        raise RuntimeError("登录 Cookie 缺少 NTESSTUDYSI，请重新扫码登录中国大学MOOC")
    url = f"{RPC_URL}?csrfKey={urllib.parse.quote(csrf)}"
    body = urllib.parse.urlencode({"termId": term_id}).encode("utf-8")
    raw = _request(url, data=body, cookies=cookies,
                   headers={"edu-script-token": csrf,
                            "Referer": "https://www.icourse163.org/learn/"})
    try:
        payload = json.loads(raw.decode("utf-8", errors="ignore"))
    except ValueError as error:
        raise RuntimeError("课程结构返回格式异常，登录状态可能已失效，请重新扫码登录") from error
    if payload.get("code") != 0:
        raise RuntimeError(str(payload.get("message") or "获取课程结构失败"))
    term = (payload.get("result") or {}).get("mocTermDto")
    if not isinstance(term, dict):
        raise RuntimeError("没有拿到课程结构，可能没有选这门课或登录已失效")
    return term


def _parse_dwr_fields(text: str) -> dict[str, str]:
    fields: dict[str, str] = {}
    for key in ("textOrigUrl", "textUrl", "htmlContent", "htmlUrl",
                "videoUrl", "videoHDUrl", "sdMp4Url", "shdMp4Url"):
        match = re.search(rf'\b{key}\s*:\s*("(?:\\.|[^"\\])*"|null)', text)
        if not match:
            continue
        raw = match.group(1)
        if raw == "null":
            fields[key] = ""
            continue
        try:
            fields[key] = str(json.loads(raw))
        except ValueError:
            fields[key] = ""
    return fields


def _dwr_learn_vo(content_id, content_type, position, unit_id,
                  cookies: dict[str, str]) -> str:
    sid = cookies.get("NTESSTUDYSI", "")
    body = (
        "callCount=1\n"
        "scriptSessionId=${scriptSessionId}190\n"
        f"httpSessionId={sid}\n"
        "c0-scriptName=CourseBean\n"
        "c0-methodName=getLessonUnitLearnVo\n"
        "c0-id=0\n"
        f"c0-param0=number:{content_id}\n"
        f"c0-param1=number:{content_type}\n"
        f"c0-param2=number:{position}\n"
        f"c0-param3=number:{unit_id}\n"
        f"batchId={int(time.time() * 1000)}\n"
    ).encode("utf-8")
    raw = _request(DWR_URL, data=body, cookies=cookies,
                   headers={"Content-Type": "text/plain"})
    return raw.decode("utf-8", errors="ignore")


def resolve_unit_kind(unit: dict, cookies: dict[str, str]) -> dict:
    """判断内容项类型；对未知 contentType 也用内容接口探测是否含 PDF/HTML 文档。"""
    content_type = unit.get("contentType")
    if content_type == 1:
        return {"kind": "video"}
    if content_type == 6:
        return {"kind": "discussion"}
    content_id = unit.get("contentId")
    unit_id = unit.get("id")
    if not content_id or not unit_id:
        return {"kind": "other"}
    try:
        text = _dwr_learn_vo(content_id, content_type, 0, unit_id, cookies)
    except RuntimeError:
        raise
    fields = _parse_dwr_fields(text)
    pdf_url = fields.get("textOrigUrl") or fields.get("textUrl") or ""
    if pdf_url:
        return {"kind": "document", "format": "pdf", "url": pdf_url}
    html_content = fields.get("htmlContent") or ""
    html_url = fields.get("htmlUrl") or ""
    if html_content.strip() or html_url:
        return {"kind": "document", "format": "html",
                "url": html_url, "html": html_content}
    if any(fields.get(key) for key in ("videoUrl", "videoHDUrl", "sdMp4Url", "shdMp4Url")):
        return {"kind": "video"}
    return {"kind": "other"}


def discover_course(course_url: str, cookies: dict[str, str], progress=None,
                    pause_event=None, cancel_event=None) -> dict:
    """解析课程结构并识别每个小节里的文档（不下载）。"""
    term_id = extract_term_id(course_url)
    _wait_control(pause_event, cancel_event)
    if progress:
        progress("解析课程", "正在获取课程目录…")
    term = fetch_course_term(term_id, cookies)
    course_title = str(term.get("courseName") or "中国大学MOOC课程").strip()
    chapters = term.get("chapters") or []
    flat_lessons: list[tuple[dict, dict]] = []
    for chapter in chapters:
        for lesson in chapter.get("lessons") or []:
            flat_lessons.append((chapter, lesson))
    total_lessons = len(flat_lessons)
    skipped: Counter = Counter()
    lessons: list[dict] = []
    for position, (chapter, lesson) in enumerate(flat_lessons, 1):
        _wait_control(pause_event, cancel_event)
        if progress:
            progress("解析课程", f"正在检查第 {position}/{total_lessons} 个小节…")
        lesson_docs = []
        for unit in lesson.get("units") or []:
            if unit.get("visible") == 0:
                skipped["hidden"] += 1
                continue
            resolved = resolve_unit_kind(unit, cookies)
            kind = resolved.get("kind")
            if kind == "document":
                lesson_docs.append({
                    "name": str(unit.get("name") or f"文档{len(lesson_docs) + 1}").strip(),
                    "format": resolved.get("format") or "pdf",
                    "url": resolved.get("url") or "",
                    "html": resolved.get("html") or "",
                    "unit_id": unit.get("id"),
                })
            else:
                skipped[str(kind or "other")] += 1
        if lesson_docs:
            lessons.append({
                "index": len(lessons) + 1,
                "chapter": str(chapter.get("name") or "").strip(),
                "chapter_id": chapter.get("id"),
                "lesson": str(lesson.get("name") or "").strip() or f"小节 {position}",
                "lesson_id": lesson.get("id"),
                "documents": lesson_docs,
            })
    skipped_counts = {
        "video": skipped.get("video", 0),
        "discussion": skipped.get("discussion", 0),
        "other": skipped.get("other", 0) + skipped.get("hidden", 0),
    }
    return {
        "course": course_title,
        "term_id": term_id,
        "source": str(course_url),
        "chapters": len(chapters),
        "lessons_total": total_lessons,
        "lessons": lessons,
        "documents_total": sum(len(item["documents"]) for item in lessons),
        "skipped": skipped_counts,
    }


def _strip_tags(raw: str) -> str:
    text = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", str(raw or ""))
    text = re.sub(r"(?i)<br\s*/?>|</p>|</div>|</li>", "\n", text)
    text = re.sub(r"<[^>]+>", " ", text)
    return html_lib.unescape(text)


def _is_watermark_line(line: str) -> bool:
    compact = re.sub(r"\s+", "", line)
    if not compact:
        return False
    if re.fullmatch(r"(中国大学MOOC|中国大学MO+|中国大学|MOOC)+", compact):
        return True
    if re.fullmatch(r"\d{1,3}", compact):
        return True
    return False


def clean_document_text(raw: str) -> str:
    """去掉 PDF/HTML 中的水印重复行、页码和多余空行。"""
    text = str(raw or "").replace("\r\n", "\n").replace("\r", "\n")
    lines: list[str] = []
    for line in text.split("\n"):
        stripped = line.strip()
        if _is_watermark_line(stripped):
            continue
        lines.append(line.rstrip())
    cleaned = "\n".join(lines)
    cleaned = re.sub(r"[ \t　]+", " ", cleaned)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    return cleaned.strip()


def _extract_pdf_text(raw: bytes) -> str:
    from pypdf import PdfReader

    import io
    reader = PdfReader(io.BytesIO(raw))
    pages = []
    for page in reader.pages:
        try:
            text = page.extract_text() or ""
        except Exception:
            text = ""
        if text.strip():
            pages.append(text.strip())
    return "\n\n".join(pages)


def fetch_document_text(doc: dict, cookies: dict[str, str]) -> str:
    fmt = str(doc.get("format") or "pdf").lower()
    if fmt == "html":
        raw_html = str(doc.get("html") or "")
        if not raw_html.strip() and doc.get("url"):
            raw_html = _request(str(doc["url"]), cookies=cookies).decode("utf-8", errors="ignore")
        return clean_document_text(_strip_tags(raw_html))
    url = str(doc.get("url") or "")
    if not url:
        raise RuntimeError("文档没有可下载地址")
    raw = _request(url, cookies=cookies, timeout=90)
    if not raw.startswith(b"%PDF") and b"%PDF" not in raw[:1024]:
        raise RuntimeError("下载到的文档不是有效的 PDF")
    return clean_document_text(_extract_pdf_text(raw))


def _chunk_text(text: str, max_chars: int = 5500) -> list[str]:
    paragraphs = [item.strip() for item in re.split(r"\n\s*\n", str(text or "")) if item.strip()]
    chunks: list[str] = []
    current = ""
    for paragraph in paragraphs:
        if len(paragraph) > max_chars:
            if current:
                chunks.append(current)
                current = ""
            for start in range(0, len(paragraph), max_chars):
                piece = paragraph[start:start + max_chars].strip()
                if piece:
                    chunks.append(piece)
            continue
        if current and len(current) + len(paragraph) + 2 > max_chars:
            chunks.append(current)
            current = paragraph
        else:
            current = f"{current}\n\n{paragraph}" if current else paragraph
    if current:
        chunks.append(current)
    return chunks


def summarize_lesson_documents(course_title: str, lesson_title: str,
                               documents: list[tuple[str, str]], progress=None,
                               cancel_event=None, pause_event=None) -> str:
    """把同一小节的多份文档（PPT/案例等）合并后整理成一份 Markdown 笔记。"""
    import agent

    combined_parts = []
    for name, text in documents:
        if text and text.strip():
            combined_parts.append(f"【文档：{name}】\n{text.strip()}")
    combined = "\n\n".join(combined_parts).strip()
    if not combined:
        raise RuntimeError("文档没有提取到可用文字（可能是扫描版图片 PDF）")
    chunks = _chunk_text(combined, 5500)
    sections: list[str] = []
    for index, chunk in enumerate(chunks, 1):
        _wait_control(pause_event, cancel_event)
        if progress:
            progress("整理笔记", f"正在整理「{lesson_title}」第 {index}/{len(chunks)} 段…")
        prompt = (
            f"你是课程学习笔记整理助手。下面是课程《{course_title}》小节「{lesson_title}」的课件/案例文档文字"
            "（已去除平台水印，可能包含多份 PPT/案例资料）。请把它们合并整理成一份结构化 Markdown 学习笔记：\n"
            "- 用 ### / #### 小标题按知识点组织，不要按文档逐份复述；\n"
            "- 提炼定义、核心原理、步骤流程、对比、公式/命令/代码要点、易错点和示例；\n"
            "- 只根据给定内容整理，不要编造资料外的事实；听不清/明显缺失处标注（不确定）或省略；\n"
            "- 不要提「文档/PPT/老师/资料/本课」等指代，直接写知识点内容；不要写空泛套话；\n"
            "- 中文输出；只返回 JSON：{\"markdown\": \"...\"}。\n\n"
            f"文档内容：\n{chunk}"
        )
        markdown = ""
        try:
            result = agent._workflow_agent_call(
                prompt, MARKDOWN_SCHEMA, f"course-notes:{lesson_title}:{index}",
                {"agents": 0, "tokens": 0})
            markdown = str((result or {}).get("markdown") or "").strip()
        except Exception as error:
            print(f"[警告] 小节「{lesson_title}」第 {index} 段整理失败：{error}", flush=True)
        if not markdown:
            markdown = "### 文档原文摘录\n\n" + chunk[:3000]
        sections.append(markdown)
    return "\n\n".join(sections).strip()


def _safe_filename(name: str, fallback: str = "小节") -> str:
    cleaned = re.sub(r'[\\/:*?"<>|\r\n]+', "_", str(name or "").strip())
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" ._")
    return (cleaned or fallback)[:80]


def process_course(course_url: str, cookies_file, output_dir, *,
                   workdir: Path | None = None, progress=None,
                   cancel_event=None, pause_event=None, on_plan=None,
                   on_lesson=None, max_lessons: int = 0,
                   lesson_indices: list[int] | None = None,
                   chunk_chars: int = 5500) -> dict:
    """完整流程：解析目录 → 逐小节下载文档 → 提取文字 → 合并整理笔记。"""
    def report(stage: str, message: str = ""):
        _wait_control(pause_event, cancel_event)
        print(f"[{stage}] {message}".strip(), flush=True)
        if progress:
            progress(stage, message)

    cookies = load_cookie_file(cookies_file)
    plan = discover_course(course_url, cookies, progress=report,
                          pause_event=pause_event, cancel_event=cancel_event)
    selected_lessons = plan["lessons"]
    if lesson_indices is not None:
        wanted = {int(index) for index in lesson_indices if int(index) > 0}
        selected_lessons = [item for item in selected_lessons
                            if int(item.get("index") or 0) in wanted]
    public_lessons = [{
        "index": item["index"],
        "chapter": item["chapter"],
        "lesson": item["lesson"],
        "documents": [doc["name"] for doc in item["documents"]],
        "document_count": len(item["documents"]),
    } for item in selected_lessons]
    if on_plan is not None:
        try:
            on_plan({
                "course": plan["course"],
                "term_id": plan["term_id"],
                "chapters": plan["chapters"],
                "lessons_total": plan["lessons_total"],
                "lessons_with_documents": len(selected_lessons),
                "documents_total": sum(len(item["documents"]) for item in selected_lessons),
                "skipped": plan["skipped"],
                "lessons": public_lessons,
            })
        except Exception as error:
            print(f"[警告] 课程计划回调失败：{error}", flush=True)
    lessons = selected_lessons
    if max_lessons > 0:
        lessons = lessons[:max_lessons]
    if not lessons:
        raise RuntimeError("这门课程没有找到可解析的文档（可能只有视频/讨论/测验，或需要重新登录）")
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    owned_tmp = None
    if workdir is None:
        owned_tmp = tempfile.TemporaryDirectory(prefix="course-notes-")
        workdir = Path(owned_tmp.name)
    workdir = Path(workdir)
    workdir.mkdir(parents=True, exist_ok=True)
    total = len(lessons)
    results: list[dict] = []
    done = failed = 0
    try:
        for order, lesson in enumerate(lessons, 1):
            _wait_control(pause_event, cancel_event)
            lesson_index = lesson["index"]
            title = lesson["lesson"]
            report("下载文档", f"第 {order}/{total} 节 · {title}（{len(lesson['documents'])} 份文档）")
            doc_texts: list[tuple[str, str]] = []
            doc_errors: list[str] = []
            for doc_index, doc in enumerate(lesson["documents"], 1):
                _wait_control(pause_event, cancel_event)
                report("提取文字", f"第 {order}/{total} 节 · {doc['name']}")
                try:
                    text = fetch_document_text(doc, cookies)
                    if not text.strip():
                        raise RuntimeError("文档没有可提取文字（可能是扫描版）")
                    doc_texts.append((doc["name"], text))
                except InterruptedError:
                    raise
                except Exception as error:
                    doc_errors.append(f"{doc['name']}：{str(error)[:120]}")
            if not doc_texts:
                message = "；".join(doc_errors)[:300] or "文档没有提取到可用文字"
                item = {
                    "index": lesson_index, "chapter": lesson["chapter"], "lesson": title,
                    "title": title, "status": "error", "error": message,
                    "notes": "", "output": "", "document_count": len(lesson["documents"]),
                    "documents": [doc["name"] for doc in lesson["documents"]],
                    "doc_errors": doc_errors,
                }
                results.append(item)
                failed += 1
                if on_lesson is not None:
                    on_lesson(dict(item))
                continue
            try:
                body = summarize_lesson_documents(
                    plan["course"], title, doc_texts, progress=report,
                    cancel_event=cancel_event, pause_event=pause_event)
            except InterruptedError:
                raise
            except Exception as error:
                message = str(error)[:300] or "整理笔记失败"
                item = {
                    "index": lesson_index, "chapter": lesson["chapter"], "lesson": title,
                    "title": title, "status": "error", "error": message,
                    "notes": "", "output": "", "document_count": len(lesson["documents"]),
                    "documents": [doc["name"] for doc in lesson["documents"]],
                    "doc_errors": doc_errors,
                }
                results.append(item)
                failed += 1
                if on_lesson is not None:
                    on_lesson(dict(item))
                continue
            header = [
                f"# {title}",
                "",
                f"> 课程：{plan['course']}",
                f"> 章节：{lesson['chapter']}",
                f"> 小节：{title}",
                f"> 文档：{'、'.join(doc['name'] for doc in lesson['documents'])}",
                "",
            ]
            if doc_errors:
                header.extend([f"> 部分文档未解析：{'；'.join(doc_errors)}", ""])
            full_markdown = "\n".join(header) + "\n" + body + "\n"
            filename = f"{lesson_index:02d}_{_safe_filename(title)}.md"
            output_path = output_dir / filename
            output_path.write_text(full_markdown, encoding="utf-8")
            item = {
                "index": lesson_index, "chapter": lesson["chapter"], "lesson": title,
                "title": title, "status": "done", "error": None,
                "notes": full_markdown, "output": str(output_path), "file": filename,
                "document_count": len(lesson["documents"]),
                "documents": [doc["name"] for doc in lesson["documents"]],
                "doc_errors": doc_errors,
            }
            results.append(item)
            done += 1
            if on_lesson is not None:
                try:
                    on_lesson(dict(item))
                except Exception as error:
                    print(f"[警告] 小节结果回调失败：{error}", flush=True)
        if done == 0:
            raise RuntimeError("所有小节都处理失败，请检查登录 Cookie、网络或文档格式")
        return {
            "title": plan["course"],
            "course": plan["course"],
            "term_id": plan["term_id"],
            "lessons": results,
            "total": total,
            "done": done,
            "failed": failed,
            "chapters": plan["chapters"],
            "lessons_total": plan["lessons_total"],
            "documents_total": plan["documents_total"],
            "skipped": plan["skipped"],
        }
    finally:
        if owned_tmp is not None:
            owned_tmp.cleanup()


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="中国大学MOOC课程文档转学习笔记")
    parser.add_argument("url", help="课程链接（包含 ?tid=...）")
    parser.add_argument("--cookies", default=str(ROOT / ".web-data" / "course-cookies" / "icourse163.txt"))
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--max-lessons", type=int, default=0, help="只处理前 N 个有文档的小节（测试用）")
    args = parser.parse_args(argv)
    def progress(stage, message=""):
        print(f"[{stage}] {message}".strip(), flush=True)
    result = process_course(
        args.url, args.cookies, Path(args.output_dir),
        progress=progress, max_lessons=args.max_lessons)
    print(f"完成：{result['done']}/{result['total']} 个小节，失败 {result['failed']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
