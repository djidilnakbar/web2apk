#!/usr/bin/env bash
# Memasang web2apk-manga.zip terbaru dari folder Download, lalu mengunggahnya ke GitHub.
# Dipanggil otomatis oleh "make run". Zip yang sama tidak dipasang dua kali.

main() {
  command -v pkg >/dev/null || return 0 # hanya Termux
  local zip dir src sum tmp mark="$HOME/web2apk/zip-terpasang"
  zip=$(ls -t "$HOME"/storage/downloads/web2apk-manga*.zip 2>/dev/null | head -n1)
  [ -n "$zip" ] || return 0
  sum=$(cksum < "$zip")
  [ "$sum" != "$(cat "$mark" 2>/dev/null)" ] || return 0

  dir=$(cd "$(dirname "$0")" && pwd)
  if [ ! -f "$dir/web2apk/server.py" ]; then
    src=$(find "$HOME" -maxdepth 5 -path '*/web2apk/server.py' 2>/dev/null | head -n1)
    dir=${src%/web2apk/server.py}
  fi
  [ -n "$dir" ] && cd "$dir" || { echo "  Folder proyek tidak ditemukan. Lakukan git clone dulu."; return 1; }

  echo "  Memasang pembaruan..."
  git fetch -q && git reset -q '@{upstream}' || { echo "  GitHub tidak terjangkau. Dicoba lagi nanti."; return 1; }
  tmp=$(mktemp -d)
  if ! unzip -qo "$zip" -d "$tmp" || [ ! -f "$tmp/web2apk--main/web2apk/server.py" ]; then
    rm -rf "$tmp"; echo "  File zip rusak. Unduh ulang."; return 1
  fi
  cp -rf "$tmp"/web2apk--main/. .
  (cd "$tmp/web2apk--main" && find . -type f ! -name telegram.env) |
    while read -r f; do git check-ignore -q "$f" || git add -- "$f"; done
  rm -rf "$tmp"
  git diff --cached --quiet ||
    git -c user.name=web2apk -c user.email=web2apk@localhost commit -qm "Pembaruan web2apk" || return 1
  git push -q || { echo "  Gagal mengunggah ke GitHub. Periksa token, lalu ketik make run lagi."; return 1; }
  mkdir -p "${mark%/*}" && echo "$sum" > "$mark"
  echo "  Pembaruan terpasang dan terunggah."
}

if [ "${1:-}" = auto ]; then
  main "$@" || sleep 3 # kegagalan tidak boleh menghalangi menu
  exit 0
fi
main "$@" || exit 1
src=$(find "$HOME" -maxdepth 5 -path '*/web2apk/server.py' 2>/dev/null | head -n1)
[ -z "$src" ] || make -C "${src%/web2apk/server.py}" run
