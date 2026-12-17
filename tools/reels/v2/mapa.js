// PLANETA "Isečci" (Daniel 17.12.2026: "Ova prva verzija iseći mi je najbolja ... koristi nju za dalje. I sve drugo na istom formatu").
// Uvod: planeta levo, vesti u isečcima oko nje (gornji levi ugao, oko luka, gore), zaron u prvu vest.
// Između vesti: vest se skupi u karticu i vrati u svoju čiodu, let po mapi do sledećeg mesta (ruta, "SLEDEĆE"), kartica izađe iz čiode i otvori vest.
// Odjava: kamera se povuče na planetu sa celom rutom dana, PRESTONICA. i prestonica.rs.
// Vremena (TL) računa napravi.py (ista vremena koristi i muzika), ovde se samo crta.
const MP=%MAPA%, GEO=%GEO%;
const D2R=Math.PI/180, lerp=(a,b,x)=>a+(b-a)*x, seg=(t,a,b)=>cl((t-a)/(b-a)), ei=x=>Math.pow(cl(x),3),
 e5=x=>{x=cl(x);return x<.5?16*x**5:1-Math.pow(-2*x+2,5)/2};
const MS=MP.stories, L=MS.map(s=>s.ll);
const REV=TL.REV, TF=TL.TF, TDV=TL.TDV, TC1=TL.TC1, TX1=TL.TX1, TS1=TL.TS1, TB=TL.TB, TR=TL.TR, TA=TL.TA, TX=TL.TX, TSS=TL.TS, TBO=TL.TBO;
// raspored isečaka: planeta levo (G), isečci oko nje, oznake na sidrima u sigurnoj zoni
const GX=140, GY=490, PR=225, GAP=11;
const SECT=N>=4?[[-158,-82],[-82,-18],[-18,46],[46,142]]:N===3?[[-158,-60],[-60,30],[30,142]]:N===2?[[-150,-20],[-20,140]]:[[-150,140]];
const ANCH=N>=4?[[130,245],[380,250],[380,500],[300,705]]:N===3?[[150,245],[390,330],[300,700]]:N===2?[[330,262],[350,610]]:[[350,400]];
function dang(a,b){const f=p=>[Math.cos(p[1]*D2R)*Math.cos(p[0]*D2R),Math.cos(p[1]*D2R)*Math.sin(p[0]*D2R),Math.sin(p[1]*D2R)];const x=f(a),y=f(b);return Math.acos(Math.min(1,x[0]*y[0]+x[1]*y[1]+x[2]*y[2]));}
function slerp(a,b,u){ const f=p=>[Math.cos(p[1]*D2R)*Math.cos(p[0]*D2R),Math.cos(p[1]*D2R)*Math.sin(p[0]*D2R),Math.sin(p[1]*D2R)];
 const pa=f(a),pb=f(b); let d=Math.acos(Math.min(1,pa[0]*pb[0]+pa[1]*pb[1]+pa[2]*pb[2])); if(d<1e-6) return a.slice();
 const s1=Math.sin((1-u)*d)/Math.sin(d), s2=Math.sin(u*d)/Math.sin(d); const v=[pa[0]*s1+pb[0]*s2,pa[1]*s1+pb[1]*s2,pa[2]*s1+pb[2]*s2];
 return [Math.atan2(v[1],v[0])/D2R, Math.asin(v[2])/D2R];}
