#!/usr/bin/env bash
# Pasang perintah "web2apk" yang memperbarui diri sebelum dijalankan.
set -euo pipefail
cd "$(dirname "$0")"
DIR="$(pwd)"
BIN="${PREFIX:-$HOME/.local}/bin"
CMD="$BIN/web2apk"

command -v git >/dev/null || pkg install -y git

mkdir -p "$BIN"
{
  echo '#!/usr/bin/env bash'
  echo '# dibuat oleh web2apk install'
  printf 'DIR=%q\n' "$DIR"
  echo 'bash "$DIR/update.sh"'
  echo 'exec make --no-print-directory -C "$DIR" run'
} > "$CMD"
chmod +x "$CMD"

printf '\n  Terpasang. Jalankan dari mana saja dengan: web2apk\n'
if [ ! -d .git ]; then
  printf '  Catatan: folder ini bukan hasil git clone, jadi pembaruan otomatis belum aktif.\n'
fi
case ":$PATH:" in *":$BIN:"*) ;; *) printf '  Tambahkan %s ke PATH terlebih dahulu.\n' "$BIN" ;; esac
