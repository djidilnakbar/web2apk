"""Panel admin di dalam chat Telegram. Hanya owner, tanpa tautan web."""
import html
import time

from . import admin

PAGE = 8
PENDING = {}  # isian yang sedang ditunggu dari owner: (jenis, id)
UNIT_HELP = "<code>30 detik</code>  ·  <code>15 menit</code>  ·  <code>3 jam</code>\n<code>14 hari</code>  ·  <code>2 minggu</code>  ·  <code>1 bulan</code>"
QUICK = (("1 hari", 86400), ("7 hari", 604800), ("30 hari", 2592000))


def b(text, data):
    return {"text": text, "callback_data": "a:" + data}


BACK = [b("‹ Beranda", "home")]
CANCEL = [BACK]


def head(title, body="", note=""):
    """Susunan seragam untuk semua layar panel."""
    text = f"◆ <b>WEB2APK</b>  ·  <i>Admin</i>\n━━━━━━━━━━━━━━━━━━\n<b>{title}</b>"
    if body:
        text += f"\n\n{body}"
    return text + (f"\n\n✓ <i>{note}</i>" if note else "")


def quote(*lines):
    return "<blockquote>" + "\n".join(lines) + "</blockquote>"


def home():
    users, marks = admin.users(), {}
    for uid in {*users, *admin.blocked()}:
        label = admin.status(uid)[1]
        key = "Diblokir" if label == "Diblokir" else "Habis" if label == "Waktu habis" else "Aktif"
        marks[key] = marks.get(key, 0) + 1
    text = head("RINGKASAN AKSES", quote(
        f"🟢  Aktif  ·  <b>{marks.get('Aktif', 0)}</b>",
        f"🟡  Masa habis  ·  <b>{marks.get('Habis', 0)}</b>",
        f"🔴  Diblokir  ·  <b>{marks.get('Diblokir', 0)}</b>")
        + "\nSilakan pilih menu di bawah ini.")
    return text, [[b("👥  Daftar Pengguna", "list:0")], [b("➕  Tambah Pengguna", "add")], [b("✕  Tutup Panel", "close")]]


