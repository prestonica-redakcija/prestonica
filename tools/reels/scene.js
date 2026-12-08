// Scene uz svaku vest: crtano kodom, zavisi samo od vremena (a = sekunde od početka vesti, L = trajanje, p = parametri iz spec.json)
const SRB=new Path2D(window.SRB_PATH);
const W=540,H=430;
function rnd(i){const x=Math.sin(i*127.1+311.7)*43758.5453;return x-Math.floor(x)}
function noise(i,t){return Math.sin(t*0.9+i*1.7)*0.6+Math.sin(t*1.7+i*3.1)*0.4}
function rr(x,X,Y,w,h,r){x.beginPath();x.roundRect(X,Y,w,h,r);x.fill()}
function c01(v){return v<0?0:v>1?1:v}
function grid(x,a,col){x.save();x.strokeStyle=col;x.lineWidth=1;x.globalAlpha=.08;for(let i=0;i<W;i+=30){x.beginPath();x.moveTo(i,0);x.lineTo(i,H);x.stroke()}for(let j=(a*20)%30;j<H;j+=30){x.beginPath();x.moveTo(0,j);x.lineTo(W,j);x.stroke()}x.restore()}
function status(x,a,L,p){ if(!p.status) return; const ok=p.status2&&a>L*0.55;
 const txt=ok?p.status2:p.status; x.font='700 13px Inter'; const w=x.measureText(txt).width+44;
 x.fillStyle='rgba(8,13,30,.85)';rr(x,22,22,w,34,8);x.fillStyle=ok?'#2ecc71':'#ffd166';x.beginPath();x.arc(40,39,6,0,7);x.fill();
 x.fillStyle='#fff';x.fillText(txt,54,44)}
function wrap(x,s,X,Y,maxW,lh){let line='',y=Y;s.split(' ').forEach(w=>{if(x.measureText(line+w).width>maxW&&line){x.fillText(line,X,y);line='';y+=lh}line+=w+' '});x.fillText(line,X,y)}
function quoteCard(x,a,p,X,Y,w,h){ if(!p.quote||a<2.2) return; const q='„'+p.quote+'“', n=Math.floor(c01((a-2.4)/2.6)*q.length);
 x.fillStyle='rgba(255,255,255,.95)';rr(x,X,Y,w,h,12);x.fillStyle='#d6263a';x.fillRect(X,Y,5,h);
 x.fillStyle='#0d1730';x.font='800 11px Inter';x.fillText((p.quote_label||'IZJAVA').toUpperCase(),X+16,Y+22);
 x.font='700 16px Georgia';wrap(x,q.slice(0,n)+((Math.floor(a*2)%2)?'|':''),X+16,Y+48,w-34,21)}

