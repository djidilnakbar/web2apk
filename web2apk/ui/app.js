
const $=i=>document.getElementById(i),$$=s=>[...document.querySelectorAll(s)];
let mode="url";
function tab(m){mode=m;$$(".tab").forEach(t=>t.classList.toggle("on",t.dataset.m===m));$$("[data-p]").forEach(p=>p.hidden=p.dataset.p!==m)}
$$(".tab").forEach(t=>t.onclick=()=>tab(t.dataset.m));tab("url");
const boxes=$$("[type=checkbox]"),label=()=>{$("all").textContent=boxes.every(c=>c.checked)?"Hapus semua":"Pilih semua";$("jumlah").textContent=boxes.filter(c=>c.checked).length+" dari "+boxes.length+" izin dipilih"};
boxes.forEach(c=>c.onchange=label);
$("all").onclick=()=>{const v=!boxes.every(c=>c.checked);boxes.forEach(c=>c.checked=v);label()};
const read=f=>new Promise((ok,no)=>{const r=new FileReader();r.onload=()=>ok({name:f.name,data:r.result.split(",")[1]||""});r.onerror=no;r.readAsDataURL(f)});
const spin='<svg class="spin" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M21 12a9 9 0 11-9-9"/></svg>',bolt=$("make").querySelector("svg").outerHTML;
const say=(t,e)=>{$("msg").textContent=t;$("msg").className=e?"err":""};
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
let icon=null;
// "https://" tampil sebagai label tetap, jadi kolom hanya berisi sisa alamat
const PRE="https://",fixUrl=v=>v.replace(/\s/g,"").replace(/^(?:https?:\/*|[a-z]{0,6}:?\/\/|\/+)+/i,"");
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
  if(fs.some(isZip))return note("Pilih satu ZIP saja, tanpa file lain","bad");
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
  icon=null;$("iconimg").hidden=true;$("iconimg").removeAttribute("src");$("iconph").style.display="";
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
      if(!$("url").value)return["url","Masukkan URL terlebih dahulu"];
      return chk.state==="bad"?["url",chk.title]:chk.state==="load"?["url","Tunggu, alamat sedang diperiksa"]:null;
    }
    if(mode==="code")return $("code").value.trim()?null:["code","Masukkan kode HTML terlebih dahulu"];
    const fs=[...$("files").files];
    if(!fs.length)return["files","Masukkan file terlebih dahulu"];
    if(fs.length===1&&isZip(fs[0]))return zip.state==="ok"?null:["files",zip.state==="load"?"Tunggu, ZIP sedang diperiksa":zip.error];
    if(fs.some(isZip))return["files","Pilih satu ZIP saja, tanpa file lain"];
    return fs.some(f=>f.name==="index.html")?null:["files","File index.html wajib disertakan"];
  }
  if(i===1){
    if(!$("name").value.trim())return["name","Nama aplikasi wajib diisi"];
    if(!/^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)+$/.test($("id").value.trim()))return["id","ID paket tidak valid. Contoh: com.saya.app"];
    if(!/^[0-9A-Za-z._-]{1,30}$/.test($("ver").value.trim()))return["ver","Versi wajib diisi. Contoh: 1.0.0"];
    const c=$("vcode").value.trim();
    if(c&&!(/^[0-9]{1,10}$/.test(c)&&+c>=1&&+c<=2100000000))return["vcode","Kode versi harus angka 1 sampai 2100000000"];
  }
  return null;
}
function next(i){
  clearError();
  const p=problem(step);
  if(!p){go(i);return}
  const el=$(p[0]),box=el.closest(".inbox,.editor,.drop")||el;
  box.classList.add("invalid");el.setAttribute("aria-invalid","true");
  err.innerHTML='<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="M12 7.5v5.5M12 16.5h.01"/></svg><span></span>';
  err.lastChild.textContent=p[1];
  box.after(err);if(p[0]==="url")$("urlnote").hidden=true;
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
$("icon").onchange=()=>{
  const f=$("icon").files[0];if(!f)return;
  const img=new Image();
  img.onload=()=>{
    const small=square(img,192);icon={small:small.split(",")[1],large:square(img,432,288).split(",")[1]};
    $("iconimg").src=small;$("iconimg").hidden=false;$("iconph").style.display="none";URL.revokeObjectURL(img.src);
  };
  img.onerror=()=>say("Foto tidak bisa dibaca, pilih JPG atau PNG",true);
  img.src=URL.createObjectURL(f);
};
$("make").onclick=async()=>{
  busy(true);say("");
  try{
    const r=await fetch("/build",{method:"POST",headers:{"X-W2A":"1"},body:JSON.stringify({job:loading.job,
      url:mode==="url"?siteUrl():"",code:mode==="code"?$("code").value:"",
      files:mode==="files"?await Promise.all([...$("files").files].map(read)):[],
      name:$("name").value.trim(),id:$("id").value.trim(),version:$("ver").value.trim(),vcode:$("vcode").value.trim(),icon,perms:boxes.filter(c=>c.checked).map(c=>c.value)})});
    const j=await r.json();
    if(j.error)throw Error(j.error);
    await loading.done();finish(j);location.href=j.apk;
  }catch(e){say(e.message,true)}
  busy(false);
};
