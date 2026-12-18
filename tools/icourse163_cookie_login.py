# -*- coding: utf-8 -*-
"""微信扫码登录中国大学 MOOC（icourse163.org）并导出 cookies.txt。

用法：
    python tools/icourse163_cookie_login.py
    python tools/icourse163_cookie_login.py --start-url "https://www.icourse163.org/learn/..." \
        --output .web-data/course-cookies/icourse163.txt
"""
import argparse
import time
from pathlib import Path
from urllib.parse import urlparse

from tools.browser_cookie_login import write_netscape_cookies

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_OUTPUT = ROOT / ".web-data" / "course-cookies" / "icourse163.txt"
DEFAULT_START_URL = "https://www.icourse163.org/learn/CCIT-1464628180?tid=1488407457"


def _safe_start_url(url: str) -> str:
    raw = str(url or "").strip()
    try:
        parsed = urlparse(raw)
    except ValueError:
        return DEFAULT_START_URL
    if parsed.scheme in ("http", "https") and (parsed.hostname or "").lower().endswith("icourse163.org"):
        return raw
    return DEFAULT_START_URL


def login_and_export(output: Path | None = None, timeout_seconds: int = 300,
                     progress=None, start_url: str = "") -> dict:
    """打开浏览器窗口微信扫码登录中国大学 MOOC，检测到登录 Cookie 后导出。"""
    def report(message: str):
        print(message, flush=True)
        if progress:
            progress(message)

    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        raise RuntimeError(
            "本机未安装 Playwright，无法打开登录窗口；请 pip install playwright && playwright install chromium，"
            "或改用 cookies.txt 上传") from None

    output = Path(output or DEFAULT_OUTPUT)
    start = _safe_start_url(start_url)
    report("正在打开中国大学MOOC登录窗口，请用微信扫码登录…")
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(
                headless=False,
                args=["--disable-blink-features=AutomationControlled"],
            )
            context = browser.new_context()
            page = context.new_page()
            page.goto(start, wait_until="domcontentloaded", timeout=60_000)
            deadline = time.time() + max(30, int(timeout_seconds))
            cookies: list[dict] = []
            while time.time() < deadline:
                cookies = context.cookies(["https://www.icourse163.org",
                                           "https://www.icourse163.org/learn/"])
                names = {item.get("name") for item in cookies}
                current_url = page.url or ""
                left_login = "icourse163.org" in current_url and "open.weixin.qq.com" not in current_url
                if left_login and {"NTESSTUDYSI", "STUDY_INFO"} <= names:
                    break
                page.wait_for_timeout(1500)
            else:
                raise RuntimeError("等待微信扫码登录超时，请重新打开登录窗口扫码")
            time.sleep(1)
            cookies = context.cookies(["https://www.icourse163.org",
                                       "https://www.icourse163.org/learn/"])
            mooc_cookies = [item for item in cookies
                            if "icourse163.org" in str(item.get("domain") or "")]
            names = {item.get("name") for item in mooc_cookies}
            if not {"NTESSTUDYSI", "STUDY_INFO"} <= names:
                raise RuntimeError("没有拿到中国大学MOOC登录 Cookie，请重试")
            path = write_netscape_cookies(output, mooc_cookies)
            context.close()
            browser.close()
    except RuntimeError:
        raise
    except Exception as error:
        raise RuntimeError(f"打开登录窗口失败：{str(error)[:160]}") from None
    report(f"登录成功，已保存 {len(mooc_cookies)} 条中国大学MOOC Cookie")
    return {"output": str(path), "count": len(mooc_cookies)}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="微信扫码登录中国大学MOOC并导出 cookies.txt")
    parser.add_argument("--output", default=str(DEFAULT_OUTPUT))
    parser.add_argument("--timeout", type=int, default=300)
    parser.add_argument("--start-url", default="")
    args = parser.parse_args(argv)
    result = login_and_export(Path(args.output), timeout_seconds=args.timeout,
                              start_url=args.start_url)
    print(f"Cookie 已导出：{result['output']}（{result['count']} 条）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
