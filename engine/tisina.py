"""Izborna tišina: u zadatom periodu portal i X ne objavljuju stranačke izjave, pozive na glasanje ni procene rezultata.

Daniel, 23.12.2026: pravilo važi na svim mrežama i na portalu. Period, kandidati i stranke su u config/portal.yaml
(izborna_tisina). Van tog perioda modul ne radi ništa. Isti period čita i Prestonica TV (tv/tisina.py).

Dva sloja: uputstvo za Claude (PRAVILO, uz svaki tekst) i provera gotovog teksta (zabranjeno). Provera je namerno
stroža: bolje da vest sačeka zatvaranje biračkih mesta nego da izađe u tišini.
"""
from __future__ import annotations

import re
from datetime import datetime, timedelta
from functools import lru_cache
from zoneinfo import ZoneInfo

import yaml

from .config import ROOT
from .util import fold, now_utc, parse_iso

TZ = ZoneInfo("Europe/Belgrade")

PRAVILO = """

IZBORNA TIŠINA JE NA SNAZI (ima prednost nad svim ostalim pravilima):
- Ne piši o izjavama, nastupima, obećanjima, programima ni aktivnostima kandidata, stranaka, izbornih lista i njihovih funkcionera: preskoci=true.
- Nikakvi pozivi da se glasa ili ne glasa za nekoga, nikakve procene i projekcije rezultata, ankete o rejtingu, izlazne ankete ni nezvanični rezultati: preskoci=true.
- Kandidati se ne pominju ni kad vest nije o izborima (kandidati: {kandidati}). Podatak koji je saopštila institucija (npr. MUP o žrtvama ili saobraćaju)
  pripiši instituciji, bez imena kandidata. Ako vest bez kandidata nema smisla: preskoci=true.
- Dozvoljeno je: odluke i rad institucija bez stranačkih poruka, bezbednost, hronika, servisne vesti, ekonomija, svet, sport, kultura, a o izborima
  samo zvanični podaci RIK-a o proceduri i izlaznosti (gde i kada se glasa, koliko je ljudi izašlo), bez ijednog komentara.
"""

# Procene, rejtinzi i pozivi: zabranjeni bilo gde u tekstu (tekst je već bez kvačica i malim slovima)
_PROCENE = re.compile(
    r"exit ?pol|izlazn[a-z]* anket|(?:procen|projekcij|prognoz)[a-z]* (?:izborn[a-z]* )?(?:rezultat|izbor|ishod)|"
    r"(?:nezvanic|preliminar|prv)[a-z]* (?:izborn[a-z]* )?rezultat[a-z]* (?:izbor|glasanj)|izborn[a-z]* rezultat|rejting[a-z]* (?:strank|kandidat|vlast|opozicij|list)|"
    r"istrazivanj[a-z]* javnog mnjenj|vod[ie] (?:u anketama|na izborima)|(?:pobed|poraz)[a-z]* na (?:predsednickim )?izborima|drugi krug[a-z]* izbor|drugom krugu izbor")
_POZIVI = re.compile(
    r"glasajte|glasaj za|glasacu za|(?:poziv|pozva)[a-z]* (?:\w+ ){0,4}(?:da (?:ne )?(?:glasaj|izadj|izlaz)|na glasanj|na bojkot|na izlazak)|bojkot[a-z]* (?:\w+ )?izbor|"
    r"izadjite na izbor|ne izlazite na izbor|podrsk[a-z]* (?:\w+ )?kandidat|predsednick[a-z]* kandidat|kandidat[a-z]* za predsednik|izborn[a-z]* (?:kampanj|program|skup|miting|konvencij)|predizborn")
# Kad političar u naslovu nešto poručuje, a ne kad institucija nešto radi
_IZJAVA = re.compile(r"\b(?:poruc|izjav|kaz[ae]|rek(?:ao|la)|tvrdi|najav|pozva|poziva|odgovor|optuz|kritik|obeca|smatra|ocen|upozor|porucuje|napao|napala)")


@lru_cache(maxsize=1)
def _podesavanja() -> dict:
    with open(ROOT / "config" / "portal.yaml", encoding="utf-8") as f:
        return (yaml.safe_load(f) or {}).get("izborna_tisina") or {}


def _vreme(kljuc: str) -> datetime | None:
    v = _podesavanja().get(kljuc)
    if not v:
        return None
    t = v if isinstance(v, datetime) else datetime.fromisoformat(str(v))
    return t if t.tzinfo else t.replace(tzinfo=TZ)


def aktivna(t: datetime | None = None) -> bool:
    od, do = _vreme("od"), _vreme("do")
    priprema = timedelta(minutes=float(_podesavanja().get("priprema_minuta", 0)))
    return bool(od and do and od - priprema <= (t or now_utc()) < do)


def pocinje_za(dana: float) -> bool:
    """Da li tišina počinje u narednih toliko dana (anketa puštena danas traje i u tišini)."""
    od, do = _vreme("od"), _vreme("do")
    n = now_utc()
    return bool(od and do and n < do and od <= n + timedelta(days=dana))


def pravilo() -> str:
    return PRAVILO.format(kandidati=", ".join(_podesavanja().get("kandidati") or []) or "svi sa glasačkog listića")


