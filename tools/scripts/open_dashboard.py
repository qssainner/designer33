"""33 号设计师助手 · 打开项目看板：本地服务没起就在后台起一个（常驻），然后用浏览器打开。

用法：
  python open_dashboard.py [--no-open]       双击入口用：后台常驻 + 打开浏览器
  python open_dashboard.py --foreground       助手用：在当前进程里跑服务（由宿主作为后台任务托管）

WorkBuddy 等带沙箱的宿主里，脱离父进程的服务会失去写权限（看板能开但点不动），
所以助手必须用 --foreground，并以「后台任务」方式运行这条命令。
"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import time
import urllib.request

import common as c

URL = f"http://127.0.0.1:{c.DASHBOARD_PORT}/"


def healthy() -> bool:
    try:
        with urllib.request.urlopen(URL + "api/state", timeout=4) as r:
            return r.status == 200
    except Exception:
        return False


def stop_stale() -> None:
    """端口被占但接口不通（旧进程坏了）：清掉再起。"""
    for pid in c.listening_pids(c.DASHBOARD_PORT):
        c.kill_pid(pid)
    for _ in range(20):
        if not c.port_open(c.DASHBOARD_PORT):
            return
        time.sleep(0.2)


def start_server() -> bool:
    server = c.ROOT / "project" / "_dashboard-server.py"
    log = open(os.path.join(tempfile.gettempdir(), "designer33-dashboard.log"), "ab")
    kwargs: dict = {"cwd": str(c.ROOT / "project"), "stdout": log, "stderr": log, "stdin": subprocess.DEVNULL}
    if c.IS_WIN:
        # 脱离当前窗口，关掉命令行窗口后看板仍在
        kwargs["creationflags"] = 0x00000008 | 0x00000200  # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
        exe = sys.executable
        pyw = os.path.join(os.path.dirname(exe), "pythonw.exe")
        if os.path.isfile(pyw):
            exe = pyw
    else:
        kwargs["start_new_session"] = True
        exe = sys.executable
    subprocess.Popen([exe, str(server), str(c.DASHBOARD_PORT)], **kwargs)
    for _ in range(30):
        if c.port_open(c.DASHBOARD_PORT):
            return True
        time.sleep(0.2)
    return False


def run_foreground() -> int:
    import runpy
    server = c.ROOT / "project" / "_dashboard-server.py"
    os.chdir(server.parent)
    sys.argv = [str(server), str(c.DASHBOARD_PORT)]
    runpy.run_path(str(server), run_name="__main__")
    return 0


def main(no_open: bool = False, foreground: bool = False) -> int:
    c.setup_console()
    c.ensure_workbuddy_link()
    if c.port_open(c.DASHBOARD_PORT):
        if healthy():
            c.say(f"✅ 看板服务已在运行：{URL}")
            if not no_open and not foreground:
                c.open_url(URL)
            return 0
        c.say("⚠️ 看板端口被一个不响应的旧进程占着，先清掉再重启。")
        stop_stale()
    if foreground:
        return run_foreground()
    if start_server() and healthy():
        c.say(f"✅ 已启动看板服务：{URL}")
    else:
        c.say("❌ 看板服务没能启动。可以直接双击根目录的「项目看板.html」看只读版（速查 RT-05）。")
        return 1
    if not no_open:
        c.open_url(URL)
    return 0


if __name__ == "__main__":
    args = sys.argv[1:]
    sys.exit(main(no_open="--no-open" in args, foreground="--foreground" in args))