// težište svih mesta (za uvod i odjavu)
const CEN=(()=>{let x=0,y=0,z=0; L.forEach(p=>{x+=Math.cos(p[1]*D2R)*Math.cos(p[0]*D2R);y+=Math.cos(p[1]*D2R)*Math.sin(p[0]*D2R);z+=Math.sin(p[1]*D2R)}); return [Math.atan2(y,x)/D2R, Math.atan2(z,Math.hypot(x,y))/D2R];})();
const GLL=[CEN[0]-2, Math.max(-30,Math.min(50,CEN[1]-8))];
// blizina: mesto u Srbiji i okolini -> blizak kadar (cela Srbija), dalje -> kadar Evrope
const BG=[20.46,44.82], RZ=L.map(p=>dang(p,BG)>0.14?1150:5200);
const OG={cx:270,cy:440,R:150};
function cam(t){
 let lon,lat,R,cx=GX,cy=GY;
 if(t<TS1+0.3){
  const s=eo(seg(t,0,1.6)); lon=lerp(GLL[0]-130,GLL[0],s); lat=lerp(15,GLL[1],s); R=PR*lerp(.55,1,eo(seg(t,0,0.7)));
  lon+=4*Math.sin(t*0.6)*seg(t,1.6,2)*(1-seg(t,TF,TF+0.3));
  const f=eio(seg(t,TF,TDV)); if(f>0){ const ll=slerp([lon,lat],L[0],f); lon=ll[0]; lat=ll[1]; R=PR*lerp(1,1.12,f); }
  const d=e5(seg(t,TDV,TC1+0.15)); if(d>0){ R=Math.exp(lerp(Math.log(PR*1.12),Math.log(RZ[0]),d)); cx=lerp(GX,270,d); cy=lerp(GY,640,d); lon=L[0][0]; lat=L[0][1]; }
  return {lon,lat,R,cx,cy};
 }
 if(t>=TBO+0.3){ // odjava: povlačenje na planetu sa celom rutom
  const u=e5(seg(t,TBO+0.3,TBO+1.6)); const ll=slerp(L[N-1],CEN,u); const rot=Math.max(0,t-TBO-1.6)*2.5;
  return {lon:ll[0]+rot,lat:ll[1],R:Math.exp(lerp(Math.log(RZ[N-1]),Math.log(OG.R),u)),cx:lerp(270,OG.cx,u),cy:lerp(640,OG.cy,u)};
 }
 for(let k=N-1;k>=1;k--){ if(t>=TR[k]){ const u=eio(seg(t,TR[k],TA[k])); const ll=slerp(L[k-1],L[k],u); const d=dang(L[k-1],L[k]);
   const bump=Math.min(1.8,0.55+3*d)*Math.sin(Math.PI*u);
   return {lon:ll[0],lat:ll[1],R:Math.exp(lerp(Math.log(RZ[k-1]),Math.log(RZ[k]),u)-bump),cx:270,cy:640}; } }
 return {lon:L[0][0],lat:L[0][1],R:RZ[0],cx:270,cy:640};
}
// ---------- projekcija i crtanje mape
let CM; function setCam(c){CM=c; CM.sp=Math.sin(CM.lat*D2R); CM.cp=Math.cos(CM.lat*D2R);}
function proj(lon,lat,h){ const l=(lon-CM.lon)*D2R, p=lat*D2R, cp=Math.cos(p), sp=Math.sin(p), c_=Math.cos(l);
 const r=CM.R*(1+(h||0)); let x=r*cp*Math.sin(l), y=r*(CM.cp*sp-CM.sp*cp*c_); const cc=CM.sp*sp+CM.cp*cp*c_;
 if(cc<0 && !h){ const m=Math.hypot(x,y)||1; x=x/m*CM.R; y=y/m*CM.R; }
 return [CM.cx+x, CM.cy-y, cc]; }
const cv=$('map'), MG=cv.getContext('2d'); MG.scale(2,2);
function pat(bg,fg,r){const c=document.createElement('canvas'); c.width=c.height=8; const x=c.getContext('2d'); x.fillStyle=bg; x.fillRect(0,0,8,8); x.fillStyle=fg; x.beginPath(); x.arc(4,4,r,0,7); x.fill(); const p=MG.createPattern(c,'repeat'); p.setTransform(new DOMMatrix().scale(.5)); return p;}
const PAT=pat('#1a2a55','#3a5394',1.25), PAT2=pat('#22336a','#5a74b8',1.35);
const SRB=new Set(GEO.srb);
const STARS=[...Array(140)].map((_,i)=>[(Math.sin(i*91.7)*.5+.5)*540,(Math.sin(i*37.3+1)*.5+.5)*960,(Math.sin(i*13.1)*.5+.5)]);
const CITIES=[['Pariz',2.35,48.86],['Berlin',13.40,52.52],['Rim',12.50,41.90],['Beč',16.37,48.21],['Budimpešta',19.04,47.50],['London',-0.13,51.51],['Atina',23.73,37.98],['Zagreb',15.98,45.81],['Sofija',23.32,42.70],
 ['Subotica',19.67,46.10],['Niš',21.90,43.32],['Kragujevac',20.91,44.01],['Novi Pazar',20.51,43.14],['Čačak',20.35,43.89],['Valjevo',19.89,44.27],['Zrenjanin',20.39,45.38],['Šabac',19.69,44.75],['Smederevo',20.93,44.66],['Novi Sad',19.84,45.25],['Beograd',20.46,44.82]];
