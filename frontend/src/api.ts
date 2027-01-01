import type { SlideOutline } from "./slideOptions";

const DEFAULT_TIMEOUT = 15_000;
// 本地 Whisper 首次使用要下载模型，之后一次推理也要十几秒；给足时间但不无限挂起。
const TRANSCRIBE_TIMEOUT = 600_000;

/** fetch + 超时 + 外部取消。超时与用户主动取消要给出不同文案。 */
async function request(
  input: string,
  init: RequestInit = {},
  timeout = DEFAULT_TIMEOUT,
): Promise<Response> {
  const controller = new AbortController();
  const external = init.signal;
  const forward = () => controller.abort();
  if (external?.aborted) controller.abort();
  external?.addEventListener("abort", forward, { once: true });
  const timer = setTimeout(() => controller.abort(), timeout);
  try {
    return await fetch(input, { ...init, signal: controller.signal });
  } catch (reason) {
    if (controller.signal.aborted) {
      throw new Error(
        external?.aborted ? "请求已取消" : "请求超时，请稍后重试",
        { cause: reason },
      );
    }
    throw reason;
  } finally {
    clearTimeout(timer);
    external?.removeEventListener("abort", forward);
  }
}

async function readError(response: Response, fallback: string): Promise<string> {
  const error = await response.json().catch(() => ({}));
  return typeof error.detail === "string" ? error.detail : fallback;
}

export async function api<T>(
  path: string,
  body?: unknown,
  timeout = DEFAULT_TIMEOUT,
): Promise<T> {
  const response = await request(
    `/api${path}`,
    body === undefined
      ? undefined
      : {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(body),
        },
    timeout,
  );
  if (!response.ok) {
    throw new Error(await readError(response, "请求失败，请检查输入或服务状态"));
  }
  return response.json();
}

// 大 PPT 可能几百 MB，超时主要耗在把文件传上去，解析本身是秒级。
// 15 分钟覆盖 300 MB 在约 0.35 MB/s 上行速度下的传输；慢到更久就只能换网络。
const UPLOAD_TIMEOUT = 15 * 60_000;

/** 上传文件（multipart）。 */
export async function apiUpload<T>(path: string, file: File): Promise<T> {
  const form = new FormData();
  form.append("file", file);
  const response = await request(
    `/api${path}`,
    { method: "POST", body: form },
    UPLOAD_TIMEOUT,
  );
  if (!response.ok) {
    throw new Error(await readError(response, "上传失败，请检查文件格式"));
  }
  return response.json();
}


/** 多文件上传（同一个字段名 files 重复提交）。 */
export async function apiUploadMany<T>(path: string, files: File[]): Promise<T> {
  const form = new FormData();
  files.forEach((file) => form.append("files", file));
  const response = await request(
    `/api${path}`,
    { method: "POST", body: form },
    UPLOAD_TIMEOUT,
  );
  if (!response.ok) {
    throw new Error(await readError(response, "上传失败，请检查文件格式"));
  }
  return response.json();
}

/** 下载二进制内容（PPTX/PDF 等）；错误时尽量给出服务端的 detail。 */
export async function apiBlob(
  path: string,
  body: unknown,
  timeout = 180_000,
): Promise<Blob> {
  const response = await request(
    `/api${path}`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    },
    timeout,
  );
  if (!response.ok) {
    throw new Error(await readError(response, "生成失败，请稍后重试"));
  }
  return response.blob();
}

