"""上下文压缩：工具结果预算、裁剪、micro compact、摘要与补救。"""

import datetime
import json
import pathlib


ROOT = pathlib.Path(__file__).resolve().parent.parent


# ---------- 上下文压缩（参考 learn-claude-code s08） ----------
# 有限的上下文要持续服务长任务。压缩管线按「信息损失从低到高、成本从低到高」的顺序执行，
# 只在必要时才动用最贵的一步：让模型生成摘要。
#   1. tool_result_budget  本轮工具结果总大小超预算 → 大结果落盘，只留路径 + 预览
#   2. snip_compact        消息条数超限 → 历史归档到 .transcripts/，保留首尾 + 归档标记
#   3. micro_compact       字符数仍超限 → 更早的、模型已读过的长结果替换成可恢复的路径引用
#   4. compact_history     仍然超限 → 让模型生成事实摘要，替换整段历史
# 补救：API 返回 prompt_too_long 时 reactive_compact 压缩一次再重试。

ARCHIVE_DIR = ROOT / ".transcripts"
TOOL_RESULTS_DIR = ROOT / ".task_outputs" / "tool-results"

CONTEXT_CHAR_LIMIT = 150000       # 触发压缩的字符数阈值
# 注：教程默认 50K；实测一次 60KB 的文件读取就会让整个会话进入"读什么都变指针"的压缩状态，
# 反而逼出「指针追逐」死循环（演练事故），所以按实际模型上下文放宽到 150K。
TOOL_RESULT_BUDGET = 200000       # 单批工具结果超过该字符数 → 开始转存
LARGE_RESULT_CHAR_LIMIT = 30000   # 单个结果超过该字符数才值得转存
MAX_MESSAGES = 50                 # 消息条数上限（超出即剪）
KEEP_RECENT_RESULTS = 3           # micro_compact 保留的最近「已读」结果数
MIN_SNIP_LEN = 120                # 短于该长度的结果不值得替换
KEEP_RECENT_MESSAGES = 5          # reactive_compact 保留的最近消息条数
MAX_REACTIVE_RETRIES = 1          # 补救最多一次，再失败就抛错


def _now() -> str:
    return datetime.datetime.now().strftime("%Y%m%d-%H%M%S-%f")


def _btype(block) -> str:
    """统一取 content block 的 type（dict 或 SDK 对象都支持）。"""
    if isinstance(block, dict):
        return block.get("type", "")
    return getattr(block, "type", "")


def _has_tool_use(message) -> bool:
    content = message.get("content")
    return isinstance(content, list) and any(_btype(b) == "tool_use" for b in content)


def _is_tool_result(message) -> bool:
    content = message.get("content")
    return isinstance(content, list) and any(_btype(b) == "tool_result" for b in content)


def _dump(messages) -> str:
    """序列化消息（SDK 对象用 default=str 兜底），用于估算大小。"""
    return json.dumps(messages, default=str, ensure_ascii=False)


def _archive_dump(messages) -> str:
    """压缩器存档用的序列化：SDK 块转成 dict——存档必须能被程序重新读回来重建对话
    （之前用 default=str 会存成对象 repr 字符串，只能给人看，没法复用）。"""
    return json.dumps(_serialize_messages(messages), ensure_ascii=False, indent=1)


