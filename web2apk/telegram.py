"""Menjalankan Web2Apk di dalam Telegram. Tampilan asli tidak diubah."""
import hashlib, hmac, html, ipaddress, json, re, secrets, shutil, socket, subprocess, sys, threading, time
import urllib.error
import urllib.parse, urllib.request
from http.cookies import SimpleCookie
from pathlib import Path
from contextlib import contextmanager

from . import admin, server

ENV = server.ROOT / "telegram.env"
CFG = dict(l.strip().split("=", 1) for l in ENV.read_text().splitlines() if "=" in l) if ENV.is_file() else {}
TOKEN, OWNER = CFG.get("BOT_TOKEN", ""), CFG.get("OWNER_ID", "")
KEY = secrets.token_urlsafe(24)  # kunci akses, baru setiap dijalankan
who = threading.local()     # pengguna yang sedang membuat APK
lock = threading.Lock()     # satu pembuatan APK dalam satu waktu
LAST = {}                   # APK terakhir tiap pengguna


def permitted(uid):
    if uid == OWNER:
        return True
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
    return "blocked" if admin.is_blocked(str(uid)) else until_of(uid)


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


class Handler(server.Handler):
    """Server asli, ditambah kunci akses karena alamatnya terbuka di internet."""
    cookie = False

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
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def panel(self, u):
        """Panel admin lewat Telegram: hanya untuk owner yang sedang berlaku."""
        jar = SimpleCookie(self.headers.get("Cookie", "")).get("w2adm")
        key = urllib.parse.parse_qs(u.query).get("k", [""])[0]
        entry = self.command == "GET" and u.path == "/panel" and admin_valid(key)
        if not entry and not (jar and admin_valid(jar.value)):
            return self.send(403, "text/html; charset=utf-8", denied_page())
        # permintaan ubah data wajib berasal dari halaman panel itu sendiri
        if self.command == "POST" and self.headers.get("Origin") != "https://" + self.headers.get("Host", ""):
            return self.send(403, "text/plain", b"forbidden")
        view = PanelView.__new__(PanelView)
        view.__dict__.update(self.__dict__)
        view.fresh = bool(entry)
        view.path = (u.path[len("/panel"):] or "/") + ("?" + u.query if u.query else "")
        return view.do_POST() if self.command == "POST" else view.do_GET()

    def do_GET(self):
        self.cookie = False
        u = urllib.parse.urlsplit(self.path)
        if u.path == "/panel":
            return self.panel(u)
        if u.path == "/dl":
            return self.download(u.query)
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
        super().do_GET()

    def do_POST(self):
        self.cookie = False
        u = urllib.parse.urlsplit(self.path)
        if u.path.startswith("/panel/"):
            return self.panel(u)
        if not self.allowed():
            return self.send(403, "text/plain", b"forbidden")
        who.uid = self.uid
        super().do_POST()


def admin_ticket():
    """Kunci panel admin, terikat pada owner, token, dan sesi yang sedang berjalan."""
    return hmac.new(KEY.encode(), f"admin.{TOKEN}.{OWNER}".encode(), hashlib.sha256).hexdigest()


def admin_valid(value):
    return bool(OWNER) and secrets.compare_digest(value.encode(), admin_ticket().encode())


class PanelView(admin.Admin):
    """Panel admin asli, dengan alamat di bawah /panel. Akses sudah diperiksa sebelumnya."""
    fresh = False

    def host_ok(self):
        return True

    def do_POST(self):
        del self.headers["Origin"]  # sudah diperiksa sebagai https oleh Handler.panel
        super().do_POST()

    def reply(self, body=b"", code=200, to=None):
        if to:
            to = "/panel" + to[1:]
        body = (body.replace(b'href="/?', b'href="/panel?')
                .replace(b'action="/', b'action="/panel/'))
        super().reply(body, code, to)

    def end_headers(self):
        if self.fresh:
            self.send_header("Set-Cookie", f"w2adm={admin_ticket()}; Path=/panel; HttpOnly; Secure; SameSite=None; Partitioned")
        self.send_header("Referrer-Policy", "same-origin")
        super().end_headers()


PANEL = """<b>PANEL ADMIN</b>
<i>Pusat Kendali Web2Apk</i>

<blockquote>Kelola pengguna dan masa aktif
Blokir dan buka blokir akses
Pengaturan bot</blockquote>

<i>Khusus Owner. Jangan bagikan akses ini.</i>"""


