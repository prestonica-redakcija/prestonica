# Prestonica: jedinstveni brend za sve objave

Daniel, 16.12.2026: "sve pod istom šablonom ... ne sme da vidim razlike u kvalitetu ni po šablonu, ni po simetričnosti, ni po fontu, ni po ničemu." Ovaj dokument je jedini izvor. Vrednosti u kodu: `tools/redakcija/brend.py`. Pravila o slici i snimku: `/mnt/project-files/redakcija-alati/PRAVILA-VIZUAL.md`.

## 1. Boje (svuda iste)
| Uloga | HEX | Gde |
|---|---|---|
| Teget, osnova | #0D1730 | pozadina kartica, ploče, TV |
| Najtamnija | #060B1A | prelazi, ploča imena |
| Crvena, akcenat | #D62638 | tačka u logotipu, nadnaslov, traka uz ime, dugme |
| Čelik, sekundarni tekst | #96A8CE | datum, funkcija, adresa |
| Linija | #283A66 | linije, napredak |
| Bela | #FFFFFF | naslovi, titl |
Hronika: akcenat #384E86 umesto crvene. Žuta samo u titlu rilsa v2 (reč koja se izgovara).

## 2. Fontovi
- Logotip PRESTONICA: Playfair Display ExtraBold + crvena tačka (u PIL-u `tools/redakcija/fonts/PlayfairDisplay-latin.woff2`). Do 17.12. Instagram i YouTube kartice su koristile DejaVu Serif: zamenjeno.
- Naslovi: Inter Display Bold/ExtraBold. Tekst, titl, ime: Inter SemiBold/Medium. TV: Inter Tight (ista porodica).
- Datum i rubrike: velika slova, razmak slova 1.6 do 2.4 px.

## 3. Formati i bezbedne zone
| Format | Veličina | Levo / desno | Gore / dole | Gde |
|---|---|---|---|---|
| reel / short | 1080x1920 | 150 / tekst do x 870 ispod y 1120 | 262 / 1480 | IG rils, YouTube Short, video dana |
| story | 1080x1920 | 150 / 930 | 262 / 1480, dugme 1640..1760 | IG stori sa linkom |
| feed 4:5 | 1080x1350 | 96 / 984 | 72 / 1278 | karusel |
| kvadrat | 1080x1080 | 72 / 1008 | 52 / 1028 | YouTube objave u zajednici |
| široko | 1920x1080 | 120 / 1800 | 72 / 1008 | YouTube video, X video, portal, TV |
| og | 1200x630 | 64 | 48 / 582 | slika linka na portalu |
Mreža profila na Instagramu pokazuje sredinu 3:4 (y 240..1680): naslov i lice uvek tu.

## 4. Snimak u kadru: ništa se ne seče
- Vodoravan snimak u 9:16: cela širina 1080, ispod i iznad isti snimak zamućen i zatamnjen preko celog ekrana ("široka pozadina"). Nikad isecanje na kvadrat ili na lice.
- Uspravan snimak u 16:9: cela visina, sa strane ista široka pozadina.
- Fotografija: kadar.py (lice celo, ivice popunjene istom fotografijom), PRAVILA-VIZUAL tačka 4.

## 5. Elementi koji su svuda isti
Zaglavlje (logotip, datum, rubrika desno), crveni čip teme, ploča imena (crvena traka, ime Inter Display, funkcija čelik), "IZVOR: <zvaničan nalog>" malim slovima, titl u dva reda, podnožje sa linijom napretka i prestonica.rs, kartica kraja sa dugmetom "Pročitaj ceo tekst".

## 6. Video i zvuk (jedno podešavanje za IG, YouTube, X)
H.264 High, yuv420p, 30 fps, CRF 18, AAC 48 kHz 192 kb/s stereo, glasnoća -14 LUFS (TP -1.5), movflags faststart. Rils/Short do 3 min (IG i YouTube dozvoljavaju), preporuka 45 do 110 s.

## 7. Šabloni i stanje usklađenosti (17.12.2026)
| Šablon | Gde | Usklađen |
|---|---|---|
| prestonica_v4.py (rils, stori) | /mnt/project-files/redakcija-alati | da, logotip Playfair od 17.12. |
| v4video.py | tools/redakcija | da, margine 150/870 (bile 70/930) i logotip |
| izjave_dana.py (video dana) | tools/redakcija | da, uvozi brend.py |
| rils v2 (30/60 s) | tools/reels/v2 | da, boje #D62638 / #0D1730 (bile #E0283C / #0B1428) |
| TV program | tv/program | da, boje ujednačene |
| yt_kartica.py (YouTube objave) | /mnt/project-files/yt-objave | da, logotip Playfair |
| prestonica_kartice.py (karusel) | baza redakcija/dizajn_v4 | boje i fontovi isti; logotip proveriti pri sledećoj izmeni |
Nov šablon uvozi `brend.py`; ne prepisuje vrednosti ručno.
