#!/data/data/com.termux/files/usr/bin/bash
# Memasang semua paket web2apk dan android.jar resmi dari Google. Aman dijalankan berulang.
set -uo pipefail
cd "$(dirname "$0")"
DATA="$HOME/web2apk"
URL="https://dl.google.com/android/repository/platform-34-ext7_r03.zip"
LOG="$DATA/install.log"
PAKET=(git make nano python openjdk-17 aapt2 d8 apksigner wget unzip cloudflared procps)
ALAT=(git make nano python javac keytool aapt2 d8 apksigner wget unzip cloudflared pkill)

B="" R="" G="" M="" K="" C=""
if [ -t 1 ]; then
  B=$'\e[1m' R=$'\e[0m' G=$'\e[38;5;84m' M=$'\e[38;5;210m' K=$'\e[38;5;220m' C=$'\e[38;5;245m'
fi
garis() { printf '  %s────────────────────────────────%s\n' "$K" "$R"; }
judul() { printf '\n  %s%s%s\n' "$B" "$1" "$R"; }
ok()    { printf '  %s✓%s %s\n' "$G" "$R" "$1"; }
gagal() { printf '  %s✗%s %s\n' "$M" "$R" "$1"; }
berhenti() {
  gagal "$1"
  printf '\n  %sCatatan lengkap: %s%s\n' "$C" "$LOG" "$R"
  tail -n 8 "$LOG"
  printf '\n  Periksa internet, lalu jalankan lagi: make run\n'
  exit 1
}
coba() { local i; for i in 1 2 3; do "$@" >>"$LOG" 2>&1 && return 0; sleep 2; done; return 1; }

command -v pkg >/dev/null || { gagal "Perintah pkg tidak ada. Jalankan di Termux."; exit 1; }
mkdir -p "$DATA" && : >"$LOG"

garis; printf '  %sWEB2APK%s  Pemasangan paket\n' "$K$B" "$R"; garis

judul "1/4  Daftar paket"
coba pkg update -y || berhenti "Daftar paket gagal diperbarui"
ok "Daftar paket terbaru"

judul "2/4  Paket (${#PAKET[@]})"
n=0
for p in "${PAKET[@]}"; do
  n=$((n+1))
  printf '  %s… %2d/%d %s%s\r' "$C" "$n" "${#PAKET[@]}" "$p" "$R"
  coba pkg install -y "$p" || { printf '\n'; berhenti "Gagal memasang $p"; }
  printf '\033[K'; ok "$p"
done

judul "3/4  Android platform 34"
if [ -f android.jar ] || [ -f "$DATA/android.jar" ]; then
  ok "android.jar sudah ada"
else
  tmp="$(mktemp -d)"
  trap 'rm -rf "$tmp"' EXIT
  printf '  %sMengunduh, mohon tunggu...%s\n' "$C" "$R"
  wget -q --show-progress -O "$tmp/platform.zip" "$URL" || berhenti "Unduhan android.jar gagal"
  unzip -o -j "$tmp/platform.zip" '*/android.jar' -d "$tmp" >>"$LOG" 2>&1 || berhenti "File unduhan rusak"
  mv "$tmp/android.jar" "$DATA/android.jar" || berhenti "android.jar gagal disimpan"
  ok "android.jar terpasang"
fi

judul "4/4  Pemeriksaan"
kurang=()
for a in "${ALAT[@]}"; do command -v "$a" >/dev/null || kurang+=("$a"); done
[ ${#kurang[@]} -eq 0 ] || berhenti "Belum tersedia: ${kurang[*]}"
ok "Semua alat siap"

printf '\n'; garis
printf '  %sPemasangan selesai.%s\n  Bot Telegram : make tele\n  Studio lokal : make web\n' "$G$B" "$R"
garis
