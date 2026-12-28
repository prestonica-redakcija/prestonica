"""Od dva prepisa iste sednice pravi izjave za pretragu.

Osnova je naš prepis (faster-whisper large-v3-turbo, tw-*.jsonl), a prepis uživo (ElevenLabs Scribe, reci-*.jsonl) je kontrola:
  - reč koje nema u rečniku menja se rečju iz drugog prepisa, ako liči; isti koren sa drugim nastavkom takođe
  - ijekavica se vraća u ekavicu, "odgovorit ću" u "odgovoriću"
  - ručne ispravke iz sednica.yaml idu na kraju
Izjava je sigurna (ok) samo ako se prepisi slažu bar 85 %, nema razlike u negaciji i nema nepoznatih reči.
Zašto dva: prepis uživo ume da izgubi "nisu" ili "nije", a time se smisao izjave okrene.
"""
import difflib
import json
import os
import re
import unicodedata
from pathlib import Path

import recnik

NEG = {"ne", "nije", "nisu", "nisam", "nismo", "niste", "nece", "necu", "necemo", "necete", "nema", "nemamo", "nemaju", "nemam", "nemate",
       "ni", "bez", "nikad", "nikada", "niko", "nista"}
POSTAPALICE = {"uhm", "aa", "erm", "ovaj", "a", "eh", "khm"}
EKAV = {"također": "takođe", "prije": "pre", "poslije": "posle", "vrijeme": "vreme", "uvijek": "uvek", "cijeli": "celi", "dvije": "dve",
        "htio": "hteo", "želao": "želeo", "financijskom": "finansijskom", "twinning": "Twinning"}
KOJI = {"koji", "koja", "koje", "koju", "kojem", "kojima"}
# prave reči i imena kojih nema u rečniku; za jednu sednicu dopuna ide u sednica.yaml (imena)
IMENA = {"Twinning", "geronto", "Barič", "Bariču", "Baričem", "Meita", "queer", "SOZIS", "Prva", "Stojiljković", "Ziđin", "kvir", "UKP", "UKPu",
         "Motić", "Ekspo", "Facebooku", "Zagorka", "Temua", "Dolovac", "Raškoj", "Prizrenskoj", "raškoprizrenskoj", "Stamenkovski", "kol", "DRI",
         "Igrec", "polurečenicu", "kontraproduktivnu", "potkapacitirana", "usmeravateljima", "itekako", "odreda", "Golaje", "Četinac",
         "imovinsko", "PRM"}
CIR = dict(zip("абвгдђежзијклљмнњопрстћуфхцчџш", ["a", "b", "v", "g", "d", "đ", "e", "ž", "z", "i", "j", "k", "l", "lj", "m", "n", "nj", "o", "p",
                                                   "r", "s", "t", "ć", "u", "f", "h", "c", "č", "dž", "š"]))


def norm(s: str) -> str:
    s = s.lower().replace("đ", "dj")
    return re.sub("[^a-z0-9]", "", "".join(c for c in unicodedata.normalize("NFD", s) if not unicodedata.combining(c)))


def _ek(s: str) -> str:      # samo za poređenje: ijekavica grubo u ekavicu
    return re.sub("ije|je", "e", s)


def _lat(s: str) -> str:
    return "".join(CIR.get(c) or (CIR[c.lower()].capitalize() if c.lower() in CIR else c) for c in s)


def _nas_prepis(d: Path) -> list[dict]:
    out = []
    for f in sorted(d.glob("tw-*.jsonl"), key=lambda f: int(re.findall(r"(\d+)\.jsonl", f.name)[0])):
        for x in map(json.loads, f.read_text(encoding="utf-8").splitlines()):
            t = _lat(x["t"]).strip()
            if not t:
                continue
            if not x["t"].startswith(" ") and out and re.match(r"^[^\w]", t):
                out[-1]["t"] += t
                continue
            out.append({**x, "t": t})
    return out


def _uzivo(d: Path) -> list[dict]:
    f = next(iter(d.glob("reci-*.jsonl")))
    return [x for red in f.read_text(encoding="utf-8").splitlines() if red.strip() for x in json.loads(red)["reci"] if x["t"].strip()]


def _kao(t: str, u: str) -> str:
    """Reč u sa velikim slovom i interpunkcijom reči t."""
    k = re.sub(r"^\W+|\W+$", "", u)
    if t[:1].isupper():
        k = k[:1].upper() + k[1:]
    elif k[:1].isupper() and k[1:].islower() and recnik.ok(k.lower()):
        k = k.lower()
    return k + re.search(r"\W*$", t).group()


