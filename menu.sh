#!/usr/bin/env bash
# Daftar pilihan, dipakai oleh "make" dan di akhir "make update".
# Sekaligus memasang perintah singkat mk, mw, mt, mu.
DIR="$(cd "$(dirname "$0")" && pwd)"
RC="$HOME/.bashrc"
PAIRS="mk:menu mw:web mt:tele mu:update"
touch "$RC"
sed -i '/# web2apk-singkat$/d' "$RC" # alias lama bisa menunjuk folder yang salah
[ -z "$(tail -c1 "$RC")" ] || echo >> "$RC"

if [ -n "${PREFIX:-}" ]; then
  # Termux: pasang sebagai program. Jika folder dipindah, dicari lagi otomatis.
  for pair in $PAIRS; do
    cmd="$PREFIX/bin/${pair%:*}"
    # jangan menimpa program lain yang namanya sama
    if [ -e "$cmd" ] && ! grep -q web2apk-singkat "$cmd" 2>/dev/null; then
      echo "  ${pair%:*} dipakai program lain, tidak dipasang."
      continue
    fi
    {
      printf '#!%s/bin/bash\n# web2apk-singkat\ndir=%q\ntarget=%s\n' "$PREFIX" "$DIR" "${pair#*:}"
      cat <<'LAUNCH'
if [ ! -f "$dir/menu.sh" ]; then
  found=$(find "$HOME" -maxdepth 5 -path '*/web2apk/server.py' 2>/dev/null | head -n1)
  if [ -z "$found" ]; then
    echo "Folder web2apk tidak ditemukan. Masuk ke foldernya, lalu ketik: make"
    exit 1
  fi
  dir=${found%/web2apk/server.py}
fi
exec make --no-print-directory -C "$dir" "$target" "$@"
LAUNCH
    } > "$cmd"
    chmod +x "$cmd"
  done
else
  for pair in $PAIRS; do
    printf "alias %s='make --no-print-directory -C %q %s' # web2apk-singkat\n" \
      "${pair%:*}" "$DIR" "${pair#*:}" >> "$RC"
  done
fi

# Warna hanya dipakai di terminal
B="" R="" GOLD="" GREEN="" CYAN="" PINK="" GREY="" WHITE=""
C=("" "" "" "" "" "")
if [ -t 1 ]; then
  e=$'\e[38;5;'
  B=$'\e[1m' R=$'\e[0m'
  GOLD="${e}220m" GREEN="${e}84m" CYAN="${e}87m" PINK="${e}212m" GREY="${e}250m" WHITE="${e}255m"
  C=("$GOLD" "${e}215m" "$PINK" "${e}141m" "${e}111m" "$CYAN")
fi
# Garis bingkai bergradasi: 36 kolom (6 warna), warna sisi kiri dan kanan mengikuti ujungnya
part='══════' mid='══════'
edge() {
  printf '  %s%s%s%s%s%s%s%s%s%s%s%s%s%s%s%s%s\n' "${C[0]}" "$1" "$part" "${C[1]}" "$part" \
    "${C[2]}" "$mid" "${C[3]}" "$mid" "${C[4]}" "$part" "${C[5]}" "$part" "$2" "$R" "" ""
}
side() { printf '  %s║%s%b%s║%s\n' "${C[0]}" "$R" "$1" "${C[5]}" "$R"; }
blank() { side '                                    '; }
# warna, perintah singkat, perintah lengkap, keterangan
row() { side "$(printf ' %s▸ %s%-3s%s%-12s%s: %s%-16s%s' "$1" "$B" "$2" "$R$GREY" "$3" "$1" "$WHITE" "$4" "$R")"; }

title="${C[0]}W ${C[1]}E ${C[2]}B ${C[3]}2 ${C[4]}A ${C[5]}P ${C[5]}K"

printf '\n'
edge ╔ ╗
blank
side "         ${B}${GOLD}◆  ${title}  ${CYAN}◆${R}        "
side "      ${GREY}Website menjadi aplikasi${R}      "
blank
edge ╠ ╣
side "  ${B}${GOLD}PERINTAH SINGKAT${R}                  "
blank
row "$GOLD" mk "make" "Menu utama"
row "$CYAN" mw "make web" "Buka di Chrome"
row "$GREEN" mt "make tele" "Bot Telegram"
row "$PINK" mu "make update" "Perbarui"
blank
edge ╠ ╣
side "      ${GREY}✦ Ketik ${B}${GOLD}mk${R}${GREY} kapan saja ✦${R}       "
edge ╚ ╝
printf '\n'