def _rx(reci) -> re.Pattern | None:
    delovi = []
    for r in reci:
        f = fold(r)
        if not f:
            continue
        # imena se menjaju po padežima (Karić, Karića); skraćenice (SNS, SPS) samo cele ili sa crticom (SNS-a)
        delovi.append(re.escape(f) + ("" if r.isupper() else "[a-z]{0,3}"))
    return re.compile(r"(?<![a-z0-9])(?:" + "|".join(delovi) + r")(?![a-z0-9])") if delovi else None


@lru_cache(maxsize=1)
def _spisak() -> tuple:
    p = _podesavanja()
    with open(ROOT / "config" / "x_nalozi.yaml", encoding="utf-8") as f:
        nalozi = (yaml.safe_load(f) or {}).get("nalozi") or []
    prezimena = {str(n.get("ime", "")).split()[-1] for n in nalozi
                 if n.get("grupa") in ("vlast", "opozicija") and len(str(n.get("ime", "")).split()) == 2}
    # prezimena sa liste kandidata: dovoljno je prezime
    kandidati = {str(k).split()[-1] for k in p.get("kandidati") or []}
    return _rx(kandidati), _rx(p.get("stranke") or []), _rx(sorted(prezimena))


def _spoj(*x) -> str:
    return " ".join(fold(" ".join(str(i) for i in v) if isinstance(v, (list, tuple)) else str(v or "")) for v in x)


def razlog(naslov: str, uvod: str = "", telo="", rubrika: str = "") -> str:
    """Zašto tekst ne sme da izađe u tišini; prazno = sme. Ne gleda da li je tišina na snazi.
    Strani izbori i sport (rubrike svet, sport) proveravaju se samo na naše kandidate i stranke."""
    kand, stranke, polit = _spisak()
    n, nu, sve = _spoj(naslov), _spoj(naslov, uvod), _spoj(naslov, uvod, telo)
    if kand and kand.search(nu):
        return "kandidat"
    strano = rubrika in ("svet", "sport")
    if not strano and _PROCENE.search(sve):
        return "procena rezultata"
    if not strano and _POZIVI.search(sve):
        return "poziv ili kampanja"
    if stranke and stranke.search(n):
        return "stranka"
    if not strano and polit and polit.search(n) and (":" in str(naslov) or _IZJAVA.search(n)):
        return "izjava političara"
    return ""


def zabranjeno(a: dict) -> bool:
    """Vest, izlaz modela ili autorski tekst: true samo dok tišina traje."""
    if not aktivna():
        return False
    return bool(razlog(a.get("headline") or a.get("naslov") or a.get("title") or "", a.get("lead") or a.get("uvod") or "",
                       a.get("body") or a.get("pasusi") or "", a.get("section") or a.get("rubrika") or ""))


def izvor_zabranjen(it: dict) -> bool:
    """Izvor za novu vest (RSS, YouTube, stranački sajt). Gleda se samo naslov: vest institucije u kojoj se kandidat
    pominje usput sme da se napiše bez njega, a gotov tekst posle proverava zabranjeno()."""
    return aktivna() and (it.get("spektar") == "stranka" or bool(razlog(it.get("title", ""))))


def snimak_zabranjen(v: dict) -> bool:
    """Snimak na portalu i X-u: stranački kanali, snimci sednica i konferencija i sve što zabranjuje razlog()."""
    if not aktivna():
        return False
    t = _spoj(v.get("title"), v.get("naslov"))
    if v.get("spektar") == "stranka" or re.search(r"skupstin|konferencij|poslani|dva ugla|izjave dana|odbor", t):
        return True
    if any(razlog(x, v.get("opis", ""), v.get("tekst") or "") for x in (v.get("naslov"), v.get("title")) if x):
        return True
    # Gosti emisija se često predstavljaju samo u opisu ("ispred SPS-a"), pa se stranke u domaćoj politici traže i tamo.
    # Prezimena političara ne: previše su česta, pa bi padali i snimci koji sa strankama nemaju veze.
    if v.get("rubrika") != "politika" or v.get("nas"):
        return False
    stranke = _spisak()[1]
    return bool(stranke and stranke.search(_spoj(v.get("opis"), v.get("tekst") or "")))


def skupstina_prikaz(sk: dict) -> dict:
    """Glavni plejer Skupštine: u tišini ostaje samo sednica koja je uživo, bez starih snimaka i konferencija poslanika."""
    if not aktivna() or (sk.get("live") == "live" and "konferencij" not in _spoj(sk.get("naslov"))):
        return sk
    return dict(sk, yt="", naslov="", live="none", objavljen="", uzivo_t="")


def objava_zabranjena(p: dict) -> bool:
    """Tuđe objave sa X-a: u tišini ostaju samo novinari i mediji, i to bez izbora i stranaka."""
    return aktivna() and (p.get("grupa") not in ("mediji", "novinari") or bool(razlog(p.get("text", ""))))


def skloni_sa_naslovne(a: dict) -> bool:
    """Skloni sa naslovne, iz rubrika, pretrage i feedova već objavljene vesti; njihova stranica ostaje na svom linku."""
    od = _vreme("od")
    return aktivna() and parse_iso(a["published"]) > od - timedelta(days=5) and zabranjeno(a)