// 1. sajber: kod, mreža, katanac, brojač  p:{counter_label, counter_prefix, counter_value, counter_suffix, status, status2}
function cyber(x,a,L,p){
 x.fillStyle='rgba(4,10,22,.78)';x.fillRect(0,0,W,H);grid(x,a,'#3cf');x.font='700 13px monospace';
 for(let c=0;c<24;c++){const sp=40+rnd(c)*90,off=rnd(c+50)*H;for(let k=0;k<14;k++){const y=(off+a*sp+k*16)%(H+40)-20;x.globalAlpha=(k/14)*.5;x.fillStyle=k===13?'#bff':'#2bd4c4';x.fillText('0123456789ABCDEF'[Math.floor(rnd(c*31+k+Math.floor(a*6))*16)],c*23+6,y)}}
 x.globalAlpha=1;[[70,90],[150,330],[470,80],[460,340],[270,60],[90,220],[460,215]].forEach((n,i)=>{x.strokeStyle='rgba(60,200,255,.35)';x.lineWidth=1;x.beginPath();x.moveTo(n[0],n[1]);x.lineTo(270,210);x.stroke();
  const q=(a*.6+i*.17)%1;x.fillStyle='#ff4a5e';x.beginPath();x.arc(n[0]+(270-n[0])*q,n[1]+(210-n[1])*q,3.5,0,7);x.fill();x.fillStyle='#0d1730';x.strokeStyle='#3cf';x.lineWidth=2;x.beginPath();x.arc(n[0],n[1],9,0,7);x.fill();x.stroke()});
 const op=c01((a-1.2)/1.2),pu=.5+.5*Math.sin(a*6);x.save();x.translate(270,215);x.fillStyle=`rgba(255,59,78,${.18+.15*pu})`;x.beginPath();x.arc(0,0,92+8*pu,0,7);x.fill();
 x.strokeStyle='#e8edf7';x.lineWidth=12;x.lineCap='round';x.beginPath();x.arc(0,-30-26*op,34,Math.PI,0);x.stroke();x.fillStyle='#e8edf7';rr(x,-52,-34,104,82,14);x.fillStyle='#d6263a';x.beginPath();x.arc(0,0,11,0,7);x.fill();x.fillRect(-4,4,8,22);x.restore();
 if(p.counter_value!=null){const v=Math.round(p.counter_value*c01((a-.8)/2.5));x.fillStyle='rgba(214,38,58,.92)';rr(x,140,345,260,52,10);x.fillStyle='#fff';x.font='800 12px Inter';x.textAlign='center';x.fillText((p.counter_label||'').toUpperCase(),270,364);x.font='900 22px Inter';x.fillText((p.counter_prefix||'')+v.toLocaleString('sr-RS')+(p.counter_suffix||''),270,388);x.textAlign='start'}
 status(x,a,L,p)}

// 2. mapa Srbije sa pribadačom i izjavom  p:{city, x, y (koordinate u mapi, vidi gradovi u README), quote, quote_label, status}
function map(x,a,L,p){
 x.fillStyle='rgba(8,14,32,.8)';x.fillRect(0,0,W,H);grid(x,a,'#9bf');x.save();x.translate(250,10);x.scale(.44,.44);const dr=c01(a/1.6);
 x.lineWidth=5;x.strokeStyle='rgba(255,255,255,.85)';x.setLineDash([4000]);x.lineDashOffset=4000*(1-dr);x.stroke(SRB);x.setLineDash([]);x.fillStyle=`rgba(255,255,255,${.06*dr})`;x.fill(SRB);
 x.fillStyle='#9fb3e6';x.beginPath();x.arc(275,276,10,0,7);x.fill();
 const px=p.x??275,py=p.y??276,drop=c01((a-1.4)/.5),b=1-Math.pow(1-drop,3);
 for(let k=0;k<3;k++){const r=(a*.8+k/3)%1;x.strokeStyle=`rgba(255,59,78,${(1-r)*.8*drop})`;x.lineWidth=5;x.beginPath();x.arc(px,py,20+r*120,0,7);x.stroke()}
 x.save();x.translate(px,py-150*(1-b));x.fillStyle='#ff3b4e';x.beginPath();x.arc(0,-48,30,0,7);x.fill();x.beginPath();x.moveTo(-26,-34);x.lineTo(0,0);x.lineTo(26,-34);x.fill();x.fillStyle='#fff';x.beginPath();x.arc(0,-48,11,0,7);x.fill();x.restore();x.restore();
 x.globalAlpha=c01((a-1.8)/.4);x.fillStyle='#fff';x.font='800 15px Inter';x.fillText((p.city||'').toUpperCase(),250+px*.44+20,10+py*.44+14);x.globalAlpha=1;
 quoteCard(x,a,p,22,200,250,120);status(x,a,L,p)}