def _slicno(a: str, b: str) -> float:
    return difflib.SequenceMatcher(None, a, b).ratio()


def _ekavski(u: str, t: str) -> str:
    for z in ("ije", "je"):
        e = u.replace(z, "e")
        if e != u and recnik.ok(e) and _slicno(norm(e), norm(t)) > _slicno(norm(u), norm(t)):
            return e
    return u


def _zameni(w: list[dict], sc: list[dict], ops: list) -> dict[int, str]:
    """Ispravlja naš prepis prema prepisu uživo; vraća parove reči za kasniju proveru velikog slova."""
    zam = {}
    for o, a1, a2, b1, b2 in ops:
        if o != "replace":
            continue
        for i in range(a1, a2):
            t = w[i]["t"]
            if recnik.ok(t):
                continue
            naj = None
            for n in (1, 2, 3):
                for j in range(b1, b2 - n + 1):
                    u = [q["t"].strip() for q in sc[j:j + n]]
                    if any("-" in q or not recnik.ok(q) for q in u):
                        continue
                    r = _slicno(norm(t), "".join(_ek(norm(q)) for q in u))
                    if r >= .62 and (naj is None or r > naj[0] + .03 * n):
                        naj = (r, u)
            if naj:
                zam[i] = [_ekavski(q, t) for q in naj[1]]
    par = {}
    for o, a1, a2, b1, b2 in ops:
        if o == "equal" or a2 - a1 == b2 - b1:
            for k in range(a2 - a1):
                par[a1 + k] = sc[b1 + k]["t"].strip()
        if o != "replace" or a2 - a1 != b2 - b1:
            continue
        for i, j in zip(range(a1, a2), range(b1, b2)):      # isti koren, drugi nastavak: prepis uživo bolje čuje kraj reči
            if i in zam:
                continue
            t, u = w[i]["t"], sc[j]["t"].strip()
            nt, nu = norm(t), norm(u)
            if nt in NEG or nu in NEG or "-" in u or not recnik.ok(u) or not nu.isalpha() or not nt.isalpha():
                continue
            p = len(os.path.commonprefix([nt, nu]))
            if p >= 3 and p >= min(len(nt), len(nu)) - 2 and max(len(nt), len(nu)) - p <= 3:
                u = _ekavski(u, t)
                if norm(u) in KOJI and not nt.startswith("koj"):
                    continue
                zam[i] = [u]
    for i, u in zam.items():
        w[i]["t"] = _kao(w[i]["t"], " ".join(u))
    return par


def _doteraj(w: list[dict], par: dict[int, str]) -> None:
    for i in range(1, len(w)):
        t, p, u = w[i]["t"], w[i - 1]["t"], par.get(i, "")
        if t[:1].isupper() and u[:1].islower() and recnik.ok(t.lower()) and (p[-1] not in ".?!" or p.endswith("...")):
            w[i]["t"] = t[0].lower() + t[1:]
            if p.endswith("..."):
                w[i - 1]["t"] = p[:-3]
    for x in w:
        k = re.sub(r"\W", "", x["t"]).lower()
        if k in EKAV:
            x["t"] = _kao(x["t"], EKAV[k])
        elif " " not in x["t"] and "je" in k:
            for e in (re.sub("ije(?=.)", "e", k), re.sub("(?<![nl])je(?=.)", "e", k), re.sub("lje(?=.)", "le", k)):
                if e != k and recnik.ok(e) and norm(e) not in NEG and len(e) > 2:
                    x["t"] = _kao(x["t"], e)
                    break
        x["t"] = re.sub(r"(?i)(roditelj\w+)-(negovatelj)", r"\1 \2", x["t"].replace("Barić", "Barič"))
    for i in range(len(w) - 1):
        a, b = w[i]["t"], w[i + 1]["t"]
        kb = re.sub(r"\W", "", b).lower()
        if kb in ("ću", "ćeš", "će", "ćemo", "ćete") and re.fullmatch(r"\w+", a):
            kraj = re.search(r"\W*$", b).group()
            if a.lower().endswith(kb) and len(a) > len(kb) + 2:
                w[i]["t"], w[i + 1]["t"] = a + kraj, ""
            elif a.endswith("t") and recnik.ok(a[:-1] + kb):
                w[i]["t"], w[i + 1]["t"] = a[:-1] + kb + kraj, ""


