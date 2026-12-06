"""Poznate greške iz skupa Riznice: provera pre objave mora da ih uhvati."""
from engine import provera


def _a(**k):
    a = {"headline": "", "lead": "", "body": [], "people": [], "image": {}, "section": "politika"}
    a.update(k)
    return a


def test_slika_osobe_van_naslova():
    a = _a(headline="Ivanović o budžetu", people=["Aleksandar Ivanović"],
           image={"src": "https://upload.wikimedia.org/x/Oliver_Ivanovic.jpg", "osoba": "Oliver Ivanović"})
    a["headline"] = "Ministar o budžetu"
    assert any(x["tip"] == "slika" for x in provera.proveri(a))


def test_chevrolet_nova():
    a = _a(headline="Vilson traži da se ispita prodaja N1 i Nove",
           image={"src": "https://upload.wikimedia.org/wikipedia/commons/a/ab/1987_Chevrolet_Nova.jpg"})
    assert any("predmet" in x["opis"] for x in provera.proveri(a))


def test_ime_u_dve_verzije():
    a = _a(headline="Saopštenje", people=["Radomir Sajčić"])
    n = provera.proveri(a, {"Radomir Saičić": 30, "Radomir Sajčić": 1})
    assert any(x["tip"] == "ime" for x in n)


def test_broj_iz_naslova():
    a = _a(headline="Skoro 300 nesreća za vikend", lead="Policija je zabeležila više nesreća.")
    assert any(x["tip"] == "broj" for x in provera.proveri(a))


def test_ispravan_tekst_bez_nalaza():
    a = _a(headline="Saičić: 300 novih radnih mesta", lead="Radomir Saičić najavio je 300 radnih mesta.",
           people=["Radomir Saičić"], image={"src": "foto/skupstina.jpg", "ilustracija": True, "local": True})
    assert provera.proveri(a, {"Radomir Saičić": 30}) == []


def test_auto_u_tekstu_o_autima_nije_greska():
    a = _a(headline="Ford povlači 700.000 vozila", lead="Ford povlači vozila.", tags=["Ford"],
           image={"src": "https://upload.wikimedia.org/x/Ford_Bronco_Sport.jpg"})
    assert not any(x["tip"] == "slika" for x in provera.proveri(a))
