// Gde ide tvoj porez: račun, prikaz i slika za deljenje. Brojke su u config/porez.yaml.
(()=>{
const $=i=>document.getElementById('pz-'+i);
const D=JSON.parse($('podaci').textContent),PRAVILA=D.pravila; // config/porez.yaml
const PDV=D.pdv_deo_10*10/110+(1-D.pdv_deo_10)*20/120; // procena udela PDV-a u potrošnji
const B=D.stavke.map(s=>[s.k,s.naziv,s.mil,s.opis]),KRATKO=Object.fromEntries(D.stavke.filter(s=>s.kratko).map(s=>[s.k,s.kratko]));
const UK=B.reduce((s,x)=>s+x[2],0);
const S={neto:D.zarade.medijalna,mesto:'66',god:'2027',per:'1',pdv:true,deo:100,fmt:'post',boja:'',mod:'hilj',izb:['skole','vojska','kamate','policija','putevi','zdravlje']};
const f=n=>String(Math.round(n)).replace(/\B(?=(\d{3})+$)/g,'.');
const netoOd=(b,p)=>{const o=Math.min(Math.max(b,p.min),p.max);return b-.1*Math.max(0,b-p.neop)-.199*o};
function racun(s){
 const p=PRAVILA[s.god];let a=0,z=s.neto*2+40000;
 for(let i=0;i<60;i++){const m=(a+z)/2;netoOd(m,p)<s.neto?a=m:z=m}
 const b=z,o=Math.min(Math.max(b,p.min),p.max),por=.1*Math.max(0,b-p.neop),l=por*s.mesto/100,
 pdv=s.pdv?s.neto*s.deo/100*PDV:0,pio=.24*o,zdr=.103*o,nez=.0075*o,rep=por-l+pdv;
 return{b,por,l,pdv,pio,zdr,nez,rep,trosak:b+.1515*o,plata:por+pio+zdr+nez,ukupno:por+pio+zdr+nez+pdv}}
const red=(n,v,mx,d,c)=>`<details class="pz-it"><summary><span>${n}</span><b>${f(v)} din</b><u><i style="width:${mx?Math.max(.6,100*v/mx):0}%${c?';--c:'+c:''}"></i></u></summary><p>${d}</p></details>`;
function lista(el,h){const o=[...el.children].map(x=>x.open);el.innerHTML=h;[...el.children].forEach((x,i)=>x.open=!!o[i])}
let R;
function crtaj(){
 if(!S.neto){$('tot').innerHTML='0<small>din</small>';$('day').textContent='Upiši platu.';return}
 R=racun(S);const k=+S.per,G=k>1?'godišnje':'mesečno',pr=PRAVILA[S.god];
 $('klizac').value=S.neto;$('deo').value=S.deo;$('pdv').checked=S.pdv;$('trosi').hidden=!S.pdv;
 $('deot').textContent=`Potrošiš ${S.deo}% plate: oko ${f(R.pdv)} din PDV-a mesečno`;
 for(const g of['mesto','god','per','fmt','boja','mod'])$(g).querySelectorAll('button').forEach(b=>b.setAttribute('aria-pressed',b.dataset.v===S[g]));
 const br=[['Minimalac',pr.sat*176,'za 176 sati'],['Medijalna',D.zarade.medijalna,'polovina zaradi manje'],['Prosečna',D.zarade.prosecna,D.zarade.period]];
 $('brzo').innerHTML=br.map(x=>`<button class="pz-chip" data-n="${x[1]}" aria-pressed="${x[1]===S.neto}">${x[0]} ${f(x[1])}<small>${x[2]}</small></button>`).join('');
 $('sumt').textContent=`Za poreze i doprinose ${G} ode`;
 $('tot').innerHTML=`${f(R.ukupno*k)}<small>din</small>`;
 const min=Math.round(480*R.ukupno/R.trosak/5)*5;
 $('day').textContent=S.neto?`Od 8 sati rada, ${Math.floor(min/60)} h ${min%60?min%60+' min ':''}radiš za poreze i doprinose.`:'';
 const d=[['Tebi ostaje',S.neto-R.pdv,'var(--ink)'],['Doprinosi',R.pio+R.zdr+R.nez,'#c42a39'],['Porez na zaradu',R.por,'#ef8a94'],['PDV, procena',R.pdv,'#6f86b8']].filter(x=>x[1]>0);
 $('bar').innerHTML=d.map(x=>`<i style="width:${100*x[1]/R.trosak}%;background:${x[2]}"></i>`).join('');
 $('key').innerHTML=d.map(x=>`<div><i style="background:${x[2]}"></i><span>${x[0]}</span><b>${f(x[1]*k)} din</b></div>`).join('')+`<div><i></i><span>Ukupan trošak poslodavca</span><b>${f(R.trosak*k)} din</b></div>`;
 const mA=Math.max(R.pio,1),gr=S.mesto==='66'?'Beograd':S.mesto==='77'?'Tvoj grad':'Tvoja opština';
 $('fa').textContent=f((R.pio+R.zdr+R.nez+R.l)*k)+' din';$('fb').textContent=f(R.rep*k)+' din';
 lista($('la'),red('Penzioni fond',R.pio*k,mA*k,'Doprinos od 24% bruto osnovice. Ide pravo u fond iz kog se isplaćuju penzije.')+red('Zdravstveni fond',R.zdr*k,mA*k,'Doprinos od 10,3%. Ide u Republički fond za zdravstveno osiguranje.')+red(gr,R.l*k,mA*k,`${S.mesto}% poreza na tvoju zaradu ostaje mestu u kom imaš prebivalište.`)+red('Osiguranje za nezaposlene',R.nez*k,mA*k,'Doprinos od 0,75%. Ide Nacionalnoj službi za zapošljavanje.'));
 const mB=B[0][2];
 lista($('lb'),B.map(x=>red(x[1],R.rep*k*x[2]/UK,R.rep*k*mB/UK,`${x[3]} Ukupno ${(x[2]/1000).toFixed(1).replace('.',',')} mlrd dinara, ${(100*x[2]/UK).toFixed(1).replace('.',',')}% budžeta.`,'var(--ink)')).join(''));
 $('izb').innerHTML=B.map(x=>`<button class="pz-chip" data-k="${x[0]}" aria-pressed="${S.izb.includes(x[0])}">${KRATKO[x[0]]||x[1]}</button>`).join('');
 clearTimeout(crtaj.t);crtaj.t=setTimeout(slika,120);
 }
const cv=document.createElement('canvas');
// Boje slike su boje portala u svetloj i tamnoj temi (static/style.css)
const BOJE={svetla:{poz:'#f6f2ea',tekst:'#0f2142',tih:'#5d6679',lin:'#d3c9b6',crv:'#a11d2a',roze:'#e08a90',cel:'#8fa1c6',mod:'#4a68ab'},tamna:{poz:'#0f2142',tekst:'#f3efe6',tih:'#a9b8d8',lin:'#2d4474',crv:'#d62638',roze:'#ef8a94',cel:'#96a8ce',mod:'#5b7cc4'}};
function slika(){
 const P=BOJE[S.boja];
 const st=S.fmt==='story',W=1080,H=st?1920:1350,c=cv.getContext('2d'),L=st?150:96,D=st?930:984;cv.width=W;cv.height=H;
 const T=(t,x,y,font,col,al='left')=>{c.font=font;c.fillStyle=col;c.textAlign=al;c.fillText(t,x,y);return c.measureText(t).width};
 const I='Inter,Arial,sans-serif',SR='"Source Serif 4",Georgia,serif',din=S.mod==='din',m=st?262:72;
 c.fillStyle=P.poz;c.fillRect(0,0,W,H);
 let y=m+44;const lw=T('PRESTONICA',L,y,'800 50px "Playfair Display",Georgia,serif',P.tekst);T('.',L+lw,y,'800 50px "Playfair Display",Georgia,serif',P.crv);
 y+=104;
 if(din){T('Za poreze i doprinose mesečno dajem',L,y,`500 ${st?36:40}px ${I}`,P.tih);y+=112;const w=T(f(R.ukupno),L,y,`700 126px ${SR}`,P.tekst);T('din',L+w+20,y,`400 50px ${SR}`,P.tih)}
 else{T('Od svakih 1.000 dinara',L,y,`700 ${st?66:76}px ${SR}`,P.tekst);y+=st?76:86;T('mog poreza i doprinosa',L,y,`700 ${st?66:76}px ${SR}`,P.tekst)}
 y+=56;
 const q=din?1:1000/R.ukupno,d=[['Penzije',R.pio,P.crv],['Zdravstvo',R.zdr,P.roze],['Grad',R.l,P.cel],['Budžet',R.rep,P.tekst],['Nezaposleni',R.nez,P.mod]];
 if(S.mesto==='74')d[2][0]='Opština';
 const uk=d.reduce((s,x)=>s+x[1],0);let x=L;
 for(const e of d){const w=(D-L)*e[1]/uk;c.fillStyle=e[2];c.fillRect(x,y,w-4,74);x+=w}
 y+=74+46;const kw=(D-L)/5;
 d.forEach((e,i)=>{const X=L+i*kw;c.fillStyle=e[2];c.fillRect(X,y-20,20,20);T(e[0],X+27,y-2,`500 ${st?20:24}px ${I}`,P.tih);T(f(e[1]*q),X,y+50,`700 ${R.ukupno>4e5&&din?30:42}px ${SR}`,P.tekst)});
 y+=112;c.fillStyle=P.lin;c.fillRect(L,y,D-L,2);y+=56;
 T(din?'Iz budžetskog dela mesečno plaćam':'Od toga iz budžeta ide na',L,y,`500 32px ${I}`,P.tih);y+=20;
 const it=B.filter(b=>S.izb.includes(b[0])),rh=st?84:80;
 for(const b of it){const v=R.rep*q*b[2]/UK;T(KRATKO[b[0]]||b[1],L,y+54,`600 38px ${I}`,P.tekst);T((din||v>=10?f(v):v.toFixed(1).replace('.',','))+' din',D,y+54,`700 46px ${SR}`,P.tekst,'right');y+=rh;c.fillStyle=P.lin;c.fillRect(L,y-6,D-L,2)}
 const fy=st?1476:H-72;T('Izračunaj svoj',L,fy,`600 32px ${I}`,P.tih);T('prestonica.rs/porez',D,fy,`700 34px ${I}`,P.tekst,'right');
 // data: adresa, jer se blob: slika u nekim pregledačima ne može sačuvati dodirom
 $('slika').src=$('velika').src=cv.toDataURL('image/png');cv.toBlob(b=>{cv.b=b},'image/png')}
const upis=n=>{S.neto=Math.min(5e6,Math.max(0,n||0))};
$('neto').addEventListener('input',e=>{const n=+e.target.value.replace(/\D/g,'').slice(0,7);upis(n);e.target.value=n?f(n):'';crtaj()});
$('neto').addEventListener('focus',e=>e.target.select());
$('klizac').addEventListener('input',e=>{upis(+e.target.value);$('neto').value=f(S.neto);crtaj()});
$('brzo').addEventListener('click',e=>{const b=e.target.closest('button');if(b){upis(+b.dataset.n);$('neto').value=f(S.neto);crtaj()}});
for(const g of['mesto','god','per','fmt','boja','mod'])$(g).addEventListener('click',e=>{const b=e.target.closest('button');if(b){S[g]=b.dataset.v;if(g==='boja')rucno=1;crtaj()}});
$('pdv').addEventListener('change',e=>{S.pdv=e.target.checked;crtaj()});
$('deo').addEventListener('input',e=>{S.deo=+e.target.value;crtaj()});
$('izb').addEventListener('click',e=>{const b=e.target.closest('button');if(!b)return;const k=b.dataset.k,i=S.izb.indexOf(k);
 if(i>=0)S.izb.splice(i,1);else if(S.izb.length<6)S.izb.push(k);else{$('msg').textContent='Prvo skini jednu stavku, na slici ima mesta za šest.';return}$('msg').textContent='';crtaj()});
// Čuvanje: 1) meni za deljenje, 2) preuzimanje na računaru, 3) slika preko celog ekrana, koja radi i kad prva dva ne postoje
const dodir=navigator.maxTouchPoints>0&&matchMedia('(any-pointer:coarse)').matches; // i iPad sa tastaturom
const cela=$('cela'),otvori=()=>{cela.showModal?cela.showModal():cela.setAttribute('open','')},zatvori=()=>{cela.close?cela.close():cela.removeAttribute('open')};
if(dodir)$('cuvaj').textContent='Podeli ili sačuvaj sliku';
$('otvori').addEventListener('click',otvori);$('zatvori').addEventListener('click',zatvori);
$('cuvaj').addEventListener('click',async()=>{const m=$('msg');m.textContent='';
 if(dodir){
  try{const file=new File([cv.b],'moj-porez.png',{type:'image/png'});if(!navigator.canShare({files:[file]}))throw 0;await navigator.share({files:[file]})}
  catch(e){if(e?.name!=='AbortError')otvori()}return}
 const a=document.createElement('a');a.href=$('slika').src;a.download='moj-porez.png';a.click();m.textContent='Slika je sačuvana u preuzimanjima.'});
// Slika prati temu portala dok čitalac sam ne izabere boju
let rucno=0;const sistem=matchMedia('(prefers-color-scheme:dark)'),koren=document.documentElement;
const tema=()=>{if(!rucno){S.boja=(koren.dataset.theme||(sistem.matches?'dark':'light'))==='dark'?'tamna':'svetla';crtaj()}};
new MutationObserver(tema).observe(koren,{attributes:true,attributeFilter:['data-theme']});sistem.addEventListener?.('change',tema);
$('neto').value=f(S.neto);tema();
const zn='ŠĐČĆŽšđčćž0123';
Promise.all(['800 50px "Playfair Display"','700 76px "Source Serif 4"','400 50px "Source Serif 4"','500 32px Inter','600 38px Inter','700 34px Inter'].map(x=>document.fonts.load(x,zn))).then(slika,()=>{});
})();
