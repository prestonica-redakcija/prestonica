"""Jedno osvežavanje portala. Pokreće se na 15 minuta (GitHub Actions).

  python -m engine.run                      pravi rad (traži API ključeve)
  python -m engine.run --mock               bez Claude API-ja (probni tekstovi)
  python -m engine.run --fixtures f.json    bez interneta, iz probnih podataka
  python -m engine.run --build-only         samo ponovo izgradi sajt
"""
from __future__ import annotations

import argparse
import hashlib
import logging
import re
import shutil
import time
from datetime import timedelta
from zoneinfo import ZoneInfo

from . import build, cluster, config, fetch, kopije, kvota, medijske, pravila, provera, rank, store, prati, tisina
from .images import Images
from .telegram import Telegram, handle_commands
from .util import age_hours, broken_body, fold, now_utc, paragraphs, parse_iso, quotes, sentence_case_caps, skrati_naslov, slugify
from .writer import get_writer, sredi_odgovor

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("prestonica")


def _unique_slug(base: str, articles: list[dict]) -> str:
    taken = {a["slug"] for a in articles}
    slug, n = base, 2
    while slug in taken:
        slug, n = f"{base}-{n}", n + 1
    return slug


def make_article(out: dict, kind: str, cfg, articles: list[dict], sources: list[dict], published: str) -> dict:
    sec = out.get("rubrika") if out.get("rubrika") in cfg.rubrike else "politika"
    headline = re.sub(r"\s+", " ", out["naslov"]).strip().rstrip(".")
    headline = headline[:1].upper() + headline[1:]
    slug = _unique_slug(slugify(headline), articles)
    tz = ZoneInfo(cfg.portal.get("vremenska_zona", "Europe/Belgrade"))
    stamp = parse_iso(published).astimezone(tz).strftime("%Y%m%d%H%M")
    return {
        "id": f"{stamp}-{hashlib.md5(slug.encode()).hexdigest()[:6]}",
        "slug": slug,
        "kind": kind,
        "section": sec,
        "headline": headline,
        "lead": quotes(out.get("uvod", "").strip()),
        "body": paragraphs(out.get("pasusi", [])),
        "tags": [t.strip() for t in out.get("oznake", []) if t.strip()][:6],
        "people": out.get("osobe", []) or [],
        "places": out.get("mesta", []) or [],
        "importance": max(1, min(10, int((re.findall(r"\d+", str(out.get("vaznost", 5))) or [5])[0]))),
        "seo_title": skrati_naslov(out.get("seo_naslov")),
        "meta_desc": re.sub(r"\s+", " ", str(out.get("meta_opis") or "")).strip()[:170],
        "searches": [str(t).strip().lower() for t in (out.get("pretrage") or []) if str(t).strip()][:8],
        "published": published,
        "updated": published,
        "sources": sources,
        "source_titles": [s.get("title", "") for s in sources],
        "author": {"vest": "Redakcija Prestonice", "analiza": "Analitički tim Prestonice", "autorski": "Uredništvo"}[kind],
        "hidden": False,
    }



def _izvor(it: dict) -> dict:
    return {"name": it["source_name"], "url": it["link"], "title": it["title"], "spektar": it["spektar"]}


def _kratak_opis(redovi: list[str], granica: int = 230) -> str:
    """Uvodna recenica ili dve iz opisa snimka, uvek zavrsene tackom."""
    if not redovi:
        return ""
    tekst = redovi[0].strip()
    if len(tekst) <= granica:
        return tekst
    delovi, sklop = re.split(r"(?<=[.!?])\s+", tekst), ""
    for d in delovi:
        if sklop and len(sklop) + len(d) + 1 > granica:
            break
        sklop = (sklop + " " + d).strip()
    if sklop:
        return sklop
    rez = tekst[:granica].rsplit(" ", 1)[0].rstrip(" ,;:-")
    return rez + "…"


