# -*- coding: utf-8 -*-
"""本地扫码登录抖音并导出 Netscape cookies.txt。

用法：
    python tools/douyin_cookie_login.py
    python tools/douyin_cookie_login.py --output .web-data/video-cookies/douyin.txt

打开一个独立的 Playwright 浏览器窗口；在页面中登录抖音（可扫码），检测到登录
Cookie 后导出到 `.web-data/video-cookies/douyin.txt`。后端处理抖音链接时会自动使用它。
"""
import argparse
import time
from pathlib import Path

from tools.browser_cookie_login import write_netscape_cookies

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_OUTPUT = ROOT / ".web-data" / "video-cookies" / "douyin.txt"
LOGIN_URL = "https://www.douyin.com/"
SESSION_COOKIES = ("sessionid", "sessionid_ss", "sid_tt")


def login_and_export(output: Path | None = None, timeout_seconds: int = 300,
                     progress=None) -> dict:
    """打开浏览器登录抖音，检测到登录 Cookie 后导出；返回 {output, count}。"""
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
    report("正在打开浏览器登录窗口，请在页面中打开登录并扫码…")
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(
                headless=False,
                args=["--disable-blink-features=AutomationControlled"],
            )
            context = browser.new_context()
            page = context.new_page()
            page.goto(LOGIN_URL, wait_until="domcontentloaded", timeout=60_000)
            deadline = time.time() + max(30, int(timeout_seconds))
            cookies: list[dict] = []
            while time.time() < deadline:
                cookies = context.cookies(["https://www.douyin.com"])
                names = {item.get("name") for item in cookies}
                if any(name in names for name in SESSION_COOKIES):
                    break
                page.wait_for_timeout(1500)
            else:
                raise RuntimeError("等待登录超时，请重新打开登录窗口并扫码")
            time.sleep(1)
            cookies = context.cookies(["https://www.douyin.com"])
            douyin_cookies = [item for item in cookies
                              if "douyin.com" in str(item.get("domain") or "")]
            if not any(item.get("name") in SESSION_COOKIES for item in douyin_cookies):
                raise RuntimeError("没有拿到抖音登录 Cookie（sessionid），请重试")
            path = write_netscape_cookies(output, douyin_cookies)
            context.close()
            browser.close()
    except RuntimeError:
        raise
    except Exception as error:
        raise RuntimeError(f"打开登录窗口失败：{str(error)[:160]}") from None
    report(f"登录成功，已保存 {len(douyin_cookies)} 条抖音 Cookie")
    return {"output": str(path), "count": len(douyin_cookies)}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="扫码登录抖音并导出 cookies.txt")
    parser.add_argument("--output", default=str(DEFAULT_OUTPUT))
    parser.add_argument("--timeout", type=int, default=300)
    args = parser.parse_args(argv)
    result = login_and_export(Path(args.output), timeout_seconds=args.timeout)
    print(f"Cookie 已导出：{result['output']}（{result['count']} 条）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
