"""Menjalankan Web2Apk di dalam Telegram. Tampilan asli tidak diubah."""
import hashlib, hmac, html, ipaddress, json, os, re, secrets, shutil, signal, socket, subprocess, sys, threading, time
import http.client, io
import urllib.error
import urllib.parse, urllib.request
from http.cookies import SimpleCookie
from pathlib import Path
from contextlib import contextmanager
from collections import defaultdict

from . import akses, admin, botadmin, server

ENV = server.ROOT / "telegram.env"


def load_config():
    """telegram.env, dilengkapi variabel lingkungan dari panel. Spasi, komentar, dan tanda kutip diabaikan."""
    cfg = {}
    if ENV.is_file():
        for line in ENV.read_text(encoding="utf-8-sig").splitlines():
            key, sep, value = line.partition("=")
            if sep and not key.lstrip().startswith("#"):
                cfg[key.strip()] = value.strip().strip("\"'")
    for key in ("BOT_TOKEN", "OWNER_ID", "PUBLIC_URL", "TUNNEL_TOKEN", "PORT", "TZ"):
        if not cfg.get(key) and os.environ.get(key):
            cfg[key] = os.environ[key].strip()
    return cfg


CFG = load_config()
TOKEN, OWNER = CFG.get("BOT_TOKEN", ""), CFG.get("OWNER_ID", "")
KEY = secrets.token_urlsafe(24)  # kunci akses, baru setiap dijalankan
who = threading.local()     # pengguna yang sedang membuat APK
lock = threading.Lock()     # satu pembuatan APK dalam satu waktu
LAST = {}                   # APK terakhir tiap pengguna


def safe(error):
    """Pesan galat tanpa token bot."""
    text = str(error)
    return text.replace(TOKEN, "***") if TOKEN else text


MODES = tuple(admin.STATES)


def mode():
    """Status layanan pilihan owner, tersimpan walau bot dinyalakan ulang."""
    value = load("mode.json").get("mode")
    return value if value in MODES else "open"


def paused(uid):
    """"maintenance" atau "closed" jika layanan tidak melayani pengguna ini; selain itu kosong.

    Owner tetap bisa masuk. Pengguna yang diblokir tetap melihat keterangan blokir.
    """
    state = mode()
    return "" if state == "open" or str(uid) == OWNER or admin.is_blocked(str(uid)) else state


def permitted(uid):
    if uid == OWNER:
        return True
    if mode() != "open":
        return False
    return not admin.is_blocked(uid) and uid in admin.users() and not admin.expired(uid)


def ticket(uid):
    """Kunci pribadi tiap pengguna."""
    return uid + "." + hmac.new(KEY.encode(), uid.encode(), hashlib.sha256).hexdigest()


def ended(uid):
    """Terdaftar, tetapi masa aktifnya sudah habis."""
    return uid != OWNER and not admin.is_blocked(uid) and uid in admin.users() and admin.expired(uid)


def until_of(uid):
    return None if uid == OWNER else admin.expiry().get(uid)


def shown_state(uid):
    """Penanda isi sambutan; berubah berarti pesan perlu diperbarui."""
    if str(uid) == OWNER:
        return "owner"
    if admin.is_blocked(str(uid)):
        return "blocked"
    return paused(uid) or until_of(uid)


def valid(value):
    uid = value.split(".")[0]
    ok = secrets.compare_digest(value.encode(), ticket(uid).encode())
    return uid if ok and permitted(uid) else ""


def dl_ticket(uid, exp):
    """Kunci khusus unduhan, berlaku terbatas, tidak bisa membuka aplikasi."""
    sig = hmac.new(KEY.encode(), f"dl.{uid}.{exp}".encode(), hashlib.sha256).hexdigest()
    return f"{uid}.{exp}.{sig}"


def dl_valid(value):
    try:
        uid, exp, _ = value.split(".")
        ok = secrets.compare_digest(value.encode(), dl_ticket(uid, int(exp)).encode())
        return uid if ok and int(exp) > time.time() and permitted(uid) else ""
    except ValueError:
        return ""


# Tombol unduh dibuka di browser HP, sehingga APK langsung terunduh dan bisa dipasang.
INSTALL_JS = """<script src="https://telegram.org/js/telegram-web-app.js"></script>
<script>document.addEventListener("click",function(e){
var b=e.target.closest("a,button"),w=window.Telegram&&Telegram.WebApp;
if(!b||!w||!w.initData)return;
if(!/unduh dan pasang/i.test(b.textContent)&&!/\\/apk\\//.test(b.getAttribute("href")||""))return;
e.preventDefault();e.stopImmediatePropagation();
w.openLink(location.origin+"/dl?t=__T__")},true)</script>"""


# Halaman yang sudah terbuka (atau diminimalkan) ikut terkunci saat akses dicabut.
GUARD_JS = """<script>(function(){function cek(){
fetch("/akses",{cache:"no-store"}).then(function(r){if(r.status===403)location.reload()}).catch(function(){})}
setInterval(cek,3000);document.addEventListener("visibilitychange",cek);addEventListener("focus",cek)})()</script>"""


def public_host(url):
    """Cegah pengguna lain memeriksa alamat jaringan lokal Anda."""
    try:
        host = urllib.parse.urlsplit(url).hostname
        return all(ipaddress.ip_address(a[4][0]).is_global for a in socket.getaddrinfo(host, 443))
    except socket.gaierror:
        return True  # ditangani pemeriksa asli
    except ValueError:
        return False


class Handler(admin.Panel, server.Handler):
    """Server asli, ditambah kunci akses karena alamatnya terbuka di internet."""
    cookie = False
    public = True

    def is_owner(self, query):
        """Owner dikenali dari tautan bertanda (tombol di bot) atau cookie-nya."""
        k = urllib.parse.parse_qs(query).get("k", [""])[0]
        if valid(k) == OWNER:
            self.uid, self.cookie = OWNER, True
            return True
        return self.allowed() and self.uid == OWNER

    def admin_get(self, u):
        if u.path == "/admin/panel.css":
            return self.css()
        if not self.is_owner(u.query):
            return self.send(403, "text/html; charset=utf-8", denied_page())
        if u.path == "/admin":  # tautan relatif panel butuh garis miring di akhir
            self.send_response(303)
            self.send_header("Location", "/admin/" + (f"?{u.query}" if u.query else ""))
            self.send_header("Content-Length", "0")
            return self.end_headers()
        if u.path != "/admin/":
            return self.send(404, "text/plain", b"tidak ada")
        return self.panel_get(u.query)

    def same_origin(self):
        """Cookie dikirim lintas situs (SameSite=None), jadi asal formulir wajib diperiksa."""
        origin = urllib.parse.urlsplit(self.headers.get("Origin", "")).netloc
        return bool(origin) and origin in (self.headers.get("Host"), urllib.parse.urlsplit(LINK).netloc)

    def local(self):
        return True  # akses sudah diperiksa oleh allowed()

    def allowed(self):
        got = SimpleCookie(self.headers.get("Cookie", "")).get("w2a")
        self.uid = valid(got.value) if got else ""
        return bool(self.uid)

    def send(self, code, ctype, body, *args, **kwargs):
        if code == 200 and ctype.startswith("text/html") and isinstance(body, bytes):
            js = INSTALL_JS.replace("__T__", dl_ticket(self.uid, int(time.time()) + 43200)).encode()
            # unduhan otomatis bawaan tidak jalan di Telegram, diganti tombol unduh
            body = body.replace(b"location.href=j.apk;", b"", 1).replace(b"</body>", js + GUARD_JS.encode() + b"</body>", 1)
        return super().send(code, ctype, body, *args, **kwargs)

    def download(self, query):
        uid = dl_valid(urllib.parse.parse_qs(query).get("t", [""])[0])
        path = server.OUT / LAST[uid] if uid in LAST else None
        if not path or not path.is_file():
            return self.send(403, "text/plain; charset=utf-8",
                             "Tautan kedaluwarsa. Buat APK kembali dari bot.".encode())
        data = path.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", "application/vnd.android.package-archive")
        self.send_header("Content-Disposition", f'attachment; filename="{path.name.split(".", 1)[1]}"')
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def end_headers(self):
        if self.cookie:
            self.send_header("Set-Cookie", f"w2a={ticket(self.uid)}; Path=/; HttpOnly; Secure; SameSite=None; Partitioned")
        if self.path.startswith("/apk/"):
            self.send_header("Content-Disposition", "attachment")
        if not self.path.startswith("/admin/panel.css"):
            self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def do_GET(self):
        self.cookie = False
        u = urllib.parse.urlsplit(self.path)
        if u.path == "/dl":
            return self.download(u.query)
        if u.path == "/admin" or u.path.startswith("/admin/"):
            return self.admin_get(u)
        k = urllib.parse.parse_qs(u.query).get("k", [""])[0]
        if u.path == "/" and valid(k):
            self.uid, self.cookie, self.path = valid(k), True, "/"
        elif not self.allowed():
            got = SimpleCookie(self.headers.get("Cookie", "")).get("w2a")
            value = got.value if got else k
            uid = value.split(".")[0]
            mine = secrets.compare_digest(value.encode(), ticket(uid).encode())
            return self.send(403, "text/html; charset=utf-8", denied_page(mine and ended(uid), mine and admin.is_blocked(uid)))
        if u.path == "/akses":  # tanpa akses sudah dibalas 403 di atas
            return self.send(200, "text/plain", b"ok")
        if u.path.startswith("/apk/") and not u.path.startswith(f"/apk/u{self.uid}."):
            return self.send(403, "text/plain", b"forbidden")
        if u.path == "/check" and self.uid != OWNER:
            if not public_host(urllib.parse.parse_qs(u.query).get("url", [""])[0]):
                return self.send(200, "application/json", json.dumps(
                    {"state": "bad", "title": "URL tidak valid", "sub": "Alamat tidak diizinkan"}).encode())
        if u.path == "/":
            self.path = "/"  # tautan lama dengan kunci kedaluwarsa tetap membuka studio
        who.uid = self.uid
        super().do_GET()

    def do_POST(self):
        self.cookie = False
        if not self.allowed():
            return self.send(403, "text/plain", b"forbidden")
        if self.path.startswith("/admin/"):
            if self.uid != OWNER or not self.same_origin():
                return self.send(403, "text/plain", b"forbidden")
            return self.panel_post(self.path[len("/admin"):])
        who.uid = self.uid
        super().do_POST()