function stroke(r){ let f=true; MG.beginPath(); for(let k=0;k<r.length;k+=2){const q=proj(r[k],r[k+1]); if(q[2]<0){f=true;continue} f?MG.moveTo(q[0],q[1]):MG.lineTo(q[0],q[1]); f=false;} MG.stroke(); }
function routePts(a,b,u){ const d=dang(a,b); const H=Math.min(.12,d*0.35); const pts=[]; const M=60;
 for(let k=0;k<=M*u;k++){ const v=k/M; const ll=slerp(a,b,v); pts.push(proj(ll[0],ll[1],H*Math.sin(Math.PI*v)+1e-5)); } return pts; }
function drawMap(t,labels){
 MG.fillStyle='#04070f'; MG.fillRect(0,0,540,960);
 const sa=cl((900-CM.R)/600)*0.9; if(sa>0){ STARS.forEach(([x,y,b])=>{MG.fillStyle='rgba(150,168,206,'+(sa*b*.55)+')'; MG.fillRect(x,y,1,1);}); }
 const gl=MG.createRadialGradient(CM.cx,CM.cy,CM.R*0.92,CM.cx,CM.cy,CM.R*1.22); gl.addColorStop(0,'rgba(90,125,210,.5)'); gl.addColorStop(.35,'rgba(60,90,170,.16)'); gl.addColorStop(1,'rgba(40,60,120,0)');
 MG.fillStyle=gl; MG.beginPath(); MG.arc(CM.cx,CM.cy,CM.R*1.25,0,7); MG.fill();
 const oc=MG.createRadialGradient(CM.cx-CM.R*.3,CM.cy-CM.R*.35,CM.R*.1,CM.cx,CM.cy,CM.R); oc.addColorStop(0,'#0f1c40'); oc.addColorStop(1,'#070d22');
 MG.fillStyle=oc; MG.beginPath(); MG.arc(CM.cx,CM.cy,CM.R,0,7); MG.fill();
 if(CM.R<2500){ MG.strokeStyle='rgba(150,168,206,'+(0.10*cl((2500-CM.R)/1500))+')'; MG.lineWidth=.6;
  for(let lo=-180;lo<180;lo+=15){ const r=[]; for(let la=-85;la<=85;la+=5) r.push(lo,la); stroke(r); }
  for(let la=-75;la<=75;la+=15){ const r=[]; for(let lo=-180;lo<=180;lo+=4) r.push(lo,la); stroke(r); } }
 MG.save(); MG.beginPath(); MG.arc(CM.cx,CM.cy,CM.R,0,7); MG.clip();
 GEO.land.forEach((p,i)=>{ MG.beginPath(); let any=false; p.forEach(r=>{ for(let k=0;k<r.length;k+=2){ const q=proj(r[k],r[k+1]); if(q[2]>0) any=true; k?MG.lineTo(q[0],q[1]):MG.moveTo(q[0],q[1]); } MG.closePath(); });
   if(!any) return; MG.fillStyle=SRB.has(i)?PAT2:PAT; MG.fill('evenodd'); });
 MG.strokeStyle='rgba(150,168,206,'+(0.18+0.22*cl((CM.R-800)/3000))+')'; MG.lineWidth=.6; GEO.borders.forEach(stroke);
 const so=cl((CM.R-700)/1400)+0.6*cl((CM.R-120)/200)*(t>TBO?1:0); if(so>0){ MG.strokeStyle='rgba(214,38,56,'+(.95*Math.min(1,so))+')'; MG.lineWidth=CM.R<500?1:1.4; MG.shadowColor='rgba(214,38,56,.8)'; MG.shadowBlur=8*Math.min(1,so); GEO.outline.forEach(stroke); MG.shadowBlur=0; }
 MG.restore();
 const sh=MG.createRadialGradient(CM.cx-CM.R*.35,CM.cy-CM.R*.4,CM.R*.2,CM.cx,CM.cy,CM.R*1.02); sh.addColorStop(0,'rgba(255,255,255,.05)'); sh.addColorStop(.7,'rgba(0,0,0,0)'); sh.addColorStop(1,'rgba(0,0,0,.45)');
 MG.fillStyle=sh; MG.beginPath(); MG.arc(CM.cx,CM.cy,CM.R,0,7); MG.fill();
 CITIES.forEach(([n,lo,la])=>{ const dom=lo>18.5&&lo<23&&la>42&&la<46.3; const a= dom? cl((CM.R-2600)/1500) : cl((CM.R-700)/300)*cl((3200-CM.R)/800); if(a<=0) return;
  if(MS.some(s=>s.grad===n)) return; const q=proj(lo,la); if(q[2]<0.2||q[0]<60||q[0]>470||q[1]<250||q[1]>720) return;
  MG.fillStyle='rgba(150,168,206,'+(.8*a)+')'; MG.beginPath(); MG.arc(q[0],q[1],1.8,0,7); MG.fill();
  MG.font='600 8.5px Inter'; MG.fillStyle='rgba(150,168,206,'+(.75*a)+')'; MG.fillText(n.toUpperCase(),q[0]+5,q[1]+3); });
 // rute: svaka ostaje nacrtana (ruta dana), u odjavi cela
 for(let k=1;k<N;k++){ const u=eio(seg(t,TR[k],TA[k])); if(u<=0) continue; const pts=routePts(L[k-1],L[k],u); if(pts.length<2) continue;
  MG.lineCap='round'; MG.strokeStyle='rgba(214,38,56,.35)'; MG.lineWidth=5; MG.beginPath(); pts.forEach((q,j)=>j?MG.lineTo(q[0],q[1]):MG.moveTo(q[0],q[1])); MG.stroke();
  MG.strokeStyle='#ff4b5c'; MG.lineWidth=1.8; MG.stroke();
  if(u<1){ const h=pts[pts.length-1]; const rg=MG.createRadialGradient(h[0],h[1],0,h[0],h[1],14); rg.addColorStop(0,'#fff'); rg.addColorStop(.25,'rgba(255,120,130,.9)'); rg.addColorStop(1,'rgba(214,38,56,0)'); MG.fillStyle=rg; MG.beginPath(); MG.arc(h[0],h[1],14,0,7); MG.fill(); } }
 const pins=[];
 for(let i=0;i<N;i++){ const ta=REV[i]; const q=proj(L[i][0],L[i][1]); pins.push(q); if(t<ta||q[2]<0.05) continue;
  const k=eb(seg(t,ta,ta+0.3)); const big=CM.R>700;
  for(const off of [0,0.5]){ const pp=((t-ta+off)%1.0); MG.strokeStyle='rgba(214,38,56,'+(0.8*(1-pp))+')'; MG.lineWidth=1.3; MG.beginPath(); MG.arc(q[0],q[1],(big?4:2.5)+(big?22:12)*pp,0,7); MG.stroke(); }
  const r0=big?5.5:3.6; MG.fillStyle='#fff'; MG.beginPath(); MG.arc(q[0],q[1],r0*k,0,7); MG.fill(); MG.fillStyle='#D62638'; MG.beginPath(); MG.arc(q[0],q[1],r0*.65*k,0,7); MG.fill();
  const lo=labels(i); if(big && lo>0){ MG.globalAlpha=lo; MG.font='800 10px Inter'; const txt=('0'+(i+1))+'  '+MS[i].grad.toUpperCase(); const w=MG.measureText(txt).width;
   let x=q[0]+12; if(x+w+12>480) x=q[0]-12-w-12; const y=q[1]-9;
   MG.fillStyle='rgba(4,7,15,.82)'; MG.beginPath(); MG.roundRect(x,y,w+12,18,4); MG.fill(); MG.fillStyle='#fff'; MG.fillText(txt,x+6,y+12.5); MG.fillStyle='#D62638'; MG.fillText('0'+(i+1),x+6,y+12.5); MG.globalAlpha=1; }
 }
 return pins;
}
// ---------- isečci oko planete (uvod)
function arcP(r,a){return [GX+r*Math.cos(a*D2R), GY+r*Math.sin(a*D2R)];}
function sectorPath(r0,r1,a1,a2){ const p1=arcP(r0,a1),p2=arcP(r1,a1),p3=arcP(r1,a2),p4=arcP(r0,a2); const lg=(a2-a1)>180?1:0;
 return 'M'+p1+' L'+p2+' A'+r1+','+r1+' 0 '+lg+' 1 '+p3+' L'+p4+' A'+r0+','+r0+' 0 '+lg+' 0 '+p1+' Z'; }