// 3. luk + stubići  p:{from, to, units:"2 oklopne brigade", unit_count:2, bars:[[oznaka, vrednost, jedinica]]}
function flow(x,a,L,p){
 x.fillStyle='rgba(8,14,32,.82)';x.fillRect(0,0,W,H);
 for(let i=0;i<W;i+=12)for(let j=0;j<H;j+=12){const land=(i<120&&j>60&&j<300)||(i>250&&i<520&&j>70&&j<320&&!(i>300&&i<360&&j>220));if(land){x.fillStyle='rgba(255,255,255,.16)';x.fillRect(i,j,3,3)}}
 const pg=.6+.4*Math.sin(a*3);x.fillStyle=`rgba(214,38,58,${.55+.25*pg})`;x.beginPath();x.moveTo(400,110);x.lineTo(470,105);x.lineTo(485,150);x.lineTo(470,195);x.lineTo(420,205);x.lineTo(390,170);x.closePath();x.fill();
 x.fillStyle='#fff';x.font='900 14px Inter';x.fillText((p.to||'').toUpperCase(),405,160);x.fillStyle='rgba(255,255,255,.7)';x.font='800 12px Inter';x.fillText((p.from||'').toUpperCase(),40,170);
 const sx=70,sy=190,ex=410,ey=232,cx=250,cy=10;x.strokeStyle='rgba(255,255,255,.4)';x.setLineDash([6,8]);x.lineDashOffset=-a*30;x.lineWidth=2;x.beginPath();x.moveTo(sx,sy);x.quadraticCurveTo(cx,cy,ex,ey);x.stroke();x.setLineDash([]);
 for(let k=0;k<(p.unit_count||1);k++){const pr=c01((a-.6-k*.8)/2.6),q=1-Math.pow(1-pr,2);const X=(1-q)*(1-q)*sx+2*(1-q)*q*cx+q*q*ex+k*44,Y=(1-q)*(1-q)*sy+2*(1-q)*q*cy+q*q*ey;
  x.save();x.translate(X,Y);x.fillStyle='#e8edf7';rr(x,-16,-8,32,14,3);x.fillRect(-4,-14,8,7);x.fillRect(2,-12,16,3);x.fillStyle='#0d1730';for(let w=-12;w<=12;w+=6){x.beginPath();x.arc(w,7,3,0,7);x.fill()}x.restore()}
 if(p.units){x.fillStyle='#fff';x.font='800 13px Inter';x.fillText(p.units,392,262)}
 bars(x,a,p.bars||[],290)}
function bars(x,a,bs,top){ if(!bs.length) return; const mx=Math.max(...bs.map(b=>b[1])),e=1-Math.pow(1-c01((a-2.2)/1.8),3);
 bs.slice(0,3).forEach((b,k)=>{const y=top+k*48;x.fillStyle='rgba(255,255,255,.12)';rr(x,24,y,330,30,6);x.fillStyle=k===bs.length-1?'#d6263a':'#9fb3e6';rr(x,24,y,Math.max(8,330*(b[1]/mx)*e),30,6);
  x.fillStyle='#fff';x.font='700 12px Inter';x.fillText(b[0],34,y+19);x.font='900 16px Inter';x.fillText((b[1]*e).toFixed(b[1]%1?1:0).replace('.',',')+' '+(b[2]||''),368,y+21)})}