/** PATCH：摘要卡等局部更新。`api()` 固定 POST，不能复用。 */
export async function apiPatch<T>(path: string, body: unknown): Promise<T> {
  const response = await request(`/api${path}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!response.ok) {
    throw new Error(await readError(response, "保存失败，请重试"));
  }
  return response.json();
}

/** 上传一段录音，拿回转写文字。**不写入会话**——文字填进输入框，由用户确认后再走 answer 提交。
 *
 * 不能复用上面的 `api()`：它固定发 JSON 并把 body 序列化。
 */
export async function transcribe(
  sessionId: string,
  audio: Blob,
  mimeType: string,
  signal?: AbortSignal,
): Promise<string> {
  const response = await request(
    `/api/sessions/${sessionId}/transcribe`,
    {
      method: "POST",
      headers: { "Content-Type": mimeType || "application/octet-stream" },
      body: audio,
      signal,
    },
    TRANSCRIBE_TIMEOUT,
  );
  if (!response.ok) {
    throw new Error(await readError(response, "语音识别失败，请重试"));
  }
  return (await response.json()).text as string;
}

export type AuthState = { user: string | null; enabled: boolean; admin?: boolean };

/** 当前登录状态。401 表示「启用了鉴权但没登录」。 */
export async function me(): Promise<AuthState> {
  const response = await request("/api/me", {}, 10_000);
  if (response.status === 401) return { user: null, enabled: true };
  if (!response.ok) {
    throw new Error(await readError(response, "无法检查登录状态"));
  }
  return response.json();
}

export async function login(username: string, password: string): Promise<AuthState> {
  const response = await request("/api/login", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ username, password }),
  });
  if (!response.ok) {
    throw new Error(await readError(response, "用户名或密码错误"));
  }
  return response.json();
}

/** 邀请码进入：返回的 user 是 guest:<id>，之后的场次都归属这个身份。 */
export async function join(code: string, consent: boolean): Promise<AuthState> {
  const response = await request("/api/join", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ code, consent }),
  });
  if (!response.ok) {
    throw new Error(await readError(response, "邀请码无效或已被撤销"));
  }
  return response.json();
}

export async function logout(): Promise<void> {
  await request("/api/logout", { method: "POST" }, 10_000).catch(() => {});
}

/** 删除一场面试（快照 + 全部事件）。 */
export async function deleteSession(sessionId: string): Promise<void> {
  const response = await request(
    `/api/sessions/${sessionId}`,
    { method: "DELETE" },
    10_000,
  );
  if (!response.ok) {
    throw new Error(await readError(response, "删除失败，请重试"));
  }
}

/** 下载报告：format 为 md 或 pdf，由后端渲染。 */
export async function downloadReport(
  sessionId: string,
  format: "md" | "pdf",
): Promise<void> {
  const response = await request(
    `/api/sessions/${sessionId}/report.${format}`,
    {},
    30_000,
  );
  if (!response.ok) {
    throw new Error(await readError(response, "报告下载失败，请重试"));
  }
  const blob = await response.blob();
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = `interview-report.${format}`;
  link.click();
  URL.revokeObjectURL(url);
}

export function connectSession(id: string) {
  return new WebSocket(
    `${location.protocol === "https:" ? "wss:" : "ws:"}//${location.host}/api/sessions/${id}/ws`,
  );
}
export type SlideAssetResult = {
  id: string;
  url: string;
  width: number;
  height: number;
  bytes: number;
  source: string;
  prompt?: string;
  created_at?: string;
};

/** 根据一页 PPT 的文字生成配图提示词（文本模型，不生成图片）。 */
export async function slideImagePrompt(body: {
  heading: string;
  bullets: string[];
  note?: string;
  theme?: string;
  position?: "side" | "full";
  focus?: string;
  layout?: string;
  labels?: string;
}): Promise<{ prompt: string; alt: string; labels?: string; configured?: boolean }> {
  return api("/slides/image-prompt", body, 120_000);
}

/** AI 生成一张配图；超时给到 3 分钟，生成在服务端会受限流和每日额度约束。 */
export async function generateSlideImage(
  prompt: string,
): Promise<{ asset: SlideAssetResult; remaining: number | null }> {
  return api("/slides/image", { prompt }, 180_000);
}

/** 上传用户自己的图片作为配图（不占 AI 生成额度）。 */
export async function uploadSlideImage(
  file: File,
): Promise<{ asset: SlideAssetResult }> {
  return apiUpload("/slides/image-upload", file);
}


export type SlideProjectSummary = {
  id: string;
  title: string;
  theme: string;
  slide_count: number;
  has_images: boolean;
  created_at: string;
  updated_at: string;
};

export type SlideProject = SlideProjectSummary & {
  outline: SlideOutline;
  script: string;
  structure: string;
};

export async function listSlideProjects(): Promise<SlideProjectSummary[]> {
  return api("/slides/projects", undefined, 15_000);
}

export async function getSlideProject(id: string): Promise<SlideProject> {
  const response = await request(`/api/slides/projects/${id}`, {}, 15_000);
  if (!response.ok) throw new Error(await readError(response, "读取 PPT 大纲失败"));
  return response.json();
}

export async function updateSlideProject(
  id: string,
  body: { outline?: SlideOutline; theme?: string; title?: string },
): Promise<{ id: string; updated_at: string }> {
  const response = await request(`/api/slides/projects/${id}`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  }, 30_000);
  if (!response.ok) throw new Error(await readError(response, "保存 PPT 大纲失败"));
  return response.json();
}

