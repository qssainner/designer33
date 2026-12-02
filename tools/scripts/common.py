"""33 号设计师助手 · 脚本公共部分（macOS / Windows 通用，只用 Python 标准库）。

接通、自检、更新、打开看板、打包这几个入口都在 tools/scripts/ 下，双击入口只负责找到 Python 再转调这里。
"""

from __future__ import annotations

import glob
import json
import os
import shutil
import socket
import subprocess
import sys
from pathlib import Path
from typing import Dict, List, Optional

ROOT = Path(__file__).resolve().parents[2]
BRIDGE = ROOT / "tools" / "figma-bridge"
CLI = BRIDGE / "relay" / "bin" / "cli.js"
MANIFEST = BRIDGE / "plugin" / "manifest.json"
EXPORTS = BRIDGE / "exports"
RELAY_PORT = 9741
DASHBOARD_PORT = 8733

IS_WIN = os.name == "nt"
IS_MAC = sys.platform == "darwin"
HOME = Path.home()
WB_CONFIG = HOME / ".workbuddy" / "mcp.json"

# 文档和提示里的快捷键、入口文件名按系统切换
KEYS = {
    "run_plugin": "Ctrl+Alt+P" if IS_WIN else "⌘⌥P",
    "undo": "Ctrl+Z" if IS_WIN else "⌘Z",
    "quick_actions": "Ctrl+/" if IS_WIN else "⌘/",
    "paste_path": "在文件名框里直接粘贴路径（Ctrl+V）后回车" if IS_WIN else "在文件框按 ⌘⇧G 粘贴路径（已在剪贴板）",
}
LAUNCHER_EXT = ".cmd" if IS_WIN else ".command"


def ensure_dir(p) -> None:
    """mkdir -p；不依赖 exist_ok（部分沙箱会忽略它）。"""
    if not p.is_dir():
        p.mkdir(parents=True, exist_ok=True)


def setup_console() -> None:
    """统一用 UTF-8 输出，避免 Windows 上中文和符号报错。"""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[attr-defined]
        except Exception:
            pass


def say(msg: str = "") -> None:
    print(msg, flush=True)


# ---------- Node（画布桥要用；WorkBuddy 自带） ----------

def _node_ok(path: str) -> bool:
    if not path or not os.path.isfile(path):
        return False
    try:
        out = subprocess.run([path, "-p", "process.versions.node.split('.')[0]"],
                             capture_output=True, text=True, timeout=10)
        return out.returncode == 0 and int(out.stdout.strip() or 0) >= 18
    except Exception:
        return False


def find_node() -> Optional[str]:
    cands: List[str] = []
    env = os.environ.get("DESIGNER33_NODE")
    if env:
        cands.append(env)
    which = shutil.which("node")
    if which:
        cands.append(which)
    if IS_WIN:
        cands.append(os.path.join(os.environ.get("ProgramFiles", r"C:\Program Files"), "nodejs", "node.exe"))
        base = HOME / ".workbuddy" / "binaries" / "node" / "versions"
        for d in sorted(glob.glob(str(base / "*")), reverse=True):
            cands += [os.path.join(d, "node.exe"), os.path.join(d, "bin", "node.exe")]
    else:
        cands += ["/opt/homebrew/bin/node", "/usr/local/bin/node"]
        cands += sorted(glob.glob(str(HOME / ".workbuddy/binaries/node/versions/*/bin/node")), reverse=True)
    for c in cands:
        if _node_ok(c):
            return os.path.realpath(c)
    return None


def node_version(node: str) -> str:
    try:
        return subprocess.run([node, "-v"], capture_output=True, text=True, timeout=10).stdout.strip()
    except Exception:
        return "?"


def relay_status(node: str) -> Dict:
    """问一下 9741 上的中继：在不在、什么版本。旧中继也支持这个查询。"""
    try:
        out = subprocess.run([node, str(CLI), "status"], capture_output=True, text=True,
                             encoding="utf-8", timeout=15)
        return json.loads(out.stdout.strip().splitlines()[-1])
    except Exception as e:
        return {"online": False, "error": str(e)}


def expected_bridge_version() -> str:
    try:
        return json.loads((BRIDGE / "relay" / "package.json").read_text(encoding="utf-8"))["version"]
    except Exception:
        return ""


# ---------- 端口与进程 ----------

def port_open(port: int, host: str = "127.0.0.1") -> bool:
    try:
        with socket.create_connection((host, port), timeout=0.5):
            return True
    except OSError:
        return False


