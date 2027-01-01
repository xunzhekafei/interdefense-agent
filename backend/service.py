"""One local execution queue; session data and cancellation stay independent."""
import copy
import logging
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

from interview.bank import pick_fixed_questions
from interview_spec import DEFAULT_ROUNDS, classify_answer
from script_summary import apply_edits, build_card, confirm, focus_items
from script_units import normalize_script, segment, split_markers
from settings import env_int

from .agent_adapter import InterviewAgent
from .auth import is_admin
from .sessions import SessionStore

# 流式增量不再逐条落库：攒到时间窗口或字符阈值再写。
# 推送和落库拆成两条线——推送保持流畅，落库只为崩溃后可恢复。
PUSH_INTERVAL = 0.05
PUSH_CHARS = 120
SAVE_INTERVAL = 1.0
SAVE_CHARS = 4000


def now():
    return datetime.now(timezone.utc).isoformat()


def public_error(error):
    """Do not forward SDK response bodies (which may contain credentials) to browsers."""
    name = type(error).__name__
    if name == "AuthenticationError":
        return "模型服务鉴权失败（401）。请检查后端 ANTHROPIC_API_KEY / ANTHROPIC_AUTH_TOKEN 是否为当前提供商的密钥，然后重启服务。"
    if name == "RateLimitError":
        return "模型服务请求过于频繁，请稍后重试。已保留问答记录。"
    if name in ("APIConnectionError", "APITimeoutError"):
        return "暂时无法连接模型服务或请求超时，请检查网络后重试。已保留问答记录。"
    return "本轮处理失败，请检查后端日志后重试。已保留问答记录。"


class TurnState:
    """One in-flight turn. The session lives in memory for the whole turn.

    以前每个增量都要从 SQLite 读整场、改一个字符、再整场写回并提交；会话越大越慢。
    现在文本只改内存、按窗口推送，落库降到每秒一次，重连快照仍然是最新内容。
    """

    def __init__(self, session, turn_id, cancel):
        self.session = session
        self.turn_id = turn_id
        self.cancel = cancel
        self.pending_push = ""
        self.pending_save = ""
        self.last_push = time.monotonic()
        self.last_save = time.monotonic()
        self.deleted = False


