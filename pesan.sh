#!/usr/bin/env bash
# Pesan untuk perintah make.
cd "$(dirname "$0")" && . ./gaya.sh
case $1 in
  bantuan)
    logo
    kepala "Daftar perintah"
    for x in "install|Unduh semua paket" "run|Jalankan aplikasi" "update|Perbarui aplikasi"; do
      printf '  %s▸%s %smake %-9s%s%s%s\n' "$RED" "$R" "$B$WHITE" "${x%|*}" "$R$GREY" "${x#*|}" "$R"
    done
    printf '\n' ;;
  siap)
    kepala "Instalasi selesai"
    beres "Seluruh paket siap digunakan"
    info "Langkah berikutnya: make run"
    printf '\n' ;;
  selesai) printf '\n'; info "Ketik: make run"; printf '\n' ;;
esac
