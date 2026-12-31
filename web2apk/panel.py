"""Siapkan alat build di panel hosting: tanpa root, tanpa apt. Sekali unduh, lalu dipakai ulang."""
import errno
import hashlib
import os
import platform
import shlex
import shutil
import subprocess
import sys
import tarfile
import tempfile
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

from . import server

TOOLS = server.ROOT / "tools"
BIN = TOOLS / "bin"
JDK = TOOLS / "jdk"
BUILD = TOOLS / "build-tools"

REPO = "https://dl.google.com/android/repository/"
REPO_INDEX = REPO + "repository2-3.xml"
BUILD_TOOLS = "build-tools;34.0.0"
PLATFORM = REPO + "platform-34-ext7_r03.zip"
JDK_URL = "https://api.adoptium.net/v3/binary/latest/17/ga/linux/x64/jdk/hotspot/normal/eclipse"
CLOUDFLARED = "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-"


class Failed(RuntimeError):
    pass


def say(text):
    print(f"  [siapkan] {text}", flush=True)


def fetch(url, dest, label):
    """Unduh ke berkas sementara dulu, agar unduhan terputus tidak dianggap selesai."""
    say(f"Mengunduh {label} ...")
    part = dest.with_name(dest.name + ".part")
    req = urllib.request.Request(url, headers={"User-Agent": "web2apk-panel"})
    with urllib.request.urlopen(req, timeout=60) as r, open(part, "wb") as f:
        total, done, mark = int(r.headers.get("Content-Length") or 0), 0, 25
        while chunk := r.read(1 << 20):
            f.write(chunk)
            done += len(chunk)
            if total and done * 100 // total >= mark:
                say(f"  {label}: {min(mark, 100)}%")
                mark += 25
    if total and done != total:
        raise Failed(f"Unduhan {label} terputus. Restart server untuk mencoba lagi.")
    part.replace(dest)
    return dest


def build_tools_archive(index):
    """(url, sha1) build-tools Linux dari daftar resmi Google."""
    for package in ET.fromstring(index).iter("remotePackage"):
        if package.get("path") != BUILD_TOOLS:
            continue
        for archive in package.iter("archive"):
            if archive.findtext("host-os") == "linux":
                return REPO + archive.findtext("complete/url"), archive.findtext("complete/checksum")
    raise Failed(f"{BUILD_TOOLS} tidak ditemukan di daftar Google.")


def unzip_flat(archive, dest):
    """Ekstrak zip yang dibungkus satu folder, buang folder pembungkusnya."""
    with zipfile.ZipFile(archive) as z:
        for info in z.infolist():
            parts = Path(info.filename).parts[1:]
            if info.is_dir() or not parts or ".." in parts:
                continue
            target = dest.joinpath(*parts)
            target.parent.mkdir(parents=True, exist_ok=True)
            with z.open(info) as src, open(target, "wb") as out:
                shutil.copyfileobj(src, out)


def make_executable(path):
    """chmod yang tahan penolakan panel: cukup jika berkasnya sudah bisa dijalankan."""
    try:
        path.chmod(0o755)
    except PermissionError:
        if not os.access(path, os.X_OK):
            raise


def script(name, command):
    path = BIN / name
    text = f'#!/bin/sh\nexec {command} "$@"\n'
    try:
        if path.read_text() == text and os.access(path, os.X_OK):
            return  # sudah benar, jangan disentuh
    except (OSError, UnicodeDecodeError):
        pass
    # Tulis berkas baru lalu tukar: berkas lama milik user lain tidak perlu diubah
    new = path.with_name(f"{name}.{os.getpid()}.new")
    new.write_text(text)
    make_executable(new)
    new.replace(path)


def install_jdk(tmp):
    archive = fetch(JDK_URL, tmp / "jdk.tar.gz", "Java (JDK 17, sekitar 190 MB)")
    out = tmp / "jdk"
    with tarfile.open(archive) as tar:
        tar.extractall(out, **({"filter": "tar"} if hasattr(tarfile, "tar_filter") else {}))
    archive.unlink()
    shutil.rmtree(JDK, ignore_errors=True)
    next(out.iterdir()).rename(JDK)