def panel_file():
    return admin.FILE.with_name("panel.json")


def send_panel(fresh=True):
    """Kirim panel admin ke owner. fresh=False hanya memperbarui tombol (tanpa notifikasi)."""
    with GREETING:
        bot = TOKEN.split(":")[0]
        keyboard = {"inline_keyboard": [[{"text": "Buka Panel Admin",
                    "web_app": {"url": f"{LINK}/panel?k={admin_ticket()}"}}]]}
        try:
            old = json.loads(panel_file().read_text(encoding="utf-8"))
        except (OSError, ValueError):
            old = {}
        same = old.get("bot") == bot
        try:
            if not fresh and same and old.get("chat") == OWNER:
                try:
                    api("editMessageReplyMarkup", {"chat_id": OWNER, "message_id": old["message"],
                                                   "reply_markup": keyboard})
                    return
                except urllib.error.HTTPError:
                    pass  # pesan lama sudah dihapus: kirim yang baru
            sent = api("sendMessage", {"chat_id": OWNER, "text": PANEL, "parse_mode": "HTML",
                                       "reply_markup": keyboard, "protect_content": True})
            if same:  # termasuk panel milik owner sebelumnya
                delete(old["chat"], old["message"])
            panel_file().parent.mkdir(parents=True, exist_ok=True)
            panel_file().write_text(json.dumps({"bot": bot, "chat": OWNER, "message": sent["message_id"]}),
                                    encoding="utf-8")
            status("\u2713", "Panel admin terkirim ke owner", 114)
        except Exception as e:
            status("\u25b2", "Panel belum terkirim: owner perlu menekan /start", 215)
            if "403" not in str(e) and "400" not in str(e):
                status("\u2717", str(e).replace(TOKEN, "***"), 196)


def api(method, data=None, body=None, ctype="application/json", timeout=60, token=None):
    req = urllib.request.Request(f"https://api.telegram.org/bot{token or TOKEN}/{method}",
                                 data=body or json.dumps(data or {}).encode(),
                                 headers={"Content-Type": ctype})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)["result"]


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

Selamat datang. Layanan ini mengubah website atau berkas HTML Anda menjadi aplikasi Android yang siap dipasang.

<b>LAYANAN</b>
<blockquote>Sumber dari tautan, kode HTML, berkas proyek, atau ZIP
Nama, ikon, ID paket, dan versi sesuai identitas Anda
Pengaturan izin aplikasi secara terperinci
APK bertanda tangan digital</blockquote>

<b>CARA PENGGUNAAN</b>
<blockquote><b>1.</b> Tekan <b>Buka Studio APK</b>
<b>2.</b> Pilih sumber konten
<b>3.</b> Lengkapi identitas dan izin aplikasi
<b>4.</b> Buat, unduh, lalu pasang APK</blockquote>

<i>Akses terbatas untuk pengguna terdaftar.</i>"""

ADMIN = "iD1Lakbr"  # nama pengguna Telegram admin

DENIED = """<b>ANDA TIDAK MEMILIKI AKSES</b>

Silakan hubungi Admin untuk mengajukan akses.

<b>ID Telegram Anda</b>
<code>{}</code>

<b>Admin</b>
@""" + ADMIN

ASSETS = Path(__file__).resolve().parent / "assets"

EXPIRED = """<b>MASA AKTIF ANDA TELAH BERAKHIR</b>

Silakan hubungi Admin untuk memperpanjang akses.

<b>ID Telegram Anda</b>
<code>{}</code>

<b>Admin</b>
@""" + ADMIN

BLOCKED = """<b>ANDA TELAH DIBLOKIR</b>

Akses Anda ke layanan ini telah ditutup. Silakan hubungi Admin.

<b>ID Telegram Anda</b>
<code>{}</code>

