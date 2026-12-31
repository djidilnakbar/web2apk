#!/usr/bin/env python3
"""Server lokal web2apk: antarmuka web dan proses build APK."""
import base64, json, os, re, shutil, subprocess, sys, tempfile, time
import socket, ssl, urllib.error, urllib.parse, urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

if __package__:
    from . import archive
else:
    import archive

PORT = 0  # diisi acak saat server dijalankan
ROOT = Path(__file__).resolve().parent.parent
PANEL = bool(os.environ.get("WEB2APK_PANEL"))  # dijalankan lewat main.py di panel hosting
# Di panel, HOME sering sama dengan folder proyek: ~/web2apk akan bercampur dengan folder kode
DATA = Path(os.environ.get("WEB2APK_DATA") or (ROOT / "data" if PANEL else Path.home() / "web2apk"))
JAR = ROOT / "android.jar" if (ROOT / "android.jar").is_file() else DATA / "android.jar"
KEY, OUT = DATA / "key.jks", DATA / "apk"

UI = Path(__file__).resolve().parent / "ui"


def load_page():
    """Gabungkan HTML, CSS, dan JavaScript menjadi satu halaman."""
    read = lambda name: (UI / name).read_text(encoding="utf-8")
    return (read("index.html").replace("/*STYLE*/", read("font.css") + read("style.css") + read("manga.css"), 1)
            .replace("/*SCRIPT*/", read("app.js"), 1))


PAGE = load_page()


def run(*cmd):
    p = subprocess.run([str(c) for c in cmd], capture_output=True, text=True)
    if p.returncode:
        raise RuntimeError(f"{Path(str(cmd[0])).name}: {(p.stderr or p.stdout)[-1500:]}")

PROGRESS = {}

def check_url(url):
    def out(state, title, sub):
        return {"state": state, "title": title, "sub": sub}
    try:
        u = urllib.parse.urlsplit(url)
        host = u.hostname.encode("idna").decode()
        if u.scheme != "https":
            raise ValueError
        netloc = host + (f":{u.port}" if u.port else "")
        link = urllib.parse.quote(urllib.parse.urlunsplit(("https", netloc, u.path, u.query, "")), safe=":/?&=%#+,;@!$'()*-._~[]")
        req = urllib.request.Request(link, headers={"User-Agent": "Mozilla/5.0 (Linux; Android 14) Mobile"})
        with urllib.request.urlopen(req, timeout=8) as r:
            if not r.geturl().startswith("https://"):
                return out("bad", "URL tidak valid", "Situs mengalihkan ke http yang tidak aman")
    except urllib.error.HTTPError as e:
        if e.code in (404, 410):
            return out("bad", "URL tidak valid", f"Halaman tidak ada (kode {e.code})")
        if e.code >= 500:
            return out("warn", "Situs ada, sedang bermasalah", f"Server menjawab kode {e.code}")
    except (urllib.error.URLError, OSError) as e:
        why = getattr(e, "reason", e)
        if isinstance(why, ssl.SSLError):
            return out("bad", "URL tidak valid", "Sertifikat keamanan situs bermasalah")
        if isinstance(why, socket.gaierror):
            try:
                socket.getaddrinfo("google.com", 443)
            except OSError:
                return out("warn", "Tidak bisa mengecek", "Periksa koneksi internet Anda")
            return out("bad", "URL tidak valid", "Situs tidak ditemukan")
        return out("warn", "Situs tidak merespons", "Belum bisa dipastikan, coba lagi nanti")
    except Exception:
        return out("bad", "URL tidak valid", "Periksa kembali penulisan alamat")
    return out("ok", "URL valid", f"Situs ditemukan: {host}")

def jpeg_size(data):
    """(lebar, tinggi) dari header JPEG, atau None jika tidak terbaca."""
    i = 2
    while i + 9 <= len(data) and data[i] == 0xFF:
        marker = data[i + 1]
        if marker == 0xFF:
            i += 1
            continue
        if 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):
            return int.from_bytes(data[i + 7:i + 9], "big"), int.from_bytes(data[i + 5:i + 7], "big")
        i += 2 + int.from_bytes(data[i + 2:i + 4], "big")
    return None


def hide_launch_icon(res):
    """Android 12+: layar pembuka sistem dibuat tanpa ikon agar splash pilihan langsung tampil."""
    styles = res / "values-v31/styles.xml"
    styles.write_text(styles.read_text(encoding="utf-8").replace(
        "    </style>",
        '        <item name="android:windowSplashScreenAnimatedIcon">@android:color/transparent</item>\n'
        "    </style>"), encoding="utf-8")


