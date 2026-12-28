# Tester: stalna provera Prestonice (od 8.12.2026)

Daniel, 8.12.2026: agent koji ceo dan testira platformu, detaljno, ali bez trošenja tokena bez potrebe, i koga uvek vidi uživo.

## Dva sloja
1. **Automatska provera, bez AI-ja** (`.github/workflows/tester.yml`, na svaka 3 sata, besplatno):
   `tools/qa/proveri.py` otvara naslovnu, rubrike, uživo, video, mreže, ankete, analize, ličnosti, Skupštinu, O nama,
   dve najnovije vesti i jedan video, na telefonu (390 px), tabletu (820 px) i računaru (1440 px), u svetlom i tamnom režimu.
   Beleži: bežanje stranice u stranu, tekst preko teksta, elemente van ekrana, slike koje se ne učitavaju, prazne kartice,
   premala dugmad za prst, greške u kodu, neuspele zahteve, sporo učitavanje (preko 4 s), komentare, svežinu vesti
   (najnovija starija od 90 min = kvar), RSS, mapu sajta i vezu AI asistenta.
   Svaki nalaz ima stalan `id`; `novo: true` samo kad se pojavi prvi put. Izlaz: `data/qa/izvestaj.json`.
2. **AI agent "Tester"** (zakazani zadatak u Claudeu, jednom dnevno): čita samo izveštaj. Ako nema novih nalaza ni kvarova,
   samo osveži karticu u Komandi i završava (malo tokena). Inače proverava najviše 5 nalaza, sa snimkom ekrana,
   ispravlja kod na grani `tester-<datum>`, otvara PR i javlja u Komandu.

## Težine
- `kvar`: nešto ne radi ili se ne vidi (slike, greške u kodu, stranica beži u stranu, komentari, svežina, asistent).
- `upozorenje`: izgled i udobnost (preklapanje, mala dugmad, sporo).

## Brzo ručno
`python3 tools/qa/proveri.py --brzo` (4 stranice + 3 vesti/videa) ili bez `--brzo` za sve.
