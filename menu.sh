#!/usr/bin/env bash
# Menu utama, dibuka dengan "make run".
cd "$(dirname "$0")" || exit 1

# Bersihkan perintah singkat (mk, mw, mt, mu) buatan versi sebelumnya
[ ! -f "$HOME/.bashrc" ] || sed -i '/# web2apk-singkat$/d' "$HOME/.bashrc"
if [ -n "${PREFIX:-}" ]; then
  for c in mk mw mt mu; do
    ! grep -q web2apk-singkat "$PREFIX/bin/$c" 2>/dev/null || rm -f "$PREFIX/bin/$c"
  done
fi

B="" R="" GOLD="" GREEN="" CYAN="" GREY="" WHITE=""
if [ -t 1 ]; then
  e=$'\e[38;5;'
  B=$'\e[1m' R=$'\e[0m'
  GOLD="${e}220m" GREEN="${e}84m" CYAN="${e}87m" GREY="${e}250m" WHITE="${e}255m"
fi
line='════════════════════════════════════'
side() { printf '  %s║%s%b%s║%s\n' "$GOLD" "$R" "$1" "$GOLD" "$R"; }
blank() { side '                                    '; }
row() { side "$(printf '   %s%s%s  %s%-30s%s' "$1$B" "$2" "$R" "$WHITE" "$3" "$R")"; }

tampil() {
  printf '\n  %s╔%s╗%s\n' "$GOLD" "$line" "$R"
  blank
  side "         ${B}${GOLD}◆  W E B 2 A P K  ◆${R}        "
  side "      ${GREY}Website menjadi aplikasi${R}      "
  blank
  printf '  %s╠%s╣%s\n' "$GOLD" "$line" "$R"
  blank
  row "$GREEN" 1 "Untuk di Telegram"
  row "$CYAN" 2 "Untuk di Web"
  row "$GREY" 0 "Keluar"
  blank
  printf '  %s╚%s╝%s\n\n' "$GOLD" "$line" "$R"
}

jalan() { make --no-print-directory "$1"; }
pesan=""
while true; do
  tampil
  [ -z "$pesan" ] || printf '  %s\n' "$pesan"
  pesan=""
  printf '  %sPilih [0-2] : %s' "$B" "$R"
  read -r pilih || { echo; exit 0; }
  case $pilih in
    1) jalan _tele; exit ;;
    2) jalan _web; exit ;;
    0) exit 0 ;;
    *) pesan="Pilihan tidak tersedia." ;;
  esac
  [ ! -t 1 ] || printf '\033[H\033[2J'
done