function bbox(r0,r1,a1,a2){ let x0=1e9,y0=1e9,x1=-1e9,y1=-1e9; for(let k=0;k<=24;k++){ const a=a1+(a2-a1)*k/24; for(const r of [r0,r1]){ let [x,y]=arcP(r,a); x=Math.max(0,Math.min(540,x)); y=Math.max(0,Math.min(960,y)); x0=Math.min(x0,x);y0=Math.min(y0,y);x1=Math.max(x1,x);y1=Math.max(y1,y);} } return [x0,y0,x1-x0,y1-y0]; }
const esc=s=>String(s).replace(/&/g,'&amp;').replace(/</g,'&lt;');
$('pan').innerHTML=MS.map((s,i)=>'<div class="pn" id="pn'+i+'"><div class="pi" id="pi'+i+'"><img src="'+s.img+'"></div><div class="pg"></div></div>').join('')
 + MS.map((s,i)=>'<div class="lb z" data-z="lb" id="lb'+i+'"><b>0'+(i+1)+'</b><span class="pl">'+esc(s.grad)+'</span><span class="kw">'+esc(s.kratko)+'</span></div>').join('');
function panels(t){
 MS.forEach((s,i)=>{ const el=$('pn'+i), lb=$('lb'+i), im=$('pi'+i); const r=eo(seg(t,REV[i],REV[i]+0.55)), rl=eo(seg(t,REV[i]+0.25,REV[i]+0.6));
  const vis = i===0 ? 1-eo(seg(t,TDV+0.1,TDV+0.5)) : 1-eo(seg(t,TF,TF+0.45));
  if(t<REV[i]||t>TS1){el.style.opacity=0; lb.style.opacity=0; return;}
  const [a1,a2]=SECT[i]; const r0=PR+GAP; let r1=lerp(r0+2,1400,r); if(i>0) r1=lerp(r1,r0+2,ei(seg(t,TF,TF+0.5)));
  el.style.clipPath="path('"+sectorPath(r0,r1,a1,a2)+"')";
  const bb=bbox(r0,1400,a1,a2); im.style.left=bb[0]+'px'; im.style.top=bb[1]+'px'; im.style.width=bb[2]+'px'; im.style.height=bb[3]+'px';
  im.firstChild.style.transform='scale('+(1.12-0.06*cl((t-REV[i])/3))+')';
  el.style.opacity=vis;
  const [x,y]=ANCH[i]; lb.style.left=(x-66)+'px'; lb.style.top=y+'px';
  lb.style.opacity=rl*(i===0?1-eo(seg(t,TDV-0.2,TDV+0.1)):vis); lb.style.transform='translateY(-50%) scale('+lerp(.9,1,rl)+')';
 });
}
function deco(t,pins){
 let h=''; const a=eo(seg(t,0.3,0.9))*(1-eo(seg(t,TDV,TDV+0.4)));
 if(t<TS1){
  MS.forEach((s,i)=>{ if(t<REV[i]) return; const vo=i===0?1-eo(seg(t,TDV+0.1,TDV+0.5)):1-eo(seg(t,TF,TF+0.45)); if(vo<=0) return;
   for(const q of SECT[i]){ const p1=arcP(PR+GAP,q), p2=arcP(1400,q); h+='<line x1="'+p1[0]+'" y1="'+p1[1]+'" x2="'+p2[0]+'" y2="'+p2[1]+'" stroke="#04070f" stroke-opacity="'+vo+'" stroke-width="7"/>'; } });
  h+='<circle cx="'+GX+'" cy="'+GY+'" r="'+(PR+GAP-4)+'" fill="none" stroke="rgba(214,38,56,'+(.8*a)+')" stroke-width="1.4"/>';
  MS.forEach((s,i)=>{ const pn=pins[i]; if(!pn||t<REV[i]+0.3) return; const o=eo(seg(t,REV[i]+0.3,REV[i]+0.6))*(i===0?1-seg(t,TF+0.2,TF+0.5):1-seg(t,TF,TF+0.3)); if(o<=0) return;
   const [a1,a2]=SECT[i]; const e=arcP(PR+GAP,(a1+a2)/2); h+='<line x1="'+pn[0]+'" y1="'+pn[1]+'" x2="'+e[0]+'" y2="'+e[1]+'" stroke="rgba(255,255,255,'+(.55*o)+')" stroke-width="0.9"/><circle cx="'+e[0]+'" cy="'+e[1]+'" r="2.4" fill="rgba(214,38,56,'+o+')"/>'; });
 }
 $('deco').innerHTML=h;
}
// ---------- kartice: iz čiode -> preko celog ekrana (vest) -> nazad u čiodu
$('cards').innerHTML=MS.map((s,i)=>'<div class="cd" id="cd'+i+'"><img><div class="gr"></div><div class="no">0'+(i+1)+'</div><div class="lv"><i></i>UŽIVO</div><div class="cp"><div class="pl">'+esc(s.grad)+' · '+esc(s.rub)+'</div><div class="kw">'+esc(s.kratko)+'</div></div></div>').join('');
function curImg(i,t){ // kadar koji se u tom trenutku vidi u vesti i (snimak: tačan kadar)
 const ks=ST[i].kadrovi; let j=0; for(let x=0;x<ks.length;x++) if(t>=S[i]+ks[x].od) j=x;
 const el=$('m'+i+'_'+j); return el? el.firstElementChild.getAttribute('src') : MS[i].img; }
