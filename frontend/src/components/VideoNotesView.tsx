import { useCallback, useEffect, useRef, useState } from "react";

import {
  api,
  cancelVideoJob,
  getVideoAllEpisodes,
  getVideoCookieStatus,
  getVideoEpisode,
  getVideoJob,
  listVideoJobs,
  lookupVideoHistory,
  pauseVideoJob,
  resumeVideoJob,
  retryFailedVideoJob,
  startVideoCookieLogin,
  startVideoJob,
  type VideoCookieStatus,
  type VideoHistoryEntry,
  type VideoJob,
} from "../api";

type PlatformJob = VideoJob & {
  source_url?: string;
  platform?: string;
  parts?: string;
  language?: string;
  force_asr?: boolean;
  duplicate?: boolean;
};

type RecentJob = Pick<PlatformJob, "id" | "status" | "title" | "parts" | "platform">;

const LIVE_STATUSES = new Set(["uploading", "queued", "running", "paused"]);
const LAST_JOB_KEY = "interdefense.videoJobId";
const NO_EPISODES: NonNullable<VideoJob["episodes"]> = [];

function historyStatusLabel(status: string): string {
  switch (status) {
    case "done": return "已完成";
    case "running": return "处理中";
    case "queued": return "排队中";
    case "paused": return "已暂停";
    case "cancelled": return "已取消";
    case "error": return "失败";
    case "uploading": return "上传中";
    default: return status || "已提交";
  }
}

function formatPartRanges(parts: number[]): string {
  const sorted = Array.from(new Set(parts)).sort((a, b) => a - b);
  if (!sorted.length) return "";
  const ranges: string[] = [];
  let start = sorted[0];
  let prev = sorted[0];
  for (let index = 1; index < sorted.length; index += 1) {
    const value = sorted[index];
    if (value === prev + 1) {
      prev = value;
      continue;
    }
    ranges.push(start === prev ? `${start}` : `${start}-${prev}`);
    start = value;
    prev = value;
  }
  ranges.push(start === prev ? `${start}` : `${start}-${prev}`);
  return ranges.join("、");
}

function formatDuration(seconds: number): string {
  const value = Math.max(0, Math.round(seconds || 0));
  const minutes = Math.floor(value / 60);
  const secs = value % 60;
  const hours = Math.floor(minutes / 60);
  if (hours) return `${hours} 小时 ${minutes % 60} 分`;
  return minutes ? `${minutes} 分 ${secs} 秒` : `${secs} 秒`;
}

