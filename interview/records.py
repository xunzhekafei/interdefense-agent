"""面试记录存档：按候选人分目录保存报告，并列出历史场次。"""

import datetime
import json
import pathlib
import re

from anthropic import beta_tool


ROOT = pathlib.Path(__file__).resolve().parent.parent
INTERVIEWS_DIR = ROOT / ".interviews"


def _interview_user_dir(user: str) -> pathlib.Path:
    slug = _user_slug(user) if user.strip() else "default"
    root = INTERVIEWS_DIR.resolve()
    path = (root / slug).resolve()
    if not path.is_relative_to(root):
        raise ValueError(f"非法的候选人名字：{user}")
    return path


def _user_slug(name: str) -> str:
    """候选人目录名只保留字母、数字、下划线、中文和连字符。"""
    slug = re.sub(r"[^\w一-鿿]+", "-", name.lower()).strip("-_")
    return slug or "default"


@beta_tool
def save_interview_record(user: str, role: str, report: str) -> str:
    """保存一场面试的记录（评分报告）到 .interviews/<候选人>/，用于回顾和进步追踪。
    面试结束时调用；report 直接放 interview-report workflow 返回的 JSON 文本。

    Args:
        user: 候选人名字（多人共用时用来分档）。
        role: 面试岗位方向，如 "AI/ML Engineer"、"前端工程师"。
        report: 面试报告文本（JSON 会被解析后存档，其他文本原样存）。
    """
    try:
        directory = _interview_user_dir(user)
    except ValueError as error:
        return f"错误：{error}"
    directory.mkdir(parents=True, exist_ok=True)
    overall = None
    try:
        parsed = json.loads(report)
        stored = parsed if isinstance(parsed, dict) else {"text": report}
        if isinstance(parsed, dict):
            overall = parsed.get("overall")
    except Exception:
        stored = {"text": report}
    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    path = directory / f"{stamp}.json"
    path.write_text(json.dumps(
        {"user": user, "role": role,
         "saved_at": datetime.datetime.now().isoformat(timespec="seconds"),
         "overall": overall, "report": stored},
        ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"  [interview] 已存档 {path.relative_to(ROOT)}")
    return f"已保存面试记录：{path.name}（候选人 {user}，岗位 {role}）"


@beta_tool
def list_interviews(user: str = "") -> str:
    """列出面试记录（按时间倒序）。用于回顾历史场次、对比进步。

    Args:
        user: 只看某个候选人的记录；留空则列出所有候选人。
    """
    if not INTERVIEWS_DIR.is_dir():
        return "（还没有面试记录）"
    if user.strip():
        try:
            directory = _interview_user_dir(user)
        except ValueError as error:
            return f"错误：{error}"
        directories = [directory] if directory.is_dir() else []
    else:
        directories = [p for p in sorted(INTERVIEWS_DIR.iterdir()) if p.is_dir()]
    lines = []
    for directory in directories:
        for path in sorted(directory.glob("*.json"), reverse=True):
            try:
                payload = json.loads(path.read_text(encoding="utf-8"))
                overall = payload.get("overall")
                score = f" | 总分 {overall}" if overall is not None else ""
                lines.append(f"{payload.get('saved_at', path.stem)} | {directory.name} | "
                             f"{payload.get('role', '?')}{score}")
            except Exception:
                lines.append(f"{path.stem} | {directory.name} | （读取失败）")
    return "\n".join(lines) if lines else "（还没有面试记录）"
