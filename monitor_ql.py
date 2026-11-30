#!/usr/bin/env python3
"""
随身 WiFi 运营商监控脚本 · 青龙版（一次跑完就退出）
- 青龙定时：*/1 * * * *   每 1 分钟跑一次
- 每次只检查一次：当前是「中国联通」就点官方「切换网络」切回「中国移动」，
  是移动或读不到就什么都不做，直接退出
- 只走官方页面的点按，不翻 JS 源码、不拼接口、不碰 sign
- 无头浏览器，登录态存在脚本目录下的 wifi-profile/ 里

青龙里怎么配：
1. 把本文件上传到青龙的脚本管理里
2. 在青龙「环境变量」里新建一个：名称 WIFI_RECHARGE_NO，值填你的充值号
   （也可以不配，脚本里已按你的要求直接写了你的充值号作默认值；
   配了环境变量就优先用环境变量的值）
3. 在青龙「依赖管理 → Python」里装 playwright，然后在容器里跑一次：
       playwright install chromium
   注意：青龙默认镜像里装 Chromium 可能缺系统库，如果装不上，
   这个脚本在青龙里就跑不起来，改用电脑版 monitor.py 更稳。
4. 新建定时任务，命令填：python3 monitor_ql.py，定时填 */1 * * * *

登录说明：
- 登录页只有一个输入框，占位文字是“请输入充值号”，按钮是橙色“登录”，
  没有密码、没有验证码，底部协议默认已勾选。
- 第一次运行时如果登录态还没存下来，脚本会用环境变量里的充值号登录一次；
  之后登录态留在 wifi-profile/ 里，一般不用再登录。
"""
import os
import sys
import time
from datetime import datetime
from pathlib import Path

# 浏览器装到青龙数据目录里，定时任务跑的时候也能找到；
# 终端里手动装浏览器时也要用同一个路径：
#   export PLAYWRIGHT_BROWSERS_PATH=/ql/data/playwright-browsers
#   python3 -m playwright install chromium
os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", "/ql/data/playwright-browsers")

from playwright.sync_api import sync_playwright

HOME_URL = "http://dwtu.ruijiadashop.cn/index.html#/"
LOGIN_URL = "http://dwtu.ruijiadashop.cn/index.html#/pages/device/login"
TARGET = "中国移动"
WATCH = "中国联通"
# 你的充值号（经你同意直接写在脚本里；配了 WIFI_RECHARGE_NO 环境变量就优先用它）
DEFAULT_RECHARGE_NO = "8682475903"
BASE = Path(__file__).resolve().parent
PROFILE_DIR = BASE / "wifi-profile"
STATE_FILE = BASE / "last_switch.txt"
COOLDOWN_SECONDS = 300  # 上次切完 5 分钟内不再切，防止和自动切换打架

FIND_CURRENT_JS = """
() => {
  const ops = ["中国联通", "中国移动", "中国电信"];
  const els = [...document.querySelectorAll("body *")]
    .filter(e => e.innerText && e.innerText.includes("当前启用"));
  els.sort((a, b) => a.innerText.length - b.innerText.length);
  for (const el of els) {
    for (const op of ops) {
      if (el.innerText.includes(op)) return op;
    }
  }
  return null;
}
"""

CLICK_SWITCH_JS = """
(name) => {
  const els = [...document.querySelectorAll("body *")]
    .filter(e => e.innerText && e.innerText.includes(name)
              && e.innerText.includes("切换网络")
              && !e.innerText.includes("点击实名"));
  els.sort((a, b) => a.innerText.length - b.innerText.length);
  if (!els.length) return false;
  els[0].click();
  return true;
}
"""


def log(msg: str) -> None:
    print(f"{datetime.now():%Y-%m-%d %H:%M:%S} {msg}", flush=True)


def last_switch_seconds_ago() -> float | None:
    try:
        ts = float(STATE_FILE.read_text(encoding="utf-8").strip())
        return time.time() - ts
    except Exception:
        return None


def record_switch() -> None:
    STATE_FILE.write_text(str(time.time()), encoding="utf-8")


def find_chromium_executable() -> str | None:
    """先找系统自带的 Chromium（Alpine 镜像里用 apk 装的，能跑），
    再找 Playwright 自己下载的（glibc 编的，在 Alpine 上常缺 libglib 等库）。"""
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