// 4. utakmica: digitalna simulacija po zapisniku  p:{home:"SEV", away:"MAL", goals:[[minut,"H"|"A","strelac"]]}
function match(x,a,L,p){
 x.fillStyle='#0b3d22';x.fillRect(0,0,W,H);for(let i=0;i<10;i++){x.fillStyle=i%2?'#0e4a29':'#0b4124';x.fillRect(20+i*50,40,50,370)}
 x.strokeStyle='rgba(255,255,255,.75)';x.lineWidth=2;x.strokeRect(20,40,500,370);x.beginPath();x.moveTo(270,40);x.lineTo(270,410);x.stroke();x.beginPath();x.arc(270,225,46,0,7);x.stroke();x.strokeRect(20,145,70,160);x.strokeRect(450,145,70,160);x.strokeRect(20,190,24,70);x.strokeRect(496,190,24,70);
 const G=p.goals||[],min=Math.min(90,Math.max(0,(a-.3)/(L-1)*90));let last=null;G.forEach(g=>{if(min>=g[0])last=g});const sg=last?min-last[0]:99;
 const atk=last&&sg<4?(last[1]==='H'?1:-1):Math.sin(a*.7);
 for(let i=0;i<22;i++){const home=i<11,bx=home?150:390,px=bx+(rnd(i)*180-90)+noise(i,a)*30+atk*60,py=60+rnd(i+7)*330+noise(i+40,a)*22;x.fillStyle=home?'#e8edf7':'#3aa0ff';x.beginPath();x.arc(Math.min(510,Math.max(30,px)),Math.min(400,Math.max(50,py)),7,0,7);x.fill();x.strokeStyle=home?'#d6263a':'#0d1730';x.lineWidth=2;x.stroke()}
 let bxp=270+Math.sin(a*1.3)*170*Math.cos(a*.4),byp=225+Math.sin(a*2.1)*120;if(last&&sg<4){const k=Math.min(1,sg/1.5),gx=last[1]==='H'?510:30;bxp+=(gx-bxp)*k;byp+=(225-byp)*k}
 x.fillStyle='#fff';x.beginPath();x.arc(bxp,byp,6,0,7);x.fill();x.strokeStyle='#000';x.lineWidth=1;x.stroke();
 let s=0,m=0;G.forEach(g=>{if(min>=g[0]){g[1]==='H'?s++:m++}});x.fillStyle='rgba(8,13,30,.92)';rr(x,150,4,240,32,8);x.fillStyle='#fff';x.font='800 14px Inter';x.textAlign='center';x.fillText((p.home||'')+'  '+s+' : '+m+'  '+(p.away||''),250,26);
 x.fillStyle='#d6263a';rr(x,352,8,34,24,5);x.fillStyle='#fff';x.font='800 12px Inter';x.fillText(Math.floor(min)+"'",369,25);
 if(last&&sg<6){const k=sg/6,al=k<.15?k/.15:1-Math.max(0,(k-.6)/.4);x.globalAlpha=al;x.fillStyle=last[1]==='H'?'#d6263a':'#3aa0ff';rr(x,140,190,260,70,12);x.fillStyle='#fff';x.font='900 30px Inter';x.fillText('GOL!',270,224);x.font='700 14px Inter';x.fillText(last[2]+' · '+last[0]+"'",270,246);x.globalAlpha=1}
 x.textAlign='start';x.fillStyle='rgba(255,255,255,.55)';x.font='600 10px Inter';x.fillText('Digitalna simulacija, prema zapisniku utakmice',24,424)}

// 5. brojke: veliki broj koji raste + grafikon  p:{value, prefix, suffix, label, series:[...brojevi], status}
function numbers(x,a,L,p){
 x.fillStyle='rgba(8,14,32,.82)';x.fillRect(0,0,W,H);grid(x,a,'#9bf');
 const s=p.series&&p.series.length>1?p.series:[3,4,3.6,5,4.4,6,5.5,7],mx=Math.max(...s),mn=Math.min(...s),e=c01((a-.4)/2.4);
 x.beginPath();s.forEach((v,i)=>{const X=40+i*(460/(s.length-1)),Y=330-(v-mn)/(mx-mn||1)*170;if(i/(s.length-1)<=e)(i?x.lineTo(X,Y):x.moveTo(X,Y))});x.strokeStyle='#ff4a5e';x.lineWidth=4;x.stroke();
 s.forEach((v,i)=>{if(i/(s.length-1)<=e){const X=40+i*(460/(s.length-1)),Y=330-(v-mn)/(mx-mn||1)*170;x.fillStyle='#fff';x.beginPath();x.arc(X,Y,5,0,7);x.fill()}});
 const v=(p.value||0)*(1-Math.pow(1-c01((a-.6)/2),3));x.fillStyle='#fff';x.font='900 64px Inter';x.textAlign='center';
 x.fillText((p.prefix||'')+(Number.isInteger(p.value)?Math.round(v).toLocaleString('sr-RS'):v.toFixed(1).replace('.',','))+(p.suffix||''),270,120);
 x.font='700 15px Inter';x.fillStyle='rgba(255,255,255,.75)';x.fillText(p.label||'',270,150);x.textAlign='start';status(x,a,L,p)}

