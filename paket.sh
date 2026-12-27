#!/usr/bin/env bash
# Memasang paket yang belum ada. Jika semua lengkap, tidak menampilkan apa pun.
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

kurang=()
while read -r p; do
  [[ $p =~ ^[a-z0-9][a-z0-9+.-]*$ ]] || continue # abaikan komentar dan nama tidak sah
  terpasang "$p" || kurang+=("$p")
done < <(daftar | tr -d '\r' | sort -u)

jar=0
[ -f android.jar ] || [ -f "$DATA/android.jar" ] || jar=1
total=$(( ${#kurang[@]} + jar ))
[ "$total" -gt 0 ] || exit 0

B="" R="" GOLD="" GREEN="" RED="" GREY="" WHITE=""
if [ -t 1 ]; then
  e=$'\e[38;5;'
  B=$'\e[1m' R=$'\e[0m'
  GOLD="${e}220m" GREEN="${e}84m" RED="${e}210m" GREY="${e}245m" WHITE="${e}255m"
fi
garis() { printf '  %s════════════════════════════════════%s\n' "$GOLD" "$R"; }

mkdir -p "$DATA"
: > "$LOG"
printf '\n'; garis
printf '  %s◆ W E B 2 A P K%s\n  %sMemasang %s komponen baru%s\n' "$GOLD$B" "$R" "$GREY" "$total" "$R"
garis; printf '\n'

no=0 gagal=0
# tampil "nama" perintah...
tampil() {
  local nama="$1" pid i=0 f='|/-\'; shift
  no=$((no + 1))
  "$@" </dev/null >>"$LOG" 2>&1 &
  pid=$!
  if [ -t 1 ]; then
    while kill -0 "$pid" 2>/dev/null; do
      printf '\r  %s%s%s %s%2d/%-2d%s %s%-20s%s' "$GOLD" "${f:i++%4:1}" "$R" "$GREY" "$no" "$total" "$R" "$WHITE" "$nama" "$R"
      sleep 0.15
    done
    printf '\r'
  fi
  if wait "$pid"; then
    printf '  %s✓%s %s%2d/%-2d%s %s%-20s%s %sTerpasang%s\n' "$GREEN" "$R" "$GREY" "$no" "$total" "$R" "$WHITE" "$nama" "$R" "$GREEN" "$R"
  else
    gagal=$((gagal + 1))
    printf '  %s✗%s %s%2d/%-2d%s %s%-20s%s %sGagal%s\n' "$RED" "$R" "$GREY" "$no" "$total" "$R" "$WHITE" "$nama" "$R" "$RED" "$R"
  fi
}
pasang() {
  DEBIAN_FRONTEND=noninteractive apt-get install -y \
    -o Dpkg::Options::=--force-confold "$1"
}
platform() {
  local tmp hasil=1
  tmp="$(mktemp -d)" || return 1
  wget -q -O "$tmp/p.zip" "$URL" &&
    unzip -o -q -j "$tmp/p.zip" '*/android.jar' -d "$tmp" &&
    mv "$tmp/android.jar" "$DATA/android.jar" && hasil=0
  rm -rf "$tmp"
  return $hasil
}

if [ ${#kurang[@]} -gt 0 ]; then
  printf '  %sMenyiapkan daftar paket...%s\n\n' "$GREY" "$R"
  pkg update -y </dev/null >>"$LOG" 2>&1
  for p in "${kurang[@]}"; do tampil "$p" pasang "$p"; done
fi
[ "$jar" = 0 ] || tampil "android-platform" platform

printf '\n'
if [ "$gagal" = 0 ]; then
  printf '  %s✓ Semua komponen siap%s\n' "$GREEN$B" "$R"; garis
  exit 0
fi
printf '  %s%s komponen gagal dipasang%s\n' "$RED$B" "$gagal" "$R"
printf '  %sPeriksa internet, lalu ketik mk lagi.%s\n  %sRincian: ~/web2apk/pasang.log%s\n' "$GREY" "$R" "$GREY" "$R"
garis
exit 1
