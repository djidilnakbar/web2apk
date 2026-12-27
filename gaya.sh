# Gaya tampilan Termux: putih, merah, abu-abu. Dipakai semua skrip.
B="" R="" RED="" WHITE="" GREY="" GREEN="" DIM="" TAG=""
if [ -t 1 ]; then
  B=$'\e[1m' R=$'\e[0m'
  RED=$'\e[38;5;196m' WHITE=$'\e[38;5;255m' GREY=$'\e[38;5;245m' GREEN=$'\e[38;5;114m' DIM=$'\e[38;5;238m'
  TAG=$'\e[1;38;5;255;48;5;160m'
fi
garis() { printf '  %s━━━━━━━━━━━━%s━━━━━━━━━━━━━━━━━━━━━━%s\n' "$RED" "$DIM" "$R"; }
# kepala "Judul halaman"
kepala() {
  printf '\n  %s WEB2APK %s  %s%s%s\n' "$TAG" "$R" "$B$WHITE" "$1" "$R"
  garis
  printf '\n'
}
info()  { printf '  %s▸%s %s%s%s\n' "$RED" "$R" "$WHITE" "$1" "$R"; }
beres() { printf '  %s✓%s %s%s%s\n' "$GREEN" "$R" "$WHITE" "$1" "$R"; }
salah() { printf '  %s✗%s %s%s%s\n' "$RED" "$R" "$WHITE" "$1" "$R"; }
catat() { printf '    %s%s%s\n' "$GREY" "$1" "$R"; }
# Logo besar, lebar 29 kolom
logo() {
  printf '\n'
  printf '   %s%s%s\n' "$B$WHITE" '█   █ █▀▀ █▀▄ ▀▀█ ▄▀▄ █▀█ █ █' "$R"
  printf '   %s%s%s\n' "$B$WHITE" '█ █ █ █▀▀ █▀▄ █▀▀ █▀█ █▀▀ █▀▄' "$R"
  printf '   %s%s%s\n' "$B$RED"   '▀▄▀▄▀ ▀▀▀ ▀▀  ▀▀▀ ▀ ▀ ▀   ▀ ▀' "$R"
  printf '   %s%s%s\n' "$GREY"    'Ubah website menjadi aplikasi' "$R"
}
