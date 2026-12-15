"""Prestonica Tester: automatska provera portala (bez AI-ja, bez tokena).

Pokreće ga .github/workflows/tester.yml na svaka 3 sata. Otvara ključne stranice na telefonu, tabletu i računaru,
u svetlom i tamnom režimu, i beleži greške. AI agent "Tester" čita samo ovaj izveštaj i bavi se samo NOVIM nalazima.

Izlaz: data/qa/izvestaj.json  (poslednja provera + kratka istorija)
Upotreba: python3 tools/qa/proveri.py [--brzo]
"""
import asyncio, hashlib, json, re, sys, time, urllib.request, urllib.error
from datetime import datetime, timezone
from pathlib import Path


BASE = "https://prestonica.rs/"
ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "data" / "qa" / "izvestaj.json"
BRZO = "--brzo" in sys.argv

UREDJAJI = {
    "telefon": dict(viewport={"width": 390, "height": 844}, device_scale_factor=1, is_mobile=True, has_touch=True,
                    user_agent="Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Mobile/15E148 Safari/604.1"),
    "tablet": dict(viewport={"width": 820, "height": 1180}, device_scale_factor=1, is_mobile=True, has_touch=True),
    "racunar": dict(viewport={"width": 1440, "height": 900}, device_scale_factor=1),
}
STALNE = ["index.html", "najnovije.html", "beograd.html", "politika.html", "sport.html", "uzivo.html", "video.html", "mreze.html",
          "ankete.html", "analize.html", "licnosti.html", "skupstina.html", "o-nama.html"]

PROVERA = r"""() => {
 const W = innerWidth, out = {sirina: document.documentElement.scrollWidth - W, siroki: [], preklop: [], sitno: [], slike: [], prazno: [], visina: document.documentElement.scrollHeight};
 const vid0 = e => { const s = getComputedStyle(e); return s.visibility !== 'hidden' && s.display !== 'none' && +s.opacity > 0.05 };
 // vidljivo = nije sakriveno i nije odsečeno okvirom roditelja (overflow), pa nevidljivo ne pravi lažne nalaze
 const vid = e => { if (!vid0(e)) return false; const r = e.getBoundingClientRect(); if (r.width * r.height === 0) return false;
   for (let p = e.parentElement; p && p !== document.body; p = p.parentElement) { const c = getComputedStyle(p);
     if (+c.opacity <= 0.05 || c.visibility === 'hidden') return false;
     if (c.overflow !== 'visible' || c.overflowX !== 'visible' || c.overflowY !== 'visible') { const q = p.getBoundingClientRect();
       const ix = Math.min(r.right, q.right) - Math.max(r.left, q.left), iy = Math.min(r.bottom, q.bottom) - Math.max(r.top, q.top);
       if (ix <= 0 || iy <= 0 || ix * iy < 0.5 * r.width * r.height) return false; } }
   return true };
 const lebdi = e => { for (let p = e; p; p = p.parentElement) { const q = getComputedStyle(p).position; if (q === 'fixed' || q === 'sticky') return true } return false };
 const ime = e => e.tagName.toLowerCase() + (e.id ? '#' + e.id : '') + (typeof e.className === 'string' && e.className.trim() ? '.' + e.className.trim().split(/\s+/).slice(0, 2).join('.') : '');
 const sece = e => { for (let p = e.parentElement; p; p = p.parentElement) { const o = getComputedStyle(p).overflowX; if (o !== 'visible') return true } return false };
 for (const e of document.querySelectorAll('body *')) { const r = e.getBoundingClientRect();
   if (r.width > 0 && vid(e) && (r.right > W + 1 || r.left < -1) && !lebdi(e) && !sece(e)) out.siroki.push(ime(e)); }
 const tekst = [...document.querySelectorAll('h1,h2,h3,h4,p,a,button,span,small,time,label,li')].filter(e => { const r = e.getBoundingClientRect();
   return r.width > 4 && r.height > 4 && vid(e) && !lebdi(e) && e.children.length === 0 && e.textContent.trim() && getComputedStyle(e).position !== 'absolute' && !e.closest('.sada-stage') });
 for (let i = 0; i < tekst.length && out.preklop.length < 12; i++) { const a = tekst[i].getBoundingClientRect();
   for (let j = i + 1; j < tekst.length; j++) { const b = tekst[j].getBoundingClientRect();
     const ix = Math.min(a.right, b.right) - Math.max(a.left, b.left), iy = Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top);
     if (ix > 8 && iy > 6 && !tekst[i].contains(tekst[j]) && !tekst[j].contains(tekst[i]))
       out.preklop.push(ime(tekst[i]) + ' "' + tekst[i].textContent.trim().slice(0, 30) + '" preko ' + ime(tekst[j]) + ' "' + tekst[j].textContent.trim().slice(0, 30) + '"'); } }
 if (W < 600) for (const e of document.querySelectorAll('a,button,input,[role=button]')) { const r = e.getBoundingClientRect();
   if (r.width > 0 && vid(e) && !lebdi(e) && !(e.tagName === 'A' && getComputedStyle(e).display === 'inline' && e.parentElement.closest('p,figcaption')) && (r.height < 32 || r.width < 32) && e.textContent.trim().length < 40) out.sitno.push(ime(e) + ' ' + Math.round(r.width) + 'x' + Math.round(r.height)); }
 for (const i of document.images) if (i.complete && i.naturalWidth === 0 && (i.currentSrc || i.src) && i.getBoundingClientRect().width > 30 && i.dataset.pal !== '2') out.slike.push((i.currentSrc || i.src).slice(0, 140));
 for (const c of document.querySelectorAll('.card,.sada-c,.vc,.poll')) if (vid(c) && c.getBoundingClientRect().height > 20 && !c.textContent.trim()) out.prazno.push(ime(c));
 out.siroki = [...new Set(out.siroki)].slice(0, 8); out.sitno = [...new Set(out.sitno)]; out.slike = [...new Set(out.slike)].slice(0, 8); return out; }"""