def _ispravi(w: list[dict], ispravke: list[str]) -> tuple[set[int], set[int]]:
    """Ručne ispravke "pogrešno > tačno"; "?" na početku ostavlja upozorenje uz izjavu. Vraća (ispravljene, sumnjive) reči."""
    dirnuto, sumnja = set(), set()
    for red in ispravke:
        a, b = red.split(" > ")
        q = [norm(z) for z in a.split()]
        T = [(i, norm(z)) for i, x in enumerate(w) for z in x["t"].split()]
        for k in range(len(T) - len(q) + 1):
            if [z for _, z in T[k:k + len(q)]] == q:
                idx = sorted({i for i, _ in T[k:k + len(q)]})
                w[idx[0]]["t"], w[idx[0]]["e"] = b, w[idx[-1]]["e"]
                for i in idx[1:]:
                    w[i]["t"] = ""
                dirnuto |= set(idx)
                if a.startswith("?"):
                    sumnja.add(idx[0])
                break
        else:
            print("ISPRAVKA NIJE NAĐENA:", red)
    return dirnuto, sumnja


def sastavi(d: Path, s: dict, gov: dict, razlike: Path | None = None) -> list[dict]:
    """Izjave jedne sednice, vremena u sekundama našeg snimka. razlike = fajl u koji ide tekst sa razlikama za čitanje."""
    w, sc = _nas_prepis(d), _uzivo(d)
    kljuc = lambda L: [_ek(norm(x["t"])) for x in L]
    B = kljuc(sc)
    par = _zameni(w, sc, difflib.SequenceMatcher(None, kljuc(w), B, False).get_opcodes())
    _doteraj(w, par)
    imena = IMENA | set(s.get("imena") or [])
    nepoznate = {i for i, x in enumerate(w) if " " not in x["t"] and not recnik.ok(x["t"]) and re.sub(r"\W", "", x["t"]) not in imena}
    A = kljuc(w)
    dirnuto, sumnja = _ispravi(w, s.get("ispravke") or [])
    nepoznate = nepoznate - dirnuto | sumnja
    slaze, negacija = [False] * len(A), set()
    for o, a1, a2, b1, b2 in difflib.SequenceMatcher(None, A, B, False).get_opcodes():
        if o == "equal":
            slaze[a1:a2] = [True] * (a2 - a1)
            continue
        x, y = ([t for t in L if t in NEG] for L in (A[a1:a2], B[b1:b2]))
        if a1 < len(w) and sorted(x) != sorted(y) and not any(k in dirnuto for k in range(a1, max(a2, a1 + 1))):
            negacija.add(a1)
    if razlike:
        o = []
        for op, a1, a2, b1, b2 in difflib.SequenceMatcher(None, kljuc(w), B, False).get_opcodes():
            for i in range(a1, a2):
                if i % 60 == 0:
                    o.append(f"\n@{w[i]['s']:.0f}")
                o.append(w[i]["t"] + ("*" if i in nepoznate else ""))
            if op != "equal" and ((b2 > b1 and a2 > a1) or b2 - b1 > 1 or a2 - a1 > 1):
                o.append("{" + str(a2 - a1) + ":" + " ".join(q["t"].strip() for q in sc[b1:b2])[:160] + "}")
        razlike.write_text(" ".join(o), encoding="utf-8")

    def ko(t):
        k = None
        for a, g in s["red"]:
            if t >= a - .05:
                k = g
        return k

    izjave, cur = [], []

    def zatvori():
        if cur and ko(w[cur[0]]["s"]):
            g, q = ko(w[cur[0]]["s"]), [w[i] for i in cur]
            bitne = [i for i in cur if w[i]["t"] and norm(w[i]["t"]) not in POSTAPALICE]
            sl = sum(slaze[i] for i in bitne) / max(1, len(bitne))
            sumnjivo = any(i in nepoznate or i in negacija for i in cur) or gov[g].get("nep")
            izjave.append({"g": g, "od": round(q[0]["s"], 1), "do": round(q[-1]["e"], 1), "ok": int(sl >= .85 and not sumnjivo),
                           "w": [[z, round(x["s"] + (x["e"] - x["s"]) * n / len(x["t"].split()) - q[0]["s"], 1)]
                                 for x in q for n, z in enumerate(x["t"].split())]})
        cur.clear()

    for i, x in enumerate(w):
        if cur:
            p = next((w[c] for c in reversed(cur) if w[c]["t"]), w[cur[-1]])
            traje = x["s"] - w[cur[0]]["s"]
            if (ko(x["s"]) != ko(p["s"]) or x["s"] - p["e"] > 4 or (p["t"][-1:] in tuple(".?!") and traje > 16)
                    or (p["t"][-1:] == "," and traje > 38)):
                zatvori()
        cur.append(i)
    zatvori()
    recnik.snimi()
    return [x for x in izjave if x["w"]]
