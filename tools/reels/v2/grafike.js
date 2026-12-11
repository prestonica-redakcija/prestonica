// Grafike v2. Poziv: GR[tip](g, a, L, p): g = okvir 438x316, a = sekunde od početka vesti, L = trajanje vesti, p = spec.grafika
// Vremena u p (t_*) su sekunde od početka vesti, uskladi ih sa rečima naracije (glas_XX.words.json).
function once(g,html){ if(!g.dataset.ok){ g.innerHTML=html; g.dataset.ok=1; } }
// ulaz: blagi rast iz centra (0,94 -> 1), nikad ne izlazi iz okvira grafike
function inn(el,a,t,dy){ const e=eo((a-t)/0.45); el.style.opacity=e; el.style.transformOrigin='50% 50%'; el.style.transform='scale('+(0.94+0.06*e)+')'; return e; }
const BOLT='<svg width="18" height="18" viewBox="0 0 24 24"><path d="M13 2 4 14h7l-1 8 9-12h-7z" fill="#fff"/></svg>';
const WARN='<svg width="20" height="20" viewBox="0 0 24 24"><path d="M12 3 2 21h20z" fill="none" stroke="#0b1428" stroke-width="2.4" stroke-linejoin="round"/><path d="M12 10v5" stroke="#0b1428" stroke-width="2.4" stroke-linecap="round"/><circle cx="12" cy="18" r="1.3" fill="#0b1428"/></svg>';

// 1. Imena u medijima + pečat + rok  p:{naslov, imena:[..2], t_imena:[..], pecat, t_pecat, rok:{mesec, dan, label, value, sub, t}}
GR.imena=function(g,a,L,p){
 once(g,`<div class="p glass gz" id="${g.id}a" style="top:0;height:176px">
   <div class="lbl">${p.naslov}</div>
   ${p.imena.map((n,k)=>`<div class="row" id="${g.id}n${k}" style="margin-top:${k?10:14}px"><span class="num">${k+1}</span><span class="nm">${n}</span></div>`).join('')}
   <div style="margin-top:14px"><span class="stamp" id="${g.id}s">${p.pecat}</span></div></div>
  <div class="p glass gz" id="${g.id}b" style="top:190px;height:122px;display:flex;align-items:center;gap:16px">
   <div class="cal"><b>${p.rok.mesec}</b><span>${p.rok.dan}</span></div>
   <div><div class="lbl">${p.rok.label}</div><div class="val" style="margin-top:8px">${p.rok.value}</div><div class="sm yel" style="font-weight:800">${p.rok.sub}</div></div></div>`);
 inn(document.getElementById(g.id+'a'),a,0.5);
 p.imena.forEach((n,k)=>{const e=eo((a-p.t_imena[k])/0.45),el=document.getElementById(g.id+'n'+k); el.style.opacity=e; el.style.transform='translateX('+(18*(1-e))+'px)'});
 const s=document.getElementById(g.id+'s'), q=(a-p.t_pecat)/0.35; s.style.opacity=cl(q*3); s.style.transform='rotate(-4deg) scale('+(q<0?1.35:1.35-0.35*eb(q))+')';
 inn(document.getElementById(g.id+'b'),a,p.rok.t,24);
};

