"""33 号设计师助手 · WorkBuddy 接通 Figma（一次性，可重复运行；更新工程后也重跑一次）。

WorkBuddy 不在 Figma 官方远程 MCP 的客户端名单里，改走「本地画布桥」：
  WorkBuddy ⇄ 本机 MCP（tools/figma-bridge/relay）⇄ 本机中继 127.0.0.1:9741 ⇄ Figma 桌面端插件（Plugin API）
本脚本做五件事：找 Node、停掉旧版本中继、把画布桥登记进 WorkBuddy 连接器配置、
修好 .workbuddy/skills 链接、打开插件目录和 Figma。

用法：python connect_workbuddy.py [--no-open]
"""

from __future__ import annotations

import json
import shutil
import sys
import time

import common as c


def stop_old_relay(node: str, quiet: bool = False) -> None:
    expected = c.expected_bridge_version()
    st = c.relay_status(node)
    pids = c.listening_pids(c.RELAY_PORT)
    if st.get("online"):
        v = st.get("serverVersion") or "未知"
        if v == expected:
            c.say(f"✅ 已有本工程中继在线（v{v}），保持不动。")
            return
        c.say(f"⚠️  端口 {c.RELAY_PORT} 上是旧中继（v{v}，期望 v{expected}），它会挡住新画布桥，正在停止…")
        if not pids:
            c.say("❌ 找不到旧中继的进程，请重启电脑后再试（速查 WB-02）。")
            return
        for pid in pids:
            try:
                c.kill_pid(pid)
            except Exception as e:
                c.say(f"❌ 停止进程 {pid} 失败：{e}（速查 WB-02）")
        time.sleep(0.5)
        c.say("✅ 旧中继已停止。重启 WorkBuddy 后，连接器会自动拉起新中继。")
    elif pids:
        c.say(f"⚠️  端口 {c.RELAY_PORT} 被其他程序占用（进程 {', '.join(map(str, pids))}），不是画布桥，没有动它。"
              "画布桥需要这个端口，请关掉该程序（速查 WB-02）。")
    elif not quiet:
        c.say(f"ℹ️  端口 {c.RELAY_PORT} 没有中继在线，跳过清理。")


def write_config() -> bool:
    cfg = c.WB_CONFIG
    c.ensure_dir(cfg.parent)
    data: dict = {}
    if cfg.exists():
        raw = cfg.read_text(encoding="utf-8")
        try:
            data = json.loads(raw or "{}")
        except Exception as e:
            c.say(f"❌ 现有 {cfg} 不是合法 JSON，已停止（原文件未改动）：{e}")
            return False
        shutil.copy2(cfg, cfg.with_name(cfg.name + ".bak-" + time.strftime("%Y%m%d-%H%M%S")))
    servers = data.setdefault("mcpServers", {})
    before = json.dumps(servers.get("figma-bridge"), sort_keys=True)
    servers["figma-bridge"] = c.mcp_entry()
    cfg.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    changed = before != json.dumps(servers["figma-bridge"], sort_keys=True)
    c.say(("✅ 已写入" if changed else "✅ 无需变更") + f" WorkBuddy 连接器配置：{cfg}（figma-bridge）")
    others = [k for k in servers if k != "figma-bridge"]
    c.say("   其他连接器：" + ("、".join(others) if others else "无"))
    return True


def main(no_open: bool = False, quiet: bool = False) -> int:
    c.setup_console()
    if not quiet:
        c.say("")
        c.say("== 33 号设计师助手 · 接通 WorkBuddy ==")
        c.say("")
    if not c.CLI.exists() or not c.MANIFEST.exists():
        c.say("❌ 找不到 tools/figma-bridge，请确认工程文件夹完整。")
        return 1

    node = c.find_node()
    if not node:
        c.say("❌ 没找到 Node（需要 18 以上）。画布桥要用它。")
        c.say("   装了 WorkBuddy 的电脑通常自带：请先完整打开一次 WorkBuddy 再重跑本脚本（速查 WB-13）。")
        return 1
    c.say(f"✅ Node：{node}（{c.node_version(node)}）")

    stop_old_relay(node, quiet=quiet)

    if not c.figma_app():
        c.say("⚠️  没找到 Figma 桌面端。画布桥只能在桌面端运行，网页版不行。")

    c.ensure_dir(c.EXPORTS)
    if not write_config():
        return 1

    link = c.ensure_workbuddy_link()
    if link == "fixed":
        c.say("✅ 已修好 .workbuddy/skills（让 WorkBuddy 读到本包体的技能）")
    elif link != "ok":
        c.say(f"⚠️  .workbuddy/skills 未能自动修好：{link}（速查 RT-04）")

    if quiet:
        return 0

    if c.copy_to_clipboard(str(c.MANIFEST)):
        c.say("✅ 插件清单路径已复制到剪贴板")
    if not no_open:
        c.reveal(c.MANIFEST)
        c.open_figma()

    k = c.KEYS
    c.say(f"""
—— 接下来只需你动手 4 下 ——
1. WorkBuddy：左下角「+」→ Connectors → Manage connectors → 右上角 Custom connectors
   → figma-bridge 点「信任」，然后完全退出并重开 WorkBuddy（新配置要重启才生效）。
2. Figma 桌面端装插件（每台电脑一次）：
   - 公司已发布组织版：Resources（Shift+I）→ Plugins，搜「33号画布桥」直接运行；
   - 还没有组织版：Plugins → Development → Import plugin from manifest…
     {k['paste_path']}，选中 manifest.json。
   插件清单：{c.MANIFEST}
3. 打开要改的文件，按 {k['run_plugin']}（或 {k['quick_actions']} 搜「33号画布桥」）运行一次。
   认准「33号画布桥（无白名单agent改稿用）」；列表里的「Figma Local Bridge（本地设计桥）」是旧版，别选。
   以后再打开这个文件，点空白画布，在右侧属性栏点「重新连接画布桥」即可。
4. 回到 WorkBuddy 对话发「好了」，助手会自检并接着干活。

小提示：Figma 顶部「Running 33号画布桥… Cancel」提示条会一直在，属正常，不要点 Cancel。
真正的接通标志是另一条「33 号画布桥已连接：<文件名>」提示（停留 10 秒）。
想确认连通：双击 tools/figma-bridge/自检{c.LAUNCHER_EXT}""")
    return 0


if __name__ == "__main__":
    sys.exit(main(no_open="--no-open" in sys.argv[1:]))