def install_build_tools(tmp):
    with urllib.request.urlopen(REPO_INDEX, timeout=60) as r:
        url, sha1 = build_tools_archive(r.read())
    archive = fetch(url, tmp / "build-tools.zip", "Android build-tools")
    if sha1:
        with open(archive, "rb") as f:
            digest = hashlib.sha1()
            while chunk := f.read(1 << 20):
                digest.update(chunk)
        if digest.hexdigest() != sha1.strip().lower():
            raise Failed("Berkas build-tools rusak. Restart server untuk mengunduh ulang.")
    out = tmp / "build-tools"
    unzip_flat(archive, out)
    archive.unlink()
    for name in ("aapt2", "zipalign"):
        make_executable(out / name)
    shutil.rmtree(BUILD, ignore_errors=True)
    out.rename(BUILD)


def install_platform(tmp):
    archive = fetch(PLATFORM, tmp / "platform.zip", "android.jar")
    with zipfile.ZipFile(archive) as z:
        name = next(n for n in z.namelist() if n.endswith("/android.jar"))
        with z.open(name) as src, open(tmp / "android.jar", "wb") as out:
            shutil.copyfileobj(src, out)
    archive.unlink()
    shutil.move(tmp / "android.jar", server.DATA / "android.jar")
    server.JAR = server.DATA / "android.jar"


def use_tools():
    """Masukkan alat yang sudah diunduh ke PATH."""
    paths = [str(BIN)] + ([str(JDK / "bin")] if (JDK / "bin").is_dir() else [])
    os.environ["PATH"] = os.pathsep.join(paths + [os.environ.get("PATH", "")])
    if (JDK / "bin").is_dir():
        os.environ["JAVA_HOME"] = str(JDK)


def install():
    machine = platform.machine().lower()
    if sys.platform != "linux" or machine not in ("x86_64", "amd64"):
        raise Failed(f"Panel ini memakai arsitektur {machine}. Build APK butuh server Linux x86_64 (AMD64).")
    BIN.mkdir(parents=True, exist_ok=True)
    server.DATA.mkdir(parents=True, exist_ok=True)
    use_tools()
    with tempfile.TemporaryDirectory(dir=TOOLS) as folder:
        tmp = Path(folder)
        if not (shutil.which("javac") and shutil.which("keytool")):
            install_jdk(tmp)
            use_tools()
        if not (BUILD / "lib/d8.jar").is_file():
            install_build_tools(tmp)
        if not server.JAR.is_file():
            install_platform(tmp)
        if not shutil.which("cloudflared"):
            make_executable(fetch(CLOUDFLARED + "amd64", BIN / "cloudflared", "cloudflared"))
    # Pembungkus ditulis ulang tiap start, agar tetap benar jika folder dipindah
    java = shlex.quote(shutil.which("java") or "java")
    script("aapt2", shlex.quote(str(BUILD / "aapt2")))
    script("zipalign", shlex.quote(str(BUILD / "zipalign")))
    script("d8", f"{java} -cp {shlex.quote(str(BUILD / 'lib/d8.jar'))} com.android.tools.r8.D8")
    script("apksigner", f"{java} -jar {shlex.quote(str(BUILD / 'lib/apksigner.jar'))}")
    try:
        subprocess.run(["aapt2", "version"], check=True, capture_output=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        raise Failed("aapt2 tidak bisa dijalankan di sistem ini. Pakai image Python berbasis Debian "
                     "(bukan Alpine).") from None


def prepare():
    """Berhenti dengan pesan jelas jika alat build tidak bisa disiapkan."""
    say("Memeriksa alat build (pertama kali: unduh sekitar 300 MB)")
    try:
        install()
    except Failed as e:
        sys.exit(f"  [gagal] {e}")
    except OSError as e:
        if e.errno == errno.ENOSPC:
            sys.exit("  [gagal] Disk panel penuh. Sediakan minimal 1 GB.")
        if isinstance(e, PermissionError):
            sys.exit(f"  [gagal] Panel menolak akses berkas: {e}\n  Hapus folder tools di menu Files, lalu Start.")
        sys.exit(f"  [gagal] Unduhan tidak berhasil: {e}\n  Periksa internet panel, lalu Restart.")
    say("Alat build siap")
