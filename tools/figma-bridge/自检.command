#!/bin/bash
# 33 号设计师助手 · 画布桥自检：中继、插件、已连接文件
# 逻辑在 tools/scripts/selfcheck.py；这里只负责找到 Python（没有就征得同意后装便携版）。
cd "$(dirname "$0")/../.." || exit 1
# shellcheck source=/dev/null
source tools/runtime/py.sh
ensure_python || exit $?
exec "$PY" tools/scripts/selfcheck.py "$@"