def build(q):
    job = str(q.get("job", ""))[:40]
    step = lambda n: PROGRESS.__setitem__(job, n)
    step(0)
    if not q.get("icon"):
        raise RuntimeError("Tambahkan gambar aplikasi")
    modes = [bool(q.get("url")), bool(q.get("code", "").strip() or q.get("files"))]
    if sum(modes) != 1:
        raise RuntimeError("Pilih satu sumber: URL atau HTML")
    version = q.get("version") or "1.0.0"
    if not re.fullmatch(r"[0-9A-Za-z._-]{1,30}", version):
        raise RuntimeError("Versi hanya boleh huruf, angka, titik, strip. Contoh: 2.1.0")
    vcode = q.get("vcode") or str(int(time.time()))
    if not (re.fullmatch(r"[0-9]{1,10}", vcode) and 1 <= int(vcode) <= 2100000000):
        raise RuntimeError("Kode versi harus angka 1 sampai 2100000000")
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp)
        proj = t / "project"
        args = ["--name=" + q.get("name", ""), "--id=" + q.get("id", ""),
                "--perm=" + ",".join(q.get("perms", [])), f"--out={proj}",
                f"--orient={q.get('orient') or 'portrait'}"]
        if modes[0]:
            args.append("--url=" + q["url"])
        else:
            src = t / "html"
            src.mkdir()
            files = q.get("files", [])
            zips = [f for f in files if f["name"].lower().endswith(".zip")]
            if zips and len(files) > 1:
                raise RuntimeError("Pilih satu ZIP saja, atau file biasa tanpa ZIP")
            if zips:
                archive.extract(base64.b64decode(zips[0]["data"]), src)
            else:
                for f in files:
                    (src / Path(f["name"]).name).write_bytes(base64.b64decode(f["data"]))
            if q.get("code", "").strip():
                (src / "index.html").write_text(q["code"], encoding="utf-8")
            if not (src / "index.html").is_file():
                raise RuntimeError("Berkas index.html tidak ditemukan")
            args.append(f"--html={src}")
        bg = q.get("bg") or ""
        if re.fullmatch(r"#[0-9a-fA-F]{6}", bg):
            args.append("--bg=" + bg)
        run(sys.executable, Path(__file__).with_name("generator.py"), *args)

        main = proj / "app/src/main"
        manifest = main / "AndroidManifest.xml"
        manifest.write_text(manifest.read_text(encoding="utf-8").replace(
            "<manifest ", f'<manifest package="{q["id"]}" ', 1), encoding="utf-8")
        if q.get("splash"):
            jpg = base64.b64decode(q["splash"])
            if not jpg.startswith(b"\xff\xd8"):
                raise RuntimeError("Berkas foto splash tidak valid")
            if jpeg_size(jpg) != (1080, 1920):
                raise RuntimeError("Ukuran foto harus 1080 × 1920 piksel")
            (main / "assets").mkdir(exist_ok=True)
            (main / "assets/w2a_splash.jpg").write_bytes(jpg)
        if q.get("splashHtml"):
            page = base64.b64decode(q["splashHtml"])
            if b"<" not in page or len(page) > 2 * 1048576:
                raise RuntimeError("Berkas HTML tidak valid (maksimal 2 MB)")
            (main / "assets").mkdir(exist_ok=True)
            (main / "assets/w2a_splash.html").write_bytes(page)
        if q.get("splash") or q.get("splashHtml"):
            hide_launch_icon(main / "res")
        step(1)
        res = main / "res"
        if q.get("icon"):
            for folder, key, name in [("mipmap-xxxhdpi", "small", "ic_launcher.png"),
                                      ("drawable-xxxhdpi", "large", "ic_bg.png")]:
                png = base64.b64decode(q["icon"][key])
                if not png.startswith(b"\x89PNG"):
                    raise RuntimeError("Gambar aplikasi tidak valid")
                (res / folder).mkdir(parents=True, exist_ok=True)
                (res / folder / name).write_bytes(png)
            (res / "mipmap-anydpi-v26").mkdir()
            (res / "mipmap-anydpi-v26/ic_launcher.xml").write_text(
                '<adaptive-icon xmlns:android="http://schemas.android.com/apk/res/android">'
                '<background android:drawable="@drawable/ic_bg"/>'
                '<foreground android:drawable="@android:color/transparent"/></adaptive-icon>')
            manifest.write_text(manifest.read_text(encoding="utf-8").replace(
                "<application ", '<application android:icon="@mipmap/ic_launcher" ', 1), encoding="utf-8")
        res_zip = t / "res.zip"
        run("aapt2", "compile", "--dir", res, "-o", res_zip)
        base = t / "base.apk"
        link = ["aapt2", "link", "-o", base, "-I", JAR, "--manifest", manifest,
                "--min-sdk-version", "24", "--target-sdk-version", "34",
                "--version-code", vcode, "--version-name", version]
        link.append(res_zip)
        run(*link)
        step(2)
        classes = t / "classes"
        classes.mkdir()
        run("javac", "-encoding", "utf-8", "-source", "1.8", "-target", "1.8",
            "-classpath", JAR, "-d", classes, *main.glob("java/**/*.java"))
        step(3)
        run("d8", "--min-api", "24", "--lib", JAR, "--output", t, *classes.glob("**/*.class"))
        import zipfile
        with zipfile.ZipFile(base, "a", zipfile.ZIP_DEFLATED) as z:
            z.write(t / "classes.dex", "classes.dex")
            # Ditulis manual: aapt2 melewatkan folder berawalan "_" dan file tersembunyi
            assets = main / "assets"
            for f in sorted(assets.rglob("*")):
                if f.is_file():
                    z.write(f, "assets/" + f.relative_to(assets).as_posix())
        if shutil.which("zipalign"):
            run("zipalign", "-f", "4", base, t / "aligned.apk")
            base = t / "aligned.apk"
        step(4)
        final = OUT / f'{q["id"]}.apk'
        run("apksigner", "sign", "--ks", KEY, "--ks-pass", "pass:android", "--out", final, base)
        return final.name

