import { memo, useCallback, useEffect, useRef, useState } from "react";
import type { DragEvent } from "react";
import Markdown from "react-markdown";
import {
  api,
  apiPatch,
  apiUploadMany,
  connectSession,
  deleteSession,
  logout,
  me,
  transcribe,
  updateSlideProject,
  type SlideProject,
} from "./api";
import { STATUS_LABELS, formatDate } from "./format";
import { draftKey, mergeDelta, nextRetryDelay } from "./logic";
import type {
  Action,
  Health,
  InputMode,
  Message,
  Pressure,
  Scene,
  ScoredQuestion,
  Session,
  SessionMode,
  SessionSummary,
  SummaryCard,
  SummaryEntry,
} from "./types";
import EndDialog from "./components/EndDialog";
import HistoryView from "./components/HistoryView";
import InstallButton from "./components/InstallButton";
import LiveReport from "./components/LiveReport";
import LoginView from "./components/LoginView";
import ProfileView from "./components/ProfileView";
import ReportView from "./components/ReportView";
import LayoutGalleryView from "./components/LayoutGalleryView";
import OutlineView from "./components/OutlineView";
import SlideHistoryView from "./components/SlideHistoryView";
import VideoNotesView from "./components/VideoNotesView";
import CourseNotesView from "./components/CourseNotesView";
import SlidesView, { type SlidesDraft } from "./components/SlidesView";
import type { SlideOutline } from "./slideOptions";
import SummaryCardView from "./components/SummaryCardView";

// 录音上限：opus 大约 24–32 kbps，2 分钟还不到 1MB，远低于后端 5MB 的兜底上限
const MAX_RECORD_MS = 120_000;
// 别假设 audio/webm;codecs=opus——Firefox 给 ogg、Safari 给 mp4。让浏览器挑一个它支持的。
const AUDIO_MIME_CANDIDATES = [
  "audio/webm;codecs=opus",
  "audio/webm",
  "audio/ogg;codecs=opus",
  "audio/mp4",
];

function micErrorMessage(error: unknown): string {
  const name = (error as { name?: string } | null)?.name;
  if (name === "NotAllowedError")
    return "麦克风权限被拒绝。请在地址栏的站点设置里允许麦克风后重试。";
  if (name === "NotFoundError") return "没有找到麦克风设备。";
  if (name === "NotReadableError")
    return "麦克风被其他程序占用了（Windows 上很常见）。关掉占用的程序后重试。";
  return `打不开麦克风：${error instanceof Error ? error.message : String(error)}`;
}

