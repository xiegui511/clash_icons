#!/usr/bin/env python3
"""
mambo-hachimi 每日签到 · 青龙版（一次跑完就退出，碰运气版）
- 青龙定时：每天一次，例如 0 9 * * *（早上 9 点）
- 只走官方页面点按：登录 → 打开仪表盘 → 点「立即签到」，
  不翻 JS 源码、不拼接口、不绕验证
- 登录态存在脚本目录下的 mambo-profile/ 里，第一次登录一次，
  之后一般不用再登录；但点签到后仍会弹出 Cloudflare Turnstile 验证，
  那个验证在服务器上基本过不了，过不了就截图、记日志、退出，
  等你手机上手动签到

先说清楚（2026-12-01 实测）：
- 云端浏览器一个环境直接被 Cloudflare 以“网络流量不允许”拦截，
  另一个环境能到登录页，但登录时的 Turnstile 验证试了 4 次全失败，
  你亲自接管也同样失败；手机上可以正常登录、签到成功，当天 +3.24 STARRY。
- 所以这个脚本就是碰运气：青龙的 IP 如果也被拦，或者验证过不了，
  它就会失败退出，不会反复重试，也不会帮你绕验证。

青龙里怎么配：
1. 把本文件上传到青龙的脚本管理里
2. 在青龙「环境变量」里新建两个：
     MAMBO_USER  值填你的用户名（不配默认是“人工智能”）
     MAMBO_PASS  值填你的密码（必须配，脚本里不写密码）
   注意：密码不要写进脚本文件里，只放环境变量。
3. 依赖和浏览器跟随身 WiFi 那个脚本一样，青龙里已有 playwright 1.65.2
   和 /ql/data/playwright-browsers/chromium_headless_shell-1255，
   直接就能用；如果换了环境找不到浏览器，按日志里的提示装一次。
4. 新建定时任务，命令填：python3 mambo_ql.py，定时填 0 9 * * *
5. Cookie 登录（可选，绕过登录页那一步）：先在手机上手动登录一次，
   把浏览器里的 Cookie 导出来，放到青龙环境变量 MAMBO_COOKIES 里，
   格式是 `名字=值; 名字2=值2`，或者 Cookie-Editor 导出的 JSON。
   Cookie 不要写进脚本、不要发在聊天里。注意：Cookie 只能绕过登录，
   点签到后还是会出验证，验证过不了照样签不成；Cookie 过期了要重新导。
"""
import json
import os
import sys
import time
from datetime import datetime
from pathlib import Path

os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", "/ql/data/playwright-browsers")

from playwright.sync_api import sync_playwright

DASHBOARD_URL = "https://mambo-hachimi.biliblili.uk/dashboard"
LOGIN_URL = "https://mambo-hachimi.biliblili.uk/login"
BASE = Path(__file__).resolve().parent
PROFILE_DIR = BASE / "mambo-profile"


def log(msg: str) -> None:
    print(f"{datetime.now():%Y-%m-%d %H:%M:%S} {msg}", flush=True)


def find_chromium_executable() -> str | None:
    for p in ("/usr/bin/chromium", "/usr/bin/chromium-browser",
              "/usr/lib/chromium/chrome"):
        if os.path.isfile(p) and os.access(p, os.X_OK):
            return p
    search_roots = [
        Path("/ql/data/playwright-browsers"),
        Path.home() / ".cache" / "ms-playwright",
    ]
    for root in search_roots:
        if not root.exists():
            continue
        for name in ("chrome-headless-shell", "chrome", "headless_shell"):
            hits = sorted(root.rglob(name))
            hits = [h for h in hits if h.is_file() and os.access(h, os.X_OK)]
            if hits:
                return str(hits[0])
    return None


def shot(page, name: str) -> None:
    try:
        page.screenshot(path=str(BASE / name))
        log(f"已截图到 {name}，在青龙脚本目录里能看到当时页面长什么样。")
    except Exception as e:
        log(f"截图失败：{e}")


def page_text(page) -> str:
    try:
        return page.inner_text("body") or ""
    except Exception:
        return ""


