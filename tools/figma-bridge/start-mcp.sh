#!/bin/bash
# WorkBuddy 连接器入口：每次启动时现找 Node，再启动画布桥 MCP。
# 不在 mcp.json 里写死 Node 路径，WorkBuddy 升级后自带 Node 的目录变了也不会断（速查 WB-13）。
# stdout 只能输出 MCP 协议内容，提示信息一律写到 stderr。
DIR="$(cd "$(dirname "$0")" && pwd -P)"
# shellcheck source=/dev/null
source "$DIR/_find-node.sh"
NODE="$(find_node)"
if [ -z "$NODE" ]; then
  echo "[figma-bridge] 没找到 Node 18 以上版本：请重跑工程根目录的「接通 WorkBuddy.command」（速查 WB-13）" >&2
  exit 1
fi
exec "$NODE" "$DIR/relay/bin/cli.js" mcp
