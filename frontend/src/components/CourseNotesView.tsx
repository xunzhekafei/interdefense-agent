import { useEffect, useState } from "react";

import {
  cancelCourseJob,
  getCourseAllLessons,
  getCourseCookieStatus,
  getCourseJob,
  getCourseLesson,
  pauseCourseJob,
  resumeCourseJob,
  retryFailedCourseJob,
  startCourseCookieLogin,
  startCourseJob,
  type CourseCookieStatus,
  type CourseJob,
  type CourseLesson,
} from "../api";

const LIVE_STATUSES = new Set(["queued", "running", "paused"]);
const LAST_JOB_KEY = "interdefense.courseJobId";
const NO_LESSONS: CourseLesson[] = [];

function stripLessonHeader(markdown: string): string {
  const lines = markdown.split(/\r?\n/);
  while (lines.length && (lines[0].startsWith("# ") || lines[0].startsWith(">") || !lines[0].trim())) {
    lines.shift();
  }
  return lines.join("\n").trim();
}

function skippedText(skipped: Record<string, number>): string {
  const labels: Record<string, string> = {
    video: "视频",
    discussion: "讨论",
    other: "其他/附件",
  };
  const parts = Object.entries(skipped || {})
    .filter(([, count]) => count > 0)
    .map(([key, count]) => `${labels[key] || key} ${count}`);
  return parts.join("、");
}

