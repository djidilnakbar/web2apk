#!/usr/bin/env bash
# Perbarui web2apk dari repositori git. Gagal memperbarui tidak boleh menghalangi aplikasi.

main() {
  cd "$(dirname "$0")" || return 0
  rm -f .update-gagal
  . ./gaya.sh
  row() { printf '  %s%s%s %s%-9s%s%s%s\n' "$1" "$2" "$R" "$GREY" "$3" "$B$WHITE" "$4" "$R"; }
  head() { kepala "Pembaruan aplikasi"; }
  note() { printf '\n'; catat "$1"; garis; }
  ok() { row "$GREEN" "✓" "Status" "$1"; }
  warn() { row "$RED" "✗" "Status" "$1"; }

  head
  if ! command -v git >/dev/null || [ ! -d .git ]; then
    warn "Belum aktif"
    note "Pasang melalui git clone."
    return 0
  fi
  if ! git rev-parse --verify -q '@{upstream}' >/dev/null; then
    warn "Belum aktif"
    note "Cabang belum terhubung ke GitHub."
    return 0
  fi

  row "$RED" "◈" "Periksa" "Memeriksa pembaruan..."
  local limit=()
  command -v timeout >/dev/null && limit=(timeout 20)
  if ! GIT_TERMINAL_PROMPT=0 "${limit[@]}" git fetch -q 2>/dev/null; then
    touch .update-gagal
    warn "Gagal memeriksa"
    note "Versi terpasang tetap digunakan."
    return 0
  fi

  local old new
  old=$(git rev-parse HEAD)
  new=$(git rev-parse '@{upstream}')
  if git merge-base --is-ancestor "$new" HEAD; then
    ok "Tidak ada pembaruan"
    row "$RED" "★" "Versi" "${old:0:7}"
    note "Anda sudah memakai versi terbaru."
    return 0
  fi
  row "$RED" "↓" "Unduh" "Memasang pembaruan..."
  # Perubahan yang belum disimpan diamankan di git stash
  local me=(-c user.name=web2apk -c user.email=web2apk@localhost)
  if ! git diff --quiet HEAD; then
    git "${me[@]}" stash push -q
  fi
  # Gabungkan: jika bentrok, versi GitHub yang dipakai. telegram.env tidak tersentuh.
  if ! git "${me[@]}" merge -q --no-edit -X theirs "$new" >/dev/null 2>&1; then
    git merge --abort 2>/dev/null
    if ! git reset -q --hard "$new"; then
      touch .update-gagal
      warn "Gagal dipasang"
      note "Periksa dengan: git status"
      return 0
    fi
  fi
  if ! python -c "import web2apk.server" >/dev/null 2>&1; then
    git reset -q --hard "$old"
    touch .update-gagal
    warn "Dipulihkan"
    note "Versi baru bermasalah, versi lama dipakai."
    return 0
  fi
  ok "Pembaruan terpasang"
  row "$RED" "★" "Versi" "${new:0:7}"
  note "Anda sudah memakai versi terbaru."
}

main "$@"
exit 0