def obogati_vesti(writer, state: dict, articles: list[dict], max_vesti: int = 40) -> int:
    """Snimci uz tekst (Daniel, 19.12.2026): uz svaku vest što više sadržaja direktno vezanog za nju.

    a["mediji"] = {"glavni": id ključnog momenta (vrh teksta), "ceo": id celog snimka događaja (kraj teksta),
    "dodatno": [id...], "t": kad je odlučeno, "n": koliko puta}. Vest se ponovo razmatra samo kad stigne
    snimak objavljen posle poslednje odluke, najviše četiri puta."""
    kand: dict[str, dict] = {}
    for v in state.get("videos") or []:
        if "naslov" in v and not v.get("skip") and v.get("live") != "upcoming" and v.get("published") \
                and age_hours(v["published"]) < 96 and not pravila.blokira(v):
            kand[v["id"]] = v
    for v in state.get("skupstina_snimci") or []:
        if v.get("published") and age_hours(v["published"]) < 96:
            kand.setdefault(v["id"], v)
    if not kand:
        return 0
    najnoviji = max(v["published"] for v in kand.values())
    need = [a for a in articles if a["kind"] in ("vest", "analiza") and not a.get("hidden") and age_hours(a["published"]) < 48
            and (not a.get("mediji") or (a["mediji"].get("t", "") < najnoviji and a["mediji"].get("n", 0) < 4))]
    if not need:
        return 0
    need.sort(key=lambda a: a["published"], reverse=True)
    need = need[:max_vesti]
    vids = sorted(kand.values(), key=lambda v: v["published"], reverse=True)[:70]
    ok = {v["id"] for v in vids}
    got = {str(d.get("vest", "")): d for d in writer.obogati(vids, need)}
    proveren: dict[str, bool] = {}

    def moze(i: str) -> bool:
        if not i or i not in ok:
            return False
        if i not in proveren:
            proveren[i] = fetch.video_dostupan(i)
        return proveren[i]

    t = now_utc().isoformat()
    n = 0
    for a in need:
        d = got.get(a["id"]) or {}
        pre = a.get("mediji") or {}
        ceo = d.get("ceo", "") if moze(d.get("ceo", "")) else ""
        gl = d.get("glavni", "") if moze(d.get("glavni", "")) and d.get("glavni") != ceo else ""
        dod = [x for x in dict.fromkeys(d.get("dodatno") or []) if x in ok and x not in (gl, ceo)][:3]
        m = {"glavni": gl or pre.get("glavni", ""), "ceo": ceo or pre.get("ceo", ""), "dodatno": dod or pre.get("dodatno", []),
             "t": t, "n": pre.get("n", 0) + 1}
        if m["glavni"] == m["ceo"]:
            m["glavni"] = ""
        # podaci o snimku ostaju u članku: spisak snimaka u state-u se skraćuje posle par dana
        info = dict(pre.get("info") or {})
        for i in [m["glavni"], m["ceo"], *m["dodatno"]]:
            if i in kand:
                v = kand[i]
                info[i] = {"naslov": v.get("naslov") or v.get("title", ""), "kanal": v.get("kanal", ""),
                           "published": v.get("published", ""), "zvanicno": bool(v.get("zvanicno"))}
        m["info"] = {i: x for i, x in info.items() if i in (m["glavni"], m["ceo"], *m["dodatno"])}
        a["mediji"] = m
        store.save_article(a)
        n += bool(m["glavni"] or m["ceo"] or m["dodatno"])
    log.info("Snimci uz vesti: %d od %d vesti dobilo snimke", n, len(need))
    return n


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--mock", action="store_true")
    ap.add_argument("--fixtures")
    ap.add_argument("--build-only", action="store_true")
    ap.add_argument("--max", type=int, help="najviše novih tekstova u ovom osvežavanju")
    args = ap.parse_args()

    t0 = time.time()
    cfg = config.load()
    state = store.load_state()
    articles = store.load_articles()
    live = not args.mock and bool(cfg.secrets.get("anthropic")) and not args.fixtures
    new_count = 0

    if not args.build_only:
        writer = get_writer(cfg, args.mock or bool(args.fixtures))
        images = Images(cfg, live=live)
        if live and hasattr(writer, "client"):
            images.medijske.oko = medijske.oko(writer.client, cfg.portal["model"])
        fc = state.setdefault("foto_cache", {})
        for k in [k for k, v in fc.items() if time.time() - v.get("t", 0) > 7 * 86400]:
            del fc[k]
        images.cache = fc
        # potvrđene fotografije ličnosti: samo one smeju uz vest kao "fotografija osobe"
        _lf = state.get("licnosti_foto") or {}
        for p in cfg.licnosti:
            ph = {"src": p["foto"], "credit": p.get("foto_autor", "")} if p.get("foto") else _lf.get(p["ime"])
            if ph and ph.get("src") and (p.get("foto") or ph.get("wd")):
                for k in [p["ime"]] + list(p.get("kljucne", []) or []):
                    images.known[fold(k)] = ph
        for orig, e in (state.get("licnosti_auto") or {}).items():
            if e.get("ok") and e.get("wd") and (e.get("foto") or {}).get("src"):
                images.known[fold(orig)] = e["foto"]
                images.known[fold(e.get("ime") or orig)] = e["foto"]
        images.note_used([a for a in articles if age_hours(a["published"]) < 72])
        # objave aktera sa X-a kao izvor fotografija: slika sa čovekovog naloga ne može biti drugi čovek
        images.set_xposts((state.get("x") or {}).get("posts") or [])
        # popravka fotografija: strane stock fotografije uklonjene iz arhive, fotografija
        # pogrešne osobe istog prezimena i fotografija nađena po imenu medija umesto po temi
        # dobijaju novu (isti tekst, isti link). Mesec dana unazad, najviše 60 po ciklusu,
        # pa se starije greške isprave same kroz nekoliko osvežavanja.
        _lib = {"foto/" + f["fajl"] for f in images.lib}
        _fixed = 0
        for a in sorted(articles, key=lambda x: x.get("published", ""), reverse=True):   # najnovije prvo
            if _fixed >= 60 or a.get("hidden") or age_hours(a["published"]) > 24 * 30:
                continue
            img = a.get("image") or {}
            if ((img.get("local") and img.get("src") not in _lib) or images.wrong_person(a) or images.pogresna_tema(a)
                    or images.pogresna_osoba(a) or images.pogresna_tema_pismo(a) or images.pravila.zabranjena(img)):
                a["image"] = images.choose(a, {})
                store.save_article(a)
                _fixed += 1
        if _fixed:
            log.info("Fotografije zamenjene u %d vesti", _fixed)
        # Zakon 2 (Daniel 19.12.2026): vesti iz poslednja 3 dana dobijaju fokus na lica, da ih nijedan format ne seče
        if live:
            from . import fokus as _fk
            _m = 0
            for a in articles:
                img = a.get("image") or {}
                if _m >= 40 or a.get("hidden") or not img.get("src") or "fokus" in img or age_hours(a["published"]) > 72:
                    continue
                img["fokus"] = _fk.izmeri(img, cfg.root, images.cache)
                a["image"] = img
                store.save_article(a)
                _m += 1
            if _m:
                log.info("Fokus lica izmeren za %d slika", _m)
            # Zakon 4 (Daniel 19.12.2026): objavljene slike lošeg kvaliteta se menjaju same. Vidljive vesti iz
            # poslednjih 14 dana, najnovije prvo, 40 merenja po ciklusu (svaka slika se meri jednom).
            _q = _z = 0
            for a in sorted(articles, key=lambda x: x.get("published", ""), reverse=True):
                img = a.get("image") or {}
                if _q >= 40 or a.get("hidden") or not img.get("src") or age_hours(a["published"]) > 24 * 14:
                    continue
                if "kvalitet" in img and (img["kvalitet"] is None or img["kvalitet"].get("ok", True)):
                    continue
                if "kvalitet" not in img:
                    _q += 1
                if images.los_kvalitet(a):
                    a["image"] = images.choose(a, {})
                    _z += 1
                store.save_article(a)
            if _q or _z:
                log.info("Kvalitet slika: izmereno %d, zamenjeno %d", _q, _z)
            # Prava slika događaja (Daniel 22.12.2026): današnje domaće vesti koje nose ilustraciju dobijaju fotografiju
            # sa samog događaja čim je objavi neki od njihovih izvora. Glavnu vest koju je urednik zaključao ne diramo.
            _d = 0
            for a in sorted(articles, key=lambda x: x.get("published", ""), reverse=True):
                if images.medijske.pogleda <= 5 or images.medijske.vreme <= 40 or age_hours(a["published"]) > 12:
                    break                     # deo pogleda i vremena ostaje za nove vesti u ovom osvežavanju
                if a.get("hidden") or a.get("zakljucano") or not (a.get("image") or {}).get("ilustracija"):
                    continue
                nova = images.slika_dogadjaja(a)
                if nova:
                    a["image"] = nova
                    store.save_article(a)
                    _d += 1
            if _d:
                log.info("Fotografija događaja umesto ilustracije: %d vesti", _d)
        now = now_utc()
        imena_30 = provera.imena_30_dana(articles, age_hours) if provera.rezim() != "iskljuceno" else {}

        # 0. istekle oznake i teme
        state["pins"] = {k: v for k, v in (state.get("pins") or {}).items() if parse_iso(v) > now}
        state["fokus"] = [f for f in (state.get("fokus") or []) if parse_iso(f["do"]) > now]
        fokus = [f["tema"] for f in state["fokus"]]

        # 1. Telegram komande i autorski tekstovi
        tg = Telegram(cfg)
        posts = handle_commands(tg, tg.poll(state), articles, state, store.save_article)

        # 1b. Glavnu vest koju je urednik zakačio motor više ne prepisuje; nijedna vest nema više izvora od granice (P7)
        naj_izvora = kopije.max_izvora(cfg)
        kopije.zakljucaj_glavne(state, articles, store.save_article)
        for a in articles:
            if kopije.skrati_izvore(a, naj_izvora):
                store.save_article(a)

        # 2. Inbox (autorski tekstovi kao .md fajlovi)
        inbox = cfg.root / "inbox"
        for p in sorted(inbox.glob("*.md")):
            if p.name.lower() == "readme.md":
                continue
            posts.append({"text": p.read_text(encoding="utf-8"), "photo": None, "file": p})
        posts += state.pop("autorski_red", None) or []      # tekstovi za koje je model prošli put loše odgovorio
        # autorski tekst o izborima stigao u tišini ne propada: čeka zatvaranje biračkih mesta
        if tisina.aktivna():
            ceka = [p for p in posts if tisina.razlog("", "", p["text"])
                    or tisina.razlog(p["text"].strip().split("\n")[0], p["text"][:400])]
            posts = [p for p in posts if p not in ceka]
            for p in ceka:
                if not p.get("file"):         # fajl iz inbox-a ostaje na svom mestu
                    state.setdefault("tisina_red", []).append({"text": p["text"], "photo": p.get("photo")})
                    tg.reply("Izborna tišina: tekst je sačuvan i izlazi po zatvaranju biračkih mesta.")
        else:
            posts += state.pop("tisina_red", None) or []
        for post in posts:
            out = writer.owner(post["text"])
            out = sredi_odgovor({**out, "preskoci": False} if out else None)      # autorski tekst se nikad ne preskače
            if not out:
                if not post.get("file"):      # Telegram poruka se čita samo jednom: čuva se za sledeće osvežavanje
                    if not post.get("ponovo"):
                        tg.reply("Autorski tekst još nije objavljen: model nije dobro odgovorio. Pokušavam ponovo u sledećem osvežavanju.")
                    state.setdefault("autorski_red", []).append({"text": post["text"], "photo": post.get("photo"), "ponovo": True})
                continue
            a = make_article(out, "autorski", cfg, articles, [], now.isoformat())
            a["importance"] = max(a["importance"], 8)
            a["image"] = ({"src": "foto/" + post["photo"], "credit": "Prestonica", "ilustracija": False, "local": True}
                          if post.get("photo") else images.choose(a, out))
            store.save_article(a)
            articles.append(a)
            new_count += 1
            if post.get("file"):
                done = inbox / "objavljeno"
                done.mkdir(exist_ok=True)
                shutil.move(str(post["file"]), done / post["file"].name)

        # 3. Izvori
        items = fetch.load_fixtures(args.fixtures) if args.fixtures else fetch.fetch_all(cfg.izvori, cfg.limiti["max_starost_izvora_sati"])
        # 3b. Video arhiva sa YouTube kanala (za plejere na portalu) + oznaka "uživo"
        vids = {v["id"]: v for v in state.get("videos", [])}
        for it in items + fetch.VIDEOS:
            if it.get("video_id"):
                vids.setdefault(it["video_id"], {"id": it["video_id"], "title": it["title"], "kanal": it["source_name"],
                                                 "published": it["published"], "thumb": it.get("thumb", ""), "live": "none",
                                                 "desc": it.get("summary", "")[:700], "spektar": it.get("spektar", "centar")})
        # 3c. Sopstveni snimci Prestonice (dnevnik, Skupština danas). Naš naslov i naš opis
        # se zadržavaju: ovo je naš sadržaj, ne prepričavamo ga kao tuđi.
        nas_cfg = cfg.portal.get("nas_kanal") or {}
        zamenjeni = nas_cfg.get("zamenjeni") or {}   # ponovo otpremljen naš snimak: stari se više ne uzima, ni dok je još na kanalu
        for stari in zamenjeni:
            vids.pop(stari, None)
        for nv in (fetch.fetch_nas_kanal(nas_cfg.get("youtube", "")) if not args.fixtures else []):
            if nv["id"] in zamenjeni:
                continue
            rec = vids.get(nv["id"], {})
            redovi = []
            for red in (nv.get("opis") or "").split("\n"):
                red = red.strip()
                # spisak poglavlja ("0:42 Uvod"), zaglavlja i linkovi nisu tekst vesti
                if re.match(r"^\d{1,2}:\d{2}\b", red) or red.isupper() or "http" in red:
                    if redovi:
                        break
                    continue
                if len(red) > 40:
                    redovi.append(red)
                if len(redovi) >= 4:
                    break
            rec.update({
                "id": nv["id"], "title": nv["naslov"], "naslov": nv["naslov"],
                "kanal": nas_cfg.get("naziv", "Prestonica"), "published": nv["published"],
                "thumb": nv.get("thumb", ""), "live": rec.get("live", "none"), "nas": True,
                "rubrika": rec.get("rubrika") or nas_cfg.get("rubrika", "politika"),
                "opis": rec.get("opis") or _kratak_opis(redovi),
                "tekst": rec.get("tekst") or redovi or [nv["naslov"]],
                "spektar": "centar", "skip": False,
            })
            vids[nv["id"]] = rec

        per_kanal: dict[str, int] = {}
        vlist = []
        for v in sorted(vids.values(), key=lambda v: v["published"], reverse=True):
            if v.get("nas") or per_kanal.get(v["kanal"], 0) < 8 and age_hours(v["published"]) <= 168 * 2:
                per_kanal[v["kanal"]] = per_kanal.get(v["kanal"], 0) + 1
                vlist.append(v)
        vlist = vlist[:140]
        # Svež sopstveni snimak ide na čelo liste: on je prvi na video strani i na naslovnoj
        svezi_nasi = [v for v in vlist if v.get("nas") and age_hours(v["published"]) <= 36]
        if svezi_nasi:
            vlist = svezi_nasi + [v for v in vlist if v not in svezi_nasi]
        if live and vlist:
            st = fetch.live_status([v["id"] for v in vlist[:50]])
            for v in vlist:
                if v["id"] in st:
                    v["live"] = st[v["id"]]["live"]
                    v["viewers"] = st[v["id"]]["viewers"]
        # Kratki opisi (naslov, rubrika, 2-3 rečenice) za nove snimke, u jednom pozivu
        todo_v = [v for v in vlist if "tekst" not in v and not v.get("skip")][: int(cfg.portal.get("video_opisa_po_osvezavanju", 12))]
        if todo_v and hasattr(writer, "videos"):
            got = {d.get("id"): d for d in writer.videos(todo_v)}
            for v in todo_v:
                d = got.get(v["id"])
                if not d:
                    continue
                if d.get("preskoci"):
                    v["skip"] = True
                    continue
                if "naslov" not in v:
                    v["naslov"] = sentence_case_caps(d.get("naslov", v["title"]))[:100]
                tekst = d.get("tekst") or []
                if isinstance(tekst, str):
                    tekst = [x.strip() for x in tekst.split("\n") if x.strip()]
                v.update({"opis": v.get("opis") or d.get("opis", ""), "tekst": tekst[:5],
                          "rubrika": d.get("rubrika") if d.get("rubrika") in cfg.rubrike else "politika", "oznake": d.get("oznake", [])[:6]})
            log.info("Opisano %d snimaka", sum(1 for v in todo_v if "naslov" in v))
        state["_novi_snimci"] = bool(todo_v)
        for v in vlist:
            if "naslov" in v and not v.get("slug"):
                v["slug"] = (slugify(v["naslov"], 60) + "-" + v["id"].lower().replace("_", "-")).strip("-")
        state["videos"] = vlist
        # Trajna arhiva: stranica snimka ostaje dostupna i kad snimak ispadne iz tekuće liste (inače Google šalje čitaoce na praznu stranicu)
        arh = state.setdefault("video_arhiva", {})
        for v in vlist:
            if v.get("slug") and "naslov" in v and not v.get("skip"):
                arh[v["id"]] = {k: v[k] for k in ("id", "title", "kanal", "published", "naslov", "opis", "tekst", "rubrika", "oznake", "slug", "spektar") if k in v}
        if len(arh) > 3000:
            for vid in sorted(arh, key=lambda i: arh[i].get("published", ""))[: len(arh) - 3000]:
                del arh[vid]

        seen = state.setdefault("seen", {})
        cutoff = (now - timedelta(days=5)).isoformat()
        for k in [k for k, v in seen.items() if v < cutoff]:
            del seen[k]
        fresh = [it for it in items if it["link"] not in seen and not pravila.blokira(it) and not tisina.izvor_zabranjen(it)]

        # 4. Grupisanje i rangiranje
        clusters = cluster.cluster_items(fresh)
        todo, izjave = [], []
        razvoj: dict[str, tuple[dict, list]] = {}  # postojeće vesti koje su dobile nove izvore
        for c in clusters:
            score = rank.cluster_score(c, cfg, fokus)
            existing = cluster.match_existing(c, articles, najvise_izvora=naj_izvora)
            if existing:  # već imamo vest: samo dodaj nove izvore
                have = {s["url"] for s in existing["sources"]}
                added = [it for it in c["items"] if it["link"] not in have]
                kopije.dodaj_izvore(existing, [_izvor(it) for it in added], naj_izvora)
                if added:
                    existing["novo_od_pisanja"] = existing.get("novo_od_pisanja", 0) + len(added)
                    if existing.get("kind") == "vest" and not existing.get("hidden"):
                        razvoj.setdefault(existing["id"], (existing, []))[1].extend(added)
                    existing["updated"] = now.isoformat()
                    existing["boost"] = round(min(1.6, existing.get("boost", 1.0) + 0.08 * len(added)), 2)
                    store.save_article(existing)
                for it in c["items"]:
                    seen[it["link"]] = now.isoformat()
                continue
            izjava = any(it.get("tip") == "izjava" for it in c["items"])
            if score >= float(cfg.limiti["min_skor_za_objavu"]):
                todo.append((score, c))
            elif izjava and score >= float(cfg.limiti.get("min_skor_izjava", 0.8)):
                izjave.append((score, c))  # YouTube/stranke: posebna kvota, da se čuje i šta kažu

        todo.sort(key=lambda x: -x[0])
        izjave.sort(key=lambda x: -x[0])
        pre_kvote = len(todo)
        todo = kvota.prosejaj(cfg, articles, todo)
        log.info("Kvota rubrika: %d priča čeka mesto", pre_kvote - len(todo))
        todo = todo[: max(0, int(cfg.limiti["max_novih_po_osvezavanju"]) - int(cfg.limiti.get("izjava_po_osvezavanju", 2)))] + izjave[: int(cfg.limiti.get("izjava_po_osvezavanju", 2))] + todo[max(0, int(cfg.limiti["max_novih_po_osvezavanju"]) - int(cfg.limiti.get("izjava_po_osvezavanju", 2))):]

        # vest koju je motor spojio je već plaćena, pa se i dalje broji u dnevni plafon (trošak ostaje isti)
        today = [a for a in articles if age_hours(a["published"]) < 24 and (not a.get("hidden") or a.get("spojeno_t"))]
        last_h = [a for a in today if age_hours(a["published"]) < 1]
        budget = min(args.max or int(cfg.limiti["max_novih_po_osvezavanju"]),
                     int(cfg.limiti["max_novih_dnevno"]) - len(today),
                     int(cfg.limiti.get("max_novih_po_satu", 999)) - len(last_h))
        log.info("Klastera: %d, kandidata: %d, budžet: %d", len(clusters), len(todo), budget)

        # 5. Pisanje
        errors = 0
        glavni = int(cfg.limiti.get("glavni_model_po_osvezavanju", 999))
        brzi = cfg.portal.get("model_brze_vesti") or None
        for n, (score, c) in enumerate(todo[: max(0, budget)]):
            model = None if (n < glavni or not brzi) else brzi  # najjače priče: glavni model, ostale: brzi
            texts = {}
            if live:
                for it in sorted(c["items"], key=lambda i: -i["poverenje"])[:3]:
                    if it.get("tip") != "izjava":  # YouTube i stranke: koristi se opis, ne stranica
                        texts[it["link"]] = fetch.fulltext(it["link"])
            out = sredi_odgovor(writer.news(c, texts, model))
            if out is None:  # greška API-ja ili odgovor bez naslova, uvoda ili pasusa: priča ostaje za sledeće osvežavanje
                errors += 1
                if errors >= 3 and new_count == 0:
                    log.error("Claude API ne odgovara ispravno, prekidam ovo osvežavanje")
                    break
                continue
            for it in c["items"]:
                seen[it["link"]] = now.isoformat()
            if out.get("preskoci"):
                continue
            srcs, names = [], set()
            for it in sorted(c["items"], key=lambda i: -i["poverenje"]):
                srcs.append(_izvor(it))
                names.add(it["source_name"])
            pub = now.isoformat() if live else c["latest"]
            a = make_article(out, "vest", cfg, articles, srcs[:naj_izvora], pub)
            if pravila.blokira(a) or tisina.zabranjeno(a):
                continue
            if kvota.preko(cfg, articles, a, score):
                log.info("Kvota rubrike %s je puna, preskačem: %s", a["section"], a["slug"])
                continue
            a["score_at_pub"] = score
            a["image"] = images.choose(a, out)
            if provera.rezim() != "iskljuceno":
                nalazi = provera.proveri(a, imena_30)
                if nalazi:
                    a["provera"] = nalazi
                    log.warning("Provera pre objave, %s: %s", a["slug"], "; ".join(x["opis"] for x in nalazi))
                    if provera.rezim() == "zameni" and any(x["tip"] == "slika" for x in nalazi):
                        a["image"] = images.rezerva(a)
            store.save_article(a)
            articles.append(a)
            new_count += 1

        # 5b. Priča se razvija: postojeća vest sa više novih izvora se dopunjuje (isti link, oznaka "ažurirano")
        if live:
            min_novih = int(cfg.limiti.get("azuriranje_min_novih_izvora", 3))
            kandidati = [(e, add) for e, add in razvoj.values()
                         if not e.get("zakljucano") and e.get("novo_od_pisanja", 0) >= min_novih and 1.0 <= age_hours(e["published"]) <= 24]
            kandidati.sort(key=lambda x: -x[0].get("novo_od_pisanja", 0))
            for e, add in kandidati[: int(cfg.limiti.get("azuriranja_po_osvezavanju", 3))]:
                prev = {"source_name": "Prestonica (dosadašnja verzija vesti)", "spektar": "centar", "poverenje": 1.0, "tip": "vest",
                        "title": e["headline"], "link": e.get("_url", e["slug"]), "published": e["published"],
                        "summary": e["lead"] + "\n" + "\n".join(e["body"])}
                texts = {}
                for it in sorted(add, key=lambda i: -i["poverenje"])[:2]:
                    if it.get("tip") != "izjava":
                        texts[it["link"]] = fetch.fulltext(it["link"])
                pc = {"items": [prev] + add[:5], "sources": e["sources"]}
                out = sredi_odgovor(writer.news(pc, texts))
                if not out or out.get("preskoci") or not out.get("pasusi") or pravila.blokira(out) or tisina.zabranjeno(out):
                    continue
                e["headline"] = (out.get("naslov") or e["headline"]).strip()
                e["headline"] = e["headline"][:1].upper() + e["headline"][1:]
                e["lead"] = out.get("uvod", e["lead"]).strip()
                e["body"] = paragraphs(out["pasusi"])
                e["tags"] = ([t.strip() for t in out.get("oznake", []) if t.strip()] or e.get("tags", []))[:6]
                e["updated"] = now.isoformat()
                e["prepisano"] = now.isoformat()
                e["verzija"] = e.get("verzija", 1) + 1
                e["novo_od_pisanja"] = 0
                kopije.upisi_koriscene(e, [_izvor(it) for it in add[:5]], naj_izvora)
                store.save_article(e)
                log.info("Ažurirana vest (priča se razvija): %s", e["slug"])

        # 5c. Popravka: vesti čiji je tekst sačuvan slovo po slovo pišu se ponovo iz istih izvora (isti link)
        if live:
            for e in [x for x in articles if broken_body(x.get("body")) and not x.get("hidden")][:4]:
                izv, texts = [], {}      # ne "items": to su vesti iz izvora, trebaju i koraku 5d
                for sct in e.get("sources", [])[:6]:
                    izv.append({"source_name": sct.get("name", ""), "spektar": sct.get("spektar", "centar"), "poverenje": 0.8,
                                  "tip": "vest", "title": sct.get("title", ""), "link": sct.get("url", ""),
                                  "published": e["published"], "summary": e.get("lead", "")})
                for it in izv[:3]:
                    if it["link"]:
                        texts[it["link"]] = fetch.fulltext(it["link"])
                out = writer.news({"items": izv, "sources": e.get("sources", [])}, texts) if izv else None
                body = paragraphs((out or {}).get("pasusi", []))
                if not body or broken_body(body):
                    log.warning("Popravka teksta nije uspela: %s", e["slug"])
                    continue
                e["lead"] = quotes((out.get("uvod") or e["lead"]).strip())
                e["body"] = body
                e["updated"] = now.isoformat()
                e["popravljeno"] = now.isoformat()
                store.save_article(e)
                log.info("Popravljen tekst vesti: %s", e["slug"])

        # 5c2. Duple vesti: motor ih sam spaja, a link na sakrivenu kopiju vodi na pravu vest (P5)
        try:
            spojeno = kopije.spoji(articles, state, cfg, store.save_article)
            povezano = kopije.povezi_sakrivene(articles, store.save_article)
            if spojeno or povezano:
                log.info("Duple vesti: spojeno %d, sakrivenim kopijama nađena prava vest: %d", spojeno, povezano)
        except Exception as e:
            log.warning("Spajanje duplih vesti: %s", e)

        # 5d. Praćeni tekstovi: autorski i istraživački dobijaju dodatak kad izađe
        # nova vest o istoj temi. Obične vesti ovo ne koriste, njih već dopunjuje
        # korak 5b. Autorski nacrt ne ide uživo, nego u red za odobrenje.
        if live and not tisina.aktivna():
            try:
                dozvoljene = [it for it in items if not pravila.blokira(it) and not tisina.izvor_zabranjen(it)]
                dnevnik_prati = prati.prodji(cfg, writer, articles, dozvoljene, store.save_article)
                if dnevnik_prati:
                    log.info("praćeni tekstovi: %s", dnevnik_prati)
            except Exception as e:
                log.warning("praćenje teksta palo: %s", e)

        # 6. Analize (desni centar), samo u pravom radu
        an = cfg.portal.get("analize", {})
        local_hour = now.astimezone(ZoneInfo(cfg.portal.get("vremenska_zona", "Europe/Belgrade"))).hour
        done_today = [a for a in articles if a["kind"] == "analiza" and age_hours(a["published"]) < 24]
        if live and local_hour >= int(an.get("od_sata", 8)) and len(done_today) < int(an.get("dnevno", 1)):
            analyzed = {a.get("analysis_of") for a in articles}
            cands = [a for a in articles if a["kind"] == "vest" and not a.get("hidden") and a["id"] not in analyzed and not a.get("explainer_of")
                     and a["section"] in ("politika", "ekonomija", "drustvo") and age_hours(a["published"]) < 18]
            cands.sort(key=lambda a: -rank.article_score(a, cfg, {}))
            if cands:
                base = cands[0]
                rel = [x for x in cands[1:] if set(fold(" ".join(x["tags"])).split()) & set(fold(" ".join(base["tags"])).split())]
                out = sredi_odgovor(writer.analysis(base, rel))
                if out and not out.get("preskoci") and not tisina.zabranjeno(out):
                    a = make_article(out, "analiza", cfg, articles, base["sources"][:4], now.isoformat())
                    a["analysis_of"] = base["id"]
                    a["image"] = images.choose(a, out)
                    store.save_article(a)
                    articles.append(a)
                    new_count += 1

        # 6b. Mediji pod lupom: jedna priča dnevno koju su pokrili mediji sa obe strane
        md_today = [a for a in articles if a.get("media_of") and age_hours(a["published"]) < 24]
        if live and local_hour >= int(an.get("od_sata", 8)) and len(md_today) < int(an.get("mediji_dnevno", 1)):
            done = {a.get("media_of") for a in articles}
            cands = [a for a in articles if a["kind"] == "vest" and not a.get("hidden") and a["id"] not in done
                     and age_hours(a["published"]) < 24 and len({s["name"] for s in a["sources"]}) >= 4
                     and {"vlast", "opozicija"} <= {s.get("spektar", "centar") for s in a["sources"]}]
            cands.sort(key=lambda a: -len(a["sources"]))
            if cands:
                out = sredi_odgovor(writer.media(cands[0]))
                if out and not out.get("preskoci") and not tisina.zabranjeno(out):
                    out["rubrika"] = "mediji" if "mediji" in cfg.rubrike else out.get("rubrika")
                    m = make_article(out, "analiza", cfg, articles, cands[0]["sources"][:12], now.isoformat())
                    m["media_of"] = cands[0]["id"]
                    m["image"] = images.choose(m, out)
                    store.save_article(m)
                    articles.append(m)
                    new_count += 1

        # 6c. "Šta to znači za tebe": uslužni tekstovi o vestima koje menjaju novac, rokove i svakodnevicu
        ob_today = [a for a in articles if a.get("explainer_of") and age_hours(a["published"]) < 24]
        if live and local_hour >= int(an.get("od_sata", 8)) and len(ob_today) < int(an.get("objasnjenja_dnevno", 0)):
            done = {a.get("explainer_of") for a in articles}
            kljuc = ("struj", "eps", "penzij", "plata", "plate", "porez", "cena", "cene", "cenu", "cenovn", "poskup", "pojeftin", "putarin",
                     "akciz", "gorivo", "goriva", "dizel", "benzin", "kredit", "kamat", "dinara", "evra", "subvencij", "pomoc", "dodatak",
                     "rok ", "roku", "prijav", "grejanj", "vode", "kirij", "stanarin", "javni prevoz", "gsp", "karta", "pravilnik",
                     "uplat", "isplat", "racun", "od 1 januara", "od januara")
            def usluzna(a):
                t = " " + fold(a["headline"] + " " + a["lead"]) + " "
                return sum(1 for k in kljuc if f" {k}" in t)
            cands = [a for a in articles if a["kind"] == "vest" and not a.get("hidden") and a["id"] not in done and not a.get("explainer_of")
                     and a["section"] in ("ekonomija", "drustvo", "politika") and age_hours(a["published"]) < 18 and usluzna(a) >= 2]
            cands.sort(key=lambda a: -(usluzna(a) + rank.article_score(a, cfg, {})))
            if cands:
                out = sredi_odgovor(writer.objasnjenje(cands[0]))
                if out and not out.get("preskoci") and not tisina.zabranjeno(out):
                    e = make_article(out, "vest", cfg, articles, cands[0]["sources"][:6], now.isoformat())
                    e["explainer_of"] = cands[0]["id"]
                    e["format"] = "objasnjenje"
                    e["image"] = images.choose(e, out)
                    store.save_article(e)
                    articles.append(e)
                    new_count += 1

        # 6b2. Uparivanje snimaka sa vestima (Claude odlučuje; samo kad je snimak baš o toj temi)
        if live and hasattr(writer, "link_videos"):
            vmap = {v["id"]: v for v in state.get("videos", []) if "naslov" in v and not v.get("skip") and age_hours(v["published"]) < 72}
            linked_v = {a.get("video_id") for a in articles if a.get("video_id")}
            free_v = [v for v in vmap.values() if v["id"] not in linked_v and not v.get("link_tried")][:30]
            need = [a for a in articles if a["kind"] == "vest" and not a.get("hidden") and not a.get("video_id")
                    and age_hours(a["published"]) < 48
                    and not any("youtube.com/watch" in src.get("url", "") for src in a["sources"])][:60]
            if free_v and need and (new_count > 0 or state.get("_novi_snimci")):
                pairs = writer.link_videos(free_v, need)
                by_aid = {a["id"]: a for a in need}
                for pr in pairs:
                    a, v = by_aid.get(pr.get("vest")), vmap.get(pr.get("video"))
                    if a and v and not a.get("video_id"):
                        a["video_id"] = v["id"]
                        store.save_article(a)
                log.info("Upareno %d snimaka sa vestima", len(pairs))

        # 6b2a. Video uz tekst: glavni snimak na vrh, ceo snimak događaja na kraj, dodatni snimci (Daniel, 19.12.2026)
        if live and hasattr(writer, "obogati"):
            try:
                obogati_vesti(writer, state, articles)
            except Exception as e:
                log.warning("Snimci uz vesti: %s", e)

        # 6b3. X objave: preuzimanje, ocena i povezivanje sa vestima
        if live:
            try:
                from . import xposts
                xposts.fetch(cfg, state)
                xp = (state.get("x") or {}).get("posts", [])
                todo_x = [p for p in xp if "prikazi" not in p][:40]
                if todo_x and hasattr(writer, "x_posts"):
                    arts = [a for a in articles if a["kind"] == "vest" and not a.get("hidden") and age_hours(a["published"]) < 48 and not pravila.blokira(a)]
                    arts.sort(key=lambda a: a["published"], reverse=True)
                    got = {str(d.get("id")): d for d in writer.x_posts(todo_x, arts[:80])}
                    for p in todo_x:
                        d = got.get(p["id"])
                        if d is None:
                            p["pokusaja"] = p.get("pokusaja", 0) + 1
                            if p["pokusaja"] >= 3:
                                p["prikazi"] = False
                            continue
                        p["prikazi"] = bool(d.get("prikazi"))
                        p["rubrika"] = d.get("rubrika", "")
                        p["tema"] = d.get("tema", "")
                        if d.get("vest"):
                            p["vest"] = d["vest"]
                    log.info("X: ocenjeno %d objava", len(got))
            except Exception as e:
                log.warning("X objave: %s", e)

        # 6b4. Objava na nalogu portala na X-u (najviše jedna po osvežavanju)
        if live:
            try:
                from . import komanda, objave_x
                komanda.posalji(cfg)
                objave_x.post_video(cfg, state, state.get("videos") or [])
                objave_x.run(cfg, state, [a for a in articles if not pravila.blokira(a)], t0)
            except Exception as e:
                log.warning("X objave: %s", e)

        # 6b5. Ankete čitalaca: pitanje dana, ankete redakcije, konačni rezultati
        try:
            from . import ankete
            ankete.run(cfg, state, [a for a in articles if not pravila.blokira(a)], writer, live)
        except Exception as e:
            log.warning("Ankete: %s", e)

        # 6c. Ličnosti: automatski profili za česta imena iz vesti i prave fotografije (Wikidata, Commons)
        try:
            from . import licnosti
            licnosti.run(cfg, state, [a for a in articles if not pravila.blokira(a)], writer, live)
        except Exception as e:
            log.warning("Ličnosti: %s", e)

    # 6d. Skupština: koji snimak parlament trenutno prenosi i da li je prenos u toku
    if live:
        try:
            from . import skupstina
            skupstina.osvezi(cfg, state)
        except Exception as e:
            log.warning("Skupština: %s", e)

    # 7. Sajt
    build.build(cfg, articles, state, live_widgets=not args.fixtures)
    state.setdefault("runs", []).append({"vreme": now_utc().isoformat(timespec="minutes"), "novih": new_count,
                                         "ukupno": len(articles), "sekundi": round(time.time() - t0, 1)})
    state["runs"] = state["runs"][-60:]
    store.save_state(state)
    log.info("Gotovo: %d novih, %d ukupno, %.1fs", new_count, len(articles), time.time() - t0)


if __name__ == "__main__":
    main()
