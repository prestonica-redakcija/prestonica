"""Gradi kompletan statički sajt u site/: naslovna, rubrike, članci, pretraga, RSS, sitemap."""
from __future__ import annotations

import hashlib
import json
import re
import logging
import shutil
from collections import Counter
from datetime import datetime
from email.utils import format_datetime
from pathlib import Path
from xml.sax.saxutils import escape
from zoneinfo import ZoneInfo

from jinja2 import Environment, FileSystemLoader, select_autoescape
from markupsafe import Markup
from PIL import Image

from .fokus import stil as _fokus_stil
from . import kopije, pravila, rank, teme as teme_strane, tisina, widgets
from .config import Config
from .cluster import COMMON as _COMMON
from .util import age_hours, fold, google_naslov, now_utc, broken_body, paragraphs, parse_iso, quotes, slugify, sr_date, stems

log = logging.getLogger("prestonica")
SR_MON_SHORT = ["jan", "feb", "mar", "apr", "maj", "jun", "jul", "avg", "sep", "okt", "nov", "dec"]


def _x_home(xposts: list[dict], n: int = 3) -> list[dict]:
    """Za naslovnu: najnovije objave, najviše jedna po nalogu, mediji tek ako nema drugih."""
    out, seen = [], set()
    for p in [x for x in xposts if x.get("grupa") != "mediji"] + [x for x in xposts if x.get("grupa") == "mediji"]:
        if p["x"].lower() in seen:
            continue
        seen.add(p["x"].lower())
        out.append(p)
        if len(out) >= n:
            break
    return out


def za_naslovnu(vesti: list[dict], pins: dict, sati: float) -> list[dict]:
    """Vesti iz prozora naslovne. Zakačena vest ostaje dok traje kačenje, i kad je starija (P12, Daniel 23.12.2026)."""
    return [a for a in vesti if a["id"] in pins or age_hours(a["published"]) <= sati] or vesti


