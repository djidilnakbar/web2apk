"""Panel admin lokal. Hanya bisa dibuka di HP ini, tidak ikut ke terowongan internet."""
import base64, contextlib, html, json, os, re, signal, sys, threading, time, urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import server

try:
    import termios
except ImportError:  # di luar Linux/Android
    termios = None

PORT = 0  # diisi acak saat panel dijalankan
FILE = Path.home() / "web2apk" / "users.json"
lock = threading.Lock()
SETTINGS = None  # diisi bot: SETTINGS.owner(), SETTINGS.masked(), SETTINGS.apply(token, owner)


def users():
    try:
        return json.loads(FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


UNITS = {"detik": 1, "menit": 60, "jam": 3600, "hari": 86400, "bulan": 2592000}  # 1 bulan = 30 hari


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
.seg{display:grid;grid-template-columns:1fr 1fr;gap:4px;padding:4px;margin-bottom:14px;background:var(--field);border:1px solid var(--line);border-radius:15px}
.seg a{display:flex;align-items:center;justify-content:center;gap:8px;min-height:44px;border-radius:11px;color:var(--mute);text-decoration:none;font-size:14px;font-weight:600}
.seg a svg{width:18px;height:18px}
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
const t=document.querySelector('.note');if(t){setTimeout(()=>t.remove(),1700);
const q=new URL(location.href);if(q.searchParams.has('ok')){q.searchParams.delete('ok');history.replaceState(null,'',q)}}
document.addEventListener('click',e=>{const b=e.target.closest('.del');
if(!b||b.classList.contains('arm')||(b.form&&b.form.getAttribute('action').endsWith('/remove')))return;e.preventDefault();b.classList.add('arm');b.textContent=b.dataset.ask||'Hapus?';
const old=b.dataset.icon;setTimeout(()=>{b.classList.remove('arm');b.innerHTML=old},3000)});
document.querySelectorAll('.del').forEach(b=>b.dataset.icon=b.innerHTML);
const s=document.getElementById('cari');if(s)s.addEventListener('input',()=>{let n=0;
document.querySelectorAll('.user').forEach(r=>{r.hidden=!r.dataset.q.includes(s.value.toLowerCase());n+=!r.hidden});
document.getElementById('nihil').hidden=n>0})
history.scrollRestoration='manual';
const page=()=>document.querySelector('h1').textContent;
try{const k=JSON.parse(sessionStorage.getItem('pos'));sessionStorage.removeItem('pos');
if(k&&k.page===page())scrollTo({top:k.y,behavior:'instant'})}catch(e){}
const keep=()=>{try{sessionStorage.setItem('pos',JSON.stringify({page:page(),y:scrollY}))}catch(e){}};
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
if(due&&!document.querySelector('.ask')&&!document.activeElement.matches('input,select')){due=false;keep();location.reload()}}
tick();setInterval(tick,250);document.addEventListener('visibilitychange',tick);
addEventListener('pageshow',e=>{if(e.persisted)location.reload()});
const SIZE={detik:1,menit:60,jam:3600,hari:86400,bulan:2592000};
const act=f=>(f.getAttribute('action')||'').replace('/panel','');\nfunction question(f,b){
if(act(f)==='/remove')return['Hapus pengguna ini?',f.hasAttribute('data-blocked')?'Data pengguna dan status blokirnya akan dihapus permanen.':'Akses akan dicabut dan data pengguna dihapus permanen.',true,false,'Hapus'];
if(act(f)==='/block')return['Blokir ID ini?','ID ini tidak bisa memakai bot sampai blokirnya dibuka.',true];
if(act(f)==='/unblock')return['Buka blokir ID ini?','ID ini tidak lagi diblokir.',false,true];
if(f.elements.unit&&f.elements.unit.value==='permanen')return['Jadikan permanen?','Akses pengguna tidak akan dibatasi waktu.',false];
if(f.elements.do&&f.elements.do.value==='end')return['Akhiri akses?','Pengguna tidak bisa memakai bot sampai diberi waktu lagi.',true];
if(f.elements.do&&f.elements.do.value==='forever')return['Jadikan permanen?','Akses pengguna tidak akan dibatasi waktu.',false];
const less=b.name==='less'||b.value==='sub',quick=b.name==='less'||b.name==='quick';
const n=Number(quick?b.value:f.elements.amount.value),unit=quick?'hari':f.elements.unit.value;
if(!n)return null;
if(b.value==='set')return['Atur waktu?','Sisa waktu akan diganti menjadi '+n+' '+unit+', dihitung mulai sekarang.',false];
const over=less&&n*SIZE[unit]>=(Number(f.dataset.until)-Date.now()/1000);
return[less?'Kurangi waktu?':'Tambah waktu?',n+' '+unit+(less?' akan dikurangi.':' akan ditambahkan.')+(over?' Sisa waktu habis dan akses langsung berakhir.':''),less]}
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
if(!agreed&&['/time','/block','/unblock','/remove'].includes(act(f))){const q=question(f,b);
if(q){e.preventDefault();document.activeElement.blur();ask(q[0],q[1],q[2],()=>{agreed=true;f.requestSubmit(b||undefined);agreed=false},q[3],q[4]);return}}
keep()})"""

ICONS = {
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
VIEWS = (*TABS, "add")  # "add" adalah sub-tab di dalam Pengguna
NOTES = {"add": "Akses berhasil diberikan", "remove": "Pengguna berhasil dihapus",
         "settings": "Pengaturan bot berhasil disimpan", "time": "Masa aktif berhasil diperbarui",
         "plus": "Waktu berhasil ditambahkan", "minus": "Waktu berhasil dikurangi", "end": "Akses berhasil diakhiri",
         "set": "Sisa waktu berhasil diatur",
         "block": "Pengguna berhasil diblokir", "unblock": "Blokir berhasil dibuka"}


def icon(name):
    return f'<svg viewBox="0 0 24 24" aria-hidden="true">{ICONS[name]}</svg>'


def note(msg, kind="bad"):
    return f'<div class="note {kind}" role="status">{icon(kind)}<span>{msg}</span></div>' if msg else ""


def field(label, ico, attrs, extra=""):
    return f'<label>{label}<span class="field">{icon(ico)}<input autocomplete="off" {attrs}>{extra}</span></label>'


def page(body):
    return ('<!DOCTYPE html><html lang="id"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            '<meta name="theme-color" content="#111111"><title>Admin Web2Apk</title>'
            f'<style>{STYLE}</style></head><body><main>{body}</main><script>{SCRIPT}</script></body></html>').encode()


def unit_select(selected="hari", permanent=False):
    options = (["permanen"] if permanent else []) + list(UNITS)
    items = "".join(f'<option value="{u}"{" selected" if u == selected else ""}>{u.title()}</option>' for u in options)
    return f'<label>Satuan<select name="unit">{items}</select></label>'


INF = '<svg class="inf" viewBox="0 0 24 24" role="img" aria-label="Tanpa batas"><path d="M12 12c-2-2.7-3.5-4-5.5-4a4 4 0 0 0 0 8c2 0 3.5-1.3 5.5-4s3.5-4 5.5-4a4 4 0 0 1 0 8c-2 0-3.5-1.3-5.5-4z"/></svg>'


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
    stop = (f'<form method="post" action="/time">{hidden}<input type="hidden" name="do" value="end">'
            f'<button class="danger">{icon("bad")}Akhiri akses</button></form>'
            if kind != "bad" else "")
    return (f'<section class="card"><h2>{icon("clock")}Masa aktif</h2>'
            f'<div class="info"><span>Status</span><b class="{kind}"{live(uid)}>{text}</b></div>'
            f'<div class="info"><span>Berakhir</span><b>{end}</b></div></section>'
            f'<section class="card"><h2>{icon("clock")}Atur waktu</h2><p class="hint">{hint}</p>'
            f'<form id="waktu" method="post" action="/time" data-until="{int(until or 0)}">{hidden}<div class="two">'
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
    button = (f'<form method="post" action="/remove"{flag}><input type="hidden" name="id" value="{safe}">'
              f'<button class="del" aria-label="Hapus pengguna">{icon("trash")}</button></form>') if removable else ""
    return (f'<div class="user" data-q="{key}"><a class="open" href="/?tab=user&uid={safe}"><div class="ava">{html.escape(label[0].upper())}</div>'
            f'<div class="who"><b>{html.escape(label)}</b><small>ID {safe}</small>'
            f'<small class="tag {status(uid)[0]}"{live(uid)}>{status(uid)[1]}</small></div>'
            f'<span class="go">&rsaquo;</span></a>{button}</div>')


def block_form(uid, label, name=""):
    return (f'<form class="mini" method="post" action="/block"><input type="hidden" name="id" value="{html.escape(uid)}">'
            f'<input type="hidden" name="name" value="{html.escape(name)}">'
            f'<button class="danger">{icon("ban")}{label}</button></form>')


def unblock_form(uid, label):
    return (f'<form class="mini" method="post" action="/unblock"><input type="hidden" name="id" value="{html.escape(uid)}">'
            f'<button class="unblock">{icon("ok")}{label}</button></form>')


def panel_view(msg="", kind="bad", tab="home", came="home", uid=""):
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
    empty = '<p class="empty">Belum ada pengguna</p>'
    if tab == "home":
        recent = "".join(user_row(u, n, False) for u, n in list(data.items())[::-1][:3])
        body = (f'<div class="stats"><div class="stat">{icon("users")}<b>{sum(not expired(u) and u not in banned for u in data)}</b><span>Pengguna aktif</span></div>'
                f'<div class="stat">{icon("clock")}<b>{sum(expired(u) and u not in banned for u in data)}</b><span>Waktu habis</span></div></div>'
                f'<section class="card"><h2>{icon("users")}Pengguna terbaru</h2>{recent or empty}'
                '<a class="link" href="/?tab=users"><span>Lihat semua pengguna</span><span>&rsaquo;</span></a></section>')
        ends = [t for u, t in expiry().items() if u in data and u not in banned and t > time.time()]
        body += f'<i hidden data-until="{min(ends)}"></i>' if ends else ""
    elif tab == "user":
        name = data[uid] or "Tanpa nama"
        body = (f'<section class="card"><div class="user solo"><div class="ava">{html.escape(name[0].upper())}</div>'
                f'<div class="who"><b>{html.escape(name)}</b><small>ID {uid}</small></div>'
                f'{unblock_form(uid, "Buka blokir") if uid in banned else block_form(uid, "Blokir", data[uid])}</div>'
                '<a class="link" href="/?tab=users"><span>&lsaquo; Kembali ke Pengguna</span></a></section>') + (time_card(uid) if uid in members else "")
    elif tab == "users":
        rows = "".join(user_row(u, n) for u, n in data.items())
        search = (f'<label><span class="field">{icon("search")}<input id="cari" placeholder="Cari nama atau ID" '
                  'aria-label="Cari pengguna"></span></label>') if data else ""
        listing = (rows + '<p class="empty" id="nihil" hidden>Pengguna tidak ditemukan</p>') if data else empty
        body = f'<section class="card"><h2>{icon("users")}Daftar pengguna ({len(data)})</h2>{search}{listing}</section>'
    elif tab == "add":
        body = (f'<form class="card" method="post" action="/add"><h2>{icon("add")}Tambah pengguna</h2>'
                + field("ID Telegram", "id", 'name="id" inputmode="numeric" pattern="[0-9]{5,15}" placeholder="Contoh: 123456789" required')
                + field("Nama (opsional)", "user", 'name="name" maxlength="40" placeholder="Nama pengguna"')
                + '<div class="two">'
                + field("Masa aktif", "clock", 'name="amount" inputmode="numeric" pattern="[0-9]{1,4}" placeholder="0" required',
                        INF)
                + unit_select(permanent=True) + '</div>'
                + f'<button>{icon("ok")}Beri akses</button></form>')
    elif tab == "bot":  # tersembunyi: dibuka lewat ikon di kiri atas
        body = (f'<form class="card" id="bot" method="post" action="/settings"><h2>{icon("shield")}Pengaturan bot</h2>'
                + field("Token bot", "id", 'name="token" autocomplete="off" autocapitalize="off" spellcheck="false" readonly placeholder="Masukkan token..." '
                        f'value="{html.escape(SETTINGS.masked())}"')
                + field("ID Telegram pemilik", "user", 'name="owner" inputmode="numeric" pattern="[0-9]{5,15}" required readonly placeholder="Masukkan ID..." '
                        f'value="{html.escape(SETTINGS.owner())}"')
                + '<p class="hint">ID ini otomatis menjadi owner.</p>'
                + f'<input type="hidden" name="from" value="{came}">'
                + f'<div class="pair acts"><button type="button" id="ubah">{icon("ok")}<span>Edit Perubahan</span></button>'
                + f'<button type="button" id="batal" class="danger" hidden>{icon("bad")}<span>Batal Perubahan</span></button></div></form>')
    else:
        info = [("Owner", boss or "Belum diatur"), ("Alamat panel", f"localhost:{PORT}"),
                ("Jangkauan", "Hanya HP ini"), ("Berkas data", str(FILE).replace(str(Path.home()), "~", 1))]
        rows = "".join(f'<div class="info"><span>{k}</span><b>{html.escape(v)}</b></div>' for k, v in info)
        body = f'<section class="card"><h2>{icon("shield")}Informasi panel</h2>{rows}</section>'
    section = "users" if tab in ("add", "user") else tab  # menu bawah yang disorot
    if tab in ("users", "add"):
        parts = (("users", "users", "Pengguna", f"<b>{len(data)}</b>"), ("add", "add", "Tambah", ""))
        seg = "".join(f'<a href="/?tab={key}"' + (' aria-current="page"' if key == tab else "")
                      + f'>{icon(ico)}{label}{count}</a>' for key, ico, label, count in parts)
        body = f'<div class="seg" role="navigation" aria-label="Bagian pengguna">{seg}</div>' + body
    links = "".join(
        f'<a href="/?tab={key}"' + (' aria-current="page"' if key == section else "") + f'>{icon(ico)}{label}</a>'
        for key, (label, ico) in TABS.items())
    # Di halaman pengaturan, ikon dan tombol X kembali ke tab asal
    back, hint, corner = f"/?tab=bot&from={tab}", "Pengaturan bot", '<span class="pill"><i></i>Aktif</span>'
    if tab == "bot":
        back, hint = f"/?tab={came}", "Kembali"
        corner = (f'<a class="close" href="{back}" aria-label="Tutup"><svg viewBox="0 0 24 24" aria-hidden="true">'
                  '<path d="M6 6l12 12M18 6L6 18"/></svg></a>')
    return page(
        f'<header><a class="logo" href="{back}" aria-label="{hint}">{icon("shield")}</a><div><h1>{TABS[section][0] if section in TABS else "Detail Pengguna" if uid else "Pengaturan"}</h1><p>Panel Admin Web2Apk</p></div>'
        f'{corner}</header><div class="bar"></div>'
        f'{note(msg, kind)}{body}<nav aria-label="Menu utama"><div>{links}</div></nav>')


class Admin(BaseHTTPRequestHandler):
    def handle(self):
        try:
            super().handle()
        except (BrokenPipeError, ConnectionResetError):
            pass  # browser ditutup sebelum jawaban selesai dikirim, tidak berbahaya

    def log_message(self, *a):
        pass

    def reply(self, body=b"", code=200, to=None):
        self.send_response(code)
        if to:
            self.send_header("Location", to)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def host_ok(self):
        port = self.server.server_address[1]
        return self.headers.get("Host") in (f"127.0.0.1:{port}", f"localhost:{port}")

    def do_GET(self):
        u = urllib.parse.urlsplit(self.path)
        if not self.host_ok() or u.path != "/":
            return self.reply(code=404)
        q = urllib.parse.parse_qs(u.query)
        msg = NOTES.get(q.get("ok", [""])[0], "")
        tab = q.get("tab", ["home"])[0]
        self.reply(panel_view(msg, "ok", tab, q.get("from", ["home"])[0],
                              q.get("uid", [""])[0]))

    def change_time(self, uid, q):
        with lock:
            if uid not in users():
                return self.reply(panel_view("Pengguna tidak ditemukan", tab="users"), 404)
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
                    return self.reply(panel_view("Masukkan jumlah waktu di atas 0", tab="user", uid=uid), 400)
                if action == "set":
                    set_expiry(uid, time.time() + amount)
                elif not less:
                    extend(uid, amount)
                elif not reduce(uid, amount):
                    return self.reply(panel_view("Tidak ada sisa waktu", tab="user", uid=uid), 400)
                done = "set" if action == "set" else "minus" if less else "plus"
        self.reply(code=303, to=f"/?tab=user&uid={uid}&ok={done}")

    def do_POST(self):
        origin = self.headers.get("Origin")
        if not self.host_ok() or (origin and origin != "http://" + self.headers["Host"]):
            return self.reply(code=403)
        size = min(int(self.headers.get("Content-Length", 0)), 2000)
        q = {k: v[0].strip() for k, v in urllib.parse.parse_qs(self.rfile.read(size).decode()).items()}
        if self.path == "/settings" and SETTINGS:
            with lock:
                error = SETTINGS.apply(q.get("token", ""), q.get("owner", ""))
            came = q.get("from", "")
            came = came if came in VIEWS else "home"
            if error:
                return self.reply(panel_view(error, tab="bot", came=came), 400)
            return self.reply(code=303, to=f"/?tab=bot&ok=settings&from={came}")
        uid = q.get("id", "")
        if not re.fullmatch(r"[0-9]{5,15}", uid):
            return self.reply(panel_view("ID hanya boleh berupa angka", tab="add"), 400)
        if self.path == "/time" and uid != owner():
            return self.change_time(uid, q)
        if uid == owner():
            return self.reply(panel_view("ID ini terdaftar sebagai Owner", tab="add"), 400)
        if self.path in ("/block", "/unblock"):
            with lock:
                name = q.get("name", "") or users().get(uid, "")
                set_blocked(uid, name if self.path == "/block" else None)
                listed = uid in users() or uid in blocked()
            to = f"/?tab=user&uid={uid}" if listed else "/?tab=users"
            return self.reply(code=303, to=f"{to}&ok={self.path[1:]}")
        with lock:
            data = users()
            if self.path == "/add":
                if is_blocked(uid):
                    return self.reply(panel_view("ID ini sedang diblokir", tab="user", uid=uid), 400)
                unit = q.get("unit", "permanen")
                extra = seconds(q.get("amount", ""), unit)
                if unit != "permanen" and not extra:
                    return self.reply(panel_view("Masukkan masa aktif", tab="add"), 400)
                # waktu disimpan dulu, agar akses tidak sempat terbuka tanpa batas
                set_expiry(uid, None if unit == "permanen" else time.time() + extra)
                data[uid] = q.get("name", "")[:40] or data.get(uid, "")
                save(data)
            elif self.path == "/remove":
                data.pop(uid, None)
                save(data)
                set_expiry(uid, None)
                set_blocked(uid)  # status blokir ikut dihapus, agar ID tidak tertinggal di daftar
            else:
                return self.reply(code=404)
        self.reply(code=303, to="/?tab=users&ok=" + self.path[1:])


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
    row("\u25c8", "Panel", f"http://localhost:{PORT}", CYAN)
    if COPIED:
        row("\u2713", "Tautan", "Tersalin otomatis", PINK)
    row("\u27a4", "Langkah", "Kirim /start ke bot", VIOLET)
    if notice:
        print()
        row("\u2714", "Info", notice, GREEN)
    print(f"\n{rule()}\n  {paint('Tekan CTRL + C untuk berhenti', GREY)}", flush=True)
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
    row("\u27a4", "Langkah", "Ketik make run", WHITE)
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
    print(f"\n{rule()}\n  {paint('Setelah diperbaiki, ketik: make run', WHITE, True)}\n", flush=True)


def start():
    global PORT, COPIED
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), Admin)
    PORT = httpd.server_address[1]
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    url = f"http://localhost:{PORT}"
    COPIED = copy(url)
