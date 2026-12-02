#!/bin/bash
# 33 号设计师助手 · 打开项目看板：本地服务没起就在后台起一个，然后打开浏览器
# 逻辑在 tools/scripts/open_dashboard.py；这里只负责找到 Python（没有就征得同意后装便携版）。
cd "$(dirname "$0")/." || exit 1
# shellcheck source=/dev/null
source tools/runtime/py.sh
ensure_python || exit $?
exec "$PY" tools/scripts/open_dashboard.py "$@"