// 2. Struja: zahtev, upozorenje, brojač dana  p:{a:{lbl,ttl,t}, b:{ttl,sub,t}, c:{value,unit,lbl,sub,t,blokova}}
GR.struja=function(g,a,L,p){
 const nb=p.c.blokova||20;
 once(g,`<div class="p glass gz row" id="${g.id}a" style="top:0;height:66px"><span class="ic" style="background:var(--red)">${BOLT}</span><div><div class="lbl">${p.a.lbl}</div><div class="ttl" style="margin-top:6px">${p.a.ttl}</div></div></div>
  <div class="p gz row" id="${g.id}b" style="top:76px;height:66px;background:var(--yel);color:var(--navy);border-radius:14px"><span class="ic" style="background:rgba(11,20,40,.08)">${WARN}</span><div><div class="ttl" style="color:var(--navy)">${p.b.ttl}</div><div class="sm" style="color:rgba(11,20,40,.75);font-weight:700;margin-top:3px">${p.b.sub}</div></div></div>
  <div class="p glass gz" id="${g.id}c" style="top:152px;height:162px">
   <div class="lbl">${p.c.lbl}</div>
   <div style="display:flex;align-items:baseline;margin-top:10px"><span class="huge yel" id="${g.id}v">0</span><span class="unit">${p.c.unit}</span></div>
   <div class="blk" id="${g.id}k">${'<i></i>'.repeat(nb)}</div>
   <div class="sm" style="margin-top:9px">${p.c.sub}</div></div>`);
 inn(document.getElementById(g.id+'a'),a,p.a.t);
 const b=document.getElementById(g.id+'b'); const e=eo((a-p.b.t)/0.4); b.style.opacity=e; b.style.transform='scale('+(0.92+0.08*eo((a-p.b.t)/0.45))+')';
 inn(document.getElementById(g.id+'c'),a,p.c.t,20);
 const f=eo((a-p.c.t-0.2)/1.2); document.getElementById(g.id+'v').textContent=Math.round(p.c.value*f);
 [...document.getElementById(g.id+'k').children].forEach((i,k)=>{ const on=k< Math.round(nb*f); const drain=(a>p.c.t+2.2)? k>=nb-Math.floor((a-p.c.t-2.2)*3):false; i.style.background= on? (drain?'rgba(255,255,255,.14)':(k<4?'#ff5466':'var(--yel)')):'rgba(255,255,255,.14)'; });
};

// 3. Mapa Srbije sa mestom + tri broja  p:{grad, x, y, t_pin, stats:[[broj, opis, t], ...]}
GR.mapa=function(g,a,L,p){
 const sc=0.335;
 once(g,`<div class="p glass gz bgp" id="${g.id}a" style="top:0;height:316px;padding:0"></div>
  <svg class="gz bgp" id="${g.id}m" style="position:absolute;left:8px;top:14px" width="${Math.ceil(640*sc)}" height="${Math.ceil(862*sc)}" viewBox="0 0 640 862">
   <path id="${g.id}path" d="${window.SRB_PATH}" fill="rgba(255,255,255,.05)" stroke="rgba(255,255,255,.85)" stroke-width="4" stroke-linejoin="round"/>
   <circle cx="275" cy="276" r="9" fill="#9fb3e6"/>
   <g id="${g.id}pin"><circle id="${g.id}r1" cx="${p.x}" cy="${p.y}" r="20" fill="none" stroke="#ff3b4e" stroke-width="5"/><circle id="${g.id}r2" cx="${p.x}" cy="${p.y}" r="20" fill="none" stroke="#ff3b4e" stroke-width="5"/><circle cx="${p.x}" cy="${p.y}" r="15" fill="#ff3b4e" stroke="#fff" stroke-width="5"/></g>
  </svg>
  <div class="gz" id="${g.id}lb" style="position:absolute;left:${8+(p.x)*sc+14}px;top:${14+p.y*sc+12}px;font:900 12px/1 Inter;letter-spacing:.14em;background:var(--red);padding:5px 7px;border-radius:4px;white-space:nowrap">${p.grad.toUpperCase()}</div>
  <div class="gz" style="position:absolute;left:${8+275*sc+8}px;top:${14+276*sc-22}px;font:700 9.5px/1 Inter;letter-spacing:.12em;color:rgba(255,255,255,.75)" id="${g.id}bg">BEOGRAD</div>
  ${p.stats.map((s,k)=>`<div class="stat gz" id="${g.id}s${k}" style="top:${18+k*98}px"><b class="${k===1?'':'yel'}">${s[0]}</b><small>${s[1]}</small></div>`).join('')}`);
 const P=document.getElementById(g.id+'path'); const len=P.getTotalLength(); P.style.strokeDasharray=len; P.style.strokeDashoffset=len*(1-eio((a-0.5)/1.6));
 const pin=document.getElementById(g.id+'pin'), d=eo((a-p.t_pin)/0.5); pin.style.opacity=cl((a-p.t_pin)/0.15); pin.style.transform='translateY('+(-60*(1-d))+'px)';
 [1,2].forEach(k=>{const r=document.getElementById(g.id+'r'+k), q=((a-p.t_pin)*0.8+k/2)%1; r.setAttribute('r',20+q*70); r.style.opacity=(a>p.t_pin?1:0)*(1-q)});
 inn(document.getElementById(g.id+'lb'),a,p.t_pin+0.3,8); inn(document.getElementById(g.id+'bg'),a,1.6,0);
 p.stats.forEach((s,k)=>{ inn(document.getElementById(g.id+'s'+k),a,s[2],16); });
};

