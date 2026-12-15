# -*- coding: utf-8 -*-
"""本地扫码登录 B 站并把 Cookie 导出成 Netscape cookies.txt。

为什么用 Playwright 开一个独立浏览器窗口，而不是直接读 Edge/Chrome 的 cookie 数据库：
- 浏览器运行时数据库会被锁，yt-dlp 复制会失败；
- 新版 Chromium 的 App-Bound Encryption 也让外部进程难以解密；
- 独立窗口由浏览器引擎自己管理 Cookie，登录后通过 CDP 读出来，不依赖扩展、不干扰日常浏览器。

用法：
    python tools/browser_cookie_login.py
    python tools/browser_cookie_login.py --output .web-data/video-cookies/bilibili.txt

登录成功后默认写到 .web-data/video-cookies/bilibili.txt；后端处理 B 站链接时会自动使用它。
"""
import argparse
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_OUTPUT = ROOT / ".web-data" / "video-cookies" / "bilibili.txt"
LOGIN_URL = "https://passport.bilibili.com/login"
COOKIE_NAMES = ("SESSDATA", "DedeUserID", "bili_jct")


def write_netscape_cookies(path: Path, cookies: list[dict]) -> Path:
    """把 Playwright 的 cookies 列表写成 yt-dlp 能读的 Netscape 格式。"""
    lines = [
        "# Netscape HTTP Cookie File",
        "# Exported by InterDefense Studio (local Bilibili login)",
        "",
    ]
    for cookie in cookies:
        name = str(cookie.get("name") or "").strip()
        value = str(cookie.get("value") or "")
        domain = str(cookie.get("domain") or "")
        if not name or not domain:
            continue
        include_sub = "TRUE" if domain.startswith(".") else "FALSE"
        path_value = str(cookie.get("path") or "/")
        secure = "TRUE" if cookie.get("secure") else "FALSE"
        expires = int(cookie.get("expires") or 0)
        if expires <= 0:
            expires = 0
        lines.append("\t".join([
            domain, include_sub, path_value, secure, str(expires), name, value,
        ]))
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    try:
        path.chmod(0o600)
    except OSError:
        pass
    return path


def login_and_export(output: Path | None = None, timeout_seconds: int = 300,
                     progress=None) -> dict:
    """打开浏览器扫码登录 B 站，检测到登录 Cookie 后导出；返回 {output, count}。"""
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
    report("正在打开浏览器登录窗口，请用 B 站 App 扫码登录…")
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
                cookies = context.cookies(["https://www.bilibili.com", "https://passport.bilibili.com"])
                names = {item.get("name") for item in cookies}
                if all(name in names for name in ("SESSDATA", "DedeUserID")):
                    break
                page.wait_for_timeout(1500)
            else:
                raise RuntimeError("等待登录超时，请重新打开登录窗口并扫码")
            time.sleep(1)
            cookies = context.cookies(["https://www.bilibili.com", "https://passport.bilibili.com"])
            bili_cookies = [item for item in cookies
                            if "bilibili.com" in str(item.get("domain") or "")]
            if not any(item.get("name") == "SESSDATA" for item in bili_cookies):
                raise RuntimeError("没有拿到 B 站登录 Cookie（SESSDATA），请重试")
            path = write_netscape_cookies(output, bili_cookies)
            context.close()
            browser.close()
    except RuntimeError:
        raise
    except Exception as error:
        raise RuntimeError(f"打开登录窗口失败：{str(error)[:160]}") from None
    report(f"登录成功，已保存 {len(bili_cookies)} 条 B 站 Cookie")
    return {"output": str(path), "count": len(bili_cookies)}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="扫码登录 B 站并导出 cookies.txt")
    parser.add_argument("--output", default=str(DEFAULT_OUTPUT))
    parser.add_argument("--timeout", type=int, default=300)
    args = parser.parse_args(argv)
    result = login_and_export(Path(args.output), timeout_seconds=args.timeout)
    print(f"Cookie 已导出：{result['output']}（{result['count']} 条）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
