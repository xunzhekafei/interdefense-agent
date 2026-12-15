# -*- coding: utf-8 -*-
"""文生图供应商适配。

只做一件事：给一段提示词，返回图片字节。具体用哪家由环境变量决定，
没有配置时明确报错，不偷偷用本地假图。支持：

- zhipu：智谱 CogView（默认 base https://open.bigmodel.cn/api/paas/v4）
- ark：火山方舟 Seedream（默认 base https://ark.cn-beijing.volces.com/api/v3）
- siliconflow：SiliconFlow（默认 base https://api.siliconflow.cn/v1）
- openai_compatible：任意 OpenAI 风格的 /images/generations
- placeholder：本地渐变占位图，仅用于开发和离线测试
- volc_visual：火山引擎「图像生成大模型 / 智能视觉服务」通用文生图
  （visual.volcengineapi.com，AK/SK V4 签名，req_key，默认 high_aes_general_v30l_zt2i）

环境变量：IMAGE_PROVIDER / IMAGE_API_KEY / IMAGE_BASE_URL / IMAGE_MODEL / IMAGE_SIZE；
volc_visual 额外使用 VOLC_ACCESS_KEY / VOLC_SECRET_KEY / VOLC_VISUAL_REQ_KEY。
"""
import base64
import datetime
import hashlib
import hmac
import io
import json
import logging
import os
import urllib.error
import urllib.request

from settings import env_int

logger = logging.getLogger(__name__)

DEFAULT_BASE_URLS = {
    "zhipu": "https://open.bigmodel.cn/api/paas/v4",
    "ark": "https://ark.cn-beijing.volces.com/api/v3",
    "siliconflow": "https://api.siliconflow.cn/v1",
    "openai_compatible": "https://api.openai.com/v1",
}
DEFAULT_MODELS = {
    "zhipu": "cogview-3-flash",
    "ark": "doubao-seedream-5-0-flash-260915",
    "siliconflow": "Kwai-Kolors/Kolors",
    "openai_compatible": "gpt-image-1",
}
DEFAULT_SIZES = {
    "zhipu": "1344x768",
    "ark": "1280x720",
    "siliconflow": "1280x720",
    "openai_compatible": "1024x1024",
}
MAX_IMAGE_DOWNLOAD = 20 * 1024 * 1024


class ImageProviderError(RuntimeError):
    """给用户看的生图错误，不包含密钥或上游原始响应。"""


def _provider() -> str:
    return (os.environ.get("IMAGE_PROVIDER") or "").strip().lower()


def _api_key() -> str:
    return (os.environ.get("IMAGE_API_KEY") or "").strip()


def configured() -> bool:
    provider = _provider()
    if provider == "placeholder":
        return True
    if provider == "volc_visual":
        return bool(os.environ.get("VOLC_ACCESS_KEY", "").strip()
                    and os.environ.get("VOLC_SECRET_KEY", "").strip())
    return provider in DEFAULT_BASE_URLS and bool(_api_key())


def info() -> dict:
    provider = _provider() or "none"
    if provider == "volc_visual":
        model = os.environ.get("VOLC_VISUAL_REQ_KEY") or "high_aes_general_v30l_zt2i"
    else:
        model = os.environ.get("IMAGE_MODEL") or DEFAULT_MODELS.get(provider, "")
    return {
        "provider": provider,
        "configured": configured(),
        "model": model,
        "size": (os.environ.get("IMAGE_SIZE") or DEFAULT_SIZES.get(provider, "1024x1024")),
    }


STYLE_HINTS = {
    "classic": "米白与深绿色调的清新扁平插画，构图干净",
    "paper": "手绘线稿与纸张质感，低饱和暖灰配色",
    "mono": "黑白灰极简几何插画，强对比、留白充足",
    "warm": "橙黄与米色的温暖扁平插画，柔和光线",
    "neon": "深色背景上点缀青色与紫色光影；这只是配色，画面主体必须按本页内容设计，不要默认画电路板、芯片或数据光流",
    "blue": "蓝白配色的扁平插画，干净、现代、理性",
    "red": "红金配色的国潮扁平插画，庄重、热烈、有仪式感",
}


def label_rule(labels: str) -> str:
    """把图中要出现的短标签变成固定的提示词约束；没有标签时要求无字。"""
    text = " ".join(str(labels or "").split()).strip()
    if text:
        return (f"\n画面中必须清晰、准确、逐字出现以下中文文字（短标签，不要改字、不要缺字）："
                f"{text}。除这些文字外，画面中不要出现其他文字、字母、数字、logo、水印或边框。")
    return "\n画面中不要出现任何文字、字母、数字、logo、水印或边框。"