API_HOST = "api.telegram.org"
POOL = []  # koneksi (waktu terakhir dipakai, koneksi) yang siap dipakai ulang
IDLE = 50  # detik; lebih lama dari ini dianggap sudah diputus server


def prune():
    while True:
        try:
            if time.monotonic() - POOL[0][0] < IDLE:
                return
            POOL.pop(0)[1].close()
        except IndexError:
            return


def api(method, data=None, body=None, ctype="application/json", timeout=60, token=None):
    """Panggil Bot API memakai koneksi yang tetap tersambung, tanpa jabat tangan TLS berulang."""
    path = f"/bot{token or TOKEN}/{method}"
    body = body or json.dumps(data or {}).encode()
    headers = {"Content-Type": ctype}
    if urllib.request.getproxies().get("https"):  # lewat proxy: cara biasa
        req = urllib.request.Request(f"https://{API_HOST}{path}", data=body, headers=headers)
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.load(r)["result"]
    while True:
        conn, reused = None, False
        while POOL and not conn:
            try:
                used, old = POOL.pop()
            except IndexError:
                break
            if time.monotonic() - used < IDLE:
                conn, reused = old, True
            else:
                old.close()
        conn = conn or http.client.HTTPSConnection(API_HOST, timeout=timeout)
        try:
            conn.timeout = timeout
            if conn.sock:
                conn.sock.settimeout(timeout)
            conn.request("POST", path, body, headers)
            r = conn.getresponse()
            raw = r.read()
        except (http.client.RemoteDisconnected, BrokenPipeError, ConnectionResetError):
            conn.close()
            if reused:  # koneksi lama sudah diputus server: ulangi dengan yang lain
                continue
            raise
        except Exception:
            conn.close()
            raise
        POOL.append((time.monotonic(), conn))
        prune()  # setelah ramai, koneksi yang sudah lama menganggur ditutup
        if r.status != 200:
            raise urllib.error.HTTPError(f"https://{API_HOST}/{method}", r.status, r.reason, r.headers, io.BytesIO(raw))
        return json.loads(raw)["result"]


def keep_warm():
    """Jaga satu koneksi tetap hangat agar /start dibalas tanpa menyambung dulu."""
    while True:
        try:
            api("getMe", timeout=15)
        except Exception:
            pass  # gangguan jaringan sudah dilaporkan oleh poll()
        time.sleep(25)


def upload(method, field, path, mime, fields, chat, filename=None):
    """Kirim file ke chat."""
    mark = secrets.token_hex(16)
    body = b"".join(
        f'--{mark}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode()
        for k, v in {"chat_id": chat, **fields}.items())
    body += (f'--{mark}\r\nContent-Disposition: form-data; name="{field}"; filename="{filename or path.name}"\r\n'
             f'Content-Type: {mime}\r\n\r\n').encode()
    body += path.read_bytes() + f"\r\n--{mark}--\r\n".encode()
    return api(method, body=body, ctype=f"multipart/form-data; boundary={mark}", timeout=300)


BANNER = Path(__file__).resolve().parent / "assets" / "banner.jpg"

WELCOME = """<b>WEB2APK</b>
<i>Studio Pembuatan Aplikasi Android</i>

Selamat datang. Ubah website atau berkas HTML Anda menjadi aplikasi Android siap pasang, seluruhnya dari ponsel.

<b>FITUR UTAMA</b>
<blockquote>Sumber konten: tautan, kode HTML, berkas proyek, atau ZIP
Identitas penuh: nama, ikon, ID paket, dan versi
Pengaturan izin aplikasi yang terperinci
APK bertanda tangan digital</blockquote>

<b>LANGKAH PENGGUNAAN</b>
<blockquote><b>1.</b> Tekan <b>Buka Studio APK</b>
<b>2.</b> Pilih sumber konten
<b>3.</b> Lengkapi identitas dan izin aplikasi
<b>4.</b> Buat, unduh, lalu pasang APK</blockquote>

<i>Layanan khusus pengguna terdaftar.</i>"""

ADMIN = "iD1Lakbr"  # nama pengguna Telegram admin

DENIED = """<b>AKSES BELUM TERDAFTAR</b>

Layanan ini khusus untuk pengguna terdaftar. Tekan <b>Ajukan Akses</b> untuk mengirim permintaan kepada Admin.

<b>ID Telegram Anda</b>
<code>{}</code>

<b>Admin</b>
@""" + ADMIN

ASSETS = Path(__file__).resolve().parent / "assets"

EXPIRED = """<b>MASA AKTIF TELAH BERAKHIR</b>

Tekan <b>Ajukan Perpanjangan</b> untuk mengirim permintaan kepada Admin.

<b>ID Telegram Anda</b>
<code>{}</code>

<b>Admin</b>
@""" + ADMIN

BLOCKED = """<b>AKSES DINONAKTIFKAN</b>

Akses akun Anda ke layanan ini telah dinonaktifkan. Untuk informasi lebih lanjut, silakan hubungi Admin.

<b>ID Telegram Anda</b>
<code>{}</code>

<b>Admin</b>
@""" + ADMIN

SHOWN = {}  # batas waktu yang sedang tampil di tiap pesan sambutan


def welcome_text(chat):
    base = WELCOME
    if str(chat) == OWNER:
        return f"{base}\n\n<b>Status:</b> Owner"
    until = until_of(chat)
    line = "Permanen" if until is None else f"Sampai {admin.date(until)}"
    return f"{base}\n\n<b>Masa aktif:</b> {line}"


PAUSED = {
    "maintenance": """<b>SEDANG MAINTENANCE</b>
<i>Web2Apk sedang dalam pemeliharaan.</i>

Kami sedang melakukan peningkatan layanan. Menu akan aktif kembali secara otomatis setelah pemeliharaan selesai.

Terima kasih atas pengertian Anda.""",
    "closed": """<b>LAYANAN DITUTUP</b>
<i>Web2Apk sedang tidak menerima permintaan.</i>

Terima kasih atas kepercayaan Anda. Menu ini akan aktif kembali secara otomatis saat layanan dibuka.""",
}


def denied_text(chat):
    if paused(chat):
        return PAUSED[paused(chat)]
    if str(chat) != OWNER and admin.is_blocked(str(chat)):
        return BLOCKED.format(chat)
    return (EXPIRED if ended(chat) else DENIED).format(chat)


def denied_image(chat):
    """Gambar penolakan sesuai keadaan: maintenance, ditutup, diblokir, masa habis, atau tanpa akses."""
    if paused(chat):
        return ASSETS / f"{paused(chat)}.png"
    if str(chat) != OWNER and admin.is_blocked(str(chat)):
        return ASSETS / "blocked.png"
    return ASSETS / ("expired.png" if ended(chat) else "denied.png")


