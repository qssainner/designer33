"""33 号画布桥 · 自检：中继是否在线、哪些 Figma 文件已运行插件、版本是否一致、技能链接是否正常。"""

from __future__ import annotations

import subprocess
import sys

import common as c


def main() -> int:
    c.setup_console()
    c.say("")
    c.say(f"33 号设计师助手 v{c.read_version() or '?'} · 画布桥自检")
    node = c.find_node()
    if not node:
        c.say(f"❌ 没找到 Node（需要 18 以上），请先完整打开一次 WorkBuddy，再运行工程根目录的「接通 WorkBuddy{c.LAUNCHER_EXT}」（速查 WB-13）。")
        return 1
    c.say(f"Node：{node}（{c.node_version(node)}）")
    link = c.ensure_workbuddy_link()
    if link not in ("ok", "fixed"):
        c.say(f"⚠️  .workbuddy/skills：{link}（速查 RT-04）")
    c.say("")
    rc = subprocess.run([node, str(c.CLI), "doctor"]).returncode
    c.say("")
    subprocess.run([node, str(c.CLI), "list-files"])
    k = c.KEYS
    c.say(f"""
看法（编号对应 .cursor/skills/figma-bridge-connect/WorkBuddy须知与速查.md）：
- 「中继离线」：WorkBuddy 没信任 figma-bridge 连接器，或信任后没重启 WorkBuddy（WB-01）。
- 「端口上跑的不是本工程的中继」：重跑工程根目录的「接通 WorkBuddy{c.LAUNCHER_EXT}」会自动清掉（WB-02）。
- 「插件不在线」：在 Figma 目标文件里按 {k['run_plugin']} 运行「33号画布桥（无白名单agent改稿用）」（WB-03）。
- 「版本不一致」：在文件里重新运行一次插件；仍不一致就重新导入插件（WB-04）。
- 「Running … Cancel 一直不消失」：正常，Figma 对常驻插件的固定提示，不要点 Cancel（WB-05）。""")
    return rc


if __name__ == "__main__":
    sys.exit(main())