<b>Admin</b>
@""" + ADMIN

SHOWN = {}  # batas waktu yang sedang tampil di tiap pesan sambutan


def welcome_text(chat):
    if str(chat) == OWNER:
        return f"{WELCOME}\n\n<b>Status:</b> Owner"
    until = until_of(chat)
    line = "Permanen" if until is None else f"Sampai {admin.date(until)}"
    return f"{WELCOME}\n\n<b>Masa aktif:</b> {line}"


def denied_text(chat):
    if str(chat) != OWNER and admin.is_blocked(str(chat)):
        return BLOCKED.format(chat)
    return (EXPIRED if ended(chat) else DENIED).format(chat)


def denied_image(chat):
    """Gambar penolakan sesuai keadaan: diblokir, masa habis, atau tanpa akses."""
    if str(chat) != OWNER and admin.is_blocked(str(chat)):
        return ASSETS / "blocked.png"
    return ASSETS / ("expired.png" if ended(chat) else "denied.png")


def denied_page(expired=False, blocked=False):
    page = _denied_page().replace(b"/*MANGA*/", _manga_css().encode())
    if blocked:
        page = (page.replace(b"Anda Tidak<br>Memiliki Akses", b"Anda Telah<br>Diblokir")
                .replace(b"Layanan ini khusus untuk pengguna terdaftar. Hubungi Admin untuk mengajukan akses.",
                         b"Akses Anda ke layanan ini telah ditutup. Hubungi Admin."))
    elif expired:
        page = (page.replace(b"Anda Tidak<br>Memiliki Akses", b"Masa Aktif<br>Telah Berakhir")
                .replace(b"Layanan ini khusus untuk pengguna terdaftar. Hubungi Admin untuk mengajukan akses.",
                         b"Hubungi Admin untuk memperpanjang akses Anda."))
    return page


def _manga_css():
    ui = Path(__file__).resolve().parent / "ui"
    return (ui / "font.css").read_text(encoding="utf-8") + (ui / "denied.css").read_text(encoding="utf-8")


def _denied_page():
    """Halaman web untuk pengunjung tanpa akses: kartu memenuhi layar, ikon SVG."""
    return """<!DOCTYPE html><html lang="id"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><meta name="theme-color" content="#111111">
<title>Akses ditolak</title><style>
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
<h1>Anda Tidak<br>Memiliki Akses</h1><hr><p>Layanan ini khusus untuk pengguna terdaftar. Hubungi Admin untuk mengajukan akses.</p>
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
    return {"inline_keyboard": [[button]]}


def welcome(chat):
    keyboard = markup(chat)
    if BANNER.is_file():
        return upload("sendPhoto", "photo", BANNER, "image/jpeg",
               {"caption": welcome_text(chat), "parse_mode": "HTML", "reply_markup": json.dumps(keyboard)}, chat)
    # tanpa gambar, bot tetap membalas
    return api("sendMessage", {"chat_id": chat, "text": welcome_text(chat), "parse_mode": "HTML", "reply_markup": keyboard})


