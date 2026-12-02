"""zip 打包 / 解压（macOS、Windows 通用）。

和系统自带压缩相比，这里额外保证三件事：
1. 文件名一律按 UTF-8 写并打标记，Windows 解压中文文件名不乱码；
2. 记录 Unix 权限，Mac 解压后 .command / .sh 仍可双击执行；
3. 软链按软链存；在 Windows 上解压时跳过软链（由 ensure_workbuddy_link 改建目录联接）。
"""

from __future__ import annotations

import os
import stat
import zipfile
from pathlib import Path
from typing import Callable, Optional


def ensure_dir(p) -> None:
    if not p.is_dir():
        p.mkdir(parents=True, exist_ok=True)


def _fix_name(info: zipfile.ZipInfo) -> str:
    """没有打 UTF-8 标记的旧 zip（例如 Mac 访达压缩）里，中文名会被当成 cp437 解码，这里还原。"""
    name = info.filename
    if not (info.flag_bits & 0x800):
        try:
            name = name.encode("cp437").decode("utf-8")
        except Exception:
            pass
    return name


def write_tree(zip_path: Path, src_dir: Path, arc_root: str,
               skip: Optional[Callable[[str], bool]] = None) -> int:
    """把 src_dir 打进 zip_path，包内顶层目录名为 arc_root。返回文件数。"""
    count = 0
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for dirpath, dirnames, filenames in os.walk(src_dir, followlinks=False):
            dirnames.sort()
            rel_dir = os.path.relpath(dirpath, src_dir).replace(os.sep, "/")
            rel_dir = "" if rel_dir == "." else rel_dir
            # 目录条目（保留空目录，如 project/reports）
            if rel_dir:
                zi = zipfile.ZipInfo(f"{arc_root}/{rel_dir}/")
                zi.create_system = 3
                zi.external_attr = (stat.S_IFDIR | 0o755) << 16 | 0x10
                zf.writestr(zi, b"")
            for name in sorted(dirnames + filenames):
                full = os.path.join(dirpath, name)
                rel = f"{rel_dir}/{name}" if rel_dir else name
                if skip and skip(rel):
                    continue
                if os.path.islink(full):
                    # 目录软链也会出现在 dirnames 里，不能让 os.walk 跟进去
                    zi = zipfile.ZipInfo(f"{arc_root}/{rel}")
                    zi.create_system = 3
                    zi.external_attr = (stat.S_IFLNK | 0o755) << 16
                    zf.writestr(zi, os.readlink(full))
                    if name in dirnames:
                        dirnames.remove(name)
                    count += 1
                    continue
                if name in dirnames:
                    continue
                st = os.stat(full)
                zi = zipfile.ZipInfo.from_file(full, f"{arc_root}/{rel}")
                zi.create_system = 3
                zi.external_attr = (stat.S_IFREG | (st.st_mode & 0o777)) << 16
                zi.compress_type = zipfile.ZIP_DEFLATED
                with open(full, "rb") as fh:
                    zf.writestr(zi, fh.read())
                count += 1
    return count


def extract(zip_path: Path, dest: Path) -> None:
    dest = dest.resolve()
    with zipfile.ZipFile(zip_path) as zf:
        for info in zf.infolist():
            name = _fix_name(info)
            if name.startswith("__MACOSX/") or "/__MACOSX/" in name or name.endswith(".DS_Store"):
                continue
            target = (dest / name).resolve()
            if dest not in target.parents and target != dest:
                continue  # 防止「../」路径写到解压目录外
            mode = (info.external_attr >> 16) & 0xFFFF
            if name.endswith("/"):
                ensure_dir(target)
                continue
            ensure_dir(target.parent)
            if stat.S_ISLNK(mode):
                if os.name == "nt":
                    continue
                if target.exists() or target.is_symlink():
                    target.unlink()
                os.symlink(zf.read(info).decode("utf-8"), target)
                continue
            with zf.open(info) as src, open(target, "wb") as out:
                out.write(src.read())
            if os.name != "nt" and mode & 0o777:
                os.chmod(target, mode & 0o777)