// 4. Vremenska linija + brojač  p:{lbl, tacke:[[god, opis, glavna, t], ...], c:{value, unit, lbl, sub, t}}
GR.linija=function(g,a,L,p){
 const xs=[22,203,384]; // tačke u panelu (širina 438, padding 16)
 once(g,`<div class="p glass gz" id="${g.id}a" style="top:0;height:150px;padding:14px 16px">
   <div class="lbl">${p.lbl}</div>
   <div id="${g.id}ln" style="position:absolute;left:24px;top:76px;height:3px;width:0;background:linear-gradient(90deg,rgba(255,255,255,.5),#fff 50%,rgba(255,255,255,.5))"></div>
   ${p.tacke.map((q,k)=>`<div id="${g.id}t${k}"><div style="position:absolute;left:${xs[k]+12}px;top:${q[2]?70:71}px;width:${q[2]?15:12}px;height:${q[2]?15:12}px;margin-left:${q[2]?-7.5:-6}px;border-radius:50%;background:${q[2]?'var(--red)':'#fff'};box-shadow:${q[2]?'0 0 0 6px rgba(224,40,60,.3)':'none'}"></div>
     <div class="tl-y" style="${k===0?'left:'+(xs[k])+'px':k===2?'right:'+(438-xs[k]-24)+'px':'left:'+(xs[k]+12)+'px;transform:translateX(-50%)'};top:${q[2]?36:42}px;${q[2]?'font-size:30px;color:#ff5466':''}">${q[0]}</div>
     <div class="tl-l" style="${k===0?'left:'+xs[k]+'px':k===2?'right:'+(438-xs[k]-24)+'px;text-align:right':'left:'+(xs[k]+12-64)+'px;text-align:center'};top:92px">${q[1]}</div></div>`).join('')}
  </div>
  <div class="p glass gz" id="${g.id}c" style="top:162px;height:152px">
   <div class="lbl">${p.c.lbl}</div>
   <div style="display:flex;align-items:baseline;margin-top:10px"><span class="huge" id="${g.id}v">0</span><span class="unit">${p.c.unit}</span></div>
   <svg width="406" height="16" style="display:block;margin-top:8px"><path id="${g.id}z" d="${(()=>{let s='M0 8';for(let x=10;x<=406;x+=10)s+=' L'+x+' '+((x/10)%2?2:14);return s})()}" fill="none" stroke="#ffd166" stroke-width="2.5" stroke-linejoin="round"/></svg>
   <div class="sm" style="margin-top:6px">${p.c.sub}</div></div>`);
 inn(document.getElementById(g.id+'a'),a,0.5);
 const ln=document.getElementById(g.id+'ln'); ln.style.width=(390*eio((a-0.8)/1.2))+'px';
 p.tacke.forEach((q,k)=>{ const el=document.getElementById(g.id+'t'+k); const e=eo((a-q[3])/0.4); el.style.opacity=e; });
 inn(document.getElementById(g.id+'c'),a,p.c.t,20);
 const f=eo((a-p.c.t-0.1)/1.1); document.getElementById(g.id+'v').textContent=Math.round(p.c.value*f);
 const z=document.getElementById(g.id+'z'), zl=z.getTotalLength(); z.style.strokeDasharray=zl; z.style.strokeDashoffset=zl*(1-f);
};

