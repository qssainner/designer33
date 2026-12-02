#!/usr/bin/env python3
"""33 号设计师助手 · 本地项目看板微型服务（零第三方依赖，仅监听 127.0.0.1）。

最近更新：2026-12-02 18:39 · 技能库在分角色交付说明书后登记「设计价值总结与复盘」。
2026-12-02 15:15 · 附件预览与实时看板共用技能目录，生成预览时不读取或创建历史记录。
2026-12-02 14:11 · 技能库在竞品调研后登记「现有产品设计评估」。
2026-12-02 12:16 · 技能详情支持在系统文件夹中定位当前 SKILL.md。
2026-12-02 12:05 · 技能库仅保留评论读取警示和两条连接方式说明，移除三项技能的「部分受限」提示。
2026-12-02 · 技能库登记「切图与资产导出前体检」，排在分角色交付说明书之前。

职责：
1. 提供根目录「项目看板.html」页面访问。
2. 实时读取本工程目录内的 project/ 项目资料与 .cursor/skills/ 技能文件（不扫描电脑其他位置）。
3. 支持在页面内直接编辑 SKILL.md 并立刻写回磁盘。
4. 自动维护每个技能的历史版本（保留：当前版本 + 最初版本 + 最多 2 个最新历史版本），
   无论是用户在页面里改的，还是助手在对话里改的，都能被自动捕获。
5. 支持多项目切换（当 project/projects/ 下有多个项目时自动启用切换）。
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import socket
import subprocess
import sys
import time
from datetime import datetime
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import quote, unquote, urlparse

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools" / "scripts"))
from common import reveal

PROJECT_DIR = ROOT / "project"
SKILLS_DIR = ROOT / ".cursor" / "skills"
HISTORY_DIR = PROJECT_DIR / ".skill-history"
PROJECTS_DIR = PROJECT_DIR / "projects"
REPORTS_DIR = PROJECT_DIR / "reports"
MEMORY_DIR = PROJECT_DIR / "memory"
MEMORY_INDEX = MEMORY_DIR / "MEMORY.md"
ACTIVE_PROJECT_FILE = PROJECT_DIR / ".active-project"
PREFS_FILE = PROJECT_DIR / ".assistant-prefs.json"

MEMORY_TYPE_LABELS = {
    "preferences": "沟通与呈现",
    "feedback": "协作反馈",
    "design": "设计判断与分工",
    "reference": "常用外部入口",
}

DEFAULT_PORT = 8733

VERSION_FILE = ROOT / "VERSION"
BRIDGE_PKG = ROOT / "tools" / "figma-bridge" / "relay" / "package.json"

# 技能库展示的客户端提示。共有限制不标成某个客户端的警示。
# level: unavailable（该客户端用不了）/ limited（能用但有缺口）/ only（只在这些客户端用）
# 依据：.cursor/skills/_figma-channel/通道对照.md、figma-bridge-connect/WorkBuddy须知与速查.md
SKILL_CLIENT_LIMITS: Dict[str, List[Dict[str, str]]] = {
    "comment-summary": [
        {"level": "unavailable", "label": "WorkBuddy 不可用",
         "detail": "WorkBuddy 走画布桥读不到 Figma 评论。"},
    ],
    "figma-connect": [
        {"level": "only", "label": "仅 Cursor / Codex", "detail": "这是官方连接方式。WorkBuddy 请用「接通画布桥」。"},
    ],
    "figma-bridge-connect": [
        {"level": "only", "label": "仅 WorkBuddy", "detail": "WorkBuddy 通过插件连接。Cursor / Codex 请用「接通 Figma」。"},
    ],
}


def read_versions() -> Dict[str, str]:
    """包体版本读根目录 VERSION；画布桥版本读 relay/package.json。读不到就留空。"""
    pkg = ""
    if VERSION_FILE.exists():
        lines = VERSION_FILE.read_text(encoding="utf-8").strip().splitlines()
        pkg = lines[0].strip() if lines else ""
    bridge = ""
    try:
        bridge = json.loads(BRIDGE_PKG.read_text(encoding="utf-8")).get("version", "")
    except Exception:
        pass
    return {"version": pkg, "bridgeVersion": bridge}


def now_str() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M")


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except Exception:
        return ""


def parse_frontmatter(text: str) -> Tuple[Dict[str, str], str]:
    meta: Dict[str, str] = {}
    body = text
    m = re.match(r"^---\s*\n(.*?)\n---\s*\n(.*)$", text, re.S)
    if m:
        raw_meta, body = m.group(1), m.group(2)
        for line in raw_meta.splitlines():
            if ":" in line:
                k, v = line.split(":", 1)
                meta[k.strip()] = v.strip().strip('"').strip("'")
    return meta, body


def extract_h1(body: str) -> str:
    for line in body.splitlines():
        s = line.strip()
        if s.startswith("# "):
            return s[2:].strip()
    return ""


# ---------- Skill History Management ----------
# 规则：保留当前版本 + 最初版本 + 最多 2 个最新历史版本。
# 无论是用户在网页编辑还是 Agent 直接修改文件，都会自动归档上一版。

def _skill_hist_dir(skill_id: str) -> Path:
    safe = re.sub(r"[^a-zA-Z0-9_\-\u4e00-\u9fff]", "_", skill_id)
    return HISTORY_DIR / safe


def _load_hist_meta(skill_id: str) -> Dict[str, Any]:
    meta_path = _skill_hist_dir(skill_id) / "meta.json"
    if meta_path.exists():
        try:
            return json.loads(meta_path.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {}


def _save_hist_meta(skill_id: str, meta: Dict[str, Any]) -> None:
    d = _skill_hist_dir(skill_id)
    d.mkdir(parents=True, exist_ok=True)
    (d / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")


def sync_skill_history(skill_id: str, current_content: str, author: str = "agent") -> Dict[str, Any]:
    """确保 initial.md 与 last.md 同步；若磁盘文件被外部（如 Agent）修改，自动归档上一版。"""
    d = _skill_hist_dir(skill_id)
    d.mkdir(parents=True, exist_ok=True)
    initial_path = d / "initial.md"
    last_path = d / "last.md"
    meta = _load_hist_meta(skill_id)
    cur_hash = sha256_text(current_content)

    if not initial_path.exists() or not meta:
        ts = now_str()
        initial_path.write_text(current_content, encoding="utf-8")
        last_path.write_text(current_content, encoding="utf-8")
        meta = {
            "initialHash": cur_hash,
            "initialAt": ts,
            "lastHash": cur_hash,
            "lastAt": ts,
            "recent": [],  # 最多 2 条：{ "file": "rev_xxx.md", "hash": "...", "savedAt": "...", "author": "..." }
            "modified": False,
        }
        _save_hist_meta(skill_id, meta)
        return meta

    if cur_hash != meta.get("lastHash"):
        # 文件内容发生了变化（用户或 Agent 修改过）
        prev_content = read_text(last_path)
        prev_hash = meta.get("lastHash", "")
        prev_at = meta.get("lastAt", now_str())
        recent: List[Dict[str, Any]] = list(meta.get("recent", []))

        # 只有上一版不是最初版本，且不在 recent 中时，才推入 recent
        if prev_content and prev_hash != meta.get("initialHash"):
            if not any(r.get("hash") == prev_hash for r in recent):
                rev_name = f"rev_{int(time.time() * 1000)}.md"
                (d / rev_name).write_text(prev_content, encoding="utf-8")
                recent.insert(0, {"file": rev_name, "hash": prev_hash, "savedAt": prev_at, "author": author})

        # 只保留最多 2 个最新历史版本，清理多余文件
        while len(recent) > 2:
            dropped = recent.pop()
            dropped_file = d / dropped.get("file", "")
            if dropped_file.exists():
                try:
                    dropped_file.unlink()
                except Exception:
                    pass

        last_path.write_text(current_content, encoding="utf-8")
        meta["lastHash"] = cur_hash
        meta["lastAt"] = now_str()
        meta["recent"] = recent
        meta["modified"] = True
        _save_hist_meta(skill_id, meta)

    return meta


def get_skill_versions(skill_id: str, current_content: str) -> Dict[str, Any]:
    meta = sync_skill_history(skill_id, current_content, author="agent")
    d = _skill_hist_dir(skill_id)
    cur_hash = sha256_text(current_content)

    versions: List[Dict[str, Any]] = [
        {
            "key": "current",
            "label": "当前版本",
            "savedAt": meta.get("lastAt", now_str()),
            "content": current_content,
            "isCurrent": True,
        }
    ]

    for idx, r in enumerate(meta.get("recent", [])[:2], start=1):
        rev_path = d / r["file"]
        if rev_path.exists():
            versions.append(
                {
                    "key": r["file"],
                    "label": f"历史版本 {idx}",
                    "savedAt": r.get("savedAt", "—"),
                    "content": read_text(rev_path),
                    "isCurrent": False,
                }
            )

    initial_path = d / "initial.md"
    if initial_path.exists() and (meta.get("modified") or cur_hash != meta.get("initialHash")):
        versions.append(
            {
                "key": "initial",
                "label": "最初版本",
                "savedAt": meta.get("initialAt", "—"),
                "content": read_text(initial_path),
                "isCurrent": False,
            }
        )

    has_history = bool(meta.get("modified")) and len(versions) > 1
    return {"hasHistory": has_history, "versions": versions}


def list_local_skills(include_history: bool = True) -> List[Dict[str, Any]]:
    """严格只扫描本包体 .cursor/skills/*/SKILL.md，不读取电脑全局技能。"""
    if not SKILLS_DIR.exists():
        return []

    friendly_names = {
        "design-research": "前期调研与竞品对比",
        "product-review": "现有产品设计评估",
        "design-spec": "搭建设计规范",
        "layout-adapt": "页面适配与调字号",
        "state-coverage": "异常态与极限数据压测",
        "requirement-brief": "需求梳理与变更对照",
        "creative-packaging": "表现力与交互包装创意",
        "prototype-wire": "交互原型一键连线",
        "canvas-annotate": "画布交互标注辅助",
        "comment-summary": "Figma 评论一键总结",
        "figma-translate": "Figma 文件一键翻译",
        "design-lint": "交付前规范体检",
        "gamepad-nav-check": "手柄焦点流与多端体检",
        "asset-export-prep": "切图与资产导出前体检",
        "handoff-doc": "分角色交付说明书",
        "design-value-summary": "设计价值总结与复盘",
        "naming-check": "语义化命名",
        "skill-authoring": "编写设计技能",
        "designer-onboarding": "首次引导与建档",
        "figma-connect": "接通 Figma（Cursor / Codex）",
        "figma-bridge-connect": "接通画布桥（WorkBuddy）",
        "project-assets": "识别项目资产与找文件",
    }
    order = ["design-research", "product-review", "requirement-brief", "creative-packaging", "design-spec", "layout-adapt", "state-coverage", "prototype-wire", "canvas-annotate", "comment-summary", "figma-translate", "design-lint", "gamepad-nav-check", "asset-export-prep", "handoff-doc", "design-value-summary", "naming-check", "skill-authoring", "project-assets", "figma-connect", "figma-bridge-connect", "designer-onboarding"]

    skills: List[Dict[str, Any]] = []
    for sub in sorted(SKILLS_DIR.iterdir()):
        if not sub.is_dir():
            continue
        skill_md = sub / "SKILL.md"
        if not skill_md.exists():
            continue
        skill_id = sub.name
        raw = read_text(skill_md)
        fm, body = parse_frontmatter(raw)
        title = friendly_names.get(skill_id) or extract_h1(body) or fm.get("name") or skill_id
        desc = fm.get("description", "").strip()
        if not desc:
            for line in body.splitlines():
                s = line.strip()
                if s and not s.startswith("#"):
                    desc = s
                    break

        hist_info = get_skill_versions(skill_id, raw) if include_history else None
        skills.append(
            {
                "id": skill_id,
                "name": title,
                "description": desc,
                "path": f".cursor/skills/{skill_id}/SKILL.md",
                "triggerPrompt": f"为该项目执行「{title}」skill",
                "content": raw,
                "hasHistory": bool(hist_info and hist_info["hasHistory"]),
                "versionCount": len(hist_info["versions"]) if hist_info else 1,
                "clientLimits": SKILL_CLIENT_LIMITS.get(skill_id, []),
            }
        )

    skills.sort(key=lambda s: (order.index(s["id"]) if s["id"] in order else 999, s["name"]))
    return skills


# ---------- Project Parsing ----------

def parse_md_table(section_text: str) -> List[List[str]]:
    rows: List[List[str]] = []
    for line in section_text.splitlines():
        s = line.strip()
        if not s.startswith("|"):
            continue
        cells = [c.strip() for c in s.strip("|").split("|")]
        if all(re.match(r"^-+$", c) for c in cells if c):
            continue
        rows.append(cells)
    return rows[1:] if len(rows) > 1 else []


def split_sections(md: str) -> Dict[str, str]:
    sections: Dict[str, str] = {}
    current = "_top"
    buf: List[str] = []
    for line in md.splitlines():
        if line.startswith("## "):
            sections[current] = "\n".join(buf).strip()
            current = line[3:].strip()
            buf = []
        else:
            buf.append(line)
    sections[current] = "\n".join(buf).strip()
    return sections


def short_project_name(full_name: str) -> str:
    if not full_name:
        return "未命名项目"
    m = re.match(r"^([A-Za-z0-9]+)[-_·\s]", full_name.strip())
    return m.group(1) if m else full_name.strip()


def load_project_from_dir(proj_dir: Path, proj_id: str) -> Dict[str, Any]:
    card_md = read_text(proj_dir / "项目卡.md")
    secs = split_sections(card_md)

    def grab_field(sec_name: str, key: str) -> str:
        for line in secs.get(sec_name, "").splitlines():
            m = re.match(rf"^-\s*{re.escape(key)}[：:]\s*(.+)$", line.strip())
            if m:
                return m.group(1).strip()
        return ""

    status_lines = [
        l.strip()
        for l in secs.get("状态", "").splitlines()
        if l.strip() and not l.strip().startswith("<!--")
    ]
    status = status_lines[0] if status_lines else "未开始"

    full_name = grab_field("项目", "项目名称") or ""
    short_name = short_project_name(full_name) if full_name else "新项目"
    platform = grab_field("项目", "平台") or "未填写"
    stage = grab_field("项目", "当前阶段") or "未开始"
    role = grab_field("使用者", "岗位") or "未填写"
    language = grab_field("使用者", "语言") or "简体中文"
    client = grab_field("使用者", "客户端") or ""

    # Links from 项目卡
    recent_links: List[Dict[str, str]] = []
    asset_items: List[Dict[str, str]] = []

    for row in parse_md_table(secs.get("Figma 链接", "")):
        if len(row) < 2:
            continue
        purpose, url = row[0], row[1]
        note = (row[2] if len(row) > 2 else "").replace("`", "")
        if not url.startswith("http"):
            continue
        label = f"{full_name} · 通用组件" if "3619-2079" in url else (purpose or "Figma 文件")
        item = {"title": label, "subtitle": note or url, "url": url, "purpose": purpose}
        if purpose in ("工作文件", "需求文件"):
            recent_links.append(item)
            asset_items.append(item)
        else:
            recent_links.append({"title": f"{short_name} · {purpose}", "subtitle": note or url, "url": url, "purpose": purpose})

    # Libraries from 项目卡
    for row in parse_md_table(secs.get("资产库", "")):
        if len(row) < 3:
            continue
        lib_name, _lib_type, summary = row[0], row[1], row[2]
        asset_items.insert(0, {"title": f"{lib_name}·资产", "subtitle": summary, "url": "", "purpose": "资产库"})

    # Conventions
    conventions: List[str] = []
    for line in secs.get("已确认的项目约定", "").splitlines():
        s = line.strip()
        if s.startswith("- "):
            conventions.append(s[2:].strip())

    # Design guide docs
    guide_dir = proj_dir / "design-guide"
    progress_md = read_text(guide_dir / "进度.md")
    inventory_md = read_text(guide_dir / "盘点.md")
    layout_md = read_text(guide_dir / "layout.md")

    # Add layout spec link to asset_items if present
    layout_url_m = re.search(r"https://www\.figma\.com/[^\s]+", layout_md)
    if layout_url_m:
        asset_items.append(
            {
                "title": "2 · 适配规范（规范/适配规范）",
                "subtitle": "节点 6144:1683，基于 4K 3840×2160 基准生成",
                "url": layout_url_m.group(0),
                "purpose": "规范产出",
            }
        )

    # Parse memories from 进度.md + 项目卡.md
    memories: List[Dict[str, str]] = []
    for line in progress_md.splitlines():
        m = re.match(r"^-\s*(\d{4}-\d{2}-\d{2})\s+(.+)$", line.strip())
        if m:
            memories.append({"date": m.group(1), "target": "layout.md", "change": m.group(2).strip()})
    for row in parse_md_table(secs.get("最近更新", "")):
        if len(row) >= 3:
            memories.append({"date": row[0], "target": row[1], "change": row[2]})
    if not memories:
        memories.append({"date": now_str()[:10], "target": "项目卡.md", "change": f"已加载项目 {full_name}"})

    # Parse open gaps from 盘点.md
    gaps: List[Dict[str, str]] = []
    inv_secs = split_sections(inventory_md)
    for line in inv_secs.get("缺口", "").splitlines():
        s = line.strip()
        if s.startswith("- "):
            txt = s[2:].strip()
            if "：" in txt:
                t, d = txt.split("：", 1)
                gaps.append({"title": t.strip(), "detail": d.strip()})
            else:
                gaps.append({"title": txt, "detail": ""})

    # Docs status
    doc_defs = [
        ("盘点.md", "规范页盘点报告", "待确认", "扫描规范页资产、控件清单与标注冲突。"),
        ("layout.md", "布局与适配规范", "已生成", "基准分辨率、字号换算、控件高度与安全区规则。"),
        ("进度.md", "当前进度记录", "进行中", "记录近期迭代与当前阶段，供中断后接着做。"),
        ("foundations.md", "基础 Token（颜色 / 字号 / 间距 / 圆角）", "未生成", "待确认色彩标注冲突后，由「搭规范」阶段 2 生成。"),
        ("components.md", "控件清单与 8 部分控件卡", "未生成", "待建完组件和控件卡后，由「搭规范」阶段 4 同步写入。"),
        ("naming.md", "本项目词表（中文 ↔ 英文代号）", "未生成", "各技能遇到新词时经确认追加，保证人和 AI 统一用词。"),
    ]
    docs: List[Dict[str, str]] = []
    for fname, title, default_status, fallback_desc in doc_defs:
        fpath = guide_dir / fname
        exists = fpath.exists()
        # 注意：不能复用外层的 status（项目卡状态），否则项目会被误判为未就绪而一直显示新手引导
        doc_status = default_status if exists else "未生成"
        if exists and default_status == "未生成":
            doc_status = "已生成"
        mtime = datetime.fromtimestamp(fpath.stat().st_mtime).strftime("%Y-%m-%d") if exists else "—"
        docs.append(
            {
                "file": f"project/design-guide/{fname}",
                "title": title,
                "status": doc_status,
                "updatedAt": mtime,
                "summary": fallback_desc,
            }
        )

    def grab_prog(key: str) -> str:
        for line in progress_md.splitlines():
            m = re.match(rf"^-\s*{re.escape(key)}[：:]\s*(.+)$", line.strip())
            if m:
                return m.group(1).strip()
        return ""

    current_task = {
        "title": "适配规范稿与控件规范搭建" if progress_md else "待开始",
        "stage": grab_prog("当前阶段") or stage,
        "scope": grab_prog("范围") or "尚未设定范围",
        "output": grab_prog("产出") or "尚未产出",
        "statusNote": grab_prog("状态") or "等待开始下一步",
        "nextAction": {
            "label": "继续搭控件规范（基础 Token + 按钮）",
            "prompt": f"为项目「{short_name}」继续执行「搭建设计规范」skill，先确认盘点里的色彩冲突，然后做基础 Token 和按钮控件卡。",
        },
        "openGaps": gaps[:6],
    }

    return {
        "id": proj_id,
        "status": status,
        "shortName": short_name,
        "fullName": full_name or "新项目",
        "info": {
            "stage": stage,
            "role": role,
            "platform": platform,
            "language": language,
            "client": client,
        },
        "recentLinks": recent_links,
        "assets": asset_items,
        "currentTask": current_task,
        "docs": docs,
        "conventions": conventions,
        "memories": memories[:10],
    }


def load_all_projects() -> Tuple[List[Dict[str, Any]], str]:
    projects: List[Dict[str, Any]] = []
    if (PROJECT_DIR / "项目卡.md").exists():
        projects.append(load_project_from_dir(PROJECT_DIR, "default"))

    if PROJECTS_DIR.exists():
        for sub in sorted(PROJECTS_DIR.iterdir()):
            if sub.is_dir() and (sub / "项目卡.md").exists():
                projects.append(load_project_from_dir(sub, sub.name))

    active_id = "default"
    if ACTIVE_PROJECT_FILE.exists():
        saved = ACTIVE_PROJECT_FILE.read_text(encoding="utf-8").strip()
        if any(p["id"] == saved for p in projects):
            active_id = saved
    elif projects:
        active_id = projects[0]["id"]

    return projects, active_id


# 偏好开关：encouragerMode 由看板开关写入；workbuddyGuideShown 由 figma-bridge-connect 在首次讲完须知后写入。
PREF_DEFAULTS: Dict[str, bool] = {"encouragerMode": False, "workbuddyGuideShown": False}


def load_prefs() -> Dict[str, Any]:
    data: Dict[str, Any] = {}
    if PREFS_FILE.exists():
        try:
            data = json.loads(PREFS_FILE.read_text(encoding="utf-8")) or {}
        except Exception:
            data = {}
    return {k: bool(data.get(k, v)) for k, v in PREF_DEFAULTS.items()}


def save_prefs(prefs: Dict[str, Any]) -> Dict[str, Any]:
    # 只改传进来的键，其余保留原值，避免看板开关把助手写入的标记清掉
    clean = load_prefs()
    for k in PREF_DEFAULTS:
        if k in prefs:
            clean[k] = bool(prefs[k])
    PREFS_FILE.write_text(json.dumps(clean, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return clean


def _format_memory_md(title: str, mtype: str, summary: str, updated: str, body: str) -> str:
    clean_type = mtype if mtype in MEMORY_TYPE_LABELS else "preferences"
    clean_title = title.replace("\n", " ").strip() or "未命名记忆"
    clean_summary = summary.replace("\n", " ").strip()
    clean_updated = updated.strip() or datetime.now().strftime("%Y-%m-%d")
    clean_body = body.strip()
    return (
        f"---\n"
        f"title: {clean_title}\n"
        f"type: {clean_type}\n"
        f"summary: {clean_summary}\n"
        f"updated: {clean_updated}\n"
        f"---\n\n"
        f"{clean_body}\n"
    )


def list_memories() -> List[Dict[str, Any]]:
    if not MEMORY_DIR.exists():
        return []
    items: List[Dict[str, Any]] = []
    for f in sorted(MEMORY_DIR.glob("*.md"), key=lambda p: p.stat().st_mtime, reverse=True):
        if f.name.upper() == "MEMORY.MD":
            continue
        raw = read_text(f)
        fm, body = parse_frontmatter(raw)
        mtype = fm.get("type", "preferences")
        if mtype not in MEMORY_TYPE_LABELS:
            mtype = "preferences"
        updated = fm.get("updated") or datetime.fromtimestamp(f.stat().st_mtime).strftime("%Y-%m-%d")
        items.append(
            {
                "id": f.stem,
                "file": f"project/memory/{f.name}",
                "title": fm.get("title") or extract_h1(body) or f.stem,
                "type": mtype,
                "typeLabel": MEMORY_TYPE_LABELS[mtype],
                "summary": fm.get("summary") or "",
                "updated": updated,
                "body": body.strip(),
            }
        )
    items.sort(key=lambda x: (x["updated"], x["id"]), reverse=True)
    return items


def rebuild_memory_index() -> None:
    MEMORY_DIR.mkdir(parents=True, exist_ok=True)
    items = list_memories()
    lines = [
        "# 记忆索引",
        "",
        "每次对话先读本索引，需要细节时再按路径读取对应记忆文件。上限控制在精炼条数内，冲突时直接更新原文件而非重复追加。",
        "",
    ]
    if not items:
        lines.append("（暂无记录）")
    else:
        for it in items:
            lines.append(f"- [{it['title']}](./{it['id']}.md) · {it['typeLabel']} · {it['summary']}")
    MEMORY_INDEX.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _safe_memory_id(raw_id: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9_-]+", "-", raw_id.strip()).strip("-").lower()
    return slug[:48] or f"mem-{int(time.time())}"


# ---------- HTTP Handler ----------

def _guess_mime(path: Path) -> str:
    ext = path.suffix.lower()
    return {
        ".html": "text/html; charset=utf-8",
        ".htm": "text/html; charset=utf-8",
        ".png": "image/png",
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".webp": "image/webp",
        ".gif": "image/gif",
        ".svg": "image/svg+xml",
        ".css": "text/css; charset=utf-8",
        ".js": "application/javascript; charset=utf-8",
        ".json": "application/json; charset=utf-8",
    }.get(ext, "application/octet-stream")


def list_reports() -> List[Dict[str, Any]]:
    if not REPORTS_DIR.exists():
        return []
    out: List[Dict[str, Any]] = []
    for f in sorted(REPORTS_DIR.glob("*.html"), key=lambda p: p.stat().st_mtime, reverse=True):
        raw = read_text(f)
        m_title = re.search(r"<title>(.*?)</title>", raw, re.S)
        title = m_title.group(1).strip() if m_title else f.stem
        out.append(
            {
                "name": f.name,
                "title": title,
                "url": f"/reports/{quote(f.name)}",
                "updatedAt": datetime.fromtimestamp(f.stat().st_mtime).strftime("%Y-%m-%d %H:%M"),
            }
        )
    return out


class DashboardHandler(BaseHTTPRequestHandler):
    def log_message(self, format: str, *args: Any) -> None:
        return  # 安静运行，不刷屏

    def _send_json(self, payload: Any, status: int = 200) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _send_file(self, path: Path, content_type: str) -> None:
        if not path.exists():
            self.send_error(HTTPStatus.NOT_FOUND)
            return
        body = path.read_bytes()
        if path == ROOT / "项目看板.html":
            body = body.replace(b'data-board-mode="preview"', b'data-board-mode="live"', 1)
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _read_json_body(self) -> Dict[str, Any]:
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length) if length > 0 else b"{}"
        return json.loads(raw.decode("utf-8"))

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = unquote(parsed.path)

        if path in ("/", "/index.html", "/项目看板.html"):
            self._send_file(ROOT / "项目看板.html", "text/html; charset=utf-8")
            return

        if path == "/project/_dashboard-data.js":
            self._send_file(PROJECT_DIR / "_dashboard-data.js", "application/javascript; charset=utf-8")
            return

        if path.startswith("/reports/"):
            rel = path[len("/reports/"):].lstrip("/")
            if not rel or ".." in Path(rel).parts:
                self.send_error(HTTPStatus.FORBIDDEN)
                return
            target = (REPORTS_DIR / rel).resolve()
            try:
                target.relative_to(REPORTS_DIR.resolve())
            except ValueError:
                self.send_error(HTTPStatus.FORBIDDEN)
                return
            if not target.exists() or not target.is_file():
                self.send_error(HTTPStatus.NOT_FOUND)
                return
            self._send_file(target, _guess_mime(target))
            return

        if path == "/api/state":
            projects, active_id = load_all_projects()
            skills = list_local_skills()
            self._send_json(
                {
                    "live": True,
                    "updatedAt": now_str(),
                    "activeProjectId": active_id,
                    "projects": projects,
                    "skills": skills,
                    "reports": list_reports(),
                    "memories": list_memories(),
                    "prefs": load_prefs(),
                    "versions": read_versions(),
                }
            )
            return

        m_hist = re.match(r"^/api/skills/([^/]+)/history$", path)
        if m_hist:
            skill_id = m_hist.group(1)
            skill_md = SKILLS_DIR / skill_id / "SKILL.md"
            if not skill_md.exists():
                self._send_json({"error": "skill not found"}, 404)
                return
            info = get_skill_versions(skill_id, read_text(skill_md))
            self._send_json(info)
            return

        self.send_error(HTTPStatus.NOT_FOUND)

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        path = unquote(parsed.path)

        m_reveal = re.fullmatch(r"/api/skills/([\w-]+)/reveal", path)
        if m_reveal:
            port = self.server.server_port
            if (self.headers.get("Host") not in (f"127.0.0.1:{port}", f"localhost:{port}")
                    or self.headers.get("X-Dashboard-Action") != "reveal"):
                self._send_json({"error": "请从本地看板打开文件夹"}, 403)
                return
            # 只接受技能 ID，由服务定位文件；不打开请求传入的路径或外部软链。
            skill_md = SKILLS_DIR.resolve() / m_reveal.group(1) / "SKILL.md"
            if not skill_md.is_file() or skill_md.resolve() != skill_md:
                self._send_json({"error": "未找到当前技能文件"}, 404)
            elif not reveal(skill_md):
                self._send_json({"error": "未能打开系统文件夹"}, 500)
            else:
                self._send_json({"ok": True})
            return

        # 保存技能内容（立刻写回 .cursor/skills/<id>/SKILL.md）
        m_save = re.match(r"^/api/skills/([^/]+)$", path)
        if m_save:
            skill_id = m_save.group(1)
            skill_md = SKILLS_DIR / skill_id / "SKILL.md"
            if not skill_md.exists():
                self._send_json({"error": "skill not found"}, 404)
                return
            body = self._read_json_body()
            new_content = body.get("content", "")
            # 先同步当前磁盘状态，避免漏掉外部修改
            sync_skill_history(skill_id, read_text(skill_md), author="agent")
            skill_md.write_text(new_content, encoding="utf-8")
            hist = get_skill_versions(skill_id, new_content)
            self._send_json({"ok": True, "savedAt": now_str(), **hist})
            return

        # 恢复某个历史版本
        m_restore = re.match(r"^/api/skills/([^/]+)/restore$", path)
        if m_restore:
            skill_id = m_restore.group(1)
            skill_md = SKILLS_DIR / skill_id / "SKILL.md"
            if not skill_md.exists():
                self._send_json({"error": "skill not found"}, 404)
                return
            body = self._read_json_body()
            key = body.get("key", "")
            d = _skill_hist_dir(skill_id)
            target = (d / "initial.md") if key == "initial" else (d / key)
            if not target.exists():
                self._send_json({"error": "version not found"}, 404)
                return
            restored = read_text(target)
            sync_skill_history(skill_id, read_text(skill_md), author="user")
            skill_md.write_text(restored, encoding="utf-8")
            hist = get_skill_versions(skill_id, restored)
            self._send_json({"ok": True, "content": restored, "savedAt": now_str(), **hist})
            return

        # 新增一条记忆
        if path == "/api/memories/create":
            body = self._read_json_body()
            MEMORY_DIR.mkdir(parents=True, exist_ok=True)
            mtype = str(body.get("type", "preferences")).strip()
            if mtype not in MEMORY_TYPE_LABELS:
                mtype = "preferences"
            prefix = {"preferences": "pref", "feedback": "fb", "design": "design", "reference": "ref"}[mtype]
            mid = _safe_memory_id(f"{prefix}-{int(time.time() * 1000)}")
            target = MEMORY_DIR / f"{mid}.md"
            today = datetime.now().strftime("%Y-%m-%d")
            title = str(body.get("title", "")).strip() or "新记忆"
            summary = str(body.get("summary", "")).strip()
            content = str(body.get("body", "")).strip() or "- **规则**：\n- **原因**：\n- **触发场景**："
            target.write_text(_format_memory_md(title, mtype, summary, today, content), encoding="utf-8")
            rebuild_memory_index()
            mems = list_memories()
            created = next((x for x in mems if x["id"] == mid), None)
            self._send_json({"ok": True, "memory": created, "memories": mems, "updatedAt": now_str()})
            return

        # 更新一条记忆
        m_mem_upd = re.match(r"^/api/memories/([^/]+)/update$", path)
        if m_mem_upd:
            mid = m_mem_upd.group(1)
            if "/" in mid or "\\" in mid or ".." in mid:
                self._send_json({"error": "invalid id"}, 400)
                return
            target = MEMORY_DIR / f"{mid}.md"
            if not target.exists():
                self._send_json({"error": "memory not found"}, 404)
                return
            body = self._read_json_body()
            today = datetime.now().strftime("%Y-%m-%d")
            target.write_text(
                _format_memory_md(
                    str(body.get("title", "")),
                    str(body.get("type", "preferences")),
                    str(body.get("summary", "")),
                    today,
                    str(body.get("body", "")),
                ),
                encoding="utf-8",
            )
            rebuild_memory_index()
            mems = list_memories()
            updated_item = next((x for x in mems if x["id"] == mid), None)
            self._send_json({"ok": True, "memory": updated_item, "memories": mems, "updatedAt": now_str()})
            return

        # 删除一条记忆
        m_mem_del = re.match(r"^/api/memories/([^/]+)/delete$", path)
        if m_mem_del:
            mid = m_mem_del.group(1)
            if "/" in mid or "\\" in mid or ".." in mid:
                self._send_json({"error": "invalid id"}, 400)
                return
            target = MEMORY_DIR / f"{mid}.md"
            if target.exists():
                target.unlink()
            rebuild_memory_index()
            self._send_json({"ok": True, "memories": list_memories(), "updatedAt": now_str()})
            return

        # 保存可视化报告批注（直接写回 project/reports/<file> 的 #design-notes）
        if path == "/api/reports/save":
            body = self._read_json_body()
            fname = str(body.get("file", "")).strip()
            notes = body.get("notes")
            if not fname or "/" in fname or "\\" in fname or ".." in fname or not fname.endswith(".html"):
                self._send_json({"error": "invalid report file"}, 400)
                return
            target = (REPORTS_DIR / fname).resolve()
            try:
                target.relative_to(REPORTS_DIR.resolve())
            except ValueError:
                self._send_json({"error": "forbidden"}, 403)
                return
            if not target.exists():
                self._send_json({"error": "report not found"}, 404)
                return
            raw = read_text(target)
            safe_json = json.dumps(notes, ensure_ascii=False).replace("<", "\\u003c")
            updated, count = re.subn(
                r'(<script type="application/json" id="design-notes">)[\s\S]*?(</script>)',
                lambda m: m.group(1) + safe_json + m.group(2),
                raw,
                count=1,
            )
            if count == 0:
                self._send_json({"error": "missing #design-notes block"}, 400)
                return
            target.write_text(updated, encoding="utf-8")
            self._send_json({"ok": True, "savedAt": now_str()})
            return

        # 保存助手偏好开关（如设计师鼓励员模式）
        if path == "/api/prefs":
            body = self._read_json_body()
            saved = save_prefs(body)
            self._send_json({"ok": True, "prefs": saved, "updatedAt": now_str()})
            return

        # 将页面触发的指令发送到 Cursor 对话框（macOS 优先粘贴，失败自动降级为已复制）
        if path == "/api/send-to-cursor":
            body = self._read_json_body()
            prompt = str(body.get("prompt", "")).strip()
            if not prompt:
                self._send_json({"error": "empty prompt"}, 400)
                return
            copied = False
            pasted = False
            if sys.platform == "darwin":
                try:
                    subprocess.run(["pbcopy"], input=prompt.encode("utf-8"), check=True, timeout=2)
                    copied = True
                except Exception:
                    copied = False
                if copied:
                    script = (
                        'tell application "Cursor" to activate\n'
                        'delay 0.12\n'
                        'tell application "System Events"\n'
                        '  keystroke "l" using command down\n'
                        '  delay 0.16\n'
                        '  keystroke "v" using command down\n'
                        'end tell'
                    )
                    try:
                        res = subprocess.run(
                            ["osascript", "-e", script],
                            capture_output=True,
                            text=True,
                            timeout=3,
                        )
                        pasted = res.returncode == 0
                    except Exception:
                        pasted = False
            elif sys.platform.startswith("win"):
                # Windows：只复制到剪贴板（不模拟按键），页面提示用户 Ctrl+V
                try:
                    env = dict(os.environ, D33_CLIP=prompt)
                    res = subprocess.run(
                        ["powershell", "-NoProfile", "-Command",
                         "Set-Clipboard -Value $env:D33_CLIP"],
                        env=env, capture_output=True, timeout=5,
                        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                    )
                    copied = res.returncode == 0
                except Exception:
                    copied = False
            self._send_json({"ok": True, "mode": "pasted" if pasted else ("copied" if copied else "fallback")})
            return

        # 切换项目
        if path == "/api/projects/switch":
            body = self._read_json_body()
            proj_id = str(body.get("id", "default"))
            projects, _ = load_all_projects()
            if not any(p["id"] == proj_id for p in projects):
                self._send_json({"error": "project not found"}, 404)
                return
            ACTIVE_PROJECT_FILE.write_text(proj_id, encoding="utf-8")
            self._send_json({"ok": True, "activeProjectId": proj_id})
            return

        self.send_error(HTTPStatus.NOT_FOUND)


def find_port(preferred: int) -> int:
    for port in (preferred, preferred + 1, preferred + 2, 0):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind(("127.0.0.1", port))
                return s.getsockname()[1]
            except OSError:
                continue
    return 0


def main() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    port = int(sys.argv[1]) if len(sys.argv) > 1 else find_port(DEFAULT_PORT)
    server = ThreadingHTTPServer(("127.0.0.1", port), DashboardHandler)
    actual_port = server.server_address[1]
    url = f"http://127.0.0.1:{actual_port}/"
    print(f"DASHBOARD_URL={url}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