def denied_page(expired=False, blocked=False):
    page = _denied_page().replace(b"/*MANGA*/", _manga_css().encode())
    state = "" if blocked else mode()
    if state in ("maintenance", "closed"):
        title, note = {"maintenance": (b"Sedang<br>Maintenance", b"Layanan sedang dipelihara dan akan segera kembali."),
                       "closed": (b"Layanan<br>Ditutup", b"Layanan sedang tidak menerima permintaan.")}[state]
        page = (page.replace(b"Anda Tidak<br>Memiliki Akses", title)
                .replace(b"Layanan khusus pengguna terdaftar. Ajukan akses melalui tombol di chat bot.", note))
    elif blocked:
        page = (page.replace(b"Anda Tidak<br>Memiliki Akses", b"Anda Telah<br>Diblokir")
                .replace(b"Layanan khusus pengguna terdaftar. Ajukan akses melalui tombol di chat bot.",
                         b"Akses akun Anda telah dinonaktifkan. Hubungi Admin."))
    elif expired:
        page = (page.replace(b"Anda Tidak<br>Memiliki Akses", b"Masa Aktif<br>Telah Berakhir")
                .replace(b"Layanan khusus pengguna terdaftar. Ajukan akses melalui tombol di chat bot.",
                         b"Ajukan perpanjangan melalui tombol di chat bot."))
    return page


def _manga_css():
    ui = Path(__file__).resolve().parent / "ui"
    return (ui / "font.css").read_text(encoding="utf-8") + (ui / "denied.css").read_text(encoding="utf-8")


def _denied_page():
    """Halaman web untuk pengunjung tanpa akses: kartu memenuhi layar, ikon SVG."""
    return """<!DOCTYPE html><html lang="id"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><meta name="theme-color" content="#111111">
<title>Akses ditolak</title><link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Patrick+Hand&display=swap"><style>
*{margin:0;box-sizing:border-box}
body{background:#07090f;color:#f4f1ea;font-family:system-ui,sans-serif;text-align:center;min-height:100vh;min-height:100dvh;display:flex;padding:14px}
main{flex:1;max-width:520px;margin:0 auto;display:flex;flex-direction:column;align-items:center;padding:30px 24px 24px;
border:1px solid transparent;border-radius:28px;
background:radial-gradient(90% 55% at 50% 0,#1d1b22,transparent) padding-box,linear-gradient(#0f121b,#0b0d14) padding-box,
linear-gradient(160deg,#f1d996,#4a3c20 30%,#1d2130 60%,#8a6f37) border-box;box-shadow:0 20px 50px #000a}
header,footer{font-size:11px;letter-spacing:.55em;padding-left:.55em;color:#d8b56a}
section{margin:auto 0;padding:24px 0;display:flex;flex-direction:column;align-items:center}
.seal{width:148px;height:148px;border-radius:50%;display:grid;place-items:center;border:1px solid #d8b56a55;
box-shadow:0 0 0 12px #d8b56a0a,0 0 60px #d8b56a26;background:#131622}
.seal svg{width:66px;height:auto}
h1{font:600 clamp(26px,7.6vw,36px)/1.3 Georgia,"Noto Serif",serif;letter-spacing:.02em;margin-top:40px}
hr{width:120px;height:1px;border:0;background:linear-gradient(90deg,transparent,#d8b56a,transparent);margin:22px 0}
p{font-size:15px;line-height:1.7;color:#959bae;max-width:270px}
a{display:block;width:100%;padding:16px;border-radius:14px;text-decoration:none;font-weight:700;font-size:15px;color:#191307;
background:linear-gradient(110deg,#f6e3a8,#d8b56a 50%,#b98d3c)}
small{display:block;margin:12px 0 22px;font-size:13px;color:#959bae}small b{color:#f4f1ea;font-weight:600}
/*MANGA*/</style></head><body><main><header>WEB2APK</header><section>
<div class="seal"><svg viewBox="532 100 216 282" fill="none" stroke="#d8b56a" stroke-width="9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
<path d="M640 110 740 150v80c0 70-42 118-100 142-58-24-100-72-100-142v-80z"/>
<rect x="600" y="225" width="80" height="62" rx="10"/><path d="M615 225v-20a25 25 0 0 1 50 0v20M640 250v12"/></svg></div>
<h1>Anda Tidak<br>Memiliki Akses</h1><hr><p>Layanan khusus pengguna terdaftar. Ajukan akses melalui tombol di chat bot.</p>
</section><a id="admin" href="https://t.me/__ADMIN__" target="_blank" rel="noopener">Hubungi Admin</a>
<small>Admin: <b>@__ADMIN__</b></small></main>
<script src="https://telegram.org/js/telegram-web-app.js"></script>
<script>document.getElementById("admin").addEventListener("click",function(e){
var w=window.Telegram&&Telegram.WebApp;if(w&&w.initData){e.preventDefault();w.openTelegramLink(this.href)}})</script>
<script>(function(){var sibuk=false;function cek(){if(sibuk)return;sibuk=true;
fetch(location.href,{cache:"no-store"}).then(function(r){if(r.ok)return location.reload();return r.text().then(function(t){
var h=new DOMParser().parseFromString(t,"text/html").querySelector("h1");
if(r.status===403&&h&&h.textContent!==document.querySelector("h1").textContent)location.reload();else sibuk=false})})
.catch(function(){sibuk=false})}
setInterval(cek,3000);document.addEventListener("visibilitychange",cek);addEventListener("focus",cek)})()</script></body></html>""".replace("__ADMIN__", ADMIN).encode()


def markup(chat):
    button = {"text": "Buka Studio APK", "web_app": {"url": f"{LINK}/?k={ticket(chat)}"}}
    rows = [[button]]
    if str(chat) == OWNER:
        rows.append([{"text": "Panel Admin", "web_app": {"url": f"{LINK}/admin/?k={ticket(str(chat))}"}}])
    return {"inline_keyboard": rows}


PHOTO_ID = {}  # file_id gambar yang sudah ada di server Telegram


def background(func, *args):
    """Pekerjaan sampingan, agar balasan tidak menunggu."""
    def work():
        try:
            func(*args)
        except Exception as e:
            status("\u2717", f"Gagal merapikan chat: {safe(e)}", 196)
    threading.Thread(target=work, daemon=True).start()


def photo_cache(image):
    """(kunci, berkas simpanan) file_id sebuah gambar."""
    # ditandai dari isi, bukan tanggal berkas: memasang ulang zip tidak memaksa unggah ulang
    key = f"{TOKEN.split(':')[0]}:{image.name}:{hashlib.sha256(image.read_bytes()).hexdigest()[:16]}"
    cache = admin.FILE.with_name("photos.json")
    if key not in PHOTO_ID:
        try:
            PHOTO_ID.update(json.loads(cache.read_text(encoding="utf-8")))
        except (OSError, ValueError, TypeError):
            pass
    return key, cache


def send_photo(image, mime, caption, keyboard, chat, **extra):
    """Unggah gambar sekali saja; selanjutnya cukup dikirim memakai file_id."""
    fields = {"caption": caption, "parse_mode": "HTML", **extra}
    key, cache = photo_cache(image)
    if key in PHOTO_ID:
        try:
            return api("sendPhoto", {"chat_id": chat, "photo": PHOTO_ID[key], "reply_markup": keyboard, **fields})
        except urllib.error.HTTPError as e:
            if e.code != 400:
                raise
            PHOTO_ID.pop(key, None)  # file_id ditolak: unggah ulang
    sent = upload("sendPhoto", "photo", image, mime, {**fields, "reply_markup": json.dumps(keyboard)}, chat)
    try:
        PHOTO_ID[key] = sent["photo"][-1]["file_id"]
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_text(json.dumps(PHOTO_ID), encoding="utf-8")
    except (OSError, KeyError, IndexError, TypeError):
        pass  # tanpa simpanan, hanya kembali mengunggah
    return sent


def warm_photos():
    """Siapkan file_id semua gambar saat bot menyala, agar /start pertama tidak menunggu unggahan.

    Dikirim tanpa suara ke chat owner lalu langsung dihapus; hanya terjadi sekali per gambar.
    """
    for image, mime in ((BANNER, "image/jpeg"), *((ASSETS / f"{n}.png", "image/png")
                                                   for n in ("denied", "expired", "blocked", "maintenance", "closed"))):
        try:
            if image.is_file() and photo_cache(image)[0] not in PHOTO_ID:
                sent = send_photo(image, mime, "", {"inline_keyboard": []}, OWNER, disable_notification="true")
                delete(OWNER, sent["message_id"])
        except Exception as e:  # owner belum pernah membuka bot: diunggah saat dibutuhkan
            status("\u2717", f"Gambar belum disiapkan: {safe(e)}", 196)
            return


