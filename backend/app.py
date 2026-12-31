"""Run locally: python -m uvicorn backend.app:app --host 127.0.0.1 --port 8000."""
import asyncio
import base64
import ipaddress
import json
import logging
import os
import re
import shutil
import threading
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal
from urllib.parse import quote, urlparse

try:
    from dotenv import load_dotenv
except ImportError:          # 可选依赖：没装时继续只读进程环境变量
    load_dotenv = None
if load_dotenv is not None:
    # 本地开发：仓库根目录的 .env 自动加载；已存在的环境变量优先（不 override）。
    load_dotenv(Path(__file__).resolve().parent.parent / ".env", override=False)

from fastapi import (FastAPI, File, Form, HTTPException, Request, Response, UploadFile,
                     WebSocket, WebSocketDisconnect)
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from interview.bank import fixed_question_roles
from interview_spec import DEFAULT_ROUNDS
from logging_setup import new_request_id, request_id_var, setup as setup_logging
from settings import env_flag, env_int

from . import image_provider
from .auth import COOKIE, GUEST_PREFIX, TTL_SECONDS, AuthStore, is_admin
from .participants import ParticipantStore
from .metrics import Metrics
from .profile import build_profile
from .ratelimit import RateLimiter
from .report_export import to_markdown, to_pdf
from .script_import import MAX_TEXT_CHARS as SCRIPT_MAX_CHARS
from .script_import import MAX_NON_PPT_BYTES as SCRIPT_NON_PPT_BYTES
from .script_import import MAX_UPLOAD_BYTES as SCRIPT_MAX_BYTES
from .script_import import (ScriptImportError, extract as extract_script,
                            extract_pptx_stream)
from .service import InterviewService
from .slide_assets import MAX_UPLOAD_IMAGE_BYTES, SlideAssetError, SlideAssetStore
from .slides import (PPTX_MIME, SlideError, fallback_outline, normalize_outline,
                     preview_pages, render_pptx, resolve_theme)
from .speech import CAPABILITIES
from .video_jobs import MAX_UPLOAD_BYTES as VIDEO_MAX_UPLOAD_BYTES
from .video_jobs import VideoJobManager
from .course_jobs import CourseJobManager

ROOT = Path(__file__).resolve().parent.parent
logger = logging.getLogger(__name__)

# create_app 没显式传 recognizer 时用这个哨兵，表示「按环境试着构建一个」。
# 显式传 None 则表示「不要语音」，两者含义不同：测试靠它拿到确定行为。
_AUTO = object()

# 音频大小上限（约 20 分钟的 opus）。真正的防线在前端时长上限，这里只是兜底。
MAX_AUDIO_BYTES = 5 * 1024 * 1024

# 浏览器 MediaRecorder 可能产出的容器。PyAV 三种都能解，这里只做早期拦截给出清晰报错。
AUDIO_TYPES = ("audio/webm", "audio/ogg", "audio/mp4", "audio/aac", "audio/wav", "audio/x-wav")

# 公网部署的基础防护。CSP 只放行同源脚本/样式与 WebSocket，
# 避免 XSS 直接读走登录 cookie 或会话内容。
SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Permissions-Policy": "microphone=(self), camera=(), geolocation=()",
}
CONTENT_SECURITY_POLICY = (
    "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data:; media-src 'self' blob:; connect-src 'self' ws: wss:; "
    "font-src 'self' data:; frame-ancestors 'none'; base-uri 'self'; form-action 'self'")
# /docs 的 Swagger UI 从 CDN 加载脚本，套 CSP 会白屏；文档页不套 CSP。
CSP_EXEMPT_PATHS = ("/docs", "/redoc", "/openapi.json")


def apply_security_headers(response, secure=False, csp=True):
    """给响应补安全头；已有同名头不覆盖，便于反向代理自行调整。"""
    for name, value in SECURITY_HEADERS.items():
        if name not in response.headers:
            response.headers[name] = value
    if csp and "Content-Security-Policy" not in response.headers:
        response.headers["Content-Security-Policy"] = CONTENT_SECURITY_POLICY
    if secure and "Strict-Transport-Security" not in response.headers:
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"


def _build_recognizer():
    """按环境尝试构建本地语音识别器；依赖没装就返回 None，不抛异常。

    WEB_SPEECH=off 可以显式关掉语音——装了依赖但暂时不想用时，不必去卸载。
    必须在函数内部 import：CI 只装 requirements-web.txt + requirements-dev.txt，
    模块级 import 会把 faster-whisper 变成硬依赖，也会让每次 import backend.app 都变慢。
    """
    if not env_flag("WEB_SPEECH", True):
        print("[语音] 已由 WEB_SPEECH 关闭（麦克风按钮不会出现）", flush=True)
        return None
    try:
        from .whisper_asr import build_recognizer
    except Exception:      # 依赖缺失、CUDA DLL 加载失败，都算「这台机器没有语音能力」
        return None
    return build_recognizer()


class SessionInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    candidate: str = Field(min_length=1, max_length=80)
    role: str = Field(min_length=1, max_length=120)
    background: str = Field(default="", max_length=8000)
    # 场景：求职面试 / 毕业答辩 / 课程汇报。后两者会用讲稿切出陈述单元，
    # 追问锚定到单元而不是泛泛提问。
    scene: Literal["interview", "defense", "presentation"] = "interview"
    script: str = Field(default="", max_length=20000)
    # 从上一场继承检验点：服务端读上一场已确认的摘要卡，不接收客户端伪造的内容
    focus_from: str | None = Field(default=None, max_length=64)
    # 面试压力档位，各档规则见 skills/mock-interviewer/SKILL.md
    pressure: Literal["温和", "标准", "压力"] = "标准"
    # 交互方式：文字 / 纯语音。纯语音会话不显示文字输入框，回答自动转写提交。
    mode: Literal["text", "voice"] = "text"
    # 目标总题数（含开场和反问），只允许几个固定档位
    rounds: Literal[10, 15, 20, 30, 50] = DEFAULT_ROUNDS
    # 练习方式：free = 现有 AI 追问；fixed = 从题库按岗位抽题，不追问
    practice_mode: Literal["free", "fixed"] = "free"
    fixed_count: int = Field(default=10, ge=1, le=50)


class SummaryEdit(BaseModel):
    id: str = Field(min_length=1, max_length=16)
    status: Literal["pending", "confirmed", "rejected", "resolved", "dismissed"] = "pending"
    edited_text: str | None = Field(default=None, max_length=200)


class SummaryPatch(BaseModel):
    claims: list[SummaryEdit] = Field(default_factory=list)
    open_questions: list[SummaryEdit] = Field(default_factory=list)


class SummaryRefresh(BaseModel):
    refresh: bool = False


class SlideOutlineInput(BaseModel):
    """PPT 大纲请求：讲稿正文 + 可选的标题与结构要求。"""
    model_config = ConfigDict(str_strip_whitespace=True)
    text: str = Field(min_length=1, max_length=SCRIPT_MAX_CHARS)
    title: str = Field(default="", max_length=120)
    structure: str = Field(default="", max_length=500)
    theme: str = Field(default="classic", max_length=20)


class SlideProjectUpdate(BaseModel):
    """自动保存正在编辑的 PPT 大纲。"""
    outline: dict | None = None
    theme: str | None = Field(default=None, max_length=20)
    title: str | None = Field(default=None, max_length=120)


class SlideBuildInput(BaseModel):
    """渲染请求：前端确认过的大纲与选定的主题。"""
    outline: dict
    title: str = Field(default="", max_length=120)
    theme: str = Field(default="classic", max_length=20)