class InterviewService:
    def __init__(self, directory: Path, adapter=None):
        self.directory = directory
        self.store = SessionStore(directory / "interviews.sqlite3")
        self.adapter = adapter or InterviewAgent()
        self.lock = threading.RLock()
        # 轮次是 I/O 等待（等模型返回），单线程会让所有人排在一场对话后面。
        # 默认 8 路：足够十几个同时在线，又不会把 2 核机器压垮。
        self.executor = ThreadPoolExecutor(
            max_workers=max(2, env_int("TURN_MAX_CONCURRENT", 8)),
            thread_name_prefix="interview")
        # 报告会一次并行发出多条模型请求，比普通回合重得多；单独限流，
        # 占满时直接告诉用户稍后再试，而不是排在别人几分钟的报告后面。
        self.report_slots = threading.BoundedSemaphore(
            max(1, env_int("REPORT_MAX_CONCURRENT", 2)))
        # 笔记更新单独一个线程：不能挡住下一轮，也不该让用户等它跑完
        self.memory_executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="memory")
        self.cancels = {}
        self.runs = {}
        self.listeners = {}
        self.report_charges = {}
        # No process-local job survives a restart; retain partial output for review.
        for session in self.store.list():
            if session["active_turn"]:
                self._interrupt(session, "服务已重启，本轮未完成。可重试。")
        # 旧版本每个 token 一行事件；启动时一次性收敛，避免库无限增长。
        self.store.prune_all_events(200)

    # ---- 实时订阅 ----

    def listen(self, session_id, callback):
        """注册一个事件回调（在回合线程里调用）。返回取消订阅的函数。"""
        with self.lock:
            self.listeners.setdefault(session_id, set()).add(callback)

        def stop():
            with self.lock:
                callbacks = self.listeners.get(session_id)
                if callbacks is not None:
                    callbacks.discard(callback)
                    if not callbacks:
                        self.listeners.pop(session_id, None)

        return stop

    def _publish(self, session_id, event):
        with self.lock:
            callbacks = list(self.listeners.get(session_id, ()))
        for callback in callbacks:
            try:
                callback(event)
            except Exception:
                logging.getLogger(__name__).debug("实时事件推送失败", exc_info=True)

    def _publish_snapshot(self, session):
        self._publish(session["id"], {
            "type": "session.snapshot", "seq": session.get("seq", 0),
            "data": copy.deepcopy(session)})

    def snapshot(self, session_id):
        """连接/刷新时取最新状态；回合进行中优先返回内存态（可能比库里新几十毫秒）。"""
        with self.lock:
            session = self.store.get(session_id)
            turn_id = session.get("active_turn")
            run = self.runs.get(turn_id) if turn_id else None
            if run is not None and not run.deleted and run.session["id"] == session_id:
                return copy.deepcopy(run.session)
            return session

    # ---- 回合内增量 ----

    def _push_delta(self, run):
        """把攒下的增量合并成一条事件推给前端。"""
        if not run.pending_push:
            return
        text = run.pending_push
        run.pending_push = ""
        run.last_push = time.monotonic()
        self._publish(run.session["id"], {
            "type": "reply.delta", "session_id": run.session["id"],
            "turn_id": run.turn_id, "seq": run.session.get("seq", 0),
            "data": {"text": text}})

    def _save_delta(self, run):
        """只把新增文本作为一条聚合事件落库，供崩溃恢复与审计。"""
        if not run.pending_save:
            return
        text = run.pending_save
        run.pending_save = ""
        run.last_save = time.monotonic()
        self.store.save(run.session, "reply.delta", {"text": text})

    # ---- 场次操作 ----

    def create(self, candidate, role, background, pressure="标准", mode="text",
               rounds=DEFAULT_ROUNDS, scene="interview", script="", focus_from=None,
               owner=None, practice_mode="free", fixed_count=10):
        """新建场次。

        ``scene`` 取 interview / defense / presentation；答辩与课程汇报会先把
        ``script`` 切成陈述单元，追问时才能锚定到「你第 2 部分」这样的原话位置。
        讲稿在这里统一换行符，保证单元偏移和入库文本逐字对应。

        ``focus_from`` 指向上一场：从它已确认的摘要卡里取检验点，本轮会定向追问。
        """
        if practice_mode == "fixed":
            questions = pick_fixed_questions(role, fixed_count)
            if not questions:
                raise ValueError("题库里没有找到这个岗位的题目，请换一个岗位")
            session = dict(id=uuid.uuid4().hex, candidate=candidate, role=role,
                           background=background, pressure=pressure, mode=mode,
                           rounds=len(questions), created_at=now(), scene="interview",
                           script="", units=[], owner=owner, focus=[], focus_from=None,
                           practice_mode="fixed", fixed_questions=questions,
                           status="ready", active_turn=None, messages=[], report=None,
                           seq=0, error=None, last_action=None, requests=[])
            self.store.save(session)
            return session
        text = normalize_script(script)
        units = segment(text, scene) if text.strip() else []
        focus = []
        if focus_from:
            try:
                previous = self.store.get(focus_from)
            except KeyError:
                raise ValueError("上一场次不存在，无法继承检验点") from None
            if owner is not None and previous.get("owner") != owner:
                raise ValueError("上一场次不存在，无法继承检验点")
            focus = focus_items(previous.get("summary_card") or {},
                                previous.get("units") or [])
        session = dict(id=uuid.uuid4().hex, candidate=candidate, role=role, background=background,
                       pressure=pressure, mode=mode, rounds=rounds, created_at=now(),
                       scene=scene, script=text, units=units, owner=owner,
                       practice_mode="free",
                       focus=focus, focus_from=focus_from,
                       status="ready", active_turn=None, messages=[], report=None, seq=0,
                       error=None, last_action=None, requests=[])
        self.store.save(session)
        return session

    def _submit_fixed(self, session, action, text, request_id, input_mode):
        """固定题目模式：不调用模型，按题库顺序出题/记录答案。"""
        questions = session.get("fixed_questions") or []
        if not questions:
            raise ValueError("这场固定题目练习没有题目，请重新创建")
        answered = sum(1 for m in session["messages"]
                       if m["role"] == "user" and m["status"] == "completed")
        if action == "answer" and answered >= len(questions):
            raise ValueError("全部题目已答完，请点击「结束并生成报告」")
        turn_id = uuid.uuid4().hex
        if request_id:
            session["requests"].append(request_id)
        spoken = ""
        if action == "start":
            question_text = questions[0]["question"]
            self._add_message(session, turn_id, "assistant", question_text, "completed")
            session.update(status="ready", error=None, last_action="start")
            self.store.save(session, "fixed.question",
                            {"index": 0, "text": question_text}, turn_id)
            spoken = question_text
        else:
            self._add_message(session, turn_id, "user", text.strip(), "completed", input_mode)
            answered += 1
            if answered < len(questions):
                next_question = questions[answered]["question"]
                self._add_message(session, turn_id, "assistant", next_question, "completed")
                payload = {"index": answered, "text": next_question}
                spoken = next_question
            else:
                done_text = "全部题目已答完，点击「结束并生成报告」查看结果。"
                self._add_message(session, turn_id, "assistant", done_text, "completed")
                payload = {"index": answered, "text": done_text, "done": True}
            session.update(status="ready", error=None, last_action="answer")
            self.store.save(session, "fixed.answered", payload, turn_id)
        if spoken and session.get("mode") == "voice":
            self._publish(session["id"], {
                "type": "reply.completed", "session_id": session["id"],
                "turn_id": turn_id, "seq": session.get("seq", 0),
                "data": {"text": spoken}})
        self._publish_snapshot(session)
        return session

    def _interrupt(self, session, reason, event_type="turn.cancelled", turn_id=None):
        turn_id = turn_id or session["active_turn"]
        for message in session["messages"]:
            if message["turn_id"] == turn_id and message["status"] == "streaming":
                message["status"] = "interrupted"
        session.update(status="ready", active_turn=None, error=reason)
        self.store.save(session, event_type, {"message": reason}, turn_id)
        self._publish_snapshot(session)

    def delete(self, session_id):
        """删掉一场面试。

        正在跑的回合先取消——worker 收尾时会发现场次已经不在，安全退出，
        不会把已删除的场次又写回去。内存态也要一起移除，否则收尾会把旧数据写回来。
        """
        with self.lock:
            session = self.store.get(session_id)      # 不存在时抛 KeyError
            turn_id = session.get("active_turn")
            if turn_id:
                cancel = self.cancels.get(turn_id)
                if cancel is not None:
                    cancel.set()
                run = self.runs.pop(turn_id, None)
                if run is not None:
                    run.deleted = True
                self.cancels.pop(turn_id, None)
            self.store.delete(session_id)
            self.listeners.pop(session_id, None)

    def submit(self, session_id, action, text="", request_id="", input_mode="text"):
        with self.lock:
            session = self.store.get(session_id)
            if request_id in session["requests"]:
                return session  # At-most-once submission on client reconnect.
            if action == "cancel":
                session["requests"].append(request_id)
                turn_id = session.get("active_turn")
                if turn_id:
                    cancel = self.cancels.get(turn_id)
                    if cancel is not None:
                        cancel.set()
                    run = self.runs.get(turn_id)
                    if run is not None and not run.deleted:
                        run.session["requests"] = session["requests"]
                        session = run.session
                    self._interrupt(session, "本轮已取消，可重试。")
                else:
                    self.store.save(session)
                    self._publish_snapshot(session)
                return self.store.get(session_id)
            if session["active_turn"]:
                raise ValueError("当前场次仍在处理，请等待或取消本轮")
            if session["status"] == "completed":
                raise ValueError("这场面试已完成，请新建面试")
            if not self.adapter.configured():
                raise ValueError("未配置模型密钥，请设置 ANTHROPIC_API_KEY 后重启后端")
            retry = action == "retry"
            if retry:
                if not session["error"] or not session["last_action"]:
                    raise ValueError("没有可重试的轮次")
                action = session["last_action"]
            elif action == "start":
                if session["messages"]:
                    raise ValueError("面试已经开始，请继续回答")
            elif action == "answer":
                if not any(m["role"] == "assistant" and m["status"] == "completed" for m in session["messages"]):
                    raise ValueError("请先开始面试")
                if not text.strip() or len(text) > 12000:
                    raise ValueError("回答需为 1–12000 个字符")
                # Finishing is a host action, not a model-selected file workflow.
                if text.strip() in ("结束面试", "不面了"):
                    action = "finish"
                # 误触/复制题目/只发问候：挡在提交前，别让它变成一轮 0 分。
                # 反问环节不挡——候选人反问什么都可以，报告里会跳过。
                if action == "answer" and not retry:
                    question = next((m["text"] for m in reversed(session["messages"])
                                     if m["role"] == "assistant"
                                     and m["status"] == "completed"), "")
                    kind = classify_answer(question, text)
                    if kind in ("copy", "empty", "greeting"):
                        raise ValueError({
                            "copy": "这段回答和面试官的问题几乎一样，可能是误触。请直接回答上面的问题。",
                            "empty": "回答不能为空。",
                            "greeting": "这只是问候，请直接回答上面的问题。",
                        }[kind])
            elif action != "finish":
                raise ValueError("不支持的操作")
            if action == "finish" and not any(m["role"] == "user" for m in session["messages"]):
                raise ValueError("至少回答一次后才能生成报告")
            if session.get("practice_mode") == "fixed" and action in ("start", "answer") and not retry:
                return self._submit_fixed(session, action, text, request_id, input_mode)
            report_slot = False
            report_charge = None
            turn_id = ""
            if action == "finish":
                if not self.report_slots.acquire(blocking=False):
                    raise ValueError(
                        "当前正在生成的报告较多，请等一两分钟再点「生成报告」")
                report_slot = True
            try:
                if action == "finish":
                    owner = session.get("owner")
                    limit = env_int("DAILY_REPORT_LIMIT", 10)
                    day = datetime.now().strftime("%Y-%m-%d")
                    if owner and not is_admin(owner) and limit > 0:
                        if not self.store.consume_quota(owner, "reports", limit, day):
                            raise ValueError(
                                f"这个账号今天的报告次数已用完（{limit} 场/天），请明天再试")
                        report_charge = (owner, day)
                turn_id = uuid.uuid4().hex
                cancel = threading.Event()
                self.cancels[turn_id] = cancel
                if report_charge:
                    self.report_charges[turn_id] = report_charge
                # Retry retains the original user answer; never inserts it a second time.
                if action == "answer" and not retry:
                    self._add_message(session, turn_id, "user", text.strip(), "completed", input_mode)
                if action != "finish":
                    self._add_message(session, turn_id, "assistant", "", "streaming")
                session.update(active_turn=turn_id,
                               status="scoring" if action == "finish" else "running",
                               error=None, last_action=action)
                session["requests"].append(request_id)
                self.store.save(session, "turn.started", {"action": action}, turn_id)
                # 只传场次 id：worker 自己读一次最新快照，避免每次提交复制整场问答。
                future = self.executor.submit(
                    self._run, session["id"], action, turn_id, cancel)
            except BaseException:
                if report_slot:
                    self.report_slots.release()
                if report_charge:
                    self.store.refund_quota(report_charge[0], "reports", report_charge[1])
                    if turn_id:
                        self.report_charges.pop(turn_id, None)
                raise
            if report_slot:
                # 无论报告成功、失败还是被取消，future 结束时都归还名额；
                # 未成功交付报告时退回本次占用的配额。
                def _finish_report_turn(_future, _turn_id=turn_id, _charged=bool(report_charge)):
                    self.report_slots.release()
                    if _charged:
                        self._refund_report_charge(_turn_id)
                future.add_done_callback(_finish_report_turn)
            return session

    def _refund_report_charge(self, turn_id):
        with self.lock:
            charge = self.report_charges.pop(turn_id, None)
        if charge:
            self.store.refund_quota(charge[0], "reports", charge[1])

    @staticmethod
    def _add_message(session, turn_id, role, text, status, input_mode="text"):
        # input_mode 只在候选人消息上有意义：面试官的话永远是文字。
        # 它由客户端声明、服务端无法核实——但作为「这条是语音转写的，术语拼写别太当真」
        # 的提示足够用了。见 agent.VOICE_MARK。
        session["messages"].append(dict(id=uuid.uuid4().hex, turn_id=turn_id, role=role, text=text,
                                        status=status, input_mode=input_mode, created_at=now()))

    def _run(self, session_id, action, turn_id, cancel):
        with self.lock:
            try:
                session = self.store.get(session_id)
            except KeyError:
                return
            if session.get("active_turn") != turn_id or cancel.is_set():
                return
            run = TurnState(session, turn_id, cancel)
            self.runs[turn_id] = run

        def emit(event_type, data):
            with self.lock:
                current = self.runs.get(turn_id)
                if (current is None or current.deleted or cancel.is_set()
                        or current.session.get("active_turn") != turn_id):
                    raise InterruptedError("轮次已取消")
                if event_type == "reply.delta":
                    text = data.get("text", "")
                    current.session["messages"][-1]["text"] += text
                    current.pending_push += text
                    current.pending_save += text
                    stamp = time.monotonic()
                    if (len(current.pending_push) >= PUSH_CHARS
                            or stamp - current.last_push >= PUSH_INTERVAL):
                        self._push_delta(current)
                    if (len(current.pending_save) >= SAVE_CHARS
                            or stamp - current.last_save >= SAVE_INTERVAL):
                        self._save_delta(current)
                else:
                    # 展示类事件（工具进度、报告进度）直接推送，不占用落库。
                    self._publish(current.session["id"], {
                        "type": event_type, "session_id": current.session["id"],
                        "turn_id": turn_id, "seq": current.session.get("seq", 0),
                        "data": data or {}})

        try:
            if cancel.is_set():
                return
            if action == "finish":
                result = self.adapter.report(run.session, emit, cancel, self.directory / session_id)
            else:
                result = self.adapter.reply(run.session, emit, cancel, self.directory / session_id)
            with self.lock:
                current = self.runs.get(turn_id)
                if current is None or current.deleted:
                    return                    # 场次已被删除，别再写回去
                if cancel.is_set() or current.session.get("active_turn") != turn_id:
                    return
                self._push_delta(current)
                session = current.session
                if action == "finish":
                    session["report"] = result
                    session["status"] = "completed"
                    self.store.save(session, "report.completed", {"report": result}, turn_id)
                    self.report_charges.pop(turn_id, None)
                else:
                    message = session["messages"][-1]
                    message["text"] = message["text"] or result
                    # 单元标记在流式阶段已经推送，收尾时统一剥离：展示层看不到 [[U2]]，
                    # 但编号会落到消息上，评分与报告才有可靠的回链依据。
                    clean, unit_ref = split_markers(message["text"])
                    message["text"] = clean
                    message["unit_ref"] = unit_ref
                    if not message["text"].strip():
                        raise ValueError("模型没有返回文字，请重试")
                    message["status"] = "completed"
                    session["status"] = "ready"
                    self.store.save(session, "reply.completed", {"text": message["text"]}, turn_id)
                session["active_turn"] = None
                self.store.save(session, "turn.completed", {}, turn_id)
                self.store.prune_events(session_id)
                self._publish_snapshot(session)
                # 本轮已经对用户结束了。笔记在后台更新，下一轮开始前基本能赶上；
                # 赶不上就晚一轮，不影响面试本身。
                if action != "finish":
                    self.memory_executor.submit(self._refresh_memory, session_id)
        except InterruptedError:
            with self.lock:
                current = self.runs.get(turn_id)
                if current is None or current.deleted:
                    return
                if current.session.get("active_turn") == turn_id:
                    self._push_delta(current)
                    self._interrupt(current.session, "本轮已取消，可重试。")
        except Exception as error:
            logging.getLogger(__name__).exception("Interview turn failed: %s", turn_id)
            with self.lock:
                current = self.runs.get(turn_id)
                if current is None or current.deleted:
                    return
                if current.session.get("active_turn") == turn_id:
                    self._push_delta(current)
                    self._interrupt(current.session, public_error(error), "turn.failed")
        finally:
            with self.lock:
                self.runs.pop(turn_id, None)
                self.cancels.pop(turn_id, None)

    def summary_card(self, session_id, refresh=False):
        """生成（或返回已有的）摘要卡。

        模型调用走 memory_executor，不占用回合队列：摘要卡通常在开场前生成，
        但如果用户在对话中途点"重新生成"，也不该把下一轮对话挡在后面。
        模型失败、输出不合法时 build_card 会退回规则生成，接口仍然成功。
        """
        with self.lock:
            session = self.store.get(session_id)
        if not session.get("units"):
            raise ValueError("这一场没有可复盘的陈述单元")
        if session.get("summary_card") and not refresh:
            return session["summary_card"]
        raw = None
        summarizer = getattr(self.adapter, "summarize", None)
        if summarizer is not None:
            try:
                raw = self.memory_executor.submit(summarizer, session).result()
            except Exception:
                logging.getLogger(__name__).exception("摘要卡生成失败：%s", session_id)
        with self.lock:
            current = self.store.get(session_id)
            card = build_card(current.get("units") or [], raw)
            current["summary_card"] = card
            current["last_action"] = "summary-card"
            self.store.save(current, "summary.card", {"card": card})
            self._publish_snapshot(current)
            return card

    def patch_summary_card(self, session_id, claims=None, open_questions=None):
        """应用学生的逐条修正：确认、驳回、改写。"""
        with self.lock:
            session = self.store.get(session_id)
            card = session.get("summary_card")
            if not card:
                raise ValueError("摘要卡还没生成")
            updated = apply_edits(card, claims, open_questions)
            session["summary_card"] = updated
            self.store.save(session, "summary.edited", {"card": updated})
            self._publish_snapshot(session)
            return updated

    def confirm_summary_card(self, session_id):
        """确认摘要卡，并把它转成下一场的检验点。"""
        with self.lock:
            session = self.store.get(session_id)
            card = session.get("summary_card")
            if not card:
                raise ValueError("摘要卡还没生成")
            updated = confirm(card)
            updated["confirmed_at"] = now()
            session["summary_card"] = updated
            # 检验点是给**下一场**用的，不能写进本场的 focus：本场的追问和报告
            # 都读 focus，写进去会让第一场就声称「上一场有点没被问到」。
            # 下一场通过 focus_from 指向本场，再从这里取出检验点。
            session["next_focus"] = focus_items(updated, session.get("units") or [])
            self.store.save(session, "summary.confirmed",
                            {"card": updated, "focus": session["next_focus"]})
            self._publish_snapshot(session)
            # 响应里的 focus 是「下一场该检验的点」，供前端展示，不是本场的。
            return {"summary_card": updated, "focus": session["next_focus"]}

    def _refresh_memory(self, session_id):
        """后台更新结构化笔记；失败或场次已删就静默跳过。"""
        updater = getattr(self.adapter, "update_memory", None)
        if updater is None:
            return
        try:
            snapshot = self.store.get(session_id)
        except KeyError:
            return
        except Exception:
            # 服务正在关闭、数据库已关：后台任务是尽力而为，不往外抛
            logging.getLogger(__name__).debug("笔记任务读库失败", exc_info=True)
            return
        version = len(snapshot.get("messages") or [])
        try:
            memory = updater(snapshot)
        except Exception:
            logging.getLogger(__name__).exception("面试笔记更新失败：%s", session_id)
            return
        if not memory:
            return
        with self.lock:
            try:
                session = self.store.get(session_id)
            except KeyError:
                return
            except Exception:
                logging.getLogger(__name__).debug("笔记任务回写失败", exc_info=True)
                return
            # 后来的回合已经写过更新的笔记，这次就作废
            if version < int(session.get("memory_version") or 0):
                return
            session["memory"] = memory
            session["memory_version"] = version
            self.store.save(session)

    def close(self):
        with self.lock:
            for cancel in self.cancels.values():
                cancel.set()
            self.listeners.clear()
        self.memory_executor.shutdown(wait=False, cancel_futures=True)
        self.executor.shutdown(wait=True, cancel_futures=True)
        self.store.close()