class Handler(BaseHTTPRequestHandler):
    def handle(self):
        try:
            super().handle()
        except (BrokenPipeError, ConnectionResetError):
            pass  # browser ditutup sebelum jawaban selesai dikirim, tidak berbahaya

    def send(self, code, ctype, body):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def local(self):
        return self.headers.get("Host") in (f"127.0.0.1:{PORT}", f"localhost:{PORT}")

    def log_message(self, fmt, *args):
        pass

    def do_GET(self):
        if not self.local():
            return self.send(403, "text/plain", b"forbidden")
        if self.path == "/":
            return self.send(200, "text/html; charset=utf-8", PAGE.encode())
        if self.path.startswith("/check?"):
            if self.headers.get("X-W2A") != "1":
                return self.send(403, "text/plain", b"forbidden")
            url = urllib.parse.parse_qs(self.path[7:]).get("url", [""])[0]
            return self.send(200, "application/json", json.dumps(check_url(url)).encode())
        if self.path.startswith("/progress/"):
            n = PROGRESS.get(self.path[10:], 0)
            return self.send(200, "application/json", json.dumps({"step": n}).encode())
        m = re.fullmatch(r"/apk/([a-z0-9_.]+\.apk)", self.path)
        if m and (OUT / m[1]).is_file():
            return self.send(200, "application/vnd.android.package-archive", (OUT / m[1]).read_bytes())
        self.send(404, "text/plain", b"tidak ada")

    def do_POST(self):
        if not self.local() or self.path not in ("/build", "/inspect") or self.headers.get("X-W2A") != "1":
            return self.send(403, "text/plain", b"forbidden")
        try:
            size = int(self.headers.get("Content-Length", 0))
            if size > 50_000_000:
                raise RuntimeError("File terlalu besar")
            if self.path == "/inspect":
                res = archive.inspect(self.rfile.read(size))
            else:
                name = build(json.loads(self.rfile.read(size)))
                res = {"apk": "/apk/" + name, "size": (OUT / name).stat().st_size}
        except Exception as e:
            res = {"error": str(e)}
        self.send(200, "application/json", json.dumps(res).encode())

def open_chrome(link):
    """Buka di Google Chrome; jika gagal, pakai browser bawaan."""
    try:
        p = subprocess.run(["am", "start", "-a", "android.intent.action.VIEW", "-d", link,
                            "-n", "com.android.chrome/com.google.android.apps.chrome.Main"],
                           capture_output=True, text=True, timeout=15)
        if p.returncode == 0 and "Error" not in p.stdout + p.stderr:
            return
    except (OSError, subprocess.TimeoutExpired):
        pass
    if shutil.which("termux-open-url"):
        subprocess.Popen(["termux-open-url", link])

def main():
    """Periksa alat build, siapkan kunci, lalu jalankan server."""
    global PORT
    missing = [c for c in ["aapt2", "javac", "d8", "apksigner", "keytool"] if not shutil.which(c)]
    if missing or not JAR.is_file():
        sys.exit(f"Belum lengkap: {missing or ''} {'' if JAR.is_file() else JAR}. Jalankan: make install")
    OUT.mkdir(parents=True, exist_ok=True)
    if not KEY.is_file():
        run("keytool", "-genkeypair", "-keystore", KEY, "-storepass", "android", "-keypass", "android",
            "-alias", "key", "-keyalg", "RSA", "-keysize", "2048", "-validity", "10000", "-dname", "CN=web2apk")
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    PORT = httpd.server_address[1]
    link = f"http://127.0.0.1:{PORT}"
    print(f"\n  Web2Apk aktif\n\n  Alamat     {link}\n  Berhenti   CTRL + C\n")
    open_chrome(link)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\n  Server dihentikan\n")
