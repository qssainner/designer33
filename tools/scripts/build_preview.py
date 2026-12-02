"""维护者生成可单独发送的项目看板。使用者打开 HTML 时无需运行脚本。"""
from __future__ import annotations

import json
import re
import runpy
from pathlib import Path


def build_preview(root: Path) -> None:
    # 使用该发行包自己的目录、中文名、排序和客户端说明；不采集项目卡或编辑历史。
    board = runpy.run_path(str(root / "project" / "_dashboard-server.py"))
    payload = {"versions": board["read_versions"](), "skills": board["list_local_skills"](include_history=False)}
    if not payload["skills"] or any(not s["content"] for s in payload["skills"]):
        raise ValueError("技能正文缺失，无法生成附件预览")
    html = root / "项目看板.html"
    source = html.read_text(encoding="utf-8")
    data = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).replace("<", r"\u003c")
    block = r'(<script id="package-preview" type="application/json">).*?(</script>)'
    source, count = re.subn(block, lambda m: m[1] + data + m[2], source, flags=re.S)
    if count != 1:
        raise ValueError("看板缺少唯一的技能预览数据区")
    html.write_text(source, encoding="utf-8")


if __name__ == "__main__":
    build_preview(Path(__file__).resolve().parents[2])
