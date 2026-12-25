"""Baca dan ekstrak proyek ZIP dengan aman."""
import io
import posixpath
import stat
import zipfile
from pathlib import Path

MAX_ZIP = 35_000_000       # ukuran file ZIP (base64-nya masih di bawah batas server)
MAX_TOTAL = 100_000_000    # ukuran setelah diekstrak
MAX_FILES = 2000
JUNK_DIRS = {"__MACOSX", ".git", ".svn", "node_modules"}
JUNK_FILES = {".ds_store", "thumbs.db", "desktop.ini"}


def _plan(z):
    """Kembalikan (folder_utama, [(path_relatif, info)]) atau lempar RuntimeError."""
    entries = []
    for info in z.infolist():
        if info.is_dir():
            continue
        name = info.filename.replace("\\", "/")
        parts = name.split("/")
        if name.startswith("/") or ".." in parts or ":" in parts[0] or "\0" in name:
            raise RuntimeError("ZIP berisi alamat file yang tidak aman")
        if JUNK_DIRS.intersection(parts[:-1]) or parts[-1].lower() in JUNK_FILES:
            continue
        if stat.S_ISLNK(info.external_attr >> 16):
            raise RuntimeError("ZIP tidak boleh berisi symlink")
        if info.flag_bits & 1:
            raise RuntimeError("ZIP memakai kata sandi, buat ulang tanpa sandi")
        entries.append((posixpath.normpath(name), info))

    pages = [n for n, _ in entries if posixpath.basename(n) == "index.html"]
    if not pages:
        raise RuntimeError("index.html tidak ditemukan di dalam ZIP")
    depth = min(n.count("/") for n in pages)
    top = [n for n in pages if n.count("/") == depth]
    if len(top) > 1:
        raise RuntimeError("Ada beberapa index.html, sisakan satu proyek saja di ZIP")

    root = posixpath.dirname(top[0])
    prefix = root + "/" if root else ""
    files = [(n[len(prefix):], i) for n, i in entries if n.startswith(prefix)]
    if len(files) > MAX_FILES:
        raise RuntimeError(f"Terlalu banyak file (maksimal {MAX_FILES})")
    if sum(i.file_size for _, i in files) > MAX_TOTAL:
        raise RuntimeError("Isi ZIP terlalu besar (maksimal 100 MB)")
    return root, files


def _open(data):
    if len(data) > MAX_ZIP:
        raise RuntimeError("ZIP terlalu besar (maksimal 35 MB)")
    try:
        return zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile:
        raise RuntimeError("File ZIP rusak atau bukan ZIP") from None


def inspect(data):
    """Ringkasan isi ZIP untuk ditampilkan sebelum build."""
    with _open(data) as z:
        root, files = _plan(z)
        return {"root": root, "count": len(files),
                "size": sum(i.file_size for _, i in files),
                "files": sorted(({"path": n, "size": i.file_size} for n, i in files),
                                key=lambda f: (f["path"] != "index.html", f["path"].lower()))}


def extract(data, dest):
    """Ekstrak isi proyek (folder yang memuat index.html) ke dest."""
    with _open(data) as z:
        _, files = _plan(z)
        for name, info in files:
            target = Path(dest) / name
            try:
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(z.read(info))
            except Exception:
                raise RuntimeError(f"Gagal mengekstrak: {name}") from None
