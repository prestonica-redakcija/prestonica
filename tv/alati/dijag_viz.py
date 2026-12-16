import sys, logging
logging.basicConfig(level=logging.INFO)
sys.path.insert(0, "/data/dgtest")
import dnevnik as D
for c in ["UCghngrfQwzJ4aaPZ-UgNIZQ", "UCMcEyUEVMBONmsi-JoQM_eg"]:
    D.ZVANICNI[c] = "x"
prica = "Odbor za Kosovo i Metohiju Narodne skupštine trebalo je da se sastane sa ruskim ambasadorom Aleksandrom Bocan-Harčenkom, ali je poseta odložena, prenosi Tanjug."
k = D.yt_svi("ruski ambasador Bocan-Harčenko Skupština")
print("kandidati:", [(x["kanal"], x["naslov"][:50], x["datum"]) for x in k])
d = D.oceni_snimke(prica, k)
print("dobri:", [(x["kanal"], x["naslov"][:50], x["id"]) for x in d])
