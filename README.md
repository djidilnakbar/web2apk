<div align="center">

<img src="web2apk/assets/banner.jpg" alt="Web2Apk" width="100%">

# Web2Apk

**Ubah tautan atau HTML menjadi aplikasi Android, langsung dari HP lewat Termux, di browser maupun Telegram.**

![Platform](https://img.shields.io/badge/platform-Termux-black)
![Python](https://img.shields.io/badge/python-3.10%2B-blue)
![Android](https://img.shields.io/badge/Android-7.0%2B-green)
![License](https://img.shields.io/badge/license-MIT-yellow)

</div>

## Fitur

- Sumber konten: URL https, kode HTML, file proyek, atau satu ZIP (maks. 35 MB)
- Nama, ID paket, versi, ikon, dan izin aplikasi dapat diatur
- Build dan tanda tangan APK dilakukan di HP
- Mini App Telegram dengan akses terbatas untuk pengguna terdaftar
- Panel admin lokal untuk mengelola akses

## Instalasi

Pasang [Termux dari F-Droid](https://f-droid.org/packages/com.termux/), lalu:

```bash
pkg install -y git make
git clone https://github.com/USERNAME/web2apk-termux.git
cd web2apk-termux
make
```

`make` atau `mk` memasang paket yang belum ada, lalu menampilkan pilihan. Jika semua lengkap, langsung tampil menu.

Daftar paket ada di `paket.txt`. Tambahkan nama paket di sana (juga bisa langsung di GitHub), lalu ketik `mk`: paket baru terpasang otomatis.

## Perintah

| Perintah | Fungsi |
| --- | --- |
| `make web` atau `mw` | Versi web lokal di Chrome |
| `make tele` atau `mt` | Bot Telegram dan panel admin |
| `make update` atau `mu` | Perbarui aplikasi dan lengkapi alat build |
| `make edit` | Ubah token atau ID |
| `make test` | Jalankan tes otomatis |

Perintah singkat `mk`, `mw`, `mt`, `mu` aktif setelah menjalankan `make` sekali. Jika tidak jalan, masuk ke folder proyek lalu ketik `make` lagi.

Hentikan dengan `CTRL + C`.

## Menjalankan di Telegram

1. Buat bot melalui [@BotFather](https://t.me/BotFather) dan salin tokennya.
2. Siapkan ID Telegram Anda (angka).
3. Jalankan `make tele`, lalu isi token dan ID saat diminta.
4. Kirim `/start` ke bot Anda.

Alamat publik dibuat otomatis melalui Cloudflare Tunnel dan berganti setiap bot dijalankan. Tombol di pesan sambutan lama diperbarui otomatis, dan sambungan yang mati dibuat ulang. Untuk alamat tetap, buat Named Tunnel di Cloudflare yang mengarah ke `http://127.0.0.1:8080`, lalu isi `PUBLIC_URL` dan `TUNNEL_TOKEN` di `telegram.env`.

## Konfigurasi

Semua pengaturan ada di `telegram.env` (contoh: `telegram.env.example`):

```
BOT_TOKEN=token_dari_botfather
OWNER_ID=id_telegram_anda
```

## Panel admin

Buka alamat `Panel admin` yang tampil di Termux setelah `make tele`, di HP yang sama. Port-nya acak setiap dijalankan. Token bot dan ID pemilik bisa diganti dengan mengetuk ikon di kiri atas panel. Tanpa password; hanya bisa diakses dari HP itu sendiri.


## Pembaruan

`make update` menyamakan isi folder dengan repo GitHub (folder hasil `git clone`). Perubahan yang dibuat di HP disimpan di `git stash`; `telegram.env` tidak tersentuh.

## Struktur

```
web2apk/
  server.py       Server lokal dan proses build
  telegram.py     Bot dan Mini App Telegram
  admin.py        Panel admin
  generator.py    Pembuat project Android
  archive.py      Pemeriksa dan pengekstrak ZIP
  templates/      Kode Java aplikasi
  ui/             Antarmuka web
  assets/         Gambar bot
tests/            Tes otomatis
```

## Keamanan

- Token bot disimpan di `telegram.env` dan tidak ikut ke Git.
- Daftar pengguna dan kunci tanda tangan disimpan di `~/web2apk/`, di luar repositori.
- Cadangkan `~/web2apk/key.jks`. Tanpa kunci ini, aplikasi lama tidak dapat diperbarui.
- Kunci tanda tangan memakai kata sandi bawaan. Jangan dipakai untuk rilis di Play Store.

## Lisensi

[MIT](LICENSE)
