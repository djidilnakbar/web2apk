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

B="" R="" GOLD="" GREEN="" RED="" GREY="" WHITE="" CYAN=""
C=("" "" "" "" "" "")
if [ -t 1 ]; then
  e=$'\e[38;5;'
  B=$'\e[1m' R=$'\e[0m'
  GOLD="${e}220m" GREEN="${e}84m" RED="${e}210m" GREY="${e}245m" WHITE="${e}255m" CYAN="${e}87m"
  C=("$GOLD" "${e}215m" "${e}212m" "${e}141m" "${e}111m" "$CYAN")
fi
# Bingkai selebar menu utama (isi 36 kolom)
edge() {
  local c p='══════'
  printf '  %s%s' "${C[0]}" "$1"
  for c in "${C[@]}"; do printf '%s%s' "$c" "$p"; done
  printf '%s%s\n' "$2" "$R"
}
side() { printf '  %s║%s%s%s║%s\n' "${C[0]}" "$R" "$1" "${C[5]}" "$R"; }
blank() { side '                                    '; }
# tanda, warna, nama, status
baris() { side "$(printf '  %s%s%s %s%-18.18s%s%-14s%s' "$2" "$1" "$R" "$WHITE" "$3" "$2" "$4" "$R")"; }
bilah() { # persen -> 10 kotak
  local i n=$(($1 / 10))
  for ((i = 0; i < 10; i++)); do
    if ((i < n)); then printf '%s▰' "${C[i * 6 / 10]}"; else printf '%s▱' "$GREY"; fi
  done
}

mkdir -p "$DATA"
: > "$LOG"
STATUS="$DATA/pasang.status"
printf '\n'; edge ╔ ╗; blank
side "         $B$GOLD◆  W E B 2 A P K  $CYAN◆$R        "
if [ "$total" -gt 0 ]; then
  side "$(printf '      %sMengunduh %2d komponen baru%s    ' "$GREY" "$total" "$R")"
else
  side "       ${GREY}Daftar komponen aplikasi$R     "
fi
blank; edge ╠ ╣; blank

# Komponen yang sudah ada ditampilkan lebih dulu
for p in "${semua[@]}"; do
  if terpasang "$p"; then baris ✓ "$GREEN" "$p" Tersedia; fi
done
[ "$jar" = 1 ] || baris ✓ "$GREEN" android-platform Tersedia

gagal=0
# tampil "nama" perintah...
tampil() {
  local nama="$1" pid i=0 pct f='|/-\'; shift
  : > "$STATUS"
  "$@" </dev/null >>"$LOG" 2>&1 3>"$STATUS" &
  pid=$!
  if [ -t 1 ]; then
    while kill -0 "$pid" 2>/dev/null; do
      # persentase asli dari apt atau wget
      pct=$(tr '\r' '\n' < "$STATUS" | awk -F: '
        /^dlstatus:/ {p = $3 * 0.6} /^pmstatus:/ {p = 60 + $3 * 0.4}
        match($0, /[0-9]+%/) {p = substr($0, RSTART, RLENGTH - 1)}
        END {p = int(p); print (p > 100 ? 100 : p)}')
      printf '\r'
      printf '  %s║%s  %s%s%s %s%-16.16s%s %s%3d%%  %s║%s' "${C[0]}" "$R" "$GOLD" "${f:i++%4:1}" "$R" \
        "$WHITE" "$nama" "$(bilah "$pct")" "$GOLD" "$pct" "${C[5]}" "$R"
      sleep 0.2
    done
    printf '\r'
  fi
  if wait "$pid"; then
    baris ✓ "$GREEN" "$nama" Terpasang
  else
    gagal=$((gagal + 1))
    baris ✗ "$RED" "$nama" Gagal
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
  [ -t 1 ] && printf '  %s║%s  %sMenyiapkan daftar paket...%s        %s║%s' "${C[0]}" "$R" "$GREY" "$R" "${C[5]}" "$R"
  pkg update -y </dev/null >>"$LOG" 2>&1
  [ -t 1 ] && printf '\r'
  for p in "${kurang[@]}"; do tampil "$p" pasang "$p"; done
fi
[ "$jar" = 0 ] || tampil android-platform platform
rm -f "$STATUS"

blank; edge ╠ ╣
if [ "$gagal" = 0 ]; then
  side "       $GREEN$B✓  Semua komponen siap$R       "
  edge ╚ ╝
  [ "${1:-}" != lihat ] || rm -f "$LOG"
  exit 0
fi
side "$(printf '      %s%2d komponen gagal dipasang%s    ' "$RED$B" "$gagal" "$R")"
side "  ${GREY}Periksa internet, lalu ketik mk.$R  "
side "  ${GREY}Rincian: ~/web2apk/pasang.log$R     "
edge ╚ ╝
exit 1