export async function deleteSlideProject(id: string): Promise<void> {
  const response = await request(`/api/slides/projects/${id}`, { method: "DELETE" }, 15_000);
  if (!response.ok) throw new Error(await readError(response, "删除失败，请重试"));
}

export type SubtitlePlan = {
  total: number;
  with_subtitle: number;
  without_subtitle: number;
  unknown: number;
  with_subtitle_parts: number[];
  without_subtitle_parts: number[];
  unknown_parts: number[];
};

export type VideoHistoryEntry = {
  key: string;
  url: string;
  title: string;
  parts: string;
  status: string;
  total_parts: number;
  done_parts: number;
  last_job_id: string;
  first_seen: string;
  updated_at: string;
};

export type VideoEpisode = {
  part: number;
  title: string;
  duration: number;
  transcript_kind: string;
  status: "done" | "error";
  error: string | null;
  notes: string;
};

export type VideoJob = {
  id: string;
  status: "uploading" | "queued" | "running" | "paused" | "done" | "error" | "cancelled";
  stage: string;
  message: string;
  title: string;
  notes: string;
  episodes: VideoEpisode[];
  subtitle_plan?: SubtitlePlan | null;
  can_retry_failed?: boolean;
  error: string | null;
  duration: number;
  transcript_kind: string;
  created_at: string;
  updated_at: string;
};

/** 提交视频转笔记任务（FormData：url 或 file，二选一）。 */
export async function startVideoJob(form: FormData): Promise<VideoJob> {
  const response = await request(
    "/api/video-jobs",
    { method: "POST", body: form },
    UPLOAD_TIMEOUT,
  );
  if (!response.ok) {
    throw new Error(await readError(response, "提交视频任务失败"));
  }
  return response.json();
}

export async function listVideoJobs(limit = 20): Promise<{ jobs: VideoJob[] }> {
  return api(`/video-jobs?limit=${limit}`, undefined, 15_000);
}

export async function lookupVideoHistory(
  url: string,
): Promise<{ found: boolean; entry: VideoHistoryEntry | null }> {
  const response = await request(
    `/api/video-history?url=${encodeURIComponent(url)}`, {}, 10_000);
  if (!response.ok) {
    throw new Error(await readError(response, "查询历史记录失败"));
  }
  return response.json();
}

export async function getVideoEpisode(jobId: string, part: number): Promise<VideoEpisode> {
  const response = await request(`/api/video-jobs/${jobId}/episodes/${part}`, {}, 15_000);
  if (!response.ok) {
    throw new Error(await readError(response, "读取分集笔记失败"));
  }
  return response.json();
}

export async function getVideoAllEpisodes(
  jobId: string,
): Promise<{ episodes: VideoEpisode[] }> {
  const response = await request(`/api/video-jobs/${jobId}/episodes`, {}, 60_000);
  if (!response.ok) {
    throw new Error(await readError(response, "读取全部分集笔记失败"));
  }
  return response.json();
}

export async function getVideoJob(id: string): Promise<VideoJob> {
  const response = await request(`/api/video-jobs/${id}`, {}, 15_000);
  if (!response.ok) {
    throw new Error(await readError(response, "读取视频任务失败"));
  }
  return response.json();
}

export type VideoCookieStatus = {
  status: "idle" | "running" | "done" | "error";
  message: string;
  saved: boolean;
  saved_at?: string;
  updated_at?: string;
};

export async function getVideoCookieStatus(
  platform: "bilibili" | "douyin" = "bilibili",
): Promise<VideoCookieStatus> {
  return api(`/video-cookies/status?platform=${platform}`, undefined, 10_000);
}

export async function startVideoCookieLogin(
  platform: "bilibili" | "douyin",
): Promise<VideoCookieStatus> {
  return api(`/video-cookies/${platform}/login`, {}, 60_000);
}

export async function retryFailedVideoJob(id: string): Promise<VideoJob> {
  const response = await request(`/api/video-jobs/${id}/retry-failed`, { method: "POST" }, 15_000);
  if (!response.ok) {
    throw new Error(await readError(response, "重试失败分集失败"));
  }
  return response.json();
}