def load_cookies(context, raw: str) -> int:
    """把 MAMBO_COOKIES 装进浏览器，支持两种格式：
    1) `名字=值; 名字2=值2`
    2) Cookie-Editor 导出的 JSON 数组
    返回装进去的条数，失败返回 0。"""
    raw = (raw or "").strip()
    if not raw:
        return 0
    cookies = []
    try:
        data = json.loads(raw)
        if isinstance(data, list):
            for c in data:
                if not isinstance(c, dict) or "name" not in c or "value" not in c:
                    continue
                cookies.append({
                    "name": str(c["name"]),
                    "value": str(c["value"]),
                    "domain": str(c.get("domain") or "mambo-hachimi.biliblili.uk"),
                    "path": str(c.get("path") or "/"),
                })
    except Exception:
        cookies = []
    if not cookies:
        for part in raw.split(";"):
            part = part.strip()
            if "=" not in part:
                continue
            name, value = part.split("=", 1)
            name, value = name.strip(), value.strip()
            if name and value:
                cookies.append({
                    "name": name, "value": value,
                    "domain": "mambo-hachimi.biliblili.uk", "path": "/",
                })
    if not cookies:
        return 0
    try:
        context.add_cookies(cookies)
        return len(cookies)
    except Exception as e:
        log(f"装 Cookie 失败：{e}")
        return 0


def click_turnstile(page) -> bool:
    """点一下 Turnstile 验证框（“Verify you are human”那个勾）。
    验证框在 iframe 里，主页面上点不到，要进 frame 里点；
    点完它才会开始 Verifying，点完要多等一会儿才能过。
    如果进 frame 点不到，就改点 iframe 本身的中心位置。"""
    selectors = [
        "iframe[src*='challenges.cloudflare.com']",
        "iframe[src*='turnstile']",
        "iframe[title*='Cloudflare']",
        "iframe[title*='challenge']",
    ]
    for sel in selectors:
        try:
            frame = page.frame_locator(sel).first
            for loc in (
                frame.get_by_text("Verify you are human"),
                frame.locator("input[type='checkbox']"),
                frame.locator("label"),
                frame.locator("div").first,
            ):
                try:
                    loc.wait_for(state="visible", timeout=5000)
                    loc.click(timeout=5000)
                    log(f"已点 Turnstile 验证框（{sel}，进 frame 点的）。")
                    return True
                except Exception as e:
                    log(f"进 frame 点验证框没点上（{sel}）：{e}")
                    continue
        except Exception as e:
            log(f"找 Turnstile frame 失败（{sel}）：{e}")
            continue
    # 进 frame 点不到，改点 iframe 本身的中心
    for sel in selectors:
        try:
            el = page.locator(sel).first
            el.wait_for(state="visible", timeout=5000)
            box = el.bounding_box()
            if box:
                page.mouse.click(
                    box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
                )
                log(f"已点 Turnstile 验证框（{sel}，点的 iframe 中心）。")
                return True
            el.click(timeout=5000)
            log(f"已点 Turnstile 验证框（{sel}，直接点的 iframe）。")
            return True
        except Exception as e:
            log(f"点 iframe 中心没点上（{sel}）：{e}")
            continue
    log("没找到能点的 Turnstile 验证框，继续等它自己转。")
    return False


