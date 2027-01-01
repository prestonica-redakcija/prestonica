// Kako je glasao tvoj kraj: pretraga mesta i ulica, rezultat po biračkom mestu, mapa opština i slika za deljenje.
// Podaci: zbir.json (opštine, mapa, raspodela), mesta.json (mesto -> opština), o/<id>.json (biračka mesta i ulice)
{
const K=document.getElementById('kg'),$=i=>document.getElementById('kg-'+i),BAZA=K.dataset.baza||'',PREGLED=K.hasAttribute('data-pregled');
const KRAJ=9999,LINK='https://rik.parlament.gov.rs/extfile/sr/election_results/';
const KAND=[['s','Radomir Saičić','Saičić'],['d','Ivica Dačić','Dačić'],['k','Bogoljub Karić','Karić']];
const e=t=>String(t??'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const n=x=>String(Math.round(x)).replace(/\B(?=(\d{3})+$)/g,'.');
const p1=x=>(Math.round(x*10)/10).toFixed(1).replace('.',','),pc=(a,b)=>b?100*a/b:0;
// od 11 do 14 i na kraju 0, 5 do 9: "mesta"; 1: "mesto"; 2 do 4: "mesta"
const mesta=k=>`${n(k)} ${k%10===1&&k%100!==11?'biračko mesto':[2,3,4].includes(k%10)&&![12,13,14].includes(k%100)?'biračka mesta':'biračkih mesta'}`;
const CIR={а:'a',б:'b',в:'v',г:'g',д:'d',ђ:'dj',е:'e',ж:'z',з:'z',и:'i',ј:'j',к:'k',л:'l',љ:'lj',м:'m',н:'n',њ:'nj',о:'o',п:'p',р:'r',с:'s',т:'t',ћ:'c',у:'u',ф:'f',х:'h',ц:'c',ч:'c',џ:'dz',ш:'s'};
const svedi=t=>t.toLowerCase().replace(/[а-џ]/g,c=>CIR[c]??c).replace(/đ/g,'dj').normalize('NFD').replace(/[\u0300-\u036f]/g,'').replace(/[^a-z0-9]+/g,' ').trim();
const mirno=matchMedia('(prefers-reduced-motion:reduce)');
let Z,MES=null,O={},JED={},st={op:'',bm:0,mera:'iz',zum:'sr',red:'broj',sve:false,fmt:'post',boja:'svetla'},ruka=false;
const uzmi=async f=>{const r=await fetch(BAZA+f);if(!r.ok)throw Error(f+' '+r.status);return r.json()};

// ---- jedinice: opština, grupa (Beograd, Niš...) i cela Srbija imaju isti oblik
const saberi=(id,ime,L)=>{const z={id,n:ime,grupa:L.map(j=>j.id)};for(const k of['m','mo','u','uo','gl','ou','og','po','pd'])z[k]=L.reduce((a,j)=>a+(j[k]||0),0);
 const V=L.filter(j=>j.s!==null),W=L.filter(j=>j.st!==null);z.osn=V.reduce((a,j)=>a+j.gl,0);z.oosn=W.reduce((a,j)=>a+j.og,0);
 for(const k of['s','d','k','nv'])z[k]=V.length?V.reduce((a,j)=>a+j[k],0):null;for(const k of['st','sn'])z[k]=W.length?W.reduce((a,j)=>a+j[k],0):null;return z};
const jed=id=>JED[id||''];
// biračka mesta na kojima se glasa ponovo (Z.pon). Spisak je u podacima samo dok RIK za njih nema rezultat; posle glasanja se menja vreme u rečenici
const ponovo=(op,bm)=>Z.pon?.m.find(m=>m[0]===op&&(!bm||m[1]===bm)),glasa=()=>Date.now()>Date.parse(Z.pon.kraj)?'glasalo':'glasa';
// ono što kartica prikazuje, bez obzira na to da li je mesto, opština ili Srbija
function podatak(){
 const j=jed(st.op);if(st.bm){const b=O[st.op]?.b.find(b=>b[0]===st.bm);if(b){const[broj,naziv,mesto,adresa,u,gl,nv,s,d,k,ou,og,ost,osn,fl,nap,zap]=b;
  return{vrsta:'bm',broj,ime:`Biračko mesto ${broj}`,naziv,adresa:[adresa,mesto&&svedi(mesto)!==svedi(j.n)?mesto:''].filter(Boolean).join(', '),u,gl,nv,s,d,k,osn:gl,ou,og,st:ost,sn:osn,oosn:og,fl,nap,zap,j,odnos:og>=10&&gl!==null?pc(gl,og):null}}}
 return{vrsta:st.op?'op':'sr',ime:j.n,u:st.op?j.uo:j.u,gl:j.gl,nv:j.nv,s:j.s,d:j.d,k:j.k,osn:j.osn??j.gl,ou:j.ou,og:j.og,st:j.st,sn:j.sn,oosn:j.oosn??j.og,fl:!j.mo?1:j.s===null?2:0,nap:'',j,odnos:j.po>=10?pc(j.pd,j.po):null}}
const izl=x=>x.gl===null||!x.u?null:pc(x.gl,x.u);
const vise=v=>{const L=Z.kv;let i=0;while(i<100&&L[i+1]<=v)i++;return i>=100?100:i+(L[i+1]>L[i]?(v-L[i])/(L[i+1]-L[i]):0)}; // od koliko odsto mesta je veća izlaznost
function sto(x){const T=x.fl===2||x.s===null?[['g',x.gl]]:[['s',x.s],['d',x.d],['k',x.k],['n',Math.max(0,x.osn-x.s-x.d-x.k)]],f=x.fl===2||x.s===null||!x.osn?1:x.gl/x.osn,u=Math.max(x.u,x.gl);
 const L=[...T.map(([c,v])=>[c,100*v*f/u]),['0',100*(u-x.gl)/u]].map(([c,v])=>({c,k:Math.floor(v),r:v-Math.floor(v)}));let o=100-L.reduce((a,q)=>a+q.k,0);for(const q of[...L].sort((a,b)=>b.r-a.r))if(o-->0)q.k++;return L}

// ---- kartica
function hist(v,natpis){const B=Z.hist,W=560,H=150,m=Math.max(...B),w=W/B.length,i=v===null?-1:Math.min(B.length-1,Math.floor(v/2)),md=Z.kv[50];
 const x=v===null?0:Math.min(W-2,v*W/80),kr=x>W*.72?'end':x<W*.2?'start':'middle';
 return`<svg class="kg-hist" viewBox="0 -34 ${W} ${H+62}" role="img" aria-label="Raspodela izlaznosti po biračkim mestima. ${v===null?'':`Ovde ${p1(v)} odsto.`} Na polovini mesta glasalo je manje od ${p1(md)} odsto.">${B.map((q,k)=>`<rect class="${k===i?'ov':''}" x="${(k*w+1).toFixed(1)}" y="${(H-q/m*H).toFixed(1)}" width="${(w-2).toFixed(1)}" height="${(q/m*H).toFixed(1)}"/>`).join('')}<line x1="0" x2="${W}" y1="${H}" y2="${H}"/>${[0,20,40,60,80].map(q=>`<text x="${q*W/80}" y="${H+20}" text-anchor="${q?q===80?'end':'middle':'start'}">${q} %</text>`).join('')}${v===null?'':`<text class="ov" x="${x}" y="-14" text-anchor="${kr}">${natpis} ${p1(v)} %</text>`}</svg>`}
function tabela(x){const R=[[x.vrsta==='bm'?'Ovo mesto':x.ime,x]];if(x.vrsta==='bm')R.push([x.j.n,zaj(x.j)]);if(x.vrsta!=='sr')R.push(['Srbija',zaj(jed(''))]);if(R.length<2)return'';
 const v=(f,s=' %')=>R.map(([,q])=>{const y=f(q);return`<td>${y===null||y===undefined?'skriveno':s?p1(y)+s:n(y)}</td>`}).join('');
 return`<div class="kg-por"><h3>Poređenje</h3><table class="kg-tab"><thead><tr><th><span class="kg-vh">Podatak</span></th>${R.map(([i])=>`<th scope="col">${e(i)}</th>`).join('')}</tr></thead><tbody><tr><th scope="row">Izašlo</th>${v(izl)}</tr>${KAND.map(([k,,i])=>`<tr><th scope="row">${i}</th>${v(q=>q.s===null?null:pc(q[k],q.osn))}</tr>`).join('')}${R.every(([,q])=>q.odnos!==null)?`<tr><th scope="row">Glasača na 100 oktobarskih</th>${v(q=>q.odnos,'')}</tr>`:''}</tbody></table></div>`}
const zaj=j=>({u:j.id?j.uo:j.u,gl:j.gl,s:j.s,d:j.d,k:j.k,osn:j.osn??j.gl,odnos:j.po>=10?pc(j.pd,j.po):null});
function kartica(){
 const x=podatak(),v=izl(x),D=sto({...x,gl:x.gl??0}),put=x.vrsta==='sr'?'':`<p class="kg-put"><button type="button" data-op="">Srbija</button>${x.vrsta==='bm'||x.j.g?`<span>/</span>`:''}${x.j.g?`<button type="button" data-op="${x.j.g}">${e(jed(x.j.g).n)}</button>`:''}${x.vrsta==='bm'?`${x.j.g?'<span>/</span>':''}<button type="button" data-op="${x.j.id}">${e(x.j.n)}</button>`:''}</p>`;
 const po=x.vrsta==='sr'?null:ponovo(x.j.id,x.broj),naz=x.vrsta==='bm'?`<h2>${e(x.ime)}</h2><p class="kg-adr">${e(x.naziv)}${x.adresa?', '+e(x.adresa):''}</p>`:`<h2>${e(x.ime)}</h2><p class="kg-adr">${x.vrsta==='sr'?`Obrađeno ${n(x.j.mo)} od ${mesta(x.j.m)}`:x.j.mo<x.j.m?`Obrađeno ${n(x.j.mo)} od ${mesta(x.j.m)}`:mesta(x.j.m)}${po&&x.vrsta==='op'?`. Na mestu ${po[1]} ${glasa()} se ponovo ${Z.pon.dan}.`:''}</p>`;
 if(po&&x.vrsta==='bm'){$('rez').innerHTML=`${put}${naz}<div class="kg-tot"><b>${Z.pon.kratko}</b><span><span>ovde se ${glasa()}</span> <span>ponovo</span></span></div><p class="kg-sum">${Z.pon.kad}. Glasanje od 27. decembra na ovom mestu se ne računa.${x.ou?` U oktobru je ovde glasalo ${n(x.og)} od ${n(x.ou)} upisanih.`:''}</p>${ulice(x.broj)}`;return x}
 if(x.fl===1){$('rez').innerHTML=`${put}${naz}<p class="kg-nap" style="margin-top:16px">RIK još nije obradio ${x.vrsta==='bm'?'ovo biračko mesto':'nijedno mesto ovde'}. ${x.u?`Upisano je ${n(x.u)} birača.`:''}</p>`;return x}
 const q=vise(v),rang=x.vrsta==='sr'?'':x.vrsta==='bm'?q>=99.5?x.j.id==='inostranstvo'?'To je više nego na skoro svim biračkim mestima u Srbiji.':'To je jedna od najvećih izlaznosti u Srbiji.':q<=.5?'To je jedna od najmanjih izlaznosti u Srbiji.':`To je više nego na ${n(Math.max(1,q))} odsto biračkih mesta u Srbiji.`:'';
 const leg=[...(x.s===null?[['g','Glasalo','var(--ink)']]:[...KAND.map(([c,,i])=>[c,i,`var(--kg-${c})`]),['n','Nevažeći','']]),['0','Nije glasalo','var(--kg-0)']].map(([c,i,b])=>[i,b,D.find(d=>d.c===c).k,c]);
 const odv=Math.round(v),kand=x.s===null?`<h3>Za koga su glasali</h3><p class="kg-nap">Ovde ne pišemo za koga je glasano. ${x.gl?'Mesto je malo ili su svi glasali isto, pa bi se otkrio nečiji glas.':'Na ovom mestu nije glasao niko.'}</p>`:
  `<h3>Za koga su glasali</h3><ul class="kg-kan">${KAND.map(([c,i])=>`<li><span>${i}</span><b>${p1(pc(x[c],x.osn))}&nbsp;%</b><u><i style="--c:var(--kg-${c});width:${pc(x[c],x.osn).toFixed(1)}%"></i></u><small>${n(x[c])} ${glas(x[c])}</small></li>`).join('')}</ul><p class="kg-sit" style="margin-top:14px">Nevažećih listića: ${n(x.nv)}, odnosno ${p1(pc(x.nv,x.osn))}&nbsp;%.</p>`;
 const io=x.ou?pc(x.og,x.ou):null,okt=x.odnos===null||io===null?'':`<div><h3>${x.vrsta==='bm'?'Isto mesto u oktobru':'Poređenje sa oktobrom'}</h3><div class="kg-okt"><div><span>25. oktobar</span><u><i style="width:${Math.min(100,io).toFixed(1)}%"></i></u><b>${p1(io)}&nbsp;%</b></div><div><span>27. decembar</span><u><i style="width:${Math.min(100,v).toFixed(1)}%"></i></u><b>${p1(v)}&nbsp;%</b></div></div>
  <p class="kg-tih" style="margin-top:12px">Na svakih 100 glasača iz oktobra, u decembru ${padez(Math.round(x.odnos))}.${x.st===null?'':` U oktobru je Studentska lista ovde imala ${p1(pc(x.st,x.oosn))}&nbsp;%, a lista SNS-a ${p1(pc(x.sn,x.oosn))}&nbsp;%.`}</p></div>`;
 $('rez').innerHTML=`${put}<div class="kg-dve" style="margin-top:${put?0:4}px"><div>${naz}<div class="kg-tot"><b>${odv}</b><span><span>od 100 upisanih</span> <span>je glasalo</span></span></div><p class="kg-sum">Glasalo je ${n(x.gl)} od ${n(x.u)} upisanih. ${rang}</p>
  <div class="kg-sto" role="img" aria-label="Od 100 upisanih: ${leg.map(([i,,k])=>`${i} ${k}`).join(', ')}">${D.flatMap(d=>Array(d.k).fill(`<i class="${d.c}"></i>`)).join('')}</div>
  <ul class="kg-leg" aria-hidden="true">${leg.map(([i,b,k,c])=>`<li><i class="${c}" style="--c:${b}"></i>${i} <b>${k}</b></li>`).join('')}</ul></div>
  <div>${x.nap?`<p class="kg-nap" style="margin-bottom:22px"><b>Greška u tabeli.</b> ${e(x.nap)}</p>`:''}${kand}</div></div>
  <div class="kg-dve"><div><h3>Izlaznost po biračkim mestima u Srbiji</h3>${hist(v,x.vrsta==='sr'?'Srbija':'ovde')}</div>${okt}${tabela(x)}</div>${x.vrsta==='bm'?ulice(x.broj):''}${x.zap?`<p style="margin:18px 0 0"><a target="_blank" rel="noopener" href="${LINK+encodeURI(x.zap)}">Zapisnik sa ovog mesta na sajtu RIK-a</a></p>`:''}`;
 return x}
const glas=k=>k%10===1&&k%100!==11?'glas':[2,3,4].includes(k%10)&&![12,13,14].includes(k%100)?'glasa':'glasova';
const padez=k=>k%10===1&&k%100!==11?`došao je ${k}`:[2,3,4].includes(k%10)&&![12,13,14].includes(k%100)?`došla su ${k}`:`došlo je ${k}`;
function ulice(broj){const o=O[st.op],si=o.b.findIndex(b=>b[0]===broj),L=[];for(const[im,pl,tip,op]of o.u)for(const[s,t]of op)if(s===si)L.push([im,pl,tip?'':t]);if(!L.length)return'';
 return`<details class="kg-ul"><summary>Ulice i sela na ovom biračkom mestu (${L.length})</summary><ul>${L.map(([i,p,t])=>`<li>${e(i)}${p&&svedi(p)!==svedi(jed(st.op).n)?`, ${e(p)}`:''}<span>${e(t)}</span></li>`).join('')}</ul></details>`}

const VAN=['inostranstvo','zatvori'];
// ---- spisak: mesta u opštini, ili opštine u zemlji
function spisak(){
 const x=jed(st.op),bm=x&&st.op&&!x.grupa;let L,nas;
 if(bm){const o=O[st.op];if(!o){$('lista').innerHTML='';return}L=o.b.map(b=>({k:b[0],n:b[1],d:[b[3],b[2]&&svedi(b[2])!==svedi(x.n)?b[2]:'',ponovo(x.id,b[0])?`ponovo se ${glasa()} ${Z.pon.dan}`:''].filter(Boolean).join(', '),v:b[5]===null?null:pc(b[5],b[4]),br:b[0]}));nas=`Sva biračka mesta: ${x.n}`}
 else{L=(x.grupa||Z.j.map(j=>j.id)).map(i=>jed(i)).filter(j=>j.uo&&!VAN.includes(j.id)).map(j=>({op:j.id,n:j.n,d:mesta(j.m),v:pc(j.gl,j.uo)}));nas=x.grupa?x.id==='beograd'?'Opštine u Beogradu':`${x.n}, po delovima`:'Opštine po izlaznosti'}
 const red=bm?st.red:st.red==='niz'?'niz':'vis';L.sort((a,b)=>red==='broj'?a.br-b.br:(b.v??-1)-(a.v??-1));if(red==='niz')L=L.filter(q=>q.v!==null).reverse();
 const kr=st.sve?L.length:12,T=[...(bm?[['broj','Po broju']]:[]),['vis','Najviša'],['niz','Najniža']];
 $('lista').innerHTML=`<div class="kg-hd"><h2>${e(nas)}</h2><div class="kg-seg">${T.map(([v,i])=>`<button type="button" data-red="${v}" aria-pressed="${v===red}">${i}</button>`).join('')}</div></div><ul class="kg-red${bm?'':' bez'}">${L.slice(0,kr).map(q=>`<li><button type="button" ${q.op?`data-op="${q.op}"`:`data-bm="${q.k}"`}>${bm?`<em>${q.k}</em>`:''}<span>${e(q.n)}<small>${e(q.d)}</small></span><b>${q.v===null?'nema':p1(q.v)+' %'}</b><u><i style="width:${Math.min(100,q.v??0).toFixed(1)}%"></i></u></button></li>`).join('')}</ul>${L.length>kr?`<button type="button" class="kg-jos">Prikaži svih ${L.length}</button>`:''}${bm||x.grupa?'':`<p class="kg-tih" style="margin-top:16px">Posebno se vode ${VAN.map(i=>jed(i)).filter(j=>j&&j.uo).map(j=>`<button type="button" class="kg-veza" data-op="${j.id}">${e(j.n).toLowerCase()}</button> (${p1(pc(j.gl,j.uo))} %)`).join(' i ')}.</p>`}`}

// ---- spisak mesta na kojima se glasa ponovo
function ponovno(){const P=Z.pon;if(!P)return;$('ponovo').hidden=false;
 $('ponovo').innerHTML=`<h2>Ponovo se ${glasa()} na ${mesta(P.m.length)}</h2><p class="kg-tih">${P.kad}. Glasanje od 27. decembra na tim mestima se ne računa.</p><ul class="kg-pon">${P.m.map(([o,b,m])=>`<li><button type="button" data-op="${o}" data-bm="${b}"><b>${e(jed(o).n)}</b><span>mesto ${b}, ${e(m)}</span></button></li>`).join('')}</ul>`}

// ---- mapa
const MERE={iz:['Izlaznost',j=>j.uo?pc(j.gl,j.uo):null,v=>p1(v)+' %','var(--kg-m)','izašlo'],ok:['Naspram oktobra',j=>j.po>=10?pc(j.pd,j.po):null,v=>n(v),'var(--kg-m)','glasača na 100 oktobarskih'],s:['Saičić',j=>j.s===null?null:pc(j.s,j.osn??j.gl),v=>p1(v)+' %','var(--kg-s)','za Saičića'],d:['Dačić',j=>j.s===null?null:pc(j.d,j.osn??j.gl),v=>p1(v)+' %','var(--kg-d)','za Dačića'],k:['Karić',j=>j.s===null?null:pc(j.k,j.osn??j.gl),v=>p1(v)+' %','var(--kg-k)','za Karića']};
let bgOkvir=null;
function mapa(){
 const[,f,t,boja]=MERE[st.mera],S=$('svg');
 if(!S.childElementCount){S.innerHTML=Z.o.map(o=>`<path d="${o.d}" data-op="${o.id}" tabindex="0" role="button" aria-label="${e(jed(o.id).n)}"/>`).join('');const B=Z.o.filter(o=>jed(o.id).g==='beograd').map(o=>o.bb);bgOkvir=[Math.min(...B.map(b=>b[0])),Math.min(...B.map(b=>b[1])),Math.max(...B.map(b=>b[2])),Math.max(...B.map(b=>b[3]))]}
 const V=Z.o.map(o=>f(jed(o.id))),R=V.filter(v=>v!==null).sort((a,b)=>a-b),G=[.2,.4,.6,.8].map(q=>R[Math.floor(q*(R.length-1))]),kl=v=>G.filter(g=>v>g).length,mix=k=>`color-mix(in oklab,${boja} ${[14,34,56,78,100][k]}%,var(--surface-2))`;
 const ovde=st.op;[...S.children].forEach((p,i)=>{p.style.setProperty('--f',V[i]===null?'var(--line)':mix(kl(V[i])));p.classList.toggle('ov',Z.o[i].id===ovde)});S.querySelectorAll('.ov').forEach(p=>S.append(p));Z.o=[...S.children].map(p=>Z.o.find(o=>o.id===p.dataset.op&&o.d===p.getAttribute('d')));
 const b=st.zum==='bg'?[bgOkvir[0]-14,bgOkvir[1]-14,bgOkvir[2]-bgOkvir[0]+28,bgOkvir[3]-bgOkvir[1]+28]:[0,0,Z.w,Z.h];S.setAttribute('viewBox',b.join(' '));S.style.setProperty('--deb',(b[2]/420).toFixed(2));
 $('skala').innerHTML=[0,1,2,3,4].map(k=>`<li><i style="--f:${mix(k)}"></i>${k===0?`do ${t(G[0])}`:k===4?`preko ${t(G[3])}`:`${t(G[k-1])} do ${t(G[k])}`}</li>`).join('');
 natpisMape(ovde&&Z.o.some(o=>o.id===ovde)?ovde:'')}
function natpisMape(id){const j=jed(id),[ime,f,t,,op]=MERE[st.mera],v=j?f(j):null;
 $('cap').innerHTML=!id?`<b>${ime}</b><span class="kg-tih">Dodirni opštinu na mapi.</span>`:`<b>${e(j.n)}</b><span class="kg-tih">${v===null?'Nema podatka':`${t(v)} ${op}`}</span>${id===st.op?'':`<button type="button" data-op="${id}">Prikaži rezultat</button>`}`}

// ---- pretraga
// greška u kucanju ili u očitavanju: najmanji broj izmena da upit postane početak neke reči u nazivu
function blizu(s,k){let naj=9;for(let p=0;p<k.length;p=k.indexOf(' ',p)+1||k.length){let r=Array.from({length:s.length+1},(_,i)=>i),kr=r[s.length];
  for(let j=p;j<Math.min(k.length,p+s.length+2);j++){const t=[r[0]+1];for(let i=1;i<=s.length;i++)t[i]=Math.min(r[i]+1,t[i-1]+1,r[i-1]+(s[i-1]===k[j]?0:1));r=t;kr=Math.min(kr,r[s.length])}
  naj=Math.min(naj,kr);if(!naj)break}return naj}
function trazi(q,L,kljuc,max=8){const s=svedi(q);if(!s)return[];const R=[];for(const x of L){const k=kljuc(x),i=k.indexOf(s);if(i<0)continue;R.push([(i===0?0:k[i-1]===' '?1:3)+(k===s?-1:0)+(x.p||0),k.length,x])}if(!R.length&&s.length>4)for(const x of L){const d=blizu(s,kljuc(x));if(d<=(s.length>7?2:1))R.push([d+(x.p||0)/9,kljuc(x).length,x])}
 return R.sort((a,b)=>a[0]-b[0]||a[1]-b[1]).slice(0,max).map(r=>r[2])}
function kombo(i,izvor,izaberi){
 const u=$('q'+i),l=$('l'+i),x=$('x'+i);let L=[],a=-1;
 const zatvori=()=>{l.hidden=true;u.setAttribute('aria-expanded','false');u.removeAttribute('aria-activedescendant');a=-1};
 const oznaci=k=>{a=k;[...l.children].forEach((c,j)=>c.setAttribute('aria-selected',j===a));if(a>=0){u.setAttribute('aria-activedescendant',l.children[a].id);l.children[a].scrollIntoView({block:'nearest'})}};
 const uzmiga=k=>{const y=L[k];if(!y)return;zatvori();u.blur();izaberi(y)};
 const otvori=()=>{x.hidden=!u.value;if(!u.value.trim()){zatvori();return}L=izvor(u.value);l.replaceChildren(...(L.length?L.map((y,k)=>{const c=document.createElement('li'),s=document.createElement('span'),m=document.createElement('small');c.id=`kg-p${i}-${k}`;c.setAttribute('role','option');s.textContent=y.n;m.textContent=y.o||'';c.append(s,m);c.onpointerdown=v=>v.preventDefault();c.onclick=()=>uzmiga(k);return c}):[Object.assign(document.createElement('li'),{className:'nema',textContent:i===1?'Nema takvog mesta. Probaj ime opštine.':'Nema te ulice u odluci. Izaberi mesto iz spiska ispod.'})]));l.hidden=false;u.setAttribute('aria-expanded','true');if(L.length)oznaci(0)};
 u.addEventListener('input',()=>{u.classList.remove('dugo');otvori()});u.addEventListener('focus',()=>{u.select();if(i===1&&!MES)ucitajMesta()});u.addEventListener('blur',()=>setTimeout(zatvori,150));
 u.addEventListener('keydown',v=>{if(v.key==='Escape')return zatvori();if(l.hidden||!L.length)return;if(v.key==='ArrowDown'||v.key==='ArrowUp'){v.preventDefault();oznaci((a+(v.key==='ArrowDown'?1:L.length-1))%L.length)}else if(v.key==='Enter'){v.preventDefault();uzmiga(Math.max(0,a))}});
 return{upisi:t=>{u.value=t;u.classList.toggle('dugo',t.length>18);x.hidden=!t},x,u,otvori}}
let SVA=[];const ucitajMesta=async()=>{if(MES)return;MES=[];try{MES=(await uzmi('mesta.json')).map(([i,o])=>({n:i,o:`mesto, ${jed(o).n}`,op:o,mesto:i,p:2.2,k:svedi(i)}));SVA=SVA.concat(MES);if(document.activeElement===$('q1')&&$('q1').value)K1.otvori()}catch(g){MES=null}};
const K1=kombo(1,q=>trazi(q,SVA,x=>x.k),x=>{idi(x.op,0,x.mesto)});
// kako se ulica zove u razgovoru ili kako se ranije zvala (samo Beograd)
const NARODNI={'kneza mihaila':'knez mihailova','bulevar kralja aleksandra':'bulevar revolucije','bulevar zorana djindjica':'bulevar avnoj a','bulevar mihajla pupina':'bulevar lenjina','bulevar despota stefana':'29 novembra','kralja milana':'marsala tita','bulevar oslobodjenja':'bulevar jna','bulevar kralja aleksandra i karadjordjevica':'savska'};
// "ulica Njegoševa 12": reč ulica se preskače, a broj se pamti i sam bira biračko mesto
let BROJ=0;
function nadjiUlicu(q){
 BROJ=0;const t=q.trim().replace(/^(ulica|ul\.?|улица|ул\.?)\s+/i,''),m=/^(.*\D)\s*(\d{1,3})\s*[a-zа-џ]?$/i.exec(t);
 const f=x=>{const R=trazi(x,ULI,y=>y.k),b=x.replace(/^(bulevar|bul\.?|булевар|бул\.?)\s+/i,'');return R.length||b===x?R:trazi(b,ULI,y=>y.k)};
 if(m&&svedi(m[1])&&!ULI.some(x=>x.k.includes(svedi(t)))){const R=f(m[1]);if(R.length){BROJ=+m[2];return R}}
 return f(t)}
const K2=kombo(2,nadjiUlicu,x=>ulica(x));
let ULI=[],U=null;
$('x1').onclick=()=>{K1.upisi('');idi('',0);K1.u.focus()};$('x2').onclick=()=>{K2.upisi('');U=null;izbor();K2.u.focus()};
function ulica(x){U=x;K2.upisi(x.n);const S=x.u[3];if(S.length===1){idi(st.op,O[st.op].b[S[0][0]][0]);return}izbor();const k=$('kuc');if(k&&BROJ){k.value=BROJ;k.oninput(null,true)}else if(k)k.focus();else $('izbor').querySelector('button')?.focus()}
const sadrzi=(iv,b)=>iv===0||iv.some(([a,c,p])=>a<=b&&b<=c&&(p===2||b%2===p));
function izbor(){
 const Q=$('izbor');if(!U||U.u[3].length<2){Q.innerHTML='';return}const b=O[st.op].b,S=U.u[3],br=!U.u[2]&&S.some(s=>s[2]&&s[2].length),nec=!br&&S.every(s=>s[1]==='brojevi nisu čitljivi');
 Q.innerHTML=`<div class="kg-kuc">${br?`<label for="kg-kuc">Kućni broj</label><div class="kg-big"><input id="kg-kuc" inputmode="numeric" autocomplete="off" maxlength="5" placeholder="broj"></div><p class="kg-sit kg-ned" role="status"></p>`:`<p class="kg-tih" style="padding-bottom:10px">${nec?'Ova ulica je podeljena na više biračkih mesta, a kućni brojevi u objavljenoj odluci nisu čitljivi. Izaberi svoje mesto.':'Ovde ima više biračkih mesta. Izaberi svoje.'}</p>`}<ul class="kg-opc">${S.map(([i,t])=>`<li><button type="button" data-bm="${b[i][0]}"><b>Biračko mesto ${b[i][0]}</b><span>${nec?'':e(t)}</span><small>${e([b[i][1],b[i][3]].filter(Boolean).join(', '))}</small></button></li>`).join('')}</ul></div>`;
 const k=$('kuc');if(k)k.oninput=(_,skoci)=>{const v=parseInt(k.value,10),L=[...Q.querySelectorAll('.kg-opc li')],P=S.map(s=>v>0&&sadrzi(s[2],v));L.forEach((l,i)=>{l.classList.toggle('ovaj',P[i]);l.hidden=v>0&&P.some(Boolean)&&!P[i]});Q.querySelector('.kg-ned').textContent=v>0&&!P.some(Boolean)?`Za broj ${v} u odluci nije navedeno biračko mesto. Izaberi najbliži opseg.`:'';if(P.filter(Boolean).length===1){const y=b[S[P.indexOf(true)][0]][0];if(y!==st.bm||skoci)idi(st.op,y,null,!skoci)}}}

// ---- kretanje kroz stranicu
async function idi(op,bm,mesto,ostani){
 if(op&&!jed(op)){op='';bm=0}const nova=op!==st.op;st.op=op;st.bm=bm||0;const j=jed(op);
 if(nova){st.red='broj';st.sve=false;U=null;ULI=[];K2.upisi('');$('izbor').innerHTML=''}
 if(op&&!j.grupa&&!O[op]){try{O[op]=await uzmi(`o/${op}.json`)}catch(g){$('rez').innerHTML='<p class="kg-nap">Podaci se nisu učitali. Proveri vezu i probaj ponovo.</p>';st.op='~';return}if(st.op!==op)return}
 const o=op&&!j.grupa?O[op]:null;if(st.bm&&!(o&&o.b.some(b=>b[0]===st.bm)))st.bm=0;
 if(nova||mesto)K1.upisi(mesto||(op?j.n:''));
 $('f2').hidden=!(o&&o.u.length);if(o&&(nova||!ULI.length))ULI=o.u.map(u=>({n:u[0]+(u[1]&&svedi(u[1])!==svedi(j.n)?`, ${u[1]}`:''),o:u[2]?'selo ili naselje':u[3].length>1?`${u[3].length} mesta`:`mesto ${o.b[u[3][0][0]][0]}`,u,p:u[1]&&svedi(u[1])===svedi(j.n)?-.5:0,k:svedi(u[0]+' '+u[1]+' '+(u[4]||[]).join(' '))+(j.g==='beograd'&&NARODNI[svedi(u[0])]?' '+NARODNI[svedi(u[0])]:'')}));
 if(mesto)for(const x of ULI)x.p=svedi(x.u[1])===svedi(mesto)?-1.5:0;   // ulice izabranog sela idu ispred istih ulica u drugim selima
 $('lb2').textContent=o&&o.u.every(u=>u[2])?'Selo ili naselje':'Ulica ili selo';
 // selo iz prvog koraka je već i odgovor na drugi
 if(mesto&&o&&!bm){const m=ULI.find(u=>u.u[2]&&svedi(u.u[0])===svedi(mesto));if(m){ulica(m);if(m.u[3].length===1)return}}
 crtaj();try{history.replaceState(null,'',op?`#${op}${st.bm?'-'+st.bm:''}`:location.pathname+location.search)}catch(g){}
 const x=podatak();$('stanje').textContent=`${x.vrsta==='bm'?x.j.n+', ':''}${x.ime}. ${x.gl!==null?`Glasalo ${Math.round(izl(x)??0)} od 100 upisanih.`:x.vrsta==='bm'&&ponovo(x.j.id,x.broj)?`Ovde se ${glasa()} ponovo ${Z.pon.dan}.`:''}`;
 if(krenulo&&(st.bm||nova)&&!ostani){const uli=!st.bm&&!$('f2').hidden,c=uli?$('f2'):$('rez'),r=c.getBoundingClientRect(),v=vrh();K.style.setProperty('--vrh',v+'px');if(uli||r.top<v||r.top>innerHeight*.55)c.scrollIntoView({block:'start',behavior:mirno.matches?'auto':'smooth'})}}
// visina zaglavlja koje na portalu ostaje zalepljeno pri vrhu
const vrh=()=>Math.max(0,...['.mbar','.mast','.mast .nav'].map(q=>{const x=document.querySelector(q);if(!x)return 0;const c=getComputedStyle(x);return c.display==='none'||!/fixed|sticky/.test(c.position)?0:(parseFloat(c.top)||0)+x.offsetHeight}));
let krenulo=false;
function crtaj(){kartica();spisak();mapa();dugmad();clearTimeout(crtaj.t);crtaj.t=setTimeout(slika,150)}
function dugmad(){for(const g of['mera','zum','fmt','boja'])$(g).querySelectorAll('button').forEach(b=>b.setAttribute('aria-pressed',b.dataset.v===st[g]))}
K.addEventListener('click',v=>{const b=v.target.closest('button');if(!b)return;
 if(b.dataset.op!==undefined)idi(b.dataset.op,+b.dataset.bm||0);else if(b.dataset.bm)idi(st.op,+b.dataset.bm);
 else if(b.dataset.red){st.red=b.dataset.red;st.sve=false;spisak()}else if(b.classList.contains('kg-jos')){st.sve=true;spisak()}});
for(const g of['mera','zum','fmt','boja'])$(g).addEventListener('click',v=>{const b=v.target.closest('button');if(!b)return;st[g]=b.dataset.v;if(g==='boja')ruka=true;dugmad();if(g==='mera'||g==='zum')mapa();else slika()});
$('svg').addEventListener('pointerover',v=>{if(v.pointerType==='mouse'&&v.target.dataset.op)natpisMape(v.target.dataset.op)});
$('svg').addEventListener('click',v=>{const o=v.target.dataset?.op;if(!o)return;if(v.pointerType==='mouse')idi(o,0);else{$('svg').querySelectorAll('.ov').forEach(p=>p.classList.remove('ov'));v.target.classList.add('ov');natpisMape(o)}});
$('svg').addEventListener('keydown',v=>{if((v.key==='Enter'||v.key===' ')&&v.target.dataset.op){v.preventDefault();idi(v.target.dataset.op,0)}});

// ---- slika za deljenje. Boje su boje portala u svetloj i tamnoj temi (static/style.css)
const BOJE={svetla:{poz:'#f6f2ea',tekst:'#0f2142',tih:'#5d6679',lin:'#d3c9b6',crv:'#a11d2a',prazno:'#cfc5b3',s:'#a87405',d:'#b8325f',k:'#2b7fb8'},tamna:{poz:'#0f2142',tekst:'#f3efe6',tih:'#a9b8d8',lin:'#2d4474',crv:'#d62638',prazno:'#34435f',s:'#c28f22',d:'#d9537f',k:'#3f8fd0'}};
const cv=document.createElement('canvas');
function slika(){
 const x=podatak(),P=BOJE[st.boja],pr=st.fmt==='story',W=1080,H=pr?1920:1350,c=cv.getContext('2d'),L=96,D=984;cv.width=W;cv.height=H;
 const I='Inter,Arial,sans-serif',S='"Source Serif 4",Georgia,serif',T=(t,X,Y,f,b,al='left')=>{c.font=f;c.fillStyle=b;c.textAlign=al;c.fillText(t,X,Y);return c.measureText(t).width};
 const uklopi=(t,sir,v,f)=>{for(;v>24;v-=2){c.font=f(v);if(c.measureText(t).width<=sir)break}return v};
 c.fillStyle=P.poz;c.fillRect(0,0,W,H);let y=pr?300:116;const lw=T('PRESTONICA',L,y,'800 46px "Playfair Display",Georgia,serif',P.tekst);T('.',L+lw,y,'800 46px "Playfair Display",Georgia,serif',P.crv);
 const nas=x.vrsta==='bm'?`${x.j.n}, mesto ${x.broj}`:x.ime,v=izl(x);y+=pr?120:104;let f=uklopi(nas,D-L,76,q=>`700 ${q}px ${S}`);T(nas,L,y,`700 ${f}px ${S}`,P.tekst);
 if(x.vrsta==='bm'){y+=52;f=uklopi(x.naziv,D-L,34,q=>`500 ${q}px ${I}`);T(x.naziv,L,y,`500 ${f}px ${I}`,P.tih)}
 if(v===null&&x.vrsta==='bm'&&ponovo(x.j.id,x.broj)){y+=pr?250:206;const w=T(Z.pon.kratko,L-6,y,`700 ${pr?250:216}px ${S}`,P.tekst);T(`ovde se ${glasa()}`,L+w+22,y-62,`500 42px ${I}`,P.tih);T('ponovo',L+w+22,y-8,`500 42px ${I}`,P.tih);T(Z.pon.kad,L,y+(pr?110:92),`600 38px ${I}`,P.tekst)}
 else if(v===null){T('RIK još nije obradio ovo mesto.',L,y+120,`500 40px ${I}`,P.tekst)}else{
 y+=pr?250:206;const w=T(String(Math.round(v)),L-6,y,`700 ${pr?250:216}px ${S}`,P.tekst);T('od 100 upisanih',L+w+22,y-62,`500 42px ${I}`,P.tih);T('je glasalo',L+w+22,y-8,`500 42px ${I}`,P.tih);
 const A=sto({...x,gl:x.gl}),r=pr?17:16,kx=(D-L-2*r)/24;y+=pr?92:70;let i=0;for(const q of A)for(let z=0;z<q.k;z++,i++){const X=L+r+(i%25)*kx,Y=y+Math.floor(i/25)*(2*r+(pr?14:9));c.beginPath();c.arc(X,Y,q.c==='n'?r-2:r,0,7);if(q.c==='n'){c.strokeStyle=P.tih;c.lineWidth=4;c.stroke()}else{c.fillStyle=q.c==='0'?P.prazno:q.c==='g'?P.tekst:P[q.c];c.fill()}}
 y+=4*(2*r+(pr?14:9))+(pr?76:50);
 if(x.s===null)T('Za koga: ne pišemo, mesto je malo.',L,y,`500 34px ${I}`,P.tih);
 else for(const[k,ime]of KAND){const o=pc(x[k],x.osn);T(ime,L,y,`600 36px ${I}`,P.tekst);T(p1(o)+' %',D,y,`700 46px ${S}`,P.tekst,'right');y+=22;c.fillStyle=P.lin;c.fillRect(L,y,D-L,14);c.fillStyle=P[k];c.fillRect(L,y,Math.max(4,(D-L)*o/100),14);y+=pr?88:74}}
 const fy=pr?1610:H-92;T('Podaci: RIK, '+Z.presek+', nije konačno',L,fy-50,`500 26px ${I}`,P.tih);T('Pogledaj svoj kraj',L,fy,`600 32px ${I}`,P.tih);T('prestonica.rs/kraj',D,fy,`700 34px ${I}`,P.tekst,'right');
 // data: adresa, jer se blob: slika u nekim pregledačima ne može sačuvati dodirom
 const u=cv.toDataURL('image/png');$('slika').src=$('velika').src=u;$('slika').height=H;$('slika').alt=$('velika').alt=`Slika za deljenje: ${nas}${v===null?'':`, glasalo ${Math.round(v)} od 100 upisanih`}`;cv.toBlob(b=>{cv.b=b},'image/png')}
const dodir=navigator.maxTouchPoints>0&&matchMedia('(any-pointer:coarse)').matches,cela=$('cela'),otvoriSliku=()=>{cela.showModal?cela.showModal():cela.setAttribute('open','')};
if(PREGLED)$('cuvaj').textContent='Otvori celu sliku';else if(dodir)$('cuvaj').textContent='Podeli ili sačuvaj sliku';
$('zatvori').onclick=()=>{cela.close?cela.close():cela.removeAttribute('open')};
$('cuvaj').onclick=async()=>{const m=$('msg');m.textContent='';if(PREGLED)return otvoriSliku();
 if(dodir){try{const f=new File([cv.b],'moj-kraj.png',{type:'image/png'});if(!navigator.canShare({files:[f]}))throw 0;await navigator.share({files:[f]})}catch(g){if(g?.name!=='AbortError')otvoriSliku()}return}
 const a=document.createElement('a');a.href=$('slika').src;a.download='moj-kraj.png';a.click();m.textContent='Slika je sačuvana u preuzimanjima.'};
const sistem=matchMedia('(prefers-color-scheme:dark)'),koren=document.documentElement,tema=()=>{if(ruka)return;st.boja=(koren.dataset.theme||(sistem.matches?'dark':'light'))==='dark'?'tamna':'svetla';if(Z){dugmad();slika()}};
new MutationObserver(tema).observe(koren,{attributes:true,attributeFilter:['data-theme']});sistem.addEventListener?.('change',tema);

const izAdrese=h=>{const a=decodeURIComponent(h||'').replace(/^#/,'');if(jed(a))return[a,0];const m=/^(.+)-(\d+)$/.exec(a);return m&&jed(m[1])?[m[1],+m[2]]:['',0]};
async function kreni(h){
 try{Z=await uzmi('zbir.json')}catch(g){$('rez').innerHTML='<p class="kg-nap">Podaci se nisu učitali. Osveži stranicu.</p>';return}
 for(const j of Z.j)JED[j.id]=j;for(const g of Z.g)JED[g.id]=saberi(g.id,g.n,g.d.map(i=>JED[i]));JED['']={...saberi('','Srbija',Z.j),...Z.srb,grupa:null};
 SVA=[...Z.g.map(g=>({n:g.n,o:g.id==='beograd'?'ceo grad':'celina',op:g.id,p:-.5,k:svedi(g.n)})),...Z.j.map(j=>({n:j.n,o:j.g==='beograd'?'opština, Beograd':j.id==='inostranstvo'?'mesta van zemlje':j.id==='zatvori'?'mesta u zatvorima':'opština ili grad',op:j.id,p:0,k:svedi(j.n)}))];
 $('presek').textContent=`Podaci RIK-a, ${Z.presek}. Obrađeno ${n(Z.mo)} od ${mesta(Z.m)}. Rezultat nije konačan${Z.pon?`: na ${Z.pon.m.length} mesta ${glasa()} se ponovo ${Z.pon.dan}`:''}.`;ponovno();$('kad').textContent=`presek ${Z.presek}`;
 $('brzo').innerHTML=['beograd','novi-sad','nis','kragujevac','subotica','novi-beograd'].filter(i=>JED[i]).map(i=>`<button type="button" class="kg-chip" data-op="${i}">${e(jed(i).n)}</button>`).join('');
 st.boja=(koren.dataset.theme||(sistem.matches?'dark':'light'))==='dark'?'tamna':'svetla';let a='';try{a=location.hash}catch(g){}st.op='~';const[o,b]=izAdrese(h||a);await idi(o,b);krenulo=true;document.fonts?.ready.then(slika);
 (self.requestIdleCallback||setTimeout)(ucitajMesta);addEventListener('hashchange',()=>{const[o,b]=izAdrese(location.hash);if(o!==st.op||b!==st.bm)idi(o,b)})}
self.KG={gde:()=>`#${st.op}${st.bm?'-'+st.bm:''}`,kreni};
if(!PREGLED)kreni();
}