export async function cancelVideoJob(id: string): Promise<VideoJob> {
  const response = await request(`/api/video-jobs/${id}/cancel`, { method: "POST" }, 15_000);
  if (!response.ok) {
    throw new Error(await readError(response, "停止任务失败"));
  }
  return response.json();
}

export async function pauseVideoJob(id: string): Promise<VideoJob> {
  const response = await request(`/api/video-jobs/${id}/pause`, { method: "POST" }, 15_000);
  if (!response.ok) {
    throw new Error(await readError(response, "暂停任务失败"));
  }
  return response.json();
}

export async function resumeVideoJob(id: string): Promise<VideoJob> {
  const response = await request(`/api/video-jobs/${id}/resume`, { method: "POST" }, 15_000);
  if (!response.ok) {
    throw new Error(await readError(response, "继续任务失败"));
  }
  return response.json();
}

// ---- 中国大学MOOC 课程文档转笔记 ----

export type CourseLesson = {
  index: number;
  chapter: string;
  lesson: string;
  title: string;
  status: "pending" | "done" | "error";
  error: string | null;
  document_count: number;
  documents: string[];
  file: string;
  notes: string;
};

export type CourseJob = {
  id: string;
  status: "queued" | "running" | "paused" | "done" | "error" | "cancelled";
  stage: string;
  message: string;
  title: string;
  course_title: string;
  url: string;
  term_id: string;
  chapters: number;
  lessons_total: number;
  lessons_with_documents: number;
  documents_total: number;
  skipped: Record<string, number>;
  lessons: CourseLesson[];
  can_retry_failed?: boolean;
  error: string | null;
  created_at: string;
  updated_at: string;
};

export type CourseCookieStatus = {
  status: "idle" | "running" | "done" | "error";
  message: string;
  saved: boolean;
  saved_at?: string;
  updated_at?: string;
};

export async function getCourseCookieStatus(): Promise<CourseCookieStatus> {
  return api("/course-cookies/icourse163/status", undefined, 10_000);
}

export async function startCourseCookieLogin(url = ""): Promise<CourseCookieStatus> {
  const query = url ? `?url=${encodeURIComponent(url)}` : "";
  return api(`/course-cookies/icourse163/login${query}`, { method: "POST" }, 60_000);
}

export async function startCourseJob(form: FormData): Promise<CourseJob> {
  const response = await request("/api/course-jobs", { method: "POST", body: form }, 60_000);
  if (!response.ok) throw new Error(await readError(response, "提交课程任务失败"));
  return response.json();
}

export async function getCourseJob(id: string): Promise<CourseJob> {
  const response = await request(`/api/course-jobs/${id}`, {}, 15_000);
  if (!response.ok) throw new Error(await readError(response, "读取课程任务失败"));
  return response.json();
}

export async function getCourseLesson(jobId: string, index: number): Promise<CourseLesson> {
  const response = await request(`/api/course-jobs/${jobId}/lessons/${index}`, {}, 15_000);
  if (!response.ok) throw new Error(await readError(response, "读取小节笔记失败"));
  return response.json();
}

export async function getCourseAllLessons(jobId: string): Promise<{ lessons: CourseLesson[] }> {
  const response = await request(`/api/course-jobs/${jobId}/lessons`, {}, 60_000);
  if (!response.ok) throw new Error(await readError(response, "读取全部小节笔记失败"));
  return response.json();
}

export async function pauseCourseJob(id: string): Promise<CourseJob> {
  const response = await request(`/api/course-jobs/${id}/pause`, { method: "POST" }, 15_000);
  if (!response.ok) throw new Error(await readError(response, "暂停任务失败"));
  return response.json();
}

export async function resumeCourseJob(id: string): Promise<CourseJob> {
  const response = await request(`/api/course-jobs/${id}/resume`, { method: "POST" }, 15_000);
  if (!response.ok) throw new Error(await readError(response, "继续任务失败"));
  return response.json();
}

export async function retryFailedCourseJob(id: string): Promise<CourseJob> {
  const response = await request(`/api/course-jobs/${id}/retry-failed`, { method: "POST" }, 15_000);
  if (!response.ok) throw new Error(await readError(response, "重试失败小节失败"));
  return response.json();
}

export async function cancelCourseJob(id: string): Promise<CourseJob> {
  const response = await request(`/api/course-jobs/${id}/cancel`, { method: "POST" }, 15_000);
  if (!response.ok) throw new Error(await readError(response, "停止任务失败"));
  return response.json();
}