def build(cfg: Config, articles: list[dict], state: dict, live_widgets: bool = True) -> Path:
    root = cfg.root
    out = root / "site"
    if out.exists():
        shutil.rmtree(out)
    (out / "vesti").mkdir(parents=True)
    tz = ZoneInfo(cfg.portal.get("vremenska_zona", "Europe/Belgrade"))
    now = datetime.now(tz)
    lic_mapa: list[str] = []
    pins = state.get("pins") or {}

    visible = [a for a in articles if not a.get("hidden")]
    for a in visible:
        a["body"] = [] if broken_body(a.get("body")) else paragraphs(a.get("body"))   # tekst uvek kao pasusi, nikad slovo po slovo
        a["lead"] = quotes(a.get("lead", ""))
        a["headline"] = quotes(a.get("headline", ""))
        a["_score"] = rank.article_score(a, cfg, pins)
        a["_url"] = f"vesti/{a['slug']}.html"
        dt = parse_iso(a["published"]).astimezone(tz)
        a["_time"] = f"{dt.day}. {SR_MON_SHORT[dt.month - 1]} {dt:%H:%M}"
        a["_date_long"] = sr_date(dt) + f" u {dt:%H:%M}"
        a["_minutes"] = max(1, round(sum(len(p.split()) for p in [a["lead"]] + a["body"]) / 200))
    # izborna tišina: stranica već objavljene vesti ostaje na svom linku, ali je nema u listama, pretrazi i feedovima
    tiho = [a for a in visible if pravila.blokira(a) or tisina.skloni_sa_naslovne(a)]
    if tiho:
        _t = {id(a) for a in tiho}
        visible = [a for a in visible if id(a) not in _t]

    # stalne ličnosti (config/licnosti.yaml) + automatski profili za česta imena iz vesti (engine/licnosti.py)
    _known = {fold(p["ime"]) for p in cfg.licnosti}
    _auto = []
    for orig, e in (state.get("licnosti_auto") or {}).items():
        if e.get("ok") and fold(e.get("ime", orig)) not in _known and fold(orig) not in _known:
            _known.add(fold(e.get("ime", orig)))
            _auto.append({"ime": e.get("ime") or orig, "uloga": e.get("uloga", ""), "oblast": e.get("oblast", "drustvo"),
                          "kljucne": list(dict.fromkeys([fold(orig), fold(e.get("ime") or orig)])), "auto": True, "_foto": e.get("foto")})
    people, match_people = _person_matcher([p for p in list(cfg.licnosti) + _auto if not pravila.blokira(p)])
    for a in visible:
        a["_people"] = match_people(a)

    by_score = sorted(visible, key=lambda a: -a["_score"])
    by_date = sorted(visible, key=lambda a: a["published"], reverse=True)
    # stalne strane po temama: tema bez nijednog teksta nema stranu, pa nema ni linka ka njoj
    stalne = []
    for t in teme_strane.ucitaj(cfg):
        t["items"] = [a for a in by_date if teme_strane.pripada(t, a) and not teme_strane.sklonjeno_u_tisini(a)]
        if t["items"]:
            stalne.append(t)
            for a in t["items"]:
                a.setdefault("_teme", []).append({"naziv": t["naziv"], "url": t["url"]})
    window = float(cfg.limiti.get("dana_na_naslovnoj", 2)) * 24
    recent = za_naslovnu(by_score, pins, window)

    # --- naslovna ---
    used: set[str] = set()
    news_first = [a for a in recent if a["kind"] == "vest" or a["id"] in pins]
    max_h = float(cfg.limiti.get("naslovna_max_sati", 8))
    svez = lambda a: age_hours(a.get("prepisano") or a["published"])  # noqa: E731
    hot = [a for a in news_first if svez(a) <= max_h or a["id"] in pins] or news_first
    hero = hot[0] if hot else (recent[0] if recent else None)
    if hero:
        used.add(hero["id"])
    top = []
    for a in [x for x in hot if x["kind"] == "vest"] + recent:
        if a["id"] not in used and a["kind"] == "vest" and len(top) < 4:
            top.append(a)
            used.add(a["id"])
    sections = []
    for key, meta in cfg.rubrike.items():
        items = [a for a in recent if a["section"] == key and a["id"] not in used and a["kind"] == "vest"][: int(meta.get("na_naslovnoj", 4))]
        if items:
            used.update(a["id"] for a in items)
            sections.append({"key": key, "meta": meta, "lead": items[0], "rest": items[1:]})
    opinion = [a for a in by_date if a["kind"] in ("analiza", "autorski")][:3]
    tag_counter: Counter = Counter()
    for a in visible:
        if age_hours(a["published"]) < 36:
            for t in a.get("tags", []):
                tag_counter[t] += 1 + a["_score"]
    teme = [t for t, _ in tag_counter.most_common(12)]

    w = {"kurs": widgets.kurs() if live_widgets else [], "vreme": widgets.vreme() if live_widgets else None, "gorivo": widgets.gorivo() if live_widgets else None,
         "trzista": widgets.trzista() if live_widgets else [], "fudbal": widgets.fudbal() if live_widgets else []}
    zamenjeni = (cfg.portal.get("nas_kanal") or {}).get("zamenjeni") or {}   # ponovo otpremljen naš snimak: stari ID -> novi
    videos = [dict(v) for v in (state.get("videos") or []) if not v.get("skip") and v.get("live") != "upcoming" and not pravila.blokira(v)
              and not tisina.snimak_zabranjen(v) and v["id"] not in zamenjeni]
    if any("naslov" in v for v in videos):
        videos = [v for v in videos if "naslov" in v]
    today_d = now.date()
    for v in videos:
        dt = parse_iso(v["published"]).astimezone(tz)
        v["_time"] = f"{dt.day}. {SR_MON_SHORT[dt.month - 1]} {dt:%H:%M}"
        dd = (today_d - dt.date()).days
        v["_dan"] = "Danas" if dd == 0 else "Juče" if dd == 1 else sr_date(dt)
        v["_h"] = v.get("naslov") or v["title"]
        v["_st"] = stems(" ".join([v["_h"], v["title"], " ".join(v.get("oznake", []))]))
        v["_article"] = None
        v["_url"] = "video/" + (v.get("slug") or (slugify(v["_h"], 60) + "-" + v["id"].lower().replace("_", "-"))) + ".html"
    live_now = [v for v in videos if v.get("live") == "live"]

    # Povezivanje: svaka vest dobija snimak na istu temu (i snimak dobija link na vest)
    by_id = {v["id"]: v for v in videos}
    best_for_video: dict[str, float] = {}
    for a in visible:
        own = next((src["url"].split("v=")[1][:11] for src in a["sources"] if "youtube.com/watch?v=" in src.get("url", "")), None)
        vid_id = a.get("video_id") or own
        vid_id = zamenjeni.get(vid_id, vid_id)
        a["_video"] = None
        if vid_id:
            a["_video"] = by_id.get(vid_id) or {"id": vid_id, "_h": a["headline"], "live": "none",
                                                "kanal": next((x["name"] for x in a["sources"] if vid_id in x.get("url", "")), "")}
        score = 9.0 if a.get("video_id") else 5.0
        v = a["_video"]
        if v and v.get("id") in by_id and score > best_for_video.get(v["id"], 0) and a["kind"] == "vest":
            best_for_video[v["id"]] = score
            by_id[v["id"]]["_article"] = a["_url"]

    # Snimci uz tekst: glavni (vrh, umesto fotografije), ceo događaj (kraj teksta), dodatni (Daniel, 19.12.2026)
    def _snimak(i: str, info: dict) -> dict | None:
        if not i:
            return None
        i = zamenjeni.get(i, i)
        v = by_id.get(i)
        if v is None:
            z = next((x for x in (state.get("skupstina_snimci") or []) if x["id"] == i), None) \
                or (state.get("video_arhiva") or {}).get(i) or (dict(info[i], id=i) if i in info else None)
            if not z or pravila.blokira(z):
                return None
            dt = parse_iso(z["published"]).astimezone(tz) if z.get("published") else None
            v = dict(z, _h=z.get("naslov") or z.get("title") or "", live="none",
                     _time=f"{dt.day}. {SR_MON_SHORT[dt.month - 1]} {dt:%H:%M}" if dt else "")
            by_id[i] = v
        return v
    for a in visible:
        m = a.get("mediji") or {}
        inf = m.get("info") or {}
        gl, ceo = _snimak(m.get("glavni", ""), inf), _snimak(m.get("ceo", ""), inf)
        dod = [x for x in (_snimak(i, inf) for i in m.get("dodatno") or []) if x]
        a["_mediji"] = {"glavni": gl, "ceo": ceo, "dodatno": dod} if (gl or ceo or dod) else None
        if a["_mediji"] and a.get("_video") and a["_video"].get("id") in {x["id"] for x in [gl, ceo, *dod] if x}:
            a["_video"] = None   # isti snimak se ne prikazuje dvaput u istom tekstu

    # --- X objave (samo one koje je Claude ocenio kao javno značajne) ---
    xgrupe = (cfg.portal.get("x") or {}).get("grupe", {})
    from .xposts import excluded as _x_excluded
    _xskip = _x_excluded()
    _xprof = (state.get("x") or {}).get("profil", {})
    xposts = [dict(p) for p in (state.get("x") or {}).get("posts", []) if p.get("prikazi") and p["x"].lower() not in _xskip and not pravila.blokira(p)
              and not tisina.objava_zabranjena(p)]
    xposts.sort(key=lambda p: p["published"], reverse=True)
    for p in xposts:
        p["img"] = (_xprof.get(p["x"].lower()) or {}).get("img", "")
        p["_time"] = parse_iso(p["published"]).astimezone(tz).strftime("%H:%M")
        p["_grupa"] = xgrupe.get(p.get("grupa", ""), "")
    x_by_art: dict[str, list] = {}
    for p in xposts:
        if p.get("vest"):
            x_by_art.setdefault(p["vest"], []).append(p)
    for a in visible:
        a["_x"] = x_by_art.get(a["id"], [])[:3]

    env = Environment(loader=FileSystemLoader(root / "templates"), autoescape=select_autoescape(["html", "xml"]))
    env.filters["img"] = lambda a, root_rel, size="m": _img_url(a, root_rel, size)
    # Zakon 2 (Daniel 19.12.2026): glava se ne seče ni u jednom formatu: object-position na lica (engine/fokus.py)
    env.filters["srcset"] = _img_srcset
    env.filters["fokus"] = lambda a: Markup(_fokus_stil(a))
    env.filters["xtext"] = _xtext
    css = (root / "static" / "style.css").read_text(encoding="utf-8") + _section_css(cfg)
    js = (root / "static" / "app.js").read_text(encoding="utf-8")
    # Stil i skripta idu u zajedničke fajlove (jednom po sajtu, keširani u pregledaču), a ne u svaku stranicu:
    # tako sajt ostaje daleko ispod granice od 1 GB za GitHub Pages i postavlja se brzo.
    (out / "static").mkdir(parents=True, exist_ok=True)
    css_h = hashlib.md5(css.encode("utf-8")).hexdigest()[:10]
    js_h = hashlib.md5(js.encode("utf-8")).hexdigest()[:10]
    (out / "static" / f"style.{css_h}.css").write_text(css, encoding="utf-8")
    (out / "static" / f"app.{js_h}.js").write_text(js, encoding="utf-8")
    css_href, js_src = f"static/style.{css_h}.css", f"static/app.{js_h}.js"
    ik = (root / "static" / "ikone.svg").read_text(encoding="utf-8")
    ik_h = hashlib.md5(ik.encode("utf-8")).hexdigest()[:10]
    (out / "static" / f"ikone.{ik_h}.svg").write_text(ik, encoding="utf-8")
    ikone_href = f"static/ikone.{ik_h}.svg"
    from . import brojke as _brojke
    try:
        brj = _brojke.izracunaj(cfg)
        _brojke.upisi(out, brj)
    except Exception as e:  # brojke nikad ne smeju da obore izgradnju
        log.warning("brojke.json nije napravljen: %s", e)
        brj = {}
    base_ctx = {
        "brojke": brj,
        "portal": cfg.portal, "rubrike": cfg.rubrike, "css_href": css_href, "js_src": js_src, "ikone_href": ikone_href, "now": now,
        "today": sr_date(now, True), "w": w, "updated": now.strftime("%H:%M"),
        "newsletter": (cfg.portal.get("newsletter") or {}).get("akcija_url", ""),
        "ticker": [a for a in by_date if a["kind"] == "vest"][:6], "domain": cfg.portal.get("domen", ""),
        "has_people": bool(people), "live_now": live_now, "has_videos": bool(videos), "has_x": bool(xposts),
        "sk_live": tisina.skupstina_prikaz(state.get("skupstina") or {}).get("live") == "live"
                   and not tisina.skupstina_prikaz(state.get("skupstina") or {}).get("nedostupan"),
    }

    # --- ankete čitalaca ---
    ac = cfg.portal.get("ankete") or {}
    api = str(ac.get("api_url", "")).rstrip("/") if ac.get("ukljuceno") else ""
    polls = sorted((dict(p) for p in state.get("ankete", []) if not pravila.blokira(p)), key=lambda p: p["start"], reverse=True)
    for p in polls:
        p["_otvorena"] = parse_iso(p["kraj"]) > now_utc()
        p["_dan"] = sr_date(parse_iso(p["start"]).astimezone(tz), False)
        if p.get("rezultat"):
            tot = sum(p["rezultat"]) or 1
            p["_pct"] = [round(100 * n / tot) for n in p["rezultat"]]
            p["_ukupno"] = sum(p["rezultat"])
    if tisina.aktivna():     # ni otvorene ankete ni njihovi rezultati u izbornoj tišini
        polls = []
    poll_now = next((p for p in polls if p["_otvorena"]), None) if api else None
    base_ctx["anketa"] = poll_now
    base_ctx["ankete_api"] = api
    base_ctx["has_polls"] = bool(api and polls)
    from . import anonimno
    anon = anonimno.ucitaj()
    base_ctx["has_anon"] = bool(anon)
    # Obećanja pod lupom (Daniel 28.12.2026): obećanja predsednika i veliki projekti, podaci u config/obecanja.yaml
    from . import obecanja as _ob
    ob = _ob.ucitaj()
    base_ctx["has_obecanja"] = bool(ob) and not tisina.aktivna()     # obećanja kandidata: u izbornoj tišini ni u meniju ni u podnožju
    from . import pretraga_skupstine as _ps
    base_ctx["has_sk_pretraga"] = bool(_ps.ucitaj(root)[0])
    from . import kraj as _kraj
    base_ctx["has_kraj"] = _kraj.ispravno(root)
    base_ctx["kraj_traka"] = base_ctx["has_kraj"] and _kraj.traka(now.date().isoformat()) and not tisina.aktivna()

    def render(tpl: str, path: str, **ctx):
        depth = path.count("/")
        html = env.get_template(tpl).render(**base_ctx, root=ctx.pop("root", "../" * depth), page_path=path, **ctx)
        (out / path).write_text(html, encoding="utf-8")

    # Skupština: izbor vesti, objava i snimaka; na dan sednice ide i na vrh naslovne
    from . import skupstina as _sk
    _ski = _sk.izbor(by_date, xposts, videos)
    _sks = tisina.skupstina_prikaz(state.get("skupstina") or {})
    _sk_dan = (bool(_sks.get("yt")) and not _sks.get("nedostupan")
               and (_sks.get("live") == "live"
                    or (bool(_sks.get("uzivo_t")) and age_hours(_sks["uzivo_t"]) < 12)))
    # Naš snimak ide u sopstveni blok na naslovnoj, pa se ne ponavlja u mreži ispod
    nas_video = next((v for v in videos if v.get("nas") and age_hours(v["published"]) < 48), None)
    ostali_v = [v for v in videos if v is not nas_video]
    render("index.html", "index.html", hero=hero, top=top, sections=sections, opinion=opinion,
           latest=by_date[:12], teme=teme, stalne=stalne, active="naslovna", title=None, videos=ostali_v[:4],
           nas_video=nas_video, xnaslovna=_x_home(xposts),
           sk=_sks, sk_dan=_sk_dan, sk_vesti=[a for a in _ski["vesti"] if age_hours(a["published"]) < 30][:5], sk_snimci=_ski["snimci"][:3])
    if videos:
        days: list[tuple[str, list]] = []
        for v in videos[1:]:
            if not days or days[-1][0] != v["_dan"]:
                days.append((v["_dan"], []))
            days[-1][1].append(v)
        render("video.html", "video.html", lead=videos[0], days=days, active="video", title="Video",
               vrubrike=[k for k in cfg.rubrike if any(v.get("rubrika") == k for v in videos)])

    (out / "video").mkdir(exist_ok=True)
    art_by_url = {a["_url"]: a for a in visible}
    # stariji snimci iz trajne arhive: nisu u listama, ali njihova stranica ostaje živa
    _tekuci = {v["id"] for v in videos}
    stari = []
    _arhiva = state.get("video_arhiva") or {}
    for rec in _arhiva.values():
        if rec.get("id") in zamenjeni:   # stara adresa ostaje živa i vodi na novi snimak
            n = next((v for v in videos if v["id"] == zamenjeni[rec["id"]]), None) or _arhiva.get(zamenjeni[rec["id"]]) or {}
            if n.get("slug") and rec.get("slug") and n["slug"] != rec["slug"]:
                (out / "video" / f"{rec['slug']}.html").write_text(
                    env.get_template("preusmerenje.html").render(
                        a={"headline": n.get("naslov") or n.get("title", ""), "lead": n.get("opis", ""), "_url": f"video/{n['slug']}.html"},
                        cilj=n["slug"] + ".html", portal=cfg.portal, domain=cfg.portal.get("domen", "")), encoding="utf-8")
            continue
        if rec.get("id") in _tekuci or not rec.get("slug") or rec.get("skip") or pravila.blokira(rec):
            continue
        v = dict(rec)
        dt = parse_iso(v["published"]).astimezone(tz)
        v.update({"_time": f"{dt.day}. {SR_MON_SHORT[dt.month - 1]} {dt:%H:%M}", "_dan": sr_date(dt), "_h": v.get("naslov") or v["title"],
                  "_article": None, "_url": "video/" + v["slug"] + ".html", "live": "none"})
        stari.append(v)
    for v in stari:
        more = [x for x in videos if x.get("rubrika") == v.get("rubrika")][:6]
        more += [x for x in videos if x not in more][: 6 - len(more)]
        render("video_page.html", v["_url"], v=v, more=more, art=None, active="video", title=v["_h"])
    for v in videos:
        more = [x for x in videos if x is not v and x.get("rubrika") == v.get("rubrika")][:6]
        more += [x for x in videos if x is not v and x not in more][: 6 - len(more)]
        render("video_page.html", v["_url"], v=v, more=more, art=art_by_url.get(v["_article"]), active="video", title=v["_h"])

    for key, meta in cfg.rubrike.items():
        items = [a for a in by_date if a["section"] == key][:48]
        lead = max((a for a in items if age_hours(a["published"]) < 30), key=lambda a: a["_score"], default=items[0] if items else None)
        render("section.html", f"{key}.html", key=key, meta=meta, lead=lead, items=[a for a in items if a is not lead],
               active=key, title=meta.get("seo") or meta["naziv"], latest=by_date[:8])

    # Beograd: sve vesti iz grada i opština na jednom mestu (stranica za pretrage "Beograd vesti", "Beograd danas")
    _bgc = cfg.portal.get("beograd") or {}
    bg_kljuc = [fold(k) for k in _bgc.get("kljucne", [])]
    bg_grad = [k for k in bg_kljuc if k.startswith("beograd")]          # sama reč Beograd
    bg_lok = [k for k in bg_kljuc if k not in bg_grad]                   # delovi grada, GSP, gradska vlast: uvek lokalno
    bg_drz = [fold(k) for k in _bgc.get("drzavno", [])]                  # državna i diplomatska tema koja se samo dešava u Beogradu
    if bg_kljuc:
        def _bg(a):
            # samo naslov i uvod: "Beograd" u mestima ima skoro svaka državna vest
            t = " " + fold(a["headline"] + " " + a["lead"]) + " "
            if any(f" {k}" in t for k in bg_lok):
                return True
            return any(f" {k}" in t for k in bg_grad) and not any(f" {k}" in t for k in bg_drz)
        bg = [a for a in by_date if _bg(a)][:60]
        if bg:
            lead_bg = max((a for a in bg if age_hours(a["published"]) < 30), key=lambda a: a["_score"], default=bg[0])
            render("section.html", "beograd.html", key="beograd", meta={"naziv": "Beograd", "boja": "#0d1730",
                   "uvod": (cfg.portal.get("beograd") or {}).get("uvod", "")}, lead=lead_bg, items=[a for a in bg if a is not lead_bg],
                   active="beograd", title=(cfg.portal.get("beograd") or {}).get("seo", "Beograd vesti danas"), latest=by_date[:8])

    for t in stalne:
        lead_t = max((a for a in t["items"] if age_hours(a["published"]) < 30), key=lambda a: a["_score"], default=t["items"][0])
        render("tema.html", t["url"], t=t, lead=lead_t, dani=[(sr_date(d), v) for d, v in teme_strane.hronologija([a for a in t["items"] if a is not lead_t], tz)],
               ld=[{"@type": "ListItem", "position": i + 1, "url": f"https://{cfg.portal.get('domen')}/{a['_url']}", "name": a["headline"]} for i, a in enumerate(t["items"][:20])],
               ostale=[x for x in stalne if x is not t], active="tema", title=t["seo"], latest=by_date[:8])

    an = [a for a in by_date if a["kind"] in ("analiza", "autorski")][:48]
    render("section.html", "analize.html", key="analiza", meta={"naziv": "Analize i stavovi", "boja": "#b98a1e"},
           lead=an[0] if an else None, items=an[1:], active="analize", title="Analize", latest=by_date[:8])
    render("list.html", "najnovije.html", items=by_date[:120], active="najnovije", title="Najnovije vesti")
    if xposts:
        art_by_id = {a["id"]: a for a in visible}
        for p in xposts:
            p["_art"] = art_by_id.get(p.get("vest", ""))
        render("x.html", "mreze.html", posts=xposts[:150], active="mreze", title="Na mrežama",
               xgrupe=[(k, v) for k, v in xgrupe.items() if any(p.get("grupa") == k for p in xposts)])
    # Skupština: prenos uživo, razgovor čitalaca i sve o parlamentu na jednom mestu
    # Kada prenos Skupštine nije dostupan, glavni plejer preuzima naš snimak sednice
    _sk_nas = _ski["nasi"][0] if _ski["nasi"] else None
    # Videoteka Skupštine: svi snimci od 1. novembra (Skupština briše svoje prenose, ovo je trajan zapis)
    from . import videoteka as _vt
    _vtk = _vt.sastavi(root, state, tz, pravila.blokira)
    _skd = ""
    if _sks.get("objavljen"):
        try:
            _o = parse_iso(_sks["objavljen"]).astimezone(tz)
            _skd = f"{_o.day}. {_vt._MESECI_G[_o.month - 1]} u {_o:%H:%M}"
        except Exception:
            _skd = ""
    render("skupstina.html", "skupstina.html", sk=_sks, sk_datum=_skd, sk_vesti=_ski["vesti"][:40], sk_objave=_ski["objave"][:30],
           sk_nasi=_ski["nasi"][:9], sk_nas=_sk_nas, sk_vteka=[] if tisina.aktivna() else _vtk[:6],   # u tišini videoteka ostaje samo na svom linku
           sk_vteka_n=len(_vtk),
           sk_snimci=_ski["snimci"][:12], active="skupstina", title="Skupština uživo", kom=cfg.portal.get("komentari") or {})
    if _vtk:
        render("skupstina-videoteka.html", "skupstina-videoteka.html", vt=_vt.strana(_vtk), active="skupstina", title="Videoteka Skupštine")
    if ob:
        shutil.copyfile(root / "static" / _ob.FOTO, out / "static" / _ob.FOTO)
        render("obecanja.html", "obecanja.html", ob=ob, ob_foto=_ob.FOTO, active="obecanja", title="Obećanja pod lupom",
               tisina=tisina.aktivna())
    # Pretraga izgovorenog u Skupštini: greška u njoj ne sme da obori izgradnju portala
    try:
        _ps.napravi(render, out, root)
    except Exception as e:
        log.warning("skupstina-pretraga.html nije napravljena: %s", e)
    if api and polls:
        render("ankete.html", "ankete.html", polls=polls[:120], active="ankete", title="Ankete čitalaca")
    (out / "ankete.json").write_text(json.dumps([{"id": p["id"], "opcije": len(p["opcije"]), "kraj": p["kraj"]} for p in polls[:60]],
                                                separators=(",", ":")), encoding="utf-8")
    if anon:
        anonimno.slike(out, anon)
        render("anonimno.html", "anonimno.html", items=anon[:200], active="anonimno", title="Anonimno", noindex=True)
    # Kalkulator poreza: greška u njemu ne sme da obori izgradnju portala
    from . import porez as _porez
    try:
        _porez.napravi(render, out, root)
    except Exception as e:
        log.warning("porez.html nije napravljen: %s", e)
    # Kako je glasao tvoj kraj: greška u podacima ne sme da obori izgradnju portala
    try:
        _kraj.napravi(render, out, root, by_score)
    except Exception as e:
        log.warning("kraj.html nije napravljen: %s", e)
    # Prestonica UŽIVO: neprekidni prenos vesti u pregledaču, sastavljen iz naših vesti (bez videa i bez troška po gledanju)
    uz = uzivo_podaci(by_date, cfg.rubrike, state, tz)
    (out / "uzivo.json").write_text(json.dumps(uz, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    render("uzivo.html", "uzivo.html", uz=uz, active="uzivo", title="Prestonica uživo")
    render("search.html", "pretraga.html", active="pretraga", title="Pretraga", teme=teme)
    render("page.html", "o-nama.html", page="o-nama", active="", title="O nama")
    render("page.html", "impresum.html", page="impresum", active="", title="Impresum", imp=cfg.portal.get("impresum", {}))
    render("page.html", "privatnost.html", page="privatnost", active="", title="Politika privatnosti", imp=cfg.portal.get("impresum", {}))
    # 404 se prikazuje na bilo kojoj dubini adrese, pa svi linkovi na njoj moraju da budu apsolutni
    render("page.html", "404.html", page="404", active="", title="Stranica nije pronađena", root="/")

    # --- ličnosti ---
    if people:
        cards = []
        for p in people:
            items = [a for a in by_date if any(x["slug"] == p["slug"] for x in a["_people"])]
            recent_n = sum(1 for a in items if age_hours(a["published"]) < 24 * 7)
            p_img = p.get("_foto") if p.get("auto") else (state.get("licnosti_foto") or {}).get(p["ime"])
            if p.get("foto"):   # fotografija koju redakcija sama upiše u config/licnosti.yaml (adresa slike na koju imamo pravo)
                p_img = {"src": p["foto"], "credit": p.get("foto_autor", "")}
            if not (p_img and p_img.get("src")) and p.get("x"):
                xi = ((state.get("x") or {}).get("profil") or {}).get(str(p["x"]).lstrip("@").lower(), {}).get("img")
                p_img = {"src": xi, "credit": "Slika profila sa mreže X"} if xi else None
            if not (p_img and p_img.get("src")):
                p_img = None
            p["_ini"] = "".join(w[0] for w in p["ime"].replace("-", " ").split() if w[:1].isalpha())[:1] + (p["ime"].split()[-1][:1] if len(p["ime"].split()) > 1 else "")
            if p.get("auto") and not items:
                continue
            cards.append({**p, "n": len(items), "n7": recent_n, "last": items[0] if items else None, "img": p_img})
            px = [x for x in xposts if p.get("x") and x["x"].lower() == str(p["x"]).lstrip("@").lower()][:6]
            if len(items) >= 5:   # u mapu sajta idu samo ličnosti sa dovoljno tekstova; tanke strane Google-u ne nudimo
                lic_mapa.append(f"{p['slug']}.html")
            render("person.html", f"{p['slug']}.html", p={**p, "img": p_img}, items=items[:80], xposts=px, active="licnosti", title=p["ime"])
        cards.sort(key=lambda c: (bool(c.get("auto")), -c["n7"], -c["n"]))
        lim = int((cfg.portal.get("licnosti_auto") or {}).get("najvise_na_stranici", 120))
        cards = [c for c in cards if not c.get("auto")] + [c for c in cards if c.get("auto")][:lim]
        cards.sort(key=lambda c: (-c["n7"], -c["n"]))
        obl = {"politika": "Politika", "svet": "Svet", "ekonomija": "Ekonomija", "drustvo": "Društvo", "hronika": "Hronika", "sport": "Sport", "kultura": "Kultura"}
        for c in cards:
            c["_obl"] = c.get("oblast") or "politika"
        render("persons.html", "licnosti.html", cards=cards, active="licnosti", title="Ličnosti",
               oblasti=[(k, v) for k, v in obl.items() if any(c["_obl"] == k for c in cards)])

    # kartice za deljenje (og:image 1200 x 630 na našem domenu): pregled linka na X-u i drugim mrežama nikad sivo
    try:
        from . import drustvene
        drustvene.build_cards(cfg, visible + tiho, out)
    except Exception as e:
        log.warning("Kartice za deljenje: %s", e)

    # Povezane vesti: oznake i vreme se računaju jednom po članku (ranije za svaki par, pa je izgradnja trajala 14 minuta)
    import heapq
    _tagset = {id(x): frozenset(fold(" ".join(x.get("tags", []))).split()) for x in visible}
    _negts = {id(x): -parse_iso(x["published"]).timestamp() for x in visible}
    for a in visible:
        tags = _tagset[id(a)]
        sec = a["section"]
        rel = heapq.nsmallest(4, (x for x in visible if x is not a),
                              key=lambda x: (-len(tags & _tagset[id(x)]), x["section"] != sec, _negts[id(x)]))
        render("article.html", a["_url"], a=a, related=rel, active=a["section"], title=google_naslov(a), vid=a.get("_video"))
    for a in tiho:
        a["_people"], a["_x"], a["_video"], a["_mediji"] = [], [], None, None
        render("article.html", a["_url"], a=a, related=[], active=a["section"], title=a["headline"], vid=None, noindex=pravila.blokira(a))

    # Sakrivene kopije: stari link (Instagram, X, Google) vodi na pravu vest umesto na stranicu 404
    _svi = {a["id"]: a for a in articles}
    _javni = {id(a) for a in visible + tiho if not pravila.blokira(a)}   # i vest sklonjena u izbornoj tišini ima svoju stranicu
    n_pre = 0
    for a in articles:
        if not a.get("hidden") or not a.get("spojeno_u") or (out / "vesti" / f"{a['slug']}.html").exists():
            continue
        prava = kopije.odrediste(a, _svi)
        if prava is not None and id(prava) in _javni:
            (out / "vesti" / f"{a['slug']}.html").write_text(
                env.get_template("preusmerenje.html").render(a=prava, cilj=prava["slug"] + ".html", portal=cfg.portal,
                                                             domain=cfg.portal.get("domen", "")), encoding="utf-8")
            n_pre += 1
    log.info("Preusmerenja sa sakrivenih kopija: %d", n_pre)

    # --- slike iz arhive (dve veličine) ---
    _copy_photos(root, out, visible + tiho)

    # --- indeks za pretragu ---
    idx = [{
        "u": a["_url"], "t": a["headline"], "l": a["lead"], "b": " ".join(a["body"])[:900], "s": a["section"],
        "k": a["kind"], "g": a.get("tags", []), "p": sorted(set(a.get("people", [])) | {x["ime"] for x in a.get("_people", [])}), "src": sorted({s["name"] for s in a["sources"]}),
        "d": a["published"], "i": _img_url(a, "", "s"),
    } for a in by_date] + [{
        "u": v["_url"], "t": v["_h"], "l": v.get("opis", ""), "b": " ".join(v.get("tekst", []))[:600], "s": v.get("rubrika", "politika"),
        "k": "video", "g": v.get("oznake", []), "p": [], "src": [v["kanal"]], "d": v["published"],
        "i": f"https://i.ytimg.com/vi/{v['id']}/mqdefault.jpg",
    } for v in videos if v.get("naslov")]
    (out / "search.json").write_text(json.dumps(idx, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    try:  # mali indeks za AI odgovore na Instagram poruke (cloudflare/dm-worker.js): poslednja 3 dana + autorski i analize 30 dana
        _asistent_indeks(out, idx)
    except Exception as e:
        log.warning("asistent-indeks.json nije napravljen: %s", e)
    try:
        _mreze_json(cfg, out, by_date, videos, state)
    except Exception as e:  # pregled mreža nikad ne sme da obori izgradnju sajta
        log.warning("mreze.json nije napravljen: %s", e)
    try:
        _sada_json(cfg, out, by_date, videos, xposts, state, tz)
    except Exception as e:  # živa traka nikad ne sme da obori izgradnju sajta
        log.warning("sada.json nije napravljen: %s", e)

    _feeds(cfg, out, by_date, [v["_url"] for v in videos] + [v["_url"] for v in stari],
           lic_mapa, {t["url"]: t["items"][0]["published"] for t in stalne})
    _produkcija(cfg, out, by_date, state)
    if cfg.portal.get("domen"):
        (out / "CNAME").write_text(cfg.portal["domen"] + "\n")
    (out / ".nojekyll").write_text("")
    _indexnow_spisak(cfg, out, visible)
    log.info("Sajt izgrađen: %d članaka", len(visible))
    return out


def uzivo_podaci(arts: list[dict], rubrike: dict, state: dict, tz, n: int = 30) -> dict:
    """Podaci za stranicu Prestonica UŽIVO (uzivo.html i uzivo.json): najnovije vesti sa naslovom,
    uvodom, rubrikom, izvorima i fotografijom sa potpisom, plus stanje prenosa Skupštine.
    Ništa se ne prepisuje i ne skraćuje: naslov i uvod idu od reči do reči."""
    sk = tisina.skupstina_prikaz(state.get("skupstina") or {})
    items = []
    for a in sorted(arts, key=lambda x: x["published"], reverse=True):
        if a.get("hidden") or not a.get("headline"):
            continue
        img = a.get("image") or {}
        dt = parse_iso(a["published"]).astimezone(tz)
        items.append({
            "u": a.get("_url") or f"vesti/{a['slug']}.html", "t": a["headline"], "l": a.get("lead", ""),
            "d": a["published"], "h": dt.strftime("%H:%M"), "s": a.get("section", "politika"), "k": a.get("kind", "vest"),
            "src": list(dict.fromkeys(s["name"] for s in a.get("sources") or [] if s.get("name")))[:4],
            "i": _img_url(a, "", "m") if img.get("src") else "", "c": img.get("credit", "") if img.get("src") else "",
            "il": bool(img.get("ilustracija")),
        })
        if len(items) >= n:
            break
    return {
        "gen": now_utc().isoformat(timespec="seconds"),
        "rub": {k: v.get("naziv", k) for k, v in rubrike.items()},
        "sk": {"live": bool(sk.get("yt")) and sk.get("live") == "live" and not sk.get("nedostupan"), "yt": sk.get("yt", ""),
               "naslov": sk.get("naslov", ""), "nedostupan": bool(sk.get("nedostupan"))},
        "items": items,
    }


def _person_matcher(licnosti: list[dict]):
    """Prepoznaje osobu po prezimenu u svim padežima (Vučić, Vučića, Vučiću), ali ne po dužim prezimenima (Vučićević)."""
    from .util import slugify
    people = []
    for p in licnosti:
        keys = [fold(k) for k in p.get("kljucne", [])] or [fold(p["ime"].split()[-1])]
        people.append({**p, "slug": "licnost-" + slugify(p["ime"]), "_keys": keys})

    def match(a: dict) -> list[dict]:
        words = fold(" ".join([a["headline"], a["lead"], " ".join(a["body"]), " ".join(a.get("people", []))])).split()
        text = " " + " ".join(words) + " "
        hits = []
        for p in people:
            for k in p["_keys"]:
                if " " in k:
                    ok = f" {k}" in text
                else:
                    ok = any(w.startswith(k) and len(w) <= len(k) + 3 for w in words)
                if ok:
                    hits.append(p)
                    break
        return hits

    return people, match


def _xtext(text: str):
    """Tekst objave sa X-a: linkovi, @nalozi i #teme kao linkovi; sve ostalo escapeovano."""
    import html as _h
    import re
    from markupsafe import Markup
    out = []
    for tok in re.split(r"(https?://\S+|@\w{1,15}|#\w+)", text or ""):
        if not tok:
            continue
        if tok.startswith("http"):
            out.append(f'<a href="{_h.escape(tok)}" target="_blank" rel="noopener nofollow" class="xc-link">link</a>')
        elif tok.startswith("@") and len(tok) > 1:
            out.append(f'<a href="https://x.com/{_h.escape(tok[1:])}" target="_blank" rel="noopener nofollow">{_h.escape(tok)}</a>')
        elif tok.startswith("#") and len(tok) > 1:
            out.append(f'<a href="https://x.com/hashtag/{_h.escape(tok[1:])}" target="_blank" rel="noopener nofollow">{_h.escape(tok)}</a>')
        else:
            out.append(_h.escape(tok).replace("\n", "<br>"))
    return Markup("".join(out))


def _sada_json(cfg: Config, out: Path, by_date: list[dict], videos: list[dict], xposts: list[dict], state: dict, tz) -> None:
    """sada.json: živa traka "SRBIJA SADA" na naslovnoj i po rubrikama.

    Jedan izmešan tok najaktuelnijeg: naše vesti sa fotografijom, naši snimci sa YouTubea,
    objave sa X-a i prenos Skupštine kad je uživo. Stranica ga vrti sama, bez novog zahteva.
    Svaka stavka nosi rubriku, pa rubrika na svojoj strani prikazuje samo svoje.
    """
    def kad(iso: str) -> str:
        return iso

    naziv = {k: v.get("naziv", k) for k, v in cfg.rubrike.items()}
    st: list[dict] = []

    # 1. vesti: najnovije, sa slikom kad je ima
    for a in by_date[:26]:
        if a.get("kind") not in ("vest", "analiza", "autorski"):
            continue
        img = a.get("image") or {}
        st.append({
            "k": "vest", "u": a["_url"], "t": a["headline"], "l": (a.get("lead") or "")[:190],
            "i": _img_url(a, "", "m") if img.get("src") else "", "s": a.get("section", "politika"),
            "sn": naziv.get(a.get("section", ""), ""), "d": a["published"],
            "src": list(dict.fromkeys(x["name"] for x in a.get("sources") or [] if x.get("name")))[:3],
            "il": bool(img.get("ilustracija")),
        })

    # 2. naši snimci (YouTube Shorts)
    for v in sorted((v for v in videos if v.get("nas")), key=lambda v: v["published"], reverse=True)[:12]:
        st.append({"k": "video", "u": v["_url"], "t": v["_h"].split(" | ", 1)[-1], "l": "",
                   "i": f"https://i.ytimg.com/vi/{v['id']}/hqdefault.jpg", "s": v.get("rubrika") or "",
                   "sn": naziv.get(v.get("rubrika") or "", ""), "d": v["published"], "yt": v["id"], "src": []})

    # 3. objave sa X-a koje smo mi objavili uz vest
    po_id = {a["id"]: a for a in by_date}
    nalog = ((cfg.portal.get("mreze") or {}).get("x") or "https://x.com/Prestonicars").rstrip("/").rsplit("/", 1)[-1]
    for o in sorted((state.get("x_objave") or {}).get("istorija") or [], key=lambda o: o.get("t", 0), reverse=True)[:6]:
        a = po_id.get(o.get("id", ""))
        if not a or not o.get("x"):
            continue
        img = a.get("image") or {}
        st.append({"k": "x", "u": f"https://x.com/{nalog}/status/{o['x']}", "t": a["headline"], "l": "",
                   "i": _img_url(a, "", "m") if img.get("src") else "", "s": a.get("section", "politika"),
                   "sn": naziv.get(a.get("section", ""), ""), "a": a["_url"],
                   "d": datetime.fromtimestamp(o["t"], ZoneInfo("UTC")).isoformat(), "src": []})

    # 4. Skupština uživo ide na prvo mesto
    sk = tisina.skupstina_prikaz(state.get("skupstina") or {})
    if sk.get("live") == "live" and not sk.get("nedostupan"):
        st.insert(0, {"k": "skupstina", "u": "skupstina.html", "t": sk.get("naslov") or "Sednica Skupštine Srbije, prenos uživo",
                      "l": "Prenos i rasprava na jednom mestu.", "i": f"https://i.ytimg.com/vi/{sk.get('yt','')}/hqdefault.jpg" if sk.get("yt") else "",
                      "s": "politika", "sn": "Skupština", "d": now_utc().isoformat(), "uzivo": True, "src": []})

    st.sort(key=lambda x: (x.get("uzivo", False), x["d"]), reverse=True)

    # preplet: na svake dve vesti ide jedan snimak ili objava sa mreže, da traka ne bude samo tekst
    uzivo = [x for x in st if x.get("uzivo")]
    vesti = [x for x in st if x["k"] == "vest"]
    snimci = [x for x in st if x["k"] == "video"]
    xovi = [x for x in st if x["k"] == "x"]
    red: list[dict] = list(uzivo)
    k = 0
    while vesti or snimci or xovi:
        for _ in range(2):
            if vesti:
                red.append(vesti.pop(0))
        # snimak ima prednost: gleda se, a objava sa X-a dolazi na svaki drugi prolaz
        izvor = snimci if (k % 2 == 0 and snimci) or not xovi else xovi
        if izvor:
            red.append(izvor.pop(0))
        k += 1
    st = red

    # teme: po jedna glavna vest za svaku temu ("Beograd sada", "Politika sada"...), sa snimkom kad ga ima
    _bgc = cfg.portal.get("beograd") or {}
    bg_k = [fold(k) for k in _bgc.get("kljucne", [])]
    bg_d = [fold(k) for k in _bgc.get("drzavno", [])]
    def _u_bg(a):
        t = " " + fold(a["headline"] + " " + (a.get("lead") or "")) + " "
        lok = [k for k in bg_k if not k.startswith("beograd")]
        if any(f" {k}" in t for k in lok):
            return True
        return any(f" {k}" in t for k in bg_k if k.startswith("beograd")) and not any(f" {k}" in t for k in bg_d)
    sveze = [a for a in by_date[:400] if a.get("kind") in ("vest", "analiza", "autorski") and age_hours(a["published"]) < 18]
    sn = sorted((v for v in videos if v.get("nas")), key=lambda v: v["published"], reverse=True)
    teme = []
    for kljuc, ime in [("beograd", "Beograd")] + [(k, naziv.get(k, k)) for k in ("politika", "ekonomija", "drustvo", "svet", "hronika", "sport", "kultura")]:
        kand = [a for a in sveze if (_u_bg(a) if kljuc == "beograd" else a.get("section") == kljuc)]
        if not kand:
            continue
        sa_slikom = [a for a in kand if (a.get("image") or {}).get("src")] or kand
        a = max(sa_slikom[:25], key=lambda a: a.get("_score", 0))
        img = a.get("image") or {}
        t = {"key": kljuc, "ime": ime, "u": a["_url"], "t": a["headline"], "i": _img_url(a, "", "m") if img.get("src") else "",
             "d": a["published"], "n": len(kand)}
        v = next((v for v in sn if v.get("rubrika") == kljuc and age_hours(v["published"]) < 30), None)
        if v and kljuc != "beograd":
            t.update({"yt": v["id"], "vt": v["_h"].split(" | ", 1)[-1], "vu": v["_url"]})
        teme.append(t)
    (out / "sada.json").write_text(
        json.dumps({"gen": now_utc().isoformat(timespec="seconds"), "rub": naziv, "stavke": st[:40], "teme": teme},
                   ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


def _mreze_json(cfg: Config, out: Path, by_date: list[dict], videos: list[dict], state: dict) -> None:
    """mreze.json: poslednje objave Prestonice po mrežama, za padajući pregled ispod imena (telefon).

    Instagram: data/instagram.json (piše ga Instagram redakcija posle objave; svaka objava nosi link na tekst,
    pa slika dolazi sa našeg sajta, a ne sa Instagramovog servera čiji linkovi ističu za nekoliko dana).
    YouTube: naši snimci iz state.videos (nas=True). X: dnevnik objava portala (x_objave.istorija).
    """
    root = Path(__file__).resolve().parent.parent
    po_url = {a["_url"]: a for a in by_date}
    po_id = {a["id"]: a for a in by_date}
    po_vid = {v["_url"]: v for v in videos}
    po_naslov = {fold(v["_h"].split(" | ", 1)[-1]).strip(): v for v in videos if v.get("nas")}
    mr =cfg.portal.get("mreze") or {}

    def slika(a: dict | None) -> str:
        u = _img_url(a, "", "m") if a else ""
        # Wikimedia original je često više MB: za pregled uzima se umanjena verzija od 500 px
        m = re.match(r"https://upload\.wikimedia\.org/wikipedia/commons/([0-9a-f])/([0-9a-f]{2})/([^/?#]+)", u)
        if m and not m.group(3).lower().endswith((".svg", ".tif", ".tiff")):
            u = f"https://upload.wikimedia.org/wikipedia/commons/thumb/{m.group(1)}/{m.group(2)}/{m.group(3)}/500px-{m.group(3)}"
        return u

    ig: list[dict] = []
    # zbirni rilsovi ("Četiri priče", "Pola minuta") nemaju link na tekst: slika prve priče iz data/rilsovi.json
    zbirni: dict = {}
    try:
        for r in json.loads((root / "data" / "rilsovi.json").read_text(encoding="utf-8")):
            if r.get("link") and r.get("vesti"):
                zbirni[r["link"].rstrip("/")] = r["vesti"]
    except Exception:
        pass
    p = root / "data" / "instagram.json"
    if p.exists():
        d = json.loads(p.read_text(encoding="utf-8"))
        for o in (d.get("objave") or [])[:10]:
            put = str(o.get("clanak", "")).split("prestonica.rs/", 1)[-1].lstrip("/")
            a = po_url.get(put)
            v = po_vid.get(put)
            if not o.get("permalink", "").startswith("https://www.instagram.com/"):
                continue
            if not a and not v:
                a = next((po_id[i] for i in zbirni.get(o["permalink"].rstrip("/"), []) if i in po_id), None)
            # isti snimak ide i na YouTube Shorts pod istim naslovom: tada se prikazuje prava naslovna snimka
            yv = po_naslov.get(fold(o.get("naslov", "")).strip())
            ig.append({"u": o["permalink"], "t": o.get("naslov") or (a or {}).get("headline") or (v or {}).get("_h", ""), "d": o.get("posted_at", ""),
                       "i": (f"https://i.ytimg.com/vi/{yv['id']}/hqdefault.jpg" if yv else "") or slika(a) or (f"https://i.ytimg.com/vi/{v['id']}/hqdefault.jpg" if v else "") or o.get("slika", ""),
                       "a": put if (a or v) else "", "r": bool(o.get("reel", True)), "n": bool(yv),
                       "l": int(o.get("likes") or 0), "c": int(o.get("comments") or 0)})
        ig = [x for x in ig if x["t"]][:8]

    yt = [{"u": f"https://www.youtube.com/shorts/{v['id']}", "t": v["_h"].split(" | ", 1)[-1], "d": v["published"],
           "i": f"https://i.ytimg.com/vi/{v['id']}/hqdefault.jpg", "a": v["_url"]}
          for v in sorted((v for v in videos if v.get("nas")), key=lambda v: v["published"], reverse=True)[:8]]

    xo = (state.get("x_objave") or {}).get("istorija") or []
    nalog = (mr.get("x") or "https://x.com/Prestonicars").rstrip("/").rsplit("/", 1)[-1]
    xs = []
    for o in sorted(xo, key=lambda o: o.get("t", 0), reverse=True):
        a = po_id.get(o.get("id", ""))
        if not a or not o.get("x"):
            continue
        xs.append({"u": f"https://x.com/{nalog}/status/{o['x']}", "t": a["headline"], "d": datetime.fromtimestamp(o["t"], ZoneInfo("UTC")).isoformat(),
                   "i": slika(a), "a": a["_url"], "s": cfg.rubrike.get(a.get("section"), {}).get("naziv", "")})
        if len(xs) == 8:
            break

    (out / "mreze.json").write_text(json.dumps({"instagram": ig, "youtube": yt, "x": xs}, ensure_ascii=False, separators=(",", ":")),
                                    encoding="utf-8")


UNSPLASH = "https://images.unsplash.com/"


def _img_url(a: dict, root_rel: str, size: str = "m") -> str:
    img = a.get("image") or {}
    src = img.get("src", "")
    if img.get("local"):
        name = src.split("/", 1)[1]
        return f"{root_rel}foto/{'' if size == 'l' else size + '/'}{name}"
    # 8.12.2026: Wikimedia originali (često više MB, sa ?utm_ parametrima) pregledači blokiraju (429/ORB), pa slika ostaje prazna.
    # Umesto originala ide umanjena verzija bez parametara; sajt u app.js ima i rezervu ako umanjena ne postoji.
    m = re.match(r"https://upload\.wikimedia\.org/wikipedia/commons/([0-9a-f])/([0-9a-f]{2})/([^/?#]+)", src)
    if m and not m.group(3).lower().endswith((".svg", ".tif", ".tiff", ".gif")):
        w = {"s": 330, "m": 960}.get(size, 1280)   # samo veličine sa spiska https://w.wiki/GHai, ostale Vikimedija odbija (800 je davala grešku 400)
        W = (img.get("kvalitet") or {}).get("w") or 1280
        if W < 1280 and W <= w:   # izmeren original je uži od tražene veličine, pa te verzije nema
            return src.split("?", 1)[0]
        return f"https://upload.wikimedia.org/wikipedia/commons/thumb/{m.group(1)}/{m.group(2)}/{m.group(3)}/{w}px-{m.group(3)}"
    if "upload.wikimedia.org" in src and "?" in src:
        return src.split("?", 1)[0]
    if src.startswith(UNSPLASH):  # m je 1100: veliki kadar "Srbija sada" mora biti oštar i na retina ekranu, a telefon istu sliku koristi i u članku
        return _unsplash(src, {"s": 330, "m": 1100}.get(size, 1400))
    return src


def _unsplash(src: str, sirina: int) -> str:
    """26.12.2026: fotografije su stizale kao 1600 px JPEG (~370 KB, i za sličicu u listi); njihov server sam pravi manju u lakšem formatu."""
    if not re.search(r"[?&]w=\d+", src):
        return src
    src = re.sub(r"([?&])w=\d+", rf"\g<1>w={sirina}", src)
    src = re.sub(r"([?&])q=\d+", r"\g<1>q=70", src)
    return re.sub(r"([?&])fm=\w+", r"\g<1>auto=format", src)


def _img_srcset(a: dict) -> str:
    """Tri širine glavne slike u članku: telefon uzima onu koja mu je oštra, a ne onu za računar."""
    src = (a.get("image") or {}).get("src", "")
    if not src.startswith(UNSPLASH) or _unsplash(src, 800) == src:
        return ""
    return ", ".join(f"{_unsplash(src, w)} {w}w" for w in (800, 1100, 1400))


def _copy_photos(root: Path, out: Path, arts: list[dict]) -> None:
    names = {a["image"]["src"].split("/", 1)[1] for a in arts if (a.get("image") or {}).get("local")}
    for sub, width in (("", 1400), ("m/", 720), ("s/", 240)):
        (out / "foto" / sub).mkdir(parents=True, exist_ok=True)
        for n in names:
            srcp = root / "uploads" / "foto" / n
            if not srcp.exists():
                continue
            im = Image.open(srcp).convert("RGB")
            im.thumbnail((width, width))
            im.save(out / "foto" / sub / n, quality=78 if width > 300 else 72, optimize=True, progressive=True)


def _section_css(cfg: Config) -> str:
    light = "".join(f".r-{k}{{--c:{v['boja']}}}" for k, v in cfg.rubrike.items())
    dark = "".join(f".r-{k}{{--c:{v.get('boja_tamna', v['boja'])}}}" for k, v in cfg.rubrike.items())
    return (f"\n{light}.r-analiza,.r-autorski{{--c:var(--gold)}}"
            f"\n@media (prefers-color-scheme: dark){{:root:not([data-theme=\"light\"]) {dark.replace('.r-', ':root:not([data-theme=\"light\"]) .r-')}}}"
            f"\n{dark.replace('.r-', ':root[data-theme=\"dark\"] .r-')}")


def _feeds(cfg: Config, out: Path, arts: list[dict], extra: list[str] | None = None, licnosti: list[str] | None = None,
           teme: dict[str, str] | None = None) -> None:
    base = f"https://{cfg.portal.get('domen', 'example.org')}/"
    items = []
    for a in arts[:50]:
        items.append(
            f"<item><title>{escape(a['headline'])}</title><link>{base}{a['_url']}</link><guid>{base}{a['_url']}</guid>"
            f"<pubDate>{format_datetime(parse_iso(a['published']))}</pubDate><category>{escape(cfg.rubrike.get(a['section'], {}).get('naziv', ''))}</category>"
            f"<description>{escape(a['lead'])}</description></item>"
        )
    (out / "feed.xml").write_text(
        f'<?xml version="1.0" encoding="UTF-8"?><rss version="2.0"><channel><title>{escape(cfg.portal["ime"])}</title>'
        f"<link>{base}</link><description>{escape(cfg.portal.get('slogan', ''))}</description><language>sr</language>{''.join(items)}</channel></rss>",
        encoding="utf-8",
    )
    urls = ["", "beograd.html", "najnovije.html", "uzivo.html", "analize.html", "licnosti.html", "video.html", "skupstina.html"] + (
        [u for u in ("skupstina-videoteka.html", "skupstina-pretraga.html", "obecanja.html", "porez.html", "kraj.html") if (out / u).exists()]) +[f"{k}.html" for k in cfg.rubrike] + (licnosti or []) + list(teme or {}) + [a["_url"] for a in arts] + (extra or [])
    izmena = {a["_url"]: a.get("updated") or a["published"] for a in arts} | (teme or {})   # lastmod: Google po njemu zna koju vest da pročita ponovo
    (out / "sitemap.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
        + "".join(f"<url><loc>{base}{u}</loc>" + (f"<lastmod>{izmena[u]}</lastmod>" if izmena.get(u) else "") + "</url>" for u in urls) + "</urlset>", encoding="utf-8")
    news = [a for a in arts if age_hours(a["published"]) < 48][:1000]
    (out / "news-sitemap.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" '
        'xmlns:news="http://www.google.com/schemas/sitemap-news/0.9">'
        + "".join(f"<url><loc>{base}{a['_url']}</loc><news:news><news:publication><news:name>{escape(cfg.portal['ime'])}</news:name>"
                  f"<news:language>sr</news:language></news:publication><news:publication_date>{a['published']}</news:publication_date>"
                  f"<news:title>{escape(a['headline'])}</news:title></news:news></url>" for a in news)
        + "</urlset>", encoding="utf-8")
    (out / "robots.txt").write_text(f"User-agent: *\nAllow: /\nDisallow: /statistika.html\nDisallow: /produkcija.json\nDisallow: /komanda-sw.js\nDisallow: /komanda.webmanifest\nSitemap: {base}sitemap.xml\nSitemap: {base}news-sitemap.xml\n")
    stat = Path(__file__).resolve().parent.parent / "static" / "statistika.html"
    if stat.exists():
        (out / "statistika.html").write_text(stat.read_text(encoding="utf-8"), encoding="utf-8")
    # ljuska interne aplikacije (ikonica na telefonu)
    for ime in ("komanda.webmanifest", "komanda-sw.js"):
        f = Path(__file__).resolve().parent.parent / "static" / ime
        if f.exists():
            (out / ime).write_text(f.read_text(encoding="utf-8"), encoding="utf-8")


def _produkcija(cfg: Config, out: Path, arts: list[dict], state: dict) -> None:
    """Stanje objavljivanja za internu aplikaciju: koliko je objavljeno, iz kojih
    rubrika i izvora, i kako je prošao zadnji ciklus. Fajl GitHub Actions šalje
    servisu statistike; na sajtu ostaje samo kao pomoćni zapis."""
    from collections import Counter
    from datetime import datetime, timedelta, timezone

    tz = timezone(timedelta(hours=1))                    # beogradsko vreme, zimsko
    danas = datetime.now(tz).date().isoformat()

    def dan_od(s: str) -> str:
        try:
            return datetime.fromisoformat(str(s).replace("Z", "+00:00")).astimezone(tz).date().isoformat()
        except Exception:
            return ""

    danasnji = [a for a in arts if dan_od(a.get("published", "")) == danas]
    runs = [r for r in (state.get("runs") or []) if isinstance(r, dict)]
    danas_runs = [r for r in runs if dan_od(r.get("vreme", "")) == danas]
    zadnji = runs[-1] if runs else {}

    rubrike = Counter(a.get("section") or "ostalo" for a in danasnji)
    izvori: Counter = Counter()
    for a in danasnji:
        for s in a.get("sources") or []:
            if isinstance(s, dict) and s.get("name"):
                izvori[s["name"]] += 1

    nazivi = {k: (v.get("naziv") or k) for k, v in (cfg.portal.get("rubrike") or {}).items()}
    podatak = {
        "dan": danas,
        "novih": len(danasnji),
        "ukupno": int(zadnji.get("ukupno") or len(arts)),
        "ciklusa": len(danas_runs),
        "vreme": zadnji.get("vreme", ""),
        "sekundi": zadnji.get("sekundi", 0),
        "zadnji_novih": int(zadnji.get("novih") or 0),
        "greske": int(state.get("greske_danas") or 0),
        "rubrike": [{"k": nazivi.get(k, k), "v": v} for k, v in rubrike.most_common(20)],
        "izvori": [{"k": k, "v": v} for k, v in izvori.most_common(25)],
        "videa": len(state.get("video_arhiva") or []),
        "x_objava": len(state.get("x_objave") or []),
    }
    (out / "produkcija.json").write_text(json.dumps(podatak, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


def _indexnow_spisak(cfg: Config, out: Path, visible: list[dict]) -> None:
    """IndexNow: fajl sa ključem na sajtu i spisak adresa promenjenih u poslednjih 30 minuta.
    Spisak ide van sajta (/tmp); šalje ga korak posle objave, kad su stranice već javne."""
    key = str(cfg.portal.get("indexnow_kljuc") or "").strip()
    dom = cfg.portal.get("domen", "")
    if not key or not dom:
        return
    (out / f"{key}.txt").write_text(key, encoding="utf-8")
    sveze = [a for a in visible if age_hours(a.get("updated") or a["published"]) < 0.5]
    urls = [f"https://{dom}/", f"https://{dom}/najnovije.html"]
    if sveze:
        urls += [f"https://{dom}/beograd.html"] + sorted({f"https://{dom}/{a['section']}.html" for a in sveze})
        urls += [f"https://{dom}/{a['_url']}" for a in sveze]
    import os
    Path(os.environ.get("INDEXNOW_SPISAK", "/tmp/indexnow_urls.json")).write_text(
        json.dumps({"host": dom, "key": key, "keyLocation": f"https://{dom}/{key}.txt", "urlList": urls[:10000]}, ensure_ascii=False),
        encoding="utf-8")


def _asistent_indeks(out, idx):
    import unicodedata
    cir = dict(zip("абвгдђежзијклљмнњопрстћуфхцчџш", ["a","b","v","g","d","dj","e","z","z","i","j","k","l","lj","m","n","nj","o","p","r","s","t","c","u","f","h","c","c","dz","s"]))

    def f(t):
        t = "".join(cir.get(c, c) for c in str(t or "").lower()).replace("đ", "dj")
        t = "".join(c for c in unicodedata.normalize("NFD", t) if not unicodedata.combining(c))
        return " ".join("".join(c if c.isalnum() else " " for c in t).split())

    sad = now_utc()
    izbor = []
    for x in idx:
        try:
            dani = (sad - parse_iso(x["d"])).total_seconds() / 86400
        except Exception:
            continue
        if dani <= 2 or (x["k"] in ("analiza", "autorski") and dani <= 30):
            izbor.append({
                "u": x["u"], "t": x["t"], "l": (x.get("l") or "")[:220], "s": x.get("s"), "k": x["k"], "d": x["d"][:16],
                "w_t": f(x["t"]), "w": " ".join(dict.fromkeys(w for w in f(" ".join([x.get("l") or "", " ".join(x.get("g") or []), " ".join(x.get("p") or [])])).split() if len(w) > 2)),
            })
    izbor.sort(key=lambda x: x["d"], reverse=True)
    (out / "asistent-indeks.json").write_text(json.dumps(izbor[:900], ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