def listing(page):
    users = {**admin.blocked(), **admin.users()}
    ids = sorted(users)
    last = max(0, (len(ids) - 1) // PAGE)
    page = min(max(page, 0), last)
    rows = [[b(f"{users[i] or i} · {admin.status(i)[1]}"[:60], f"user:{i}")] for i in ids[page * PAGE:(page + 1) * PAGE]]
    nav = ([b("‹ Sebelumnya", f"list:{page - 1}")] if page else []) + \
          ([b("Berikutnya ›", f"list:{page + 1}")] if page < last else [])
    text = head("DAFTAR PENGGUNA", quote(f"Total  ·  <b>{len(ids)}</b>", f"Halaman  ·  <b>{page + 1} dari {last + 1}</b>")
                + ("\nPilih pengguna untuk mengelola akses." if ids else "\nBelum ada pengguna terdaftar."))
    return text, rows + ([nav] if nav else []) + [BACK]


def card(uid, note=""):
    if uid not in admin.users() and uid not in admin.blocked():
        return listing(0)
    name = admin.users().get(uid) or admin.blocked().get(uid) or "Tanpa nama"
    until = admin.expiry().get(uid)
    lines = [f"Nama  ·  <b>{html.escape(name)}</b>", f"ID  ·  <code>{uid}</code>",
             f"Status  ·  <b>{admin.status(uid)[1]}</b>"]
    if until:
        lines.append(f"Berlaku hingga  ·  <b>{admin.date(until)}</b>")
    text = head("PROFIL PENGGUNA", quote(*lines), note)
    blocked = admin.is_blocked(uid)
    rows = [] if blocked else [
        [b("+" + t, f"add_time:{uid}:{s}") for t, s in QUICK],
        [b("−" + t, f"cut:{uid}:{s}") for t, s in QUICK],
        [b("⏱  Atur Waktu", f"custom:{uid}"), b("♾  Permanen", f"forever:{uid}")]]
    rows.append([b("✏️  Ubah Nama", f"rename:{uid}")])
    rows.append([b("🔓  Buka Blokir" if blocked else "⛔  Blokir", f"{'unblock' if blocked else 'block'}:{uid}"),
                 b("🗑  Hapus", f"ask:{uid}")])
    return text, rows + [[b("‹ Daftar", "list:0")] + BACK]


def grant(uid, seconds, name=""):
    """seconds=0 berarti permanen. Waktu disimpan dulu agar akses tidak terbuka tanpa batas."""
    with admin.lock:
        data = admin.users()
        admin.set_expiry(uid, time.time() + seconds if seconds else None)
        data[uid] = name[:40] or data.get(uid, "")
        admin.save(data)


def action(cmd, args):
    """Jalankan satu tombol; kembalikan (teks, tombol)."""
    PENDING.clear()
    if cmd == "list":
        return listing(int(args[0]))
    if cmd == "add":
        PENDING["step"] = ("add", "")
        return head("TAMBAH PENGGUNA", "Kirim <b>ID Telegram</b>, diikuti nama (opsional).\n" + quote("Contoh:  <code>123456789 Budi</code>")), CANCEL
    if not args or args[0] == admin.owner():
        return home()
    uid = args[0]
    if cmd == "new":
        if admin.is_blocked(uid):
            return card(uid, "ID ini diblokir")
        grant(uid, int(args[1]))
        return card(uid, "Akses diberikan")
    if uid not in admin.users() and uid not in admin.blocked():
        return listing(0)
    if cmd == "rename":
        PENDING["step"] = ("rename", uid)
        return (head("UBAH NAMA PENGGUNA", quote(f"ID  ·  <code>{uid}</code>") + "\nKirim nama baru, maksimal 40 karakter."),
                [[b("Batal", f"user:{uid}")]])
    if cmd == "custom":
        PENDING["step"] = ("time", uid)
        return head("ATUR MASA AKTIF", "Kirim durasi baru, dihitung mulai sekarang.\n" + quote(UNIT_HELP)), CANCEL
    if cmd == "ask":
        return head("KONFIRMASI PENGHAPUSAN", quote(f"ID  ·  <code>{uid}</code>") + "\nData akses pengguna ini akan dihapus."), [
            [b("🗑  Ya, Hapus", f"del:{uid}"), b("Batal", f"user:{uid}")]]
    note = ""
    with admin.lock:
        if cmd == "add_time":
            admin.extend(uid, int(args[1]))
            note = "Waktu ditambah"
        elif cmd == "cut":
            note = "Waktu dikurangi" if admin.reduce(uid, int(args[1])) else "Tidak ada sisa waktu"
        elif cmd == "forever":
            admin.set_expiry(uid, None)
            note = "Akses permanen"
        elif cmd == "block":
            admin.set_blocked(uid, admin.users().get(uid, ""))
            note = "Pengguna diblokir"
        elif cmd == "unblock":
            admin.set_blocked(uid)
            note = "Blokir dibuka"
        elif cmd == "del":
            data = admin.users()
            data.pop(uid, None)
            admin.save(data)
            admin.set_expiry(uid, None)
            admin.set_blocked(uid)
            return listing(0)
    return card(uid, note)


def typed(text):
    """Proses isian ketikan owner. None jika tidak sedang menunggu isian."""
    if "step" not in PENDING:
        return None
    kind, uid = PENDING["step"]
    if kind == "rename":
        if not admin.clean_name(text):
            return head("NAMA TIDAK VALID", "Kirim nama yang berisi huruf atau angka."), [[b("Batal", f"user:{uid}")]]
        if admin.name_taken(text, uid):
            return head("NAMA SUDAH ADA", "Nama tersebut telah dipakai pengguna lain. Kirim nama yang berbeda."), [[b("Batal", f"user:{uid}")]]
        PENDING.clear()
        return card(uid, "Nama diubah") if admin.rename(uid, text) else listing(0)
    parts = text.split(maxsplit=1)
    if kind == "add":
        uid = parts[0] if parts else ""
        if not (uid.isascii() and uid.isdigit() and 5 <= len(uid) <= 15) or uid == admin.owner():
            return head("ID TIDAK VALID", "Kirim 5–15 angka, selain ID owner."), CANCEL
        if admin.is_blocked(uid):
            PENDING.clear()
            return card(uid, "ID ini diblokir")
        if uid in admin.users():
            PENDING.clear()
            return card(uid, "ID sudah terdaftar")
        name = parts[1] if len(parts) > 1 else ""
        if admin.name_taken(name):
            return head("NAMA SUDAH ADA", "Nama tersebut telah dipakai. Kirim ulang <b>ID</b> dengan nama yang berbeda."), CANCEL
        PENDING.clear()
        PENDING["name"] = (uid, name)
        return (head("PILIH MASA AKTIF", quote(f"ID  ·  <code>{uid}</code>")),
                [[b(t, f"new:{uid}:{s}") for t, s in QUICK], [b("Permanen", f"new:{uid}:0")], BACK])
    seconds = admin.seconds(parts[0], parts[1].lower().strip()) if len(parts) == 2 else 0
    if not seconds:
        return head("FORMAT BELUM SESUAI", quote("Contoh:  <code>14 hari</code>")), CANCEL
    PENDING.clear()
    with admin.lock:
        admin.set_expiry(uid, time.time() + seconds)
    return card(uid, "Waktu diatur")


def press(data):
    cmd, *args = data.split(":")[1:]
    name = PENDING.get("name")
    result = home() if cmd == "home" else action(cmd, args)
    if cmd == "new" and name and name[0] == args[0] and name[1] and args[0] in admin.users():
        grant(args[0], int(args[1]), name[1])
        result = card(args[0], "Akses diberikan")
    if cmd == "home":
        PENDING.clear()
    return result
