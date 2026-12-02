#!/bin/bash
# 33 号设计师助手 · Python 运行环境（macOS）
#
# 两种用法：
#   source tools/runtime/py.sh              提供 find_python / ensure_python 函数，给双击入口用
#   bash tools/runtime/py.sh <脚本.py> [参数]  找到 Python 后运行脚本，给助手在对话里用
#
# 找不到 Python 时：
#   - 在终端窗口里（双击入口）：问一句是否下载便携版，同意后自动装好再继续；
#   - 在助手对话里（没有终端输入）：不弹任何窗口，退出码 3，并提示助手先征得用户同意，
#     再运行 bash tools/runtime/install_python.sh --yes。

D33_RUNTIME_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
D33_HOME="${DESIGNER33_HOME:-$HOME/.designer33}"

py_ok() {
  [ -n "$1" ] && [ -x "$1" ] || return 1
  "$1" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 8) else 1)' >/dev/null 2>&1
}

# 输出一个可用 Python 的绝对路径；找不到时返回 1，且不会触发「安装开发者工具」弹窗
find_python() {
  local c
  local cands=(
    "${DESIGNER33_PYTHON:-}"
    "$D33_HOME/python/bin/python3"
    /opt/homebrew/bin/python3
    /usr/local/bin/python3
    /Library/Frameworks/Python.framework/Versions/Current/bin/python3
  )
  c="$(command -v python3 2>/dev/null)"
  [ -n "$c" ] && [ "$c" != "/usr/bin/python3" ] && cands+=("$c")
  # WorkBuddy 自带的 Python（装了 WorkBuddy 的电脑通常就有，新版本排前面）
  while IFS= read -r c; do cands+=("$c"); done < <(ls -d "$HOME"/.workbuddy/binaries/python/versions/*/bin/python3 2>/dev/null | sort -rV)
  # /usr/bin/python3 在没装命令行工具的 Mac 上只是个占位程序，一调用就弹安装框，先确认工具已装
  if xcode-select -p >/dev/null 2>&1; then cands+=(/usr/bin/python3); fi
  for c in "${cands[@]}"; do
    if py_ok "$c"; then echo "$c"; return 0; fi
  done
  return 1
}

# 找不到就按场景处理。参数 --yes 表示用户已同意下载。成功时把路径写进全局变量 PY。
ensure_python() {
  PY="$(find_python)" && return 0
  if [ "$1" = "--yes" ] || [ "${DESIGNER33_AUTO_INSTALL:-}" = "1" ]; then
    bash "$D33_RUNTIME_DIR/install_python.sh" --yes || return 1
  elif [ -t 0 ]; then
    echo ""
    echo "这台电脑还没有可用的 Python（看板和各个脚本要用）。"
    echo "可以帮你下载便携版（约 20 MB，装在 $D33_HOME/python，不需要管理员密码，删掉该文件夹即卸载）。"
    read -r -p "现在下载吗？(y/n)：" ans
    [ "$ans" = "y" ] || [ "$ans" = "Y" ] || { echo "已取消。之后需要时重新双击即可。"; return 1; }
    bash "$D33_RUNTIME_DIR/install_python.sh" --yes || return 1
  else
    echo "[33 号助手] 没有可用的 Python。请先征得用户同意，再运行：bash tools/runtime/install_python.sh --yes（约 20 MB，装在用户目录，无需管理员密码）（速查 RT-01）" >&2
    return 3
  fi
  PY="$(find_python)" || { echo "❌ 安装后仍找不到 Python（速查 RT-02）" >&2; return 1; }
}

# 直接执行本文件时：找到 Python 并运行参数里的脚本
if [ "${BASH_SOURCE[0]}" = "$0" ]; then
  [ $# -ge 1 ] || { echo "用法：bash tools/runtime/py.sh <脚本.py> [参数]" >&2; exit 2; }
  ensure_python; rc=$?
  [ $rc -eq 0 ] || exit $rc
  exec "$PY" "$@"
fi