// 5. Osobe iz vesti: prave fotografije (1 ili 2), ime i uloga; uz jednu osobu do dva broja desno
//    p:{osobe:[{src, ime, uloga, t, poz}] (1 do 3 osobe), stats:[[broj, opis, t], ...]}  (poz = object-position, npr. "50% 20%")
GR.osobe=function(g,a,L,p){
 const two=p.osobe.length>1, tri=p.osobe.length>2, w=tri?138:(two?213:206);
 once(g,p.osobe.map((o,k)=>`<div class="p gz oc" id="${g.id}o${k}" style="left:${tri?k*150:(two?k*225:0)}px;top:0;width:${w}px;height:316px;padding:0">
    <img src="${o.src}" style="object-position:${o.poz||'50% 25%'}">
    <div class="on"><div class="nm2"${tri?' style="font-size:13px;white-space:normal;line-height:1.1"':''}>${o.ime}</div><div class="sm" style="margin-top:3px">${o.uloga}</div></div></div>`).join('')
  + (two?'':(p.stats||[]).map((s,k)=>`<div class="p glass gz" id="${g.id}s${k}" style="left:218px;width:220px;top:${k*164}px;height:152px">
    <div class="lbl">${s[1]}</div><div class="big2 yel" style="margin-top:12px">${s[0]}</div></div>`).join('')));
 p.osobe.forEach((o,k)=>inn(document.getElementById(g.id+'o'+k),a,o.t??0.5));
 if(!two)(p.stats||[]).forEach((s,k)=>inn(document.getElementById(g.id+'s'+k),a,s[2]));
};

// 6. Brojke: do tri reda sa velikim brojem i opisom  p:{stats:[[broj, jedinica, opis, t, istaknut], ...]}
GR.brojke=function(g,a,L,p){
 const n=p.stats.length, h=n>2?96:146, gap=(316-n*h)/(n-1||1);
 once(g,p.stats.map((s,k)=>`<div class="p glass gz row" id="${g.id}b${k}" style="top:${k*(h+gap)}px;height:${h}px;gap:14px">
   <div style="flex:none;display:flex;align-items:baseline"><span class="big2 ${s[4]?'yel':''}">${s[0]}</span><span class="unit" style="font-size:18px">${s[1]}</span></div>
   <div class="sm" style="margin:0;font-size:12px;font-weight:700;color:rgba(255,255,255,.82)">${s[2]}</div></div>`).join(''));
 p.stats.forEach((s,k)=>inn(document.getElementById(g.id+'b'+k),a,s[3]));
};

// 7. Naselja: naslov + oznake mesta koje se pale dok se izgovaraju  p:{lbl, ttl, stavke:[[ime, t], ...], napomena:[tekst, t]}
GR.naselja=function(g,a,L,p){
 once(g,`<div class="p glass gz" id="${g.id}a" style="top:0;height:84px"><div class="lbl">${p.lbl}</div><div class="ttl" style="margin-top:9px;font-size:21px">${p.ttl}</div></div>
  <div class="p glass gz" id="${g.id}b" style="top:96px;height:220px"><div class="chips">${p.stavke.map((s,k)=>`<span id="${g.id}c${k}">${s[0]}</span>`).join('')}</div>
  ${p.napomena?`<div class="sm" id="${g.id}n" style="position:absolute;left:16px;right:16px;bottom:14px;font-weight:700">${p.napomena[0]}</div>`:''}</div>`);
 inn(document.getElementById(g.id+'a'),a,0.5); inn(document.getElementById(g.id+'b'),a,(p.stavke[0]||[0,1])[1]-0.4);
 p.stavke.forEach((s,k)=>{const el=document.getElementById(g.id+'c'+k), e=eo((a-s[1])/0.35); el.style.opacity=0.25+0.75*e; el.classList.toggle('hot',a>=s[1]);});
 if(p.napomena){const el=document.getElementById(g.id+'n'); el.style.opacity=eo((a-p.napomena[1])/0.4);}
};
