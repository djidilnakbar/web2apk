"""Pengajuan akses dari pengguna, disimpan di data/requests.json."""
import json
import threading
import time

from . import admin

lock = threading.RLock()  # admin.lock tidak bisa dipakai bertingkat

LIMIT = 200            # batas antrean, mencegah berkas membengkak
COOLDOWN = 24 * 3600   # jeda sebelum boleh mengajukan lagi setelah ditolak


def _path():
    return admin.FILE.with_name("requests.json")


def _read():
    try:
        return json.loads(_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _write(data):
    _path().parent.mkdir(parents=True, exist_ok=True)
    tmp = _path().with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
    tmp.replace(_path())


def _active(uid):
    return uid in admin.users() and not admin.expired(uid)


def state(uid):
    """"pending", "rejected", atau kosong."""
    item = _read().get(uid)
    if not item:
        return ""
    if "rejected" in item:
        return "rejected" if time.time() - item["rejected"] < COOLDOWN else ""
    return "pending"


def pending():
    """Antrean yang masih perlu diputuskan, terlama di atas."""
    with lock:
        data = _read()
        done = [u for u, i in data.items() if "rejected" not in i and (_active(u) or admin.is_blocked(u))]
        for uid in done:  # sudah diberi akses atau diblokir lewat jalur lain
            del data[uid]
        if done:
            _write(data)
    return dict(sorted(((u, i) for u, i in data.items() if "rejected" not in i), key=lambda x: x[1]["at"]))


def submit(uid, name, username=""):
    """Hasil: "sent", "pending", "rejected", "denied", atau "full"."""
    with lock:
        if uid == admin.owner() or admin.is_blocked(uid) or _active(uid):
            return "denied"
        current = state(uid)
        if current:
            return current
        if len(pending()) >= LIMIT:
            return "full"
        data = _read()
        data[uid] = {"name": admin.clean_name(name), "username": username[:32], "at": time.time()}
        _write(data)
    return "sent"


def clear(uid):
    with lock:
        data = _read()
        if data.pop(uid, None) is not None:
            _write(data)


NOTIFY = None  # diisi bot: perbarui tombol pada pesan pengaju


def approve(uid, secs, name=""):
    """secs=0 berarti permanen. False jika pengajuan sudah diproses."""
    with lock:
        item = pending().get(uid)
        if not item:
            return False
        with admin.lock:  # waktu disimpan dulu, agar akses tidak terbuka tanpa batas
            data = admin.users()
            admin.set_expiry(uid, time.time() + secs if secs else None)
            data[uid] = admin.clean_name(name) or data.get(uid) or admin.unique_name(item["name"], uid)
            admin.save(data)
        clear(uid)
    return True


def deny(uid):
    with lock:
        if uid not in pending():
            return False
        reject(uid)
    if NOTIFY:
        NOTIFY(uid)
    return True


def reject(uid):
    with lock:
        data = _read()
        data[uid] = {"rejected": time.time()}
        _write(data)
