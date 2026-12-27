#!/usr/bin/env bash
# Pesan untuk perintah make.
cd "$(dirname "$0")" && . ./gaya.sh
case $1 in
  bantuan)
    kepala "Daftar perintah"
    for x in "run|Jalankan aplikasi" "install|Pasang paket" "update|Perbarui aplikasi"; do
      printf '  %s▸%s %smake %-9s%s%s%s\n' "$RED" "$R" "$B$WHITE" "${x%|*}" "$R$GREY" "${x#*|}" "$R"
    done
    printf '\n' ;;
  siap) printf '\n'; beres "Paket siap digunakan"; catat "Ketik: make run"; printf '\n' ;;
  selesai) printf '\n'; info "Ketik: make run"; printf '\n' ;;
esac
