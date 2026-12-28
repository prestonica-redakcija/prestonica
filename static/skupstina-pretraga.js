/* Pretraga izgovorenog u Skupštini. Podaci: <script id="skp-podaci"> (spisak sednica i govornici) i po jedan JSON za svaku sednicu.
   Snimak je YouTube plejer; vremena u podacima su vremena tog snimka. */
(() => {
const $ = i => document.getElementById('skp-' + i), E = s => String(s).replace(/[&<>"']/g, c => '&#' + c.charCodeAt(0) + ';');
if (!$('podaci')) return;
const KOREN = document.documentElement.dataset.root || '';
const D = JSON.parse($('podaci').textContent), S = D.sednice, G = D.govornici;
const CY = {а:'a',б:'b',в:'v',г:'g',д:'d',ђ:'dj',е:'e',ж:'z',з:'z',и:'i',ј:'j',к:'k',л:'l',љ:'lj',м:'m',н:'n',њ:'nj',о:'o',п:'p',р:'r',с:'s',т:'t',ћ:'c',у:'u',ф:'f',х:'h',ц:'c',ч:'c',џ:'dz',ш:'s'};
const N = s => s.toLowerCase().replace(/[а-џ]/g, c => CY[c] ?? c).replace(/đ/g, 'dj').normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/[^a-z0-9]/g, '');
// koren reči: „sindikata", „sindikatima" i „sindikat" daju isti rezultat
const NASTAVCI = ['ovima','evima','ijama','ama','ima','om','em','og','eg','oj','ih','im','e','a','u','i','o'];
const stem = w => { if (w.length < 5 || /^\d+$/.test(w)) return w; for (const e of NASTAVCI) if (w.endsWith(e) && w.length - e.length >= 4) return w.slice(0, -e.length); return w; };
const T = s => { s = Math.max(0, Math.floor(s)); const h = s / 3600 | 0, m = (s % 3600) / 60 | 0, x = String(s % 60).padStart(2, '0'); return h ? h + ':' + String(m).padStart(2, '0') + ':' + x : m + ':' + x; };
const mn = (n, a, b, c) => n + ' ' + (n % 10 == 1 && n % 100 != 11 ? a : n % 10 > 1 && n % 10 < 5 && (n % 100 < 12 || n % 100 > 14) ? b : c);
const yurl = (s, t) => `https://www.youtube.com/watch?v=${s.yt}&t=${Math.max(0, Math.floor(t))}s`;
const POCETNO = 'partijsko zapošljavanje';
const PREDLOZI = [POCETNO, 'nepalski jezik', 'Reljanović', 'uvoz otpada', 'inspektori rada', 'Barič', 'roditelji negovatelji', 'litijum'];
let I = [], ucitano = 0, g = '', lim = 12, L = [], upit = {f: [], t: []}, cur = null, prati = true;

$('sg').innerHTML = PREDLOZI.map(s => `<button type="button">${E(s)}</button>`).join('');
$('sg').onclick = e => { const b = e.target.closest('button'); if (b) { $('q').value = b.textContent; trazi(); } };
const slika = k => { const p = G[k]; return p.foto ? `<img class="skp-av" src="${KOREN}${p.foto}" alt="" width="34" height="34">` : `<span class="skp-av" aria-hidden="true">${p.nep ? '?' : E(p.ime.replace(/^dr /, '').split(' ').map(x => x[0]).slice(0, 2).join(''))}</span>`; };

function razlozi(s) {
  const f = [];
  s = s.replace(/["„“”]([^"„“”]+)["„“”]/g, (_, a) => { f.push(a.split(/\s+/).map(N).filter(Boolean)); return ' '; });
  return {f, t: s.split(/[\s,]+/).map(N).filter(w => w.length > 1).map(stem)};
}
function pogodak(x, P) { // indeksi reči koje odgovaraju, ili null
  const h = new Set();
  for (const t of P.t) { let ok = 0; x.n.forEach((w, i) => { if (w.startsWith(t)) { h.add(i); ok = 1; } }); if (!ok) return null; }
  for (const f of P.f) { let ok = 0; for (let i = 0; i + f.length <= x.n.length; i++) if (f.every((w, j) => x.n[i + j] == w)) { f.forEach((_, j) => h.add(i + j)); ok = 1; } if (!ok) return null; }
  return h;
}
const redom = (a, b) => a.x.s - b.x.s || a.x.od - b.x.od;
function trazi() {
  const q = $('q').value.trim(), P = razlozi(q), sve = [];
  g = ''; lim = 12;
  // ime govornika u upitu: prvo sve što je rekao, zatim gde ga drugi pominju
  const ks = Object.keys(G).filter(k => { if (G[k].nep) return false; const n = G[k].ime.split(' ').map(N); return P.t.some(t => t.length > 3 && (n[n.length - 1].startsWith(t) || n.length > 2 && n[1].startsWith(t))); });
  const uImenu = t => ks.some(k => G[k].ime.split(' ').some(n => N(n).startsWith(t)));
  const R = ks.length ? {f: P.f, t: P.t.filter(t => !uImenu(t))} : P;
  const samoIme = !R.t.length && !R.f.length;
  I.forEach(x => {
    if (ks.includes(x.g)) { const h = samoIme ? new Set() : pogodak(x, R); if (h) sve.push({x, h, p: samoIme ? 1 : 5 + h.size}); return; }
    const h = P.t.length || P.f.length ? pogodak(x, P) : new Set();
    if (h) sve.push({x, h, p: h.size / Math.sqrt(x.w.length) * (ks.length ? .01 : 1)});
  });
  sve.sort(samoIme ? (a, b) => ks.includes(b.x.g) - ks.includes(a.x.g) || redom(a, b) : (a, b) => b.p - a.p || redom(a, b));
  L = sve; upit = P;
  try { history.replaceState(null, '', q ? '?q=' + encodeURIComponent(q) : location.pathname); } catch (e) {}
  crtaj(q, ks.length == 1 ? G[ks[0]].ime : '');
}
let zadnji = ['', ''];
function crtaj(q, ime) {
  zadnji = [q, ime];
  const br = {}; L.forEach(r => br[r.x.g] = (br[r.x.g] || 0) + 1);
  const V = g ? L.filter(r => r.x.g == g) : L;
  $('h').textContent = !q ? 'Sve izjave' : ime && !g ? ime : '„' + q.replace(/["„“”]/g, '') + '“';
  $('c').textContent = V.length ? mn(V.length, 'trenutak', 'trenutka', 'trenutaka') + ' u ' + mn(new Set(V.map(r => r.x.s)).size, 'snimku', 'snimka', 'snimaka') : 'Nema rezultata';
  $('who').hidden = Object.keys(br).length < 2;
  $('who').innerHTML = `<button type="button" aria-pressed="${!g}" data-g="">Svi</button>` + Object.entries(br).sort((a, b) => b[1] - a[1]).map(([k, n]) => `<button type="button" aria-pressed="${g == k}" data-g="${k}">${slika(k)}${E(G[k].ime)} ${n}</button>`).join('');
  const poS = S.slice(0, ucitano).map((s, i) => [s, V.filter(r => r.x.s == i)]);
  $('map').hidden = !q || !V.length;
  $('maps').innerHTML = (ucitano > 3 ? poS.filter(p => p[1].length).slice(0, 6) : poS).map(([s, m]) => `<div class="skp-bar"><div><b>${E(s.kratko)}</b><span>${m.length ? m.length + ' ×' : 'nema'}</span></div><div class="skp-tr">${m.map(r => `<button type="button" style="left:${(r.x.od / s.do * 96 + 2).toFixed(2)}%" data-i="${r.x.i}" aria-label="${E(G[r.x.g].ime)}, ${T(r.x.od)}" title="${T(r.x.od)}"></button>`).join('')}</div></div>`).join('');
  $('res').innerHTML = V.length ? V.slice(0, lim).map(kartica).join('') : '<div class="skp-empty"><b>U pretraženim snimcima to niko nije izgovorio.</b><br>Probaj kraću reč ili drugi oblik.</div>';
  $('more').hidden = V.length <= lim;
  $('old').hidden = ucitano >= S.length;
}
const reci = (x, h, a, b) => x.w.slice(a, b).map((w, j) => h.has(a + j) ? `<mark>${E(w[0])}</mark>` : E(w[0])).join(' ');
const trenutak = r => r.x.od + r.x.w[r.h.size ? Math.min(...r.h) : 0][1];
function kartica(r) {
  const {x, h} = r, s = S[x.s], p = G[x.g]; let a = 0, b = x.w.length;
  if (b > 38) { const f = h.size ? Math.min(...h) : 0; a = Math.max(0, f - 12); for (let i = f; i > Math.max(0, f - 24); i--) if (/[.?!]$/.test(x.w[i - 1]?.[0] || '')) { a = i; break; } b = Math.min(b, a + 38); }
  const sp = s.sprajt, sl = x.sl != null && sp
    ? `<i style="background:url(${KOREN}${sp[0]}) ${x.sl % 10 / 9 * 100}% ${sp[1] > 1 ? (x.sl / 10 | 0) / (sp[1] - 1) * 100 : 0}%/1000% ${sp[1] * 100}%"></i>`
    : `<img src="https://i.ytimg.com/vi/${s.yt}/hqdefault.jpg" alt="" loading="lazy">`;
  return `<button type="button" class="skp-r" data-i="${x.i}" aria-current="${cur == x}"><span class="skp-th">${sl}<span>▶ ${T(trenutak(r))}</span></span><span><strong>${E(p.ime)}</strong><em>${E(p.uloga)}</em><em>${E(s.kratko)}</em><span class="skp-st${x.ok ? '' : ' no'}">${x.ok ? 'Oba prepisa se slažu' : 'Proveri u snimku pre citiranja'}</span></span><p>${a ? '… ' : ''}${reci(x, h, a, b)}${b < x.w.length ? ' …' : ''}</p></button>`;
}

// ---- snimak: YouTube plejer se učitava tek na prvi dodir rezultata
let pl = null, spreman = false, naSnimku = -1, zeli = null, sat = 0, shown = -1, api = null;
const poruka = t => { $('vb').innerHTML = `<p>${E(t)}</p>`; };
const ytApi = () => api ??= new Promise((ok, ne) => {
  if (window.YT && YT.Player) return ok();
  const pre = window.onYouTubeIframeAPIReady; window.onYouTubeIframeAPIReady = () => { pre && pre(); ok(); };
  const s = document.createElement('script'); s.src = 'https://www.youtube.com/iframe_api'; s.async = true;
  s.onerror = () => { api = null; ne(); }; document.head.append(s); setTimeout(ne, 12000);
});
async function pusti(si, t) {
  zeli = {si, t}; clearInterval(sat); sat = setInterval(otkucaj, 200);
  if (pl) { if (!spreman) return; if (naSnimku == si) { pl.seekTo(t, true); pl.playVideo(); } else { naSnimku = si; pl.loadVideoById({videoId: S[si].yt, startSeconds: t}); } return; }
  poruka('Učitavam snimak');
  try { await ytApi(); } catch (e) { return poruka('Snimak nije učitan. Otvori ga na YouTube-u, dugme je ispod.'); }
  if (pl || $('pl').hidden) return;
  const d = document.createElement('div'); $('vb').replaceChildren(d); naSnimku = zeli.si;
  pl = new YT.Player(d, {width: '100%', height: '100%', host: 'https://www.youtube-nocookie.com', videoId: S[naSnimku].yt,
    playerVars: {start: Math.floor(zeli.t), autoplay: 1, playsinline: 1, rel: 0},
    events: {
      onReady: () => { spreman = true; if ($('pl').hidden) return ugasi(); const z = zeli; if (naSnimku != z.si) pusti(z.si, z.t); else { pl.seekTo(z.t, true); pl.playVideo(); } },
      onError: () => { const skup = S[naSnimku].izvor == 'skupstina'; ugasi(); poruka(skup ? 'Ovaj snimak više nije dostupan na kanalu Skupštine. Prepis ostaje.' : 'Snimak trenutno nije dostupan. Prepis ostaje.'); }
    }});
}
function ugasi() { clearInterval(sat); try { pl && pl.destroy && pl.destroy(); } catch (e) {} pl = null; spreman = false; naSnimku = -1; $('vb').replaceChildren(); }
function otkucaj() {
  if (!pl || !spreman || !cur || naSnimku != cur.s || pl.getPlayerState() != 1) return;
  const t = pl.getCurrentTime(); let x = null;
  for (const y of I) if (y.s == cur.s && y.od <= t + .2) x = y;
  if (!x) return;
  const el = document.getElementById('skp-t' + x.i); if (!el) return;
  if (shown != x.i) { document.getElementById('skp-t' + shown)?.classList.remove('on'); el.classList.add('on'); shown = x.i; zaglavlje(x); if (prati) $('tx').scrollTo({top: el.offsetTop - 54, behavior: matchMedia('(prefers-reduced-motion:reduce)').matches ? 'auto' : 'smooth'}); }
  let k = 0; x.w.forEach((w, i) => { if (x.od + w[1] <= t + .05) k = i; });
  const n = el.children[k]; if (n && !n.classList.contains('now')) { $('tx').querySelector('.now')?.classList.remove('now'); n.classList.add('now'); }
}
function zaglavlje(x) {
  cur = x; const s = S[x.s], p = G[x.g];
  $('pn').textContent = p.ime; $('ps').textContent = p.uloga + ' · ' + s.kratko; $('cp').textContent = 'Kopiraj izjavu';
  $('ya').href = yurl(s, x.od);
  $('gr').href = 'mailto:redakcija@prestonica.rs?subject=' + encodeURIComponent('Greška u prepisu: ' + s.kratko + ', ' + T(x.od)) + '&body=' + encodeURIComponent(`Govornik: ${p.ime}\nU prepisu piše: ${x.w.slice(0, 40).map(w => w[0]).join(' ')}\nSnimak: ${yurl(s, x.od)}\n\nTreba da piše: `);
}
let vratiFokus = null;
function otvori(x, t) {
  const s = S[x.s]; prati = true;
  if ($('pl').hidden) vratiFokus = document.activeElement;
  $('pl').hidden = false; document.body.classList.add('skp-lock');
  let pg = '', o = '';
  I.filter(y => y.s == x.s).forEach(y => {
    if (y.g != pg) { pg = y.g; o += `<h4>${E(G[pg].ime)} <small>${T(y.od)}</small></h4>`; }
    const m = upit.t.length || upit.f.length ? pogodak(y, upit) : null;
    o += `<p id="skp-t${y.i}" data-w="${y.i}">${y.w.map((w, j) => `<i>${m?.has(j) ? `<mark>${E(w[0])}</mark>` : E(w[0])}</i>`).join(' ')}</p>`;
  });
  $('tx').innerHTML = o; shown = x.i; zaglavlje(x);
  const el = document.getElementById('skp-t' + x.i); el.classList.add('on'); $('tx').scrollTop = el.offsetTop - 54;
  document.querySelectorAll('.skp-r').forEach(b => b.setAttribute('aria-current', b.dataset.i == x.i));
  $('cl').focus({preventScroll: true});
  pusti(x.s, Math.max(0, t - .6));
}
function zatvori() { if ($('pl').hidden) return; $('pl').hidden = true; document.body.classList.remove('skp-lock'); ugasi(); vratiFokus?.isConnected && vratiFokus.focus({preventScroll: true}); }

document.addEventListener('click', e => {
  const b = e.target.closest('.skp [data-i]'); if (b) { const r = L.find(r => r.x.i == b.dataset.i); if (r) otvori(r.x, trenutak(r)); return; }
  const w = e.target.closest('#skp-tx p'); if (w) { const x = I[w.dataset.w], i = [...w.children].indexOf(e.target.closest('#skp-tx i')); prati = true; zaglavlje(x); pusti(x.s, x.od + (x.w[i]?.[1] || 0)); return; }
  const k = e.target.closest('.skp [data-g]'); if (k) { g = k.dataset.g; lim = 12; crtaj(...zadnji); }
});
for (const d of ['wheel', 'touchmove']) $('tx').addEventListener(d, () => prati = false, {passive: true});
$('cl').onclick = zatvori; addEventListener('keydown', e => { if (e.key == 'Escape') zatvori(); });
$('cp').onclick = async () => {
  const x = cur, s = S[x.s], p = G[x.g];
  const t = `„${x.w.map(w => w[0]).join(' ')}“\n${p.ime}, ${p.uloga}\n${s.naziv}, ${T(x.od)} od početka snimka\n${yurl(s, x.od)}${x.ok ? '' : '\nAutomatski prepis, proveriti u snimku.'}`;
  try { await navigator.clipboard.writeText(t); $('cp').textContent = 'Kopirano'; } catch (e) { $('cp').textContent = 'Kopiranje nije uspelo'; }
};
$('f').onsubmit = e => { e.preventDefault(); $('q').blur(); trazi(); };
let tm; $('q').oninput = () => { clearTimeout(tm); tm = setTimeout(trazi, 180); };
$('x').onclick = () => { $('q').value = ''; trazi(); $('q').focus(); };
$('more').onclick = () => { lim += 20; crtaj(...zadnji); };

async function ucitaj(n) {
  const nove = S.slice(ucitano, ucitano + n);
  const J = await Promise.all(nove.map(s => fetch(KOREN + s.f).then(r => { if (!r.ok) throw r.status; return r.json(); })));
  J.forEach((j, k) => j.forEach(x => { x.s = ucitano + k; x.i = I.length; x.n = x.w.map(w => N(w[0])); I.push(x); }));
  ucitano += nove.length;
}
$('old').onclick = async () => { $('old').textContent = 'Učitavam'; try { await ucitaj(D.odmah); trazi(); } catch (e) {} $('old').textContent = 'Pretraži i starije snimke'; };
$('q').value = new URLSearchParams(location.search).get('q') ?? POCETNO;
ucitaj(D.odmah).then(trazi).catch(() => { $('h').textContent = 'Prepisi nisu učitani. Osveži stranicu.'; });
})();