class ImagePromptInput(BaseModel):
    """为一页 PPT 生成配图提示词。"""
    model_config = ConfigDict(str_strip_whitespace=True)
    heading: str = Field(default="", max_length=120)
    bullets: list[str] = Field(default_factory=list)
    note: str = Field(default="", max_length=800)
    theme: str = Field(default="", max_length=20)
    position: Literal["side", "full"] = "side"
    focus: str = Field(default="", max_length=300)
    layout: str = Field(default="", max_length=30)
    labels: str = Field(default="", max_length=200)


class ImageGenerateInput(BaseModel):
    """AI 生成一张配图。"""
    model_config = ConfigDict(str_strip_whitespace=True)
    prompt: str = Field(min_length=1, max_length=800)
    size: str | None = Field(default=None, max_length=20)


class Command(BaseModel):
    action: Literal["start", "answer", "finish", "cancel", "retry"]
    text: str = Field(default="", max_length=12000)
    request_id: str = Field(min_length=8, max_length=80)
    # 只用来告诉评分「这条是语音转写的」——服务端在提交时只拿到一个字符串，
    # 无法核实它到底是不是语音输入。作为宽容术语拼写的提示足够，别当事实用。
    # 注意这个模型没设 model_config，pydantic 默认 extra="ignore"：
    # 客户端多传字段不会报错，只会被静默丢掉。加字段必须同时改这里。
    input_mode: Literal["text", "voice"] = "text"


class LoginInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    username: str = Field(min_length=1, max_length=80)
    password: str = Field(min_length=1, max_length=200)


class JoinInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    code: str = Field(min_length=1, max_length=40)
    consent: bool = False


def _disk_has_space(path: Path, minimum: int = 100 * 1024 * 1024) -> bool:
    """给 /readyz 的磁盘检查；目录不存在或不可读都算失败。"""
    try:
        return shutil.disk_usage(path).free >= minimum
    except OSError:
        return False


async def _acquire_slot(semaphore: asyncio.Semaphore, timeout: float = 0.2) -> bool:
    """异步接口的并发闸门：短等一下就放弃，避免请求悬着。"""
    try:
        await asyncio.wait_for(semaphore.acquire(), timeout)
    except asyncio.TimeoutError:
        return False
    return True


