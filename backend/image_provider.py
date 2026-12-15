# -*- coding: utf-8 -*-
"""文生图供应商适配。

只做一件事：给一段提示词，返回图片字节。具体用哪家由环境变量决定，
没有配置时明确报错，不偷偷用本地假图。支持：

- zhipu：智谱 CogView（默认 base https://open.bigmodel.cn/api/paas/v4）
- ark：火山方舟 Seedream（默认 base https://ark.cn-beijing.volces.com/api/v3）
- siliconflow：SiliconFlow（默认 base https://api.siliconflow.cn/v1）
- openai_compatible：任意 OpenAI 风格的 /images/generations
- placeholder：本地渐变占位图，仅用于开发和离线测试

环境变量：IMAGE_PROVIDER / IMAGE_API_KEY / IMAGE_BASE_URL / IMAGE_MODEL / IMAGE_SIZE。
"""
import base64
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
    return provider in DEFAULT_BASE_URLS and bool(_api_key())


def info() -> dict:
    provider = _provider() or "none"
    return {
        "provider": provider,
        "configured": configured(),
        "model": (os.environ.get("IMAGE_MODEL") or DEFAULT_MODELS.get(provider, "")),
        "size": (os.environ.get("IMAGE_SIZE") or DEFAULT_SIZES.get(provider, "1024x1024")),
    }


STYLE_HINTS = {
    "classic": "清新扁平的学术插画，米白与深绿色调，干净的构图",
    "paper": "简洁的手绘线稿与纸张质感，低饱和暖灰配色",
    "mono": "黑白灰极简几何插画，强对比、留白充足",
    "warm": "温暖的扁平插画，橙黄与米色，柔和光线",
    "neon": "深色背景的科技感插画，青紫霓虹光效，未来感",
    "blue": "蓝白配色的科技扁平插画，干净、现代、理性",
    "red": "红金配色的国潮扁平插画，庄重、热烈、有仪式感",
}


def fallback_image_prompt(heading: str, bullets=None, theme: str = "",
                          position: str = "side") -> dict:
    """模型不可用时的提示词兜底：把本页标题和要点拼成一段可用的描述。"""
    heading = str(heading or "").strip()
    points = [str(item or "").strip() for item in (bullets or []) if str(item or "").strip()]
    subject = heading or "项目汇报主题"
    detail = "；".join(points[:3])
    style = STYLE_HINTS.get(str(theme or "").strip().lower(),
                            STYLE_HINTS["classic"])
    composition = ("16:9 横幅构图，主体偏右，左侧留出文字空间"
                   if position != "full" else "16:9 横幅构图，主体居中，四周留白")
    prompt = (f"{subject}。{detail + '。' if detail else ''}"
              f"画面采用{style}，{composition}。"
              "画面中不要出现任何文字、字母、数字、logo、水印或边框；"
              "不要出现真实人物正脸和可识别的注册商标。")
    return {"prompt": prompt[:800], "alt": subject[:120]}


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
