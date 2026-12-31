"""Panel admin lokal. Hanya bisa dibuka di HP ini, tidak ikut ke terowongan internet."""
import base64, gzip, hashlib, contextlib, html, json, os, re, signal, sys, threading, time, urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import server

try:
    import termios
except ImportError:  # di luar Linux/Android
    termios = None

PORT = 0  # diisi acak saat panel dijalankan
FILE = server.DATA / "users.json"
lock = threading.Lock()
SERVICE = None  # diisi bot: SERVICE.get(), SERVICE.set(status)
# status: (label, keterangan, judul konfirmasi)
STATES = {"open": ("Aktif", "Semua pengguna terdaftar dilayani.", "Aktifkan layanan?"),
          "maintenance": ("Maintenance", "Pemeliharaan sementara. Akses pengguna dikunci.", "Mulai maintenance?"),
          "closed": ("Ditutup", "Tidak menerima permintaan. Akses pengguna dikunci.", "Tutup layanan?")}
SETTINGS = None  # diisi bot: SETTINGS.owner(), SETTINGS.masked(), SETTINGS.apply(token, owner)


def users():
    try:
        return json.loads(FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


UNITS = {"detik": 1, "menit": 60, "jam": 3600, "hari": 86400, "minggu": 604800, "bulan": 2592000}  # 1 bulan = 30 hari


def expiry():
    """Batas masa aktif tiap pengguna. Yang tidak tercatat berarti permanen."""
    try:
        return json.loads(FILE.with_name("expiry.json").read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}


def set_expiry(uid, until):
    """until=None berarti permanen."""
    data = expiry()
    data.pop(uid, None)
    if until is not None:
        data[uid] = int(until)
    FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = FILE.with_name("expiry.tmp")
    tmp.write_text(json.dumps(data), encoding="utf-8")
    tmp.replace(FILE.with_name("expiry.json"))


def owner():
    return SETTINGS.owner() if SETTINGS else ""


def blocked():
    """ID yang diblokir beserta catatan nama."""
    try:
        return json.loads(FILE.with_name("blocked.json").read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}


def is_blocked(uid):
    if uid and uid == owner():
        return False  # owner tidak bisa diblokir
    try:
        return uid in blocked()
    except (OSError, ValueError):
        return True  # berkas rusak: akses ditahan, bukan dibuka


def set_blocked(uid, name=None):
    """name=None membuka blokir."""
    data = blocked()
    data.pop(uid, None)
    if name is not None:
        data[uid] = name[:40]
    FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = FILE.with_name("blocked.tmp")
    tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
    tmp.replace(FILE.with_name("blocked.json"))


def clean_name(name):
    """Buang karakter tak terlihat dan spasi berlebih; maksimal 40 karakter."""
    text = "".join(c if c.isprintable() else " " for c in name)
    return " ".join(text.split())[:40].strip()


NAME_TAKEN = "Nama sudah ada. Gunakan nama lain"
ID_TAKEN = "ID sudah terdaftar"


def name_taken(name, skip=""):
    """True jika nama sudah dipakai pengguna lain; huruf besar/kecil dibedakan, spasi ganda diabaikan."""
    key = clean_name(name)
    everyone = {**blocked(), **users()}
    return bool(key) and any(clean_name(n) == key for u, n in everyone.items() if u != skip)


def unique_name(name, skip=""):
    """Nama yang belum dipakai: "Budi", "Budi (2)", dan seterusnya."""
    name = clean_name(name)
    result, number = name, 1
    while name_taken(result, skip):
        number += 1
        tail = f" ({number})"
        result = name[:40 - len(tail)].strip() + tail
    return result


def rename(uid, name):
    """Ganti nama pengguna terdaftar atau terblokir. Akses dan masa aktif tidak berubah."""
    name = clean_name(name)
    if not name or uid == owner():
        return False
    with lock:
        data, banned = users(), blocked()
        if uid not in data and uid not in banned or name_taken(name, uid):
            return False
        if uid in data:
            data[uid] = name
            save(data)
        if uid in banned:
            set_blocked(uid, name)
    return True


def expired(uid):
    if uid and uid == owner():
        return False  # owner selalu permanen
    try:
        until = expiry().get(uid)
    except (OSError, ValueError):
        return True  # berkas rusak: akses ditahan, bukan dibuka
    return until is not None and until <= time.time()


def seconds(amount, unit):
    """Lama waktu dalam detik, atau 0 jika isian tidak valid."""
    if not re.fullmatch(r"[0-9]{1,4}", amount) or unit not in UNITS:
        return 0
    return int(amount) * UNITS[unit]


def extend(uid, extra):
    """Masih aktif: ditambahkan ke sisa waktu. Habis atau permanen: dihitung dari sekarang."""
    set_expiry(uid, max(expiry().get(uid) or 0, time.time()) + extra)


def reduce(uid, less):
    """Kurangi sisa waktu. False jika permanen atau sudah habis. Paling rendah: habis sekarang."""
    until, now = expiry().get(uid), time.time()
    if until is None or until <= now:
        return False
    set_expiry(uid, max(until - less, now))
    return True


def date(stamp):
    return time.strftime("%d-%m-%Y, %H:%M", time.localtime(stamp))


def remaining(left):
    minutes = max(1, int(-(-left // 60)))
    days, rest = divmod(minutes, 1440)
    hours, minutes = divmod(rest, 60)
    parts = [(days, "hari"), (hours, "jam"), (minutes, "menit")]
    return " ".join(f"{n} {u}" for n, u in parts if n) if days == 0 else f"{days} hari {hours} jam"


def status(uid):
    """(kelas warna, teks ringkas)"""
    if uid and uid == owner():
        return "warn", "Owner"
    if is_blocked(uid):
        return "bad", "Diblokir"
    until = expiry().get(uid)
    if until is None:
        return "ok", "Permanen"
    left = until - time.time()
    if left <= 0:
        return "bad", "Waktu habis"
    return ("warn" if left < 86400 else "ok"), "Sisa " + remaining(left)


def save(data):
    FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
    tmp.replace(FILE)


STYLE = """:root{color-scheme:light;--bg:#fff;--card:#fff;--field:#fff;--line:#111;--text:#111;--mute:#4a4a4a;
--gold:#c4121a;--grad:linear-gradient(110deg,#d4141e,#c4121a);--ok:#0f6b35;--bad:#c4121a}
*{box-sizing:border-box;margin:0;padding:0}
body{background:var(--bg);color:var(--text);font:15px/1.5 system-ui,-apple-system,"Segoe UI",sans-serif;-webkit-tap-highlight-color:transparent}
main{max-width:460px;margin:auto;padding:22px 16px calc(108px + env(safe-area-inset-bottom))}
svg{width:20px;height:20px;fill:none;stroke:currentColor;stroke-width:1.8;stroke-linecap:round;stroke-linejoin:round;flex:none}
header{display:flex;align-items:center;gap:14px}
.logo{display:grid;place-items:center;width:52px;height:52px;border-radius:16px;background:#ececec;border:1px solid var(--line);color:var(--gold)}
.logo svg{width:27px;height:27px}
h1{font-size:21px;line-height:1.25}header p{font-size:13px;color:var(--mute)}
.pill{margin-left:auto;display:flex;align-items:center;gap:7px;border:1px solid var(--line);border-radius:99px;padding:5px 12px;font-size:12px;color:var(--gold)}
.pill i{width:7px;height:7px;border-radius:50%;background:var(--ok)}
.pill.maintenance i{background:#b26a00}.pill.closed i{background:var(--bad)}
.svc summary{display:flex;align-items:center;gap:10px;min-height:44px;cursor:pointer;list-style:none}
.svc summary::-webkit-details-marker{display:none}.svc summary h2{margin:0;white-space:nowrap;font-size:18px}
@media (max-width:360px){.svc summary h2{font-size:15px}.svc summary h2 svg{display:none}}
.svc .now{margin-left:auto;font-size:12px;font-weight:700;border:2px solid #111;border-radius:4px;padding:2px 8px}
.svc summary i{flex:none;width:9px;height:9px;border:solid #111;border-width:0 2.5px 2.5px 0;rotate:45deg;transition:rotate .2s}
.svc[open] summary i{rotate:225deg}.svc form{margin-top:16px}
body .namebtn{display:flex;align-items:center;justify-content:flex-start;gap:8px;width:auto;max-width:100%;min-height:36px;padding:0;background:none;border:0;box-shadow:none;border-radius:4px;color:var(--text);font:inherit;text-align:left}
.namebtn b{min-width:0}.namebtn svg{flex:none;width:17px;height:17px;color:#c4121a}
.modal{position:fixed;inset:0;z-index:90;display:flex;overflow-y:auto;padding:24px;background:#000a;animation:fade .18s ease-out}
.modal .box{margin:auto}
.modal label{text-align:left;margin-bottom:20px}
body .modal .two button{min-width:0;height:52px;padding:0 6px}
body .modal .two .save{background:#0f6b35;color:#fff}
body .modal .two .save:disabled{opacity:.4;cursor:not-allowed;translate:none}
html:has(.modal:not([hidden]),.ask){overflow:hidden}
body:has(>.ask) .modal{visibility:hidden}
.svc summary:focus-visible{outline:2px solid #c4121a;outline-offset:4px}
@media (prefers-reduced-motion:reduce){.svc summary i{transition:none}}
.opts{border:0;margin-bottom:12px;min-width:0}
.opt{display:flex;align-items:center;gap:12px;margin-bottom:10px;padding:12px 14px;border:2px solid #111;border-radius:6px;color:var(--text);cursor:pointer}
.opt input{flex:none;width:20px;height:20px;padding:0;accent-color:#c4121a}
.opt b{display:block;font-size:15px}.opt small{display:block;font-size:12px;color:var(--mute)}
.opt:has(:checked){background:#fff3a8;box-shadow:3px 3px 0 #111}.opt:has(:focus-visible){outline:2px solid #c4121a;outline-offset:2px}
.bar{height:3px;border-radius:3px;background:var(--grad);margin:18px 0}
.card{background:var(--card);border:1px solid var(--line);border-radius:18px;padding:20px;margin-bottom:14px}
h2{display:flex;align-items:center;gap:9px;font-size:12px;letter-spacing:2px;text-transform:uppercase;color:var(--gold);margin-bottom:16px}
.stats{display:grid;grid-template-columns:1fr 1fr;gap:12px;margin-bottom:14px}
.stat{background:var(--card);border:1px solid var(--line);border-radius:18px;padding:16px}
.stat svg{color:var(--gold)}.stat b{display:block;font-size:28px;margin-top:8px;line-height:1.1}.stat span{font-size:12px;color:var(--mute)}
label{display:block;font-size:13px;color:var(--mute);margin-bottom:14px}
.field{display:flex;align-items:center;gap:10px;margin-top:6px;padding:0 14px;background:var(--field);border:1px solid var(--line);border-radius:12px;color:var(--mute)}
.field:focus-within{border-color:var(--gold);color:var(--gold)}
input{flex:1;min-width:0;background:none;border:0;outline:0;color:var(--text);font:inherit;padding:14px 0}
button{display:flex;align-items:center;justify-content:center;gap:9px;width:100%;padding:14px;border:0;border-radius:12px;font:700 15px system-ui,sans-serif;cursor:pointer;background:var(--grad);color:#ffffff}
button:active{transform:scale(.985)}button:focus-visible{outline:2px solid var(--text);outline-offset:2px}
.user{display:flex;align-items:center;gap:12px;padding:13px 0;border-top:1px solid var(--line)}
.ava{display:grid;place-items:center;width:42px;height:42px;border-radius:13px;background:#ececec;color:var(--gold);font-weight:700;flex:none}
.who{flex:1;min-width:0}.who b{display:block;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.who small{color:var(--mute);font-size:12px;font-variant-numeric:tabular-nums}
.del{width:40px;height:40px;padding:0;flex:none;background:none;border:1px solid #c4121a;color:var(--bad)}
.open{display:flex;align-items:center;gap:12px;flex:1;min-width:0;color:inherit;text-decoration:none}
.go{color:var(--mute);font-size:22px}.user.solo{border:0;padding-top:0}
.del.arm:not(.all){width:auto}.del.arm{padding:0 12px;background:var(--bad);color:#ffffff;font-size:13px}
.note{display:flex;align-items:center;gap:10px;border-radius:12px;padding:12px 14px;margin-bottom:14px;font-size:14px;border:1px solid}
.note.ok{color:var(--ok);background:#eefaf1;border-color:#0f6b35}.note.bad{color:var(--bad);background:#fff0f0;border-color:#c4121a}
.empty{text-align:center;color:var(--mute);padding:22px 0;border-top:1px solid var(--line);font-size:14px}
nav{position:fixed;left:0;right:0;bottom:0;background:#fff;border-top:1px solid var(--line);padding:8px 8px calc(8px + env(safe-area-inset-bottom))}
nav div{display:grid;grid-template-columns:repeat(3,1fr);max-width:460px;margin:auto}
nav a{display:flex;flex-direction:column;align-items:center;gap:4px;padding:7px 0;border-radius:12px;color:var(--mute);text-decoration:none;font-size:11px;font-weight:600}
nav a svg{width:22px;height:22px}nav a[aria-current]{color:var(--gold);background:#ececec}
.link{display:flex;align-items:center;justify-content:space-between;color:var(--gold);text-decoration:none;font-size:13px;font-weight:600;padding-top:14px;border-top:1px solid var(--line)}
.info{display:flex;justify-content:space-between;gap:14px;padding:13px 0;border-top:1px solid var(--line);font-size:14px}
.info{align-items:center}.info span{color:var(--mute);white-space:nowrap}.info b{min-width:0;font-variant-numeric:tabular-nums;font-weight:600;text-align:right;overflow-wrap:anywhere}
input::placeholder{color:#4a4a4a}
[hidden]{display:none!important}
a.logo{text-decoration:none;-webkit-tap-highlight-color:transparent}
.close{margin-left:auto;display:grid;place-items:center;width:40px;height:40px;border-radius:12px;border:1px solid var(--line);color:var(--mute);-webkit-tap-highlight-color:transparent}
input[readonly]{caret-color:transparent}.field:has(input[readonly]){border-color:var(--line);color:var(--mute)}
#ubah.save{background:linear-gradient(110deg,#0f6b35,#0f6b35);color:#06180e}
#ubah.cancel{background:rgba(240,138,149,.1);border:1px solid rgba(240,138,149,.5);color:#c4121a}
.note{position:fixed;top:calc(10px + env(safe-area-inset-top,0px));left:50%;right:auto;transform:translateX(-50%);width:max-content;max-width:calc(100% - 32px);margin:0;z-index:99;display:flex;align-items:center;justify-content:center;gap:6px;padding:7px 13px;border-radius:99px;font:500 12px/1.35 system-ui,sans-serif;text-align:left;box-shadow:0 6px 18px #0009;animation:toast .18s ease-out}
.note svg{width:14px;height:14px}
@keyframes toast{from{opacity:0;translate:0 -6px}}
.who small.ok,.info b.ok{color:var(--ok)}.who small.warn,.info b.warn{color:var(--gold)}.who small.bad,.info b.bad{color:var(--bad)}
.who small.tag{display:block;font-weight:600}
.ghost{background:#ececec;border:1px solid var(--line);color:var(--gold);padding:12px 4px;font-size:13px}
.two{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:10px}
select{width:100%;margin-top:6px;padding:14px;background:var(--field);border:1px solid var(--line);border-radius:12px;color:var(--text);font:inherit}
.gap{margin-top:10px}.del.wide{width:100%;height:46px;margin-top:10px}
.hint{font-size:12px;color:var(--mute);margin-bottom:12px}
.danger{background:none;border:1px solid #c4121a;color:var(--bad)}.danger.wide{margin-top:10px}
.ask{position:fixed;inset:0;z-index:100;display:grid;place-items:center;padding:24px;background:rgba(4,6,12,.72);backdrop-filter:blur(4px);animation:fade .18s ease-out}
.box{width:100%;max-width:340px;background:var(--card);border:1px solid var(--line);border-radius:22px;padding:24px 20px 20px;text-align:center;box-shadow:0 24px 60px #000b;animation:pop .2s ease-out}
.box h3{font-size:18px;margin-bottom:6px}.box p{color:var(--mute);font-size:14px;margin-bottom:20px}
.box .two button{padding:13px}.box .no{background:#ececec;border:1px solid var(--line);color:var(--text)}
.box.risk .yes{background:var(--bad);color:#ffffff}
@keyframes fade{from{opacity:0}}@keyframes pop{from{opacity:0;transform:scale(.94)}}
.card form .ghost.gap{margin-top:0}
input:-webkit-autofill,input:-webkit-autofill:hover,input:-webkit-autofill:focus,input:-webkit-autofill:active,textarea:-webkit-autofill,textarea:-webkit-autofill:hover,textarea:-webkit-autofill:focus,textarea:-webkit-autofill:active,select:-webkit-autofill,select:-webkit-autofill:hover,select:-webkit-autofill:focus,select:-webkit-autofill:active{-webkit-text-fill-color:#111!important;-webkit-box-shadow:0 0 0 1000px #fff inset!important;caret-color:#111;transition:background-color 99999s ease-out,color 99999s ease-out}
select option{background:#fff;color:#111}
::selection{background:#c4121a59;color:#fff}
.pair{display:grid;grid-auto-flow:column;grid-auto-columns:minmax(0,1fr);gap:10px}.pair button{width:100%;min-width:0;height:50px;padding:12px 6px;gap:7px;font-size:14px;white-space:nowrap}
.pair button svg{width:18px;height:18px}.pair .danger{border:1px solid #c4121a}
.pair form{display:flex;min-width:0}
@media (max-width:340px){.pair button{font-size:12px;gap:4px;padding:12px 2px}.pair button svg{width:14px;height:14px}}.pair .ghost{border:1px solid #c4121a66}.pair.gap{margin-top:10px}
select:focus{outline:0;border-color:var(--gold)}
label.off .field{position:relative;border-color:#c4121a66;background:linear-gradient(110deg,#c4121a1f,#c4121a0a);color:var(--gold)}
label.off .field>svg:not(.inf),label.off input{visibility:hidden}
.field .inf{display:none;position:absolute;left:50%;top:50%;transform:translate(-50%,-50%);width:38px;height:38px;stroke-width:1.7}
label.off .field .inf{display:block}
label.off .field>svg:first-child{display:none}
label.off{pointer-events:none;user-select:none;-webkit-user-select:none;-webkit-touch-callout:none}
.badge{display:inline-block;min-width:18px;margin-left:5px;padding:0 5px;border-radius:99px;background:#c4121a;color:#fff;font-size:11px;font-style:normal;line-height:18px;text-align:center}
nav a{position:relative}nav .badge{position:absolute;top:2px;left:calc(50% + 8px);margin:0}
.seg{display:grid;grid-auto-flow:column;grid-auto-columns:minmax(0,1fr);gap:4px;padding:4px;margin-bottom:14px;background:var(--field);border:1px solid var(--line);border-radius:15px}
.seg a{display:flex;align-items:center;justify-content:center;gap:8px;min-height:44px;border-radius:11px;color:var(--mute);text-decoration:none;font-size:14px;font-weight:600}
.seg a svg{width:18px;height:18px}@media (max-width:430px){.seg a{gap:5px;font-size:13px}.seg a svg{display:none}}
.seg a[aria-current]{background:#ececec;color:var(--gold);box-shadow:inset 0 0 0 1px #c4121a4d}
.seg b{min-width:22px;padding:0 7px;border-radius:99px;background:var(--line);color:var(--text);font-size:11px;line-height:20px;text-align:center}
.seg a:focus-visible{outline:2px solid var(--text);outline-offset:1px}
#batal{background:rgba(240,138,149,.1);border:1px solid rgba(240,138,149,.5)}
.pair.acts button{font-size:13px;gap:5px;padding:12px 2px}.pair.acts button svg{width:16px;height:16px}
.pair.acts:has(#batal:not([hidden])) svg{display:none}
.unblock{background:rgba(95,201,138,.1);border:1px solid rgba(95,201,138,.5);color:var(--ok)}
.mini button{width:auto;min-height:38px;padding:8px 16px;gap:7px;border-radius:10px;font-size:13px}.mini button svg{width:15px;height:15px}
.user .mini{flex:none}.user .mini button{white-space:nowrap;padding:8px 13px}
.box.safe .yes{background:var(--ok);color:#06180e}"""

# Tema manga
STYLE += "".join((Path(__file__).with_name("ui") / n).read_text(encoding="utf-8") for n in ("font.css", "manga.css"))

SCRIPT = """const u=document.getElementById('ubah');if(u){
const f=document.getElementById('bot'),inputs=[...f.querySelectorAll('input:not([type=hidden])')],token=inputs[0];
const c=document.getElementById('batal');
const set=(text,type,look)=>{u.querySelector('span').textContent=text;u.type=type;u.className=look;c.hidden=type!=='submit'};
const lock=v=>inputs.forEach(i=>i.readOnly=v);
const changed=()=>inputs.some(i=>i.value!==i.defaultValue&&!(i===token&&!i.value));
token.addEventListener('focus',()=>{if(!token.readOnly&&token.value===token.defaultValue)token.select()});
f.addEventListener('input',()=>changed()?set('Simpan Perubahan','submit','save'):set('Batal Perubahan','button','cancel'));
const undo=()=>{f.reset();lock(true);document.activeElement.blur();set('Edit Perubahan','button','')};
c.addEventListener('click',undo);
u.addEventListener('click',e=>{if(u.type==='submit')return;e.preventDefault();
if(token.readOnly){lock(false);set('Batal Perubahan','button','cancel')}
else undo()})}
const bar=document.createElement('i');bar.style.cssText='position:fixed;left:0;top:0;height:3px;width:0;z-index:99;background:#d8b56a;transition:width .6s ease-out';document.body.append(bar);
const busy=()=>{bar.style.width='80%'};
document.addEventListener('click',e=>{const a=e.target.closest('a[href^="./"]');if(a&&!e.defaultPrevented)busy()});
addEventListener('submit',e=>{if(!e.defaultPrevented)busy()});
addEventListener('pageshow',()=>{bar.style.width='0'});
const t=document.querySelector('.note');if(t){setTimeout(()=>t.remove(),1700);
const q=new URL(location.href);if(q.searchParams.has('ok')){q.searchParams.delete('ok');history.replaceState(null,'',q)}}
document.addEventListener('click',e=>{const b=e.target.closest('.del');
if(!b||b.classList.contains('arm')||(b.form&&b.form.getAttribute('action')==='remove'))return;e.preventDefault();b.classList.add('arm');b.textContent=b.dataset.ask||'Hapus?';
const old=b.dataset.icon;setTimeout(()=>{b.classList.remove('arm');b.innerHTML=old},3000)});
document.querySelectorAll('.del').forEach(b=>b.dataset.icon=b.innerHTML);
const s=document.getElementById('cari');if(s)s.addEventListener('input',()=>{let n=0;
document.querySelectorAll('.user').forEach(r=>{r.hidden=!r.dataset.q.includes(s.value.toLowerCase());n+=!r.hidden});
document.getElementById('nihil').hidden=n>0})
history.scrollRestoration='manual';
const title=()=>document.querySelector('h1').textContent;
try{const k=JSON.parse(sessionStorage.getItem('pos'));sessionStorage.removeItem('pos');
if(k&&k.page===title())scrollTo({top:k.y,behavior:'instant'})}catch(e){}
const keep=()=>{try{sessionStorage.setItem('pos',JSON.stringify({page:title(),y:scrollY}))}catch(e){}};
document.querySelectorAll('select[name=unit]').forEach(sel=>{
const a=sel.form.elements.amount;let last=a.value;
const sync=()=>{const off=sel.value==='permanen';
if(off&&!a.disabled){last=a.value;a.value=''}else if(!off&&a.disabled)a.value=last;
a.disabled=off;a.closest('label').classList.toggle('off',off);
const add=sel.form.querySelector('button[value=add]'),sub=sel.form.querySelector('button[value=sub]'),set=document.querySelector('button[value=set]');
if(add)add.lastChild.textContent=off?'Jadikan permanen':'Tambah waktu';if(sub)sub.hidden=off;if(set&&sel.form.getAttribute('id')==='waktu')set.hidden=off};
sel.addEventListener('change',sync);addEventListener('pageshow',sync);sync()});
const clocks=[...document.querySelectorAll('b[data-until],small[data-until],i[data-until]')];
const two=n=>String(n).padStart(2,'0');let due=false;
function tick(){const now=Date.now()/1000;
clocks.forEach(el=>{if(el.dataset.done)return;const left=Math.ceil(el.dataset.until-now);
if(left<=0){el.dataset.done=1;el.textContent='Waktu habis';el.classList.remove('ok','warn');el.classList.add('bad');
if(el.tagName!=='SMALL')due=true;return}
const d=Math.floor(left/86400);el.textContent='Sisa '+(d?d+' hari ':'')+two(Math.floor(left%86400/3600))+':'+two(Math.floor(left%3600/60))+':'+two(left%60);
el.classList.toggle('warn',left<86400);el.classList.toggle('ok',left>=86400)});
if(due&&!document.querySelector('.ask,.modal:not([hidden])')&&!document.activeElement.matches('input,select')){due=false;keep();location.reload()}}
tick();setInterval(tick,250);document.addEventListener('visibilitychange',tick);
addEventListener('pageshow',e=>{if(e.persisted)location.reload()});
const clean=v=>v.trim().replace(/\\s+/g,' ');
const used=(f,k,v)=>{v=clean(v);return!!v&&JSON.parse(f.getAttribute('data-'+k+'s')||'[]').some(x=>clean(x)===v)};
const flag=(f,k)=>{const i=f.elements.namedItem(k),bad=used(f,k,i.value);f.querySelector('.warn-field[data-for='+k+']').hidden=!bad;i.setAttribute('aria-invalid',bad);return bad};
document.querySelectorAll('form[action=add]').forEach(f=>{const go=f.querySelector('button:not([type])');
const i=f.elements.namedItem('id'),box=f.querySelector('.warn-field[data-for=id]');let last='';
const found=()=>JSON.parse(f.getAttribute('data-ids')||'{}')[clean(i.value)];
const lockRest=on=>{const a=f.elements.namedItem('amount'),u=f.elements.namedItem('unit');
f.elements.namedItem('name').disabled=on;u.disabled=on;a.disabled=on||u.value==='permanen';
[f.elements.namedItem('name'),a,u].forEach(x=>x.closest('label').classList.toggle('locked',on))};
const check=()=>{const hit=found();lockRest(!!hit);f.querySelector('.idbox').classList.toggle('taken',!!hit);
const b=flag(f,'name')&&!hit;if(hit)f.querySelector('.warn-field[data-for=name]').hidden=true;box.hidden=!hit;box.classList.add('card-id');i.setAttribute('aria-invalid',!!hit);
if(hit){box.querySelector('span').replaceChildren(el('b',hit[2]==='Owner'?'Owner':hit[1]),el('small',hit[3]?'Sudah terdaftar \u00b7 '+hit[2]:'Akun Owner \u00b7 '+hit[2]));
if(last!==i.value)toast(hit[0])}
last=hit?i.value:'';go.disabled=b;go.classList.toggle('dup',!!hit)};
go.addEventListener('click',e=>{const hit=found();if(!hit)return;e.preventDefault();
const id=clean(i.value);document.activeElement.blur();document.querySelectorAll('.note').forEach(n=>n.remove());
ask(hit[0],'ID ini tidak dapat ditambahkan lagi.',true,()=>{if(!hit[3])return;const a=document.createElement('a');a.setAttribute('href','./?tab=user&uid='+encodeURIComponent(id));document.body.append(a);a.click();a.remove()},false,hit[3]?'Lihat data':'Mengerti');
const d=document.querySelector('.ask');d.classList.add('dupid');
const seal=el('i','!');seal.setAttribute('aria-hidden','true');d.querySelector('h3').before(seal);
const list=document.createElement('dl');[['Nama',hit[1]],['ID Telegram',id],['Status',hit[2]]].forEach(r=>{const row=document.createElement('div');row.append(el('dt',r[0]),el('dd',r[1]));list.append(row)});
d.querySelector('p').after(list);
const no=d.querySelector('.no');if(hit[3])no.textContent='Tutup';else no.hidden=true});
f.addEventListener('input',check);addEventListener('pageshow',check);check()});
function el(tag,text){const n=document.createElement(tag);n.textContent=text;return n}
function toast(title){document.querySelectorAll('.note').forEach(n=>n.remove());
const n=document.createElement('div');n.className='note bad';n.setAttribute('role','alert');
n.innerHTML='<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="M12 7.500v5.500M12 16.500h.01"/></svg>';
n.append(el('span',title));document.body.append(n);setTimeout(()=>n.remove(),1700)}
document.querySelectorAll('.namebtn').forEach(open=>{
const m=document.getElementById('ganti'),f=document.getElementById('nama'),i=f.elements.namedItem('name'),save=f.querySelector('.save');
const sync=()=>{const v=clean(i.value),bad=flag(f,'name');save.disabled=bad||!v||v===clean(i.defaultValue)};
const show=v=>{f.reset();sync();m.hidden=!v;open.setAttribute('aria-expanded',v);
if(v){i.focus();i.select()}else open.focus({preventScroll:true})};
open.addEventListener('click',()=>{
ask('Mau ganti nama?','Nama saat ini: "'+open.textContent.trim()+'".',false,()=>show(true),true,'Ya')});
f.querySelector('.cancel').addEventListener('click',()=>show(false));
m.addEventListener('click',e=>{if(e.target===m)show(false)});
document.addEventListener('keydown',e=>{if(e.key==='Escape'&&!m.hidden&&!document.querySelector('.ask'))show(false)});
i.addEventListener('input',sync);addEventListener('pageshow',sync);sync()});
const SIZE={detik:1,menit:60,jam:3600,hari:86400,minggu:604800,bulan:2592000};
function question(f,b){
if(f.getAttribute('action')==='approve'){const who=f.dataset.name;
if(b&&b.value==='deny')return['Tolak pengajuan?',who+' baru dapat mengajukan lagi setelah 24 jam.',true,false,'Tolak'];
const u=f.elements.unit.value,n=Number(f.elements.amount.value);
if(u!=='permanen'&&!n)return null;
return['Setujui akses?',who+' mendapat akses '+(u==='permanen'?'permanen':'selama '+n+' '+u)+'.',false,true,'Setujui']}
if(f.getAttribute('action')==='rename'){const i=f.elements.namedItem('name');
return['Simpan nama baru?','"'+(clean(i.defaultValue)||'Tanpa nama')+'" akan diganti menjadi "'+clean(i.value)+'".',false,true,'Simpan']}
if(f.getAttribute('action')==='mode'){const r=f.querySelector('input:checked');if(!r||r.defaultChecked)return null;
return[r.dataset.ask,r.value==='open'?'Semua pengguna terdaftar kembali dilayani.':'Semua pengguna selain Owner tidak bisa memakai layanan.',r.value!=='open',r.value==='open']}
if(f.getAttribute('action')==='remove')return['Hapus pengguna ini?',f.hasAttribute('data-blocked')?'Data pengguna dan status blokirnya akan dihapus permanen.':'Akses akan dicabut dan data pengguna dihapus permanen.',true,false,'Hapus'];
if(f.getAttribute('action')==='block')return['Blokir ID ini?','ID ini tidak bisa memakai bot sampai blokirnya dibuka.',true];
if(f.getAttribute('action')==='unblock')return['Buka blokir ID ini?','ID ini tidak lagi diblokir.',false,true];
if(f.elements.unit&&f.elements.unit.value==='permanen')return['Jadikan permanen?','Akses pengguna tidak akan dibatasi waktu.',false];
if(f.elements.do&&f.elements.do.value==='end')return['Akhiri akses?','Pengguna tidak bisa memakai bot sampai diberi waktu lagi.',true];
if(f.elements.do&&f.elements.do.value==='forever')return['Jadikan permanen?','Akses pengguna tidak akan dibatasi waktu.',false];
const less=b.name==='less'||b.value==='sub',quick=b.name==='less'||b.name==='quick';
const n=Number(quick?b.value:f.elements.amount.value),unit=quick?'hari':f.elements.unit.value;
if(!n)return null;
if(b.value==='set')return['Atur waktu?','Sisa waktu akan diganti menjadi '+n+' '+unit+', dihitung mulai sekarang.',false];
const over=less&&n*SIZE[unit]>=(Number(f.dataset.until)-Date.now()/1000);
return[less?'Kurangi waktu?':'Tambah waktu?',n+' '+unit+(less?' akan dikurangi.':' akan ditambahkan.')+(over?' Sisa waktu habis dan akses langsung berakhir.':''),less]}
function applied(f){const name=clean(f.elements.namedItem('name').value),open=document.querySelector('.namebtn');
f.closest('.modal').hidden=true;document.activeElement.blur();if(!open)return;
open.setAttribute('aria-expanded',false);open.querySelector('b').textContent=name;
open.closest('.user').querySelector('.ava').textContent=Array.from(name)[0].toUpperCase()}
function ask(title,text,risk,ok,safe,label){
const d=document.createElement('div');d.className='ask';d.setAttribute('role','dialog');d.setAttribute('aria-modal','true');
d.innerHTML='<div class="box'+(risk?' risk':safe?' safe':'')+'"><h3></h3><p></p><div class="two"><button type="button" class="no">Batal</button><button type="button" class="yes">Oke</button></div></div>';
if(label)d.querySelector('.yes').textContent=label;
d.querySelector('h3').textContent=title;d.querySelector('p').textContent=text;
const close=()=>{d.remove();removeEventListener('keydown',esc)},esc=e=>{if(e.key==='Escape')close()};
d.addEventListener('click',e=>{if(e.target===d||e.target.closest('.no'))close();else if(e.target.closest('.yes')){close();ok()}});
addEventListener('keydown',esc);document.body.append(d);d.querySelector('.no').focus({preventScroll:true})}
let agreed=false;
document.addEventListener('submit',e=>{const f=e.target,b=e.submitter;
if(!agreed&&['mode','time','block','unblock','remove','rename','approve'].includes(f.getAttribute('action'))){const q=question(f,b);
if(q){e.preventDefault();document.activeElement.blur();ask(q[0],q[1],q[2],()=>{agreed=true;f.requestSubmit(b||undefined);agreed=false;if(f.getAttribute('action')==='rename')applied(f)},q[3],q[4]);return}}
keep()})"""

NAV = """(function(){
let undo=[];
function boot(){
const d=document,add=d.addEventListener,wadd=window.addEventListener,every=window.setInterval;
const hook=(t,o)=>(e,f,x)=>{o.call(t,e,f,x);undo.push(()=>t.removeEventListener(e,f,x))};
d.addEventListener=hook(d,add);window.addEventListener=hook(window,wadd);
window.setInterval=(f,ms)=>{const id=every(f,ms);undo.push(()=>clearInterval(id));return id};
try{page()}finally{delete d.addEventListener;window.addEventListener=wadd;window.setInterval=every}}
const cache=new Map();let turn=0;
const url=h=>new URL(h,location.href).href.split('#')[0];
async function get(u,opt){const r=await fetch(u,Object.assign({cache:'no-store'},opt));
if(r.status===403){location.reload();throw 0}
const doc=new DOMParser().parseFromString(await r.text(),'text/html'),m=doc.querySelector('main');
if(!m)throw 0;return{html:m.innerHTML,url:r.url,at:Date.now()}}
function paint(html){undo.forEach(f=>f());undo=[];
document.querySelectorAll('.ask,body>i').forEach(e=>e.remove());
document.querySelector('main').innerHTML=html;boot()}
async function go(href,push){const u=url(href),n=++turn,hit=cache.get(u);
if(push)history.pushState(null,'',u);
const fresh=hit&&Date.now()-hit.at<30000;
if(fresh){paint(hit.html);scrollTo(0,0)}
try{const p=await get(u);cache.set(u,p);if(n!==turn)return;
const typing=document.activeElement&&document.activeElement.matches('input,select');
if(!fresh){paint(p.html);scrollTo(0,0)}else if(p.html!==hit.html&&!typing&&!document.querySelector('main details[open],main .modal:not([hidden]),.ask'))paint(p.html)}
catch(e){if(e!==0)location.href=u}}
function warm(){['./?tab=home','./?tab=users','./?tab=add','./?tab=account'].forEach(h=>get(url(h)).then(p=>cache.set(url(h),p)).catch(()=>{}))}
window.addEventListener('click',e=>{const a=e.target.closest('a[href^="./"]');
if(!a||e.defaultPrevented)return;e.preventDefault();go(a.getAttribute('href'),true)});
let sending=false;
window.addEventListener('submit',async e=>{if(e.defaultPrevented)return;e.preventDefault();
if(sending)return;sending=true;const f=e.target,b=e.submitter,body=new URLSearchParams(new FormData(f));
if(b&&b.name)body.append(b.name,b.value);const n=++turn;cache.clear();
try{const p=await get(url(f.getAttribute('action')),{method:'POST',body});
if(n===turn){if(p.url.includes('?'))history.replaceState(null,'',p.url);paint(p.html);warm()}}
catch(x){if(x!==0)location.reload()}finally{sending=false}});
window.addEventListener('popstate',()=>go(location.href,false));
const mark=h=>(h.match(/data-req="([^"]*)"/)||[])[1];
const busy=()=>document.hidden||sending||document.querySelector('.ask,main details[open],main .modal:not([hidden])')||
document.activeElement.matches('input,select')||[...document.querySelectorAll('main input:not([type=hidden])')].some(i=>i.value!==i.defaultValue)||
[...document.querySelectorAll('main select')].some(s=>s.selectedIndex>=0&&!s.options[s.selectedIndex].defaultSelected);
setInterval(async()=>{if(busy())return;const n=turn,u=location.href;
try{const p=await get(u);if(n!==turn||busy())return;
if(mark(p.html)!==mark(document.querySelector('main').innerHTML)){cache.clear();const y=scrollY;paint(p.html);scrollTo(0,y)}}catch(e){}},5000);
boot();warm()})()"""


ICONS = {
    "edit": '<path d="M4 20h4L19 9l-4-4L4 16zM13.5 6.5l4 4"/>',
    "ban": '<circle cx="12" cy="12" r="9"/><path d="m5.7 5.7 12.6 12.6"/>',
    "minus": '<circle cx="12" cy="12" r="9"/><path d="M8 12h8"/>',
    "clock": '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3.500 2"/>',
    "home": '<path d="m3 11 9-7.5 9 7.5M5.5 9.5V20h13V9.5M10 20v-6h4v6"/>',
    "shield": '<path d="M12 2.5 20 7v10l-8 4.5L4 17V7z"/><path d="m8.5 12 2.5 2.5 4.5-5"/>',
    "users": '<circle cx="9" cy="8" r="3.5"/><path d="M2.5 20c.5-3.7 3-5.5 6.5-5.5s6 1.8 6.5 5.5M16 4.8a3.5 3.5 0 0 1 0 6.4M18 14.8c2 .7 3.2 2.4 3.5 5.2"/>',
    "user": '<circle cx="12" cy="8" r="4"/><path d="M4 21c.7-4 3.7-6 8-6s7.3 2 8 6"/>',
    "add": '<circle cx="10" cy="8" r="4"/><path d="M3 21c.6-4 3.2-6 7-6 1.6 0 3 .4 4.200 1.1M18 14v6M15 17h6"/>',
    "id": '<rect x="3" y="5" width="18" height="14" rx="2.5"/><path d="M7 10h4M7 14h7M16 10h1"/>',
    "search": '<circle cx="11" cy="11" r="6.500"/><path d="m16 16 4.500 4.500"/>',
    "trash": '<path d="M4 7h16M9 7V4h6v3M6.500 7l1 13h9l1-13M10 11v5M14 11v5"/>',
    "ok": '<circle cx="12" cy="12" r="9"/><path d="m8 12.500 2.700 2.700L16 9.500"/>',
    "bad": '<circle cx="12" cy="12" r="9"/><path d="M12 7.500v5.500M12 16.500v.01"/>',
}
TABS = {"home": ("Beranda", "home"), "users": ("Pengguna", "users"), "account": ("Info", "user")}
VIEWS = (*TABS, "add", "req")  # "add" dan "req" adalah sub-tab di dalam Pengguna
NOTES = {"add": "Akses berhasil diberikan", "remove": "Pengguna berhasil dihapus",
         "settings": "Pengaturan bot berhasil disimpan", "time": "Masa aktif berhasil diperbarui",
         "plus": "Waktu berhasil ditambahkan", "minus": "Waktu berhasil dikurangi", "end": "Akses berhasil diakhiri",
         "set": "Sisa waktu berhasil diatur",
         "mode": "Status layanan berhasil diperbarui",
         "rename": "Nama pengguna berhasil diubah",
         "approve": "Pengajuan berhasil disetujui", "deny": "Pengajuan berhasil ditolak",
         "block": "Pengguna berhasil diblokir", "unblock": "Blokir berhasil dibuka"}


def icon(name):
    return f'<svg viewBox="0 0 24 24" aria-hidden="true">{ICONS[name]}</svg>'


def note(msg, kind="bad"):
    return f'<div class="note {kind}" role="status">{icon(kind)}<span>{msg}</span></div>' if msg else ""


def field(label, ico, attrs, extra=""):
    return f'<label>{label}<span class="field">{icon(ico)}<input autocomplete="off" {attrs}>{extra}</span></label>'


CSS_VER = hashlib.sha1(STYLE.encode()).hexdigest()[:8]  # berubah jika gaya berubah


def page(body):
    return ('<!DOCTYPE html><html lang="id"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1,interactive-widget=resizes-content">'
            '<meta name="theme-color" content="#111111"><title>Admin Web2Apk</title>'
            f'<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Patrick+Hand&display=swap"><link rel="stylesheet" href="panel.css?v={CSS_VER}"></head><body><main>{body}</main><script>function page(){{\n{SCRIPT}\n}}\n{NAV}</script></body></html>').encode()


def unit_select(selected="hari", permanent=False):
    options = (["permanen"] if permanent else []) + list(UNITS)
    items = "".join(f'<option value="{u}"{" selected" if u == selected else ""}>{u.title()}</option>' for u in options)
    return f'<label>Satuan<select name="unit">{items}</select></label>'


INF = '<svg class="inf" viewBox="0 0 24 24" role="img" aria-label="Tanpa batas"><path d="M12 12c-2-2.7-3.5-4-5.5-4a4 4 0 0 0 0 8c2 0 3.5-1.3 5.5-4s3.5-4 5.5-4a4 4 0 0 1 0 8c-2 0-3.5-1.3-5.5-4z"/></svg>'


def service_card():
    """Pengatur status layanan di tab Info, bisa dibuka-tutup."""
    now = SERVICE.get()
    options = "".join(
        f'<label class="opt"><input type="radio" name="state" value="{key}" data-ask="{ask}"'
        + (" checked" if key == now else "")
        + f'><span><b>{label}</b><small>{hint}</small></span></label>'
        for key, (label, hint, ask) in STATES.items())
    return (f'<details class="card svc"><summary><h2>{icon("shield")}Status layanan</h2>'
            f'<span class="now">{STATES[now][0]}</span><i aria-hidden="true"></i></summary>'
            '<form method="post" action="mode">'
            f'<fieldset class="opts" aria-label="Pilih status layanan">{options}</fieldset>'
            '<p class="hint">Menu pengguna berganti otomatis. Owner tetap dapat mengakses.</p>'
            f'<button>{icon("ok")}Terapkan status</button></form></details>')


def taken(values):
    return html.escape(json.dumps(list(values)))


def id_map(everyone, boss, banned):
    """ID yang tidak bisa ditambahkan: {id: [judul, nama, status, bisa_dibuka]}."""
    found = {uid: ["ID sudah terdaftar", name or "Tanpa nama",
                   "Diblokir" if uid in banned else status(uid)[1], True]
             for uid, name in everyone.items()}
    if boss:
        found[boss] = ["ID milik Owner", "Owner", "Akses permanen", False]
    return html.escape(json.dumps(found))


def warning(key, text):
    return f'<p class="warn-field" data-for="{key}" role="alert" hidden>{icon("bad")}<span>{text}</span></p>'


def name_form(uid, name):
    """Jendela ganti nama di tengah layar. Simpan aktif hanya jika nama berubah."""
    return ('<div id="ganti" class="modal" role="dialog" aria-modal="true" aria-labelledby="judul-ganti" hidden>'
            f'<form id="nama" class="box" method="post" action="rename" data-names="{taken(n for u, n in {**blocked(), **users()}.items() if u != uid and n)}">'
            '<h3 id="judul-ganti">Ganti nama</h3><p>Maksimal 40 karakter.</p>'
            f'<input type="hidden" name="id" value="{html.escape(uid)}">'
            + field("Nama pengguna", "user", f'name="name" maxlength="40" required autocomplete="off" enterkeyhint="done" placeholder="Ketik nama baru" value="{html.escape(name)}"')
            + warning("name", NAME_TAKEN)
            + '<div class="two"><button type="button" class="no cancel">Batal</button>'
            '<button class="save" disabled>Simpan</button></div></form></div>')


def time_card(uid):
    until = expiry().get(uid)
    kind, text = status(uid)
    end = "Tidak dibatasi" if until is None else date(until)
    hidden = f'<input type="hidden" name="id" value="{uid}">'
    left = until - time.time() if until is not None else 0
    running = left > 0  # hanya waktu yang masih berjalan yang bisa dikurangi
    hint = ("Tambah atau kurangi dari sisa masa aktif." if running else
            "Pengguna permanen. Menambah waktu akan memberi batas, dihitung mulai sekarang." if until is None else
            "Waktu sudah habis. Waktu baru dihitung mulai sekarang.")
    take = ('<button class="danger" name="do" value="sub">'
            f'{icon("minus")}Kurangi waktu</button>') if running else ""
    stop = (f'<form method="post" action="time">{hidden}<input type="hidden" name="do" value="end">'
            f'<button class="danger">{icon("bad")}Akhiri akses</button></form>'
            if kind != "bad" else "")
    return (f'<section class="card"><h2>{icon("clock")}Masa aktif</h2>'
            f'<div class="info"><span>Status</span><b class="{kind}"{live(uid)}>{text}</b></div>'
            f'<div class="info"><span>Berakhir</span><b>{end}</b></div></section>'
            f'<section class="card"><h2>{icon("clock")}Atur waktu</h2><p class="hint">{hint}</p>'
            f'<form id="waktu" method="post" action="time" data-until="{int(until or 0)}">{hidden}<div class="two">'
            + field("Jumlah", "clock", 'name="amount" inputmode="numeric" pattern="[0-9]{1,4}" placeholder="0" required', INF)
            + unit_select(permanent=until is not None) + f'</div><div class="pair"><button name="do" value="add">{icon("add")}Tambah waktu</button>{take}</div></form><div class="pair gap">'
            f'<button class="ghost" form="waktu" name="do" value="set">{icon("clock")}Atur waktu</button>{stop}</div></section>')


def live(uid):
    """Atribut agar hitung mundur berjalan sendiri di halaman."""
    until = None if is_blocked(uid) else expiry().get(uid)
    return "" if until is None or until <= time.time() else f' data-until="{int(until)}"'


def user_row(uid, name, removable=True):
    flag = " data-blocked" if is_blocked(uid) else ""
    label = name or "Tanpa nama"
    key = html.escape(f"{label} {uid}".lower())
    safe = html.escape(uid)
    button = (f'<form method="post" action="remove"{flag}><input type="hidden" name="id" value="{safe}">'
              f'<button class="del" aria-label="Hapus pengguna">{icon("trash")}</button></form>') if removable else ""
    return (f'<div class="user" data-q="{key}"><a class="open" href="./?tab=user&uid={safe}"><div class="ava">{html.escape(label[0].upper())}</div>'
            f'<div class="who"><b>{html.escape(label)}</b><small>ID {safe}</small>'
            f'<small class="tag {status(uid)[0]}"{live(uid)}>{status(uid)[1]}</small></div>'
            f'<span class="go">&rsaquo;</span></a>{button}</div>')


def block_form(uid, label, name=""):
    return (f'<form class="mini" method="post" action="block"><input type="hidden" name="id" value="{html.escape(uid)}">'
            f'<input type="hidden" name="name" value="{html.escape(name)}">'
            f'<button class="danger">{icon("ban")}{label}</button></form>')


def unblock_form(uid, label):
    return (f'<form class="mini" method="post" action="unblock"><input type="hidden" name="id" value="{html.escape(uid)}">'
            f'<button class="unblock">{icon("ok")}{label}</button></form>')


def request_card(uid, item, member):
    name = item["name"] or "Tanpa nama"
    handle = f' · @{html.escape(item["username"])}' if item["username"] else ""
    return (f'<form class="card" method="post" action="approve" data-name="{html.escape(name)}">'
            f'<input type="hidden" name="id" value="{html.escape(uid)}">'
            f'<div class="user solo"><div class="ava">{html.escape(name[0].upper())}</div>'
            f'<div class="who"><b>{html.escape(name)}</b><small>ID {html.escape(uid)}{handle}</small></div></div>'
            f'<div class="info"><span>Jenis</span><b>{"Perpanjangan" if member else "Akses baru"}</b></div>'
            f'<div class="info"><span>Diajukan</span><b>{date(item["at"])}</b></div><div class="two">'
            + field("Jumlah", "clock", 'name="amount" inputmode="numeric" pattern="[0-9]{1,4}" placeholder="0" required', INF)
            + unit_select(permanent=True) + '</div><div class="pair">'
            f'<button name="do" value="approve">{icon("ok")}Setujui</button>'
            f'<button class="danger" name="do" value="deny" formnovalidate>{icon("bad")}Tolak</button></div></form>')


def panel_view(msg="", kind="bad", tab="home", came="home", uid="", public=False):
    came = came if came in VIEWS else "home"  # tab asal sebelum membuka pengaturan
    boss = owner()
    everyone = users()
    everyone.pop(boss, None)  # owner bukan pengguna: tidak didaftar dan tidak dihitung
    banned = {u: n for u, n in blocked().items() if u != boss}
    members = set(everyone)
    for u, n in banned.items():
        everyone.setdefault(u, n)  # tetap terdaftar di layar agar blokirnya bisa dibuka
    tab = tab if tab in VIEWS or (tab == "user" and uid in everyone) or (tab == "bot" and SETTINGS) else "home"
    data = everyone
    uid = uid if tab == "user" else ""
    from . import akses  # akses memakai modul ini, jadi diimpor saat dipakai
    waiting = akses.pending()
    empty = '<p class="empty">Belum ada pengguna</p>'
    if tab == "home":
        recent = "".join(user_row(u, n, False) for u, n in list(data.items())[::-1][:3])
        body = (f'<div class="stats"><div class="stat">{icon("users")}<b>{sum(not expired(u) and u not in banned for u in data)}</b><span>Pengguna aktif</span></div>'
                f'<div class="stat">{icon("clock")}<b>{sum(expired(u) and u not in banned for u in data)}</b><span>Waktu habis</span></div></div>'
                f'<section class="card"><h2>{icon("users")}Pengguna terbaru</h2>{recent or empty}'
                '<a class="link" href="./?tab=users"><span>Lihat semua pengguna</span><span>&rsaquo;</span></a></section>')
        ends = [t for u, t in expiry().items() if u in data and u not in banned and t > time.time()]
        body += f'<i hidden data-until="{min(ends)}"></i>' if ends else ""
        if waiting:
            body = (f'<section class="card"><h2>{icon("add")}Permintaan akses ({len(waiting)})</h2>'
                    '<a class="link" href="./?tab=req"><span>Tinjau pengajuan</span><span>&rsaquo;</span></a></section>') + body
    elif tab == "req":
        body = "".join(request_card(u, i, u in members) for u, i in waiting.items()) or (
            '<section class="card"><p class="empty">Tidak ada pengajuan yang menunggu</p></section>')
    elif tab == "user":
        name = data[uid] or "Tanpa nama"
        body = (f'<section class="card"><div class="user solo"><div class="ava">{html.escape(name[0].upper())}</div>'
                '<div class="who"><button type="button" class="namebtn" aria-controls="ganti" aria-expanded="false" '
                f'title="Ganti nama"><b>{html.escape(name)}</b>{icon("edit")}</button><small>ID {uid}</small></div>'
                f'{unblock_form(uid, "Buka blokir") if uid in banned else block_form(uid, "Blokir", data[uid])}</div>{name_form(uid, data[uid])}'
                '<a class="link" href="./?tab=users"><span>&lsaquo; Kembali ke Pengguna</span></a></section>') + (time_card(uid) if uid in members else "")
    elif tab == "users":
        rows = "".join(user_row(u, n) for u, n in data.items())
        search = (f'<label><span class="field">{icon("search")}<input id="cari" placeholder="Cari nama atau ID" '
                  'aria-label="Cari pengguna"></span></label>') if data else ""
        listing = (rows + '<p class="empty" id="nihil" hidden>Pengguna tidak ditemukan</p>') if data else empty
        body = f'<section class="card"><h2>{icon("users")}Daftar pengguna ({len(data)})</h2>{search}{listing}</section>'
    elif tab == "add":
        body = (f'<form class="card" method="post" action="add" data-ids="{id_map(everyone, boss, banned)}" data-names="{taken(n for n in everyone.values() if n)}"><h2>{icon("add")}Tambah pengguna</h2>'
                + '<div class="idbox">' + field("ID Telegram", "id", 'name="id" inputmode="numeric" pattern="[0-9]{5,15}" placeholder="Contoh: 123456789" required')
                + warning("id", ID_TAKEN) + '</div>'
                + field("Nama (opsional)", "user", 'name="name" maxlength="40" placeholder="Nama pengguna"')
                + warning("name", NAME_TAKEN)
                + '<div class="two">'
                + field("Masa aktif", "clock", 'name="amount" inputmode="numeric" pattern="[0-9]{1,4}" placeholder="0" required',
                        INF)
                + unit_select(permanent=True) + '</div>'
                + f'<button>{icon("ok")}Beri akses</button></form>')
    elif tab == "bot":  # tersembunyi: dibuka lewat ikon di kiri atas
        body = (f'<form class="card" id="bot" method="post" action="settings"><h2>{icon("shield")}Pengaturan bot</h2>'
                + field("Token bot", "id", 'name="token" autocomplete="off" autocapitalize="off" spellcheck="false" readonly placeholder="Masukkan token..." '
                        f'value="{html.escape(SETTINGS.masked())}"')
                + field("ID Telegram pemilik", "user", 'name="owner" inputmode="numeric" pattern="[0-9]{5,15}" required readonly placeholder="Masukkan ID..." '
                        f'value="{html.escape(SETTINGS.owner())}"')
                + '<p class="hint">ID ini otomatis menjadi owner.</p>'
                + f'<input type="hidden" name="from" value="{came}">'
                + f'<div class="pair acts"><button type="button" id="ubah">{icon("ok")}<span>Edit Perubahan</span></button>'
                + f'<button type="button" id="batal" class="danger" hidden>{icon("bad")}<span>Batal Perubahan</span></button></div></form>')
    else:
        info = [("Owner", boss or "Belum diatur"),
                ("Alamat panel", "Tombol di bot" if public else f"localhost:{PORT}"),
                ("Jangkauan", "Hanya owner" if public else "Hanya perangkat ini"),
                ("Berkas data", str(FILE).replace(str(Path.home()), "~", 1))]
        rows = "".join(f'<div class="info"><span>{k}</span><b>{html.escape(v)}</b></div>' for k, v in info)
        body = f'<section class="card"><h2>{icon("shield")}Informasi panel</h2>{rows}</section>'
        body = (service_card() if SERVICE else "") + body
    section = "users" if tab in ("add", "user", "req") else tab  # menu bawah yang disorot
    if tab in ("users", "add", "req"):
        parts = (("users", "users", "Pengguna", f"<b>{len(data)}</b>"), ("add", "add", "Tambah", ""),
                 ("req", "clock", "Permintaan", f"<b>{len(waiting)}</b>" if waiting else ""))
        seg = "".join(f'<a href="./?tab={key}"' + (' aria-current="page"' if key == tab else "")
                      + f'>{icon(ico)}{label}{count}</a>' for key, ico, label, count in parts)
        body = f'<div class="seg" role="navigation" aria-label="Bagian pengguna">{seg}</div>' + body
    links = "".join(
        f'<a href="./?tab={key}"' + (' aria-current="page"' if key == section else "") + f'>{icon(ico)}{label}</a>'
        for key, (label, ico) in TABS.items())
    if waiting:  # lencana jumlah pengajuan di menu bawah
        links = links.replace("Pengguna</a>", f'Pengguna<em class="badge">{len(waiting)}</em></a>')
    marker = ",".join(f'{u}:{int(i["at"])}' for u, i in waiting.items())
    body += f'<i hidden data-req="{marker}"></i>'
    state = SERVICE.get() if SERVICE else "open"
    pill = f'<span class="pill {state}"><i></i>{STATES[state][0]}</span>'
    # Di halaman pengaturan, ikon dan tombol X kembali ke tab asal
    back, hint, corner = f"./?tab=bot&from={tab}", "Pengaturan bot", pill
    if tab == "bot":
        back, hint = f"./?tab={came}", "Kembali"
        corner = (f'<a class="close" href="{back}" aria-label="Tutup"><svg viewBox="0 0 24 24" aria-hidden="true">'
                  '<path d="M6 6l12 12M18 6L6 18"/></svg></a>')
    return page(
        f'<header><a class="logo" href="{back}" aria-label="{hint}">{icon("shield")}</a><div><h1>{TABS[section][0] if section in TABS else "Detail Pengguna" if uid else "Pengaturan"}</h1><p>Panel Admin Web2Apk</p></div>'
        f'{corner}</header><div class="bar"></div>'
        f'{note(msg, kind)}{body}<nav aria-label="Menu utama"><div>{links}</div></nav>')


class Panel:
    """Halaman dan aksi panel admin; dipakai server lokal dan server publik (/admin/)."""
    public = False

    def view(self, *args, **kwargs):
        return panel_view(*args, public=self.public, **kwargs)

    def css(self):
        """Gaya dan font dikirim sekali, lalu disimpan browser."""
        self.reply(STYLE.encode(), ctype="text/css; charset=utf-8", cache="public, max-age=31536000, immutable")

    def reply(self, body=b"", code=200, to=None, ctype="text/html; charset=utf-8", cache="no-store"):
        packed = len(body) > 1000 and "gzip" in self.headers.get("Accept-Encoding", "")
        if packed:
            body = gzip.compress(body, 6)
        self.send_response(code)
        if to:
            self.send_header("Location", to)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", cache)
        if packed:
            self.send_header("Content-Encoding", "gzip")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def panel_get(self, query):
        q = urllib.parse.parse_qs(query)
        msg = NOTES.get(q.get("ok", [""])[0], "")
        tab = q.get("tab", ["home"])[0]
        self.reply(self.view(msg, "ok", tab, q.get("from", ["home"])[0],
                             q.get("uid", [""])[0]))

    def change_time(self, uid, q):
        with lock:
            if uid not in users():
                return self.reply(self.view("Pengguna tidak ditemukan", tab="users"), 404)
            action, done = q.get("do", ""), "time"
            if action == "forever" or (action in ("add", "set") and q.get("unit") == "permanen"):
                set_expiry(uid, None)
            elif action == "end":
                set_expiry(uid, time.time())
                done = "end"
            else:
                less = action == "sub" or "less" in q
                quick = q.get("less" if less else "quick")
                amount = (seconds(quick, "hari") if quick is not None
                          else seconds(q.get("amount", ""), q.get("unit", "")))
                if not amount:
                    return self.reply(self.view("Masukkan jumlah waktu di atas 0", tab="user", uid=uid), 400)
                if action == "set":
                    set_expiry(uid, time.time() + amount)
                elif not less:
                    extend(uid, amount)
                elif not reduce(uid, amount):
                    return self.reply(self.view("Tidak ada sisa waktu", tab="user", uid=uid), 400)
                done = "set" if action == "set" else "minus" if less else "plus"
        self.reply(code=303, to=f"./?tab=user&uid={uid}&ok={done}")

    def decide(self, uid, q):
        from . import akses
        if q.get("do") == "deny":
            done, ok = akses.deny(uid), "deny"
        else:
            unit = q.get("unit", "")
            extra = seconds(q.get("amount", ""), unit)
            if unit != "permanen" and not extra:
                return self.reply(self.view("Masukkan jumlah waktu di atas 0", tab="req"), 400)
            done, ok = akses.approve(uid, extra), "approve"
        if not done:
            return self.reply(self.view("Pengajuan sudah diproses", tab="req"), 409)
        self.reply(code=303, to=f"./?tab=req&ok={ok}")

    def panel_post(self, path):
        size = max(0, min(int(self.headers.get("Content-Length") or 0), 2000))
        q = {k: v[0].strip() for k, v in urllib.parse.parse_qs(self.rfile.read(size).decode()).items()}
        if path == "/settings" and SETTINGS:
            with lock:
                error = SETTINGS.apply(q.get("token", ""), q.get("owner", ""))
            came = q.get("from", "")
            came = came if came in VIEWS else "home"
            if error:
                return self.reply(self.view(error, tab="bot", came=came), 400)
            return self.reply(code=303, to=f"./?tab=bot&ok=settings&from={came}")
        if path == "/mode" and SERVICE:
            state = q.get("state", "")
            if state not in STATES:
                return self.reply(self.view("Status tidak dikenal", tab="account"), 400)
            SERVICE.set(state)
            return self.reply(code=303, to="./?tab=account&ok=mode")
        uid = q.get("id", "")
        if not re.fullmatch(r"[0-9]{5,15}", uid):
            return self.reply(self.view("ID hanya boleh berupa angka", tab="add"), 400)
        if path == "/time" and uid != owner():
            return self.change_time(uid, q)
        if uid == owner():
            return self.reply(self.view("ID ini terdaftar sebagai Owner", tab="add"), 400)
        if path == "/rename":
            name = q.get("name", "")
            if not clean_name(name):
                return self.reply(self.view("Nama tidak boleh kosong", tab="user", uid=uid), 400)
            if name_taken(name, uid):
                return self.reply(self.view(NAME_TAKEN, tab="user", uid=uid), 409)
            if not rename(uid, name):
                return self.reply(self.view("Pengguna tidak ditemukan", tab="users"), 404)
            return self.reply(code=303, to=f"./?tab=user&uid={uid}&ok=rename")
        if path in ("/block", "/unblock"):
            with lock:
                name = q.get("name", "") or users().get(uid, "")
                set_blocked(uid, name if path == "/block" else None)
                listed = uid in users() or uid in blocked()
            to = f"./?tab=user&uid={uid}" if listed else "./?tab=users"
            return self.reply(code=303, to=f"{to}&ok={path[1:]}")
        if path == "/approve":
            return self.decide(uid, q)
        with lock:
            data = users()
            if path == "/add":
                if is_blocked(uid):
                    return self.reply(self.view("ID ini sedang diblokir", tab="user", uid=uid), 400)
                if uid in data or uid in blocked():
                    return self.reply(self.view(ID_TAKEN, tab="add"), 409)
                name = clean_name(q.get("name", ""))
                if name_taken(name):
                    return self.reply(self.view(NAME_TAKEN, tab="add"), 409)
                unit = q.get("unit", "permanen")
                extra = seconds(q.get("amount", ""), unit)
                if unit != "permanen" and not extra:
                    return self.reply(self.view("Masukkan masa aktif", tab="add"), 400)
                # waktu disimpan dulu, agar akses tidak sempat terbuka tanpa batas
                set_expiry(uid, None if unit == "permanen" else time.time() + extra)
                data[uid] = name
                save(data)
            elif path == "/remove":
                data.pop(uid, None)
                save(data)
                set_expiry(uid, None)
                set_blocked(uid)  # status blokir ikut dihapus, agar ID tidak tertinggal di daftar
            else:
                return self.reply(code=404)
        self.reply(code=303, to="./?tab=users&ok=" + path[1:])


class Admin(Panel, BaseHTTPRequestHandler):
    """Panel admin lokal (hanya dari perangkat yang sama)."""

    def handle(self):
        try:
            super().handle()
        except (BrokenPipeError, ConnectionResetError):
            pass  # browser ditutup sebelum jawaban selesai dikirim, tidak berbahaya

    def log_message(self, *a):
        pass

    def host_ok(self):
        port = self.server.server_address[1]
        return self.headers.get("Host") in (f"127.0.0.1:{port}", f"localhost:{port}")

    def do_GET(self):
        u = urllib.parse.urlsplit(self.path)
        if self.host_ok() and u.path == "/panel.css":
            return self.css()
        if not self.host_ok() or u.path != "/":
            return self.reply(code=404)
        self.panel_get(u.query)

    def do_POST(self):
        origin = self.headers.get("Origin")
        if not self.host_ok() or (origin and origin != "http://" + self.headers["Host"]):
            return self.reply(code=403)
        self.panel_post(self.path)


def copy(text):
    """Salin ke papan klip HP lewat urutan OSC 52 (didukung Termux, tanpa paket tambahan)."""
    if not sys.stdout.isatty():
        return False
    data = base64.b64encode(text.encode()).decode()
    print(f"\033]52;c;{data}\a", end="", flush=True)
    return True


# Tampilan terminal (Termux). Warna hanya dipakai jika keluaran berupa layar.
GOLD, GREEN, CYAN, PINK, VIOLET, WHITE, GREY = 255, 114, 255, 196, 255, 255, 245


def paint(text, color, bold=False):
    if not sys.stdout.isatty():
        return text
    return f"\033[{'1;' if bold else ''}38;5;{color}m{text}\033[0m"


def rule():
    """Garis pemisah merah dan abu-abu, sama dengan skrip Termux."""
    return "  " + paint("\u2501" * 12, 196) + paint("\u2501" * 22, 238)


def row(mark, label, value, color):
    print(f"  {paint(mark, color)} {paint(f'{label:<9}', GREY)}{paint(value, color, True)}")


def header():
    tag = "\033[1;38;5;255;48;5;160m WEB2APK \033[0m" if sys.stdout.isatty() else "WEB2APK"
    print(f"\n  {tag}  {paint('Panel Bot Telegram', WHITE, True)}\n{rule()}\n")


def banner(owner_id):
    header()
    row("\u25cf", "Status", "Aktif", GREEN)
    row("\u2605", "Owner", owner_id, GOLD)


COPIED = False  # tautan panel sudah tersalin ke papan klip


FADE = None  # pewaktu penghapus baris Info


def screen(owner_id, notice=""):
    """Gambar ulang layar bot, agar selalu sesuai dengan pengaturan terbaru."""
    global FADE
    if FADE:
        FADE.cancel()  # gambar terbaru yang berlaku
        FADE = None
    if sys.stdout.isatty():
        print("\033[H\033[2J\033[3J", end="")
    banner(owner_id)
    row("\u25c8", "Panel", "Tombol Panel Admin di bot" if server.PANEL else f"http://localhost:{PORT}", CYAN)
    if COPIED:
        row("\u2713", "Tautan", "Tersalin otomatis", PINK)
    row("\u27a4", "Langkah", "Kirim /start ke bot", VIOLET)
    if notice:
        print()
        row("\u2714", "Info", notice, GREEN)
    print(f"\n{rule()}\n  {paint('Tekan Stop di panel untuk berhenti' if server.PANEL else 'Tekan CTRL + C untuk berhenti', GREY)}", flush=True)
    if notice and sys.stdout.isatty():
        FADE = threading.Timer(3, screen, (owner_id,))  # baris Info hilang sendiri
        FADE.daemon = True
        FADE.start()


@contextlib.contextmanager
def keys():
    """Tangkap CTRL+C di sini, agar Termux tidak menampilkan ^C dan pesan galat dari make."""
    if not (termios and sys.stdin.isatty()):
        yield
        return
    fd = sys.stdin.fileno()
    old = termios.tcgetattr(fd)
    quiet = termios.tcgetattr(fd)
    quiet[3] &= ~(termios.ISIG | termios.ICANON | termios.ECHO)

    def watch():
        while os.read(fd, 1) not in (b"\x03", b""):
            pass
        signal.pthread_kill(threading.main_thread().ident, signal.SIGINT)

    termios.tcsetattr(fd, termios.TCSANOW, quiet)
    try:
        threading.Thread(target=watch, daemon=True).start()
        yield
    finally:
        termios.tcsetattr(fd, termios.TCSANOW, old)


def stopped(seconds):
    """Layar penutup saat bot dihentikan."""
    if FADE:
        FADE.cancel()  # layar aktif tidak boleh menimpa layar penutup
    if sys.stdout.isatty():
        print("\033[H\033[2J\033[3J", end="")
    hours, rest = divmod(int(seconds), 3600)
    minutes, secs = divmod(rest, 60)
    spent = (f"{hours} jam {minutes} menit" if hours else
             f"{minutes} menit {secs} detik" if minutes else f"{secs} detik")
    header()
    row("\u25a0", "Status", "Layanan dihentikan", PINK)
    row("\u25cf", "Durasi", spent, WHITE)
    row("\u25c8", "Panel", "Tidak aktif", GREY)
    row("\u2713", "Data", "Tersimpan dengan aman", GREEN)
    row("\u27a4", "Langkah", "Tekan Start di panel" if server.PANEL else "Ketik make run", WHITE)
    print(f"\n{rule()}\n  {paint('Sesi telah diakhiri dengan aman.', WHITE, True)}"
          f"\n  {paint('Terima kasih telah menggunakan WEB2APK.', GREY)}\n", flush=True)


def failed(title, causes, steps):
    """Layar gagal menyala: penyebab dan cara mengatasi, tanpa pesan galat mentah."""
    if sys.stdout.isatty():
        print("\033[?25h\033[H\033[2J\033[3J", end="")
    header()
    row("\u25a0", "Status", "Gagal diaktifkan", PINK)
    row("\u25cf", "Kendala", title, WHITE)
    for heading, lines in (("PENYEBAB", causes), ("SOLUSI", steps)):
        print(f"\n  {paint(heading, PINK, True)}")
        for line in lines:
            print(f"  {paint(chr(0x25c6), PINK)} {paint(line, WHITE)}")
    print(f"\n{rule()}\n  {paint('Setelah diperbaiki, ' + ('tekan Restart di panel' if server.PANEL else 'ketik: make run'), WHITE, True)}\n", flush=True)


def start():
    global PORT, COPIED
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), Admin)
    PORT = httpd.server_address[1]
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    url = f"http://localhost:{PORT}"
    COPIED = copy(url)