def fallback_image_prompt(heading: str, bullets=None, theme: str = "",
                          position: str = "side", focus: str = "",
                          layout: str = "", labels: str = "") -> dict:
    """模型不可用时的提示词兜底：把本页标题和要点拼成一段可用的描述。"""
    heading = str(heading or "").strip()
    points = [str(item or "").strip() for item in (bullets or []) if str(item or "").strip()]
    subject = heading or "项目汇报主题"
    detail = "；".join(points[:4])
    style = STYLE_HINTS.get(str(theme or "").strip().lower(),
                            STYLE_HINTS["classic"])
    composition = ("16:9 横幅构图，主体偏右，左侧留出文字空间"
                   if position != "full" else "16:9 横幅构图，主体居中，四周留白")
    extra = f"用户特别希望表现：{str(focus).strip()}。" if str(focus or "").strip() else ""
    labels_text = " ".join(str(labels or "").split()).strip()[:120]
    prompt = (f"{subject}。{detail + '。' if detail else ''}{extra}"
              f"按本页实际内容设计画面主体，配色参考：{style}。{composition}。"
              "不要出现真实人物正脸和可识别的注册商标。"
              + label_rule(labels_text))
    return {"prompt": prompt[:800], "alt": subject[:120], "labels": labels_text}


def _timeout() -> int:
    return max(10, env_int("IMAGE_TIMEOUT", 90))


def _endpoint(provider: str) -> str:
    base = (os.environ.get("IMAGE_BASE_URL") or DEFAULT_BASE_URLS[provider]).rstrip("/")
    return f"{base}/images/generations"


def _post_json(url: str, payload: dict, api_key: str) -> dict:
    request = urllib.request.Request(
        url,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
            "User-Agent": "InterDefense-Studio/1.0",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=_timeout()) as response:
            raw = response.read()
    except urllib.error.HTTPError as error:
        detail = ""
        try:
            detail = error.read(2000).decode("utf-8", "ignore")
        except Exception:
            logger.debug("无法读取文生图错误响应体", exc_info=True)
        logger.warning("文生图接口返回 HTTP %s：%s", error.code, detail[:300])
        code = ""
        try:
            parsed = json.loads(detail)
            nested = parsed.get("error") if isinstance(parsed, dict) else {}
            if isinstance(nested, dict):
                code = str(nested.get("code") or "")
        except (ValueError, TypeError):
            parsed = {}
        if ("InvalidEndpointOrModel" in code or "ModelNotOpen" in code
                or (error.code == 404 and "model" in detail.lower())):
            raise ImageProviderError(
                "模型未开通或 API Key 无权访问：请到服务商控制台确认已开通该模型，"
                "或把 IMAGE_MODEL 改成推理接入点 ID（ep-...）后再试") from None
        if error.code in (401, 403):
            raise ImageProviderError("文生图 API Key 无效或没有权限，请检查 IMAGE_API_KEY") from None
        if error.code == 429:
            raise ImageProviderError("文生图服务当前请求过多或余额不足，请稍后再试") from None
        raise ImageProviderError(f"文生图服务返回错误（HTTP {error.code}），请稍后再试") from None
    except (urllib.error.URLError, TimeoutError, OSError):
        raise ImageProviderError("文生图服务连接失败或超时，请稍后再试") from None
    try:
        data = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise ImageProviderError("文生图服务返回了无法解析的内容") from None
    if not isinstance(data, dict):
        raise ImageProviderError("文生图服务返回格式异常")
    return data