def welcome(chat):
    sent = _welcome(chat)
    try:  # umur menu dicatat: Telegram hanya bisa menghapus pesan di bawah 48 jam
        store("born.json", f"{TOKEN.split(':')[0]}:{chat}", [sent["message_id"], time.time()])
    except (OSError, KeyError, TypeError):
        pass
    return sent


def _welcome(chat):
    keyboard = markup(chat)
    if not BANNER.is_file():  # tanpa gambar, bot tetap membalas
        return api("sendMessage", {"chat_id": chat, "text": welcome_text(chat), "parse_mode": "HTML", "reply_markup": keyboard})
    return send_photo(BANNER, "image/jpeg", welcome_text(chat), keyboard, chat)


def apk_caption(path, info):
    """Keterangan rapi untuk APK yang dikirim ke chat."""
    size = path.stat().st_size
    size = f"{size / 1048576:.1f} MB" if size >= 1048576 else f"{max(1, round(size / 1024))} KB"
    text = lambda key, default: html.escape((str(info.get(key) or "").strip() or default)[:80])
    return ("<b>APLIKASI BERHASIL DIBUAT</b>\n"
            "<i>Berkas APK Anda siap dipasang.</i>\n"
            f"<i>Unduh segera: berkas ini terhapus otomatis dalam {APK_TTL // 60} menit.</i>\n\n"
            "<b>DETAIL APLIKASI</b>\n<blockquote>"
            f"Nama: <b>{text('name', '-')}</b>\n"
            f"ID paket: <code>{text('id', '-')}</code>\n"
            f"Versi: {text('version', '1.0.0')}\n"
            f"Ukuran: {size}\n"
            f"Dibuat: {time.strftime('%d-%m-%Y, %H:%M')}</blockquote>\n"
            "<b>CARA MEMASANG</b>\n<blockquote>"
            "<b>1.</b> Ketuk berkas APK\n"
            "<b>2.</b> Izinkan pemasangan dari sumber ini\n"
            "<b>3.</b> Tekan Instal</blockquote>")


APK_TTL = 5 * 60  # berkas APK di chat dihapus otomatis setelah 5 menit


def load(name):
    try:
        return json.loads(admin.FILE.with_name(name).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def store(name, key, value):
    """Simpan satu catatan. value=None menghapusnya."""
    with GREETING:
        data = load(name)
        data.pop(key, None)
        if value is not None:
            data[key] = value
        path = admin.FILE.with_name(name)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data), encoding="utf-8")


def expire_apks():
    """Hapus hanya berkas APK yang waktunya habis. Jadwal tersimpan, tetap berlaku setelah restart."""
    bot = TOKEN.split(":")[0]
    for key, due in load("expire.json").items():
        owner_bot, chat, message = key.split(":")
        if owner_bot != bot or time.time() < due:
            continue
        try:
            api("deleteMessage", {"chat_id": chat, "message_id": int(message)})
        except urllib.error.HTTPError as e:
            if e.code not in (400, 403):  # gangguan sementara: dicoba lagi
                continue
        except Exception:
            continue
        store("expire.json", key, None)


def apk_file(chat):
    return admin.FILE.with_name(f"apk-{TOKEN.split(':')[0]}-{chat}.json")


def apk_ids(chat):
    try:
        return json.loads(apk_file(chat).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []


SETTLE = 0.4  # jeda agar animasi sambutan baru selesai sebelum pesan lama dihapus


SWEEP = 3000  # nomor pesan yang dibersihkan saat /start dan Kembali ke Menu; nomor dipakai bersama semua chat


def sweep(chat, last, keep, old=None):
    """Hapus pesan sebelumnya, kecuali sambutan baru, /start, dan berkas APK."""
    ids = [i for i in range(last, max(0, last - SWEEP), -1) if i not in keep]  # terbaru dulu
    if old and old not in keep and old not in ids:
        ids.append(old)
    time.sleep(SETTLE)
    for i in range(0, len(ids), 100):  # batas Telegram per permintaan
        for attempt in (1, 2, 3):
            try:
                api("deleteMessages", {"chat_id": chat, "message_ids": ids[i:i + 100]})
                break
            except urllib.error.HTTPError as e:
                if e.code == 429 and attempt < 3:  # dibatasi Telegram: tunggu lalu ulangi
                    time.sleep(retry_after(e))
                    continue
                if e.code == 400:  # kelompok ini tidak bisa dihapus (mis. terlalu lama): lanjut
                    break
                status("\u2717", f"Gagal membersihkan chat: {safe(e)}", 196)
                return
            except Exception as e:
                status("\u2717", f"Gagal membersihkan chat: {safe(e)}", 196)
                return


def place_apk(path, chat, info):
    """Berkas menempati posisi menu sambutan, lalu menu tampil tepat di bawahnya. Tidak ada yang dihapus."""
    key = f"{TOKEN.split(':')[0]}:{chat}"
    mime = "application/vnd.android.package-archive"
    name = path.name.split(".", 1)[1]  # tanpa awalan ID pengguna
    fields = {"caption": apk_caption(path, info), "parse_mode": "HTML"}
    old = sent_messages().get(key) if permitted(chat) and waiting().get(key) is None else None
    born = load("born.json").get(key)
    if not born or born[0] != old or time.time() - born[1] > 47 * 3600:
        old = None  # menu terlalu lama: berkas di posisinya tidak akan bisa dihapus
    message = None
    if old:
        media = {"type": "document", "media": "attach://apk", **fields}
        try:
            upload("editMessageMedia", "apk", path, mime,
                   {"message_id": old, "media": json.dumps(media)}, chat, filename=name)
            message = old
            remember(key, None)  # pesan itu kini berkas, jangan diubah atau dihapus lagi
        except urllib.error.HTTPError as e:
            if e.code != 400:  # 400: menu lama sudah tidak ada, kirim sebagai pesan baru
                raise
    if message is None:
        message = upload("sendDocument", "document", path, mime, fields, chat, filename=name)["message_id"]
    store("expire.json", f"{key}:{message}", time.time() + APK_TTL)
    ids = apk_ids(chat) + [message]  # dicatat agar tidak ikut terhapus
    apk_file(chat).write_text(json.dumps(ids[-100:]), encoding="utf-8")
    if permitted(chat):
        try:
            remember(key, welcome(chat)["message_id"])
            SHOWN[key] = shown_state(chat)
            waiting(chat, None)
        except Exception as e:  # berkas sudah terkirim; menu bisa dibuka dengan /start
            status("\u2717", f"Gagal menampilkan menu: {safe(e)}", 196)


def remember(key, message):
    """Catat menu sambutan yang aktif. message=None menghapus catatan."""
    path = admin.FILE.with_name("chat.json")
    with GREETING:
        data = sent_messages()
        data.pop(key, None)
        if message:
            data[key] = message
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data), encoding="utf-8")


def send_apk(path, chat, info):
    """Kirim APK ke chat pembuatnya."""
    try:
        with CHATS[str(chat)]:
            place_apk(path, str(chat), info)
    except Exception as e:
        status("\u2717", f"Gagal mengirim APK: {safe(e)}", 196)
        try:
            api("sendMessage", {"chat_id": chat, "text": "APK berhasil dibuat, tetapi tidak dapat dikirim ke chat "
                                "(batas Telegram 50 MB atau jaringan terputus). Unduh lewat tombol di Studio APK."})
        except Exception:
            pass


_build = server.build


def build(q):
    uid = who.uid
    app = f"Aplikasi '{str(q.get('name', ''))[:40]}' sumber {q.get('url') or 'HTML/berkas'}"
    with lock:
        name = _build(q)
        own = f"u{uid}.{name}"  # nama berbeda per pengguna agar tidak tertimpa
        (server.OUT / name).replace(server.OUT / own)
        for old in server.OUT.glob(f"u{uid}.*.apk"):
            if old.name != own:
                old.unlink(missing_ok=True)
    LAST[uid] = own
    threading.Thread(target=send_apk, args=(server.OUT / own, uid, q), daemon=True).start()
    return own