def create_app(directory=None, adapter=None, recognizer=_AUTO):
    setup_logging()
    data_dir = Path(directory) if directory else ROOT / ".web-data"

    @asynccontextmanager
    async def lifespan(app):
        app.state.service = InterviewService(data_dir, adapter)
        app.state.participants = ParticipantStore(data_dir)
        app.state.slide_assets = SlideAssetStore(data_dir)
        app.state.video_jobs = VideoJobManager(data_dir)
        app.state.course_jobs = CourseJobManager(data_dir)
        try:
            referenced = app.state.service.store.slide_project_asset_ids()
            app.state.slide_assets.prune(keep_ids=referenced)
        except Exception:
            logger.exception("清理过期 PPT 配图失败")
        # 语音能力在启动时解析一次：_AUTO → 按环境试建；显式 None → 关闭语音。
        # 这里只构建识别器对象，**不加载模型**（首次转写或预热接口才加载）。
        app.state.recognizer = _build_recognizer() if recognizer is _AUTO else recognizer
        try:
            yield
        finally:
            app.state.video_jobs.close()
            app.state.course_jobs.close()
            app.state.slide_assets.close()
            app.state.participants.close()
            await asyncio.to_thread(app.state.service.close)

    # 公网/容器生产环境关闭 Swagger/OpenAPI，避免把完整 API 结构暴露出去。
    # 本地开发仍然保留 /docs，便于调试。
    _production = (os.environ.get("APP_ENV") or "").strip().lower() == "prod"
    app = FastAPI(
        title="InterDefense Studio",
        lifespan=lifespan,
        docs_url=None if _production else "/docs",
        redoc_url=None if _production else "/redoc",
        openapi_url=None if _production else "/openapi.json",
    )
    # 部署到公网时用 WEB_ALLOWED_HOSTS 放行域名/隧道地址；默认只允许本机。
    allowed_hosts = [h.strip() for h in os.environ.get(
        "WEB_ALLOWED_HOSTS", "localhost,127.0.0.1,testserver").split(",") if h.strip()]
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=allowed_hosts)
    origins = {o.strip() for o in os.environ.get(
        "WEB_ALLOWED_ORIGINS",
        "http://127.0.0.1:8000,http://localhost:8000,"
        "http://127.0.0.1:5173,http://localhost:5173").split(",") if o.strip()}

    # 登录状态：没有 auth.json 时 enabled=False，行为与之前完全一致。
    app.state.auth = AuthStore(data_dir)
    # 进程内滑动窗口：单实例评审够用，重启清零。
    app.state.rate_limiter = RateLimiter(
        per_minute=env_int("RATE_LIMIT_PER_MINUTE", 60),
        per_session_hour=env_int("RATE_LIMIT_SESSION_PER_HOUR", 30),
    )
    app.state.metrics = Metrics()
    # 重资源接口的并发闸门：占满时明确提示稍后再试，而不是把机器拖到 OOM。
    app.state.transcribe_slots = asyncio.Semaphore(
        max(1, env_int("TRANSCRIBE_MAX_CONCURRENT", 1)))
    app.state.preview_slots = threading.BoundedSemaphore(
        max(1, env_int("SLIDES_PREVIEW_MAX_CONCURRENT", 1)))
    app.state.slides_build_slots = threading.BoundedSemaphore(
        max(1, env_int("SLIDES_BUILD_MAX_CONCURRENT", 2)))
    app.state.slides_outline_slots = threading.BoundedSemaphore(
        max(1, env_int("SLIDES_OUTLINE_MAX_CONCURRENT", 3)))
    app.state.image_slots = threading.BoundedSemaphore(
        max(1, env_int("IMAGE_MAX_CONCURRENT", 1)))

    def _allowed_origins(request) -> set:
        """同源请求永远放行；WEB_ALLOWED_ORIGINS 只用于额外的跨源来源。"""
        allowed = set(origins)
        host = request.headers.get("host")
        if host:
            allowed.update({f"http://{host}", f"https://{host}"})
        return allowed

    @app.middleware("http")
    async def check_origin(request: Request, call_next):
        # Same-origin app / Vite proxy. Reject browser writes from unrelated sites.
        if request.method not in ("GET", "HEAD", "OPTIONS"):
            origin = request.headers.get("origin")
            if origin and origin not in _allowed_origins(request):
                from fastapi.responses import JSONResponse
                return JSONResponse({"detail": "不允许的来源"}, status_code=403)
        return await call_next(request)

    def request_token(request):
        """Cookie 优先，其次 Authorization: Bearer —— 原生 App 用后者。

        浏览器里没有 Bearer 头，行为不变；Android 客户端不必自己管理 cookie
        存储，登录后把 token 放进 HTTP 头即可。
        """
        header = request.headers.get("authorization") or ""
        if header[:7].lower() == "bearer ":
            return header[7:].strip()
        return request.cookies.get(COOKIE)

    def websocket_token(websocket):
        header = websocket.headers.get("authorization") or ""
        if header[:7].lower() == "bearer ":
            return header[7:].strip()
        return websocket.cookies.get(COOKIE)

    @app.middleware("http")
    async def check_auth(request: Request, call_next):
        auth = app.state.auth
        if not auth.enabled():
            return await call_next(request)
        path = request.url.path
        # 登录、邀请码和健康检查必须公开；静态页面也要能加载出登录页。
        if not path.startswith("/api/") or path in (
                "/api/health", "/api/login", "/api/logout", "/api/join"):
            return await call_next(request)
        user = auth.check(request_token(request))
        if user is None:
            return JSONResponse({"detail": "请先登录"}, status_code=401)
        if user.startswith(GUEST_PREFIX):
            participant = app.state.participants.get(user[len(GUEST_PREFIX):])
            if not participant or participant.get("revoked"):
                return JSONResponse({"detail": "邀请码已失效，请重新进入"}, status_code=401)
        request.state.user = user
        # 场次归属在这一层统一校验：列表/详情/删除/报告/摘要卡/转写都走同一套规则，
        # 避免某个新路由忘了加检查。越权与不存在都返回 404，不泄露场次是否存在。
        parts = [part for part in path.split("/") if part]
        if (len(parts) >= 3 and parts[:2] == ["api", "sessions"] and parts[2]
                and not is_admin(user)):
            try:
                owned = app.state.service.store.get(parts[2])
            except KeyError:
                owned = None
            if owned is not None and owned.get("owner") != user:
                return JSONResponse({"detail": "找不到面试场次"}, status_code=404)
        return await call_next(request)

    @app.middleware("http")
    async def rate_limit(request: Request, call_next):
        path = request.url.path
        # 健康检查不计入；其余 /api/ 都算。session 维度只对 /api/sessions/{id} 生效。
        if not path.startswith("/api/") or path == "/api/health":
            return await call_next(request)
        parts = path.split("/")
        session_id = (parts[3] if len(parts) >= 4 and parts[1:3] == ["api", "sessions"]
                      else None)
        # 反代后 client.host 都是 127.0.0.1；已登录用户按账号计数，避免全站共享一个 IP 额度。
        ip = request.client.host if request.client else "unknown"
        key = getattr(request.state, "user", None) or ip
        allowed, retry = request.app.state.rate_limiter.check(key, session_id)
        if not allowed:
            return JSONResponse(
                {"detail": "请求过于频繁，请稍后再试"},
                status_code=429,
                headers={"Retry-After": str(retry)},
            )
        return await call_next(request)

    @app.middleware("http")
    async def metrics_middleware(request: Request, call_next):
        started = time.perf_counter()
        response = await call_next(request)
        path = request.url.path
        if path.startswith("/api/") or path == "/readyz":
            request.app.state.metrics.record(
                request.method, path, response.status_code,
                time.perf_counter() - started)
        return response

    @app.middleware("http")
    async def request_context(request: Request, call_next):
        request_id = new_request_id(request.headers.get("x-request-id"))
        token = request_id_var.set(request_id)
        request.state.request_id = request_id
        try:
            response = await call_next(request)
            response.headers["X-Request-ID"] = request_id
            return response
        finally:
            request_id_var.reset(token)

    @app.middleware("http")
    async def security_headers(request: Request, call_next):
        # 最后注册 = 最外层：401/403 等早退响应也会带上这些头。
        response = await call_next(request)
        secure = (request.url.scheme == "https"
                  or request.headers.get("x-forwarded-proto") == "https")
        apply_security_headers(response, secure,
                               csp=request.url.path not in CSP_EXEMPT_PATHS)
        return response

    def get_session(session_id):
        try:
            return app.state.service.store.get(session_id)
        except KeyError:
            raise HTTPException(404, "找不到面试场次")

    def speech_capabilities():
        """对外提供的能力由注入的 recognizer 决定，不是「faster_whisper 能不能 import」。

        否则会出现这样的坑：本机装上语音依赖后 asr 变 True，而断言 asr is False 的测试就挂——
        故障只在功能开始可用之后、且只在本机出现，CI 反而照样绿。
        """
        recognizer = app.state.recognizer
        capabilities = dict(CAPABILITIES)          # 复制一份，不 mutate 模块级共享的那份
        capabilities["asr"] = recognizer is not None
        capabilities["ready"] = bool(recognizer is not None and recognizer.ready())
        # 有识别能力就同时支持文字和纯语音会话
        capabilities["input_modes"] = ["text", "voice"] if recognizer is not None else ["text"]
        return capabilities

    @app.get("/api/health")
    def health():
        return {"configured": app.state.service.adapter.configured(), "speech": speech_capabilities()}

    @app.get("/readyz")
    def readyz():
        """区分「进程活着」和「真的能用」：库可写、磁盘够、模型已配置。"""
        checks = {
            "db_writable": app.state.service.store.writable(),
            "disk_free": _disk_has_space(data_dir),
            "upstream_configured": app.state.service.adapter.configured(),
        }
        ok = all(checks.values())
        return JSONResponse({"ok": ok, "checks": checks}, status_code=200 if ok else 503)

    @app.get("/metrics")
    def metrics():
        """Prometheus 文本格式；不暴露内容，只暴露计数、延迟和运行时间。"""
        return PlainTextResponse(
            app.state.metrics.render(),
            media_type="text/plain; version=0.0.4; charset=utf-8",
        )

    @app.post("/api/login")
    def login(body: LoginInput, request: Request, response: Response):
        auth = app.state.auth
        if not auth.enabled():
            return {"user": None, "enabled": False}
        # nginx / Tunnel 反代时 client.host 通常是 127.0.0.1，限流会退化为全局计数；
        # 单用户评审场景可接受，也避免因伪造 X-Forwarded-For 绕过限制。
        client = request.client.host if request.client else "unknown"
        attempt_key = f"{client}:{body.username.strip().lower()}"
        # 同时按 IP 和 IP+用户名计数：换用户名试密码也会被 IP 维度拦住。
        attempt_keys = (f"ip:{client}", attempt_key)
        if any(auth.blocked(key) for key in attempt_keys):
            raise HTTPException(429, "登录尝试过于频繁，请稍后再试")
        if not auth.verify(body.username, body.password):
            for key in attempt_keys:
                auth.record_failure(key)
            raise HTTPException(401, "用户名或密码错误")
        for key in attempt_keys:
            auth.record_success(key)
        token = auth.issue(body.username)
        # 走 HTTPS（或 Cloudflare Tunnel 转发）时加 Secure；本机 http 不加，否则 cookie 存不住。
        secure = (request.url.scheme == "https"
                  or request.headers.get("x-forwarded-proto") == "https")
        response.set_cookie(COOKIE, token, max_age=TTL_SECONDS, httponly=True,
                            samesite="lax", secure=secure, path="/")
        # token 同时返回给原生客户端：它不用管 cookie，放进 Authorization 头即可。
        return {"user": body.username, "enabled": True, "token": token,
                "admin": is_admin(body.username)}

    @app.post("/api/join")
    def join(body: JoinInput, request: Request, response: Response):
        """邀请码开户：试用者不用账号密码，输码即进入自己的独立空间。"""
        auth = app.state.auth
        if not auth.enabled():
            raise HTTPException(400, "当前未启用登录，无需邀请码")
        if not body.consent:
            raise HTTPException(400, "请先同意数据使用说明")
        participant = app.state.participants.redeem(body.code, consent=True)
        if participant is None:
            raise HTTPException(404, "邀请码无效或已被撤销")
        user = f"{GUEST_PREFIX}{participant['id']}"
        token = auth.issue_guest(participant["id"])
        secure = (request.url.scheme == "https"
                  or request.headers.get("x-forwarded-proto") == "https")
        response.set_cookie(COOKIE, token, max_age=TTL_SECONDS, httponly=True,
                            samesite="lax", secure=secure, path="/")
        return {
            "user": user, "enabled": True, "token": token, "admin": False,
            "participant": {
                "id": participant["id"],
                "channel": participant.get("channel") or "",
                "consented_at": participant.get("consent_at"),
            },
        }

    @app.get("/api/me")
    def me(request: Request):
        auth = app.state.auth
        if not auth.enabled():
            return {"user": None, "enabled": False, "admin": False}
        user = auth.check(request_token(request))
        if user is None:
            raise HTTPException(401, "请先登录")
        return {"user": user, "enabled": True, "admin": is_admin(user)}

    @app.post("/api/logout")
    def logout(request: Request, response: Response):
        auth = app.state.auth
        if auth.enabled():
            # 只删 cookie 只让浏览器不再发送；服务端版本号 +1 才能让旧 token 真正作废。
            auth.revoke(request_token(request))
        response.delete_cookie(COOKIE, path="/")
        return {"ok": True}

    def _scope(request: Request):
        """None = 管理员/未启用鉴权（看全部）；否则只返回这个账号自己的数据。"""
        auth = app.state.auth
        if not auth.enabled():
            return None
        user = getattr(request.state, "user", None)
        return None if is_admin(user) else (user or "")

    def _actor(request: Request):
        auth = app.state.auth
        user = getattr(request.state, "user", None) if auth.enabled() else None
        admin = (not auth.enabled()) or is_admin(user)
        return user, admin

    def _resolve_images(outline: dict, request: Request) -> dict:
        user, admin = _actor(request)
        try:
            return app.state.slide_assets.resolve_outline(outline, user, admin)
        except SlideAssetError as error:
            raise HTTPException(400, str(error)) from error

    def _record_ppt(request: Request, action: str, **fields) -> None:
        """PPT 使用日志写失败不能影响用户拿到文件，最多记一条错误日志。"""
        try:
            owner = getattr(request.state, "user", None)
            app.state.service.store.record_ppt_event(owner, action, **fields)
        except Exception:
            logger.exception("PPT 使用记录写入失败")

    @app.get("/api/sessions")
    def sessions(request: Request):
        # 只读摘要列：列表页不需要完整问答和报告，避免每次刷新反序列化整库。
        return app.state.service.store.summaries(_scope(request))

    @app.get("/api/profile")
    def profile(request: Request):
        """跨场次能力画像：只聚合已生成报告的场次，不调用模型。"""
        return build_profile(app.state.service.store.list_reports(_scope(request)))

    @app.post("/api/sessions", status_code=201)
    def create_session(body: SessionInput, request: Request):
        auth = app.state.auth
        owner = getattr(request.state, "user", None) if auth.enabled() else None
        try:
            return app.state.service.create(**body.model_dump(), owner=owner)
        except ValueError as error:
            raise HTTPException(400, str(error))

    @app.get("/api/sessions/{session_id}")
    def session(session_id: str):
        # 回合进行中优先返回内存态：刷新页面时不会比流式输出慢一拍。
        try:
            return app.state.service.snapshot(session_id)
        except KeyError:
            raise HTTPException(404, "找不到面试场次")

    @app.delete("/api/sessions/{session_id}")
    def delete_session(session_id: str):
        """删除一场面试及其全部事件。正在跑的回合会先被取消。"""
        try:
            app.state.service.delete(session_id)
        except KeyError:
            raise HTTPException(404, "场次不存在")
        return {"deleted": True}

    def _check_video_url(url: str) -> str:
        value = str(url or "").strip()
        parsed = urlparse(value)
        if parsed.scheme not in ("http", "https") or not parsed.hostname:
            raise HTTPException(400, "请输入 http(s) 视频链接")
        host = parsed.hostname.lower()
        if host in ("localhost", "127.0.0.1", "::1") or host.endswith(".local"):
            raise HTTPException(400, "不支持本机或内网地址")
        try:
            address = ipaddress.ip_address(host)
            if address.is_private or address.is_loopback or address.is_link_local:
                raise HTTPException(400, "不支持本机或内网地址")
        except ValueError:
            pass
        return value

    @app.get("/api/video-cookies/status")
    def video_cookie_status(platform: str = "bilibili"):
        """本机保存的平台登录 Cookie 状态（不返回 Cookie 内容）。"""
        try:
            return app.state.video_jobs.cookie_status(platform)
        except ValueError as error:
            raise HTTPException(400, str(error)) from error

    @app.post("/api/video-cookies/{platform}/login")
    def video_cookie_login(platform: str):
        """在本机弹出浏览器窗口扫码登录，登录成功后自动保存 cookies.txt。"""
        try:
            return app.state.video_jobs.start_cookie_login(platform)
        except ValueError as error:
            raise HTTPException(400, str(error)) from error

    @app.post("/api/video-jobs")
    async def create_video_job(
            request: Request,
            url: str = Form(default=""),
            force_asr: bool = Form(default=False),
            repeat: bool = Form(default=False),
            language: str = Form(default="zh"),
            parts: str = Form(default=""),
            cookies_from_browser: str = Form(default=""),
            cookies_file: UploadFile | None = File(default=None),
            file: UploadFile | None = File(default=None)):
        """提交视频转笔记任务：URL 或上传文件二选一；立刻返回 job_id。"""
        user, _admin = _actor(request)
        lang = language if language in ("zh", "auto", "en") else "zh"
        browser = (cookies_from_browser or "").strip().lower()
        allowed_browsers = ("", "chrome", "edge", "firefox", "brave", "chromium",
                            "opera", "vivaldi", "safari")
        if browser not in allowed_browsers:
            raise HTTPException(400, "不支持的浏览器 Cookie 来源")
        cookies_bytes = None
        if cookies_file is not None:
            cookies_bytes = await cookies_file.read(2 * 1024 * 1024 + 1)
            if len(cookies_bytes) > 2 * 1024 * 1024:
                raise HTTPException(413, "cookies.txt 不能超过 2 MB")
            if not cookies_bytes:
                cookies_bytes = None
        if url.strip():
            if file is not None:
                raise HTTPException(400, "链接和文件只能选一个")
            checked = _check_video_url(url)
            from tools.video_platforms import normalize_url, validate_url
            checked = normalize_url(checked)
            try:
                validate_url(checked, parts.strip())
            except ValueError as error:
                raise HTTPException(400, str(error)) from error
            if parts.strip():
                from tools.video_to_notes import parse_parts
                try:
                    parse_parts(parts)
                except ValueError as error:
                    raise HTTPException(400, str(error)) from error
            job = app.state.video_jobs.submit_url(
                user or "", checked, language=lang, force_asr=bool(force_asr),
                parts=parts.strip(), cookies_from_browser=browser,
                cookies_bytes=cookies_bytes, repeat=repeat)
            return job
        if file is None:
            raise HTTPException(400, "请提供视频链接或上传文件")
        filename = file.filename or "video.mp4"
        manager = app.state.video_jobs
        job = manager.create_upload_job(user or "", filename)
        job_id = job["id"]
        path = manager.input_path(job_id, filename)
        size = 0
        try:
            with path.open("wb") as handle:
                while True:
                    chunk = await file.read(1024 * 1024)
                    if not chunk:
                        break
                    size += len(chunk)
                    if size > VIDEO_MAX_UPLOAD_BYTES:
                        raise HTTPException(
                            413, f"文件超过 {VIDEO_MAX_UPLOAD_BYTES // (1024 * 1024)} MB，请压缩后再传")
                    handle.write(chunk)
            if size == 0:
                raise HTTPException(400, "文件是空的")
        except HTTPException:
            manager.discard(job_id)
            raise
        except Exception:
            manager.discard(job_id)
            raise
        return manager.start_upload_job(
            job_id, path, language=lang, force_asr=bool(force_asr),
            title=Path(filename).stem[:120])

    @app.get("/api/video-history")
    def get_video_history(url: str, request: Request):
        """按 URL 查询当前账号是否处理过该视频（B站/YouTube 自动归一，忽略跟踪参数）。"""
        user, admin = _actor(request)
        entry = app.state.video_jobs.lookup_history(
            url, None if admin else (user or ""))
        return {"found": bool(entry), "entry": entry}

    @app.get("/api/video-jobs")
    def list_video_jobs(request: Request, limit: int = 20, scope: str = ""):
        """当前账号最近提交过的视频任务（倒序，不带笔记正文），用于离开页面后恢复状态。"""
        user, admin = _actor(request)
        if scope == "platforms":
            return app.state.video_jobs.history(user)
        return {"jobs": app.state.video_jobs.list_jobs(
            None if admin else (user or ""), limit=limit)}

    @app.delete("/api/video-jobs/{job_id}")
    def delete_video_job(job_id: str, request: Request):
        user, _ = _actor(request)
        try:
            deleted = app.state.video_jobs.delete_finished(job_id, user)
        except ValueError as error:
            raise HTTPException(409, str(error)) from error
        if not deleted:
            raise HTTPException(404, "找不到这个视频任务")
        return {"ok": True}

    @app.post("/api/video-jobs/{job_id}/retry-failed")
    def retry_failed_video_job(job_id: str, request: Request):
        """只重跑该任务里失败的分集（例如个别分P网络失败），返回新任务。"""
        user, admin = _actor(request)
        try:
            job = app.state.video_jobs.retry_failed(
                job_id, None if admin else (user or ""))
        except ValueError as error:
            raise HTTPException(400, str(error)) from error
        if not job:
            raise HTTPException(404, "找不到这个视频任务")
        return job

    @app.post("/api/video-jobs/{job_id}/cancel")
    def cancel_video_job(job_id: str, request: Request):
        user, admin = _actor(request)
        job = app.state.video_jobs.cancel(job_id, None if admin else (user or ""))
        if not job:
            raise HTTPException(404, "找不到这个视频任务")
        return job

    @app.post("/api/video-jobs/{job_id}/pause")
    def pause_video_job(job_id: str, request: Request):
        user, admin = _actor(request)
        job = app.state.video_jobs.pause(job_id, None if admin else (user or ""))
        if not job:
            raise HTTPException(404, "找不到这个视频任务")
        return job

    @app.post("/api/video-jobs/{job_id}/resume")
    def resume_video_job(job_id: str, request: Request):
        user, admin = _actor(request)
        job = app.state.video_jobs.resume(job_id, None if admin else (user or ""))
        if not job:
            raise HTTPException(404, "找不到这个视频任务")
        return job

    @app.get("/api/video-jobs/{job_id}")
    def get_video_job(job_id: str, request: Request):
        user, admin = _actor(request)
        job = app.state.video_jobs.get(job_id, None if admin else (user or ""))
        if not job:
            raise HTTPException(404, "找不到这个视频任务")
        return job

    @app.get("/api/video-jobs/{job_id}/episodes")
    def get_video_episodes(job_id: str, request: Request):
        """分P任务全部分集（含正文），一次请求供下载全部使用。"""
        user, admin = _actor(request)
        episodes = app.state.video_jobs.get_all_episodes(
            job_id, None if admin else (user or ""))
        if episodes is None:
            raise HTTPException(404, "找不到这个视频任务")
        return {"episodes": episodes}

    @app.get("/api/video-jobs/{job_id}/episodes/{part}")
    def get_video_episode(job_id: str, part: int, request: Request):
        """分P任务某一集已完成的笔记正文。"""
        user, admin = _actor(request)
        episode = app.state.video_jobs.get_episode(
            job_id, part, None if admin else (user or ""))
        if not episode:
            raise HTTPException(404, "找不到这一集的笔记")
        return episode

    # ---- 中国大学MOOC 课程文档转笔记 ----

    def _check_course_url(url: str) -> str:
        value = str(url or "").strip()
        parsed = urlparse(value)
        host = (parsed.hostname or "").lower()
        if parsed.scheme not in ("http", "https") or not (host == "icourse163.org" or host.endswith(".icourse163.org")):
            raise HTTPException(400, "请输入中国大学MOOC课程链接（icourse163.org）")
        return value

    @app.get("/api/course-cookies/icourse163/status")
    def course_cookie_status():
        return app.state.course_jobs.cookie_status()

    @app.post("/api/course-cookies/icourse163/login")
    def course_cookie_login(url: str = ""):
        return app.state.course_jobs.start_cookie_login(url)

    @app.post("/api/course-jobs")
    async def create_course_job(request: Request,
                                url: str = Form(default=""),
                                cookies_file: UploadFile | None = File(default=None)):
        user, _admin = _actor(request)
        checked = _check_course_url(url)
        cookies_bytes = None
        if cookies_file is not None:
            cookies_bytes = await cookies_file.read(2 * 1024 * 1024 + 1)
            if len(cookies_bytes) > 2 * 1024 * 1024:
                raise HTTPException(413, "cookies.txt 不能超过 2 MB")
            if not cookies_bytes:
                cookies_bytes = None
        try:
            return app.state.course_jobs.submit_url(user or "", checked, cookies_bytes)
        except ValueError as error:
            raise HTTPException(400, str(error)) from error

    @app.get("/api/course-jobs")
    def list_course_jobs(request: Request, limit: int = 20):
        user, admin = _actor(request)
        return {"jobs": app.state.course_jobs.list_jobs(
            None if admin else (user or ""), limit=limit)}

    @app.get("/api/course-jobs/{job_id}")
    def get_course_job(job_id: str, request: Request):
        user, admin = _actor(request)
        job = app.state.course_jobs.get(job_id, None if admin else (user or ""))
        if not job:
            raise HTTPException(404, "找不到这个课程任务")
        return job

    @app.get("/api/course-jobs/{job_id}/lessons")
    def get_course_lessons(job_id: str, request: Request):
        user, admin = _actor(request)
        lessons = app.state.course_jobs.get_lessons(job_id, None if admin else (user or ""))
        if lessons is None:
            raise HTTPException(404, "找不到这个课程任务")
        return {"lessons": lessons}

    @app.get("/api/course-jobs/{job_id}/lessons/{index}")
    def get_course_lesson(job_id: str, index: int, request: Request):
        user, admin = _actor(request)
        lesson = app.state.course_jobs.get_lesson(job_id, index, None if admin else (user or ""))
        if not lesson:
            raise HTTPException(404, "找不到这个小节的笔记")
        return lesson

    @app.post("/api/course-jobs/{job_id}/retry-failed")
    def retry_failed_course_job(job_id: str, request: Request):
        user, admin = _actor(request)
        try:
            job = app.state.course_jobs.retry_failed(
                job_id, None if admin else (user or ""))
        except ValueError as error:
            raise HTTPException(400, str(error)) from error
        if not job:
            raise HTTPException(404, "找不到这个课程任务")
        return job

    @app.post("/api/course-jobs/{job_id}/pause")
    def pause_course_job(job_id: str, request: Request):
        user, admin = _actor(request)
        job = app.state.course_jobs.pause(job_id, None if admin else (user or ""))
        if not job:
            raise HTTPException(404, "找不到这个课程任务")
        return job

    @app.post("/api/course-jobs/{job_id}/resume")
    def resume_course_job(job_id: str, request: Request):
        user, admin = _actor(request)
        job = app.state.course_jobs.resume(job_id, None if admin else (user or ""))
        if not job:
            raise HTTPException(404, "找不到这个课程任务")
        return job

    @app.post("/api/course-jobs/{job_id}/cancel")
    def cancel_course_job(job_id: str, request: Request):
        user, admin = _actor(request)
        job = app.state.course_jobs.cancel(job_id, None if admin else (user or ""))
        if not job:
            raise HTTPException(404, "找不到这个课程任务")
        return job

    @app.get("/api/fixed/options")
    def fixed_options():
        """固定题目练习可选的岗位与题量。"""
        return {"roles": fixed_question_roles()}

    @app.post("/api/import-script")
    async def import_script(file: UploadFile | None = File(default=None),
                            files: list[UploadFile] | None = File(default=None)):
        """上传讲稿（可多文件），返回合并后的纯文本。

        支持 .docx / .pptx / .pdf / .txt / .md。文本先回到输入框让学生确认和修改，
        「AI 读错了我的讲稿」要在开始追问之前就发现；多文件按上传顺序拼接。
        """
        incoming = list(files or [])
        if file is not None:
            incoming.insert(0, file)
        if not incoming:
            raise HTTPException(400, "没有收到文件")

        results = []
        for upload in incoming:
            name = upload.filename or ""
            suffix = Path(name).suffix.lower()
            # Starlette 会把大文件落到临时文件；PPTX 直接从文件对象读 zip，
            # 不把几百 MB 的图片和内嵌字体读进内存。
            size = getattr(upload, "size", None)
            if size is None:
                try:
                    upload.file.seek(0, 2)
                    size = upload.file.tell()
                    upload.file.seek(0)
                except (OSError, AttributeError):
                    size = None
            limit = SCRIPT_MAX_BYTES if suffix == ".pptx" else SCRIPT_NON_PPT_BYTES
            if size is not None and size > limit:
                raise HTTPException(
                    413, f"文件超过 {limit // (1024 * 1024)} MB，请只上传讲稿正文")
            logger.info("讲稿导入：%s（%s 字节）", name[-60:], size if size is not None else "?")
            try:
                if suffix == ".pptx":
                    results.append(extract_pptx_stream(name, upload.file, size))
                else:
                    data = await upload.read(SCRIPT_NON_PPT_BYTES + 1)
                    if len(data) > SCRIPT_NON_PPT_BYTES:
                        raise HTTPException(
                            413,
                            f"文件超过 {SCRIPT_NON_PPT_BYTES // (1024 * 1024)} MB，"
                            "请只上传讲稿正文")
                    results.append(extract_script(name, data))
            except ScriptImportError as error:
                logger.warning("讲稿导入失败：%s", error)
                raise HTTPException(400, str(error)) from error

        text = "\n\n".join(item["text"] for item in results)
        truncated = len(text) > SCRIPT_MAX_CHARS or any(item["truncated"] for item in results)
        text = text[:SCRIPT_MAX_CHARS]
        logger.info("讲稿导入成功：%d 个文件，合并 %d 字%s", len(results), len(text),
                    "（已截断）" if truncated else "")
        return {
            "text": text,
            "filename": results[0]["filename"] if len(results) == 1 else f"{len(results)} 个文件",
            "files": [{"filename": item["filename"], "chars": item["chars"]} for item in results],
            "chars": len(text),
            "truncated": truncated,
        }

    @app.post("/api/slides/image-prompt")
    def slides_image_prompt(body: ImagePromptInput, request: Request):
        """根据一页 PPT 的文字生成配图提示词；生图服务是否配置不影响这一步。"""
        bullets = [str(item or "").strip()[:80] for item in body.bullets[:6]
                   if str(item or "").strip()]
        method = getattr(app.state.service.adapter, "image_prompt", None)
        if method is not None:
            try:
                result = method(body.heading, bullets, body.note, body.theme,
                                body.position, body.focus, body.layout, body.labels)
            except Exception:
                logger.exception("配图提示词生成失败，改用模板")
                result = image_provider.fallback_image_prompt(
                    body.heading, bullets, body.theme, body.position,
                    body.focus, body.layout, body.labels)
        else:
            result = image_provider.fallback_image_prompt(
                body.heading, bullets, body.theme, body.position,
                body.focus, body.layout, body.labels)
        prompt = str(result.get("prompt") or "").strip()[:800]
        alt = (str(result.get("alt") or "").strip() or body.heading or "配图")[:120]
        labels = " ".join(str(result.get("labels") or body.labels or "").split())[:120]
        _record_ppt(request, "image_prompt", title=body.heading[:120],
                    source="model" if method is not None else "rules")
        return {"prompt": prompt, "alt": alt, "labels": labels,
                "configured": image_provider.configured(),
                "provider": image_provider.info()}

    @app.post("/api/slides/image")
    def slides_image(body: ImageGenerateInput, request: Request):
        """调用文生图服务生成一张配图并保存为资产；失败时退回当天额度。"""
        if not image_provider.configured():
            raise HTTPException(503, "未配置文生图服务，需要设置 IMAGE_PROVIDER 和 IMAGE_API_KEY")
        size = (body.size or "").strip().lower() or None
        if size and not re.fullmatch(r"\d{3,4}x\d{3,4}", size):
            raise HTTPException(400, "图片尺寸格式应为 1024x1024")
        user, admin = _actor(request)
        slots = app.state.image_slots
        if not slots.acquire(blocking=False):
            raise HTTPException(503, "正在生成其他图片，请稍后再试")
        charged = False
        store = app.state.service.store
        limit = env_int("DAILY_IMAGE_LIMIT", 10)
        try:
            if user and not admin:
                if not store.consume_quota(user, "images", limit):
                    raise HTTPException(
                        429, f"这个账号今天的配图次数已用完（{limit} 张/天），请明天再试")
                charged = True
            try:
                data = image_provider.generate(body.prompt, size)
            except image_provider.ImageProviderError as error:
                if charged:
                    store.refund_quota(user, "images")
                raise HTTPException(503, str(error)) from error
            except Exception:
                if charged:
                    store.refund_quota(user, "images")
                logger.exception("配图生成异常")
                raise HTTPException(500, "配图生成失败，请稍后再试") from None
            try:
                asset = app.state.slide_assets.save_bytes(
                    user, data, prompt=body.prompt, source="ai")
            except SlideAssetError as error:
                if charged:
                    store.refund_quota(user, "images")
                raise HTTPException(400, str(error)) from error
            _record_ppt(request, "image", source=image_provider.info().get("provider", ""),
                        bytes_size=len(data))
            remaining = None
            if user and not admin:
                remaining = max(0, limit - store.quota_used(user, "images"))
            return {"asset": asset, "remaining": remaining}
        finally:
            slots.release()

    @app.post("/api/slides/image-upload")
    async def slides_image_upload(request: Request, file: UploadFile = File(...)):
        """用户上传自己的图片作为配图；不消耗 AI 生图额度。"""
        raw = await file.read(MAX_UPLOAD_IMAGE_BYTES + 1)
        if not raw:
            raise HTTPException(400, "图片是空的")
        if len(raw) > MAX_UPLOAD_IMAGE_BYTES:
            raise HTTPException(
                413, f"图片超过 {MAX_UPLOAD_IMAGE_BYTES // (1024 * 1024)} MB，请压缩后再试")
        user, _ = _actor(request)
        try:
            asset = app.state.slide_assets.save_bytes(
                user, raw, source="upload")
        except SlideAssetError as error:
            raise HTTPException(400, str(error)) from error
        _record_ppt(request, "image_upload", bytes_size=len(raw))
        return {"asset": asset}

    @app.get("/api/slides/assets/{asset_id}")
    def slides_asset(asset_id: str, request: Request):
        store = app.state.slide_assets
        asset = store.get(asset_id)
        if not asset:
            raise HTTPException(404, "配图不存在或已过期")
        user, admin = _actor(request)
        try:
            store.assert_owner(asset, user, admin)
            path = store.file_path(asset_id)
        except SlideAssetError:
            raise HTTPException(404, "配图不存在或已过期") from None
        return FileResponse(path, media_type="image/jpeg",
                            headers={"Cache-Control": "private, max-age=3600"})

    @app.post("/api/slides/preview")
    def slides_preview(body: SlideBuildInput, request: Request):
        """把大纲渲染成逐页 JPEG，供大纲页预览。"""
        if len(json.dumps(body.outline, ensure_ascii=False)) > 60000:
            raise HTTPException(400, "大纲过大")
        outline = normalize_outline(body.outline, body.title)
        if not outline["slides"]:
            raise HTTPException(400, "大纲里没有页面")
        outline = _resolve_images(outline, request)
        slots = app.state.preview_slots
        if not slots.acquire(blocking=False):
            raise HTTPException(503, "正在渲染上一份预览，请稍后再试")
        try:
            pages = preview_pages(outline, body.theme)
        except SlideError as error:
            raise HTTPException(503, str(error)) from error
        finally:
            slots.release()
        _record_ppt(request, "preview", theme=body.theme,
                    pages=len(outline["slides"]), title=outline["title"])
        return {
            "count": len(pages),
            "pages": [base64.b64encode(page).decode("ascii") for page in pages],
        }

    @app.post("/api/slides/outline")
    def slides_outline(body: SlideOutlineInput, request: Request):
        """把讲稿整理成可编辑的 PPT 大纲；模型不可用时用规则兜底。"""
        raw = None
        outliner = getattr(app.state.service.adapter, "outline", None)
        slots = app.state.slides_outline_slots
        if outliner is not None and slots.acquire(blocking=False):
            try:
                raw = outliner(body.text, body.structure, body.title)
            except Exception:
                logger.exception("PPT 大纲生成失败，改用规则大纲")
            finally:
                slots.release()
        outline = normalize_outline(raw, body.title) if raw else None
        source = "model" if outline and outline["slides"] else "rules"
        if not outline or not outline["slides"]:
            try:
                outline = fallback_outline(body.text, body.title)
            except SlideError as error:
                raise HTTPException(400, str(error)) from error
            source = "rules"
        _record_ppt(request, "outline", pages=len(outline["slides"]),
                    title=outline["title"], source=source, chars=len(body.text))
        user, _ = _actor(request)
        project = app.state.service.store.create_slide_project(
            owner=user or "", outline=outline, theme=resolve_theme(body.theme),
            script=body.text, structure=body.structure)
        return {"outline": outline, "project_id": project.get("id")}

    @app.get("/api/slides/projects")
    def list_slide_projects(request: Request):
        """当前账号保存过的 PPT 大纲历史（管理员/本地无鉴权看全部）。"""
        return app.state.service.store.list_slide_projects(_scope(request))

    @app.get("/api/slides/projects/{project_id}")
    def get_slide_project(project_id: str, request: Request):
        user, admin = _actor(request)
        project = app.state.service.store.get_slide_project(
            project_id, None if admin else (user or ""))
        if not project:
            raise HTTPException(404, "找不到这份 PPT 大纲")
        return project

    @app.put("/api/slides/projects/{project_id}")
    def update_slide_project(project_id: str, body: SlideProjectUpdate, request: Request):
        user, admin = _actor(request)
        outline = None
        title = body.title
        if body.outline is not None:
            outline = normalize_outline(body.outline, body.title or "",
                                        allow_image_draft=True)
            if not outline["slides"]:
                raise HTTPException(400, "大纲里没有页面")
            title = outline["title"]
        theme = resolve_theme(body.theme) if body.theme is not None else None
        project = app.state.service.store.update_slide_project(
            project_id, None if admin else (user or ""),
            outline=outline, theme=theme, title=title)
        if not project:
            raise HTTPException(404, "找不到这份 PPT 大纲")
        return {"id": project["id"], "title": project["title"],
                "theme": project["theme"], "updated_at": project["updated_at"]}

    @app.delete("/api/slides/projects/{project_id}")
    def delete_slide_project(project_id: str, request: Request):
        user, admin = _actor(request)
        deleted = app.state.service.store.delete_slide_project(
            project_id, None if admin else (user or ""))
        if not deleted:
            raise HTTPException(404, "找不到这份 PPT 大纲")
        return {"deleted": True}

    @app.post("/api/slides")
    def slides_build(body: SlideBuildInput, request: Request):
        """把用户确认过的大纲渲染成 .pptx。"""
        if len(json.dumps(body.outline, ensure_ascii=False)) > 60000:
            raise HTTPException(400, "大纲过大")
        outline = normalize_outline(body.outline, body.title)
        if not outline["slides"]:
            raise HTTPException(400, "大纲里没有页面")
        outline = _resolve_images(outline, request)
        slots = app.state.slides_build_slots
        if not slots.acquire(blocking=False):
            raise HTTPException(503, "正在生成其他 PPT，请稍后再试")
        try:
            user = (getattr(request.state, "user", None)
                    if app.state.auth.enabled() else None)
            limit = env_int("DAILY_SLIDES_LIMIT", 10)
            if (user and not is_admin(user)
                    and not app.state.service.store.consume_quota(user, "slides", limit)):
                raise HTTPException(
                    429, f"这个账号今天的 PPT 生成次数已用完（{limit} 份/天），请明天再试")
            data = render_pptx(outline, body.theme)
            _record_ppt(request, "build", theme=body.theme,
                        pages=len(outline["slides"]), title=outline["title"],
                        bytes_size=len(data))
        except SlideError as error:
            raise HTTPException(503, str(error)) from error
        finally:
            slots.release()
        safe = re.sub(r"[^\w一-鿿.-]+", "_", outline["title"])[:80] or "答辩汇报"
        name = f"{safe}.pptx"
        return Response(
            content=data,
            media_type=PPTX_MIME,
            headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(name)}"},
        )

    @app.post("/api/sessions/{session_id}/summary-card")
    def summary_card(session_id: str, body: SummaryRefresh | None = None):
        """生成摘要卡：AI 对讲稿的理解清单 + 缺少证据的地方。"""
        try:
            card = app.state.service.summary_card(
                session_id, refresh=bool(body and body.refresh))
        except KeyError:
            raise HTTPException(404, "找不到面试场次")
        except ValueError as error:
            raise HTTPException(409, str(error))
        return {"summary_card": card}

    @app.patch("/api/sessions/{session_id}/summary-card")
    def edit_summary_card(session_id: str, body: SummaryPatch):
        """学生逐条确认 / 驳回 / 改写摘要卡的理解。"""
        try:
            card = app.state.service.patch_summary_card(
                session_id,
                claims=[item.model_dump() for item in body.claims],
                open_questions=[item.model_dump() for item in body.open_questions])
        except KeyError:
            raise HTTPException(404, "找不到面试场次")
        except ValueError as error:
            raise HTTPException(409, str(error))
        return {"summary_card": card}

    @app.post("/api/sessions/{session_id}/summary-card/confirm")
    def confirm_summary_card(session_id: str):
        """确认摘要卡，并把确认结果转成下一场的定向检验点。"""
        try:
            return app.state.service.confirm_summary_card(session_id)
        except KeyError:
            raise HTTPException(404, "找不到面试场次")
        except ValueError as error:
            raise HTTPException(409, str(error))

    @app.get("/api/sessions/{session_id}/report")
    def report(session_id: str):
        result = get_session(session_id)["report"]
        if result is None:
            raise HTTPException(404, "报告尚未生成")
        return result

    @app.get("/api/sessions/{session_id}/report.md")
    def report_markdown(session_id: str):
        session = get_session(session_id)
        result = session["report"]
        if result is None:
            raise HTTPException(404, "报告尚未生成")
        return Response(
            content=to_markdown(result, session.get("scene") or ""),
            media_type="text/markdown; charset=utf-8",
            headers={
                "Content-Disposition": f'attachment; filename="interview-report-{session_id[:8]}.md"'
            },
        )

    @app.get("/api/sessions/{session_id}/report.pdf")
    def report_pdf(session_id: str):
        session = get_session(session_id)
        result = session["report"]
        if result is None:
            raise HTTPException(404, "报告尚未生成")
        return Response(
            content=to_pdf(result, session.get("scene") or ""),
            media_type="application/pdf",
            headers={
                "Content-Disposition": f'attachment; filename="interview-report-{session_id[:8]}.pdf"'
            },
        )

    @app.post("/api/sessions/{session_id}/transcribe")
    async def transcribe(session_id: str, request: Request):
        """把一段录音转成文字。**不写入会话**——文字回给前端填进输入框，由用户确认后再走 answer 提交。

        因此这里不碰 service.lock、也不走 service.executor（那是轮次专用的单线程队列）：
        推理要跑十几秒，占住它们会把事件循环和正在流式的轮次一起冻住。
        """
        recognizer = app.state.recognizer
        if recognizer is None:
            raise HTTPException(503, "本机未启用语音识别（需安装 requirements-speech.txt）")
        state = get_session(session_id)
        if state["status"] == "completed":
            raise HTTPException(409, "这场面试已完成，不能再录入回答")

        mime_type = (request.headers.get("content-type") or "").split(";")[0].strip().lower()
        if mime_type and not any(mime_type.startswith(t) for t in AUDIO_TYPES):
            raise HTTPException(415, f"不支持的音频类型：{mime_type}")
        declared = request.headers.get("content-length")
        if declared and declared.isdigit() and int(declared) > MAX_AUDIO_BYTES:
            raise HTTPException(413, "录音太长了，请分段提交")
        audio = await request.body()
        if not audio:
            raise HTTPException(400, "没有收到音频数据")
        if len(audio) > MAX_AUDIO_BYTES:
            raise HTTPException(413, "录音太长了，请分段提交")

        slots = app.state.transcribe_slots
        if not await _acquire_slot(slots):
            raise HTTPException(503, "语音识别正在处理其他录音，请几秒后再试")

        async def chunks():
            yield audio

        text, utterance_id = "", ""
        try:
            async for transcript in recognizer.transcribe(
                    chunks(), mime_type=mime_type or "application/octet-stream"):
                text, utterance_id = transcript.text, transcript.utterance_id
                if transcript.final:
                    break
        except Exception:
            # 不把底层异常细节回给浏览器（和 service.public_error 同样的考虑）
            logging.getLogger(__name__).exception("Transcribe failed for session %s", session_id)
            raise HTTPException(500, "语音识别失败，请检查后端日志")
        finally:
            slots.release()
        return {"text": text, "utterance_id": utterance_id}

    @app.post("/api/speech/warmup")
    async def warmup():
        """显式加载语音模型。首次可能要下载几百 MB，所以不在服务启动时做，由用户触发。"""
        recognizer = app.state.recognizer
        if recognizer is None:
            raise HTTPException(503, "本机未启用语音识别（需安装 requirements-speech.txt）")
        try:
            await asyncio.to_thread(recognizer.warmup)
        except Exception:
            logging.getLogger(__name__).exception("Speech warmup failed")
            raise HTTPException(500, "语音模型加载失败，请检查后端日志")
        return speech_capabilities()

    @app.websocket("/api/sessions/{session_id}/ws")
    async def socket(websocket: WebSocket, session_id: str):
        auth = app.state.auth
        user = auth.check(websocket_token(websocket)) if auth.enabled() else None
        if auth.enabled() and user is None:
            # reason 让前端能区分「没登录」和「场次不存在」
            await websocket.close(code=1008, reason="unauthorized")
            return
        if user and user.startswith(GUEST_PREFIX):
            participant = app.state.participants.get(user[len(GUEST_PREFIX):])
            if not participant or participant.get("revoked"):
                await websocket.close(code=1008, reason="unauthorized")
                return
        origin = websocket.headers.get("origin")
        if origin and origin not in _allowed_origins(websocket):
            await websocket.close(code=1008)
            return
        service = app.state.service
        try:
            state = service.snapshot(session_id)
        except KeyError:
            await websocket.close(code=1008)
            return
        if auth.enabled() and not is_admin(user) and state.get("owner") != user:
            await websocket.close(code=1008)
            return
        await websocket.accept()

        # 回合线程只往这个队列投事件；发送统一由一个 task 串行做，
        # 避免「接收命令的 task」和「推送事件的 task」同时写 socket。
        outgoing: asyncio.Queue = asyncio.Queue()
        loop = asyncio.get_running_loop()

        def on_event(event):
            if loop.is_closed():
                return
            try:
                loop.call_soon_threadsafe(outgoing.put_nowait, event)
            except RuntimeError:
                logging.getLogger(__name__).debug("WebSocket 已关闭，丢弃事件")

        unsubscribe = service.listen(session_id, on_event)
        await websocket.send_json({"type": "session.snapshot", "seq": state.get("seq", 0),
                                   "data": state})
        last_snapshot = (state.get("seq", 0), state.get("active_turn"),
                         len(state.get("messages") or []),
                         ((state.get("messages") or [{}])[-1].get("text", "")))

        async def push():
            nonlocal last_snapshot
            while True:
                event = await outgoing.get()
                if event.get("type") == "session.snapshot":
                    data = event.get("data") or {}
                    messages = data.get("messages") or []
                    key = (event.get("seq", 0), data.get("active_turn"), len(messages),
                           messages[-1].get("text", "") if messages else "")
                    if key == last_snapshot:
                        continue
                    last_snapshot = key
                await websocket.send_json(event)

        async def receive():
            nonlocal last_snapshot
            while True:
                # 事件驱动：不再每 100ms 轮询数据库，也不再重复发全量快照。
                raw = await websocket.receive_text()
                if len(raw) > 64000:
                    await websocket.close(code=1009)
                    return
                try:
                    command = Command.model_validate_json(raw)
                    # 重连后可能用同一 request_id 重发命令；submit 返回原状态时，
                    # 客户端仍需要一份快照作为确认，不能按「内容相同」跳过。
                    last_snapshot = None
                    # submit 会加锁、读写 SQLite；放到线程里，别卡事件循环。
                    await asyncio.to_thread(
                        service.submit, session_id, **command.model_dump())
                    await outgoing.put({"type": "command.accepted",
                                        "request_id": command.request_id})
                    # 用内存态而不是 submit 的返回值：worker 可能已经推了增量，
                    # 晚到的旧快照会把前端刚追加的文字覆盖掉。
                    state = service.snapshot(session_id)
                    await outgoing.put({"type": "session.snapshot",
                                        "seq": state.get("seq", 0), "data": state})
                except (ValueError, ValidationError, json.JSONDecodeError) as exc:
                    await outgoing.put({"type": "command.error", "data": {"message": str(exc)}})

        tasks = [asyncio.create_task(push()), asyncio.create_task(receive())]
        try:
            done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
            for task in done:
                if task.cancelled():
                    continue
                error = task.exception()
                if error is not None and not isinstance(error, WebSocketDisconnect):
                    logging.getLogger(__name__).warning(
                        "WebSocket 会话异常：%s：%r", session_id, error)
        finally:
            unsubscribe()
            for task in tasks:
                task.cancel()
            try:
                # The worker persists its result even if the browser closes.
                await asyncio.gather(*tasks, return_exceptions=True)
            except asyncio.CancelledError:
                logging.getLogger(__name__).debug("WebSocket 父任务已取消，跳过清理等待")

    dist = ROOT / "frontend" / "dist"
    if (dist / "assets").is_dir():
        app.mount("/assets", StaticFiles(directory=dist / "assets"), name="assets")
    # PWA 资源：manifest、Service Worker、图标。它们必须在站点根路径下，
    # 否则浏览器不认（scope 也会不对）。
    if (dist / "icons").is_dir():
        app.mount("/icons", StaticFiles(directory=dist / "icons"), name="icons")
    # 版式画廊的示例图（构建时由 public/layouts 复制进 dist）
    if (dist / "layouts").is_dir():
        app.mount("/layouts", StaticFiles(directory=dist / "layouts"), name="layouts")

    @app.get("/manifest.webmanifest")
    def manifest():
        path = dist / "manifest.webmanifest"
        if not path.is_file():
            raise HTTPException(404, "前端尚未构建")
        return FileResponse(path, media_type="application/manifest+json")

    @app.get("/sw.js")
    def service_worker():
        path = dist / "sw.js"
        if not path.is_file():
            raise HTTPException(404, "前端尚未构建")
        # 不能缓存：浏览器一天只检查一次更新，缓存住会让修复迟迟到不了用户
        return FileResponse(path, media_type="text/javascript",
                            headers={"Cache-Control": "no-cache"})

    @app.get("/")
    def index():
        if not (dist / "index.html").is_file():
            raise HTTPException(503, "请先在 frontend 执行 npm install 和 npm run build")
        return FileResponse(dist / "index.html")

    return app


app = create_app()
