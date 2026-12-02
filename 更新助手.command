#!/bin/bash
# 33 号设计师助手 · 更新助手：把新版包体合并进当前文件夹，保留 project/ 里的资料与记忆
# 逻辑在 tools/scripts/update.py；这里只负责找到 Python（没有就征得同意后装便携版）。
cd "$(dirname "$0")/." || exit 1
# shellcheck source=/dev/null
source tools/runtime/py.sh
ensure_python || exit $?
exec "$PY" tools/scripts/update.py "$@"