def kljuc(*x):
    return hashlib.sha1("|".join(x).encode()).hexdigest()[:10]


def nalaz(n, tezina, vrsta, stranica, uredjaj, opis, detalji=None):
    n.append({"id": kljuc(vrsta, re.sub(r"^(vesti|video)/.+", r"\1/*", stranica), uredjaj, re.sub(r"\d+", "#", opis)), "tezina": tezina, "vrsta": vrsta,
              "stranica": stranica, "uredjaj": uredjaj, "opis": opis, "detalji": (detalji or [])[:8]})


def dohvati(u, t=20):
    try:
        with urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0 PrestonicaTester/1.0"}), timeout=t) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, b""
    except Exception:
        return 0, b""


def osnovno(n):
    """Brze provere bez pregledača: sveže vesti, feed, mapa sajta, API asistenta."""
    st, b = dohvati(BASE + "feed.xml")
    if st != 200:
        nalaz(n, "kvar", "server", "feed.xml", "-", f"RSS ne radi (status {st})")
    else:
        m = re.search(rb"<pubDate>([^<]+)</pubDate>", b)
        if m:
            from email.utils import parsedate_to_datetime
            star = (datetime.now(timezone.utc) - parsedate_to_datetime(m.group(1).decode())).total_seconds() / 60
            if star > 90:
                nalaz(n, "kvar", "svezina", "index.html", "-", f"Najnovija vest je stara {int(star)} min: osvežavanje portala možda stoji")
    for put in ("sitemap.xml", "news-sitemap.xml", "robots.txt"):
        st, _ = dohvati(BASE + put)
        if st != 200:
            nalaz(n, "upozorenje", "server", put, "-", f"{put} vraća status {st}")
    req = urllib.request.Request(BASE + "api/asistent", method="OPTIONS", headers={"Origin": "https://prestonica.rs", "User-Agent": "Mozilla/5.0 PrestonicaTester/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            ok = r.status in (200, 204)
    except Exception:
        ok = False
    if not ok:
        nalaz(n, "kvar", "asistent", "api/asistent", "-", "AI asistent ne odgovara na proveru veze")


async def pregledac(n, stranice, statistika):
    from playwright.async_api import async_playwright
    async with async_playwright() as p:
        b = await p.chromium.launch(args=["--no-sandbox"])
        for uk, uv in UREDJAJI.items():
            for tema in (["light", "dark"] if uk != "racunar" else ["light"]):
                ctx = await b.new_context(**uv, color_scheme=tema, locale="sr-RS")
                for put in stranice:
                    if tema == "dark" and put not in ("index.html", stranice[-1]):
                        continue
                    pg = await ctx.new_page(); greske, pale = [], []
                    pg.on("pageerror", lambda e: greske.append(str(e)[:160]))
                    pg.on("console", lambda m: greske.append(m.text[:160]) if m.type == "error" and "Permissions policy" not in m.text and "Failed to load resource" not in m.text else None)
                    pg.on("response", lambda r: pale.append(f"{r.status} {r.url[:120]}") if r.status >= 400 and "prestonica.rs" in r.url else None)
                    t0 = time.time()
                    try:
                        await pg.goto(BASE + put, wait_until="load", timeout=45000)
                    except Exception as e:
                        nalaz(n, "kvar", "ucitavanje", put, uk, "Stranica se ne otvara: " + str(e)[:80]); await pg.close(); continue
                    sek = round(time.time() - t0, 2)
                    h = await pg.evaluate("document.documentElement.scrollHeight")
                    for y in range(0, min(h, 9000), 800):
                        await pg.evaluate(f"scrollTo(0,{y})"); await pg.wait_for_timeout(90)
                    await pg.evaluate("scrollTo(0,0)"); await pg.wait_for_timeout(1800)
                    r = await pg.evaluate(PROVERA)
                    oz = f"{uk}/{tema}"
                    statistika.setdefault(put, {})[oz] = sek
                    if sek > 4:
                        nalaz(n, "upozorenje", "brzina", put, oz, f"Sporo učitavanje: {sek} s")
                    if r["sirina"] > 2:
                        nalaz(n, "kvar", "sirina", put, oz, f"Stranica beži u stranu za {r['sirina']} px (horizontalno pomeranje)", r["siroki"])
                    elif r["siroki"]:
                        nalaz(n, "upozorenje", "sirina", put, oz, "Elementi izlaze van ekrana", r["siroki"])
                    if r["preklop"]:
                        nalaz(n, "upozorenje", "preklapanje", put, oz, f"Tekst preko teksta ({len(r['preklop'])})", r["preklop"])
                    if len(r["sitno"]) > 3:
                        nalaz(n, "upozorenje", "dodir", put, oz, f"{len(r['sitno'])} premalih dugmadi/linkova za prst", r["sitno"])
                    # Spoljne slike (npr. Wikimedia) iz testa često dobiju 429/404 zbog ograničenja zahteva: to je upozorenje, ne kvar sajta.
                    svoje = [u for u in r["slike"] if "prestonica.rs" in u or not u.startswith("http")]
                    spolja = [u for u in r["slike"] if u not in svoje]
                    if svoje:
                        nalaz(n, "kvar", "slike", put, oz, f"{len(svoje)} slika se ne učitava", svoje)
                    if spolja:
                        nalaz(n, "upozorenje", "slike-spolja", put, oz, f"{len(spolja)} spoljna slika se ne učitava (proveri ručno)", spolja)
                    if r["prazno"]:
                        nalaz(n, "upozorenje", "prazno", put, oz, "Prazne kartice", r["prazno"])
                    if put.startswith("vesti/") and uk == "racunar":
                        kom = await pg.evaluate("(async()=>{const h=document.querySelector('hyvor-talk-comments');if(!h)return 'nema';h.scrollIntoView();await new Promise(r=>setTimeout(r,6000));const t=h.shadowRoot?h.shadowRoot.textContent:'';return /disabled|expired|error/i.test(t)?t.slice(0,80):'ok'})()")
                        if kom not in ("ok", "nema"):
                            nalaz(n, "kvar", "komentari", put, oz, "Komentari ne rade: " + kom.split("@")[0].strip())
                    greske = [g for g in greske if "hyvor" not in g.lower()]
                    if greske:
                        nalaz(n, "kvar", "js", put, oz, f"Greške u kodu stranice ({len(greske)})", sorted(set(greske)))
                    if pale:
                        nalaz(n, "kvar", "zahtevi", put, oz, f"Neuspeli zahtevi ({len(pale)})", sorted(set(pale)))
                    await pg.close()
                await ctx.close()
        await b.close()


def main():
    _, html = dohvati(BASE + "najnovije.html")
    clanci = re.findall(rb'href="(vesti/[^"#?]+\.html)"', html)
    video = re.findall(rb'href="(video/[^"#?]+\.html)"', html)
    stranice = (STALNE[:4] if BRZO else STALNE) + [x.decode() for x in clanci[:2] + video[:1]]
    n, stat = [], {}
    osnovno(n)
    asyncio.run(pregledac(n, stranice, stat))
    staro = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {}
    bili = {x["id"]: x.get("prvi_put") for x in staro.get("nalazi", [])}
    sada = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    for x in n:
        x["novo"] = x["id"] not in bili
        x["prvi_put"] = bili.get(x["id"]) or sada
    kvar = sum(1 for x in n if x["tezina"] == "kvar"); upoz = len(n) - kvar
    istorija = ([{"vreme": sada, "kvar": kvar, "upozorenje": upoz, "novih": sum(x["novo"] for x in n)}] + staro.get("istorija", []))[:40]
    rez = {"vreme": sada, "stranica": len(stranice), "kvar": kvar, "upozorenje": upoz, "novih": sum(x["novo"] for x in n),
           "reseno": [i for i in bili if i not in {x["id"] for x in n}][:30], "nalazi": n, "brzina": stat, "istorija": istorija}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(rez, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({k: rez[k] for k in ("vreme", "stranica", "kvar", "upozorenje", "novih")}, ensure_ascii=False))


if __name__ == "__main__":
    main()
