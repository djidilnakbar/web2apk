#!/usr/bin/env bash
# Memasang paket yang belum ada. Jika semua lengkap, tidak menampilkan apa pun.
# "bash paket.sh lihat" menampilkan daftar walau sudah lengkap.
# Kode keluar: 0 lengkap, 1 ada yang gagal.
cd "$(dirname "$0")" || exit 1
command -v pkg >/dev/null && command -v dpkg-query >/dev/null || exit 0 # hanya Termux

DATA="$HOME/web2apk"
LOG="$DATA/pasang.log"
URL="https://dl.google.com/android/repository/platform-34-ext7_r03.zip"

# Daftar di HP digabung dengan daftar terbaru di GitHub (jika ada internet)
daftar() {
  cat paket.txt 2>/dev/null
  if [ -d .git ] && command -v git >/dev/null; then
    GIT_TERMINAL_PROMPT=0 timeout 5 git fetch -q >/dev/null 2>&1
    echo
    git show '@{upstream}:paket.txt' 2>/dev/null
  fi
}
terpasang() { dpkg-query -W -f='${Status}' "$1" 2>/dev/null | grep -q 'install ok installed'; }

semua=() kurang=()
while read -r p; do
  [[ $p =~ ^[a-z0-9][a-z0-9+.-]*$ ]] || continue # abaikan komentar dan nama tidak sah
  semua+=("$p")
  terpasang "$p" || kurang+=("$p")
done < <(daftar | tr -d '\r' | sort -u)

jar=0
[ -f android.jar ] || [ -f "$DATA/android.jar" ] || jar=1
total=$(( ${#kurang[@]} + jar ))
[ "$total" -gt 0 ] || [ "${1:-}" = lihat ] || exit 0

B="" R="" GOLD="" GREEN="" RED="" GREY="" DIM="" WHITE=""
if [ -t 1 ]; then
  e=$'\e[38;5;'
  B=$'\e[1m' R=$'\e[0m'
  GOLD="${e}220m" GREEN="${e}114m" RED="${e}210m" GREY="${e}245m" DIM="${e}238m" WHITE="${e}255m"
fi
garis() { printf '  %s──────────────────────────────────%s\n' "$DIM" "$R"; }
ket() { # keterangan singkat tiap komponen
  case $1 in
    aapt2) echo "Pengemas APK" ;;
    apksigner) echo "Tanda tangan" ;;
    android-platform) echo "Dasar Android" ;;
    cloudflared) echo "Tautan publik" ;;
    d8) echo "Pengolah kode" ;;
    git) echo "Pembaruan" ;;
    make) echo "Perintah make" ;;
    nano) echo "Editor teks" ;;
    openjdk-17) echo "Java" ;;
    python) echo "Mesin utama" ;;
    unzip) echo "Pembuka zip" ;;
    wget) echo "Pengunduh" ;;
    *) echo "Komponen" ;;
  esac
}
# tanda, warna tanda, nama
baris() { printf '  %s%s%s  %s%-17s%s%s%s\e[K\n' "$2" "$1" "$R" "$WHITE" "$3" "$GREY" "$(ket "$3")" "$R"; }
bilah() { # persen
  local i n=$(($1 * 28 / 100))
  printf '  '
  for ((i = 0; i < 28; i++)); do
    if ((i < n)); then printf '%s━' "$GOLD"; else printf '%s━' "$DIM"; fi
  done
  printf ' %s%3d%%%s\e[K' "$B$WHITE" "$1" "$R"
}
[ -t 1 ] || baris() { printf '  %s  %-17s%s\n' "$1" "$3" "$(ket "$3")"; }

mkdir -p "$DATA"
: > "$LOG"
STATUS="$DATA/pasang.status"
trap '[ -t 1 ] && printf "\e[?25h"' EXIT
trap 'exit 130' INT TERM
printf '\n\n  %sW  E  B  2  A  P  K%s\n' "$B$GOLD" "$R"
if [ "$total" -gt 0 ]; then
  printf '  %sMenyiapkan %s komponen%s\n' "$GREY" "$total" "$R"
