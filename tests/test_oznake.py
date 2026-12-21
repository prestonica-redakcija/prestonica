"""Instagram oznake i pozivi na kolaboraciju (Daniel, 21.12.2026): osoba, njena stranka, nikad imenjak."""
from engine import oznake


def test_osoba_povlaci_stranku():
    r = oznake.za_instagram("Parandilović traži izbore")
    assert r["pominjanja"] == "@milos.parandilovic @novolicesrbije"
    assert r["kolaboracije"] == ["milos.parandilovic", "novolicesrbije"]


def test_poziv_dobija_samo_onaj_o_kome_je_objava():
    r = oznake.za_instagram("Parandilović: Vučić mora da odgovara", glavni=["Miloš Parandilović"])
    assert "@avucic" in r["pominjanja"] and "avucic" not in r["kolaboracije"]


def test_najvise_tri_poziva():
    r = oznake.za_instagram("Aleksić, Đilas, Lazović i Vučić u Skupštini Srbije")
    assert len(r["kolaboracije"]) == 3


def test_imenjak_se_ne_oznacava():
    for t in ("Nikola Vučević postigao 20 poena", "Andrej Vučić na sastanku", "Ponos Srbije", "Milenko Jovanović, glumac"):
        assert oznake.za_instagram(t)["pominjanja"] == "", t


def test_osetljiva_vest():
    t = "Miloš Vučević uhapšen u Novom Sadu"
    assert oznake.za_instagram(t)["upozorenje"]
    r = oznake.za_instagram(t, bez=["Miloš Vučević"])
    assert r["kolaboracije"] == [] and "@milosvucevic" in r["pominjanja"]


def test_dve_strane_svi_ili_niko():
    dva = oznake.za_instagram("Dva ugla", glavni=["Miloš Parandilović", "Aleksandar Vučić"], dve_strane=True)
    assert dva["kolaboracije"] == ["milos.parandilovic", "avucic"]
    jedan = oznake.za_instagram("Dva ugla", glavni=["Nenad Baletić", "Aleksandar Vučić"], dve_strane=True)
    assert jedan["kolaboracije"] == [] and "Nenad Baletić" in jedan["upozorenje"]


def test_mesto_dobija_opstinu_a_student_ne_blokadu():
    assert oznake.za_instagram("Barič: struja vraćena")["kolaboracije"] == ["opstina_obrenovac"]
    assert oznake.za_instagram("Studentski dom bez grejanja")["kolaboracije"] == []


def test_stranke_iz_spiska_postoje():
    spisak = oznake._spisak()
    imena = {o["ime"] for o in spisak}
    assert all(o["stranka"] in imena for o in spisak if o.get("stranka"))
