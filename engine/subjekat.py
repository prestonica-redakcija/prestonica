"""Slika mora 100% da pripada vesti (Daniel, 19.12.2026).

Fotografija osobe ide uz tekst samo ako je ta osoba GLAVNA OSOBA NASLOVA: prva osoba iz teksta koja se pominje
u naslovu. Osoba koja se pominje usput (u leadu, u telu, ili druga u naslovu) nikad ne daje lice vesti.
Ako naslov nema osobu, vest ne dobija lice nego sliku događaja, mesta ili institucije.

Primeri koji su ovim zatvoreni: Dario Amodei uz tekst o Danijeli Amodei (isto prezime), Pajtić uz Lompara i Braja
(pominje se u telu), Zelenski uz Zalužnog (drugi u naslovu), Vučić sa X-a uz tekst o Brnabić.
"""
from __future__ import annotations

from .util import fold

# Prezimena koja su i obične reči u naslovima: sama ne dokazuju o kome je vest.
OBICNE_RECI = {"mali", "kos", "vuk", "car", "kralj", "bog", "papa", "lav", "zec", "medved", "vrana", "golub",
               "nova", "novi", "pop", "sin", "brat", "stari", "mlad", "ruski", "srpski", "beli", "crni"}


def _koren(rec: str) -> str:
    """Koren reči za padeže: Vučić, Vučića, Vučiću -> "vucic"."""
    return rec if len(rec) <= 4 else rec[:max(4, len(rec) - 2)]


def _pozicija(rec: str, reci: list[str]) -> int | None:
    k = _koren(rec)
    for i, w in enumerate(reci):
        if w.startswith(k) and len(w) - len(rec) <= 3:
            return i
    return None


def glavna_osoba(a: dict) -> str:
    """Ime glavne osobe naslova iz a["people"], ili "" kad naslov nema osobu."""
    reci = fold(a.get("headline", "")).split()
    ljudi = [str(p) for p in (a.get("people") or []) if str(p).strip()]
    najbolja, poz = "", None
    for p in ljudi:
        delovi = fold(p).split()
        if not delovi:
            continue
        prez = delovi[-1]
        i = _pozicija(prez, reci)
        if i is None:
            continue
        # isto prezime, druga osoba (Dario / Danijela Amodei), ili kratko prezime koje je i obična reč
        # (Mali, Kos, Vuk): tada i ime mora da stoji u naslovu
        rodjaci = [q for q in ljudi if q != p and fold(q).split()[-1:] == [prez]]
        if (rodjaci or len(prez) <= 3 or prez in OBICNE_RECI) and (len(delovi) < 2 or _pozicija(delovi[0], reci) is None):
            continue
        if poz is None or i < poz:
            najbolja, poz = p, i
    return najbolja


def ista_osoba(x: str, y: str) -> bool:
    fx, fy = fold(x).split(), fold(y).split()
    if not fx or not fy:
        return False
    if fx == fy:
        return True
    # Danijela / Daniela, Volodimir / Volodymyr: isto prezime i ime istog korena
    return fx[-1] == fy[-1] and len(fx) >= 2 and len(fy) >= 2 and _koren(fx[0])[:4] == _koren(fy[0])[:4]


def slika_odgovara(osoba: str, a: dict) -> bool:
    """Sme li fotografija ove osobe uz ovaj tekst."""
    g = glavna_osoba(a)
    return bool(g) and ista_osoba(osoba, g)


def ime_u_nazivu(naziv: str, a: dict) -> str:
    """Osoba iz teksta (osim glavne) čije prezime stoji u nazivu fajla slike: slika je verovatno nje."""
    g = glavna_osoba(a)
    reci = fold(naziv).split()
    for p in a.get("people") or []:
        if g and ista_osoba(str(p), g):
            continue
        d = fold(str(p)).split()
        if d and len(d[-1]) >= 4 and _pozicija(d[-1], reci) is not None:
            return str(p)
    return ""


def tema_u_naslovu(pojam: str, a: dict) -> bool:
    """Svaka reč pojma (od 4 slova naviše, i brojevi) stoji u naslovu, u bilo kom padežu."""
    reci = fold(a.get("headline", "")).split()
    delovi = [w for w in fold(pojam).split() if len(w) >= 4 or w.isdigit()]
    return bool(delovi) and all(_pozicija(w, reci) is not None for w in delovi)


def strano_pismo(img: dict) -> bool:
    """Commons fajl čiji naziv je na pismu koje portal ne koristi (CJK, kana, hangul, arapsko, tajlandsko...):
    slika je sa druge strane sveta. Ćirilica je dozvoljena."""
    from urllib.parse import unquote
    src = (img or {}).get("src", "") + " " + (img or {}).get("link", "")
    if "wikimedia" not in src:
        return False
    naziv = unquote(unquote(src.split("?")[0].rsplit("/", 1)[-1]))
    return any(0x0590 <= ord(c) <= 0x08FF or 0x0E00 <= ord(c) <= 0x0EFF or 0x1100 <= ord(c) <= 0x11FF
               or 0x3040 <= ord(c) <= 0x9FFF or 0xAC00 <= ord(c) <= 0xD7AF or 0xF900 <= ord(c) <= 0xFAFF
               for c in naziv)


# Reči u nazivu Commons fajla koje znače drugu, tešku temu (logor, pokolj, rat, groblje). Takva slika ide samo
# uz tekst koji o tome govori. Primer: "Crveni Krst concentration camp" (logor u Nišu) uz vest o Crvenom krstu
# u Malom Iđošu (Daniel 19.12.2026, Zakon 1).
OSETLJIVO = {"concentration", "logor", "massacre", "pokolj", "masakr", "genocide", "genocid", "holocaust",
             "holokaust", "ww2", "wwii", "ww1", "wwi", "war", "rat", "battle", "bitka", "grave", "graves", "grob",
             "groblje", "cemetery", "memorial", "spomen", "execution", "streljanje", "bombing", "bombardovanje",
             "ruins", "ruševine", "nazi", "nacisti", "ustase", "ustaše", "jasenovac", "prison", "zatvor", "funeral",
             "sahrana", "victims", "žrtve", "corpse", "disaster", "katastrofa"}


def osetljiv_naziv(img: dict, a: dict) -> str:
    """Reč teške teme iz naziva Commons slike koje nema u naslovu ni leadu teksta ("" kad je sve u redu)."""
    from urllib.parse import unquote
    src = (img or {}).get("src", "") + " " + (img or {}).get("link", "")
    if "wikimedia" not in src or (img or {}).get("osoba"):
        return ""
    naziv = fold(unquote(unquote((img.get("link") or img.get("src", "")).split("?")[0].rsplit("/", 1)[-1])).replace("_", " "))
    tekst = fold(a.get("headline", "") + " " + a.get("lead", "")).split()
    for w in naziv.split():
        if w in {fold(x) for x in OSETLJIVO} and _pozicija(w, tekst) is None:
            return w
    return ""
