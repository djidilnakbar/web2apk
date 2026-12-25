<div align="center">

# Web ke APK

**Ubah link atau HTML menjadi aplikasi Android, langsung dari HP lewat Termux.**

![Platform](https://img.shields.io/badge/platform-Termux-black)
![Python](https://img.shields.io/badge/python-3.10%2B-blue)
![Android](https://img.shields.io/badge/Android-7.0%2B-green)
![License](https://img.shields.io/badge/license-MIT-yellow)

</div>

## Fitur

- Sumber konten: URL https, kode HTML, file proyek, atau satu ZIP (subfolder tetap utuh, maks. 35 MB)
- Nama, ID paket, versi, dan ikon aplikasi bisa diatur
- Pilihan izin: kamera, mikrofon, lokasi, dan lainnya
- Progres build ditampilkan bertahap di browser
- Build dan tanda tangan APK dilakukan di HP

## Instalasi

Pasang [Termux dari F-Droid](https://f-droid.org/packages/com.termux/), lalu:

```bash
pkg install -y git make
git clone https://github.com/USERNAME/web2apk-termux.git
cd web2apk-termux
make run
```

Saat pertama kali, alat build dan Android platform diunduh otomatis (perlu internet). Halaman terbuka sendiri di browser. Hentikan dengan `CTRL + C`.

## Pasang sebagai perintah (pembaruan otomatis)

Dari folder hasil `git clone`:

```bash
make install
web2apk
```

Setiap dijalankan, `web2apk` mengambil versi terbaru dari GitHub. Saat offline atau ada perubahan lokal, versi yang ada tetap dipakai.

| Perintah | Fungsi |
| --- | --- |
| `make install` | Pasang alat build dan perintah `web2apk` |
| `make update` | Perbarui sekarang |
| `make uninstall` | Hapus perintah `web2apk` |

## Struktur

```
web2apk/
  server.py              Server lokal dan proses build
  generator.py           Pembuat project Android
  archive.py             Pemeriksa dan pengekstrak ZIP
  templates/             Kode Java aplikasi
  ui/                    Antarmuka web (HTML, CSS, JS)
tests/                   Tes otomatis
setup.sh                 Pemasang alat build
install.sh               Pemasang perintah web2apk
update.sh                Pembaruan otomatis
```

## Pengembangan

```bash
make test
```

## Catatan

- Cadangkan `~/web2apk/key.jks`. Tanpa kunci ini, aplikasi lama tidak bisa diperbarui.
- Izin notifikasi, media, dan bluetooth hanya diminta; fiturnya belum tersambung ke halaman web.
- Kunci tanda tangan memakai kata sandi bawaan. Jangan dipakai untuk rilis di Play Store.

## Lisensi

[MIT](LICENSE)
