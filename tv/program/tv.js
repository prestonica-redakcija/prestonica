/* Prestonica TV: crtanje programa (grafika, prelazi, zvuk).
   Isti kod pokreće izlaz kanala na serveru (program/index.html) i pregled u Artifacts.
   Upotreba:  const tv = PTV.mount(element, {base:'', zvuk:true});  tv.set(stanje);
   'stanje' je isti JSON koji piše tv/rezija.py u /stanje.json. */
(function () {
'use strict';
const TZ = 'Europe/Belgrade';
const RUB = {politika:'Politika',ekonomija:'Ekonomija',drustvo:'Društvo',svet:'Svet',mediji:'Mediji',hronika:'Hronika',kultura:'Kultura',sport:'Sport',beograd:'Beograd'};
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const two = n => String(n).padStart(2, '0');
const hm = iso => { try { return new Date(iso).toLocaleTimeString('sr-RS', {timeZone:TZ, hour:'2-digit', minute:'2-digit'}); } catch (e) { return ''; } };

/* Znak: teget krug, beli prsten, serifno P, crvena tačka, linija sa crvenim krajem.
   Delovi imaju klase da bi ident mogao da ih crta jedan po jedan. */
const P_PATH = 'M32 29.6H48.4C55.6 29.6 60.2 33.3 60.2 39.1C60.2 45 55.5 48.7 48.2 48.7H42.7V61.5H47.2V63.5H32V61.5H37.4V31.6H32Z' +
               'M42.7 31.6V46.7H47.7C52.4 46.7 54.8 43.9 54.8 39.1C54.8 34.4 52.4 31.6 47.7 31.6Z';
function logo(cls) {
  return `<svg class="mark ${cls || ''}" viewBox="0 0 100 100" aria-hidden="true">
<circle cx="50" cy="50" r="50" fill="#0d1730"/>
<circle class="ring" cx="50" cy="50" r="45.3" fill="none" stroke="#fff" stroke-width="1.3" pathLength="283" transform="rotate(-90 50 50)"/>
<path fill="#fff" fill-rule="evenodd" d="${P_PATH}"/>
<circle class="dot" cx="64.2" cy="58.6" r="3.6" fill="#d62638"/>
<rect class="ul1" x="33" y="69.8" width="24.2" height="2.3" fill="#fff"/><rect class="ul2" x="57.2" y="69.8" width="9.8" height="2.3" fill="#d62638"/></svg>`;
}
const wordmark = () => `<div class="wm"><b>PRESTONICA<i>.</i></b><span>TV<i class="uline"></i></span></div>`;

const IKONE = {
  lista:'<path d="M9 6h11M9 12h11M9 18h11"/><circle cx="4.5" cy="6" r="1"/><circle cx="4.5" cy="12" r="1"/><circle cx="4.5" cy="18" r="1"/>',
  cek:'<circle cx="12" cy="12" r="9"/><path d="m8 12.5 2.7 2.7L16.5 9"/>',
  munja:'<path d="M13 2 4 14h7l-1 8 9-12h-7z"/>',
  strelica:'<circle cx="12" cy="12" r="9"/><path d="M8 12h8m-3-3 3 3-3 3"/>',
  sat:'<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3.5 2"/>',
  kalendar:'<rect x="3.5" y="5" width="17" height="15" rx="2.5"/><path d="M3.5 10h17M8 3v4m8-4v4"/>',
  play:'<circle cx="12" cy="12" r="9"/><path d="m10 8.5 5.5 3.5-5.5 3.5z"/>',
  vedro:'<circle cx="12" cy="12" r="4"/><path d="M12 2.5v2.5M12 19v2.5M2.5 12H5M19 12h2.5M5.3 5.3l1.8 1.8M16.9 16.9l1.8 1.8M5.3 18.7l1.8-1.8M16.9 7.1l1.8-1.8"/>',
  oblacno:'<path d="M7 18h10a4 4 0 0 0 .4-8A6 6 0 0 0 6 10.5 3.8 3.8 0 0 0 7 18z"/>',
  kisa:'<path d="M7 15h10a4 4 0 0 0 .4-8A6 6 0 0 0 6 7.5 3.8 3.8 0 0 0 7 15z"/><path d="M8 18l-1 3M12 18l-1 3M16 18l-1 3"/>',
  sneg:'<path d="M7 15h10a4 4 0 0 0 .4-8A6 6 0 0 0 6 7.5 3.8 3.8 0 0 0 7 15z"/><path d="M8 19h.01M12 21h.01M16 19h.01"/>',
  magla:'<path d="M4 9h16M3 13h18M5 17h14"/>'
};
const ico = k => `<svg class="ico" viewBox="0 0 24 24" aria-hidden="true">${IKONE[k]}</svg>`;

function mount(root, opt) {
  opt = opt || {};
  const base = opt.base || '';
  const img = u => !u ? '' : (/^(https?:|data:|slike\/|blob:)/.test(u) ? (u.startsWith('slike/') ? base + u : u) : 'https://prestonica.rs/' + u.replace(/^\//, ''));
  /* Glava se nikad ne seče (17.12.): režija za svaku sliku dnevnika meri lica (fx, fy) i odnos stranica (ar), tv/fokus.py.
     poz() pomera sliku tako da lica ostanu u kadru za dati odnos okvira; bez merenja: gornja trećina (glave su gore). */
  const fok = u => {
    if (!u) return null; const k = u.split('?')[0];
    for (const a of (S.vesti || [])) if (a.fx != null && (a.i || '').split('?')[0] === k) return a;
    for (const p of ((S.dnevnik || {}).price || [])) for (const x of (p.vizuali || [])) if (x.fx != null && (x.src || '').split('?')[0] === k) return x;
    return null;
  };
  const poz = (u, B = 16 / 9) => {
    const f = fok(u); let px = 50, py = 30;
    if (f && f.ar) {
      const c = v => Math.max(0, Math.min(1, v)) * 100;
      if (f.ar < B) { const v = f.ar / B; py = v >= 1 ? 50 : c((f.fy - 0.42 * v) / (1 - v)); px = 50; }
      else { const v = B / f.ar; px = v >= 1 ? 50 : c((f.fx - 0.5 * v) / (1 - v)); py = 50; }
    }
    return `background-position:${px.toFixed(1)}% ${py.toFixed(1)}%`;
  };
  const bg = (u, B) => u ? `background-image:url('${esc(img(u))}');${poz(u, B)}` : 'background-image:linear-gradient(135deg,#16224a,#0d1730)';
  const MUZ = (opt.muzika || ['muzika/A-puls.mp3', 'muzika/B-nocni-grad.mp3', 'muzika/C-istraga.mp3']).map(x => base + x);

  root.classList.add('ptv');
  root.innerHTML = `
<video class="src" playsinline></video>
<div class="L scene"></div>
<div class="cap"><div class="capt"></div></div>
<div class="bug">${logo()}${wordmark()}</div>
<div class="stat"><div class="pill nv"><i></i><span>24/7</span></div><div class="wx"></div><div class="clk">--:--:--</div></div>
<div class="tick"><div class="lab">${logo()}VESTI</div><div class="run"><div class="row"></div></div><div class="url">prestonica.rs</div></div>
<div class="ident"><div class="pane"></div><div class="lk">${logo('big')}${wordmark()}</div>
 <div class="slam"><div class="flash"></div><div class="band"><b><i></i>UŽIVO</b><span></span></div></div></div>`;
  const q = s => root.querySelector(s);
  const el = {vid:q('video.src'), scene:q('.scene'), pill:q('.pill'), clk:q('.clk'), row:q('.tick .row'), ident:q('.ident'), slamT:q('.band span'), cap:q('.cap'), capt:q('.capt')};

  let S = {stanje:'petlja', vesti:[]}, dnOd = null, cur = '', sig = '', nT = null, pT = null, hls = null, vidSrc = '', iV = 0, iP = 0, prvi = true;
  const timers = [];
  const later = (fn, ms) => { const t = setTimeout(fn, ms); timers.push(t); return t; };

  /* ---------- zvuk ----------
     Svaki izvor ima ciljnu jačinu; jedan tajmer ih polako vodi ka cilju (bez naglih skokova).
     Na serveru Chromium sme sam da pušta zvuk; u pregledu zvuk čeka klik korisnika. */
  const Z = {on: opt.zvuk !== false, master: opt.jacina ?? 1, list: []};
  function kanal(loop) { const a = new Audio(); a.loop = !!loop; a.preload = 'auto'; a.volume = 0; const k = {a, cilj:0, brzina:0.6}; Z.list.push(k); return k; }
  const bed = kanal(true), stingA = kanal(false), stingB = kanal(false), glasK = kanal(false);
  glasK.brzina = 4;
  const vidK = {a: el.vid, cilj: 1, brzina: 0.5}; Z.list.push(vidK);
  let clipK = null;
  setInterval(() => {
    for (const k of Z.list) {
      const d = (k === bed || k === vidK) ? duck : 1;
      const t = Math.max(0, Math.min(1, k.cilj * d * (Z.on ? Z.master : 0)));
      const v = k.a.volume, step = k.brzina * 0.05;
      k.a.volume = Math.abs(t - v) <= step ? t : v + Math.sign(t - v) * step;
      if (k.a === bed.a && t === 0 && k.a.volume === 0 && !k.a.paused) k.a.pause();
    }
  }, 50);
  const play = a => { const p = a.play(); if (p) p.catch(() => {}); };
  function sting(ime, jacina) {
    if (!Z.on) return;
    const k = stingA.a.paused || stingA.a.ended ? stingA : stingB;
    k.a.src = base + 'zvuk/' + ime + '.mp3'; k.cilj = jacina ?? 0.9; k.a.volume = k.cilj * Z.master; k.a.currentTime = 0; play(k.a);
  }
  /* naš voditelj: dok govori, podloga i sala se stišaju */
  let duck = 1, glasKraj = null;
  function glas(url, kad) {
    if (!url || !Z.on) { if (kad) kad(); return; }
    const a = glasK.a; a.onended = a.onerror = null;
    a.src = url.startsWith('/') || /^(https?:|data:|blob:)/.test(url) ? url : base + url; vTitlovi(url);
    glasK.cilj = 1; a.volume = Z.master; duck = 0.25; primeni();
    a.onended = a.onerror = () => { duck = 1; primeni(); if (kad) kad(); };
    play(a);
  }
  function primeni() {}
  function podloga(src, jacina, brzina) {
    bed.brzina = brzina || 0.5;
    if (!src) { bed.cilj = 0; return; }
    const abs = new URL(src, location.href).href;
    if (bed.a.src !== abs) { bed.a.src = src; bed.a.volume = 0; }
    bed.cilj = jacina; if (Z.on && bed.a.paused) play(bed.a);
  }
  const muzSat = () => MUZ[Math.floor(Date.now() / 3.6e6) % MUZ.length];
  function zvukZa(k) {
    const isecci = ((S.rezime || {}).isecci || []).length > 0;
    if (k === 'uzivo') podloga(null, 0, 0.35);
    else if (k === 'najava') podloga(base + 'zvuk/napeto.mp3', 0.55, 0.3);
    else if ((k === 'rezime' || k === 'posle') && isecci) podloga(muzSat(), 0.06);
    else if (k === 'dnevnik') podloga(MUZ[1], 0.18, 0.3);
    else podloga(muzSat(), k === 'posle' ? 0.26 : 0.3);
  }

  /* ---------- sat i odbrojavanja ---------- */
  function sat() {
    const d = new Date();
    el.clk.textContent = d.toLocaleTimeString('sr-RS', {timeZone:TZ, hour12:false});
    const u = S.ugao || {}, wx = root.querySelector('.wx'), h = (u.temp != null ? `<span>${ico(u.nebo || 'oblacno')}Beograd <b>${u.temp}°</b></span>` : '') + (u.eur ? `<span>€ <b>${esc(u.eur)}</b></span>` : '');
    if (wx && wx.dataset.h !== h) { wx.dataset.h = h; wx.innerHTML = h; wx.classList.toggle('on', !!h); }
    root.querySelectorAll('[data-do]').forEach(x => { const s = Math.max(0, Math.floor((new Date(x.dataset.do) - d) / 1000));
      x.textContent = s >= 3600 ? Math.floor(s / 3600) + ':' + two(Math.floor(s / 60) % 60) + ':' + two(s % 60) : two(Math.floor(s / 60)) + ':' + two(s % 60); });
    root.querySelectorAll('[data-od]').forEach(x => { const s = Math.max(0, Math.floor((d - new Date(x.dataset.od)) / 1000));
      x.textContent = Math.floor(s / 3600) + ':' + two(Math.floor(s / 60) % 60) + ':' + two(s % 60); });
  }
  setInterval(sat, 1000);

  function traka(v) {
    const h = (v || []).slice(0, 14).map(a => `<span><b>${esc(RUB[a.s] || 'Vesti')}</b>${esc(a.t)}</span>`).join('');
    if (!h || el.row.dataset.h === h) return;
    el.row.dataset.h = h; el.row.innerHTML = h + h;
    requestAnimationFrame(() => { const w = el.row.scrollWidth / 2; el.row.style.setProperty('--crawl', Math.max(40, w / 110) + 's'); });
  }

  /* ---------- video izvora (HLS sa servera) ---------- */
  function video(src) {
    const v = el.vid;
    if (!src) { if (hls) { hls.destroy(); hls = null; } v.removeAttribute('src'); v.load(); v.classList.remove('on'); vidSrc = ''; return; }
    if (src === vidSrc) { v.classList.add('on'); return; }
    vidSrc = src; if (hls) { hls.destroy(); hls = null; }
    // Novi <video> za svaki izvor: Chromium na serveru je posle nekog vremena puštao zvuk oktavu niže
    // („anonimni glas“, izmereno 16.12.; restart Chromium-a ga popravi). Svež element = svež dekoder.
    { const nv = document.createElement('video'); nv.className = 'src'; nv.playsInline = true; nv.volume = v.volume;
      v.pause(); v.removeAttribute('src'); v.load(); v.replaceWith(nv); el.vid = vidK.a = nv; }
    const v2 = el.vid;
    if (window.Hls && Hls.isSupported() && /\.m3u8/.test(src)) {
      const kas = S.kasnjenje || 0;
      hls = new Hls(kas ? {liveSyncDuration: kas, liveMaxLatencyDuration: kas + 12, maxBufferLength: kas + 10} : {liveSyncDurationCount: 3, maxBufferLength: 20});
      hls.loadSource(src); hls.attachMedia(v2);
      hls.on(Hls.Events.ERROR, (e, d) => { if (d.fatal) later(() => { vidSrc = ''; video(S.video); }, 5000); });
    } else v2.src = src;
    v2.muted = false; play(v2); v2.classList.add('on');
  }

  /* ---------- reč po reč (karaoke) ----------
     Titl sa "w" (vreme svake reči) se crta kao <span> po reči; reč koja se upravo izgovara je žuta
     i ostaje žuta dok ne krene sledeća. Bez "w" titl je običan tekst. */
  function reciHTML(c) {
    const tok = String(c.t || '').split(/\s+/).filter(Boolean);
    if (!Array.isArray(c.w) || c.w.length !== tok.length) return esc(c.t);
    return tok.map(w => `<span class="k">${esc(w)}</span>`).join(' ');
  }
  function zutaRec(box, c, t) {
    if (!Array.isArray(c.w) || !c.w.length) return;
    let i = -1;
    for (let k = 0; k < c.w.length; k++) { if (c.w[k][0] <= t + 0.05) i = k; else break; }
    if (box._zuta === i && box._cue === c) return;
    box._zuta = i; box._cue = c;
    box.querySelectorAll('.k').forEach((s, k) => s.classList.toggle('on', k === i));
  }

  /* ---------- titlovi uživo ----------
     Rezija piše titlove sa vremenom od početka snimka; plejer kasni za salom, pa titl stigne na vreme. */
  let cues = [], capURL = '', capT = null;
  async function titloviUcitaj() {
    clearTimeout(capT);
    if (!capURL) return;
    try { const r = await fetch(capURL + '?' + Date.now(), {cache: 'no-store'}); cues = (await r.json()).cues || []; } catch (e) {}
    capT = later(titloviUcitaj, 2500);
  }
  function titlovi(url) { if (opt.demoTitlovi) { demoT0 = Date.now(); return; } if (url === capURL) return; capURL = url || ''; cues = []; el.capt.textContent = ''; el.cap.classList.remove('on'); if (capURL) titloviUcitaj(); }
  setInterval(() => {
    if (cur !== 'uzivo' || !cues.length) { el.cap.classList.remove('on'); return; }
    const t = opt.demoTitlovi ? ((Date.now() - demoT0) / 1000) % (cues[cues.length - 1].do + 2) : el.vid.currentTime; let c = null;
    let nx = null;
    for (let i = cues.length - 1; i >= 0; i--) { if (cues[i].od <= t + 0.15) { c = cues[i]; nx = cues[i + 1] || null; break; } }
    // kratka pauza u govoru (do 4 s): titl ostaje dok ne krene sledeći, da ne treperi i ne izgleda kao da ga nema
    const drzi = c && (t < c.do + 0.6 || (t < c.do + 4 && (!nx || nx.od - c.do < 4.5)));
    if (drzi) {
      const h = (c.jezik ? `<em>${esc(c.jezik.slice(0, 2).toUpperCase())} → SR</em>` : '') + reciHTML(c);
      if (el.capt.dataset.h !== h) { el.capt.dataset.h = h; el.capt.innerHTML = h; }
      zutaRec(el.capt, c, t);
      el.cap.classList.add('on');
    } else el.cap.classList.remove('on');
    root.classList.toggle('capon', el.cap.classList.contains('on'));
  }, 60);
  let demoT0 = Date.now();
  if (opt.demoTitlovi) cues = opt.demoTitlovi;

  /* ---------- ekrani ---------- */
  const pauzaRed = () => S.nastavak ? `Pauza u radu · nastavak za&nbsp;<span data-do="${esc(S.nastavak)}">--:--</span>` : 'Pauza u radu Skupštine';
  const sledi = () => S.sledeci ? `<div class="sch">${ico('kalendar')}<div><small>Sledeći prenos</small><span class="clamp2">${esc(S.sledeci.naslov)}, ${esc(S.sledeci.kada_tekst || hm(S.sledeci.kada))}</span></div></div>` : '';
  const DRAW = {
    najava() { const d = S.dogadjaj || {}; return `
<div class="bgimg" style="${bg(d.slika || 'slike/skupstina.jpg')};filter:brightness(.32) saturate(.6)"></div><div class="stage" style="opacity:.82"></div>
<div class="na enter"><div class="kick">${esc(d.najava || 'Uskoro uživo')}</div><div class="big clamp3">${esc(d.naslov || 'Prenos uživo')}</div>
 ${d.pocetak ? `<div class="cdrow"><div class="cd" data-do="${esc(d.pocetak)}">--:--</div><p>do početka prenosa<br>u ${esc(hm(d.pocetak))}</p></div>` : ''}</div>
${(d.dnevni_red || []).length ? `<div class="agenda glass enter"><h4>${ico('lista')}Danas pratimo</h4><ol>${d.dnevni_red.slice(0, 5).map(x => `<li><span class="clamp2">${esc(x)}</span></li>`).join('')}</ol>
 <div class="foot">Ceo prenos, tekst i rezime posle sednice na prestonica.rs</div></div>` : ''}`; },
    uzivo() { const d = S.dogadjaj || {}, g = S.govornik; const ime = g && g.ime ? g.ime : (d.naslov || 'Uživo');
      return `${S.video ? '' : `<div class="bgimg" style="${bg(d.slika || 'slike/skupstina.jpg')}"></div>`}<div class="shade"></div>
${d.snimak ? `<div class="since rec"><i></i><span>Snimak sednice${g && g.ime ? ` · <b>${esc(g.ime)}</b>` : ''} · ${esc(d.datum || '')}</span></div>` : ''}
${!d.snimak && d.pocetak_prenosa ? `<div class="since"><i></i><span>${esc(d.kratko || 'Uživo')}${g && g.ime ? ` · <b>${esc(g.ime)}</b>` : ''} · u toku <span data-od="${esc(d.pocetak_prenosa)}">0:00:00</span></span></div>` : ''}
<div class="l3"><div class="nm ${ime.length > 26 || !(g && g.ime) ? 'long' : ''}">${logo()}<b>${esc(ime)}</b></div>${g && g.ime && g.uloga ? `<div class="ro">${esc(g.uloga)}</div>` : ''}${d.tema ? `<div class="tp">${esc(d.tema)}</div>` : ''}</div>
<div class="srcn">Snimak: ${esc(d.izvor || 'zvanični prenos Narodne skupštine')}</div>`; },
    vesti(i) { const N = (S.vesti || []).slice(0, 8); if (!N.length) return DRAW.petlja(0); const k = i % N.length, a = N[k]; return `
<div class="nw"><div class="bgimg" style="${bg(a.i, 1.12)}"></div><div class="fade"></div>
<div class="brk">${pauzaRed()}</div>
<div class="prog">${N.map((_, j) => `<span class="${j < k ? 'd' : j === k ? 'c' : ''}" style="--dur:9s"></span>`).join('')}</div>
<div class="txt enter"><div class="chips"><span class="rub w">Srbija danas</span><span class="rub">${esc(RUB[a.s] || 'Vesti')}</span></div>
 <div class="hl clamp3">${esc(a.t)}</div>${a.l ? `<div class="ld clamp3">${esc(a.l)}</div>` : ''}</div>
<div class="next"><b>${ico('strelica')}Sledi</b><div class="clamp2">${esc(N[(k + 1) % N.length].t)}</div></div></div>`; },
    rezime() { const r = S.rezime || {}; const c = (r.isecci || [])[0]; return `
<div class="stage"></div>
<div class="brk">${pauzaRed()}</div>
<div class="rzt enter" style="right:var(--m)"><div class="big clamp1">${esc(r.naslov || 'Do sada u Skupštini')}</div></div>
<div class="tl enter" style="width:${c || r.slika ? 960 : 1728}px">${(r.dogadjaji || []).slice(0, 4).map(e => `<div class="ev"><div class="t">${esc(e.t)}</div><div class="dot"></div><div class="x"><span class="clamp2">${esc(e.naslov)}</span>${e.opis ? `<small class="clamp1">${esc(e.opis)}</small>` : ''}</div></div>`).join('')}</div>
${c ? `<div class="clipbox"><video class="clip" playsinline></video><p><b>${ico('play')}<em class="cit"></em></b><span class="cc"></span></p></div>`
    : r.slika ? `<div class="clipbox"><div class="ph" style="${bg(r.slika)}"></div><p><b>${ico('play')}Snimak</b><span>${esc(r.slika_opis || 'Iz sale Narodne skupštine')}</span></p></div>` : ''}`; },
    posle() { const r = S.rezime || {}; const ims = (r.isecci || []).length || (r.klipovi || []).length; const n = ims ? 2 : 3; return `
<div class="stage"></div>
<div class="ttl enter"><div class="kick">${esc(r.kraj_tekst || 'Prenos je završen')}</div><div class="big clamp1">${esc(r.naslov_posle || 'Šta se danas desilo u Skupštini')}</div></div>
<div class="cards enter">
 <div class="cd3 glass"><h4>${ico('cek')}Odlučeno</h4><ul>${(r.odluke && r.odluke.length ? r.odluke : ['Bez glasanja na ovoj sednici']).slice(0, n).map(x => `<li><span class="clamp2">${esc(x)}</span></li>`).join('')}</ul></div>
 <div class="cd3 glass"><h4>${ico('munja')}Ključni trenuci</h4><ul>${(r.dogadjaji || []).slice(0, n).map(e => `<li><span class="clamp2">${esc(e.t)} · ${esc(e.naslov)}</span></li>`).join('')}</ul></div>
 <div class="cd3 glass"><h4>${ico('strelica')}Šta sledi</h4><ul>${(r.sledi && r.sledi.length ? r.sledi : ['Ceo snimak i tekst na prestonica.rs']).slice(0, n).map(x => `<li><span class="clamp2">${esc(x)}</span></li>`).join('')}</ul></div>
</div>
${ims ? `<div class="clips enter">${(r.isecci || r.klipovi).slice(0, 3).map(c => `<div class="clip"><div style="${bg(c.slika || c.poster || '')}"><span>${ico('play')}${esc(c.t)}</span></div><p class="clamp1">${esc(c.naslov)}</p></div>`).join('')}
 <div class="clip more"><p>Ceo snimak i svi isečci na <b>prestonica.rs</b></p></div></div>` : ''}`; },
    dnevnik(k) { const D = S.dnevnik || {}, P = D.price || []; if (!P.length) return DRAW.petlja(0);
      const kap = `<div class="dn-cap"><b>Dnevnik</b><span>PRESTONICA</span></div>`;
      if (k < 0) return `
<div class="stage"></div><div class="dn-beam"></div>
<div class="dn-uvod enter">${logo('dn-mk')}<div class="dn-big"><b>Dnevnik</b><span>PRESTONICA<i class="uline"></i></span></div><div class="dn-dt">${esc(D.datum_tekst || '')}</div></div>
<div class="dn-teas enter">${P.slice(0, 3).map((p, j) => `<div class="dn-tc"><div class="ph" style="${bg(p.slika)}"></div><p><em>${two(j + 1)}</em><span class="clamp2">${esc(p.naslov)}</span></p></div>`).join('')}</div>`;
      if (k >= P.length) return `
<div class="stage"></div><div class="dn-beam"></div>
<div class="dn-kraj enter">${logo('dn-mk')}<div class="dn-big"><b>Hvala što ste uz Prestonicu</b></div>
 <p>Ceo tekst svih vesti iz ovog Dnevnika na <b>prestonica.rs</b></p><div class="dn-nx">${ico('kalendar')}Sledeći Dnevnik Prestonice ${esc(/^sutra /.test(D.vreme || '') ? 'sutra u ' + D.vreme.slice(6) : 'u ' + (D.vreme || '19:30'))}</div></div>`;
      const p = P[k];
      return `
<div class="stage"></div><div class="dn-beam"></div>
<div class="dn-wall"><div class="scr"><div class="lay"></div><div class="tag"></div><div class="vcap"><span></span></div></div></div>
<div class="dn-rail">${kap}<div class="dn-d"><span>${esc(D.datum_tekst || '')}</span><div class="eq"><i></i><i></i><i></i><i></i><i></i></div></div>
 <ol class="dn-ro" style="grid-template-rows:repeat(${P.length},minmax(0,1fr))">${P.map((x, j) => `<li class="${j < k ? 'd' : j === k ? 'c' : ''}"><em>${two(j + 1)}</em><span class="clamp2">${esc(x.naslov)}</span></li>`).join('')}</ol></div>
<div class="dn-l3"><div class="dn-rub">${esc(RUB[p.rub] || 'Vesti')}</div><div class="dn-hl clamp2">${esc(p.naslov)}</div><div class="dn-src"><small>Izvor</small><b class="clamp2">${esc(p.izvor || 'Prestonica')}</b></div></div>`; },
    petlja(o) { const V = (S.vesti || []); if (!V.length) return '<div class="stage"></div>';
      const L = V.slice(0, 10), h = L[o % L.length], s = []; for (let j = 1; j <= 4 && j < L.length; j++) s.push(L[(o + j) % L.length]);
      return `
<div class="stage"></div>
<div class="wall"><div class="hero"><div class="bgimg" style="${bg(h.i)}"></div><div class="g"></div>
 <div class="c enter"><div class="chips"><span class="rub">${esc(RUB[h.s] || 'Vesti')}</span>${h.k === 'uzivo' ? '<span class="rub w">Uživo</span>' : ''}</div><div class="hl clamp3">${esc(h.t)}</div></div></div>
 <div class="side" style="grid-template-rows:repeat(${s.length},minmax(0,1fr))${S.sledeci ? ' auto' : ''}">${s.map(a => `<div class="it"><div class="th" style="${bg(a.i)}"></div><p><b>${esc(RUB[a.s] || 'Vesti')}</b><span class="clamp2">${esc(a.t)}</span></p></div>`).join('')}
 ${sledi()}</div></div>`; }
  };
  const PILL = {najava:['nv','USKORO'], uzivo:['','UŽIVO'], vesti:['am','PAUZA'], rezime:['am','PAUZA'], posle:['nv','POSLE PRENOSA'], petlja:['nv','24/7'], dnevnik:['nv','DNEVNIK']};

  /* ---------- Dnevnik: veliki ekran iza voditelja ----------
     Smenjuju se vizuali priče (zvanični snimci, fotografija iz vesti, arhiva): snimak dok traje (najviše 14 s), slika 7 s. */
  const putanja = u => u.startsWith('/') || /^(https?:|data:|blob:)/.test(u) ? u : base + u;
  function vizuali(p) {
    if (p.vizuali && p.vizuali.length) return p.vizuali;
    const L = [];
    if (p.video) L.push({t: 'video', src: p.video, potpis: 'Snimak: ' + (p.video_izvor || 'zvanični snimak')});
    if (p.slika) L.push({t: 'slika', src: p.slika, potpis: p.foto || 'Ilustracija'});
    return L;
  }
  let zidT = null, zidRec = null;
  /* Jedan kadar zida: slika sa sporim pomeranjem (Ken Burns, smer se smenjuje), uspravna slika preko zamućene iste slike,
     snimak bez zvuka. Osoba dobija natpis sa imenom i funkcijom. */
  function kadar(x, j, traje) {
    const n = document.createElement('div');
    n.className = 'it kb' + (j % 4) + (x.ime ? ' osoba' : '');
    n.style.setProperty('--kb', (traje / 1000 + 1.4) + 's');
    if (x.t === 'citat') {
      n.classList.add('kart');
      n.innerHTML = `<div class="cit"><i>“</i><q>${esc(x.tekst)}</q><div class="ko">${x.lik ? `<span class="lk" style="background-image:url('${img(x.lik).replace(/'/g, '%27')}')"></span>` : ''}<p><b>${esc(x.ko)}</b>${x.uloga ? `<small>${esc(x.uloga)}</small>` : ''}</p></div></div>`;
      return n;
    }
    if (x.t === 'broj') {
      n.classList.add('kart');
      n.innerHTML = `<div class="br"><b>${esc(x.vrednost)}</b><span></span><p>${esc(x.opis)}</p></div>`;
      return n;
    }
    if (x.t === 'mapa') {
      // naša mapa: samo kopno i more (Natural Earth, javno dobro), bez granica i bez tuđih natpisa; crvena tačka sa imenom mesta
      n.classList.add('kart');
      n.innerHTML = `<div class="mp fg"><canvas width="1400" height="800"></canvas><div class="pin"><i></i><b>${esc(x.naziv)}</b></div></div>`;
      crtajMapu(n.querySelector('canvas'), x.lat, x.lon);
      return n;
    }
    if (x.t === 'video') {
      const v = document.createElement('video'); v.muted = true; v.playsInline = true; v.src = putanja(x.src); n.appendChild(v); play(v);
    } else {
      const u = `url('${img(x.src).replace(/'/g, '%27')}')`;
      if (x.fit === 'contain') n.innerHTML = `<div class="bl" style="background-image:${u}"></div><div class="fg" style="background-image:${u}"></div>`;
      else n.innerHTML = `<div class="fg cov" style="background-image:${u};${poz(x.src)}"></div>`;
    }
    if (x.ime) n.insertAdjacentHTML('beforeend', `<div class="os"><b>${esc(x.ime)}</b>${x.uloga ? `<span>${esc(x.uloga)}</span>` : ''}</div>`);
    return n;
  }
  let kopno = null;
  async function crtajMapu(cv, lat, lon) {
    try { kopno = kopno || fetch(base + 'kopno.json').then(r => r.json()); const P = await kopno;
      const g = cv.getContext('2d'), W = cv.width, H = cv.height, k = 256 * 2 ** 6 / (2 * Math.PI);
      const my = f => Math.log(Math.tan(Math.PI / 4 + f * Math.PI / 360));
      const cx = lon * Math.PI / 180, cy = my(lat);
      const X = x => W / 2 + (x * Math.PI / 180 - cx) * k, Y = y => H / 2 - (my(Math.max(-85, Math.min(85, y))) - cy) * k;
      const sea = g.createRadialGradient(W / 2, H / 2, 40, W / 2, H / 2, W * .7); sea.addColorStop(0, '#0d1838'); sea.addColorStop(1, '#040814');
      g.fillStyle = sea; g.fillRect(0, 0, W, H);
      g.strokeStyle = 'rgba(255,255,255,.05)'; g.lineWidth = 1;
      for (let d = -180; d <= 180; d += 2) { g.beginPath(); g.moveTo(X(d), 0); g.lineTo(X(d), H); g.stroke(); }
      for (let d = -80; d <= 80; d += 2) { g.beginPath(); g.moveTo(0, Y(d)); g.lineTo(W, Y(d)); g.stroke(); }
      g.fillStyle = '#34498f'; g.strokeStyle = 'rgba(170,195,255,.7)'; g.lineWidth = 1.5;
      for (const c of P) {
        let minx = 1e9, maxx = -1e9, miny = 1e9, maxy = -1e9;
        for (let i = 0; i < c.length; i += 2) { const px = X(c[i]), py = Y(c[i + 1]); if (px < minx) minx = px; if (px > maxx) maxx = px; if (py < miny) miny = py; if (py > maxy) maxy = py; }
        if (maxx < 0 || minx > W || maxy < 0 || miny > H) continue;
        g.beginPath(); for (let i = 0; i < c.length; i += 2) g[i ? 'lineTo' : 'moveTo'](X(c[i]), Y(c[i + 1])); g.closePath(); g.fill(); g.stroke();
      }
      const gl = g.createRadialGradient(W / 2, H / 2, 0, W / 2, H / 2, 260); gl.addColorStop(0, 'rgba(224,40,62,.28)'); gl.addColorStop(1, 'rgba(224,40,62,0)');
      g.fillStyle = gl; g.fillRect(0, 0, W, H);
    } catch (e) {}
  }
  function zid(L) {
    clearTimeout(zidT); zidRec = null;
    const lay = root.querySelector('.dn-wall .lay'), tag = root.querySelector('.dn-wall .tag');
    if (!lay || !L.length) return;
    let j = 0, poslednji = 0;
    const prikazi = (x) => {
      if (!lay.isConnected) return;
      clearTimeout(zidT);
      // kraće kad ima mnogo kadrova, da se priča ne zadrži na jednom; snimak najviše 10 s
      const traje = x.t === 'video' ? 10000 : (L.length >= 7 ? 5200 : L.length >= 4 ? 6200 : 7500);
      const n = kadar(x, j, traje);
      lay.appendChild(n); requestAnimationFrame(() => requestAnimationFrame(() => n.classList.add('on')));
      const stari = [...lay.children].slice(0, -1); later(() => stari.forEach(o => o.remove()), 1400);
      tag.textContent = x.potpis || ''; tag.classList.toggle('on', !!x.potpis);
      poslednji = Date.now();
      if (L.length > 1) zidT = later(sledeci, traje);
    };
    const sledeci = () => { const x = L[j % L.length]; j++; prikazi(x); };
    // kad voditelj izgovori prezime osobe, odmah njena fotografija (jednom po priči)
    const osobe = L.map((x, k) => [x, k]).filter(([x]) => x.rec);
    const bilo = new Set();
    zidRec = tekst => {
      const t = ' ' + tekst.toLowerCase();
      for (const [x, k] of osobe) {
        if (bilo.has(k) || !t.includes(' ' + x.rec)) continue;
        bilo.add(k);
        if (Date.now() - poslednji < 1500) return;
        j = k + 1; prikazi(x); return;
      }
    };
    sledeci();
  }

  /* ---------- titlovi onoga što voditelj čita ----------
     Uz svaki glas server pravi /glas/<id>.json sa vremenom svake rečenice; prikaz ide uz currentTime glasa. */
  let vCues = [], vUrl = '';
  async function vTitlovi(url) {
    vCues = []; vUrl = url || '';
    if (!url || opt.titloviGlasa === false) return;
    try { const r = await fetch(putanja(url).replace(/\.mp3(\?.*)?$/, '.json')); if (r.ok && vUrl === url) vCues = (await r.json()).cues || []; } catch (e) {}
  }
  setInterval(() => {
    const box = root.querySelector('.vcap'); if (!box) return;
    const a = glasK.a, t = a.currentTime; let c = null;
    if (!a.paused && vCues.length) for (let i = vCues.length - 1; i >= 0; i--) { if (vCues[i].od <= t + 0.05) { c = vCues[i]; break; } }
    const on = !!(c && t < c.do);
    const sp = box.firstElementChild;
    if (on && sp.dataset.t !== c.t) { sp.dataset.t = c.t; sp.innerHTML = reciHTML(c); }
    if (on) zutaRec(sp, c, t);
    if (on && zidRec) { const tk = (c.t || '').split(/\s+/), w = c.w || []; let n = tk.length; if (w.length === tk.length) { n = 0; while (n < w.length && w[n][0] <= t + 0.05) n++; } zidRec(tk.slice(0, n).join(' ')); }
    box.classList.toggle('on', on);
  }, 60);

  /* pauza: ako Dnevnik ima kadrove za istu vest (osobe, mesta, zvanični snimci), smenjuju se iza naslova */
  let vkT = null;
  function vestKadrovi(a) {
    clearTimeout(vkT);
    const nw = root.querySelector('.nw'); if (!nw || !a.u) return;
    const p = ((S.dnevnik || {}).price || []).find(x => x.u && x.u === a.u);
    const L = ((p && p.vizuali) || []).filter(x => x.t === 'slika' && x.fit !== 'contain' && x.src !== a.i);
    if (!L.length) return;
    let j = 0;
    const dalje = () => {
      if (!nw.isConnected) return;
      const x = L[j % L.length], n = document.createElement('div');
      n.className = 'bgimg x kb' + ((j + 1) % 4); j++;
      n.style.backgroundImage = `url('${img(x.src).replace(/'/g, '%27')}')`;
      n.style.cssText += ';' + poz(x.src, 1.12);
      nw.insertBefore(n, nw.querySelector('.fade'));
      requestAnimationFrame(() => requestAnimationFrame(() => n.classList.add('on')));
      const st = [...nw.querySelectorAll('.bgimg.x')].slice(0, -1); later(() => st.forEach(o => o.remove()), 1400);
      vkT = later(dalje, 4500);
    };
    vkT = later(dalje, 4500);
  }

  function klipovi() {
    const v = root.querySelector('video.clip'); if (!v) return;
    const L = (S.rezime || {}).isecci || []; let i = 0;
    if (clipK) Z.list.splice(Z.list.indexOf(clipK), 1);
    clipK = {a: v, cilj: 1, brzina: 1}; Z.list.push(clipK);
    const pusti = () => { const c = L[i % L.length]; root.querySelector('.ct').textContent = c.t; root.querySelector('.cc').textContent = c.naslov;
      v.src = c.src.startsWith('/') || /^https?:/.test(c.src) ? c.src : base + c.src; play(v); i++; };
    v.onended = pusti; v.onerror = () => later(pusti, 2000); pusti();
  }

  function paint(k) {
    clearTimeout(nT); clearTimeout(pT);
    if (k === 'vesti') {
      const N = (S.vesti || []).slice(0, 8);
      const nx = () => {
        el.scene.innerHTML = DRAW.vesti(iV); sat();
        if (N.length) vestKadrovi(N[iV % N.length]);
        const a = N.length ? N[iV % N.length] : null, dalje = () => { iV++; if (cur === 'vesti') { sting('prelaz', 0.2); nx(); } };
        if (a && a.g && Z.on) {
          // vest traje koliko je voditelj čita (najmanje 9 s)
          const t0 = Date.now(); let gotovo = false;
          const kraj = () => { if (gotovo) return; gotovo = true; nT = later(dalje, Math.max(1200, 9000 - (Date.now() - t0))); };
          later(() => glas(a.g, kraj), 700); nT = later(kraj, 25000);
        } else nT = later(dalje, 9000);
      };
      nx();
    } else if (k === 'petlja') {
      const nx = () => { el.scene.innerHTML = DRAW.petlja(iP); sat(); pT = later(() => { iP++; if (cur === 'petlja') nx(); }, 15000); };
      nx();
    } else if (k === 'dnevnik') {
      // Dnevnik: uvod, priča po priča (traje koliko je voditelj čita), odjava
      const D = S.dnevnik || {}, P = D.price || []; let i = opt.dnKorak ?? -1;
      const eq = on => { const e = root.querySelector('.eq'); if (e) e.classList.toggle('on', on); };
      const korak = () => {
        el.scene.innerHTML = DRAW.dnevnik(i); sat();
        const p = P[i];
        if (p) zid(vizuali(p));
        const d = i < 0 ? D.najava : i >= P.length ? D.odjava : p, poslednji = i >= P.length, t0 = Date.now();
        let gotovo = false;
        const dalje = () => { if (gotovo) return; gotovo = true; eq(false); if (poslednji || cur !== 'dnevnik') return; i++; sting('prelaz', 0.16); nT = later(korak, 300); };
        const kraj = () => { eq(false); nT = later(dalje, Math.max(1500, (i < 0 ? 6000 : 8000) - (Date.now() - t0))); };
        if (d && d.g && Z.on) { later(() => { eq(true); glas(d.g, kraj); }, i < 0 ? 1500 : 600); nT = later(dalje, 90000); }
        else nT = later(dalje, i < 0 ? 7000 : 12000);
      };
      korak();
    } else { el.scene.innerHTML = DRAW[k](); sat(); klipovi(); }
    const pl = k === 'uzivo' && (S.dogadjaj || {}).snimak ? ['am', 'SNIMAK'] : PILL[k];
    el.pill.className = 'pill ' + pl[0]; el.pill.querySelector('span').textContent = pl[1];
    if (k === 'uzivo') { vidK.cilj = 0; el.vid.volume = 0; video(S.video); titlovi(S.titlovi); later(() => { vidK.cilj = 1; }, prvi ? 0 : 400);
      const d = S.dogadjaj || {}; if (d.g) later(() => glas(d.g), 900); }
    else { video(null); titlovi(null); }
    zvukZa(k);
    const r = S.rezime || {}, d = S.dogadjaj || {};
    if (k === 'najava' && d.g) later(() => glas(d.g), 1500);
    if (k === 'rezime' && r.g) later(() => glas(r.g), 1200);
    if (k === 'posle' && (r.g_posle || r.g)) later(() => glas(r.g_posle || r.g), 2600);
  }

  function ident(live) {
    const i = el.ident; i.classList.remove('go', 'live'); void i.offsetWidth;
    if (live) { const d = S.dogadjaj || {}; el.slamT.textContent = d.snimak ? `${d.kratko || d.naslov || 'Sednica'} · ${d.datum || ''}` : (d.kratko || d.naslov || 'Narodna skupština');
      i.querySelector('.band b').innerHTML = d.snimak ? '<i></i>SNIMAK' : '<i></i>UŽIVO'; i.classList.toggle('rec', !!d.snimak); i.classList.add('live'); }
    i.classList.add('go');
    later(() => i.classList.remove('go', 'live'), live ? 4500 : 1800);
  }

  function show(k, preth) {
    if (opt.prelaz === false) { paint(k); return; }
    if (k === 'uzivo') {
      // ulaz u prenos: napetost raste 3,2 s, udarac, crvena traka UŽIVO, pa sala
      bed.cilj = 0; bed.brzina = 0.8;
      sting('ulaz', 0.7); ident(true);
      later(() => paint(k), 3300);
    } else {
      sting(preth === 'uzivo' || k === 'posle' ? 'kraj' : 'ident', 0.4); ident(false);
      later(() => paint(k), 650);
    }
  }

  // Raspored grafike (rezija/raspored.py): natpisi se sklanjaju sa glava ljudi u kadru
  function raspored(r) {
    r = r || {};
    root.classList.toggle('r-tl-centar', r.tl === 'centar');
    root.classList.toggle('r-tr-dole', r.tr === 'dole');
    root.classList.toggle('r-cap-gore', r.cap === 'gore');
    root.classList.toggle('r-l3-desno', r.l3 === 'desno');
  }

  function set(n) {
    const k = DRAW[n.stanje] ? n.stanje : 'petlja';
    const ns = (n.v ?? JSON.stringify(n).length) + '|' + k;
    S = n; traka(n.vesti); raspored(n.raspored);
    if (k !== cur) { const p = cur; cur = k; sig = ns; dnOd = n.dnevnik_od; if (k === 'vesti') iV = 0; show(k, p); prvi = false; }
    else if (k === 'dnevnik') { sig = ns; if (n.dnevnik_od !== dnOd) { dnOd = n.dnevnik_od; show(k, k); } }
    else if (ns !== sig) {
      sig = ns;
      if (k === 'uzivo') { el.scene.innerHTML = DRAW.uzivo(); sat(); video(n.video); titlovi(n.titlovi); }
      else if (k !== 'vesti' && k !== 'petlja') paint(k);
    }
  }

  return {
    set,
    get stanje() { return cur; },
    zvuk(on) { Z.on = !!on; if (on) { zvukZa(cur); } },
    jacina(v) { Z.master = v; },
    ident() { sting('ident', 0.4); ident(false); },
    ulaz() { sting('ulaz', 0.7); ident(true); },
    unisti() { timers.forEach(clearTimeout); Z.list.forEach(k => { try { k.a.pause(); } catch (e) {} }); if (hls) hls.destroy(); root.innerHTML = ''; }
  };
}

window.PTV = {mount, logo, ico};
})();