// 6. parlament / glasanje: polukrug poslanika  p:{for, against, abstain, total, label}
function parliament(x,a,L,p){
 x.fillStyle='rgba(8,14,32,.82)';x.fillRect(0,0,W,H);const tot=p.total||250,F=p.for||0,A=p.against||0,AB=p.abstain||0;let k=0,shown=Math.floor(tot*c01(a/2.5));
 for(let r=0;r<9;r++){const R=110+r*20,n=Math.round(Math.PI*R/16);for(let i=0;i<n&&k<tot;i++,k++){const ang=Math.PI+Math.PI*i/(n-1),X=270+R*Math.cos(ang),Y=330+R*Math.sin(ang);
  x.fillStyle=k>=shown?'rgba(255,255,255,.08)':k<F?'#2ecc71':k<F+A?'#ff4a5e':k<F+A+AB?'#ffd166':'rgba(255,255,255,.3)';x.beginPath();x.arc(X,Y,5.5,0,7);x.fill()}}
 x.fillStyle='#fff';x.font='900 26px Inter';x.textAlign='center';x.fillText(p.label||'',270,315);x.font='700 13px Inter';x.fillText('ZA '+F+'  ·  PROTIV '+A+(AB?'  ·  UZDRŽANO '+AB:''),270,345);x.textAlign='start';status(x,a,L,p)}

// 7. izjava: samo kartica citata preko pokretne pozadine  p:{quote, quote_label, status}
function quote(x,a,L,p){
 x.fillStyle='rgba(8,14,32,.6)';x.fillRect(0,0,W,H);grid(x,a,'#fff');
 for(let i=0;i<6;i++){x.strokeStyle=`rgba(214,38,58,${.25-i*.03})`;x.lineWidth=2;x.beginPath();x.arc(270,215,40+((a*40+i*40)%240),0,7);x.stroke()}
 quoteCard(x,a+1.6,p,60,120,420,190);status(x,a,L,p)}

window.SCENE_TYPES={cyber,map,flow,match,numbers,parliament,quote};

// 8. STORYLINE: priča u činovima sa animiranim likovima (generičke figure, nikad stvarne osobe)
// p:{acts:[{v:"office"|"hacker"|"investigate"|"ok"|"document"|"crowd"|"handshake", title:"...", text:"...", place:"..."}]}
function figure(x,X,Y,s,col,t,ph){ // jednostavan ravan lik: glava, telo, ruke koje se pomeraju
 x.save();x.translate(X,Y);x.scale(s,s);x.fillStyle=col;x.beginPath();x.arc(0,-46,11,0,7);x.fill();rr(x,-13,-33,26,34,9);
 const sw=Math.sin(t*4+ph)*0.5;x.strokeStyle=col;x.lineWidth=6;x.lineCap='round';x.beginPath();x.moveTo(-11,-26);x.lineTo(-20,-10+sw*8);x.moveTo(11,-26);x.lineTo(22,-14-sw*8);x.stroke();x.restore()}