def listening_pids(port: int) -> List[int]:
    pids: List[int] = []
    try:
        if IS_WIN:
            out = subprocess.run(["netstat", "-ano", "-p", "tcp"], capture_output=True, text=True, timeout=10).stdout
            for line in out.splitlines():
                parts = line.split()
                if len(parts) >= 5 and parts[0].upper() == "TCP" and parts[1].endswith(f":{port}") \
                        and parts[3].upper() == "LISTENING":
                    pids.append(int(parts[4]))
        else:
            out = subprocess.run(["lsof", "-t", f"-iTCP:{port}", "-sTCP:LISTEN"],
                                 capture_output=True, text=True, timeout=10).stdout
            pids = [int(x) for x in out.split() if x.strip().isdigit()]
    except Exception:
        pass
    return sorted(set(pids))


def kill_pid(pid: int) -> None:
    if IS_WIN:
        subprocess.run(["taskkill", "/PID", str(pid), "/F"], capture_output=True, timeout=10)
    else:
        import signal
        os.kill(pid, signal.SIGTERM)


# ---------- 桌面操作 ----------

def copy_to_clipboard(text: str) -> bool:
    try:
        if IS_MAC:
            subprocess.run(["pbcopy"], input=text.encode("utf-8"), check=True, timeout=5)
            return True
        if IS_WIN:
            env = dict(os.environ, D33_CLIP=text)
            subprocess.run(["powershell", "-NoProfile", "-Command", "Set-Clipboard -Value $env:D33_CLIP"],
                           check=True, timeout=15, env=env, capture_output=True)
            return True
    except Exception:
        pass
    return False


def reveal(path: Path) -> bool:
    """在系统文件管理器中显示文件；返回打开请求是否已交给系统。"""
    try:
        if IS_MAC:
            subprocess.run(["open", "-R", str(path)], check=True, timeout=10)
        elif IS_WIN:
            # Explorer 可能复用已有窗口；不等待窗口关闭或依赖其退出码。
            subprocess.Popen(f'explorer.exe /select,"{path}"')
        else:
            return False
        return True
    except (OSError, subprocess.SubprocessError):
        return False


def open_url(url: str) -> None:
    import webbrowser
    try:
        if IS_MAC:
            subprocess.run(["open", url], timeout=10)
        else:
            webbrowser.open(url)
    except Exception:
        pass


def figma_app() -> Optional[str]:
    if IS_MAC:
        p = "/Applications/Figma.app"
        return p if os.path.isdir(p) else None
    if IS_WIN:
        for p in (os.path.join(os.environ.get("LOCALAPPDATA", ""), "Figma", "Figma.exe"),
                  os.path.join(os.environ.get("ProgramFiles", ""), "Figma", "Figma.exe")):
            if os.path.isfile(p):
                return p
    return None


def open_figma() -> None:
    app = figma_app()
    if not app:
        return
    try:
        if IS_MAC:
            subprocess.run(["open", "-a", app], timeout=10)
        elif IS_WIN:
            os.startfile(app)  # type: ignore[attr-defined]
    except Exception:
        pass


# ---------- WorkBuddy 技能目录 ----------

def ensure_workbuddy_link() -> str:
    """让 .workbuddy/skills 指向 .cursor/skills。

    macOS 用软链；Windows 解压后软链会变成普通小文件，这里改建「目录联接」（不需要管理员权限）。
    返回一句状态说明。
    """
    link = ROOT / ".workbuddy" / "skills"
    target = ROOT / ".cursor" / "skills"
    try:
        if link.is_dir() and (link / "designer-onboarding" / "SKILL.md").exists():
            return "ok"
        ensure_dir(link.parent)
        if link.is_symlink() or link.is_file():
            link.unlink()
        elif link.is_dir():
            # 空目录或内容不对的目录：只在为空时删除，避免误删
            if any(link.iterdir()):
                return "skip: .workbuddy/skills 是一个非空文件夹，未改动"
            link.rmdir()
        if IS_WIN:
            r = subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(target)],
                               capture_output=True, text=True, timeout=15)
            if r.returncode != 0:
                return "fail: " + (r.stderr or r.stdout).strip()
        else:
            os.symlink(os.path.join("..", ".cursor", "skills"), str(link))
        return "fixed"
    except Exception as e:
        return f"fail: {e}"


# ---------- WorkBuddy 连接器配置 ----------

def mcp_entry() -> Dict:
    """WorkBuddy 连接器的启动方式：不写死 Node 路径，由启动脚本每次现找（速查 WB-13）。"""
    env = {"FLB_EXPORT_DIR": str(EXPORTS)}
    if IS_WIN:
        return {"command": "cmd.exe", "args": ["/d", "/c", str(BRIDGE / "start-mcp.cmd")], "env": env}
    return {"command": "/bin/bash", "args": [str(BRIDGE / "start-mcp.sh")], "env": env}


def read_version() -> str:
    try:
        lines = (ROOT / "VERSION").read_text(encoding="utf-8").strip().splitlines()
        return lines[0].strip() if lines else ""
    except Exception:
        return ""
