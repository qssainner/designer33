#!/bin/bash
# 下载便携版 Python 到 ~/.designer33/python（macOS）。不需要管理员密码，不改系统设置。
# 用法：bash tools/runtime/install_python.sh [--yes]
# 版本与下载源见同目录 portable-python.txt；先走国内镜像，失败再走 GitHub；下载后按 SHA256SUMS 校验。

set -u
DIR="$(cd "$(dirname "$0")" && pwd -P)"
CONF="$DIR/portable-python.txt"
D33_HOME="${DESIGNER33_HOME:-$HOME/.designer33}"
conf() { sed -n "s/^$1=//p" "$CONF" | head -1; }
TAG="$(conf TAG)"; VER="$(conf VERSION)"; MIRROR="$(conf MIRROR)"; FALLBACK="$(conf FALLBACK)"

if [ "${1:-}" != "--yes" ] && [ -t 0 ]; then
  read -r -p "下载便携版 Python ${VER}（约 20 MB）到 ${D33_HOME}/python？(y/n)：" ans
  [ "$ans" = "y" ] || [ "$ans" = "Y" ] || { echo "已取消。"; exit 1; }
fi

case "$(uname -m)" in
  arm64|aarch64) ARCH=aarch64 ;;
  x86_64) ARCH=x86_64 ;;
  *) echo "❌ 不支持的芯片架构：$(uname -m)（速查 RT-03）"; exit 1 ;;
esac
FILE="cpython-${VER}+${TAG}-${ARCH}-apple-darwin-install_only_stripped.tar.gz"
FILE_URL="cpython-${VER}%2B${TAG}-${ARCH}-apple-darwin-install_only_stripped.tar.gz"

TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

fetch() { curl -fL --retry 2 --connect-timeout 15 -sS -o "$2" "$1"; }

echo "正在下载 Python ${VER}（${ARCH}）…"
ok=0
for base in "$MIRROR" "$FALLBACK"; do
  if fetch "$base/$TAG/SHA256SUMS" "$TMP/SHA256SUMS" && fetch "$base/$TAG/$FILE_URL" "$TMP/$FILE"; then
    ok=1; break
  fi
  echo "⚠️  从 $base 下载失败，换下一个源…"
done
[ $ok -eq 1 ] || { echo "❌ 下载失败，请检查网络后重试（速查 RT-02）"; exit 1; }

want="$(grep " ${FILE}\$" "$TMP/SHA256SUMS" | awk '{print $1}' | head -1)"
got="$(shasum -a 256 "$TMP/$FILE" | awk '{print $1}')"
if [ -z "$want" ] || [ "$want" != "$got" ]; then
  echo "❌ 文件校验不通过，已丢弃（速查 RT-02）"; exit 1
fi

mkdir -p "$TMP/x" && tar -xzf "$TMP/$FILE" -C "$TMP/x" || { echo "❌ 解压失败（速查 RT-02）"; exit 1; }
[ -x "$TMP/x/python/bin/python3" ] || { echo "❌ 安装包内容不完整（速查 RT-02）"; exit 1; }
mkdir -p "$D33_HOME"
rm -rf "$D33_HOME/python"
mv "$TMP/x/python" "$D33_HOME/python"
xattr -dr com.apple.quarantine "$D33_HOME/python" 2>/dev/null
"$D33_HOME/python/bin/python3" -c 'import sys; print("✅ Python " + sys.version.split()[0] + " 已就绪：" + sys.executable)' || { echo "❌ 装好后无法运行（速查 RT-02）"; exit 1; }
