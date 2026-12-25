#!/usr/bin/env bash
# Perbarui web2apk dari repositori git. Gagal memperbarui tidak boleh menghalangi aplikasi.

main() {
  cd "$(dirname "$0")" || return 0
  say() { printf '  %s\n' "$1"; }

  if ! command -v git >/dev/null || [ ! -d .git ]; then
    say "Pembaruan otomatis tidak aktif (pasang lewat git clone)"
    return 0
  fi
  if ! git rev-parse --verify -q '@{upstream}' >/dev/null; then
    say "Pembaruan otomatis tidak aktif (cabang belum terhubung ke GitHub)"
    return 0
  fi

  say "Memeriksa pembaruan..."
  local limit=()
  command -v timeout >/dev/null && limit=(timeout 20)
  if ! GIT_TERMINAL_PROMPT=0 "${limit[@]}" git fetch -q 2>/dev/null; then
    say "Tidak bisa terhubung, memakai versi yang ada"
    return 0
  fi

  local old new
  old=$(git rev-parse HEAD)
  new=$(git rev-parse '@{upstream}')
  if git merge-base --is-ancestor "$new" "$old"; then
    say "Sudah versi terbaru"
    return 0
  fi
  # --ff-only menolak menimpa perubahan atau commit lokal
  if ! git merge -q --ff-only "$new" 2>/dev/null; then
    say "Ada perubahan lokal, pembaruan dilewati (cek: git status)"
    return 0
  fi
  if ! python -c "import web2apk.server" >/dev/null 2>&1; then
    git reset -q --keep "$old"
    say "Versi baru bermasalah, kembali ke versi sebelumnya"
    return 0
  fi
  say "Diperbarui: ${old:0:7} -> ${new:0:7}"
}

main "$@"
exit 0
