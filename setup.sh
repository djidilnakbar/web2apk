#!/data/data/com.termux/files/usr/bin/bash
# Memasang alat build dan mengunduh android.jar resmi dari Google.
set -euo pipefail
cd "$(dirname "$0")"
DATA="$HOME/web2apk"
URL="https://dl.google.com/android/repository/platform-34-ext7_r03.zip"

echo "[1/3] Memperbarui daftar paket"
pkg update -y
echo "[2/3] Memasang alat build"
pkg install -y python openjdk-17 aapt2 d8 apksigner wget unzip cloudflared
echo "[3/3] Menyiapkan Android platform 34"
mkdir -p "$DATA"
if [ ! -f android.jar ] && [ ! -f "$DATA/android.jar" ]; then
  tmp="$(mktemp -d)"
  trap 'rm -rf "$tmp"' EXIT
  wget -O "$tmp/platform.zip" "$URL"
  unzip -o -j "$tmp/platform.zip" '*/android.jar' -d "$tmp"
  mv "$tmp/android.jar" "$DATA/android.jar"
fi
echo "Setup selesai."