class ContextCompactor:
    """四步压缩管线（见上方注释）。每一步都是确定性操作，只有第 4 步会调用模型。"""

    def __init__(self, summarize=None) -> None:
        self._summarize_callback = summarize

    def estimate_chars(self, messages: list) -> int:
        return len(_dump(messages))

    def prepare(self, messages: list, active_request: str,
                archive_dir: pathlib.Path | None = None) -> list:
        """每次调用模型前运行。低成本的步骤每轮都做，超限才进入后面的有损步骤。

        archive_dir：归档落盘位置，默认 ARCHIVE_DIR（CLI）。
        隔离运行（Web）要传自己的目录，否则归档会混进 CLI 的 .transcripts/，
        而评分 workflow 在没有显式 transcript 时会自动挑那里最新的归档。
        """
        messages = self.tool_result_budget(messages)
        messages = self.snip_compact(messages, archive_dir)
        if self.estimate_chars(messages) > CONTEXT_CHAR_LIMIT:
            target = int(CONTEXT_CHAR_LIMIT * 0.8)
            messages = self.micro_compact(messages, target)
            if self.estimate_chars(messages) > CONTEXT_CHAR_LIMIT:
                messages = self.fit_tool_results(messages, target)
            if self.estimate_chars(messages) > CONTEXT_CHAR_LIMIT:
                messages = self.compact_history(messages, active_request, archive_dir)
        return messages

    # ---- 第 1 步：本轮工具结果总大小超预算 → 大结果转存 ----
    def tool_result_budget(self, messages: list) -> list:
        if not messages:
            return messages
        last = messages[-1]
        content = last.get("content")
        if not isinstance(content, list):
            return messages
        blocks = [b for b in content if isinstance(b, dict) and _btype(b) == "tool_result"]
        total = sum(len(str(b.get("content", ""))) for b in blocks)
        if total <= TOOL_RESULT_BUDGET:
            return messages
        for b in sorted(blocks, key=lambda x: len(str(x.get("content", ""))), reverse=True):
            if total <= TOOL_RESULT_BUDGET:
                break
            text = str(b.get("content", ""))
            if len(text) <= LARGE_RESULT_CHAR_LIMIT:
                continue
            path = self._save(TOOL_RESULTS_DIR, str(b.get("tool_use_id", "unknown")), text)
            b["content"] = (f"[完整结果已转存：{path}"
                            "（用 read_file 分页读取，不要整读）]\n" + text[:2000])
            total = sum(len(str(x.get("content", ""))) for x in blocks)
        return messages

    # ---- 第 2 步：消息条数超限 → 归档 + 剪掉中间 ----
    def snip_compact(self, messages: list, archive_dir: pathlib.Path | None = None) -> list:
        if len(messages) <= MAX_MESSAGES:
            return messages
        head_end = 3
        tail_start = len(messages) - (MAX_MESSAGES - head_end - 1)
        # 切点不能切开 assistant(tool_use) ↔ user(tool_result) 的配对
        if _has_tool_use(messages[head_end - 1]):
            while head_end < tail_start and _is_tool_result(messages[head_end]):
                head_end += 1
        if (tail_start > 0 and _is_tool_result(messages[tail_start])
                and _has_tool_use(messages[tail_start - 1])):
            tail_start -= 1
        path = self._save(archive_dir or ARCHIVE_DIR, f"snip-{_now()}", _archive_dump(messages))
        marker = {"role": "user",
                  "content": f"[已归档 {tail_start - head_end} 条历史消息，完整记录：{path}]"}
        return [*messages[:head_end], marker, *messages[tail_start:]]

    # ---- 第 3 步：仍超限 → 更早的已读长结果替换成路径引用 ----
    def micro_compact(self, messages: list, target_chars: int) -> list:
        # 「还没被模型看过的结果」（最后一条 user 消息里的）保持完整
        unseen_ids: set = set()
        if messages and isinstance(messages[-1].get("content"), list):
            unseen_ids = {id(b) for b in messages[-1]["content"]
                          if isinstance(b, dict) and _btype(b) == "tool_result"}
        consumed = [b for b in self._iter_tool_blocks(messages) if id(b) not in unseen_ids]
        for b in consumed[:-KEEP_RECENT_RESULTS]:  # 保留最近几条已读结果
            if self.estimate_chars(messages) <= target_chars:
                break
            text = str(b.get("content", ""))
            if len(text) <= MIN_SNIP_LEN:
                continue
            path = self._save(TOOL_RESULTS_DIR, str(b.get("tool_use_id", "unknown")), text)
            b["content"] = (f"[较早的工具结果已保存：{path}]"
                            "（需要内容时用 read_file 分页读取，不要整读大文件）")
        return messages

    # ---- 第 3.5 步：模型还没看过的结果本身太大 → 最大几条保留预览 + 路径 ----
    def fit_tool_results(self, messages: list, target_chars: int) -> list:
        if not messages or not isinstance(messages[-1].get("content"), list):
            return messages
        blocks = [b for b in messages[-1]["content"]
                  if isinstance(b, dict) and _btype(b) == "tool_result"]
        for b in sorted(blocks, key=lambda x: len(str(x.get("content", ""))), reverse=True):
            if self.estimate_chars(messages) <= target_chars:
                break
            text = str(b.get("content", ""))
            if len(text) <= MIN_SNIP_LEN:
                break
            path = self._save(TOOL_RESULTS_DIR, str(b.get("tool_use_id", "unknown")), text)
            b["content"] = f"[结果已保存：{path}]\n{text[:1000]}"
        return messages

    # ---- 第 4 步：仍然超限 → 让模型生成事实摘要（唯一会调用模型的步骤）----
    def compact_history(self, messages: list, active_request: str,
                        archive_dir: pathlib.Path | None = None) -> list:
        path = self._save(archive_dir or ARCHIVE_DIR, f"compact-{_now()}", _archive_dump(messages))
        print(f"[auto compact] 完整历史已存档：{path}")
        summary = self._summarize(messages)
        if active_request:
            text = (f"[Compacted] 当前用户请求：{active_request}\n\n对话摘要：\n{summary}\n"
                    f"完整记录：{path}")
        else:
            text = f"[Compacted] 对话摘要：\n{summary}\n完整记录：{path}"
        return [{"role": "user", "content": text}]

    # ---- 补救：API 报上下文超长时，压缩早期历史后重试 ----
    def reactive_compact(self, messages: list, active_request: str,
                         archive_dir: pathlib.Path | None = None) -> list:
        tail_start = max(0, len(messages) - KEEP_RECENT_MESSAGES)
        if (tail_start > 0 and _is_tool_result(messages[tail_start])
                and _has_tool_use(messages[tail_start - 1])):
            tail_start -= 1
        path = self._save(archive_dir or ARCHIVE_DIR, f"reactive-{_now()}", _archive_dump(messages))
        old = messages[:tail_start] if tail_start else messages
        summary = self._summarize(old)
        head = {"role": "user",
                "content": f"[Reactive compact] 当前用户请求：{active_request}\n\n摘要：\n{summary}\n完整记录：{path}"}
        return [head, *messages[tail_start:]] if tail_start else [head]

    # ---- 内部工具方法 ----
    @staticmethod
    def _iter_tool_blocks(messages):
        for msg in messages:
            content = msg.get("content")
            if isinstance(content, list):
                for b in content:
                    if isinstance(b, dict) and _btype(b) == "tool_result":
                        yield b

    @staticmethod
    def _save(directory: pathlib.Path, key: str, text: str) -> pathlib.Path:
        directory.mkdir(parents=True, exist_ok=True)
        path = directory / f"{key}.txt"
        path.write_text(text, encoding="utf-8")
        return path

    def _summarize(self, messages: list) -> str:
        if self._summarize_callback is None:
            raise RuntimeError("ContextCompactor 未注入摘要函数")
        return self._summarize_callback(messages)


def _serialize_messages(messages: list) -> list:
    """消息 → 纯 JSON 结构（SDK block 对象转 dict，dict/str 原样保留）。"""
    out = []
    for message in messages:
        content = message.get("content")
        if isinstance(content, str):
            out.append({"role": message.get("role"), "content": content})
            continue
        blocks = []
        for block in content if isinstance(content, list) else []:
            if isinstance(block, dict):
                blocks.append(block)
            elif hasattr(block, "model_dump"):
                try:
                    blocks.append(block.model_dump(mode="json"))
                except Exception:
                    blocks.append(json.loads(block.model_dump_json()))
            else:
                blocks.append({"type": "text", "text": str(block)})
        out.append({"role": message.get("role"), "content": blocks})
    return out
