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

## Pasang di panel (Pterodactyl dan sejenisnya)

Kebutuhan server: Linux **x86_64**, Python **3.10+** (image Debian, bukan Alpine), disk kosong minimal **1 GB**, RAM disarankan **1 GB**.

1. Buat server dengan egg **Python**.
2. Unggah zip ke folder utama server (`/home/container`), lalu **Unarchive**. `main.py` harus berada langsung di folder itu.
3. Salin `telegram.env.example` menjadi `telegram.env`, isi `BOT_TOKEN` dan `OWNER_ID`.
4. Di tab **Startup**, isi file yang dijalankan (`PY_FILE` / App py file) dengan `main.py`.
5. Tekan **Start**. Pertama kali akan mengunduh alat build (sekitar 300 MB).
6. Kirim `/start` ke bot. Owner mendapat tombol **Buka Studio APK** dan **Panel Admin**.

Folder `data/` berisi daftar pengguna dan kunci tanda tangan (`data/key.jks`). **Cadangkan** dan jangan dihapus saat memperbarui. Folder `tools/` boleh dihapus; akan diunduh ulang.

Alamat publik dibuat otomatis lewat Cloudflare Tunnel. Jika punya domain HTTPS sendiri yang diteruskan (reverse proxy) ke port server, isi `PUBLIC_URL` saja.

## Pasang di panel Node.js

Butuh Linux x86_64 berbasis Debian, disk kosong minimal 1 GB.

1. Unggah zip ke `/home/container`, lalu **Unarchive** (`package.json` harus langsung di folder itu).
2. Pastikan `telegram.env` berisi `BOT_TOKEN` dan `OWNER_ID`.
3. Jalankan dengan `npm start` (jika panel meminta nama file, isi `start.js`).

Jika panel tidak punya Python, Python portabel diunduh otomatis.

## Instalasi di Termux

Pasang [Termux dari F-Droid](https://f-droid.org/packages/com.termux/), lalu:

```bash
pkg install -y git make
git clone https://github.com/USERNAME/web2apk-termux.git
cd web2apk-termux
make install
```

## Perintah

| Perintah | Fungsi |
| --- | --- |
| `make install` | Unduh semua paket (wajib setelah `git clone`) |
| `make run` | Jalankan bot Telegram dan panel admin di Termux |
| `make update` | Perbarui dari GitHub tanpa login (repo publik) |

Daftar paket ada di `paket.txt`.

Hentikan dengan `CTRL + C`.

## Menjalankan di Telegram

1. Buat bot melalui [@BotFather](https://t.me/BotFather) dan salin tokennya.
2. Siapkan ID Telegram Anda (angka).
3. Jalankan `make run`, lalu isi token dan ID saat diminta.
4. Kirim `/start` ke bot Anda.

Alamat publik dibuat otomatis melalui Cloudflare Tunnel dan berganti setiap bot dijalankan. Tombol di pesan sambutan lama diperbarui otomatis, dan sambungan yang mati dibuat ulang. Untuk alamat tetap, buat Named Tunnel di Cloudflare yang mengarah ke `http://127.0.0.1:8080`, lalu isi `PUBLIC_URL` dan `TUNNEL_TOKEN` di `telegram.env`.

## Konfigurasi

Semua pengaturan ada di `telegram.env` (contoh: `telegram.env.example`):

```
BOT_TOKEN=token_dari_botfather
OWNER_ID=id_telegram_anda
```

## Maintenance dan tutup layanan

Owner membuka **Panel Admin**, lalu di tab **Info** membuka **Status layanan**, memilih **Aktif**, **Maintenance**, atau **Ditutup** dan menekan **Terapkan status**. Selain Aktif, pengguna melihat banner sesuai status; Studio APK dan unduhan terkunci. Menu yang sudah terkirim berganti sendiri. Owner tetap bisa mengakses.

## Panel admin

Owner membukanya lewat tombol **Panel Admin** di pesan `/start`. Di Termux juga bisa lewat alamat lokal yang tampil setelah `make run`. Port-nya acak setiap dijalankan. Token bot dan ID pemilik bisa diganti dengan mengetuk ikon di kiri atas panel. Alamat lokal tanpa password dan hanya bisa diakses dari perangkat itu; tombol di Telegram hanya bisa dipakai owner.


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