/** 朗读前去掉 Markdown 记号；代码块不念，提示看屏幕。 */
function speechText(markdown: string): string {
  return markdown
    .replace(/```[\s\S]*?```/g, "（代码部分见屏幕）")
    .replace(/`[^`]*`/g, "")
    .replace(/\[([^\]]+)\]\([^)]+\)/g, "$1")
    .replace(/[*_#>]/g, "")
    .replace(/\s+/g, " ")
    .trim();
}

function chineseVoice(): SpeechSynthesisVoice | null {
  if (!("speechSynthesis" in window)) return null;
  const voices = window.speechSynthesis.getVoices();
  return (
    voices.find((voice) => voice.lang === "zh-CN") ??
    voices.find((voice) => voice.lang.startsWith("zh")) ??
    null
  );
}

const toolLabels: Record<string, string> = {
  search_questions: "正在选择适合你的问题",
  load_skill: "正在准备面试",
};

/** 单条消息。流式时只有最后一条在变，memo 让其余消息跳过重渲染和 Markdown 重解析。 */
const MessageRow = memo(function MessageRow({
  message,
  candidate,
  examiner,
}: {
  message: Message;
  candidate: string;
  examiner: string;
}) {
  // 模型（尤其 DeepSeek）可能一次推来一大段；按字平滑展开，
  // 让人看得出回复在逐步生成，而不是突然整段出现。
  const [shown, setShown] = useState(message.text);
  useEffect(() => {
    if (shown.length >= message.text.length) {
      if (shown.length > message.text.length) setShown(message.text);
      return;
    }
    const timer = setTimeout(() => {
      const remaining = message.text.length - shown.length;
      const step = Math.max(1, Math.min(12, Math.ceil(remaining / 40)));
      setShown(message.text.slice(0, shown.length + step));
    }, 24);
    return () => clearTimeout(timer);
  }, [message.text, shown]);

  return (
    <article
      className={`message ${message.role}${message.status === "streaming" ? " streaming" : ""}`}
    >
      <div className="avatar">
        {message.role === "assistant" ? "i." : candidate.slice(0, 1)}
      </div>
      <div className="message-body">
        <div className="message-name">
          {message.role === "assistant" ? examiner : candidate}
          <span>
            {message.status === "interrupted"
              ? "未完成 · 不计入评分"
              : message.status === "streaming"
                ? "正在回复"
                : ""}
          </span>
        </div>
        <div className="bubble">
          {shown ? (
            <Markdown>{shown}</Markdown>
          ) : message.status === "streaming" ? (
            <span className="thinking">
              正在思考<span>•••</span>
            </span>
          ) : (
            <span className="thinking">本轮未生成完整回复</span>
          )}
        </div>
      </div>
    </article>
  );
});

export default function App() {
  const [sessions, setSessions] = useState<SessionSummary[]>([]);
  const [selected, setSelected] = useState<string | null>(() =>
    localStorage.getItem("interview.session"),
  );
  const [session, setSession] = useState<Session | null>(null);
  const [connected, setConnected] = useState(false);
  const [health, setHealth] = useState<Health | null>(null);
  const [error, setError] = useState("");
  const [progress, setProgress] = useState("");
  const [draft, setDraft] = useState(() =>
    selected ? localStorage.getItem(draftKey(selected)) ?? "" : "",
  );
  // 草稿属于哪个场次；切换场次时用它决定写回哪个 key，避免串场。
  const draftSession = useRef(selected);
  const [candidate, setCandidate] = useState("");
  const [role, setRole] = useState("AI / ML 工程师");
  const [pressure, setPressure] = useState<Pressure>("标准");
  const [mode, setMode] = useState<SessionMode>("text");
  const [rounds, setRounds] = useState(15);
  // 练习方式：自由追问 / 固定题目（从面试题库按岗位抽题）
  const [practiceMode, setPracticeMode] = useState<"free" | "fixed">("free");
  const [fixedCount, setFixedCount] = useState(10);
  const [fixedRoles, setFixedRoles] = useState<{ role: string; count: number }[] | null>(null);
  // 练习场景：答辩 / 求职面试。答辩需要先提交讲稿。
  const [scene, setScene] = useState<Scene>("defense");
  const [script, setScript] = useState("");
  // 用上传的文件名做场次标题（去掉扩展名）；没有文件时回退为「答辩」
  const [scriptName, setScriptName] = useState<string | null>(null);
  // 上传讲稿：解析结果是初稿，填进输入框让学生先看一遍再开始追问
  const [importing, setImporting] = useState(false);
  const [scriptNote, setScriptNote] = useState<{ text: string; error: boolean } | null>(null);
  // 摘要卡确认阶段：创建答辩/汇报场次后，先确认 AI 的理解再进入对话
  const [pendingSession, setPendingSession] = useState<Session | null>(null);
  const [summaryCard, setSummaryCard] = useState<SummaryCard | null>(null);
  const [summaryBusy, setSummaryBusy] = useState(false);
  const [summaryError, setSummaryError] = useState<string | null>(null);
  // null = 正在检查；enabled 且 user 为空 = 需要登录
  const [auth, setAuth] = useState<{ user: string | null; enabled: boolean } | null>(null);
  const [authError, setAuthError] = useState("");
  const [authAttempt, setAuthAttempt] = useState(0);
  const [creating, setCreating] = useState(false);
  const [pending, setPending] = useState(false);
  const [view, setView] = useState<"chat" | "report">("chat");
  // 顶层页面：会话工作区 / 跨场次能力画像
  const [page, setPage] = useState<
    "session" | "profile" | "history" | "slides" | "outline" | "layouts" | "ppthistory" | "video" | "course"
  >("session");
  const [outline, setOutline] = useState<SlideOutline | null>(null);
  const [outlineTheme, setOutlineTheme] = useState("classic");
  const [outlineProjectId, setOutlineProjectId] = useState<string | null>(null);
  const savedOutlineRef = useRef("");
  // 生成 PPT 页的输入草稿放在顶层：去看版式预览或大纲后返回，讲稿不会丢。
  const [slidesDraft, setSlidesDraft] = useState<SlidesDraft>({
    text: "", title: "", structure: "", theme: "classic",
  });
  const [galleryFrom, setGalleryFrom] = useState<"slides" | "outline">("slides");

  // 大纲编辑自动保存到后端；生成/打开时先写入快照，避免刚打开就刷新更新时间。
  useEffect(() => {
    if (page !== "outline" || !outline || !outlineProjectId) return;
    const snapshot = JSON.stringify({ outline, theme: outlineTheme });
    if (snapshot === savedOutlineRef.current) return;
    const timer = setTimeout(() => {
      void updateSlideProject(outlineProjectId, {
        outline,
        theme: outlineTheme,
        title: outline.title,
      }).then(() => {
        savedOutlineRef.current = snapshot;
      }).catch(() => {
        // 网络抖动时不打断编辑；下一次修改或重新打开会再次保存
      });
    }, 800);
    return () => clearTimeout(timer);
  }, [page, outline, outlineTheme, outlineProjectId]);
  // 报告生成中的逐题结果：评完一题推一条，先显示出来，不用等整份报告
  const [liveQuestions, setLiveQuestions] = useState<
    { index: number; total: number; item: ScoredQuestion }[]
  >([]);
  const [showEndDialog, setShowEndDialog] = useState(false);
  const [deletingId, setDeletingId] = useState<string | null>(null);
  // 长对话只渲染最近 N 条，避免整页 Markdown 一次性重排；顶部可手动加载更早的。
  const [visibleMessages, setVisibleMessages] = useState(40);
  const [recording, setRecording] = useState(false);
  const [transcribing, setTranscribing] = useState(false);
  const [speaking, setSpeaking] = useState(false);
  const [micNote, setMicNote] = useState("");
  // 草稿里有没有语音转写来的内容。提交时告诉后端，好让评分对术语拼写宽容些
  // （识别错的不该算候选人说错）。草稿清空时由下面的 effect 复位。
  const [voiceOrigin, setVoiceOrigin] = useState(false);
  const socket = useRef<WebSocket | null>(null);
  const recorder = useRef<MediaRecorder | null>(null);
  const micStream = useRef<MediaStream | null>(null);
  const micTimer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const micAbort = useRef<AbortController | null>(null);
  // 纯语音模式：当前场次是否是语音、是否正在朗读、朗读结束后是否自动听下一轮
  const sessionModeRef = useRef<"text" | "voice">("text");
  const speakingRef = useRef(false);
  const speakRef = useRef<(text: string) => void>(() => {});
  const voiceContinue = useRef<() => void>(() => {});
  const startRecordingRef = useRef<() => void>(() => {});
  const pendingCommand = useRef<{
    action: Action;
    text: string;
    request_id: string;
    input_mode: InputMode;
  } | null>(null);
  const bottom = useRef<HTMLDivElement>(null);

  /** 释放麦克风。先摘掉回调再停，免得 teardown 反而触发一次转写。
   *  定义在 effect 之前——下面切换场次的 cleanup 要用它。 */
  const releaseMic = useCallback(() => {
    if (micTimer.current) {
      clearTimeout(micTimer.current);
      micTimer.current = null;
    }
    const active = recorder.current;
    recorder.current = null;
    if (active) {
      active.onstop = null;
      active.ondataavailable = null;
      if (active.state !== "inactive") active.stop();
    }
    // 不 stop 每一路轨道的话，系统的麦克风指示灯不会灭
    micStream.current?.getTracks().forEach((track) => track.stop());
    micStream.current = null;
  }, []);

  const refresh = useCallback(
    () =>
      api<SessionSummary[]>("/sessions")
        .then(setSessions)
        .catch((e) => setError(e.message)),
    [],
  );
  useEffect(() => {
    void refresh();
    // 手机上第一次打开时后端/隧道可能还没就绪。health 只成功请求一次的话，
    // 「生成摘要卡」会因为 health 为 null 永久变灰，而且不给任何原因。
    // 这里失败就每 5 秒重试；同时按钮不再把「还没拿到 health」当成未配置。
    let cancelled = false;
    let timer: ReturnType<typeof setTimeout>;
    const load = () => {
      api<Health>("/health")
        .then((value) => {
          if (!cancelled) setHealth(value);
        })
        .catch(() => {
          if (!cancelled) timer = setTimeout(load, 5000);
        });
    };
    load();
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [refresh]);
  useEffect(() => {
    setSession(null);
    setVisibleMessages(40);

    setError("");
    setProgress("");
    setView("chat");
    setPending(false);
    pendingCommand.current = null;
    if (!selected) {
      localStorage.removeItem("interview.session");
      return;
    }
    localStorage.setItem("interview.session", selected);
    let disposed = false;
    let timer: ReturnType<typeof setTimeout>;
    let ws: WebSocket;
    // 断线重连从 1 秒起翻倍，最多 30 秒；连上就重置。
    // 加一点随机抖动，避免多标签页在同一毫秒同时重连。
    let retryDelay = 1000;
    let lastSeq = -1;
    const acknowledge = () => {
      const command = pendingCommand.current;
      if (command?.action === "answer")
        setDraft((current) => (current === command.text ? "" : current));
      pendingCommand.current = null;
      setPending(false);
    };
    const open = () => {
      ws = connectSession(selected);
      socket.current = ws;
      ws.onopen = () => {
        retryDelay = 1000;   // 连上就重置退避，下一次断线重新从 1 秒开始
      };
      ws.onmessage = (event) => {
        if (disposed) return;
        const message = JSON.parse(event.data);
        if (message.type === "session.snapshot" && message.seq >= lastSeq) {
          lastSeq = message.seq;
          setSession(message.data);
          setConnected(true);
          if (
            pendingCommand.current &&
            message.data.requests.includes(pendingCommand.current.request_id)
          )
            acknowledge();
          if (!message.data.active_turn) {
            setProgress("");
            void refresh();
          }
        }
        if (message.type === "command.accepted") acknowledge();
        if (message.type === "reply.delta") {
          const chunk = String(message.data?.text ?? "");
          if (chunk) {
            setConnected(true);
            setSession((current) => mergeDelta(current, chunk));
          }
        }
        if (message.type === "command.error") {
          setError(message.data.message);
          setPending(false);
          pendingCommand.current = null;
        }
        if (message.type === "tool.started")
          setProgress(toolLabels[message.data.name] || "正在处理");
        if (message.type === "report.progress")
          setProgress(message.data.stage || "正在生成报告");
        if (message.type === "report.question") {
          const entry = message.data as {
            index: number;
            total: number;
            item: ScoredQuestion;
          };
          setLiveQuestions((previous) =>
            [...previous.filter((q) => q.index !== entry.index), entry].sort(
              (a, b) => a.index - b.index,
            ),
          );
        }
        if (message.type === "reply.completed" && sessionModeRef.current === "voice") {
          speakRef.current(message.data.text);
        }
        if (message.type === "report.completed") {
          setView("report");
          setLiveQuestions([]);
        }
      };
      ws.onclose = (event) => {
        if (disposed) return;
        setConnected(false);
        setPending(false);
        if (event.code === 1008 && event.reason === "unauthorized") {
          setAuth({ user: null, enabled: true });
          return;
        }
        if (event.code === 1008) {
          setError("无法连接此场次，请返回并新建面试。");
          return;
        }
        const delay = retryDelay + Math.floor(Math.random() * 400);
        retryDelay = nextRetryDelay(retryDelay);
        timer = setTimeout(open, delay);
      };
      ws.onerror = () => ws.close();
    };
    setConnected(false);
    open();
    return () => {
      disposed = true;
      clearTimeout(timer);
      ws?.close();
      socket.current = null;
      setConnected(false);
      // 切换场次或卸载时要停下录音并中止在途转写，
      // 否则转写结果会落进另一场次的输入框、麦克风也不会释放
      micAbort.current?.abort();
      releaseMic();
      setRecording(false);
      setTranscribing(false);
      if ("speechSynthesis" in window) window.speechSynthesis.cancel();
      speakingRef.current = false;
      setSpeaking(false);
    };
  }, [selected, refresh, releaseMic, auth?.user]);
  // 切换场次：先同步草稿归属，再加载新场次草稿。
  useEffect(() => {
    draftSession.current = selected;
  }, [selected]);
  // 输入时按场次写回 localStorage；空草稿直接移除，避免残留。
  useEffect(() => {
    const id = draftSession.current;
    if (!id) return;
    const key = draftKey(id);
    if (draft) localStorage.setItem(key, draft);
    else localStorage.removeItem(key);
  }, [draft]);
  useEffect(() => {
    setDraft(
      selected ? localStorage.getItem(draftKey(selected)) ?? "" : "",
    );
  }, [selected]);
  useEffect(() => {
    // 切场次时清掉上一场的逐题预览，避免串到新场次
    setLiveQuestions([]);
  }, [selected]);
  const lastMessageText = session?.messages.at(-1)?.text;
  useEffect(() => {
    bottom.current?.scrollIntoView({ behavior: "smooth" });
  }, [lastMessageText, view]);
  // 草稿空了就说明这一条已经交出去（或被清掉），来源标记跟着复位
  useEffect(() => {
    if (!draft) setVoiceOrigin(false);
  }, [draft]);
  useEffect(() => {
    sessionModeRef.current = session?.mode === "voice" ? "voice" : "text";
  }, [session?.mode]);
  useEffect(() => {
    let active = true;
    setAuthError("");
    me()
      .then((state) => {
        if (active) setAuth(state);
      })
      .catch((reason) => {
        if (active) {
          const message =
            reason instanceof Error ? reason.message : "无法检查登录状态，请稍后重试";
          setAuthError(
            /failed to fetch|networkerror|load failed/i.test(message)
              ? "无法连接后端服务，请检查服务是否已启动后重试"
              : message,
          );
        }
      });
    return () => {
      active = false;
    };
  }, [authAttempt]);
  useEffect(() => {
    // 登录前那次拉列表会 401，登录成功后要重新拉一遍
    if (auth && (!auth.enabled || auth.user)) void refresh();
  }, [auth, refresh]);

  const speak = useCallback((text: string) => {
    if (!("speechSynthesis" in window)) return;
    const clean = speechText(text);
    if (!clean) return;
    window.speechSynthesis.cancel();
    const utterance = new SpeechSynthesisUtterance(clean);
    utterance.lang = "zh-CN";
    const voice = chineseVoice();
    if (voice) utterance.voice = voice;
    utterance.rate = 1.0;
    utterance.onstart = () => {
      speakingRef.current = true;
      setSpeaking(true);
    };
    utterance.onend = () => {
      speakingRef.current = false;
      setSpeaking(false);
      voiceContinue.current();
    };
    utterance.onerror = () => {
      speakingRef.current = false;
      setSpeaking(false);
    };
    window.speechSynthesis.speak(utterance);
  }, []);
  useEffect(() => {
    speakRef.current = speak;
  }, [speak]);

  const send = useCallback((action: Action, textOverride?: string) => {
    if (socket.current?.readyState !== WebSocket.OPEN || pending) return false;
    const text = action === "answer" ? (textOverride ?? draft) : "";
    const inputMode: InputMode =
      action === "answer" && (voiceOrigin || textOverride !== undefined)
        ? "voice"
        : "text";
    const previous = pendingCommand.current;
    const command =
      previous?.action === action && previous.text === text
        ? previous
        : { action, text, request_id: crypto.randomUUID(), input_mode: inputMode };
    pendingCommand.current = command;
    setPending(true);
    setError("");
    socket.current.send(JSON.stringify(command));
    return true;
  }, [pending, draft, voiceOrigin]);
  const keepAndReport = () => {
    setShowEndDialog(false);
    send("finish");
  };
  const removeSession = async (id: string | null = selected) => {
    if (!id) return;
    setShowEndDialog(false);
    try {
      await deleteSession(id);
      localStorage.removeItem(draftKey(id));
      if (selected === id) {
        setSelected(null);
        setSession(null);
        setView("chat");
        setDraft("");
        setLiveQuestions([]);
        setMicNote("");
      }
      await refresh();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "删除失败，请重试");
    }
  };
  const deleteFromList = async (id: string, role: string) => {
    if (deletingId) return;
    if (!window.confirm(`删除「${role}」这场练习记录？删除后无法恢复。`)) return;
    setDeletingId(id);
    try {
      await removeSession(id);
    } finally {
      setDeletingId(null);
    }
  };
  const stopRecording = useCallback(() => {
    const active = recorder.current;
    if (active && active.state !== "inactive") active.stop();
  }, []);

  // 上传讲稿：服务端解析成纯文本，填进输入框——学生可以先改再开始追问。
  // 生成摘要卡：创建答辩/汇报场次后调用；失败要能重试，不能一直转圈。
  const loadSummaryCard = useCallback(async (session: Session) => {
    setSummaryBusy(true);
    setSummaryError(null);
    try {
      // 必须带请求体：api() 不传 body 时会发 GET，而生成摘要卡是 POST（405）。
      const result = await api<{ summary_card: SummaryCard }>(
        `/sessions/${session.id}/summary-card`,
        {},
        120_000,                                   // 生成摘要卡要调用模型
      );
      setSummaryCard(result.summary_card);
    } catch (reason) {
      setSummaryError(reason instanceof Error ? reason.message : "摘要卡生成失败");
    } finally {
      setSummaryBusy(false);
    }
  }, []);

  // 从摘要卡页面退回：删掉刚建的空场次，避免历史里留下一条没练过的记录。
  const cancelSummary = useCallback(async () => {
    if (!pendingSession) return;
    const session = pendingSession;
    setPendingSession(null);
    setSummaryCard(null);
    setSummaryError(null);
    try {
      await deleteSession(session.id);
      await refresh();
    } catch {
      // 删不掉不影响用户改讲稿重新开始
    }
  }, [pendingSession, refresh]);

  const importScript = useCallback(async (files: File[]) => {
    if (!files.length) return;
    setImporting(true);
    setScriptNote(null);
    try {
      const result = await apiUploadMany<{
        text: string;
        filename: string;
        files: { filename: string; chars: number }[];
        chars: number;
        truncated: boolean;
      }>("/import-script", files);
      setScript(result.text);
      const base = result.files?.[0]?.filename ?? result.filename;
      setScriptName(base.replace(/\.[^.]+$/, "").trim().slice(0, 120) || null);
      const label = files.length > 1 ? `${files.length} 个文件` : `《${result.filename}》`;
      setScriptNote({
        text:
          `已导入${label}，共 ${result.chars} 字` +
          (result.truncated ? "（超出 2 万字，已截断，请检查结尾）" : "") +
          "，可以先修改再开始",
        error: false,
      });
    } catch (reason) {
      setScriptNote({
        text: reason instanceof Error ? reason.message : "导入失败，请换一个文件",
        error: true,
      });
    } finally {
      setImporting(false);
    }
  }, []);

  // 拖拽上传：浏览器默认会把拖进页面的文件「打开」，表现为标签一直转圈。
  // 在讲稿区接住 drop，统一走和点按钮一样的导入流程。
  const dropScript = useCallback(
    (event: DragEvent) => {
      const file = event.dataTransfer.files?.[0];
      if (!file) return;
      event.preventDefault();
      void importScript([file]);
    },
    [importScript],
  );
  const allowScriptDrop = useCallback((event: DragEvent) => {
    if (event.dataTransfer.types.includes("Files")) event.preventDefault();
  }, []);

  const runTranscribe = useCallback(async (blob: Blob, mimeType: string) => {
    if (!selected) return;
    if (blob.size < 1024) {
      setMicNote("录得太短了，再说一次？");
      return;
    }
    setTranscribing(true);
    setMicNote("正在识别…");
    const controller = new AbortController();
    micAbort.current = controller;
    try {
      const text = await transcribe(selected, blob, mimeType, controller.signal);
      if (controller.signal.aborted) return;
      if (!text.trim()) {
        setMicNote("没有听清，请重试");
        return;
      }
      setMicNote("");
      setVoiceOrigin(true); // 这条草稿含语音转写内容，提交时带上标记
      if (sessionModeRef.current === "voice") {
        // 纯语音会话：转写完直接提交，不经过输入框确认
        const answer = text.trim();
        setDraft(answer);
        if (!send("answer", answer)) {
          setMicNote("连接还没就绪，请稍后再试");
        }
        return;
      }
      setDraft((current) => {
        const merged = current.trim()
          ? `${current.trimEnd()}\n${text.trim()}`
          : text.trim();
        return merged.slice(0, 12000); // maxLength 管不住 setState，超了服务端会拒
      });
    } catch (e) {
      if (!controller.signal.aborted) setError((e as Error).message);
    } finally {
      if (micAbort.current === controller) micAbort.current = null;
      setTranscribing(false);
    }
  }, [selected, send]);

  const startRecording = useCallback(async () => {
    if (!selected || recording || transcribing) return;
    // 纯语音模式下，点麦克风也等于打断正在朗读的面试官
    if ("speechSynthesis" in window) window.speechSynthesis.cancel();
    speakingRef.current = false;
    setSpeaking(false);
    setError("");
    setMicNote("");
    // 非安全上下文下 mediaDevices 直接不存在（用局域网 IP 访问时就是这样）
    if (!navigator.mediaDevices?.getUserMedia) {
      setError("这个地址打不开麦克风：浏览器要求安全上下文，请用 127.0.0.1 或 localhost 访问。");
      return;
    }
    let stream: MediaStream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    } catch (e) {
      setError(micErrorMessage(e));
      return;
    }
    micStream.current = stream;
    const mimeType =
      AUDIO_MIME_CANDIDATES.find((type) => MediaRecorder.isTypeSupported(type)) || "";
    const active = new MediaRecorder(stream, mimeType ? { mimeType } : undefined);
    const parts: Blob[] = [];
    active.ondataavailable = (event) => {
      if (event.data.size) parts.push(event.data);
    };
    active.onstop = () => {
      const type = active.mimeType || mimeType || "audio/webm";
      const blob = new Blob(parts, { type });
      releaseMic();
      setRecording(false);
      void runTranscribe(blob, type);
    };
    recorder.current = active;
    active.start();
    setRecording(true);
    micTimer.current = setTimeout(stopRecording, MAX_RECORD_MS);
  }, [selected, recording, transcribing, stopRecording, runTranscribe, releaseMic]);


  useEffect(() => {
    startRecordingRef.current = () => {
      void startRecording();
    };
  }, [startRecording]);

  useEffect(() => {
    // 朗读结束后自动开始听下一轮；失败或被打断时用户可以自己点麦克风
    voiceContinue.current = () => {
      if (sessionModeRef.current !== "voice") return;
      if (session?.active_turn || recording || transcribing) return;
      if (socket.current?.readyState !== WebSocket.OPEN) return;
      startRecordingRef.current();
    };
  }, [session?.active_turn, recording, transcribing]);

  useEffect(() => {
    if (scene !== "interview" || practiceMode !== "fixed" || fixedRoles !== null) return;
    api<{ roles: { role: string; count: number }[] }>("/fixed/options")
      .then((result) => setFixedRoles(result.roles))
      .catch(() => setFixedRoles([]));
  }, [scene, practiceMode, fixedRoles]);

  useEffect(() => {
    if (practiceMode !== "fixed" || !fixedRoles?.length) return;
    if (!fixedRoles.some((item) => item.role === role)) {
      setRole(fixedRoles[0].role);
    }
  }, [practiceMode, fixedRoles, role]);

  const create = async (event: React.FormEvent) => {
    event.preventDefault();
    setCreating(true);
    setError("");
    try {
      const s = await api<Session>("/sessions", {
        candidate,
        role: scene === "interview" ? role : scriptName || "答辩",
        background: "",
        pressure,
        mode,
        rounds,
        scene,
        script,
        practice_mode: scene === "interview" ? practiceMode : "free",
        fixed_count: fixedCount,
      });
      await refresh();
      if (scene !== "interview" && (s.units?.length ?? 0) > 0) {
        // 先让学生确认 AI 的理解，再进入追问；确认结果会成为下一场的检验点。
        setPendingSession(s);
        setSummaryCard(null);
        await loadSummaryCard(s);
        return;
      }
      setSelected(s.id);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setCreating(false);
    }
  };

  const confirmSummary = async (
    claims: SummaryEntry[],
    questions: SummaryEntry[],
  ) => {
    if (!pendingSession) return;
    setSummaryBusy(true);
    setError("");
    try {
      await apiPatch(`/sessions/${pendingSession.id}/summary-card`, {
        claims,
        open_questions: questions,
      });
      await api(`/sessions/${pendingSession.id}/summary-card/confirm`, {});
      const id = pendingSession.id;
      setPendingSession(null);
      setSummaryCard(null);
      setSelected(id);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "保存失败，请重试");
    } finally {
      setSummaryBusy(false);
    }
  };
  const busy = !!session?.active_turn;
  // 只渲染最近 visibleMessages 条；hiddenMessages 用于顶部「加载更早」按钮。
  const windowedMessages = session
    ? session.messages.slice(-visibleMessages)
    : [];
  const hiddenMessages = session
    ? Math.max(0, session.messages.length - visibleMessages)
    : 0;
  const askedCount = session
    ? session.messages.filter(
        (m) => m.role === "assistant" && m.status === "completed",
      ).length
    : 0;
  const examinerName =
    session?.scene === "defense"
      ? "答辩评委"
      : session?.scene === "presentation"
        ? "课程助教"
        : "面试官";
  const available = connected && !pending && !!health?.configured;
  const answered = !!session?.messages.some(
    (message) => message.role === "user" && message.status === "completed",
  );
  const fixedTotal =
    session?.practice_mode === "fixed"
      ? (session.fixed_questions?.length ?? session.rounds ?? 0)
      : 0;
  const fixedAnswered = session
    ? session.messages.filter(
        (message) => message.role === "user" && message.status === "completed",
      ).length
    : 0;
  const fixedDone = fixedTotal > 0 && fixedAnswered >= fixedTotal;

  if (auth === null) {
    if (authError) {
      return (
        <div className="login-page">
          <div className="login-card">
            <h1>暂时无法连接</h1>
            <p>{authError}</p>
            <button
              className="primary"
              onClick={() => setAuthAttempt((count) => count + 1)}
            >
              重试
            </button>
          </div>
        </div>
      );
    }
    return <div className="loading">正在检查登录状态…</div>;
  }
  if (auth.enabled && !auth.user) {
    return <LoginView onSuccess={(user) => setAuth({ user, enabled: true })} />;
  }

  return (
    <div className="app">
      <aside className="sidebar">
        <a
          className="brand"
          href="#"
          onClick={(e) => {
            e.preventDefault();
            setPage("session");
            setSelected(null);
          }}
        >
          <span className="brand-mark">i.</span>
          <div>
            答辩复盘<small>INTERDEFENSE STUDIO</small>
          </div>
        </a>
        <div className="sidebar-actions">
          <button
            className="new-session"
            onClick={() => {
              setPage("session");
              setSelected(null);
            }}
          >
            <span>＋</span> 新建练习
          </button>
          <button
            className="new-session"
            onClick={() => setPage(outline ? "outline" : "slides")}
          >
            <span>▦</span> 生成 PPT
          </button>
          <button
            className={`profile-link ${page === "video" ? "active" : ""}`}
            onClick={() => setPage("video")}
          >
            视频转笔记 <span>▶</span>
          </button>
          <button
            className={`profile-link ${page === "course" ? "active" : ""}`}
            onClick={() => setPage("course")}
          >
            课程转笔记 <span>▤</span>
          </button>
          <button
            className={`profile-link ${page === "ppthistory" ? "active" : ""}`}
            onClick={() => setPage("ppthistory")}
          >
            PPT 记录 <span>▦</span>
          </button>
          <button
            className={`profile-link ${page === "history" ? "active" : ""}`}
            onClick={() => setPage("history")}
          >
            练习记录 <span>{sessions.length}</span>
          </button>
          <button
            className={`profile-link ${page === "profile" ? "active" : ""}`}
            onClick={() => setPage("profile")}
          >
            成长画像 <span>↗</span>
          </button>
        </div>
        <div className="sidebar-foot">
          <span className="small-dot" /> 本地练习空间<p>认真练习，从容表达。</p>
          {auth?.user && (
            <button
              className="logout"
              onClick={() => {
                void logout();
                setAuth({ user: null, enabled: true });
              }}
            >
              退出登录（{auth.user.startsWith("guest:") ? "试用参与者" : auth.user}）
            </button>
          )}
        </div>
      </aside>
      <main>
        <header className="topbar">
          <span>
            练习 /{" "}
            <b>
              {page === "profile"
                ? "成长画像"
                : page === "history"
                  ? "练习记录"
                  : page === "slides"
                    ? "生成 PPT"
                    : page === "outline"
                      ? "大纲预览"
                      : page === "ppthistory"
                        ? "PPT 记录"
                        : page === "video"
                          ? "视频转笔记"
                          : page === "course"
                            ? "课程文档转笔记"
                            : page === "layouts"
                          ? "PPT 版式预览"
                  : selected
                  ? session?.scene === "defense"
                    ? "答辩"
                    : session?.scene === "presentation"
                      ? "课程汇报"
                      : "模拟面试"
                  : "新的开始"}
            </b>
          </span>
          <span className="topbar-right">
            <InstallButton />
            <span className="tag">
              {selected
                ? connected
                  ? "● 已连接"
                  : "○ 正在连接"
                : scene === "interview"
                  ? "技术岗位 · 中文面试"
                  : scene === "defense"
                    ? "答辩 · 陈述单元追问"
                    : "课程汇报 · 陈述单元追问"}
            </span>
          </span>
        </header>
        {error && (
          <div role="alert" className="alert">
            {error}
            <button aria-label="关闭错误提示" onClick={() => setError("")}>
              ×
            </button>
          </div>
        )}
        {health && !health.configured && (
          <div className="alert">
            尚未配置模型密钥。请在后端环境设置 ANTHROPIC_API_KEY 后重启服务。
          </div>
        )}
        {page === "video" ? (
          <VideoNotesView />
        ) : page === "course" ? (
          <CourseNotesView />
        ) : page === "ppthistory" ? (
          <SlideHistoryView
            onNew={() => {
              setOutline(null);
              setOutlineProjectId(null);
              setGalleryFrom("slides");
              setPage("slides");
              window.scrollTo({ top: 0 });
            }}
            onOpen={(project: SlideProject) => {
              setOutline(project.outline);
              setOutlineTheme(project.theme || "classic");
              setOutlineProjectId(project.id);
              savedOutlineRef.current = JSON.stringify({
                outline: project.outline,
                theme: project.theme || "classic",
              });
              setSlidesDraft({
                text: project.script || "",
                title: project.title || project.outline.title || "",
                structure: project.structure || "",
                theme: project.theme || "classic",
              });
              setPage("outline");
              window.scrollTo({ top: 0 });
            }}
          />
        ) : page === "layouts" ? (
          <LayoutGalleryView onBack={() => setPage(galleryFrom)} />
        ) : page === "outline" && outline ? (
          <OutlineView
            outline={outline}
            theme={outlineTheme}
            onChange={setOutline}
            onBack={() => setPage("slides")}
            onOpenLayouts={() => {
              setGalleryFrom("outline");
              setPage("layouts");
            }}
          />
        ) : page === "slides" ? (
          <SlidesView
            draft={slidesDraft}
            onDraftChange={setSlidesDraft}
            onOpenLayouts={() => {
              setGalleryFrom("slides");
              setPage("layouts");
            }}
            onOutline={(value, theme, projectId) => {
              setOutline(value);
              setOutlineTheme(theme);
              setOutlineProjectId(projectId ?? null);
              savedOutlineRef.current = JSON.stringify({ outline: value, theme });
              setPage("outline");
              window.scrollTo({ top: 0 });
            }}
          />
        ) : page === "history" ? (
          <HistoryView
            sessions={sessions}
            selected={selected}
            deletingId={deletingId}
            onOpen={(id) => {
              setPage("session");
              setSelected(id);
            }}
            onDelete={(id) => {
              const target = sessions.find((item) => item.id === id);
              if (target) void deleteFromList(id, target.role);
            }}
            onNew={() => {
              setPage("session");
              setSelected(null);
            }}
          />
        ) : page === "profile" ? (
          <ProfileView />
        ) : pendingSession ? (
          <SummaryCardView
            card={summaryCard}
            busy={summaryBusy}
            error={summaryError}
            onRetry={() => {
              if (pendingSession) void loadSummaryCard(pendingSession);
            }}
            onBack={() => void cancelSummary()}
            onConfirm={confirmSummary}
          />
        ) : !selected ? (
          <div className="setup">
            <div className="intro">
              <span className="eyebrow">
                A LITTLE PRACTICE. A LOT MORE CONFIDENCE.
              </span>
              <h1>
                让下一次答辩，
                <br />
                <em>更有底气。</em>
              </h1>
              <p>
                把讲稿交给评委视角的追问，一次一个问题。
                <br />
                在复盘里找到下一次要补的证据。
              </p>
              <div className="intro-features">
                <div>
                  <span>01</span>
                  <strong>锚定你的讲稿</strong>
                  <p>围绕陈述单元与论证展开</p>
                </div>
                <div>
                  <span>02</span>
                  <strong>追问式对话</strong>
                  <p>像评委一样追问证据与边界</p>
                </div>
                <div>
                  <span>03</span>
                  <strong>有依据的反馈</strong>
                  <p>每条评价都能回到讲稿原句</p>
                </div>
              </div>
              <div className="quote">
                “准备不是记住所有答案，
                <br />
                而是学会把自己的思考讲清楚。”
              </div>
            </div>
            <form className="setup-card" onSubmit={create}>
              <div className="card-heading">
                <span className="eyebrow">SET UP YOUR SESSION</span>
                <h2>准备好，开始一场练习</h2>
                <p>选一个场景，告诉我要练什么。</p>
              </div>
              <label>
                练习场景
                <select
                  value={scene}
                  onChange={(e) => {
                    const next = e.target.value as Scene;
                    setScene(next);
                    if (next !== "interview") setPracticeMode("free");
                  }}
                >
                  <option value="defense">答辩</option>
                  <option value="interview">求职面试</option>
                </select>
              </label>
              {scene === "interview" && (
                <label>
                  练习方式
                  <select
                    value={practiceMode}
                    onChange={(e) => setPracticeMode(e.target.value as "free" | "fixed")}
                  >
                    <option value="free">自由追问 — AI 根据回答继续提问</option>
                    <option value="fixed">固定题目 — 从题库按岗位抽题，不追问</option>
                  </select>
                </label>
              )}
              <label>
                怎么称呼你
                <input
                  required
                  maxLength={80}
                  value={candidate}
                  onChange={(e) => setCandidate(e.target.value)}
                  placeholder="输入你的名字或昵称"
                  autoComplete="given-name"
                />
              </label>
              {scene === "interview" && (
                <label>
                  目标岗位
                  {practiceMode === "fixed" ? (
                    <select
                      value={role}
                      onChange={(e) => setRole(e.target.value)}
                      disabled={!fixedRoles}
                    >
                      {fixedRoles === null ? (
                        <option value={role}>正在读取题库岗位…</option>
                      ) : fixedRoles.length === 0 ? (
                        <option value={role}>题库暂无可用岗位</option>
                      ) : fixedRoles.map((item) => (
                        <option key={item.role} value={item.role}>
                          {item.role}（{item.count} 题）
                        </option>
                      ))}
                    </select>
                  ) : (
                  <select value={role} onChange={(e) => setRole(e.target.value)}>
                    <option>AI / ML 工程师</option>
                    <option>数据科学家</option>
                    <option>AI Agent 开发</option>
                    <option>前端工程师</option>
                    <option>后端开发工程师</option>
                    <option>Android 工程师</option>
                    <option>iOS 工程师</option>
                    <option>DevOps 工程师</option>
                    <option>数据工程师</option>
                    <option>PHP 工程师</option>
                    <option>Node.js 工程师</option>
                    <option>算法工程师</option>
                    <option>产品经理</option>
                  </select>
                  )}
                </label>
              )}
              {scene !== "interview" && (
                <div
                  className="script-drop"
                  onDragOver={allowScriptDrop}
                  onDrop={dropScript}
                >
                  <div className="script-actions">
                    <label className={importing ? "file-button busy" : "file-button"}>
                      {importing ? "正在解析…" : "上传讲稿文件"}
                      <input
                        type="file"
                        multiple
                        accept=".docx,.pptx,.pdf,.txt,.md"
                        disabled={importing}
                        onChange={(e) => {
                          const files = Array.from(e.target.files ?? []);
                          if (files.length) void importScript(files);
                          e.target.value = ""; // 允许重复选同一批文件
                        }}
                      />
                    </label>
                    <span className="optional">
                      支持 .docx / .pptx / .pdf / .txt / .md，可多选（PPT 单个不超过 300 MB，其他格式不超过 100 MB）；也可以拖进来或直接粘贴
                    </span>
                  </div>
                  {scriptNote && (
                    <p className={scriptNote.error ? "script-note error" : "script-note"}>
                      {scriptNote.text}
                    </p>
                  )}
                  <label>
                    陈述讲稿 <span className="optional">建议 800 字以上</span>
                    <textarea
                      required
                      maxLength={20000}
                      value={script}
                      onChange={(e) => setScript(e.target.value)}
                      placeholder="粘贴答辩讲稿或课程汇报稿，或点上方上传 Word / PPT / 文本文件（也可以直接把文件拖进这个框）。系统会切成背景 / 方法 / 结果 / 创新 / 局限，追问会锚定到具体段落。"
                      rows={9}
                    />
                  </label>
                </div>
              )}
              {scene === "interview" && practiceMode === "free" && (
              <label>
                面试压力
                <select value={pressure} onChange={(e) => setPressure(e.target.value as Pressure)}>
                  <option value="温和">温和 — 适合练习，卡住时会给方向提示</option>
                  <option value="标准">标准 — 质疑数字和空话，但不逼问（默认）</option>
                  <option value="压力">压力面 — 连珠追问、质疑前提、不让喘</option>
                </select>
              </label>
              )}
              <label>
                {scene === "interview" && practiceMode === "fixed"
                  ? "题目数量"
                  : scene === "interview" ? "面试轮数" : "练习轮数"}
                {scene === "interview" && practiceMode === "fixed" ? (
                  <select
                    value={fixedCount}
                    onChange={(e) => setFixedCount(Number(e.target.value))}
                  >
                    <option value={5}>5 题 — 快速热身</option>
                    <option value={10}>10 题 — 标准</option>
                    <option value={15}>15 题 — 深入</option>
                    <option value={20}>20 题 — 完整一套</option>
                  </select>
                ) : (
                <select
                  value={rounds}
                  onChange={(e) => setRounds(Number(e.target.value))}
                >
                  <option value={10}>10 轮 — 快速练习</option>
                  <option value={15}>15 轮 — 标准（默认）</option>
                  <option value={20}>20 轮 — 深入</option>
                  <option value={30}>30 轮 — 完整面试</option>
                  <option value={50}>50 轮 — 长程压力测试</option>
                </select>
                )}
              </label>
              <div className="mode-select">
                <button
                  type="button"
                  className={`mode ${mode === "text" ? "active" : ""}`}
                  onClick={() => setMode("text")}
                >
                  <span className="mode-icon">Aa</span>
                  <div>
                    <strong>{scene === "interview" ? (practiceMode === "fixed" ? "文字答题" : "文字面试") : "文字练习"}</strong>
                    <small>按自己的节奏组织回答，支持多行输入</small>
                  </div>
                  {mode === "text" && <span className="mode-check">✓</span>}
                </button>
                <button
                  type="button"
                  className={`mode ${mode === "voice" ? "active" : ""}`}
                  onClick={() => setMode("voice")}
                  disabled={!health?.speech.asr}
                >
                  <span className="mode-icon">◉</span>
                  <div>
                    <strong>纯语音</strong>
                    <small>
                      {health?.speech.asr
                        ? (scene === "interview" ? (practiceMode === "fixed" ? "系统朗读题目" : "面试官朗读问题") : "评委朗读问题") + "，你直接说话回答"
                        : "本机未启用语音识别"}
                    </small>
                  </div>
                  {mode === "voice" && <span className="mode-check">✓</span>}
                </button>
              </div>
              <button
                className="primary start-button"
                disabled={
                  creating ||
                  // 只有明确知道「后端没配密钥」时才禁用；health 还没回来时允许尝试
                  health?.configured === false ||
                  (mode === "voice" && health?.speech.asr === false) ||
                  (scene !== "interview" && script.trim().length < 20) ||
                  (scene === "interview" && practiceMode === "fixed" &&
                    (!fixedRoles || fixedRoles.length === 0))
                }
              >
                {creating
                  ? "正在创建…"
                  : scene === "interview"
                    ? (practiceMode === "fixed" ? "开始固定练习" : "进入面试室")
                    : "生成摘要卡"}{" "}
                <span>↗</span>
              </button>
              <p className="form-note">
                {scene === "interview"
                  ? (practiceMode === "fixed"
                    ? "固定题目 · 答完统一评分出报告 · 问答自动保存到本机"
                    : "结束后生成报告 · 问答自动保存到本机")
                  : "先确认 AI 的理解，再进入追问 · 问答自动保存到本机"}
              </p>
            </form>
          </div>
        ) : !session ? (
          <div className="loading">正在恢复面试记录…</div>
        ) : (
          <div className="workspace">
            <div className="session-heading">
              <div>
                <span className="eyebrow">YOUR PRACTICE SESSION</span>
                <h1>{session.role}</h1>
                <p>
                  {session.candidate} <span>·</span> {formatDate(session.created_at)}{" "}
                  <span>·</span> {STATUS_LABELS[session.status]}
                  {session.scene && session.scene !== "interview" && (
                    <>
                      <span>·</span>
                      {session.scene === "defense" ? "答辩" : "课程汇报"}
                    </>
                  )}
                  {session.practice_mode === "fixed" && (
                    <>
                      <span>·</span> 固定题目
                    </>
                  )}
                  {session.rounds && (
                    <>
                      <span>·</span> 目标 {session.rounds} 题
                    </>
                  )}
                  {session.mode === "voice" && (
                    <span className="voice-tag">纯语音</span>
                  )}
                </p>
              </div>
              <div className="session-actions">
                {session.report && (
                  <div className="tabs">
                    <button
                      className={view === "chat" ? "active" : ""}
                      onClick={() => setView("chat")}
                    >
                      对话
                    </button>
                    <button
                      className={view === "report" ? "active" : ""}
                      onClick={() => setView("report")}
                    >
                      报告
                    </button>
                  </div>
                )}
                {session.status !== "completed" &&
                  session.messages.some((m) => m.role === "user") && (
                    <button
                      className="secondary"
                      disabled={busy || !available}
                      onClick={() => send("finish")}
                    >
                      结束并生成报告 ↗
                    </button>
                  )}
              </div>
            </div>
            {session.status === "scoring" && liveQuestions.length > 0 ? (
              <LiveReport questions={liveQuestions} progress={progress} />
            ) : view === "report" && session.report ? (
              <ReportView report={session.report} sessionId={session.id} scene={session.scene} />
            ) : (
              <div className="conversation">
                <div className="conversation-top">
                  <span>
                    <span className="small-dot" />{" "}
                    {session.scene === "defense"
                      ? "答辩评委"
                      : session.scene === "presentation"
                        ? "课程助教"
                        : "模拟面试官"}
                  </span>
                  <small>
                    第 {Math.min(askedCount, session.rounds ?? 15)} /{" "}
                    {session.rounds ?? 15} 题 · 一次一题
                  </small>
                </div>
                <div
                  className="messages"
                  aria-live="polite"
                  aria-relevant="additions text"
                >
                  {session.messages.length === 0 && (
                    <div className="welcome">
                      <div className="welcome-symbol">i.</div>
                      <h2>这里是你的练习时间。</h2>
                      <p>
                        {session.practice_mode === "fixed" ? (
                          <>
                            固定题目练习，共 {session.rounds ?? 10} 道题。
                            <br />
                            题目来自按岗位抽取的题库，一题一答，答完统一出报告。
                          </>
                        ) : session.scene && session.scene !== "interview" ? (
                          <>
                            讲稿已经提交。准备好后，
                            <br />
                            {session.scene === "defense" ? "评委" : "助教"}
                            会直接针对陈述单元提问。
                          </>
                        ) : (
                          <>
                            先从自我介绍开始。准备好后，
                            <br />
                            面试官会根据你的经历逐步提问。
                          </>
                        )}
                      </p>
                      <button
                        className="primary"
                        disabled={!available}
                        onClick={() => send("start")}
                      >
                        {session.practice_mode === "fixed"
                          ? "开始答题 →"
                          : session.scene && session.scene !== "interview"
                            ? "开始复盘 →"
                            : "开始面试 →"}
                      </button>
                    </div>
                  )}
                  {hiddenMessages > 0 && (
                    <button
                      className="secondary load-earlier"
                      onClick={() => setVisibleMessages((count) => count + 40)}
                    >
                      加载更早的 {Math.min(hiddenMessages, 40)} 条
                    </button>
                  )}
                  {windowedMessages.map((message) => (
                    <MessageRow
                      key={message.id}
                      message={message}
                      candidate={session.candidate}
                      examiner={examinerName}
                    />
                  ))}
                  {session.error && (
                    <div className="turn-error" role="status">
                      {session.error}
                      <button
                        className="secondary"
                        disabled={!available}
                        onClick={() => send("retry")}
                      >
                        重试本轮
                      </button>
                    </div>
                  )}
                  {session.status === "scoring" && (
                    <div className="scoring">
                      <span className="spinner" />
                      <div>
                        <strong>正在认真复盘你的回答</strong>
                        <p>
                          {progress || "解析问答、逐题评分、汇总建议，请稍候…"}
                        </p>
                      </div>
                    </div>
                  )}
                  <div ref={bottom} />
                </div>
                {session.status === "completed" ? (
                  <div className="finished">
                    本场面试已完成。
                    <button
                      className="primary"
                      onClick={() => setView("report")}
                    >
                      查看我的报告 ↗
                    </button>
                  </div>
                ) : session.mode === "voice" ? (
                  <div className="voice-panel">
                    <button
                      className={`voice-mic ${recording ? "recording" : speaking ? "speaking" : ""}`}
                      disabled={
                        transcribing ||
                        busy ||
                        fixedDone ||
                        (!recording && (!connected || !available))
                      }
                      onClick={() => {
                        if (recording) stopRecording();
                        else void startRecording();
                      }}
                    >
                      <span className="voice-mic-icon">
                        {recording ? "◼" : "◉"}
                      </span>
                      <strong>
                        {recording
                          ? "停止并提交"
                          : speaking
                            ? "打断并说话"
                            : "点击说话"}
                      </strong>
                      <small>纯语音{session.scene === "interview" ? "面试" : "练习"}</small>
                    </button>
                    <p className="voice-status">
                      {!connected
                        ? "正在连接…"
                        : fixedDone
                          ? "全部题目已答完，请点击「立即结束」生成报告"
                          : busy
                            ? `${examinerName}正在组织回答…`
                            : speaking
                              ? `${examinerName}正在说，点麦克风可以打断`
                              : transcribing
                                ? "正在识别…"
                                : recording
                                  ? "正在听…说完点一下停止"
                                  : "点一下开始说话，说完再点一下提交"}
                    </p>
                    <div className="voice-actions">
                      <button
                        className="secondary"
                        disabled={busy}
                        onClick={() => setShowEndDialog(true)}
                      >
                        立即结束
                      </button>
                    </div>
                  </div>
                ) : (
                  <div className="composer">
                    <textarea
                      aria-label="你的回答"
                      placeholder={
                        fixedDone
                          ? "全部题目已答完，请点击「结束并生成报告」"
                          : session.messages.length
                            ? "写下你的思考，不必急于给出完美答案…"
                            : `开始${session.scene === "interview" ? "面试" : "复盘"}后，在这里回答`
                      }
                      maxLength={12000}
                      value={draft}
                      onChange={(e) => setDraft(e.target.value)}
                      disabled={!session.messages.length || fixedDone}
                      onKeyDown={(e) => {
                        if (
                          (e.ctrlKey || e.metaKey) &&
                          e.key === "Enter" &&
                          !e.nativeEvent.isComposing &&
                          draft.trim() &&
                          available &&
                          !busy &&
                          !fixedDone
                        ) {
                          e.preventDefault();
                          send("answer");
                        }
                      }}
                    />
                    <div className="composer-bottom">
                      <span>
                        {busy
                          ? progress || `${examinerName}正在处理本轮…`
                          : recording
                            ? "正在录音…（最长 2 分钟，说完点「停止录音」）"
                            : transcribing
                              ? "正在识别…"
                              : micNote || "Ctrl / ⌘ + Enter 发送 · Enter 换行"}
                      </span>
                      {/* 包一层：.composer-bottom 是 space-between，直接加第三个子元素会把按钮拉散 */}
                      <div className="composer-actions">
                        {health?.speech.asr && (
                          <button
                            className={recording ? "secondary mic active" : "secondary mic"}
                            // 录音中不能被禁用，否则用户停不下来
                            disabled={
                              !connected ||
                              transcribing ||
                              fixedDone ||
                              !session.messages.length ||
                              (!recording && (busy || !available))
                            }
                            onClick={recording ? stopRecording : () => void startRecording()}
                          >
                            {recording ? "停止录音" : transcribing ? "识别中…" : "语音输入"}
                          </button>
                        )}
                        <button
                          className="secondary end-now"
                          disabled={!connected || busy || !session.messages.length}
                          onClick={() => setShowEndDialog(true)}
                        >
                          立即结束
                        </button>
                        {busy ? (
                          <button
                            className="secondary"
                            disabled={!available}
                            onClick={() => send("cancel")}
                          >
                            停止本轮
                          </button>
                        ) : (
                          <button
                            className="primary"
                            disabled={
                              !draft.trim() ||
                              !available ||
                              !session.messages.length ||
                              fixedDone
                            }
                            onClick={() => send("answer")}
                          >
                            发送回答 ↑
                          </button>
                        )}
                      </div>
                    </div>
                  </div>
                )}
              </div>
            )}
          </div>
        )}
        <footer>
          INTERDEFENSE STUDIO <span>每一场练习，都更接近理想的自己。</span>
        </footer>
      </main>
      {showEndDialog && session && (
        <EndDialog
          answered={answered}
          onKeep={keepAndReport}
          onDelete={() => void removeSession(selected)}
          onCancel={() => setShowEndDialog(false)}
        />
      )}
    </div>
  );
}