def resolves(host):
    """True/False: nama sudah terdaftar di DNS atau belum. None: tidak bisa diperiksa."""
    # DNS-over-HTTPS lewat IP, agar jawaban "tidak ada" tidak tersimpan di cache HP
    req = urllib.request.Request(f"https://1.1.1.1/dns-query?name={host}&type=A",
                                 headers={"accept": "application/dns-json"})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            data = json.load(r)
        return data.get("Status") == 0 and bool(data.get("Answer"))
    except (OSError, ValueError):
        return None


RAINBOW = (196,)  # merah aksen
STAGE = ["Menyambungkan studio"]
STAGES = ("Menyambungkan studio", "Memeriksa alamat")


def gradient(text, shift=0):
    """Warnai teks bergradasi pelangi, huruf demi huruf."""
    return "".join(c if c == " " else admin.paint(c, RAINBOW[(i // 3 + shift) % len(RAINBOW)], True)
                   for i, c in enumerate(text))


def status(mark, text, color=255):
    """Satu baris keterangan proses, seragam dengan layar bot."""
    print(f"  {admin.paint(mark, color, True)}  {admin.paint(text, color, True)}", flush=True)


def boxed(rows):
    """Bingkai pelangi selebar 32; setiap baris berupa (panjang teks, teks berwarna)."""
    line = "\u2500" * 32
    left, right = admin.paint("\u2502", 196), admin.paint("\u2502", 196)
    return [f"  {gradient(chr(0x256d) + line + chr(0x256e))}",
            *[f"  {left}{text}{' ' * (32 - size)}{right}" for size, text in rows],
            f"  {gradient(chr(0x2570) + line + chr(0x256f))}"]


def opening():
    """Layar pembuka selama studio disiapkan."""
    if sys.stdout.isatty():
        print("\033[H\033[2J\033[3J", end="")
    line = "\u2550" * 32
    print(f"\n  {gradient(chr(0x2554) + line + chr(0x2557))}")
    for text, color in (("", 0), ("W E B 2 A P K", 255), ("\u2500\u2500  \u25c6  \u2500\u2500", 196),
                        ("S T U D I O   P R E M I U M", 245), ("", 0)):
        edge = admin.paint(chr(0x2551), 196)
        print(f"  {edge}{admin.paint(text.center(32), color, True) if text else ' ' * 32}{edge}")
    print(f"  {gradient(chr(0x255a) + line + chr(0x255d))}\n")


def tips():
    """Kotak panduan di bawah judul."""
    rows = [(len(t) + 4, f" {admin.paint(chr(0x25c6), c)} {admin.paint(t, 255)} ")
            for t, c in (("Biarkan server tetap menyala" if server.PANEL else "Jangan tutup aplikasi Termux", 196), ("Gunakan internet yang stabil", 196),
                         ("Estimasi waktu 1-2 menit", 196))]
    print("\n".join(boxed(rows)), flush=True)


def progress_lines(tick, seconds, shown=0, done=False):
    """Panel loading: daftar tahap, bilah kemajuan, persentase, dan waktu."""
    now = len(STAGES) if done else STAGES.index(STAGE[0])
    rows = []
    for i, name in enumerate(STAGES):
        mark, color = (("\u2713", 114) if i < now else
                       (chr((0x280B, 0x2819, 0x2839, 0x2838, 0x283C, 0x2834, 0x2826, 0x2827)[tick % 8]), 196)
                       if i == now else ("\u00b7", 242))
        note = "selesai" if i < now else "proses" if i == now else "menunggu"
        rows.append((31, f" {admin.paint(mark, color, True)} {admin.paint(f'{name:<20}', 255 if i == now else 250, i == now)}"
                     f"{admin.paint(f'{note:>8}', color)}"))
    # isi bilah per seperdelapan kotak agar geraknya mengalir
    full, part = divmod(int(shown * 2), 8)  # 25 kotak x 8 = 200 langkah
    cells = ["\u2588"] * full + ([chr(0x2590 - part)] if part else [])
    bar = "".join(admin.paint(c, RAINBOW[i * len(RAINBOW) // 25]) for i, c in enumerate(cells))
    bar += admin.paint("\u2591" * (25 - len(cells)), 238)
    rows += [(0, ""), (31, f" {bar} {admin.paint(f'{int(shown):>3}%', 230, True)}"),
             (31, f" {admin.paint('Waktu berjalan', 251)}{admin.paint(f'{seconds:>10} detik', 255)}")]
    return boxed(rows)


def estimate(stage, seconds):
    """Perkiraan persen: tahap 1 mendekati 60, tahap 2 mendekati 95; 100 hanya saat selesai."""
    low, high = ((0, 60), (60, 95))[stage]
    return int(low + (high - low) * seconds / (seconds + 12))


LOADING_SECONDS = 3  # layar loading wajib tampil selama ini


@contextmanager
def loading():
    """Panel loading yang digambar ulang di tempat yang sama."""
    if not sys.stdout.isatty():
        yield
        return
    done = threading.Event()
    start = time.time()

    def draw(lines):
        print("\r" + "\n".join(lines) + f"\033[{len(lines) - 1}A\r", end="", flush=True)

    shown = [0.0]

    def spin():
        tick = stage = 0
        since = start
        while not done.wait(0.05):
            if STAGES.index(STAGE[0]) != stage:
                stage, since = STAGES.index(STAGE[0]), time.time()
            # naik sedikit demi sedikit menuju perkiraan, tidak pernah melompat
            gap = estimate(stage, time.time() - since) - shown[0]
            shown[0] += min(max(gap, 0), 0.6)
            draw(progress_lines(tick // 2, int(time.time() - start), shown[0]))
            tick += 1

    print("\033[?25l", end="")  # kursor disembunyikan
    worker = threading.Thread(target=spin, daemon=True)
    worker.start()
    ok = False
    try:
        yield
        # tahan panel sampai genap 3 detik, termasuk meluncur ke 100% (0,02 dtk per %) dan jeda 0,8 dtk
        rest = LOADING_SECONDS - 0.8 - (100 - shown[0]) * 0.02 - (time.time() - start)
        time.sleep(max(rest, 0))
        ok = True
    finally:
        done.set()
        worker.join()
        if ok:  # tampilkan 100% sejenak sebelum layar utama
            seconds = int(time.time() - start)
            while shown[0] < 100:  # meluncur mulus ke 100%
                shown[0] = min(shown[0] + 1, 100)
                draw(progress_lines(0, seconds, shown[0]))
                time.sleep(0.02)
            draw(progress_lines(0, seconds, 100, True))
            time.sleep(max(0.8, LOADING_SECONDS - (time.time() - start)))
        print("\n" * 9 + "\033[?25h", end="", flush=True)


class TunnelError(RuntimeError):
    """Terowongan gagal; menyimpan catatan cloudflared untuk menentukan penyebab."""

    def __init__(self, log):
        super().__init__("Terowongan gagal dibuat. Periksa internet lalu coba lagi.")
        self.log = log


def diagnose(log):
    """Terjemahkan catatan cloudflared menjadi (penyebab, solusi). Teks maks. 34 huruf per baris."""
    text = log.lower()
    if "429" in text or "too many requests" in text:
        return (["Cloudflare membatasi permintaan", "karena terlalu sering mencoba."],
                ["Tunggu 10 sampai 15 menit.", "Atau ganti jaringan internet."])
    if "lookup " in text or "no such host" in text or ":53:" in text:
        return (["Alamat Cloudflare tidak dapat", "ditemukan (masalah DNS)."],
                ["Matikan VPN atau DNS pribadi.", "Ganti WiFi atau data seluler."])
    if any(k in text for k in ("timeout", "deadline exceeded", "unreachable", "connection re")):
        return (["Sambungan ke Cloudflare terputus", "atau terlalu lambat."],
                ["Periksa sinyal dan kuota.", "Ganti WiFi atau data seluler."])
    return (["Cloudflare tidak memberi alamat", "dalam batas waktu 60 detik."],
            ["Periksa internet, lalu coba lagi.", "Detail: data/tunnel.log" if server.PANEL else "Detail: ~/web2apk/tunnel.log"])


def tunnel(port):
    """Buat alamat HTTPS publik: domain tetap jika diatur, selain itu alamat sementara."""
    fixed, token = CFG.get("PUBLIC_URL", "").rstrip("/"), CFG.get("TUNNEL_TOKEN", "")
    if fixed and not token:  # domain sendiri sudah mengarah ke port server, cloudflared tidak dipakai
        STAGE[0] = STAGES[1]
        return None, fixed
    target = ["run"] if fixed and token else ["--url", f"http://127.0.0.1:{port}"]
    env = {**__import__("os").environ, **({"TUNNEL_TOKEN": token} if fixed and token else {})}
    p = subprocess.Popen(["cloudflared", "tunnel", "--no-autoupdate", *target], env=env,
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    found, ready, log = [], threading.Event(), []

    def watch():
        for line in p.stdout:
            log.append(line)
            del log[:-60]  # cukup baris terakhir
            if fixed and token:
                m = "Registered tunnel connection" in line and [fixed]
            else:
                m = re.search(r"https://(?!api\.)[a-z0-9-]+\.trycloudflare\.com", line)
            if m and not found:
                found.append(m[0])
                ready.set()
        ready.set()

    threading.Thread(target=watch, daemon=True).start()
    if not ready.wait(60) or not found:
        p.terminate()
        text = "".join(log)
        try:
            admin.FILE.parent.mkdir(parents=True, exist_ok=True)
            admin.FILE.with_name("tunnel.log").write_text(text, encoding="utf-8")
        except OSError:
            pass
        raise TunnelError(text)
    # alamat baru dibagikan setelah benar-benar terdaftar (paling lama sekitar 1 menit)
    host = urllib.parse.urlsplit(found[0]).hostname
    STAGE[0] = STAGES[1]
    for _ in range(30):
        if resolves(host) is not False:
            break
        time.sleep(2)
    return p, found[0]


def refresh_buttons():
    """Perbarui tombol di pesan sambutan lama ke alamat yang aktif, tanpa mengirim pesan baru."""
    try:
        data = json.loads(admin.FILE.with_name("chat.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return
    bot = TOKEN.split(":")[0]
    for key, message in data.items():
        owner, _, chat = key.partition(":")
        if owner != bot or not permitted(chat):
            continue
        with CHATS[chat]:
            if sent_messages().get(key) != message:  # sudah diganti oleh /start
                continue
            try:
                api("editMessageReplyMarkup", {"chat_id": chat, "message_id": message, "reply_markup": markup(chat)})
            except Exception:
                pass  # pesan sudah dihapus pengguna


def guard():
    """Pantau terowongan; jika mati, buat ulang dan perbarui tombol."""
    global LINK, PROC
    misses = 0
    while True:
        time.sleep(30)
        if PROC is None:
            return  # domain sendiri, tidak ada terowongan yang dipantau
        state = resolves(urllib.parse.urlsplit(LINK).hostname)
        misses = misses + 1 if state is False else 0
        if PROC.poll() is None and misses < 3:
            continue
        status("\u25b2", "Terputus, menyambungkan ulang", 215)
        PROC.terminate()
        try:
            PROC, LINK = tunnel(server.PORT)
        except RuntimeError as e:
            status("\u25a0", str(e), 210)
            continue
        misses = 0
        refresh_buttons()
        status("\u2713", "Studio tersambung kembali", 87)


def menu(chat):
    """Hapus tombol menu di samping kolom pesan. Studio hanya dibuka lewat tombol di pesan sambutan."""
    api("setChatMenuButton", {"chat_id": chat, "menu_button": {"type": "default"}})


def delete(chat, message):
    try:
        api("deleteMessage", {"chat_id": chat, "message_id": message})
    except Exception:
        pass  # sudah terhapus, atau lebih dari 48 jam (batas Telegram)


CLEAN = set()  # chat yang menekan Kembali ke Menu: percakapan dibersihkan saat menu tampil


def keep_one(chat, sent, command=None):
    """Sisakan /start terbaru dan satu balasan; yang lama dihapus."""
    path = admin.FILE.with_name("chat.json")  # disimpan agar tetap berlaku setelah bot dinyalakan ulang
    key = f"{TOKEN.split(':')[0]}:{chat}"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    old = data.get(key)
    if command:  # sekaligus, termasuk pesan lama yang belum tercatat: chat hanya bergeser sekali
        last = max(command, sent["message_id"])  # termasuk pesan yang masuk saat sambutan disiapkan
        background(sweep, chat, last, {sent["message_id"], command, *apk_ids(chat)}, old)
    elif chat in CLEAN:  # Kembali ke Menu: hanya menu baru yang tersisa
        CLEAN.discard(chat)
        background(sweep, chat, sent["message_id"], {sent["message_id"]}, old)
    elif old:
        background(delete, chat, old)
    data[key] = sent["message_id"]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")


GREETING = threading.RLock()  # menjaga berkas catatan pesan
CHATS = defaultdict(threading.RLock)  # satu kunci per chat: /start dan pembukaan otomatis tidak tumpang tindih


def waiting(chat=None, message=None):
    """Pesan "tidak memiliki akses" yang menunggu dibuka. message=None menghapus catatan."""
    path = admin.FILE.with_name("waiting.json")
    with GREETING:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = {}
        if chat:
            key = f"{TOKEN.split(':')[0]}:{chat}"
            data.pop(key, None)
            if message:
                data[key] = message
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(data), encoding="utf-8")
        return data


def sent_messages():
    """Balasan terakhir bot di tiap chat (dicatat oleh keep_one)."""
    try:
        return json.loads(admin.FILE.with_name("chat.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def denied_keyboard(chat):
    chat = str(chat)
    rows = []
    if not paused(chat) and not admin.is_blocked(chat):
        label = {"pending": "⏳ Menunggu Persetujuan", "rejected": "Pengajuan Belum Disetujui"}.get(
            akses.state(chat), "Ajukan Perpanjangan" if ended(chat) else "Ajukan Akses")
        rows.append([{"text": label, "callback_data": "req"}])
    rows.append([{"text": "Hubungi Admin", "url": f"https://t.me/{ADMIN}"}])
    return {"inline_keyboard": rows}


def refresh_request(chat):
    """Perbarui tombol pada pesan penolakan milik pengguna."""
    message = waiting().get(f"{TOKEN.split(':')[0]}:{chat}")
    if not message:
        return
    try:
        api("editMessageReplyMarkup", {"chat_id": chat, "message_id": message,
                                       "reply_markup": denied_keyboard(chat)})
    except Exception as e:  # pesan sudah dihapus atau sama: tidak mengganggu panel
        status("\u2717", f"Tombol pengajuan: {safe(e)}", 196)


ANSWERS = {
    "sent": "Permintaan Anda telah dikirim kepada Admin. Menu akan aktif otomatis setelah disetujui.",
    "pending": "Permintaan Anda masih menunggu persetujuan Admin.",
    "rejected": "Pengajuan belum dapat disetujui. Silakan coba lagi setelah 24 jam atau hubungi Admin.",
    "full": "Antrean pengajuan sedang penuh. Silakan hubungi Admin.",
    "denied": "Pengajuan tidak tersedia untuk akun ini.",
}


def notify_admin(uid, name, username=""):
    """Beri tahu Owner ada pengajuan baru. Keputusan tetap dibuat di panel admin."""
    esc = lambda v: v.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    lines = [f"Nama  ·  <b>{esc(admin.clean_name(name) or 'Tanpa nama')}</b>"]
    if username:
        lines.append(f"Username  ·  @{esc(username)}")
    lines += [f"ID  ·  <code>{uid}</code>",
              f"Jenis  ·  <b>{'Perpanjangan akses' if uid in admin.users() else 'Akses baru'}</b>",
              f"Waktu  ·  {admin.date(time.time())}"]
    message = {"chat_id": OWNER, "parse_mode": "HTML",
               "text": "🔔 <b>PENGAJUAN AKSES BARU</b>\n\n<blockquote>" + "\n".join(lines) +
                       "</blockquote>\nSilakan tinjau pengajuan ini melalui Panel Admin."}
    if globals().get("LINK"):  # tautan baru ada setelah terowongan tersambung
        message["reply_markup"] = {"inline_keyboard": [[{
            "text": "Tinjau Pengajuan", "web_app": {"url": f"{LINK}/admin/?tab=req&k={ticket(OWNER)}"}}]]}
    try:
        api("sendMessage", message)
    except Exception as e:  # pengajuan tetap tersimpan dan tampil di panel
        status("\u2717", f"Notifikasi admin: {safe(e)}", 196)


def request_access(query):
    user = query["from"]
    chat = str(user["id"])
    if query.get("message", {}).get("chat", {}).get("type") != "private":
        return api("answerCallbackQuery", {"callback_query_id": query["id"]})
    name = " ".join(filter(None, (user.get("first_name"), user.get("last_name"))))
    result = "denied" if paused(chat) else akses.submit(chat, name, user.get("username", ""))
    api("answerCallbackQuery", {"callback_query_id": query["id"], "text": ANSWERS[result], "show_alert": True})
    if result == "sent":
        notify_admin(chat, name, user.get("username", ""))
        refresh_request(chat)


def swap(chat, message, allowed):
    """Ubah pesan yang sudah ada menjadi sambutan atau penolakan."""
    if allowed:
        image, mime, caption, keyboard = BANNER, "image/jpeg", welcome_text(chat), markup(chat)
    else:
        image, mime, caption = denied_image(chat), "image/png", denied_text(chat)
        keyboard = denied_keyboard(chat)
    media = {"type": "photo", "media": "attach://image", "caption": caption, "parse_mode": "HTML"}
    key = photo_cache(image)[0]
    if key in PHOTO_ID:  # tanpa unggah ulang, agar banyak pesan bisa diganti dengan cepat
        return api("editMessageMedia", {"chat_id": chat, "message_id": message,
                                        "media": {**media, "media": PHOTO_ID[key]}, "reply_markup": keyboard})
    upload("editMessageMedia", "image", image, mime,
           {"message_id": message, "media": json.dumps(media), "reply_markup": json.dumps(keyboard)}, chat)


def sync_access():
    """Samakan pesan di chat dengan status akses terbaru, tanpa /start."""
    bot = TOKEN.split(":")[0]
    for key, message in list(sent_messages().items()):
        owner_bot, chat = key.split(":")
        if owner_bot != bot:
            continue
        with CHATS[chat]:
            if sent_messages().get(key) != message:  # sudah diganti oleh /start
                continue
            allowed = bool(permitted(chat))
            locked = waiting().get(key) == message  # pesan sedang menampilkan penolakan
            until = shown_state(chat)
            renewed = allowed and not locked and SHOWN.setdefault(key, until) != until
            # pesan penolakan ikut berubah saat ID diblokir atau blokirnya dibuka
            relabel = locked and not allowed and SHOWN.setdefault(key, until) != until
            if allowed != locked and not renewed and not relabel:  # tampilan sudah sesuai
                continue
            try:
                swap(chat, message, allowed)
                SHOWN[key] = until
                waiting(chat, None if allowed else message)
            except urllib.error.HTTPError as e:
                if e.code == 400:
                    same = b"not modified" in e.read()
                    if allowed and not same:  # pesan lama sudah dihapus: kirim sambutan baru
                        greet(chat)
                    else:  # sudah sesuai, atau pesan sudah dihapus: cukup dicatat
                        SHOWN[key] = until
                        waiting(chat, None if allowed else message)
                elif e.code == 403:  # bot diblokir pengguna
                    waiting(chat, None if allowed else message)
                else:
                    status("\u2717", f"Koneksi Telegram: {safe(e)}", 196)
            except Exception as e:  # jaringan putus, dicoba lagi
                status("\u2717", f"Koneksi Telegram: {safe(e)}", 196)


def watch_access():
    while True:
        time.sleep(2)
        try:
            expire_apks()
        except Exception as e:
            status("\u2717", f"Gagal menghapus berkas: {safe(e)}", 196)
        try:
            sync_access()
        except Exception as e:
            status("\u2717", f"Gagal memperbarui akses: {safe(e)}", 196)


def profile():
    """Teks "Apa yang dapat bot ini lakukan?" sebelum menekan Start."""
    about = "Ubah website atau berkas HTML menjadi aplikasi Android siap pasang."
    api("setMyDescription", {"description": f"Web2Apk\n{about}\n\nTekan Start untuk memulai."})
    api("setMyShortDescription", {"short_description": f"Web2Apk. {about}"})


def greet(chat, command=None):
    with CHATS[str(chat)]:
        _greet(chat, command)


UNFOLD = 0.12  # jeda antarbagian saat sambutan muncul


def unfold(chat):
    """Sambutan /start muncul bertahap per paragraf (draft beranimasi), lalu dikirim utuh."""
    parts = welcome_text(chat).split("\n\n")
    number = secrets.randbelow(2**31 - 1) + 1
    try:
        for end in range(1, len(parts) + 1):
            api("sendMessageDraft", {"chat_id": int(chat), "draft_id": number, "parse_mode": "HTML",
                                     "text": "\n\n".join(parts[:end])}, timeout=5)
            time.sleep(UNFOLD)
    except Exception:
        pass  # animasi hanya pemanis; sambutan tetap dikirim


def _greet(chat, command):
    # kirim yang baru dulu, baru hapus yang lama
    if permitted(chat):
        if command:  # hanya saat /start, bukan saat kembali dari menu lain
            unfold(chat)
        sent = welcome(chat)
        background(menu, chat)
    else:
        text = denied_text(chat)
        contact = denied_keyboard(chat)
        image = denied_image(chat)
        if image.is_file():
            sent = send_photo(image, "image/png", text, contact, chat)
        else:  # tanpa gambar, bot tetap membalas
            sent = api("sendMessage", {"chat_id": chat, "text": text, "parse_mode": "HTML", "reply_markup": contact})
    with GREETING:
        keep_one(chat, sent, command)
        SHOWN[f"{TOKEN.split(':')[0]}:{chat}"] = shown_state(chat)
        waiting(chat, None if permitted(chat) else sent["message_id"])


class Service:
    """Status layanan yang diatur dari panel admin."""

    def get(self):
        return mode()

    def set(self, state):
        if state in MODES:
            store("mode.json", "mode", state)  # pesan pengguna diganti oleh sync_access


class Settings:
    """Token dan ID pemilik yang bisa diubah dari panel admin."""

    def owner(self):
        return OWNER

    def masked(self):
        return f"••••••{TOKEN[-4:]}"

    def apply(self, token, owner):
        global TOKEN, OWNER
        token = TOKEN if token in ("", self.masked()) else token
        if not re.fullmatch(r"[0-9]{5,15}", owner):
            return "ID Telegram hanya boleh berupa angka"
        if not re.fullmatch(r"[0-9]{5,15}:[A-Za-z0-9_-]{30,}", token):
            return "Format token tidak valid"
        try:
            api("getMe", token=token, timeout=15)
        except Exception:
            return "Token tidak dapat diverifikasi"
        lines = ENV.read_text().splitlines() if ENV.is_file() else []
        lines = [l for l in lines if not l.startswith(("BOT_TOKEN=", "OWNER_ID="))]
        tmp = ENV.with_name("telegram.env.tmp")
        tmp.touch(mode=0o600)
        tmp.write_text("\n".join([f"BOT_TOKEN={token}", f"OWNER_ID={owner}", *lines]) + "\n")
        tmp.replace(ENV)
        changed = "Owner diperbarui" if owner != OWNER else "Token diperbarui" if token != TOKEN else ""
        TOKEN, OWNER = token, owner
        if changed:
            admin.screen(OWNER, changed)
        return ""


def tidy():
    """Perapian setelah bot menyala; tidak boleh menahan balasan."""
    warm_photos()
    try:
        profile()
    except Exception as e:
        status("\u2717", f"Gagal memperbarui profil bot: {safe(e)}", 196)
    refresh_buttons()  # tombol di sambutan lama diarahkan ke alamat baru, paling penting
    for chat in {OWNER, *admin.users()}:  # bersihkan tombol lama tanpa mengirim pesan
        try:
            menu(chat)
        except Exception:
            pass  # pengguna belum pernah membuka bot


def prepare():
    """Disiapkan saat bot dinyalakan atau token diganti."""
    problem = ""
    try:
        # pesan yang masuk saat bot mati dibuang, agar tidak ada balasan mendadak
        api("deleteWebhook", {"drop_pending_updates": True})
    except Exception as e:
        problem = str(e).replace(TOKEN, "***")
    background(tidy)  # perapian berjalan sambil bot sudah melayani /start
    admin.screen(OWNER)
    if problem:
        status("\u2717", f"Telegram belum siap (periksa token): {problem}", 196)


TRASH = set()  # pesan sesi panel admin, dihapus saat panel ditutup


def clean(chat, *extra):
    ids = sorted(TRASH.union(i for i in extra if i))
    TRASH.clear()
    for i in range(0, len(ids), 100):  # batas Telegram per permintaan
        api("deleteMessages", {"chat_id": chat, "message_ids": ids[i:i + 100]})


def show(chat, view, message=None):
    text, rows = view
    data = {"chat_id": chat, "text": text, "parse_mode": "HTML", "reply_markup": {"inline_keyboard": rows}}
    if message:
        try:
            return api("editMessageText", {**data, "message_id": message})
        except Exception as e:
            if getattr(e, "code", None) != 400:  # pesan sama atau sudah tidak bisa diubah
                raise
            return
    sent = api("sendMessage", data)
    if isinstance(sent, dict) and sent.get("message_id"):
        TRASH.add(sent["message_id"])


STARTING = {}  # chat yang sedang dilayani -> /start terbaru yang menyusul (atau None)
STARTING_LOCK = threading.Lock()


def retry_after(error):
    """Lama menunggu (detik) saat Telegram membatasi pengiriman (kode 429)."""
    try:
        return min(int(json.loads(error.read())["parameters"]["retry_after"]), 60)
    except (ValueError, KeyError, TypeError, OSError):
        return 1


def start(chat, command, sent_at=None):
    try:
        began = time.time()
        for attempt in range(5):
            try:
                greet(chat, command)
                break
            except urllib.error.HTTPError as e:
                if e.code != 429 or attempt == 4:
                    raise
                time.sleep(retry_after(e))  # antrean Telegram: diulang agar balasan tidak hilang
        if command:  # catatan waktu di konsol, untuk melacak jika balasan terasa lambat
            wait = f"tiba {max(0, began - sent_at):.0f} dtk, " if sent_at else ""
            status("\u25c6", f"/start: {wait}dibalas {time.time() - began:.1f} dtk", 245)
    except Exception as e:
        status("\u2717", f"Gagal membalas: {safe(e)}", 196)


def serve_starts(chat, command, sent_at):
    while True:
        start(chat, command, sent_at)
        with STARTING_LOCK:
            later = STARTING[chat]
            if later is None:
                del STARTING[chat]
                return
            STARTING[chat] = None
        command, sent_at = later


def launch(chat, command=None, sent_at=None):
    """Tiap pengguna punya jalurnya sendiri, tanpa batas jumlah dan tanpa antre ke pengguna lain.

    /start berulang dari chat yang sama digabung, agar tidak menumpuk.
    """
    with STARTING_LOCK:
        if chat in STARTING:
            STARTING[chat] = (command, sent_at)
            return
        STARTING[chat] = None
    threading.Thread(target=serve_starts, args=(chat, command, sent_at), daemon=True).start()


def handle(u):
    query = u.get("callback_query")
    if query:
        if query.get("data") == "req":
            return request_access(query)
        m, data = query.get("message", {}), query.get("data", "")
        chat = str(query["from"]["id"])
        api("answerCallbackQuery", {"callback_query_id": query["id"]})
        if data.startswith("ai:"):  # tombol lama di chat: tampilkan menu terbaru
            if m.get("chat", {}).get("type") == "private":
                launch(chat, None)
            return
        if chat != OWNER or m.get("chat", {}).get("type") != "private" or not data.startswith("a:"):
            return
        if data == "a:close":
            botadmin.PENDING.clear()
            return clean(chat, m.get("message_id"))
        # tombol di pesan sambutan bergambar membuka panel sebagai pesan baru
        return show(chat, botadmin.press(data), m.get("message_id") if "text" in m else None)
    m = u.get("message", {})
    text = (m.get("text") or "").strip()
    if m.get("chat", {}).get("type") != "private" or not text:
        return
    chat, word = str(m["from"]["id"]), text.split()[0].split("@")[0]
    if word == "/start":
        botadmin.PENDING.clear() if chat == OWNER else None
        launch(chat, m.get("message_id"), m.get("date"))  # pengguna lain tidak ikut antre
    elif chat == OWNER:
        view = botadmin.home() if word == "/admin" else botadmin.typed(text)
        if view:
            TRASH.add(m.get("message_id"))  # /admin dan ketikan owner ikut dibersihkan
            show(chat, view)


def poll():
    active, offset = None, 0
    threading.Thread(target=watch_access, daemon=True).start()
    threading.Thread(target=keep_warm, daemon=True).start()
    while True:
        if active != TOKEN:
            active, offset = TOKEN, 0
            prepare()
        try:
            updates = api("getUpdates", {"offset": offset, "timeout": 50}, timeout=70)
        except Exception as e:
            code = getattr(e, "code", None)
            hint = {401: "Token bot ditolak Telegram. Periksa BOT_TOKEN.",
                    409: "Bot ini sedang berjalan di tempat lain (mis. Termux). Matikan salah satu."}.get(code)
            status("\u2717", hint or f"Koneksi Telegram: {safe(e)}", 196)
            time.sleep(30 if hint else 5)
            continue
        if active != TOKEN:  # token diganti saat menunggu, abaikan pesan bot lama
            continue
        for u in updates:
            offset = u["update_id"] + 1
            try:
                handle(u)
            except Exception as e:
                status("\u2717", f"Gagal membalas: {safe(e)}", 196)


def terminate(*_):
    raise KeyboardInterrupt  # tombol Stop di panel mengirim SIGTERM


def port():
    """Port server studio. Domain sendiri memakai port jatah panel (SERVER_PORT)."""
    direct = CFG.get("PUBLIC_URL") and not CFG.get("TUNNEL_TOKEN")
    value = CFG.get("PORT") or (os.environ.get("SERVER_PORT") if direct else "")
    if value:
        return int(value)
    return 8080 if CFG.get("TUNNEL_TOKEN") or direct else 0


def connect(port_number):
    """Buat terowongan. Di panel dicoba terus agar server tidak mati sendiri."""
    while True:
        STAGE[0] = STAGES[0]
        try:
            with admin.keys(), loading():
                return tunnel(port_number)
        except (TunnelError, OSError) as e:
            log = e.log if isinstance(e, TunnelError) else str(e)
            cause, fix = diagnose(log)
            admin.failed("Studio belum tersambung", cause, fix)
            if not server.PANEL:
                return None
            wait = 600 if "429" in log else 60
            status("\u25b2", f"Mencoba lagi dalam {wait} detik", 215)
            time.sleep(wait)


def main():
    global LINK, PROC
    if not (TOKEN and OWNER):
        return admin.failed("Pengaturan belum lengkap", ["Token bot atau ID pemilik kosong."],
                            ["Isi BOT_TOKEN dan OWNER_ID", "di file telegram.env"])
    if CFG.get("TZ") and hasattr(time, "tzset"):
        os.environ["TZ"] = CFG["TZ"]
        time.tzset()
    direct = bool(CFG.get("PUBLIC_URL") and not CFG.get("TUNNEL_TOKEN"))
    need = ["aapt2", "javac", "d8", "apksigner", "keytool"] + ([] if direct else ["cloudflared"])
    missing = [c for c in need if not shutil.which(c)]
    if missing or not server.JAR.is_file():
        return admin.failed("Paket belum lengkap", ["Belum ada: " + (", ".join(missing) or server.JAR.name)],
                            ["Jalankan lewat main.py"] if server.PANEL else ["Ketik: make install"])
    server.OUT.mkdir(parents=True, exist_ok=True)
    if not server.KEY.is_file():
        server.run("keytool", "-genkeypair", "-keystore", server.KEY, "-storepass", "android",
                   "-keypass", "android", "-alias", "key", "-keyalg", "RSA", "-keysize", "2048",
                   "-validity", "10000", "-dname", "CN=web2apk")
    server.build = build
    httpd = server.ThreadingHTTPServer(("0.0.0.0" if direct else "127.0.0.1", port()), Handler)
    server.PORT = httpd.server_address[1]
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    signal.signal(signal.SIGTERM, terminate)
    STAGE[0] = STAGES[0]
    opening()
    tips()
    try:
        connected = connect(server.PORT)
    except KeyboardInterrupt:
        print("\033[?25h" if sys.stdout.isatty() else "", end="")
        admin.stopped(0)
        return
    if not connected:
        return  # keluar tanpa galat, agar make tidak menambah baris Error
    PROC, LINK = connected
    admin.SETTINGS = Settings()
    admin.SERVICE = Service()
    akses.NOTIFY = refresh_request
    admin.start()
    threading.Thread(target=guard, daemon=True).start()
    began = time.monotonic()
    try:
        with admin.keys():
            poll()
    except KeyboardInterrupt:
        admin.stopped(time.monotonic() - began)
    finally:
        if PROC:
            PROC.terminate()


def run():
    """Di luar Termux (tanpa perintah pkg), jalankan lewat main.py agar alat build disiapkan sendiri."""
    entry = server.ROOT / "main.py"
    if not server.PANEL and not shutil.which("pkg") and entry.is_file():
        os.execv(sys.executable, [sys.executable, str(entry)])
    main()


if __name__ == "__main__":
    run()