def main() -> int:
    user = os.environ.get("MAMBO_USER", "人工智能").strip()
    password = os.environ.get("MAMBO_PASS", "").strip()
    exe = find_chromium_executable()
    if not exe:
        log("没找到 Chromium 浏览器可执行文件，请先在终端跑：")
        log("  export PLAYWRIGHT_BROWSERS_PATH=/ql/data/playwright-browsers")
        log("  python3 -m playwright install chromium")
        return 1
    log(f"用这个浏览器：{exe}")
    with sync_playwright() as p:
        context = p.chromium.launch_persistent_context(
            str(PROFILE_DIR), headless=True, executable_path=exe
        )
        page = context.new_page()
        page.on("dialog", lambda d: d.accept())

        n = load_cookies(context, os.environ.get("MAMBO_COOKIES", ""))
        if n:
            log(f"已装入 {n} 条 Cookie，先试试直接进仪表盘，不走登录页。")

        try:
            page.goto(DASHBOARD_URL, wait_until="domcontentloaded", timeout=60000)
        except Exception as e:
            # 这个站经常 load 事件一直不结束（Cloudflare 在后面拖着），
            # 超时不等于没打开，先看页面上实际有什么再判断。
            log(f"打开仪表盘超时（60 秒，等的是 domcontentloaded）：{e}")
        time.sleep(5)
        text = page_text(page)
        if "访问已被拒绝" in text or "Cloudflare network traffic" in text:
            log("被 Cloudflare 拦截了：请求来自 Cloudflare 网络流量不允许，本次退出。")
            shot(page, "mambo_blocked.png")
            return 1

        # 没进仪表盘、跳到登录页了，就登录一次
        if "/login" in page.url or "用户名" in text:
            log(f"在登录页，当前地址：{page.url}")
            if not password:
                log("需要登录，但青龙环境变量 MAMBO_PASS 没配，本次退出。")
                return 1
            try:
                inputs = page.locator("input")
                inputs.nth(0).wait_for(state="visible", timeout=20000)
                inputs.nth(0).fill(user)
                inputs.nth(1).fill(password)
                log("已填用户名和密码，点登录。")
                # 注意：页面上“登录”两个字不止一处（标题也是“登录”），
                # 按文字找的第一个可能是标题，点了没反应；必须点真正的按钮。
                try:
                    page.get_by_role("button", name="登录").first.click()
                except Exception:
                    page.locator('button:has-text("登录")').first.click()
                time.sleep(3)
                log(f"点完登录，当前地址：{page.url}")
                click_turnstile(page)
            except Exception as e:
                log(f"登录填表/点登录失败：{e}")
                shot(page, "mambo_login_debug.png")
                return 1
            # 验证能过，但要等久些：点完登录后最多等 90 秒，
            # 每 5 秒看一次有没有跳出登录页、是不是验证失败。
            logged_in = False
            for waited in range(0, 90, 5):
                time.sleep(5)
                text = page_text(page)
                if "验证失败" in text or "Turnstile验证失败" in text:
                    log("登录验证失败，本次退出。")
                    shot(page, "mambo_turnstile.png")
                    return 1
                if "/login" not in page.url:
                    logged_in = True
                    break
                if waited in (10, 25, 55):
                    log(f"还在等验证通过……已等 {waited + 5} 秒，当前还在登录页。")
            if not logged_in:
                text = page_text(page)
            # Turnstile 验证框在 iframe 里，body 文字里可能看不到它，
            # 所以单独数一下页面里的 frame，看有没有验证框。
            try:
                frames = [f.url for f in page.frames]
                log(f"页面里的 frame（共 {len(frames)} 个）：{frames}")
            except Exception as e:
                log(f"读 frame 失败：{e}")
            log(f"点完登录后的页面文字（前 500 字）：{text[:500]!r}")
            if "验证失败" in text:
                log("登录后弹出 Cloudflare Turnstile 验证，且验证失败，本次退出。")
                shot(page, "mambo_turnstile.png")
                return 1
            if "/login" in page.url:
                log("点完登录还在登录页，没登进去，本次退出。")
                shot(page, "mambo_login_debug.png")
                return 1
            log("登录成功，进仪表盘了。")

        # 已经在仪表盘：先看今天签过没有
        try:
            page.goto(DASHBOARD_URL, wait_until="domcontentloaded", timeout=60000)
            time.sleep(5)
        except Exception as e:
            log(f"回仪表盘超时，继续看当时页面：{e}")
            time.sleep(3)
        text = page_text(page)
        if "已到账" in text:
            log("今天已经签过了（页面显示“已到账”），什么都不做，退出。")
            return 0
        if "立即签到" not in text:
            log("仪表盘上没找到“立即签到”，可能还没加载出来或页面变了。")
            log(f"页面可见文字（前 500 字）：{text[:500]!r}")
            shot(page, "mambo_dashboard_debug.png")
            return 1

        log("找到“立即签到”，点一下。")
        try:
            page.get_by_text("立即签到", exact=True).first.click()
        except Exception as e:
            log(f"点签到失败：{e}")
            shot(page, "mambo_signin_debug.png")
            return 1
        time.sleep(3)
        click_turnstile(page)

        # 点完签到还会再出一次验证，等一等再看结果；
        # 验证能过但要等久些，这次最多等 90 秒。
        for waited in range(0, 90, 5):
            time.sleep(5)
            text = page_text(page)
            if "已到账" in text:
                log("签到成功，页面显示“已到账”。")
                for line in text.splitlines():
                    if "STARRY" in line or "+" in line:
                        log(f"奖励行：{line.strip()}")
                shot(page, "mambo_success.png")
                return 0
            if "验证失败" in text or "Turnstile验证失败" in text:
                log("点完签到弹出验证，且验证失败，本次没签成，退出。")
                shot(page, "mambo_turnstile.png")
                return 1
            if waited in (25, 55):
                log(f"签到后还在等验证……已等 {waited + 5} 秒。")
        log("点了签到，等了 90 秒还是没看到“已到账”，也没看到验证失败。")
        log(f"页面可见文字（前 500 字）：{text[:500]!r}")
        shot(page, "mambo_signin_debug.png")
        return 1


if __name__ == "__main__":
    sys.exit(main())