function sanitizeFilename(name: string): string {
  return (name || "课程笔记").replace(/[\\/:*?"<>|]+/g, "_").slice(0, 80);
}

/** 中国大学MOOC 课程文档 → 按小节合并的学习笔记。 */
export default function CourseNotesView() {
  const [url, setUrl] = useState("");
  const [cookiesFile, setCookiesFile] = useState<File | null>(null);
  const [cookieStatus, setCookieStatus] = useState<CourseCookieStatus | null>(null);
  const [cookieStarting, setCookieStarting] = useState(false);
  const [starting, setStarting] = useState(false);
  const [job, setJob] = useState<CourseJob | null>(null);
  const [selectedIndex, setSelectedIndex] = useState<number | null>(null);
  const [lessonNotes, setLessonNotes] = useState<Record<number, string>>({});
  const [lessonLoading, setLessonLoading] = useState(false);
  const [downloadingAll, setDownloadingAll] = useState(false);
  const [retryingFailed, setRetryingFailed] = useState(false);
  const [error, setError] = useState("");

  const lessons = job?.lessons ?? NO_LESSONS;
  const hasLessons = lessons.length > 0;
  const doneLessons = lessons.filter((item) => item.status === "done");
  const failedLessons = lessons.filter((item) => item.status === "error");

  useEffect(() => {
    const savedId = window.localStorage.getItem(LAST_JOB_KEY);
    if (!savedId) return;
    let cancelled = false;
    void getCourseJob(savedId)
      .then((restored) => {
        if (!cancelled) setJob(restored);
      })
      .catch(() => {
        if (window.localStorage.getItem(LAST_JOB_KEY) === savedId) {
          window.localStorage.removeItem(LAST_JOB_KEY);
        }
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const jobId = job?.id;
  const jobStatus = job?.status;
  useEffect(() => {
    if (!jobId || !jobStatus || !LIVE_STATUSES.has(jobStatus)) return;
    const timer = window.setInterval(() => {
      void getCourseJob(jobId)
        .then((next) => setJob(next))
        .catch(() => undefined);
    }, 2500);
    return () => window.clearInterval(timer);
  }, [jobId, jobStatus]);

  useEffect(() => {
    void getCourseCookieStatus().then(setCookieStatus).catch(() => undefined);
  }, []);

  const cookieRunning = cookieStatus?.status === "running";
  useEffect(() => {
    if (!cookieRunning) return;
    const timer = window.setInterval(() => {
      void getCourseCookieStatus().then(setCookieStatus).catch(() => undefined);
    }, 2000);
    return () => window.clearInterval(timer);
  }, [cookieRunning]);

  useEffect(() => {
    if (!job || !lessons.length) return;
    if (selectedIndex !== null && lessons.some((item) => item.index === selectedIndex)) return;
    const done = lessons.filter((item) => item.status === "done");
    const fallback = done.length ? done[done.length - 1] : lessons.find((item) => item.status === "error");
    if (fallback) setSelectedIndex(fallback.index);
  }, [job, lessons, selectedIndex]);

  useEffect(() => {
    if (!job || selectedIndex === null) return;
    const lesson = lessons.find((item) => item.index === selectedIndex);
    if (!lesson || lesson.status !== "done") return;
    if (lessonNotes[selectedIndex] !== undefined) return;
    let cancelled = false;
    setLessonLoading(true);
    void getCourseLesson(job.id, selectedIndex)
      .then((data) => {
        if (!cancelled) setLessonNotes((prev) => ({ ...prev, [selectedIndex]: data.notes || "" }));
      })
      .catch((reason) => {
        if (!cancelled) setError(reason instanceof Error ? reason.message : "读取小节笔记失败");
      })
      .finally(() => {
        if (!cancelled) setLessonLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [job, lessons, selectedIndex, lessonNotes]);

  useEffect(() => {
    if (job?.status === "error") setError(job.error || job.message || "处理失败");
  }, [job?.status, job?.error, job?.message]);

  const startCookieLogin = async () => {
    if (cookieStarting || cookieRunning) return;
    setCookieStarting(true);
    setError("");
    try {
      const status = await startCourseCookieLogin(url.trim());
      setCookieStatus(status);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "无法打开登录窗口");
    } finally {
      setCookieStarting(false);
    }
  };

  const submit = async (event: React.FormEvent) => {
    event.preventDefault();
    if (starting || !url.trim()) {
      if (!url.trim()) setError("请填写中国大学MOOC课程链接");
      return;
    }
    setStarting(true);
    setError("");
    setJob(null);
    setSelectedIndex(null);
    setLessonNotes({});
    try {
      const form = new FormData();
      form.append("url", url.trim());
      if (cookiesFile) form.append("cookies_file", cookiesFile);
      const created = await startCourseJob(form);
      window.localStorage.setItem(LAST_JOB_KEY, created.id);
      setJob(created);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "提交课程任务失败");
    } finally {
      setStarting(false);
    }
  };

  const retryFailedLessons = async () => {
    if (!job || retryingFailed) return;
    setRetryingFailed(true);
    setError("");
    try {
      const retried = await retryFailedCourseJob(job.id);
      window.localStorage.setItem(LAST_JOB_KEY, retried.id);
      setSelectedIndex(null);
      setLessonNotes({});
      setJob(retried);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "重试失败小节失败");
    } finally {
      setRetryingFailed(false);
    }
  };

  const reset = () => {
    window.localStorage.removeItem(LAST_JOB_KEY);
    setJob(null);
    setSelectedIndex(null);
    setLessonNotes({});
    setError("");
  };

  const pauseJob = async () => {
    if (!job) return;
    try {
      setJob(await pauseCourseJob(job.id));
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "暂停任务失败");
    }
  };

  const resumeJob = async () => {
    if (!job) return;
    try {
      setJob(await resumeCourseJob(job.id));
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "继续任务失败");
    }
  };

  const stopJob = async () => {
    if (!job || !LIVE_STATUSES.has(job.status)) return;
    try {
      setJob(await cancelCourseJob(job.id));
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "停止任务失败");
    }
  };

  const selectedLesson =
    selectedIndex !== null
      ? lessons.find((item) => item.index === selectedIndex) ?? null
      : null;
  const selectedNotes = selectedIndex !== null ? lessonNotes[selectedIndex] ?? "" : "";

  const triggerDownload = (baseName: string, content: string) => {
    const blob = new Blob([content || ""], { type: "text/markdown;charset=utf-8" });
    const link = URL.createObjectURL(blob);
    const anchor = document.createElement("a");
    anchor.href = link;
    anchor.download = `${sanitizeFilename(baseName)}.md`;
    anchor.click();
    URL.revokeObjectURL(link);
  };

  const downloadCurrent = () => {
    if (!selectedLesson) return;
    triggerDownload(
      `${String(selectedLesson.index).padStart(2, "0")}_${selectedLesson.title || selectedLesson.lesson}`,
      selectedNotes,
    );
  };

  const downloadAll = async () => {
    if (!job || downloadingAll) return;
    setDownloadingAll(true);
    setError("");
    try {
      const data = await getCourseAllLessons(job.id);
      const map: Record<number, string> = {};
      for (const item of data.lessons) {
        if (item.status === "done") map[item.index] = item.notes || "";
      }
      for (const [key, value] of Object.entries(lessonNotes)) {
        map[Number(key)] = value;
      }
      const courseName = job.course_title || job.title || "课程笔记";
      const lines = [
        `# ${courseName} · 课程笔记`,
        "",
        `> 共 ${data.lessons.filter((item) => item.status === "done").length}/${data.lessons.length} 个小节`,
        "",
      ];
      for (const item of data.lessons) {
        lines.push(`## ${item.chapter ? `${item.chapter} · ` : ""}${item.title || item.lesson}`, "");
        if (item.status === "error") {
          lines.push(`> 处理失败：${item.error || "未知错误"}`, "");
        } else if (item.status === "done") {
          lines.push(stripLessonHeader(map[item.index] || ""), "");
        }
      }
      triggerDownload(`${courseName}_课程笔记`, lines.join("\n").trim() + "\n");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "下载全部笔记失败");
    } finally {
      setDownloadingAll(false);
    }
  };

  const busy = starting || (job !== null && LIVE_STATUSES.has(job.status));

  return (
    <div className="slides-page video-page course-page">
      <div className="slides-head">
        <div>
          <span className="eyebrow">COURSE DOCS TO NOTES</span>
          <h2>课程文档转学习笔记</h2>
          <p>
            粘贴中国大学 MOOC 课程链接：自动解析章节和小节，批量获取课件/案例等文档并提取文字，
            按小节合并整理成 Markdown 学习笔记；不同课程里没有文档的视频、讨论、附件等会自动跳过。
          </p>
        </div>
      </div>

      <section className="slides-section">
        <form onSubmit={submit}>
          <label>
            中国大学MOOC课程链接
            <input
              value={url}
              onChange={(e) => setUrl(e.target.value)}
              placeholder="https://www.icourse163.org/learn/...?tid=..."
              disabled={busy}
            />
            <span className="optional">
              请粘贴进入课程后的完整链接（需包含 ?tid= 参数）；系统会自动识别每小节里的文档类型，不要求一定有「案例」。
            </span>
          </label>

          <div className="cookie-login">
            <div className="cookie-login-head">
              <div>
                <strong>微信扫码登录中国大学MOOC</strong>
                <small>
                  {cookieStatus?.saved
                    ? `已保存 Cookie（${(cookieStatus.saved_at || "").replace("T", " ").slice(0, 16)}）`
                    : "尚未保存中国大学MOOC Cookie"}
                </small>
              </div>
              <button
                type="button"
                className="secondary"
                onClick={() => void startCookieLogin()}
                disabled={busy || cookieStarting || cookieRunning}
              >
                {cookieRunning || cookieStarting ? "等待扫码登录…" : "扫码登录中国大学MOOC"}
              </button>
            </div>
            <p className="optional">
              点击后会弹出一个浏览器窗口用微信扫码；成功后自动保存 Cookie，后续提交课程会自动使用。
              {cookieStatus?.message ? ` 当前：${cookieStatus.message}` : ""}
            </p>
          </div>

          <label>
            或上传 cookies.txt <span className="optional">选填；服务器无桌面/不想弹窗时使用</span>
            <input
              type="file"
              accept=".txt"
              onChange={(e) => setCookiesFile(e.target.files?.[0] ?? null)}
              disabled={busy}
            />
          </label>

          <button
            className="primary start-button"
            type="submit"
            disabled={busy || !url.trim()}
          >
            {starting ? "正在提交…" : job?.status === "paused" ? "已暂停" : busy ? "正在整理…" : "开始整理课程笔记"}
          </button>
        </form>

        {busy && job?.status !== "paused" && (
          <div className="video-progress" role="status">
            <span className="spinner-dot" />
            <div style={{ flex: 1 }}>
              <strong>{job?.stage || "准备中"}</strong>
              <p>{job?.message || "正在上传并提交任务…"}</p>
              <small>可以离开本页去处理别的事，任务会在后台继续；返回本页会自动恢复进度。</small>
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
              <small>已经下载或整理完的小节会保留。</small>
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
              <p>可以修改链接后重新提交。</p>
            </div>
            <button type="button" className="secondary" onClick={reset}>重新开始</button>
          </div>
        )}

        {error && <p className="script-note error">{error}</p>}

        {job && (job.documents_total > 0 || (job.lessons_total > 0 && job.status !== "running" && !busy)) && (
          <div className="video-subtitle-plan" role="status">
            <strong>
              课程：{job.course_title || job.title}
              {job.chapters > 0 ? ` · ${job.chapters} 个章节` : ""}
              {job.lessons_with_documents > 0 ? ` · ${job.lessons_with_documents} 个含文档小节` : ""}
              {job.documents_total > 0 ? ` · ${job.documents_total} 份文档` : ""}
            </strong>
            <p>
              {job.lessons_total > 0 ? `课程共 ${job.lessons_total} 个小节；` : ""}
              不同课程缺少「案例」等模块时会自动按实际内容识别文档。
              {skippedText(job.skipped) ? ` 已跳过：${skippedText(job.skipped)}。` : ""}
            </p>
          </div>
        )}

        {job && hasLessons && (
          <div className="video-result video-episodes">
            <div className="video-result-head">
              <div>
                <strong>
                  课程笔记（已完成 {doneLessons.length}/{lessons.length} 个小节）
                  {failedLessons.length > 0 ? `，失败 ${failedLessons.length}` : ""}
                </strong>
                <small>按小节合并该节的 PPT / 案例等文档；暂停、停止或离开页面后，已完成的小节仍可查看和下载。</small>
              </div>
              <div className="video-result-actions">
                {failedLessons.length > 0 && job.can_retry_failed && (
                  <button
                    type="button"
                    className="secondary"
                    onClick={() => void retryFailedLessons()}
                    disabled={retryingFailed}
                  >
                    {retryingFailed ? "正在重试…" : `重试失败小节（${failedLessons.length} 个）`}
                  </button>
                )}
                {selectedLesson?.status === "done" && (
                  <button
                    type="button"
                    className="secondary"
                    onClick={downloadCurrent}
                    disabled={lessonLoading && selectedIndex !== null && lessonNotes[selectedIndex] === undefined}
                  >
                    下载本节 .md
                  </button>
                )}
                <button
                  type="button"
                  className="secondary"
                  onClick={() => void downloadAll()}
                  disabled={downloadingAll || doneLessons.length === 0}
                >
                  {downloadingAll ? "正在打包…" : "下载全部 .md"}
                </button>
              </div>
            </div>

            {failedLessons.length > 0 && (
              <div className="video-failed-summary" role="status">
                <strong>有 {failedLessons.length} 个小节处理失败</strong>
                {failedLessons.map((item) => (
                  <p key={item.index}>
                    {item.chapter ? `${item.chapter} · ` : ""}{item.title || item.lesson}：{item.error || "未知错误"}
                  </p>
                ))}
                <small>
                  {job.can_retry_failed
                    ? "已完成的小节不受影响；可以点击「重试失败小节」只重跑失败的小节。"
                    : "当前任务无法自动重试失败小节，请重新提交。"}
                </small>
              </div>
            )}

            <div className="video-episode-tabs">
              {lessons.map((item) => (
                <button
                  key={item.index}
                  type="button"
                  className={`episode-tab ${item.index === selectedIndex ? "active" : ""} ${
                    item.status === "error" ? "error" : ""
                  }`}
                  onClick={() => setSelectedIndex(item.index)}
                >
                  {String(item.index).padStart(2, "0")} {item.title || item.lesson}
                  {item.status === "pending" ? "（等待）" : ""}
                  {item.status === "error" ? "（失败）" : ""}
                </button>
              ))}
            </div>

            {selectedLesson?.status === "error" ? (
              <p className="script-note error">
                {selectedLesson.title || selectedLesson.lesson} 处理失败：{selectedLesson.error || "未知错误"}
              </p>
            ) : selectedLesson?.status === "pending" ? (
              <p className="script-note">这一小节还在等待处理…</p>
            ) : selectedLesson ? (
              <>
                <p className="script-note">
                  {selectedLesson.chapter ? `${selectedLesson.chapter} · ` : ""}
                  {selectedLesson.title || selectedLesson.lesson}
                  {selectedLesson.documents?.length ? ` · 文档：${selectedLesson.documents.join("、")}` : ""}
                </p>
                {lessonLoading && lessonNotes[selectedLesson.index] === undefined ? (
                  <p className="script-note">正在读取小节笔记…</p>
                ) : (
                  <textarea
                    value={selectedNotes}
                    onChange={(e) => setLessonNotes((prev) => ({ ...prev, [selectedLesson.index]: e.target.value }))}
                    rows={18}
                    spellCheck={false}
                  />
                )}
                <p className="script-note">修改仅保留在当前页面；下载前请确认内容。</p>
              </>
            ) : (
              <p className="script-note">等待小节笔记生成…</p>
            )}
          </div>
        )}
      </section>
    </div>
  );
}