else
  printf '  %sKomponen aplikasi%s\n' "$GREY" "$R"
fi
garis; printf '\n'
siap=$(( ${#semua[@]} + 1 - total ))
if [ "${1:-}" = lihat ]; then
  for p in "${semua[@]}"; do
    if terpasang "$p"; then baris ✓ "$GREEN" "$p"; fi
  done
  [ "$jar" = 1 ] || baris ✓ "$GREEN" android-platform
elif [ "$siap" -gt 0 ]; then
  printf '  %s✓%s  %s%s komponen sudah tersedia%s\n\n' "$GREEN" "$R" "$GREY" "$siap" "$R"
fi
SECONDS=0 no=0
gagal=0
# tampil "nama" perintah...
tampil() {
  local nama="$1" pid i=0 pct f=(⠋ ⠙ ⠹ ⠸ ⠼ ⠴ ⠦ ⠧ ⠇ ⠏); shift
  no=$((no + 1))
  : > "$STATUS"
  "$@" </dev/null >>"$LOG" 2>&1 3>"$STATUS" &
  pid=$!
  if [ -t 1 ]; then
    printf '\e[?25l' # sembunyikan kursor
    while kill -0 "$pid" 2>/dev/null; do
      # persentase asli dari apt atau wget
      pct=$(tr '\r' '\n' < "$STATUS" | awk -F: '
        /^dlstatus:/ {p = $3 * 0.6} /^pmstatus:/ {p = 60 + $3 * 0.4}
        match($0, /[0-9]+%/) {p = substr($0, RSTART, RLENGTH - 1)}
        END {p = int(p); print (p > 100 ? 100 : p)}')
      printf '\r'
      baris "${f[i++ % 10]}" "$GOLD" "$nama"
      printf '\e[K\n'
      bilah $(( ((no - 1) * 100 + pct) / total ))
      printf '\r\e[2A'
      sleep 0.12
    done
    printf '\r'
  fi
  if wait "$pid"; then
    baris ✓ "$GREEN" "$nama"
  else
    gagal=$((gagal + 1))
    baris ✗ "$RED" "$nama"
  fi
}
pasang() {
  DEBIAN_FRONTEND=noninteractive apt-get install -y \
    -o Dpkg::Options::=--force-confold -o APT::Status-Fd=3 "$1"
}
platform() {
  local tmp hasil=1
  tmp="$(mktemp -d)" || return 1
  wget -q --show-progress --progress=bar:force -O "$tmp/p.zip" "$URL" 2>&3 &&
    unzip -o -q -j "$tmp/p.zip" '*/android.jar' -d "$tmp" &&
    mv "$tmp/android.jar" "$DATA/android.jar" && hasil=0
  rm -rf "$tmp"
  return $hasil
}

if [ ${#kurang[@]} -gt 0 ]; then
  [ -t 1 ] && printf '  %sMenghubungkan ke server...%s' "$GREY" "$R"
  pkg update -y </dev/null >>"$LOG" 2>&1
  [ -t 1 ] && printf '\r\e[K'
  for p in "${kurang[@]}"; do tampil "$p" pasang "$p"; done
fi
[ "$jar" = 0 ] || tampil android-platform platform
if [ "$total" -gt 0 ] && [ -t 1 ]; then
  printf '\e[K\n'; bilah 100; printf '\n\e[?25h'
fi

printf '\n'; garis
if [ "$gagal" = 0 ]; then
  printf '  %s✓ Siap digunakan%s  %s%02d:%02d%s\n\n' "$B$GREEN" "$R" "$GREY" $((SECONDS / 60)) $((SECONDS % 60)) "$R"
  [ "${1:-}" != lihat ] || rm -f "$LOG"
  exit 0
fi
printf '  %s✗ %s komponen gagal%s\n' "$B$RED" "$gagal" "$R"
printf '  %sPeriksa internet, lalu ketik make install.%s\n' "$GREY" "$R"
printf '  %sRincian: ~/web2apk/pasang.log%s\n\n' "$GREY" "$R"
exit 1