def _download(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": "InterDefense-Studio/1.0"})
    try:
        with urllib.request.urlopen(request, timeout=_timeout()) as response:
            data = response.read(MAX_IMAGE_DOWNLOAD + 1)
    except (urllib.error.URLError, TimeoutError, OSError):
        raise ImageProviderError("图片下载失败，请稍后再试") from None
    if len(data) > MAX_IMAGE_DOWNLOAD:
        raise ImageProviderError("生成的图片文件过大")
    return data


def _extract_image(data: dict) -> bytes:
    items = data.get("data")
    if not isinstance(items, list) or not items:
        items = data.get("images")
    if not isinstance(items, list) or not items or not isinstance(items[0], dict):
        message = str(data.get("error") or data.get("message") or "没有返回图片")
        raise ImageProviderError(f"文生图服务没有返回图片：{message[:120]}")
    item = items[0]
    encoded = item.get("b64_json") or item.get("b64")
    if encoded:
        try:
            return base64.b64decode(encoded)
        except (ValueError, TypeError):
            raise ImageProviderError("文生图服务返回的图片编码无效") from None
    url = item.get("url")
    if isinstance(url, str) and url.startswith(("http://", "https://")):
        return _download(url)
    raise ImageProviderError("文生图服务没有返回可用的图片地址")


def _placeholder(size: str) -> bytes:
    """离线占位图：渐变 + 几何色块，用来跑通链路；不是 AI 生成。"""
    from PIL import Image, ImageDraw

    try:
        width, height = (int(part) for part in size.lower().split("x", 1))
    except ValueError:
        width, height = 1024, 576
    width, height = max(256, min(width, 2048)), max(256, min(height, 2048))
    image = Image.new("RGB", (width, height), (239, 244, 240))
    draw = ImageDraw.Draw(image)
    for y in range(height):
        ratio = y / max(1, height - 1)
        color = (int(226 - 60 * ratio), int(238 - 40 * ratio), int(230 - 30 * ratio))
        draw.line([(0, y), (width, y)], fill=color)
    draw.ellipse([int(width * 0.55), int(height * 0.18),
                  int(width * 0.88), int(height * 0.52)], fill=(202, 115, 73))
    draw.rounded_rectangle([int(width * 0.08), int(height * 0.62),
                            int(width * 0.5), int(height * 0.82)],
                           radius=24, fill=(47, 81, 75))
    buffer = io.BytesIO()
    image.save(buffer, "JPEG", quality=85, optimize=True)
    return buffer.getvalue()


VOLC_VISUAL_HOST = "visual.volcengineapi.com"
VOLC_VISUAL_QUERY = "Action=CVProcess&Version=2022-08-31"
VOLC_VISUAL_URL = f"https://{VOLC_VISUAL_HOST}/?{VOLC_VISUAL_QUERY}"


def _volc_sign(ak: str, sk: str, body: bytes, now: datetime.datetime | None = None) -> dict:
    """火山引擎 V4 签名（Region=cn-north-1, Service=cv，固定签名头）。"""
    now = now or datetime.datetime.now(datetime.timezone.utc)
    x_date = now.strftime("%Y%m%dT%H%M%SZ")
    short_date = now.strftime("%Y%m%d")
    payload_hash = hashlib.sha256(body).hexdigest()
    signed_headers = "content-type;host;x-content-sha256;x-date"
    canonical_headers = (
        "content-type:application/json\n"
        f"host:{VOLC_VISUAL_HOST}\n"
        f"x-content-sha256:{payload_hash}\n"
        f"x-date:{x_date}\n"
    )
    canonical_request = (
        "POST\n/\n" + VOLC_VISUAL_QUERY + "\n" + canonical_headers + "\n"
        + signed_headers + "\n" + payload_hash
    )
    credential_scope = f"{short_date}/cn-north-1/cv/request"
    string_to_sign = (
        "HMAC-SHA256\n" + x_date + "\n" + credential_scope + "\n"
        + hashlib.sha256(canonical_request.encode("utf-8")).hexdigest()
    )

    def sign(key: bytes, message: str) -> bytes:
        return hmac.new(key, message.encode("utf-8"), hashlib.sha256).digest()

    k_date = sign(sk.encode("utf-8"), short_date)
    k_region = sign(k_date, "cn-north-1")
    k_service = sign(k_region, "cv")
    k_signing = sign(k_service, "request")
    signature = hmac.new(k_signing, string_to_sign.encode("utf-8"),
                         hashlib.sha256).hexdigest()
    return {
        "Content-Type": "application/json",
        "Host": VOLC_VISUAL_HOST,
        "X-Date": x_date,
        "X-Content-Sha256": payload_hash,
        "Authorization": (
            f"HMAC-SHA256 Credential={ak}/{credential_scope}, "
            f"SignedHeaders={signed_headers}, Signature={signature}"
        ),
    }


def _volc_visual_size(size: str) -> tuple[int, int]:
    try:
        width, height = (int(part) for part in str(size).lower().split("x", 1))
    except ValueError:
        width, height = 1280, 720
    width = max(512, min(2048, width))
    height = max(512, min(2048, height))
    if width * height > 2048 * 2048:
        height = max(512, (2048 * 2048) // width)
    return width, height


def _volc_visual_generate(text: str, size: str) -> bytes:
    ak = os.environ.get("VOLC_ACCESS_KEY", "").strip()
    sk = os.environ.get("VOLC_SECRET_KEY", "").strip()
    if not ak or not sk:
        raise ImageProviderError(
            "未配置火山引擎 Access Key / Secret Key（VOLC_ACCESS_KEY / VOLC_SECRET_KEY）")
    req_key = os.environ.get("VOLC_VISUAL_REQ_KEY") or "high_aes_general_v30l_zt2i"
    width, height = _volc_visual_size(size)
    payload = {
        "req_key": req_key,
        "prompt": text,
        "width": width,
        "height": height,
        "scale": 2.5,
        "seed": -1,
        "use_pre_llm": False,
    }
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(
        VOLC_VISUAL_URL, data=body, headers=_volc_sign(ak, sk, body), method="POST")
    try:
        with urllib.request.urlopen(request, timeout=_timeout()) as response:
            raw = response.read()
    except urllib.error.HTTPError as error:
        detail = ""
        try:
            detail = error.read(1000).decode("utf-8", "ignore")
        except Exception:
            logger.debug("无法读取视觉服务错误响应体", exc_info=True)
        logger.warning("视觉服务返回 HTTP %s：%s", error.code, detail[:300])
        raise ImageProviderError(f"视觉服务返回错误（HTTP {error.code}），请稍后再试") from None
    except (urllib.error.URLError, TimeoutError, OSError):
        raise ImageProviderError("视觉服务连接失败或超时，请稍后再试") from None
    try:
        data = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise ImageProviderError("视觉服务返回了无法解析的内容") from None
    if not isinstance(data, dict):
        raise ImageProviderError("视觉服务返回格式异常")
    code = data.get("code")
    if code not in (0, 10000, None):
        message = str(data.get("message") or f"code {code}")[:120]
        if code in (50400, 50401):
            raise ImageProviderError(
                f"视觉服务提示模型未开通或 req_key 未启用（{code}）：请在控制台开通对应服务并确认 req_key = {req_key}")
        if code == 50413:
            raise ImageProviderError("提示词触发内容安全审核，请修改描述后再试")
        raise ImageProviderError(f"视觉服务返回错误（code {code}）：{message}")
    nested = data.get("data") or {}
    encoded = nested.get("binary_data_base64") or data.get("binary_data_base64")
    if isinstance(encoded, list):
        encoded = encoded[0] if encoded else None
    if isinstance(encoded, str) and encoded:
        try:
            return base64.b64decode(encoded)
        except (ValueError, TypeError):
            raise ImageProviderError("视觉服务返回的图片编码无效") from None
    urls = nested.get("image_urls") or data.get("image_urls") or []
    if isinstance(urls, list) and urls and isinstance(urls[0], str):
        return _download(urls[0])
    raise ImageProviderError("视觉服务没有返回图片")


def generate(prompt: str, size: str | None = None) -> bytes:
    """按当前配置生成一张图；失败抛 ImageProviderError。"""
    text = str(prompt or "").strip()
    if not text:
        raise ImageProviderError("图片提示词不能为空")
    provider = _provider()
    if provider in ("", "none", "off"):
        raise ImageProviderError(
            "未配置文生图服务，请设置 IMAGE_PROVIDER / IMAGE_API_KEY 后重启后端")
    chosen_size = (size or os.environ.get("IMAGE_SIZE") or DEFAULT_SIZES.get(provider)
                   or "1024x1024")
    if provider == "placeholder":
        return _placeholder(chosen_size)
    if provider == "volc_visual":
        return _volc_visual_generate(text, chosen_size)
    if provider not in DEFAULT_BASE_URLS:
        raise ImageProviderError(f"不支持的文生图服务：{provider}")
    api_key = _api_key()
    if not api_key:
        raise ImageProviderError(
            "未配置文生图密钥，请设置 IMAGE_API_KEY 后重启后端")
    model = os.environ.get("IMAGE_MODEL") or DEFAULT_MODELS[provider]
    url = _endpoint(provider)
    if provider == "zhipu":
        payload = {"model": model, "prompt": text, "size": chosen_size}
    elif provider == "ark":
        payload = {"model": model, "prompt": text, "size": chosen_size,
                   "output_format": "jpeg", "response_format": "url",
                   "watermark": False}
    elif provider == "siliconflow":
        payload = {"model": model, "prompt": text, "image_size": chosen_size,
                   "batch_size": 1}
    else:
        payload = {"model": model, "prompt": text, "size": chosen_size, "n": 1}
    data = _post_json(url, payload, api_key)
    return _extract_image(data)