def main() -> int:
    recharge_no = os.environ.get("WIFI_RECHARGE_NO", DEFAULT_RECHARGE_NO).strip()
    exe = find_chromium_executable()
    if not exe:
        log("没找到 Chromium 浏览器可执行文件，请先在终端跑：")
        log("  export PLAYWRIGHT_BROWSERS_PATH=/ql/data/playwright-browsers")
        log("  python3 -m playwright install chromium")
        log("  ls /ql/data/playwright-browsers")
        return 1
    log(f"用这个浏览器：{exe}")
    with sync_playwright() as p:
        context = p.chromium.launch_persistent_context(
            str(PROFILE_DIR), headless=True, executable_path=exe
        )
        page = context.new_page()
        page.on("dialog", lambda d: d.accept())

        page.goto(HOME_URL)
        try:
            page.get_by_text("切换运营商").wait_for(timeout=20000)
        except Exception:
            # 没进首页，可能是掉到登录页了。先把当时页面存下来再判断，
            # 不然只凭“请输入充值号”在不在源码里很容易误判。
            time.sleep(5)
            log(f"没进首页，当前地址：{page.url}")
            try:
                shot = BASE / "login_debug.png"
                page.screenshot(path=str(shot))
                log(f"已截图到 {shot}，在青龙脚本目录里能看到当时页面长什么样。")
                text = (page.inner_text("body") or "")[:500]
                log(f"页面可见文字：{text!r}")
            except Exception as e:
                log(f"截图/读文字失败：{e}")
            if "欢迎登录" in page.content() or "请输入充值号" in page.content():
                if not recharge_no:
                    log("跳到登录页了，但没有可用的充值号，无法登录，本次退出。")
                    return 1
                log("跳到登录页，登录一次。")
                # 占位文字定位不到就换通用输入框定位，挨个试
                filled = False
                for locator in (
                    page.get_by_placeholder("请输入充值号"),
                    page.locator("input").first,
                ):
                    try:
                        locator.wait_for(state="visible", timeout=15000)
                        locator.fill(recharge_no)
                        filled = True
                        break
                    except Exception as e:
                        log(f"一种输入框定位没找到：{e}")
                if not filled:
                    log("登录输入框一直没出现，本次退出。")
                    return 1
                page.get_by_text("登录", exact=True).click()
                try:
                    page.get_by_text("切换运营商").wait_for(timeout=30000)
                except Exception:
                    log("登录后没进首页，本次退出。")
                    return 1
            else:
                log("首页没加载出来，本次退出。")
                return 1
        time.sleep(3)  # 等“加载中...”消失

        op = None
        try:
            op = page.evaluate(FIND_CURRENT_JS)
        except Exception as e:
            log(f"读取当前运营商失败：{e}")
        log(f"当前运营商：{op or '读不到'}")

        if op != WATCH:
            log("不是联通，什么都不做，退出。")
            return 0

        ago = last_switch_seconds_ago()
        if ago is not None and ago < COOLDOWN_SECONDS:
            log(f"上次切完才 {int(ago)} 秒，不到 5 分钟，这次先不切，退出。")
            return 0

        log("当前是联通，点官方切换切回移动。")
        try:
            clicked = page.evaluate(CLICK_SWITCH_JS, TARGET)
        except Exception as e:
            log(f"点击切换失败：{e}")
            return 1
        if not clicked:
            log("没找到移动的切换网络入口，本次退出。")
            return 1
        time.sleep(3)
        for text in ("确定", "确认", "切换", "是"):
            try:
                btn = page.get_by_text(text, exact=True).first
                if btn.is_visible():
                    btn.click()
                    log(f"点了确认框里的「{text}」。")
                    break
            except Exception:
                pass
        time.sleep(8)
        page.reload()
        time.sleep(3)
        try:
            now_op = page.evaluate(FIND_CURRENT_JS)
        except Exception:
            now_op = None
        log(f"切完再核对一次，当前运营商：{now_op or '读不到'}")
        if now_op == TARGET:
            record_switch()
            log("已切回移动，本次完成。")
            return 0
        log("核对后还不是移动，本次退出，下次定时再检查。")
        return 1


if __name__ == "__main__":
    sys.exit(main())
