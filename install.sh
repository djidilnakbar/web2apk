#!/usr/bin/env bash
# Langkah akhir "make update".
# Hapus perintah "web2apk" dari versi sebelumnya, hanya jika dibuat oleh proyek ini.
CMD="${PREFIX:-$HOME/.local}/bin/web2apk"
if grep -q "dibuat oleh web2apk install" "$CMD" 2>/dev/null; then
  rm -f "$CMD"
fi
# Berhasil: bersihkan layar. Gagal: biarkan pesannya terlihat.
DIR="$(dirname "$0")"
if [ -e "$DIR/.update-gagal" ]; then
  rm -f "$DIR/.update-gagal"
elif [ -t 1 ]; then
  sleep 3 # beri waktu membaca hasil pembaruan
  printf '\033[H\033[2J\033[3J'
fi
bash "$(dirname "$0")/menu.sh"
