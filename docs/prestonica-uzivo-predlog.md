# Prestonica UŽIVO: predlog i opis

## Šta je

Stranica `uzivo.html` je naš kanal vesti koji radi u pregledaču, bez ijednog video fajla. Levo je ekran 16:9 (na telefonu uspravno viši ekran, položeno preko celog prikaza), desno je **Live dnevnik**: vremenska linija najnovijih vesti koja se sama dopunjuje.

Na ekranu se neprekidno smenjuju najnovije vesti (do 20), svaka 7 do 9 sekundi, u stilu skice na papiru:

- linije se iscrtavaju kao rukom (SVG), naslov stiže reč po reč, uvod je donja traka, uz rubriku, vreme objave i imena izvora;
- fotografija vesti stoji u okviru skice, uvek sa potpisom autora (i oznakom "Ilustracija" kad je to ilustracija);
- kad vest nema fotografiju, crta se apstraktna ilustracija po rubrici (kupola Skupštine, grafikon, lopta, globus, knjiga, novine, karta Srbije), nikad ljudi;
- prelazi su "mastilo" preko ekrana ili okretanje lista; hronika uvek ide mirnim prelazom;
- svakih pet vesti ide kartica **Ukratko** (pet najnovijih naslova), na kraju kruga kratka špica;
- stalno su na ekranu oznaka UŽIVO sa satom (Beograd) i traka sa najnovijim naslovima;
- kad Skupština zaseda uživo, u uglu se pojavljuje zvanični YouTube prenos (youtube-nocookie) sa oznakom "Skupština uživo".

Kontrole: pauza, prethodna, sledeća, tihi zvuk sata (isključen dok ga čitalac ne uključi, pravi se u pregledaču), ceo ekran. Tastatura: razmak, strelice, F. Klik na naslov otvara vest.

## Kako radi

- Pri svakoj izgradnji sajta (na 15 minuta) pravimo mali `uzivo.json`: 30 najnovijih vesti (naslov, uvod, adresa, vreme, rubrika, izvori, fotografija i potpis) i stanje prenosa Skupštine.
- Stranica na svaki minut proverava `uzivo.json`. Nova vest odmah ulazi u program kao sledeća (oznaka "Upravo stiglo") i na vrh dnevnika, bez osvežavanja stranice.
- Naslov i uvod idu od reči do reči, ništa se ne prepisuje. Kad je uvod dug, prikazuje se prva cela rečenica.
- Kad kartica nije vidljiva, program staje; smanjeno kretanje (podešavanje telefona) dobija samo pretapanje, bez crtanja. Radi i u tamnoj temi.

## Trošak

**Nula po gledanju.** Nema renderovanja videa, nema AI poziva dok neko gleda, nema strimovanja. Sve je obična stranica (HTML, CSS, SVG i malo JavaScript-a) koju već služi GitHub Pages. Jedini dodatak je `uzivo.json` od nekoliko desetina kilobajta.

## Pravila koja program poštuje

Bez AI lica i bez AI voditelja; bez snimaka drugih televizija (samo ugrađen originalni YouTube sa originalnog kanala); fotografije samo iz zvaničnih izvora sa potpisom; citati od reči do reči; uvek imena izvora; hronika bez senzacije; maloletnici se ne prikazuju. "Senzacija" je samo ritam i dizajn, nikad naslov.

## Sledeći koraci (predlog)

1. **Vertikalni video za Instagram i YouTube Shorts**: iste scene snimiti u 9:16 (Playwright snima stranicu, ffmpeg sklapa), kroz postojeći tok za objave. Trošak samo pri pravljenju, ne po gledanju.
2. **Večernji pregled od 5 minuta**: u 20h automatski sastaviti najvažnije vesti dana (po važnosti, ne samo najnovije) u isti program, sa posebnom špicom.
3. **Zvanični snimci**: u program ubaciti kratke originalne YouTube snimke sa zvaničnih kanala (Skupština, Vlada, klubovi, institucije), ugrađene sa jasnim potpisom kanala.
4. **Glas po želji čitaoca**: postojeći "Slušaj tekst" može da čita naslov i uvod dok se scena prikazuje (bez lica, samo glas, uz oznaku).
5. **Ugradnja na naslovnu**: mali ekran UŽIVO u bočnoj koloni naslovne, sa linkom na celu stranicu.