/** 视频转笔记：链接或本地视频 → 平台字幕 / Whisper 转写 → 文本模型整理成 Markdown。 */
export default function VideoNotesView() {
  const [mode, setMode] = useState<"url" | "file">("url");
  const [url, setUrl] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [language, setLanguage] = useState("zh");
  const [forceAsr, setForceAsr] = useState(false);
  const [parts, setParts] = useState("");
  const [cookiesBrowser, setCookiesBrowser] = useState("");
  const [cookiesFile, setCookiesFile] = useState<File | null>(null);
  const cookieInput = useRef<HTMLInputElement>(null);
  const clearManualCookies = useCallback(() => {
    setCookiesBrowser("");
    setCookiesFile(null);
    if (cookieInput.current) cookieInput.current.value = "";
  }, []);
  const [cookieStatus, setCookieStatus] = useState<VideoCookieStatus | null>(null);
  const [cookieStarting, setCookieStarting] = useState(false);
  const [douyinCookieStatus, setDouyinCookieStatus] = useState<VideoCookieStatus | null>(null);
  const [douyinCookieStarting, setDouyinCookieStarting] = useState(false);
  const [starting, setStarting] = useState(false);
  const [job, setJob] = useState<PlatformJob | null>(null);
  const [recent, setRecent] = useState<RecentJob[]>([]);
  const [historyError, setHistoryError] = useState(false);
  const [repeat, setRepeat] = useState(false);
  const [notes, setNotes] = useState("");
  const notesArea = useRef<HTMLTextAreaElement>(null);
  const [error, setError] = useState("");
  const [selectedPart, setSelectedPart] = useState<number | null>(null);
  const [episodeNotes, setEpisodeNotes] = useState<Record<number, string>>({});
  const [episodeLoading, setEpisodeLoading] = useState(false);
  const [downloadingAll, setDownloadingAll] = useState(false);
  const [historyMatch, setHistoryMatch] = useState<VideoHistoryEntry | null>(null);
  const [retryingFailed, setRetryingFailed] = useState(false);
  const submittedRef = useRef(false);
  const episodes = job?.episodes ?? NO_EPISODES;
  const hasEpisodes = episodes.length > 0;
  const failedEpisodes = episodes.filter((item) => item.status === "error");
  const failedParts = failedEpisodes.map((item) => item.part);
  const failedGroups = (() => {
    const groups = new Map<string, number[]>();
    for (const item of failedEpisodes) {
      const message = item.error || "未知错误";
      const existing = groups.get(message);
      if (existing) existing.push(item.part);
      else groups.set(message, [item.part]);
    }
    return Array.from(groups.entries()).map(([message, parts]) => ({ message, parts }));
  })();

  const showJob = useCallback((item: PlatformJob) => {
    window.localStorage.setItem(LAST_JOB_KEY, item.id);
    setError("");
    setRepeat(false);
    setJob(item);
    setNotes(item.notes || "");
    clearManualCookies();
    if (item.source_url) {
      setMode("url");
      setUrl(item.source_url);
      setParts(item.parts || "");
      setLanguage(item.language || "auto");
      setForceAsr(!!item.force_asr);
    }
  }, [clearManualCookies]);

  // 离开本页再回来时，任务仍在后端运行：优先恢复运行中的任务，否则恢复本机记住的上一次任务。
  useEffect(() => {
    let cancelled = false;
    const restore = async () => {
      let targetId = "";
      try {
        const { jobs } = await listVideoJobs();
        const active = jobs.find((item) => LIVE_STATUSES.has(item.status));
        if (active) targetId = active.id;
      } catch {
        // 旧版后端没有列表接口时，退回本机记住的上一次任务 id
      }
      if (!targetId) {
        targetId = window.localStorage.getItem(LAST_JOB_KEY) || "";
      }
      if (!targetId || cancelled || submittedRef.current) return;
      try {
        const restored = await getVideoJob(targetId);
        if (cancelled || submittedRef.current) return;
        showJob(restored);
      } catch {
        if (window.localStorage.getItem(LAST_JOB_KEY) === targetId) {
          window.localStorage.removeItem(LAST_JOB_KEY);
        }
      }
    };
    void restore();
    return () => {
      cancelled = true;
    };
  }, [showJob]);

  useEffect(() => {
    setSelectedPart(null);
    setEpisodeNotes({});
    setEpisodeLoading(false);
  }, [job?.id]);

  useEffect(() => {
    if (!job || !episodes.length) return;
    if (selectedPart !== null && episodes.some((item) => item.part === selectedPart)) {
      return;
    }
    const done = episodes.filter((item) => item.status === "done");
    setSelectedPart(done.length ? done[done.length - 1].part : episodes[0].part);
  }, [job, episodes, selectedPart]);

  useEffect(() => {
    if (!job || selectedPart === null) return;
    const episode = episodes.find((item) => item.part === selectedPart);
    if (!episode || episode.status !== "done") return;
    if (episodeNotes[selectedPart] !== undefined) return;
    let cancelled = false;
    setEpisodeLoading(true);
    void getVideoEpisode(job.id, selectedPart)
      .then((data) => {
        if (cancelled) return;
        setEpisodeNotes((prev) => ({ ...prev, [selectedPart]: data.notes || "" }));
      })
      .catch((reason) => {
        if (!cancelled) {
          setError(reason instanceof Error ? reason.message : "读取分集笔记失败");
        }
      })
      .finally(() => {
        if (!cancelled) setEpisodeLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [job, episodes, selectedPart, episodeNotes]);

  const jobId = job?.id;
  const jobStatus = job?.status;
  useEffect(() => {
    let active = true;
    void api<RecentJob[]>("/video-jobs?scope=platforms").then((items) => {
      if (!active) return;
      setRecent(items);
      setHistoryError(false);
    }).catch(() => {
      if (active) setHistoryError(true);
    });
    return () => { active = false; };
  }, [jobId, jobStatus]);

  const restore = async (id: string) => {
    submittedRef.current = true;
    try {
      const item: PlatformJob = await getVideoJob(id);
      showJob(item);
    } catch {
      setError("无法恢复该任务，可能已删除或服务已重启。");
    }
  };

  useEffect(() => {
    if (!jobId || !jobStatus || !LIVE_STATUSES.has(jobStatus)) return;
    let active = true;
    let failures = 0;
    let timer: number;
    const poll = async () => {
      try {
        const next = await getVideoJob(jobId);
        if (!active) return;
        failures = 0;
        setJob(next);
        if (!LIVE_STATUSES.has(next.status)) return;
      } catch {
        if (!active) return;
        if (++failures >= 3) {
          setError("连续三次无法读取进度，已停止查询。任务可能仍在运行，请刷新页面后查看历史记录。");
          setJob(null);
          return;
        }
      }
      timer = window.setTimeout(poll, 2500);
    };
    timer = window.setTimeout(poll, 2500);
    return () => {
      active = false;
      window.clearTimeout(timer);
    };
  }, [jobId, jobStatus]);

  useEffect(() => {
    void getVideoCookieStatus("bilibili").then(setCookieStatus).catch(() => undefined);
    void getVideoCookieStatus("douyin").then(setDouyinCookieStatus).catch(() => undefined);
  }, []);

  const cookieRunning = cookieStatus?.status === "running";
  useEffect(() => {
    if (!cookieRunning) return;
    const timer = window.setInterval(() => {
      void getVideoCookieStatus("bilibili").then(setCookieStatus).catch(() => undefined);
    }, 2000);
    return () => window.clearInterval(timer);
  }, [cookieRunning]);

  useEffect(() => {
    if (cookieStatus?.status === "done" && cookieStatus.saved) {
      // 扫码登录成功后，已保存的 Cookie 自动生效；清掉手动浏览器选择，避免它优先生效
      clearManualCookies();
    }
  }, [cookieStatus?.status, cookieStatus?.saved, clearManualCookies]);

  const douyinCookieRunning = douyinCookieStatus?.status === "running";
  useEffect(() => {
    if (!douyinCookieRunning) return;
    const timer = window.setInterval(() => {
      void getVideoCookieStatus("douyin").then(setDouyinCookieStatus).catch(() => undefined);
    }, 2000);
    return () => window.clearInterval(timer);
  }, [douyinCookieRunning]);

  useEffect(() => {
    if (douyinCookieStatus?.status === "done" && douyinCookieStatus.saved) {
      clearManualCookies();
    }
  }, [douyinCookieStatus?.status, douyinCookieStatus?.saved, clearManualCookies]);

  const startCookieLogin = async () => {
    if (cookieStarting || cookieRunning) return;
    setCookieStarting(true);
    setError("");
    try {
      setCookieStatus(await startVideoCookieLogin("bilibili"));
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "无法打开 B 站登录窗口");
    } finally {
      setCookieStarting(false);
    }
  };

  const startDouyinCookieLogin = async () => {
    if (douyinCookieStarting || douyinCookieRunning) return;
    setDouyinCookieStarting(true);
    setError("");
    try {
      setDouyinCookieStatus(await startVideoCookieLogin("douyin"));
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "无法打开抖音登录窗口");
    } finally {
      setDouyinCookieStarting(false);
    }
  };

  useEffect(() => {
    if (job?.status === "done") setNotes(job.notes || "");
    if (job?.status === "error") setError(job.error || job.message || "处理失败");
  }, [job?.status, job?.notes, job?.error, job?.message]);

  // URL 查重：输入停止后询问后端这个视频是否已经处理过
  useEffect(() => {
    if (mode !== "url") {
      setHistoryMatch(null);
      return;
    }
    const raw = url.trim();
    if (!/^https?:\/\//i.test(raw)) {
      setHistoryMatch(null);
      return;
    }
    let cancelled = false;
    const timer = window.setTimeout(() => {
      void lookupVideoHistory(raw)
        .then((data) => {
          if (cancelled) return;
          // 仅在当前任务还在运行中时排除它，避免刚提交就把自己报成「以前处理过」；
          // 任务结束后再次输入同一 URL 应能看到历史提示。
          const entry = data.found ? data.entry : null;
          const currentIsLive = Boolean(job?.id && job?.status && LIVE_STATUSES.has(job.status));
          const isCurrentLiveJob = currentIsLive && entry?.last_job_id === job?.id;
          setHistoryMatch(entry && !isCurrentLiveJob ? entry : null);
        })
        .catch(() => {
          if (!cancelled) setHistoryMatch(null);
        });
    }, 450);
    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, [mode, url, job?.id, job?.status]);

  const submit = async (event: React.FormEvent) => {
    event.preventDefault();
    if (starting) return;
    if (mode === "url" && !url.trim()) {
      setError("请填写视频链接");
      return;
    }
    if (mode === "file" && !file) {
      setError("请选择视频或音频文件");
      return;
    }
    submittedRef.current = true;
    setStarting(true);
    setError("");
    setJob(null);
    setNotes("");
    try {
      const form = new FormData();
      if (mode === "url") {
        form.append("url", url.trim());
        if (repeat) form.append("repeat", "true");
        if (parts.trim()) form.append("parts", parts.trim());
        if (cookiesBrowser) form.append("cookies_from_browser", cookiesBrowser);
        if (cookiesFile) form.append("cookies_file", cookiesFile);
      } else if (file) form.append("file", file);
      form.append("language", language);
      form.append("force_asr", forceAsr ? "true" : "false");
      const created = await startVideoJob(form);
      showJob(created);
    } catch (reason) {
      submittedRef.current = false;
      setError(reason instanceof Error ? reason.message : "提交失败");
    } finally {
      setStarting(false);
    }
  };

  const triggerDownload = (baseName: string, content: string) => {
    const safe = baseName.replace(/[\\/:*?"<>|]+/g, "_").slice(0, 80);
    const blob = new Blob([content || ""], { type: "text/markdown;charset=utf-8" });
    const link = URL.createObjectURL(blob);
    const anchor = document.createElement("a");
    anchor.href = link;
    anchor.download = `${safe}.md`;
    anchor.click();
    URL.revokeObjectURL(link);
  };

  const downloadNotes = () => {
    triggerDownload(job?.title || "视频笔记", notes);
  };

  const selectedEpisode =
    selectedPart !== null
      ? episodes.find((item) => item.part === selectedPart) ?? null
      : null;
  const selectedEpisodeText =
    selectedPart !== null ? episodeNotes[selectedPart] ?? "" : "";

  const updateEpisodeText = (value: string) => {
    if (selectedPart === null) return;
    setEpisodeNotes((prev) => ({ ...prev, [selectedPart]: value }));
  };

  const downloadEpisodeNotes = () => {
    if (!selectedEpisode) return;
    triggerDownload(
      `第${selectedEpisode.part}集_${selectedEpisode.title || "视频笔记"}`,
      selectedEpisodeText,
    );
  };

  const stripNoteHeader = (markdown: string): string => {
    const lines = markdown.split(/\r?\n/);
    while (
      lines.length
      && (lines[0].startsWith("# ") || !lines[0].trim()
        || (job?.platform !== "youtube" && lines[0].startsWith(">")))
    ) {
      lines.shift();
    }
    return lines.join("\n").trim();
  };

  const buildAllEpisodesMarkdown = (
    targetJob: PlatformJob,
    list: VideoJob["episodes"],
    notesMap: Record<number, string>,
  ): string => {
    const doneCount = list.filter((item) => item.status === "done").length;
    const lines = [
      `# ${targetJob.title || "视频笔记"}（共 ${list.length} 集）`,
      "",
      ...(targetJob.source_url ? [`> 来源：${targetJob.source_url}`] : []),
      `> 分集笔记汇总：已完成 ${doneCount}/${list.length} 集`,
      "",
    ];
    for (const item of list) {
      lines.push(`## 第 ${item.part} 集 · ${item.title || `第 ${item.part} 集`}`, "");
      if (item.status === "error") {
        lines.push(`> 处理失败：${item.error || "未知错误"}`, "");
      } else {
        lines.push(stripNoteHeader(notesMap[item.part] || ""), "");
      }
    }
    return lines.join("\n").trim() + "\n";
  };

  const exportAllEpisodes = async (copy = false) => {
    if (!job || !hasEpisodes || downloadingAll) return;
    setDownloadingAll(true);
    setError("");
    try {
      // 一次请求取回所有分集，避免逐集请求触发接口限流（429）
      const data = await getVideoAllEpisodes(job.id);
      const fetched: Record<number, string> = {};
      for (const item of data.episodes) {
        if (item.status === "done") fetched[item.part] = item.notes || "";
      }
      // 本页已经加载/编辑过的分集优先保留本地内容
      const notesMap: Record<number, string> = { ...fetched };
      for (const [part, text] of Object.entries(episodeNotes)) {
        notesMap[Number(part)] = text;
      }
      setEpisodeNotes((prev) => ({ ...fetched, ...prev }));
      const merged = buildAllEpisodesMarkdown(job, episodes, notesMap);
      if (copy) {
        try {
          await navigator.clipboard.writeText(merged);
        } catch {
          setError("浏览器未允许自动复制，请使用「下载全部」保存笔记。");
        }
      } else {
        triggerDownload(`${job.title || "视频笔记"}_全部`, merged);
      }
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "读取全部笔记失败");
    } finally {
      setDownloadingAll(false);
    }
  };

  const retryFailedEpisodes = async () => {
    if (!job || retryingFailed) return;
    setRetryingFailed(true);
    setError("");
    try {
      const retried = await retryFailedVideoJob(job.id);
      showJob(retried);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "重试失败分集失败");
    } finally {
      setRetryingFailed(false);
    }
  };

  const reset = () => {
    submittedRef.current = true;
    setRepeat(false);
    window.localStorage.removeItem(LAST_JOB_KEY);
    setJob(null);
    setNotes("");
    setError("");
    setSelectedPart(null);
    setEpisodeNotes({});
  };

  const copyNotes = async () => {
    try {
      await navigator.clipboard.writeText(notes || "");
      setError("");
    } catch {
      if (!notesArea.current) return;
      notesArea.current.focus();
      notesArea.current.select();
      setError("浏览器未允许自动复制。已选中全文，请按 Ctrl+C 或 ⌘C 复制。");
    }
  };

  const removeJob = async (id: string) => {
    if (!window.confirm("删除这条任务及其本地笔记？")) return;
    try {
      const response = await fetch("/api/video-jobs/" + id, { method: "DELETE" });
      if (!response.ok) throw new Error();
      if (historyMatch?.last_job_id === id) setHistoryMatch(null);
      if (jobId === id) reset();
      setRecent((items) => items.filter((item) => item.id !== id));
    } catch {
      setError("无法删除该记录，请确认任务已经结束。");
    }
  };

  const prepareRetry = () => {
    if (!job?.source_url) return;
    setMode("url");
    setUrl(job.source_url);
    setParts(failedParts.join(",") || job.parts || "");
    setLanguage(job.language || "auto");
    setForceAsr(!!job.force_asr);
    reset();
    setRepeat(true);
  };

  const stopJob = async () => {
    if (!job || !LIVE_STATUSES.has(job.status)) return;
    try {
      setJob(await cancelVideoJob(job.id));
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "停止任务失败");
    }
  };

  const pauseJob = async () => {
    if (!job) return;
    try {
      setJob(await pauseVideoJob(job.id));
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "暂停任务失败");
    }
  };

  const resumeJob = async () => {
    if (!job) return;
    try {
      setJob(await resumeVideoJob(job.id));
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "继续任务失败");
    }
  };

  const busy = starting || (job !== null && LIVE_STATUSES.has(job.status));

  return (
    <div className="slides-page video-page">
      <div className="slides-head">
        <div>
          <span className="eyebrow">VIDEO TO NOTES</span>
          <h2>视频转学习笔记</h2>
          <p>
            粘贴课程视频链接或上传本地视频：优先使用平台字幕，没有字幕再用 Whisper 转写，
            最后用文本模型整理成带时间点的 Markdown 笔记。
          </p>
        </div>
      </div>

      <section className="slides-section">
        <div className="video-tabs">
          <button
            type="button"
            className={mode === "url" ? "active" : ""}
            onClick={() => setMode("url")}
            disabled={busy}
          >
            视频链接
          </button>
          <button
            type="button"
            className={mode === "file" ? "active" : ""}
            onClick={() => { setMode("file"); clearManualCookies(); setRepeat(false); }}
            disabled={busy}
          >
            上传视频 / 音频
          </button>
        </div>

        <form onSubmit={submit}>
          {mode === "url" ? (
            <>
              <label>
                视频链接
                <input
                  value={url}
                  onChange={(e) => {
                    submittedRef.current = true;
                    setUrl(e.target.value);
                    clearManualCookies();
                    setRepeat(false);
                  }}
                  placeholder="B 站、YouTube 或 TikTok 视频链接"
                  disabled={busy}
                />
                <span className="optional">
                  YouTube 支持单视频和播放列表，TikTok 支持单条视频和分享短链。外语视频可将转写语言改为自动检测。
                </span>
              </label>
              {historyMatch && (
                <div className="video-duplicate-hint" role="status">
                  <strong>这个视频之前处理过</strong>
                  <p>
                    {historyMatch.title || "历史任务"}
                    {historyMatch.parts ? ` · 分P：${historyMatch.parts}` : ""}
                    {` · 状态：${historyStatusLabel(historyMatch.status)}`}
                    {historyMatch.total_parts > 0
                      ? ` · 已完成 ${historyMatch.done_parts}/${historyMatch.total_parts} 集`
                      : ""}
                    {historyMatch.updated_at
                      ? ` · 最近：${historyMatch.updated_at.replace("T", " ").slice(0, 16)}`
                      : ""}
                  </p>
                  <small>
                    可填写缺失集数补跑。YouTube 和 TikTok 的相同任务会先打开已有记录，可再选择重新整理。
                  </small>
                </div>
              )}
              <label>
                分集范围 <span className="optional">B 站分 P 选填，YouTube 纯列表必填。带列表的单视频留空只处理当前集。每集单独生成笔记，B 站优先处理有字幕的分集。</span>
                <input
                  value={parts}
                  onChange={(e) => setParts(e.target.value)}
                  placeholder="例如 1-3 或 1,3,5-7"
                  disabled={busy}
                />
              </label>
              <div className="video-options">
                <label>
                  读取本机浏览器 Cookie <span className="optional">选填</span>
                  <select
                    value={cookiesBrowser}
                    onChange={(e) => setCookiesBrowser(e.target.value)}
                    disabled={busy}
                  >
                    <option value="">不使用</option>
                    <option value="edge">Microsoft Edge</option>
                    <option value="chrome">Chrome</option>
                    <option value="firefox">Firefox</option>
                  </select>
                </label>
                <label>
                  或上传 cookies.txt <span className="optional">选填</span>
                  <input
                    type="file"
                    ref={cookieInput}
                    accept=".txt"
                    onChange={(e) => setCookiesFile(e.target.files?.[0] ?? null)}
                    disabled={busy}
                  />
                </label>
              </div>
              <span className="optional">
                手动方式（高级）：用 B 站扫码登录后请保持下面两项为「不使用 / 未选择」，
                已保存的 Cookie 会自动生效；如果手动选了浏览器，读取前必须完全关闭那个浏览器（含后台进程），
                不要选正在打开本页面的浏览器。
              </span>
              <div className="cookie-login">
                <div className="cookie-login-head">
                  <div>
                    <strong>B 站扫码登录（推荐）</strong>
                    <small>
                      {cookieStatus?.saved
                        ? `已保存 Cookie（${(cookieStatus.saved_at || "").replace("T", " ").slice(0, 16)}）`
                        : "尚未保存 B 站 Cookie"}
                    </small>
                  </div>
                  <button
                    type="button"
                    className="secondary"
                    onClick={() => void startCookieLogin()}
                    disabled={busy || cookieStarting || cookieRunning}
                  >
                    {cookieRunning || cookieStarting ? "等待扫码登录…" : "扫码登录 B 站"}
                  </button>
                </div>
                <p className="optional">
                  点击后会在这台电脑弹出一个浏览器窗口，用 B 站 App 扫码登录；成功后自动保存 Cookie，
                  之后提交 B 站链接会自动使用它，不用再选浏览器或上传文件。
                  {cookieStatus?.message ? ` 当前：${cookieStatus.message}` : ""}
                </p>
              </div>
              <div className="cookie-login">
                <div className="cookie-login-head">
                  <div>
                    <strong>抖音扫码登录（可选）</strong>
                    <small>
                      {douyinCookieStatus?.saved
                        ? `已保存 Cookie（${(douyinCookieStatus.saved_at || "").replace("T", " ").slice(0, 16)}）`
                        : "尚未保存抖音 Cookie"}
                    </small>
                  </div>
                  <button
                    type="button"
                    className="secondary"
                    onClick={() => void startDouyinCookieLogin()}
                    disabled={busy || douyinCookieStarting || douyinCookieRunning}
                  >
                    {douyinCookieRunning || douyinCookieStarting ? "等待扫码登录…" : "扫码登录抖音"}
                  </button>
                </div>
                <p className="optional">
                  点击后会在这台电脑弹出浏览器窗口，在页面中打开登录并用抖音 App 扫码；成功后自动保存 Cookie，
                  之后提交抖音链接会自动使用它。
                  {douyinCookieStatus?.message ? ` 当前：${douyinCookieStatus.message}` : ""}
                </p>
              </div>
            </>
          ) : (
            <label>
              本地视频 / 音频文件
              <input
                type="file"
                accept="video/*,audio/*,.mp4,.mkv,.webm,.mov,.mp3,.m4a,.wav,.flac"
                onChange={(e) => setFile(e.target.files?.[0] ?? null)}
                disabled={busy}
              />
              <span className="optional">支持 MP4 / MKV / WebM / MP3 / M4A / WAV 等，最大 500 MB。</span>
            </label>
          )}

          <div className="video-options">
            <label>
              语言
              <select
                value={language}
                onChange={(e) => setLanguage(e.target.value)}
                disabled={busy}
              >
                <option value="zh">中文</option>
                <option value="auto">自动检测</option>
                <option value="en">英文</option>
              </select>
            </label>
            <label className="video-check">
              <input
                type="checkbox"
                checked={forceAsr}
                onChange={(e) => setForceAsr(e.target.checked)}
                disabled={busy}
              />
              <span>忽略平台字幕，强制用 Whisper 重新转写（较慢）</span>
            </label>
          </div>

          <button
            className="primary start-button"
            type="submit"
            disabled={busy || (mode === "url" ? !url.trim() : !file)}
          >
            {starting
              ? "正在提交…"
              : job?.status === "paused"
                ? "已暂停"
                : busy
                  ? "正在整理…"
                  : repeat ? "重新整理笔记" : "开始整理笔记"}
          </button>
        </form>

        {busy && job?.status !== "paused" && (
          <div className="video-progress" role="status">
            <span className="spinner-dot" />
            <div style={{ flex: 1 }}>
              <strong>{job?.stage || "准备中"}</strong>
              <p>{job?.message || "正在上传并提交任务…"}</p>
              <small>
                可以离开本页去练习或处理别的事，任务会在后台继续；长任务可以点「暂停任务」释放资源，返回本页会自动恢复进度。
              </small>
            </div>
            {job && (
              <div className="video-progress-actions">
                <button type="button" className="secondary" onClick={() => void pauseJob()}>
                  暂停任务
                </button>
                <button type="button" className="secondary" onClick={() => void stopJob()}>
                  停止任务
                </button>
              </div>
            )}
          </div>
        )}

        {job?.status === "paused" && (
          <div className="video-progress" role="status">
            <div style={{ flex: 1 }}>
              <strong>任务已暂停</strong>
              <p>{job.message || "点击「继续任务」从暂停处恢复。"}</p>
              <small>
                暂停期间不会继续下载、转写或调用模型；已经下载的音频和完成的进度会保留，
                离开本页后回来仍可以继续。
              </small>
            </div>
            <div className="video-progress-actions">
              <button type="button" className="secondary" onClick={() => void resumeJob()}>
                继续任务
              </button>
              <button type="button" className="secondary" onClick={() => void stopJob()}>
                停止任务
              </button>
            </div>
          </div>
        )}

        {job?.status === "cancelled" && (
          <div className="video-progress" role="status">
            <div>
              <strong>任务已取消</strong>
              <p>可以修改链接或分 P 范围后重新提交。</p>
            </div>
            <button type="button" className="secondary" onClick={reset}>重新开始</button>
          </div>
        )}

        {error && <p className="script-note error">{error}</p>}
        {job?.duplicate && <p role="status">发现相同任务，已打开已有记录。</p>}
        {!busy && job?.source_url && (job.duplicate || failedParts.length > 0 || job.status === "error") && (
          <button type="button" className="secondary" onClick={prepareRetry}>
            {failedParts.length > 0 ? "填入失败集数" : "填入链接重新整理"}
          </button>
        )}

        {job?.subtitle_plan && job.subtitle_plan.total > 1 && (
          <div className="video-subtitle-plan" role="status">
            <strong>
              分P字幕检测：有字幕 {job.subtitle_plan.with_subtitle} 集，需语音转写 {job.subtitle_plan.without_subtitle} 集
              {job.subtitle_plan.unknown > 0 ? `，检测失败 ${job.subtitle_plan.unknown} 集` : ""}
            </strong>
            {job.subtitle_plan.without_subtitle_parts.length > 0 ? (
              <p>
                需语音转写的分P：{formatPartRanges(job.subtitle_plan.without_subtitle_parts)}
                （已排在最后处理，可以先拿有字幕分集的笔记）
              </p>
            ) : (
              <p>所有分P都检测到平台字幕，将直接快速处理。</p>
            )}
            {job.subtitle_plan.unknown_parts.length > 0 && (
              <small>
                检测失败的分P：{formatPartRanges(job.subtitle_plan.unknown_parts)}
                ，处理到这些分集时会再次尝试获取字幕或转写。
              </small>
            )}
          </div>
        )}

        {job && hasEpisodes && (
          <div className="video-result video-episodes">
            <div className="video-result-head">
              <div>
                <strong>
                  分集笔记（已完成 {episodes.filter((item) => item.status === "done").length}/{episodes.length} 集）
                </strong>
                <small>
                  每一集单独生成，暂停、停止或离开页面后，已完成的分集仍可单独查看和下载。
                </small>
              </div>
              <div className="video-result-actions">
                {failedEpisodes.length > 0 && job.can_retry_failed && (
                  <button
                    type="button"
                    className="secondary"
                    onClick={() => void retryFailedEpisodes()}
                    disabled={retryingFailed}
                  >
                    {retryingFailed ? "正在重试…" : `重试失败分集（${failedEpisodes.length} 集）`}
                  </button>
                )}
                {selectedEpisode?.status === "done" && (
                  <button
                    type="button"
                    className="secondary"
                    onClick={downloadEpisodeNotes}
                    disabled={
                      episodeLoading
                      && selectedPart !== null
                      && episodeNotes[selectedPart] === undefined
                    }
                  >
                    下载本集 .md
                  </button>
                )}
                {job.platform === "youtube" && (
                  <button
                    type="button"
                    className="secondary"
                    onClick={() => void exportAllEpisodes(true)}
                    disabled={downloadingAll || !episodes.some((item) => item.status === "done")}
                  >
                    复制全部 Markdown
                  </button>
                )}
                <button
                  type="button"
                  className="secondary"
                  onClick={() => void exportAllEpisodes()}
                  disabled={
                    downloadingAll
                    || !episodes.some((item) => item.status === "done")
                  }
                >
                  {downloadingAll ? "正在打包…" : "下载全部 .md"}
                </button>
              </div>
            </div>
            {failedEpisodes.length > 0 && (
              <div className="video-failed-summary" role="status">
                <strong>
                  有 {failedEpisodes.length} 集处理失败：第 {formatPartRanges(failedParts)} 集
                </strong>
                {failedGroups.map((group) => (
                  <p key={group.message}>
                    第 {formatPartRanges(group.parts)} 集：{group.message}
                  </p>
                ))}
                <small>
                  {job.can_retry_failed
                    ? "已完成的分集不受影响；可以点击「重试失败分集」只重跑这些集。"
                    : "当前任务无法自动重试失败分集，请重新提交。"}
                </small>
              </div>
            )}
            <div className="video-episode-tabs">
              {episodes.map((item) => (
                <button
                  key={item.part}
                  type="button"
                  className={`episode-tab ${item.part === selectedPart ? "active" : ""} ${
                    item.status === "error" ? "error" : ""
                  }`}
                  onClick={() => setSelectedPart(item.part)}
                >
                  第 {item.part} 集{item.status === "error" ? "（失败）" : ""}
                </button>
              ))}
            </div>
            {selectedEpisode?.status === "error" ? (
              <p className="script-note error">
                第 {selectedEpisode.part} 集处理失败：{selectedEpisode.error || "未知错误"}
              </p>
            ) : selectedEpisode ? (
              <>
                <p className="script-note">
                  {selectedEpisode.title}
                  {selectedEpisode.duration
                    ? ` · 时长 ${formatDuration(selectedEpisode.duration)}`
                    : ""}
                  {selectedEpisode.transcript_kind ? ` · ${selectedEpisode.transcript_kind}` : ""}
                </p>
                {episodeLoading && episodeNotes[selectedEpisode.part] === undefined ? (
                  <p className="script-note">正在读取第 {selectedEpisode.part} 集笔记…</p>
                ) : (
                  <textarea
                    value={selectedEpisodeText}
                    onChange={(e) => updateEpisodeText(e.target.value)}
                    rows={18}
                    spellCheck={false}
                  />
                )}
                <p className="script-note">
                  修改仅保留在当前页面；下载前请确认内容。下载的文件名会带集数，方便单独使用。
                </p>
              </>
            ) : (
              <p className="script-note">等待分集完成…</p>
            )}
          </div>
        )}

        {job?.status === "done" && !hasEpisodes && (
          <div className="video-result">
            <div className="video-result-head">
              <div>
                <strong>{job.title || "视频笔记"}</strong>
                <small>
                  {job.duration ? `时长 ${formatDuration(job.duration)} · ` : ""}
                  {job.transcript_kind || "转写完成"}
                </small>
              </div>
              <div className="video-result-actions">
                <button type="button" className="secondary" onClick={() => void copyNotes()}>
                  复制 Markdown
                </button>
                <button type="button" className="secondary" onClick={downloadNotes}>
                  下载 .md
                </button>
                <button type="button" className="secondary" onClick={reset}>
                  再整理一个
                </button>
              </div>
            </div>
            <textarea
              ref={notesArea}
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
              rows={18}
              spellCheck={false}
            />
            <p className="script-note">
              笔记可以继续手动修改；下载后也可用于后续「从文档生成题目」。
            </p>
          </div>
        )}
        {historyError && <p role="status">暂时无法读取任务记录，请稍后刷新。</p>}
        {recent.length > 0 && (
          <details>
            <summary>最近的 YouTube / TikTok 任务（{recent.length}）</summary>
            {recent.map((item) => (
              <div key={item.id} className="video-result-actions">
                <button type="button" disabled={busy} className="secondary"
                  onClick={() => void restore(item.id)}>
                  {item.platform === "youtube" ? "YouTube" : "TikTok"} · {item.title}
                  {item.parts ? " · " + item.parts : ""}
                  （{historyStatusLabel(item.status)}）
                </button>
                {!LIVE_STATUSES.has(item.status) && (
                  <button type="button" disabled={busy} className="secondary"
                    onClick={() => void removeJob(item.id)}>删除</button>
                )}
              </div>
            ))}
          </details>
        )}
      </section>
    </div>
  );
}