function card(i,t,pin,tin,tx,ts,tb){ const el=$('cd'+i);
 if(!pin||t<tin-0.02||(tb!=null&&t>tb+0.6)){el.style.opacity=0;return false;}
 const k=eb(seg(t,tin,tin+0.4)), kk=eo(seg(t,tin,tin+0.28));
 let x=(pin[0]-270)*(1-kk), y=(pin[1]-478)*(1-kk), sc=lerp(.08,1,k), rx=lerp(75,0,kk);
 const u=e5(seg(t,tx,ts)); let bk=0; if(tb!=null&&t>=tb){ bk=e5(seg(t,tb,tb+0.45)); }
 const ex=u*(1-bk);
 if(bk>0){ const m=eo(seg(t,tb+0.2,tb+0.55)); sc=lerp(1,0.06,m); x=(pin[0]-270)*m; y=(pin[1]-478)*m; rx=0; }
 el.style.left=lerp(159,0,ex)+'px'; el.style.top=lerp(188,0,ex)+'px'; el.style.width=lerp(222,540,ex)+'px'; el.style.height=lerp(290,960,ex)+'px'; el.style.borderRadius=lerp(16,0,ex)+'px';
 el.style.transform= (ex>0.999)? 'none' : 'translate3d('+x+'px,'+y+'px,0) rotateX('+rx+'deg) scale('+sc+')';
 el.style.opacity= Math.min(1,kk*1.4+(bk>0?1:0))*(tb!=null? 1-cl((seg(t,tb,tb+0.6)-.8)/.2) : 1);
 el.querySelector('.cp').style.opacity=1-cl(ex*3); el.querySelector('.no').style.opacity=1-ex; el.querySelector('.lv').style.opacity=1-ex;
 el.querySelector('.gr').style.opacity=1-ex*0.6;
 setSrc(el.querySelector('img'), curImg(i,Math.max(t,S[i]))); el.querySelector('img').style.transform='scale('+(1.14-0.05*eo(seg(t,tin,ts)))+')';
 return kk>0.95 && ex<0.02 && sc>0.9;
}
// ---------- mapa puta (chips) i "sledeće"
$('rm').innerHTML=MS.map((s,i)=>'<div class="st" id="rm'+i+'"><b>0'+(i+1)+'</b><span>'+esc(s.grad.toUpperCase())+'</span></div>').join('<i class="ar"></i>');
let rmFit=false;
function fitRm(){ const r=$('rm'); let f=8.5; while(r.scrollWidth>r.clientWidth+0.5&&f>6){ f-=0.25; r.querySelectorAll('.st').forEach(e=>{e.style.fontSize=f+'px';e.style.letterSpacing='.1em'}); } rmFit=true; }
// ---------- sloj planete: kad se vidi
function glOpacity(t){
 if(t<TS1) return 1; if(t<TS1+0.2) return 1-eo(seg(t,TS1,TS1+0.2));
 for(let k=1;k<N;k++){ if(t>=TB[k]&&t<TSS[k]+0.2) return t<TSS[k]? eo(seg(t,TB[k],TB[k]+0.12)) : 1-eo(seg(t,TSS[k],TSS[k]+0.2)); }
 if(t>=TBO) return eo(seg(t,TBO,TBO+0.12));
 return 0;
}
function mapRender(t){
 if(!rmFit) fitRm();
 const go=glOpacity(t), G=$('gl'); G.style.opacity=go; G.style.display=go>0?'block':'none';
 // gornja traka i trake napretka vesti: posle zarona i u prelazima, ne u uvodu i odjavi
 const tb=eo(seg(t,TDV+0.2,TDV+0.5))*(1-eo(seg(t,TBO+0.2,TBO+0.5)));
 $('top').style.opacity=tb; $('bars').style.opacity=tb;
 if(go<=0) return;
 setCam(cam(t));
 // koja je čioda označena: mesto vesti koja se gleda (posle dolaska) dok ne krene let dalje
 const lab=i=>{ if(t>=TBO) return 0; const a=i===0?TDV+0.3:TA[i]-0.1, b=i<N-1?TR[i+1]+0.25:TBO; return t>=a&&t<b? 1:0; };
 const pins=drawMap(t,lab); panels(t); deco(t,pins);
 $('tg').style.opacity=1-eo(seg(t,TDV,TDV+0.3));
 // kartice
 let line=-1;
 if(card(0,t,pins[0],TC1-0.25,TX1,TS1,N>1?TB[1]:TBO)) line=0;
 for(let k=1;k<N;k++) if(card(k,t,pins[k],TA[k]-0.05,TX[k],TSS[k],k<N-1?TB[k+1]:TBO)) line=k;
 const ln=$('ln'); if(line>=0){ const p=pins[line]; ln.setAttribute('x1',270); ln.setAttribute('y1',478); ln.setAttribute('x2',p[0]); ln.setAttribute('y2',p[1]-6); ln.setAttribute('opacity',1);} else ln.setAttribute('opacity',0);
 // naslov uvoda
 const hd=$('hd'); hd.style.opacity=eo(seg(t,0.15,0.6))*(1-eo(seg(t,TDV,TDV+0.3))); hd.style.transform='translateY('+(-10*(1-eo(seg(t,0.15,0.6))))+'px)';
 $('flash').style.opacity=0.85*(1-seg(t,0,0.18));
 // mapa puta i sledeće (u prelazu k)
 let rmo=0, nxo=0, cur=-1;
 for(let k=1;k<N;k++){ if(t>=TB[k]-0.1&&t<TSS[k]+0.3){ rmo=eo(seg(t,TB[k]+0.25,TB[k]+0.5))*(1-eo(seg(t,TX[k]-0.15,TX[k]+0.05))); nxo=eo(seg(t,TB[k]+0.3,TB[k]+0.55))*(1-eo(seg(t,TA[k]-0.25,TA[k]-0.05))); cur=k; $('nxg').textContent=MS[k].grad.toUpperCase(); } }
 $('rm').style.opacity=rmo; $('nx').style.opacity=nxo;
 if(cur>0) MS.forEach((s,i)=>{ $('rm'+i).className='st'+(i<cur?' dn':'')+(i===cur&&t>TA[cur]-0.15?' on':''); });
 // odjava
 const ot=t-TBO; const od=[['ow',1.2],['ocx',1.5],['ourl',1.75],['obio',2.1]];
 od.forEach(([id,d])=>{ const e=$(id), a=eo(seg(ot,d,d+0.45)); e.style.opacity=ot>0?a:0; e.style.transform=id==='ourl'? 'scale('+(ot<d?0.8:(ot<d+0.5?0.8+0.2*eb((ot-d)/0.5):1+0.02*Math.sin((ot-d-0.5)*5)))+')' : 'translateY('+(12*(1-a))+'px)'; });
}
