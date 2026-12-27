
const $=i=>document.getElementById(i),$$=s=>[...document.querySelectorAll(s)];
let mode="url";
function tab(m){mode=m;$$(".tab").forEach(t=>t.classList.toggle("on",t.dataset.m===m));$$("[data-p]").forEach(p=>p.hidden=p.dataset.p!==m)}
$$(".tab").forEach(t=>t.onclick=()=>tab(t.dataset.m));tab("url");
const boxes=$$("[type=checkbox]"),label=()=>{$("all").textContent=boxes.every(c=>c.checked)?"Hapus semua":"Pilih semua";$("jumlah").textContent=boxes.filter(c=>c.checked).length+" dari "+boxes.length+" izin dipilih"};
boxes.forEach(c=>c.onchange=label);
$("all").onclick=()=>{const v=!boxes.every(c=>c.checked);boxes.forEach(c=>c.checked=v);label()};
const read=f=>new Promise((ok,no)=>{const r=new FileReader();r.onload=()=>ok({name:f.name,data:r.result.split(",")[1]||""});r.onerror=no;r.readAsDataURL(f)});
const spin='<svg class="spin" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M21 12a9 9 0 11-9-9"/></svg>',bolt=$("make").querySelector("svg").outerHTML;
// notifikasi mengambang di atas, hilang sendiri setelah 1 detik
let sayTimer,errTimer;
document.body.append($("msg"));
const say=(t,e)=>{clearTimeout(sayTimer);$("msg").textContent=t;$("msg").className=e?"err":"";if(t)sayTimer=setTimeout(()=>$("msg").textContent="",1700)};
let timer,frame;
function loading(b){
  clearInterval(timer);cancelAnimationFrame(frame);
  $("load").hidden=!b;$("load").parentElement.classList.toggle("building",b);
  if(!b)return;
  const job=Date.now().toString(36)+Math.random().toString(36).slice(2,8),start=Date.now();
  const lo=[0,12,34,64,86,99],items=$$(".stages li");
  let step=0,since=start,pct=0,speed=0,last=performance.now(),done=null,polling=false;
  const paint=()=>{
    const full=pct>=100,now=full?5:lo.findLastIndex((v,i)=>i<5&&pct>=v);
    $("pct").textContent=Math.floor(pct)+"%";$("arc").style.strokeDashoffset=327*(1-pct/100);
    $("phase").textContent=full?"Selesai":"Tahap "+(now+1)+" dari 5";
    items.forEach((e,i)=>{const c=i<now?"past":i===now?"now":"";if(e.className!==c)e.className=c});
  };
  const run=t=>{
    const dt=Math.min(Math.max(t-last,0)/1000,.05);last=t;
    const goal=done?100:lo[step]+(lo[step+1]-lo[step]-.5)*(1-Math.exp(-(Date.now()-since)/7000));
    const want=Math.max(done?14:0,Math.min((goal-pct)*2.5,done?40:24));
    speed+=(want-speed)*Math.min(dt*5,1);
    pct=Math.max(pct,Math.min(pct+speed*dt,goal));paint();
    if(pct<100)frame=requestAnimationFrame(run);else if(done)setTimeout(done,600);
  };
  timer=setInterval(async()=>{
    if(polling)return;polling=true;
    try{const n=(await(await fetch("/progress/"+job,{cache:"no-store"})).json()).step;if(n>step&&n<5){step=n;since=Date.now()}}catch(e){}
    polling=false;
  },300);
  loading.job=job;paint();scrollTo(0,0);frame=requestAnimationFrame(run);
  loading.done=()=>new Promise(ok=>{
    done=ok;clearInterval(timer);
    loading.seconds=Math.max(1,Math.round((Date.now()-start)/1000));
  });
}
const busy=b=>{loading(b);$("make").disabled=b;$("make").innerHTML=(b?spin:bolt)+"<span>"+(b?"Sedang membuat APK":"Buat APK")+"</span>"};
let icon=null,splash=null,splashHtml=null;
// Penanda splash HTML
const HTML_MARK="data:image/jpeg;base64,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";
// "https://" tampil sebagai label tetap, jadi kolom hanya berisi sisa alamat
const PRE="https://",fixUrl=v=>v.toLowerCase().replace(/\s/g,"").replace(/^(?:https?:\/*|[a-z]{0,6}:?\/\/|\/+)+/i,"");
const siteUrl=()=>$("url").value?PRE+$("url").value:"";
$("url").oninput=()=>{
  const el=$("url"),raw=el.value,fixed=fixUrl(raw);
  if(raw!==fixed){const at=Math.max(0,el.selectionStart+fixed.length-raw.length);el.value=fixed;if(document.activeElement===el)el.setSelectionRange(at,at)}
  checkUrl(siteUrl());
};
$("url").closest(".inbox").onclick=e=>{if(e.target!==$("url"))$("url").focus()};
const ICON={idle:'<circle cx="12" cy="12" r="9"/><path d="M12 11v5M12 8h.01"/>',load:'<path d="M21 12a9 9 0 11-9-9"/>',ok:'<circle cx="12" cy="12" r="9"/><path d="M8 12.5l3 3 5-6"/>',warn:'<path d="M12 3l10 18H2zM12 10v5M12 18h.01"/>',bad:'<circle cx="12" cy="12" r="9"/><path d="M12 7.5v5.5M12 16.5h.01"/>'};
let chk={v:null},wait;
function status(state,title,sub){
  chk.state=state;chk.title=title;$("url").closest(".inbox").dataset.s=state;
  const n=$("urlnote");n.className="chk "+state;
  n.innerHTML='<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'+ICON[state]+'</svg><span></span>';
  n.lastChild.textContent=title;
}
function checkUrl(v){
  if(v===chk.v)return;
  clearTimeout(wait);chk={v};
  if(!v)return status("idle","","");
  let ok=false;try{const h=new URL(v).hostname;ok=/\.([a-z]{2,}|xn--[a-z0-9-]+)$/i.test(h)||/^\d+(\.\d+){3}$/.test(h)}catch(e){}
  if(!ok)return status("bad","URL tidak valid","Alamat belum lengkap, contoh: contoh.com");
  status("load","Memeriksa alamat","Mohon tunggu sebentar");
  const mine=chk;
  wait=setTimeout(async()=>{
    let r;
    try{r=await(await fetch("/check?url="+encodeURIComponent(v),{headers:{"X-W2A":"1"},cache:"no-store"})).json()}
    catch(e){r={state:"warn",title:"Tidak bisa mengecek",sub:"Server Termux tidak menjawab"}}
    if(chk===mine){clearError();status(r.state,r.title,r.sub)}
  },700);
}
$("url").oninput();
$("code").oninput=()=>$("chars").textContent=$("code").value.length+" karakter";
const fmt=n=>n<1024?n+" B":n<1048576?(n/1024).toFixed(1)+" KB":(n/1048576).toFixed(1)+" MB";
const isZip=f=>/\.zip$/i.test(f.name);
let zip={state:"none"};
const el=(tag,text)=>Object.assign(document.createElement(tag),{textContent:text});
const row=(name,size)=>{const li=el("li","");li.append(el("span",name),el("small",fmt(size)));return li};
function note(text,kind){$("need").textContent=text;$("need").className="note"+(kind?" "+kind:"")}
async function inspect(f){
  const mine=zip={state:"load"};
  $("zname").textContent=f.name;$("zmeta").textContent=fmt(f.size);
  note("Memeriksa isi ZIP...","load");
  let r;
  try{
    if(f.size>35e6)r={error:"ZIP terlalu besar (maksimal 35 MB)"};
    else r=await(await fetch("/inspect",{method:"POST",headers:{"X-W2A":"1"},body:f})).json();
  }catch(e){r={error:"Server Termux tidak menjawab"}}
  if(zip!==mine)return;
  clearError();
  if(r.error){zip={state:"bad",error:r.error};return note(r.error,"bad")}
  zip={state:"ok",count:r.count};$("zfiles").hidden=false;
  $("zmeta").textContent=fmt(f.size)+", "+r.count+" file, "+fmt(r.size)+" setelah diekstrak";
  const kinds={};
  r.files.forEach(x=>{const m=x.path.match(/\.([a-z0-9]{1,6})$/i),k=m?m[1].toUpperCase():"Lainnya";kinds[k]=(kinds[k]||0)+1});
  const top=Object.entries(kinds).sort((a,b)=>b[1]-a[1]);
  $("zkinds").replaceChildren(...top.slice(0,6).map(([k,n])=>el("span",k+" "+n)));
  const list=r.files.slice(0,200).map(x=>row(x.path,x.size));
  if(r.count>200)list.push(el("li","dan "+(r.count-200)+" file lainnya"));
  $("zfiles").querySelector("ul").replaceChildren(...list);
  note(r.root?"index.html ditemukan di folder "+r.root:"index.html ditemukan, proyek siap digunakan","ok");
}
$("files").onchange=()=>{
  const fs=[...$("files").files],one=fs.length===1&&isZip(fs[0]);
  zip={state:"none"};
  $("zip").hidden=!one;$("zfiles").hidden=true;$("zfiles").open=false;$("zkinds").replaceChildren();$("zfiles").querySelector("ul").replaceChildren();
  document.querySelector(".drop").classList.toggle("compact",one);
  document.querySelector(".pick").textContent=one?"Ganti file":"Telusuri file";
  $("list").replaceChildren(...(one?[]:fs.map(f=>row(f.name,f.size))));
  if(one)return inspect(fs[0]);
  if(!fs.length)return note("Wajib menyertakan file index.html");
  if(fs.some(isZip))return note("Pilih satu berkas ZIP saja","bad");
  if(fs.some(f=>f.name==="index.html"))note(fs.length+" file siap digunakan","ok");
  else note("index.html belum dipilih","bad");
};
$("zdel").onclick=()=>{$("files").value="";$("files").onchange();clearError()};
function summary(){
  const src=mode==="url"?siteUrl()||"Belum diisi":mode==="code"?($("code").value.trim()?"Kode HTML":"Belum diisi"):zip.state==="ok"?$("files").files[0].name+" ("+zip.count+" file)":$("files").files.length+" file";
  const rows=[["Sumber konten",src,0],["Nama aplikasi",$("name").value||"Belum diisi",1],["ID paket",$("id").value||"Belum diisi",1],["Versi",$("ver").value||"1.0.0",3],["Ikon",icon?"Foto pilihan":"Bawaan Android",1]];
  $("sum").replaceChildren(...rows.map(([k,v,n])=>{
    const d=document.createElement("div"),t=document.createElement("span"),a=document.createElement("dt"),b=document.createElement("dd");
    t.append(a,b);d.append(t);a.textContent=k;b.textContent=v;return d}));
  const izin=boxes.filter(c=>c.checked).map(c=>c.closest("label").querySelector("b").textContent);
  $("chips").replaceChildren(...(izin.length?izin:["Hanya internet"]).map(t=>{const e=document.createElement("span");e.textContent=t;return e}));
}
function go(i){
  $$(".page").forEach((p,n)=>p.hidden=n!==i);step=i;clearError();
  $$(".steps i").forEach((e,n)=>e.classList.toggle("on",n<=i));$("count").textContent=(i+1)+"/4";
  if(i===3)summary();scrollTo(0,0);
}
let step=0;
function finish(j){
  say("");
  $("dl").href=j.apk;$("rname").textContent=$("name").value.trim();$("rpkg").textContent=$("id").value.trim();
  $("rmeta").textContent="Versi "+$("ver").value.trim()+(j.size?"  |  "+(j.size<1048576?Math.max(1,Math.round(j.size/1024))+" KB":(j.size/1048576).toFixed(1)+" MB"):"");
  const pic=icon?Object.assign(document.createElement("img"),{src:"data:image/png;base64,"+icon.small,alt:""}):document.querySelector(".logo svg").cloneNode(true);
  $("ricon").replaceChildren(pic);
  $("done").querySelector(".result>p").textContent="Selesai dalam "+loading.seconds+" detik";
  $("done").parentElement.classList.add("finished");$("done").hidden=false;scrollTo(0,0);
}
$("again").onclick=()=>{
  for(const k of ["url","code","files","icon","vcode"])$(k).value="";
  $("name").value="App Saya";$("id").value="com.saya.app";$("ver").value="1.0.0";
  clearSplash();$("splashcode").value="";document.querySelector("[name=orient][value=portrait]").checked=true;clearIcon();
  boxes.forEach(c=>c.checked=false);label();
  $("url").oninput();$("code").oninput();$("files").onchange();
  $("done").hidden=true;$("done").parentElement.classList.remove("finished");say("");tab("url");go(0);
};
const err=document.createElement("p");err.id="err";err.setAttribute("role","alert");
function clearError(){
  $$(".invalid").forEach(e=>e.classList.remove("invalid"));$$("[aria-invalid]").forEach(e=>e.removeAttribute("aria-invalid"));
  err.remove();$("urlnote").hidden=false;
}
function problem(i){
  if(i===0){
    if(mode==="url"){
      if(!$("url").value)return["url","Masukkan alamat URL"];
      return chk.state==="bad"?["url",chk.title]:chk.state==="load"?["url","Alamat sedang diperiksa"]:null;
    }
    if(mode==="code")return $("code").value.trim()?null:["code","Masukkan kode HTML"];
    const fs=[...$("files").files];
    if(!fs.length)return["files","Pilih berkas proyek"];
    if(fs.length===1&&isZip(fs[0]))return zip.state==="ok"?null:["files",zip.state==="load"?"ZIP sedang diperiksa":zip.error];
    if(fs.some(isZip))return["files","Pilih satu berkas ZIP saja"];
    return fs.some(f=>f.name==="index.html")?null:["files","Sertakan berkas index.html"];
  }
  if(i===1){
    if(!icon)return["icon","Tambahkan gambar aplikasi"];
    if(!$("name").value.trim())return["name","Masukkan nama aplikasi"];
    if(!/^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)+$/.test($("id").value.trim()))return["id","Format ID paket: com.saya.app"];
    if(!/^[0-9A-Za-z._-]{1,30}$/.test($("ver").value.trim()))return["ver","Format versi: 1.0.0"];
    const c=$("vcode").value.trim();
    if(c&&!(/^[0-9]{1,10}$/.test(c)&&+c>=1&&+c<=2100000000))return["vcode","Kode versi: angka 1–2100000000"];
  }
  return null;
}
function next(i){
  clearError();
  const p=problem(step);
  if(!p){go(i);return}
  const el=$(p[0]),box=el.closest(".inbox,.editor,.drop,.iconpick")||el;
  box.classList.add("invalid");el.setAttribute("aria-invalid","true");
  err.innerHTML='<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="M12 7.5v5.5M12 16.5h.01"/></svg><span></span>';
  err.lastChild.textContent=p[1];
  document.body.append(err);clearTimeout(errTimer);errTimer=setTimeout(()=>{err.remove();$("urlnote").hidden=false},1700);if(p[0]==="url")$("urlnote").hidden=true;
  if(el.type!=="file")el.focus({preventScroll:true});
  box.scrollIntoView({block:"center",behavior:"smooth"});
}
$$(".next").forEach(b=>b.onclick=()=>b.classList.contains("back")?go(+b.dataset.go):next(+b.dataset.go));
["input","change"].forEach(t=>document.addEventListener(t,e=>{if(e.target.id&&e.target.type!=="checkbox")clearError()}));
$$(".tab").forEach(t=>t.addEventListener("click",clearError));
go(0);
function square(img,size,inner){
  const c=document.createElement("canvas");c.width=c.height=size;
  const x=c.getContext("2d"),s=Math.min(img.width,img.height),sx=(img.width-s)/2,sy=(img.height-s)/2;
  x.drawImage(img,sx,sy,s,s,0,0,size,size);
  if(inner){const o=(size-inner)/2;x.clearRect(o,o,inner,inner);x.drawImage(img,sx,sy,s,s,o,o,inner,inner)}
  return c.toDataURL("image/png");
}
const clearIcon=()=>{icon=null;$("icon").value="";$("iconimg").hidden=true;$("iconimg").removeAttribute("src");$("iconph").style.display="";$("iconnote").textContent="PNG atau JPG\nRasio 1:1 (persegi)"};
$("icon").onchange=()=>{
  const f=$("icon").files[0];if(!f)return;
  const img=new Image();
  img.onload=()=>{
    if(img.width!==img.height){URL.revokeObjectURL(img.src);clearIcon();return say("Gambar harus berasio 1:1 (persegi)",true)}
    const small=square(img,192);icon={small:small.split(",")[1],large:square(img,432,288).split(",")[1]};
    $("iconimg").src=small;$("iconimg").hidden=false;$("iconph").style.display="none";$("iconnote").textContent="Gambar siap digunakan\n"+img.width+" × "+img.height+" piksel";URL.revokeObjectURL(img.src);
  };
  img.onerror=()=>say("Gunakan berkas JPG atau PNG",true);
  img.src=URL.createObjectURL(f);
};
const htmlMark=on=>$("splashimg").parentNode.classList.toggle("ishtml",on);
const clearSplash=()=>{htmlMark(false);splash=null;splashHtml=null;$("splashnote").textContent="Foto atau HTML · 2-3 detik\n1080 × 1920 piksel";$("splash").value="";$("splashimg").hidden=true;$("splashimg").removeAttribute("src");$("splashph").style.display="";$("nosplash").hidden=true};
$("nosplash").onclick=clearSplash;
$("splash").onchange=()=>{
  const f=$("splash").files[0];if(!f)return;
  if(/\.html?$/i.test(f.name)||f.type==="text/html")return pickHtml(f);
  const img=new Image();
  img.onload=()=>{
    if(img.width!==1080||img.height!==1920){URL.revokeObjectURL(img.src);clearSplash();return say("Ukuran foto harus 1080 × 1920 piksel",true)}
    const c=document.createElement("canvas");c.width=1080;c.height=1920;
    const x=c.getContext("2d");x.fillStyle="#000";x.fillRect(0,0,c.width,c.height);x.drawImage(img,0,0,c.width,c.height);
    const url=c.toDataURL("image/jpeg",.92);splash=url.split(",")[1];splashHtml=null;htmlMark(false);$("splashnote").textContent="Foto siap digunakan\n1080 × 1920 piksel · 2-3 detik";
    $("splashimg").src=url;$("splashimg").hidden=false;$("splashph").style.display="none";$("nosplash").hidden=false;URL.revokeObjectURL(img.src);
  };
  img.onerror=()=>say("Gunakan berkas JPG atau PNG",true);
  img.src=URL.createObjectURL(f);
};
// Warna latar APK: warna tepi splash, jika tidak ada dari HTML splash atau ikon
const hex=a=>"#"+a.map(v=>Math.round(v).toString(16).padStart(2,"0")).join("");
function edgeColor(src){
  return new Promise(ok=>{
    const img=new Image();
    img.onload=()=>{
      const n=64,c=document.createElement("canvas");c.width=c.height=n;
      const x=c.getContext("2d");x.drawImage(img,0,0,n,n);
      const d=x.getImageData(0,0,n,n).data,groups={};
      for(let py=0;py<n;py++)for(let px=0;px<n;px++){
        if(px>3&&px<n-4&&py>3&&py<n-4)continue;
        const i=(py*n+px)*4;if(d[i+3]<250)continue;
        const k=(d[i]>>5)+","+(d[i+1]>>5)+","+(d[i+2]>>5),g=groups[k]||(groups[k]=[0,0,0,0]);
        g[0]+=d[i];g[1]+=d[i+1];g[2]+=d[i+2];g[3]++;
      }
      const top=Object.values(groups).sort((p,q)=>q[3]-p[3])[0];
      ok(top?hex([top[0]/top[3],top[1]/top[3],top[2]/top[3]]):"");
    };
    img.onerror=()=>ok("");
    img.src=src;
  });
}
function htmlColor(b64){
  const t=new TextDecoder().decode(Uint8Array.from(atob(b64),c=>c.charCodeAt(0)));
  const m=t.match(/name=["']theme-color["'][^>]*content=["'](#[0-9a-f]{6})["']/i)
    ||t.match(/(?:^|[\s}>,])(?:html|body)\b[^{}<]*\{[^}]*?background(?:-color)?\s*:[^;}]*?(#[0-9a-f]{6})/i);
  return m?m[1]:"";
}
async function bgColor(){
  if(splash)return edgeColor("data:image/jpeg;base64,"+splash);
  if(splashHtml&&htmlColor(splashHtml))return htmlColor(splashHtml);
  return icon?edgeColor("data:image/png;base64,"+icon.large):"";
}
// Splash HTML: satu berkas, maksimal 2 MB
function pickHtml(f){
  if(f.size>2*1048576){clearSplash();return say("Ukuran HTML maksimal 2 MB",true)}
  const r=new FileReader();
  r.onload=()=>{splashHtml=r.result.split(",")[1]||null;splash=null;
    $("splashimg").src=HTML_MARK;$("splashimg").hidden=false;$("splashph").style.display="none";htmlMark(true);
    $("splashnote").textContent="HTML siap digunakan\n"+f.name+" · 2-3 detik";$("nosplash").hidden=false};
  r.readAsDataURL(f);
}
$("make").onclick=async()=>{
  busy(true);say("");
  try{
    const r=await fetch("/build",{method:"POST",headers:{"X-W2A":"1"},body:JSON.stringify({job:loading.job,
      url:mode==="url"?siteUrl():"",code:mode==="code"?$("code").value:"",
      files:mode==="files"?await Promise.all([...$("files").files].map(read)):[],
      name:$("name").value.trim(),id:$("id").value.trim(),version:$("ver").value.trim(),vcode:$("vcode").value.trim(),icon,splash,splashHtml,bg:await bgColor(),orient:document.querySelector("[name=orient]:checked").value,perms:boxes.filter(c=>c.checked).map(c=>c.value)})});
    const j=await r.json();
    if(j.error)throw Error(j.error);
    await loading.done();finish(j);location.href=j.apk;
  }catch(e){say(e.message,true)}
  busy(false);
};

// Pilihan splash screen: Foto / HTML, lalu File / Kode
(()=>{
  const input=$("splash"),card=input.closest(".iconpick");
  const svg=p=>'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round">'+p+'</svg>';
  const opt=(go,icon,title,sub)=>'<button type="button" class="opt" data-go="'+go+'"><span>'+svg(icon)+'</span><span><b>'+title+'</b><small>'+sub+'</small></span><i>›</i></button>';
  const el=document.createElement("div");el.id="sheet";el.hidden=true;
  el.innerHTML='<div class="panel" role="dialog" aria-modal="true" aria-labelledby="sheettitle"><div class="bar"><button type="button" data-go="back" aria-label="Kembali">‹</button><h3 id="sheettitle"></h3><button type="button" data-go="close" aria-label="Tutup">×</button></div>'+
    '<div data-v="main">'+opt("foto",'<rect x="3" y="4" width="18" height="16" rx="2"/><circle cx="8.5" cy="9.5" r="1.5"/><path d="M4 18l5-5 4 4 3-3 4 4"/>',"Foto","JPG atau PNG · 1080 × 1920")+opt("html",'<path d="M8 7l-5 5 5 5M16 7l5 5-5 5"/>',"HTML","Splash dari berkas atau kode")+'</div>'+
    '<div data-v="html">'+opt("file",'<path d="M14 3H6v18h12V7zM14 3v4h4"/>',"File","Unggah berkas .html · maksimal 2 MB")+opt("code",'<path d="M9 8l-4 4 4 4M15 8l4 4-4 4"/>',"Kode","Tempel atau ketik kode HTML")+'</div>'+
    '<div data-v="code"><textarea id="splashcode" rows="10" aria-label="Kode HTML splash" placeholder="&lt;!doctype html&gt;&#10;&lt;html&gt;&#10;  ...&#10;&lt;/html&gt;" autocomplete="off" autocorrect="off" autocapitalize="off" spellcheck="false"></textarea><p class="err" hidden></p><button type="button" class="use" data-go="use">Gunakan kode</button></div></div>';
  document.body.append(el);
  const code=el.querySelector("textarea"),err=el.querySelector(".err"),use=el.querySelector(".use");
  const TITLE={main:"Splash screen",html:"Splash HTML",code:"Kode HTML"};
  let view="main";
  const show=v=>{view=v;el.hidden=false;$("sheettitle").textContent=TITLE[v];
    el.querySelectorAll("[data-v]").forEach(n=>n.hidden=n.dataset.v!==v);
    el.querySelector("[data-go=back]").style.visibility=v==="main"?"hidden":"visible";
    err.hidden=true;use.disabled=!code.value.trim()};
  const close=()=>{el.hidden=true};
  const pick=accept=>{close();input.accept=accept;input.value="";input.click()};
  card.addEventListener("click",e=>{if(e.target===input)return;e.preventDefault();show("main")});
  code.oninput=()=>{use.disabled=!code.value.trim();err.hidden=true};
  const save=()=>{
    let page=code.value.trim();
    if(!/<meta[^>]+charset/i.test(page)){const m='<meta charset="utf-8">',at=page.match(/<head[^>]*>|<!doctype[^>]*>/i);page=at?page.replace(/<head[^>]*>/i.test(page)?/<head[^>]*>/i:/<!doctype[^>]*>/i,t=>t+m):m+page}
    const bytes=new TextEncoder().encode(page);
    const fail=t=>{err.textContent=t;err.hidden=false};
    if(!/<[a-z!][^>]*>/i.test(code.value))return fail("Kode HTML belum valid");
    if(bytes.length>2*1048576)return fail("Ukuran kode maksimal 2 MB");
    let s="";for(let i=0;i<bytes.length;i+=32768)s+=String.fromCharCode(...bytes.subarray(i,i+32768));
    splashHtml=btoa(s);splash=null;input.value="";
    $("splashimg").src=HTML_MARK;$("splashimg").hidden=false;$("splashph").style.display="none";htmlMark(true);
    $("splashnote").textContent="HTML siap digunakan\nDari kode · 2-3 detik";$("nosplash").hidden=false;close();
  };
  el.onclick=e=>{
    if(e.target===el)return close();
    const b=e.target.closest("[data-go]");if(!b)return;
    const go=b.dataset.go;
    if(go==="close")close();
    else if(go==="back")show(view==="code"?"html":"main");
    else if(go==="foto")pick("image/png,image/jpeg");
    else if(go==="file")pick(".html,.htm,text/html");
    else if(go==="html"||go==="code")show(go);
    else if(go==="use")save();
  };
  addEventListener("keydown",e=>{if(e.key==="Escape")close()});
  $("nosplash").addEventListener("click",()=>{code.value=""});
})();