def apk_caption(path, info):
    """Keterangan rapi untuk APK yang dikirim ke chat."""
    size = path.stat().st_size
    size = f"{size / 1048576:.1f} MB" if size >= 1048576 else f"{max(1, round(size / 1024))} KB"
    text = lambda key, default: html.escape((str(info.get(key) or "").strip() or default)[:80])
    return ("<b>APLIKASI BERHASIL DIBUAT</b>\n"
            "<i>Berkas APK Anda siap dipasang.</i>\n\n"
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


def apk_file(chat):
    return admin.FILE.with_name(f"apk-{TOKEN.split(':')[0]}-{chat}.json")


def apk_ids(chat):
    try:
        return json.loads(apk_file(chat).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []


def sweep(chat, last, keep):
    """Hapus hingga 100 pesan sebelumnya, kecuali sambutan baru dan berkas APK."""
    ids = [i for i in range(max(1, last - 99), last + 1) if i not in keep]
    try:
        api("deleteMessages", {"chat_id": chat, "message_ids": ids})
    except Exception as e:
        status("\u2717", f"Gagal membersihkan chat: {str(e).replace(TOKEN, "***")}", 196)


def send_apk(path, chat, info):
    """Kirim APK ke chat pembuatnya."""
    try:
        sent = upload("sendDocument", "document", path, "application/vnd.android.package-archive",
               {"caption": apk_caption(path, info), "parse_mode": "HTML"}, chat,
               filename=path.name.split(".", 1)[1])  # tanpa awalan ID pengguna
        ids = apk_ids(chat) + [sent["message_id"]]  # dicatat agar tidak ikut terhapus
        apk_file(chat).write_text(json.dumps(ids[-100:]), encoding="utf-8")
    except Exception as e:
        status("\u2717", f"Gagal mengirim APK: {str(e).replace(TOKEN, "***")}", 196)


_build = server.build


def build(q):
    uid = who.uid
    with lock:
        name = _build(q)
        own = f"u{uid}.{name}"  # nama berbeda per pengguna agar tidak tertimpa
        (server.OUT / name).replace(server.OUT / own)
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
            for t, c in (("Jangan tutup aplikasi Termux", 196), ("Gunakan internet yang stabil", 196),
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
            ["Periksa internet, lalu coba lagi.", "Detail: ~/web2apk/tunnel.log"])


def tunnel(port):
    """Buat alamat HTTPS publik: domain tetap jika diatur, selain itu alamat sementara."""
    fixed, token = CFG.get("PUBLIC_URL", "").rstrip("/"), CFG.get("TUNNEL_TOKEN", "")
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
        with GREETING:
            refresh_buttons()
        send_panel(fresh=False)
        status("\u2713", "Studio tersambung kembali", 87)


def menu(chat):
    """Hapus tombol menu di samping kolom pesan. Studio hanya dibuka lewat tombol di pesan sambutan."""
    api("setChatMenuButton", {"chat_id": chat, "menu_button": {"type": "default"}})


def delete(chat, message):
    try:
        api("deleteMessage", {"chat_id": chat, "message_id": message})
    except Exception:
        pass  # sudah terhapus, atau lebih dari 48 jam (batas Telegram)


def keep_one(chat, sent, command=None):
    """Sisakan /start terbaru dan satu balasan; yang lama dihapus."""
    path = admin.FILE.with_name("chat.json")  # disimpan agar tetap berlaku setelah bot dinyalakan ulang
    key = f"{TOKEN.split(':')[0]}:{chat}"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    old = data.get(key)
    if old:
        delete(chat, old)
    if command:  # termasuk pesan lama yang belum tercatat
        sweep(chat, command, {sent["message_id"], command, *apk_ids(chat)})
    data[key] = sent["message_id"]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")


GREETING = threading.RLock()  # balasan /start dan pembukaan otomatis tidak boleh tumpang tindih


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


def swap(chat, message, allowed):
    """Ubah pesan yang sudah ada menjadi sambutan atau penolakan."""
    if allowed:
        image, mime, caption, keyboard = BANNER, "image/jpeg", welcome_text(chat), markup(chat)
    else:
        image, mime, caption = denied_image(chat), "image/png", denied_text(chat)
        keyboard = {"inline_keyboard": [[{"text": "Hubungi Admin", "url": f"https://t.me/{ADMIN}"}]]}
    media = {"type": "photo", "media": "attach://image", "caption": caption, "parse_mode": "HTML"}
    upload("editMessageMedia", "image", image, mime,
           {"message_id": message, "media": json.dumps(media), "reply_markup": json.dumps(keyboard)}, chat)


def sync_access():
    """Samakan pesan di chat dengan status akses terbaru, tanpa /start."""
    bot = TOKEN.split(":")[0]
    for key, message in list(sent_messages().items()):
        owner_bot, chat = key.split(":")
        if owner_bot != bot:
            continue
        with GREETING:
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
                    status("\u2717", f"Koneksi Telegram: {str(e).replace(TOKEN, "***")}", 196)
            except Exception as e:  # jaringan putus, dicoba lagi
                status("\u2717", f"Koneksi Telegram: {str(e).replace(TOKEN, "***")}", 196)


def watch_access():
    while True:
        time.sleep(2)
        try:
            sync_access()
        except Exception as e:
            status("\u2717", f"Gagal memperbarui akses: {str(e).replace(TOKEN, "***")}", 196)


def profile():
    """Teks "Apa yang dapat bot ini lakukan?" sebelum menekan Start."""
    about = "Ubah website atau berkas HTML menjadi aplikasi Android siap pasang."
    api("setMyDescription", {"description": f"Web2Apk\n{about}\n\nTekan Start untuk memulai."})
    api("setMyShortDescription", {"short_description": f"Web2Apk. {about}"})


def greet(chat, command=None):
    # kirim yang baru dulu, baru hapus yang lama
    if permitted(chat):
        menu(chat)
        sent = welcome(chat)
    else:
        text = denied_text(chat)
        contact = {"inline_keyboard": [[{"text": "Hubungi Admin", "url": f"https://t.me/{ADMIN}"}]]}
        image = denied_image(chat)
        if image.is_file():
            sent = upload("sendPhoto", "photo", image, "image/png", {"caption": text, "parse_mode": "HTML", "reply_markup": json.dumps(contact)}, chat)
        else:  # tanpa gambar, bot tetap membalas
            sent = api("sendMessage", {"chat_id": chat, "text": text, "parse_mode": "HTML", "reply_markup": contact})
    keep_one(chat, sent, command)
    SHOWN[f"{TOKEN.split(':')[0]}:{chat}"] = shown_state(chat)
    waiting(chat, None if permitted(chat) else sent["message_id"])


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
        moved = owner != OWNER and token == TOKEN  # ganti token ditangani oleh prepare()
        TOKEN, OWNER = token, owner
        if changed:
            admin.screen(OWNER, changed)
        if moved:
            send_panel()
        return ""


def prepare():
    """Disiapkan saat bot dinyalakan atau token diganti."""
    problem = ""
    try:
        # pesan yang masuk saat bot mati dibuang, agar tidak ada balasan mendadak
        api("deleteWebhook", {"drop_pending_updates": True})
        profile()
    except Exception as e:
        problem = str(e).replace(TOKEN, "***")
    for chat in {OWNER, *admin.users()}:  # bersihkan tombol lama tanpa mengirim pesan
        try:
            menu(chat)
        except Exception:
            pass  # pengguna belum pernah membuka bot
    with GREETING:
        refresh_buttons()
    admin.screen(OWNER)
    send_panel()
    if problem:
        status("\u2717", f"Telegram belum siap (periksa token): {problem}", 196)


def poll():
    active, offset = None, 0
    threading.Thread(target=watch_access, daemon=True).start()
    while True:
        if active != TOKEN:
            active, offset = TOKEN, 0
            prepare()
        try:
            updates = api("getUpdates", {"offset": offset, "timeout": 50}, timeout=70)
        except Exception as e:
            status("\u2717", f"Koneksi Telegram: {str(e).replace(TOKEN, "***")}", 196)
            time.sleep(5)
            continue
        if active != TOKEN:  # token diganti saat menunggu, abaikan pesan bot lama
            continue
        for u in updates:
            offset = u["update_id"] + 1
            m = u.get("message", {})
            word = (m.get("text") or "").split()
            if m.get("chat", {}).get("type") != "private" or not word or word[0].split("@")[0] != "/start":
                continue
            try:
                with GREETING:
                    greet(str(m["from"]["id"]), m.get("message_id"))
                    if str(m["from"]["id"]) == OWNER:
                        send_panel()  # /start membersihkan chat, panel dikirim ulang
            except Exception as e:
                status("\u2717", f"Gagal membalas: {str(e).replace(TOKEN, "***")}", 196)


def main():
    global LINK, PROC
    if not (TOKEN and OWNER):
        return admin.failed("Pengaturan belum lengkap", ["Token bot atau ID pemilik kosong."],
                            ["Isi BOT_TOKEN dan OWNER_ID", "di file telegram.env"])
    need = ["aapt2", "javac", "d8", "apksigner", "keytool", "cloudflared"]
    missing = [c for c in need if not shutil.which(c)]
    if missing or not server.JAR.is_file():
        return admin.failed("Paket belum lengkap", ["Belum ada: " + (", ".join(missing) or server.JAR.name)],
                            ["Ketik: make install"])
    server.OUT.mkdir(parents=True, exist_ok=True)
    if not server.KEY.is_file():
        server.run("keytool", "-genkeypair", "-keystore", server.KEY, "-storepass", "android",
                   "-keypass", "android", "-alias", "key", "-keyalg", "RSA", "-keysize", "2048",
                   "-validity", "10000", "-dname", "CN=web2apk")
    server.build = build
    httpd = server.ThreadingHTTPServer(
        ("127.0.0.1", int(CFG.get("PORT") or (8080 if CFG.get("TUNNEL_TOKEN") else 0))), Handler)
    server.PORT = httpd.server_address[1]
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    STAGE[0] = STAGES[0]
    opening()
    tips()
    try:
        with admin.keys(), loading():
            PROC, LINK = tunnel(server.PORT)
    except TunnelError as e:
        admin.failed("Studio belum tersambung", *diagnose(e.log))
        return  # keluar tanpa galat, agar make tidak menambah baris Error
    except KeyboardInterrupt:
        print("\033[?25h", end="")
        admin.stopped(0)
        return
    admin.SETTINGS = Settings()
    admin.start()
    threading.Thread(target=guard, daemon=True).start()
    began = time.monotonic()
    try:
        with admin.keys():
            poll()
    except KeyboardInterrupt:
        admin.stopped(time.monotonic() - began)
    finally:
        PROC.terminate()


if __name__ == "__main__":
    main()
