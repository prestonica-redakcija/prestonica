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


# --- Daniel 19.12.2026: slika 100% vezana za vest ---
from engine.subjekat import glavna_osoba, slika_odgovara  # noqa: E402


def test_isto_prezime_druga_osoba():
    a = _a(headline="Danijela Amodei iz Antropika najbogatija je Amerikanka", people=["Danijela Amodei", "Dario Amodei"],
           image={"src": "https://upload.wikimedia.org/x/Dario_Amodei.jpg", "osoba": "Dario Amodei"})
    assert glavna_osoba(a) == "Danijela Amodei"
    assert any(x["tip"] == "slika" for x in provera.proveri(a))


def test_osoba_iz_tela_ne_daje_lice():
    a = _a(headline="Milo Lompar: glasao sam 25. oktobra", people=["Milo Lompar", "Bojan Pajtić"],
           image={"src": "https://upload.wikimedia.org/x/Pajtic.jpg", "osoba": "Bojan Pajtić"})
    assert any(x["tip"] == "slika" for x in provera.proveri(a))


def test_druga_osoba_u_naslovu_ne_daje_lice():
    a = _a(headline="Zalužni podneo ostavku, Zelenski najavio imenovanja", people=["Valerij Zalužni", "Volodimir Zelenski"])
    assert not slika_odgovara("Volodimir Zelenski", a) and slika_odgovara("Valerij Zalužni", a)


def test_padez_u_naslovu():
    a = _a(headline="Vučiću stigla poruka iz Brisela", people=["Ana Brnabić", "Aleksandar Vučić"],
           image={"src": "https://pbs.twimg.com/x.jpg", "osoba": "Aleksandar Vučić"})
    assert provera.proveri(a) == []


def test_kratko_prezime_trazi_ime():
    a = _a(headline="Mali brod potonuo kod Ade", people=["Siniša Mali"])
    assert glavna_osoba(a) == ""


def test_tema_mora_u_naslov_i_strano_pismo():
    from engine.subjekat import strano_pismo, tema_u_naslovu
    a = _a(headline="Novi red vožnje Srbijavoza: manje polazaka za Novi Sad")
    assert not tema_u_naslovu("EXPO 2027", a)
    assert tema_u_naslovu("Novi Sad", a)
    assert strano_pismo({"src": "https://upload.wikimedia.org/wikipedia/commons/8/83/%E6%A8%AA%E6%B5%9C.jpg"})
    assert not strano_pismo({"src": "https://upload.wikimedia.org/x/%D0%91%D0%BE%D1%98%D0%B0%D0%BD.jpg"})


def test_logor_uz_crveni_krst():
    from engine.subjekat import osetljiv_naziv
    a = _a(headline="Crveni krst Mali Iđoš: predsednica podnela ostavku")
    img = {"src": "https://thumb.wikimedia.org/x/Crveni_Krst_concentration_camp_03.jpg",
           "link": "https://commons.wikimedia.org/wiki/File:Crveni_Krst_concentration_camp_(2024-09-05)_03.jpg"}
    assert osetljiv_naziv(img, a) == "concentration"
    b = _a(headline="Godišnjica logora Crveni krst u Nišu", lead="Obeležena godišnjica koncentracionog logora (concentration camp).")
    assert osetljiv_naziv(img, b) == ""
    assert osetljiv_naziv({"src": "https://upload.wikimedia.org/x/Camp_Nou.jpg"}, _a(headline="Barselona slavila")) == ""


def test_kvalitet_mutna_i_mala():
    import random
    from PIL import Image, ImageDraw
    from engine.kvalitet import proveri_sliku
    random.seed(0)
    im = Image.new("RGB", (1600, 1000), "white")
    d = ImageDraw.Draw(im)
    for _ in range(400):
        x, y = random.randint(0, 1590), random.randint(0, 990)
        d.rectangle([x, y, x + random.randint(2, 40), y + random.randint(2, 40)], fill=(random.randint(0, 255),) * 3)
    assert proveri_sliku(im)["ok"]
    assert not proveri_sliku(im.resize((160, 100)).resize((1600, 1000)))["ok"]   # razvučena mala slika
    assert not proveri_sliku(im.resize((600, 375)))["ok"]                         # mala rezolucija
