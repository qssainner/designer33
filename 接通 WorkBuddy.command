#!/bin/bash
# 33 号设计师助手 · 接通 WorkBuddy：写连接器配置、清旧中继、复制插件清单路径
# 逻辑在 tools/scripts/connect_workbuddy.py；这里只负责找到 Python（没有就征得同意后装便携版）。
cd "$(dirname "$0")/." || exit 1
# shellcheck source=/dev/null
source tools/runtime/py.sh
ensure_python || exit $?
exec "$PY" tools/scripts/connect_workbuddy.py "$@"
