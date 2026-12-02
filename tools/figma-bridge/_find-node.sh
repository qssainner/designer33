#!/bin/bash
# 找一个可用的 Node（>=18）并输出其绝对路径；找不到时输出空。
# 优先系统 Node，其次 WorkBuddy 自带的 Node（设计师电脑通常没装 Node，但装了 WorkBuddy 就有）。

node_ok() {
  local n="$1"
  [ -x "$n" ] || return 1
  local major
  major=$("$n" -p 'process.versions.node.split(".")[0]' 2>/dev/null) || return 1
  [ -n "$major" ] && [ "$major" -ge 18 ] 2>/dev/null
}

find_node() {
  local cand
  for cand in "$(command -v node 2>/dev/null)" /opt/homebrew/bin/node /usr/local/bin/node; do
    if [ -n "$cand" ] && node_ok "$cand"; then
      # 解析成真实路径，避免写入配置的是会变的 shim
      (cd "$(dirname "$cand")" && echo "$(pwd -P)/$(basename "$cand")")
      return 0
    fi
  done
  for cand in $(ls -d "$HOME"/.workbuddy/binaries/node/versions/*/bin/node 2>/dev/null | sort -r); do
    if node_ok "$cand"; then
      echo "$cand"
      return 0
    fi
  done
  return 1
}