function monitor(x,X,Y,a,col){x.fillStyle='#1b2a55';rr(x,X,Y,58,38,4);x.fillStyle=col;for(let i=0;i<4;i++){x.globalAlpha=.6+.4*Math.sin(a*5+i+X);x.fillRect(X+6,Y+7+i*7,10+((a*40+i*13+X)%36),3)}x.globalAlpha=1;x.fillStyle='#1b2a55';x.fillRect(X+25,Y+38,8,8)}
const VIG={
 office(x,a,act){ // sedište kompanije: zgrada, zaposleni za stolovima
  x.fillStyle='#16224a';rr(x,330,70,170,230,8);for(let r=0;r<6;r++)for(let c=0;c<4;c++){x.fillStyle=(Math.sin(a*2+r*3+c)>.2)?'#ffd166':'#26386e';x.fillRect(345+c*38,85+r*34,22,18)}
  x.fillStyle='#0f1a3a';x.fillRect(0,300,540,130);for(let i=0;i<3;i++){monitor(x,40+i*95,238,a,'#3cf');figure(x,70+i*95,316,.9,'#e8edf7',a,i)}
  if(act.place){x.fillStyle='rgba(255,255,255,.85)';x.font='800 12px Inter';x.fillText(act.place.toUpperCase(),345,62)}},
 hacker(x,a,act){ // generička figura sa kapuljačom ispred ekrana, poruka-pretnja
  x.fillStyle='#05080f';x.fillRect(0,0,540,430);x.font='700 12px monospace';for(let c=0;c<30;c++){x.fillStyle='rgba(43,212,196,.25)';x.fillText(rnd(c+Math.floor(a*4))>.5?'1':'0',c*18,((a*60+c*37)%430))}
  x.fillStyle='#111827';x.beginPath();x.arc(140,250,52,Math.PI,0);x.lineTo(192,330);x.lineTo(88,330);x.fill();x.fillStyle='#000';x.beginPath();x.ellipse(140,262,30,34,0,0,7);x.fill();
  x.fillStyle='#ff3b4e';x.beginPath();x.arc(128,262,3,0,7);x.arc(152,262,3,0,7);x.fill();
  monitor(x,230,250,a,'#ff4a5e');monitor(x,300,250,a,'#ff4a5e');
  if(act.text){const n=Math.floor(c01((a-.5)/2)*act.text.length);x.fillStyle='rgba(214,38,58,.95)';rr(x,250,90,262,110,12);x.beginPath();x.moveTo(270,200);x.lineTo(290,200);x.lineTo(268,222);x.fill();
   x.fillStyle='#fff';x.font='800 10px Inter';x.fillText('PRETNJA · PREMA NAVODIMA',266,110);x.font='700 15px Inter';wrap(x,act.text.slice(0,n),266,134,232,19)}},
 investigate(x,a,act){ // tim sa lupom pregleda servere
  x.fillStyle='#0b1532';x.fillRect(0,0,540,430);for(let k=0;k<4;k++){x.fillStyle='#1b2a55';rr(x,300+k*55,90,44,220,5);for(let j=0;j<9;j++){x.fillStyle=Math.sin(a*6+j+k*2)>0?'#2ecc71':'#3cf';x.fillRect(308+k*55,104+j*22,6,6)}}
  const sx=300+((a*60)%220);x.fillStyle='rgba(60,200,255,.18)';x.fillRect(sx,90,24,220);
  for(let i=0;i<3;i++){const X=70+i*70+Math.sin(a+i)*8;figure(x,X,330,1,'#e8edf7',a,i*2)}
  const mx=200+Math.sin(a*1.6)*60,my=200+Math.cos(a*1.2)*40;x.strokeStyle='#ffd166';x.lineWidth=6;x.beginPath();x.arc(mx,my,26,0,7);x.stroke();x.beginPath();x.moveTo(mx+18,my+18);x.lineTo(mx+42,my+42);x.stroke()},
 ok(x,a,act){ x.fillStyle='#0b1532';x.fillRect(0,0,540,430);const e=1-Math.pow(1-c01(a/0.8),3);
  x.fillStyle=`rgba(46,204,113,${.18+.08*Math.sin(a*4)})`;x.beginPath();x.arc(270,190,90*e+10*Math.sin(a*3),0,7);x.fill();
  x.strokeStyle='#2ecc71';x.lineWidth=14;x.lineCap='round';x.beginPath();x.moveTo(225,192);x.lineTo(258,226*e+192*(1-e));x.lineTo(318,160*e+192*(1-e));x.stroke();
  if(act.text){x.fillStyle='#fff';x.font='800 20px Inter';x.textAlign='center';x.fillText(act.text,270,330);x.textAlign='start'}},
 document(x,a,act){ x.fillStyle='#0b1532';x.fillRect(0,0,540,430);x.save();x.translate(270,210);x.rotate(Math.sin(a)*.04);x.fillStyle='#f4f1ea';rr(x,-120,-150,240,300,8);
  x.fillStyle='#0d1730';x.font='900 14px Inter';x.fillText((act.place||'DOKUMENT').toUpperCase(),-100,-118);for(let i=0;i<9;i++){x.fillStyle='rgba(13,23,48,.25)';x.fillRect(-100,-96+i*22,200*(i%3?1:.7)*c01((a-i*.12)/.4),8)}
  const st=c01((a-1.4)/.3);x.globalAlpha=st;x.strokeStyle='#d6263a';x.lineWidth=4;x.rotate(-.2);x.strokeRect(-40,70,140,46);x.fillStyle='#d6263a';x.font='900 18px Inter';x.fillText(act.text||'',-30,100);x.restore();x.globalAlpha=1},
 crowd(x,a,act){ x.fillStyle='#101b3e';x.fillRect(0,0,540,430);for(let i=0;i<26;i++){const X=20+(i%13)*40+(i>12?20:0),Y=i>12?400:340;figure(x,X+Math.sin(a*2+i)*3,Y,.9,i%4?'#9fb3e6':'#e8edf7',a,i)}
  if(act.text){x.fillStyle='#d6263a';rr(x,150,90,240,56,8);x.fillStyle='#fff';x.font='900 18px Inter';x.textAlign='center';x.fillText(act.text,270,125);x.textAlign='start'}},
 handshake(x,a,act){ x.fillStyle='#0b1532';x.fillRect(0,0,540,430);const k=c01(a/1.2);figure(x,150+60*k,330,1.4,'#e8edf7',a,0);figure(x,390-60*k,330,1.4,'#9fb3e6',a,2);
  if(act.text){x.fillStyle='#fff';x.font='800 18px Inter';x.textAlign='center';x.fillText(act.text,270,120);x.textAlign='start'}}
};
function storyline(x,a,L,p){
 const acts=p.acts||[];const n=acts.length||1, d=L/n, i=Math.min(n-1,Math.floor(a/d)), la=a-i*d, act=acts[i]||{};
 (VIG[act.v]||VIG.ok)(x,la,act);
 const tr=c01(la/.35);x.fillStyle=`rgba(8,13,30,${1-tr})`;x.fillRect(0,0,W,H);
 if(act.title){x.fillStyle='rgba(8,13,30,.85)';x.font='800 13px Inter';const w=x.measureText(act.title).width+30;rr(x,22,22,w,34,8);x.fillStyle='#fff';x.fillText(act.title,37,44)}
 // linija vremena
 const y=405;x.strokeStyle='rgba(255,255,255,.25)';x.lineWidth=3;x.beginPath();x.moveTo(40,y);x.lineTo(500,y);x.stroke();
 x.strokeStyle='#ff4a5e';x.beginPath();x.moveTo(40,y);x.lineTo(40+460*c01(a/L),y);x.stroke();
 acts.forEach((ac,k)=>{const X=40+460*(k/(n-1||1));x.fillStyle=k<=i?'#ff4a5e':'#33416b';x.beginPath();x.arc(X,y,k===i?8+2*Math.sin(a*6):6,0,7);x.fill()});
 x.fillStyle='rgba(255,255,255,.5)';x.font='600 10px Inter';x.fillText('Ilustracija',470,424)}
window.SCENE_TYPES.storyline=storyline;
