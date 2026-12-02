"""33 号设计师助手 · 更新助手：把新版包体合并进当前文件夹。

替换包体文件，保留 project/ 里的项目资料与记忆、导出的截图；更新前把整个文件夹完整备份一份。
用法：python update.py [<新版 zip 或文件夹>] [--yes]
测试时设置环境变量 FIGMA33_SKIP_WB=1 可跳过刷新 WorkBuddy 配置。
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import stat
import sys
import tempfile
import time
from pathlib import Path
from typing import List, Optional

import common as c
import ziputil

# 包体里这些位置属于使用者，不覆盖（路径相对包体根目录，用 / 分隔）
KEEP_TOP = {"project", ".vscode", ".git"}
SKIP_NAMES = {".DS_Store", "__pycache__"}


def clean_path(raw: str) -> str:
    """把拖进终端的路径还原：去掉首尾引号、空白和反斜杠转义。"""
    s = raw.strip()
    if len(s) >= 2 and s[0] == s[-1] and s[0] in "'\"":
        s = s[1:-1]
    if not c.IS_WIN:
        s = re.sub(r"\\(.)", r"\1", s)
    return s


def find_package_root(base: Path) -> Optional[Path]:
    for p in [base] + sorted(base.glob("*")) + sorted(base.glob("*/*")):
        if p.is_dir() and (p / "VERSION").is_file() and (p / "AGENTS.md").is_file() and (p / "tools" / "figma-bridge").is_dir():
            return p.resolve()
    return None


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _remove(p: Path) -> None:
    if p.is_symlink() or p.is_file():
        p.unlink()
    elif p.is_dir():
        shutil.rmtree(p)


def skip_rel(rel: str) -> bool:
    parts = rel.split("/")
    if parts[-1] in SKIP_NAMES:
        return True
    if parts[0] in KEEP_TOP:
        return True
    if rel.startswith("tools/figma-bridge/exports/"):
        return True
    if parts[0] == ".workbuddy" and rel not in (".workbuddy", ".workbuddy/skills"):
        return True
    return False


def copy_package(new: Path, root: Path) -> None:
    for dirpath, dirnames, filenames in os.walk(new):
        rel_dir = os.path.relpath(dirpath, new).replace(os.sep, "/")
        rel_dir = "" if rel_dir == "." else rel_dir
        for name in list(dirnames) + filenames:
            rel = f"{rel_dir}/{name}" if rel_dir else name
            src = Path(dirpath) / name
            if skip_rel(rel):
                if name in dirnames:
                    dirnames.remove(name)
                continue
            dst = root / rel
            if src.is_symlink():
                if name in dirnames:
                    dirnames.remove(name)
                if c.IS_WIN:
                    continue  # Windows 上由 ensure_workbuddy_link 改建目录联接
                if dst.is_symlink() and os.readlink(dst) == os.readlink(src):
                    continue
                if dst.exists() or dst.is_symlink():
                    if dst.is_dir() and not dst.is_symlink() and rel == ".workbuddy/skills":
                        continue  # 已是可用目录（例如联接），不动
                    _remove(dst)
                os.symlink(os.readlink(src), dst)
            elif src.is_dir():
                if dst.exists() and not dst.is_dir():
                    _remove(dst)
                c.ensure_dir(dst)
            else:
                if dst.is_dir() and not dst.is_symlink():
                    shutil.rmtree(dst)
                c.ensure_dir(dst.parent)
                shutil.copy2(src, dst)


def merge_project(new: Path, root: Path) -> None:
    """project/：只更新看板服务，补上新版新增的模板文件，已有资料一律不覆盖。"""
    src_proj, dst_proj = new / "project", root / "project"
    if not src_proj.is_dir():
        return
    c.ensure_dir(dst_proj)
    server = src_proj / "_dashboard-server.py"
    if server.exists():
        shutil.copy2(server, dst_proj / server.name)
    shutil.rmtree(dst_proj / "__pycache__", ignore_errors=True)
    for dirpath, dirnames, filenames in os.walk(src_proj):
        dirnames[:] = [d for d in dirnames if d not in (".skill-history", "__pycache__")]
        rel_dir = Path(dirpath).relative_to(src_proj)
        c.ensure_dir(dst_proj / rel_dir)
        for f in filenames:
            if f in SKIP_NAMES:
                continue
            dst = dst_proj / rel_dir / f
            if not dst.exists():
                shutil.copy2(Path(dirpath) / f, dst)


def user_changed_skills(new: Path, root: Path) -> List[str]:
    """当前内容和看板记下的「最初版本」不同的技能＝用户改过。没改过的清掉看板历史，让新版成为最初版本。"""
    hist = root / "project" / ".skill-history"
    changed: List[str] = []
    for md in sorted((root / ".cursor" / "skills").glob("*/SKILL.md")):
        sid = md.parent.name
        new_md = new / ".cursor" / "skills" / sid / "SKILL.md"
        if not new_md.exists() or sha256(md) == sha256(new_md):
            continue
        init_hash = ""
        meta = hist / sid / "meta.json"
        if meta.exists():
            try:
                init_hash = json.loads(meta.read_text(encoding="utf-8")).get("initialHash", "")
            except Exception:
                pass
        if init_hash and sha256(md) != init_hash:
            changed.append(sid)
        else:
            shutil.rmtree(hist / sid, ignore_errors=True)
    return changed


def release_notes(root: Path, old_ver: str) -> str:
    try:
        text = (root / "更新说明.md").read_text(encoding="utf-8")
    except Exception:
        return ""
    out: List[str] = []
    on = started = False
    for line in text.splitlines():
        if line.startswith("## 版本记录"):
            on = True
            continue
        if not on:
            continue
        if line.startswith("### v"):
            if old_ver and line.startswith(f"### v{old_ver}"):
                break
            started = True
        if started:
            out.append(line)
    return re.sub(r"\n{3,}", "\n\n", "\n".join(out)).strip()


def main(argv: List[str]) -> int:
    c.setup_console()
    yes = "--yes" in argv
    args = [a for a in argv if a != "--yes"]
    root = c.ROOT
    old_ver = c.read_version()

    c.say("")
    c.say("== 33 号设计师助手 · 更新 ==")
    c.say(f"当前版本：{old_ver or '未知'}（{root}）")
    c.say("")

    raw = args[0] if args else ""
    if not raw:
        try:
            raw = input("把下载的新版 zip（或解压后的文件夹）拖进这个窗口，然后按回车：\n")
        except EOFError:
            raw = ""
    src = Path(clean_path(raw)).expanduser()
    if not raw or not src.exists():
        c.say(f"❌ 找不到：{raw}")
        return 1

    tmp = None
    try:
        if src.is_file() and src.suffix.lower() == ".zip":
            tmp = Path(tempfile.mkdtemp(prefix="d33-update-"))
            try:
                ziputil.extract(src, tmp)
            except Exception as e:
                c.say(f"❌ zip 解压失败：{e}")
                return 1
            src = tmp
        new = find_package_root(src)
        if not new:
            c.say("❌ 这不像是 33 号设计师助手的新版包（没找到 VERSION、AGENTS.md 和 tools/figma-bridge）。")
            return 1
        if new == root.resolve():
            c.say("❌ 拖进来的就是当前文件夹。请拖新下载的那份。")
            return 1

        new_ver = (new / "VERSION").read_text(encoding="utf-8").strip().splitlines()[0].strip()
        c.say(f"新版版本：{new_ver or '未知'}")
        if new_ver == old_ver:
            c.say("⚠️  版本号相同。继续会用新包重新覆盖一遍包体文件。")
        if not yes:
            try:
                ok = input("开始更新？更新前会把当前文件夹完整备份一份（y/n）：").strip().lower()
            except EOFError:
                ok = ""
            if ok != "y":
                c.say("已取消，什么都没改。")
                return 0

        # 1. 完整备份
        backup = root.parent / f"{root.name}-备份-v{old_ver or '旧'}-{time.strftime('%Y%m%d-%H%M%S')}"
        try:
            shutil.copytree(root, backup, symlinks=True)
        except Exception as e:
            c.say(f"❌ 备份失败，已停止，什么都没改：{e}")
            return 1
        c.say(f"✅ 已备份到：{backup}")

        # 2. 用户改过的技能
        changed = user_changed_skills(new, root)

        # 3. 替换包体文件；4. 合并 project/
        try:
            copy_package(new, root)
            merge_project(new, root)
        except Exception as e:
            c.say(f"❌ 复制失败：{e}。可以把备份文件夹改回原名恢复：{backup}")
            return 1
        if not c.IS_WIN:
            for pattern in ("*.command", "tools/figma-bridge/*.command", "tools/figma-bridge/*.sh", "tools/runtime/*.sh"):
                for f in root.glob(pattern):
                    f.chmod(f.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
        c.ensure_workbuddy_link()
        c.say(f"✅ 包体已更新到 {new_ver or '新版'}，project/ 里的资料和记忆保持不变。")

        if changed:
            c.say("")
            c.say("ℹ️  这些技能你改过，已换成新版：")
            for sid in changed:
                c.say(f"   - {sid}")
            c.say("   你的版本可以在看板「技能 → 历史版本」里找回，备份文件夹里也有。")

        # 5. WorkBuddy 用户：刷新连接器配置，停掉旧版本中继
        if not os.environ.get("FIGMA33_SKIP_WB") and c.WB_CONFIG.exists() \
                and '"figma-bridge"' in c.WB_CONFIG.read_text(encoding="utf-8", errors="ignore"):
            c.say("")
            c.say("检测到这台电脑接通过 WorkBuddy，刷新画布桥配置…")
            import connect_workbuddy
            connect_workbuddy.main(no_open=True, quiet=True)

        notes = release_notes(root, old_ver)
        if notes:
            c.say("")
            c.say("—— 新版说明与更新后要做 ——")
            c.say(notes)
        c.say("")
        return 0
    finally:
        if tmp:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
