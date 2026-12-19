> **ZAKON 4, KVALITET (Daniel 19.12.2026):** nijedna mutna, mala ili amaterska slika ni snimak. Pre rendera: `python3 tools/reels/kvalitet.py --ceo-ekran <fajlovi>` mora da kaže OK za svaki fajl (izlaz 4 = loše). Nikad ne uvećavaj malu sliku.

> **TRI ZAKONA (Daniel 19.12.2026), ispred svega:** 1) lice samo GLAVNE osobe naslova, 100% (nikad osoba iz teksta, nikad imenjak); 2) niko nikad nije isečen, kadriranje na lica u svakom formatu; 3) prvo uživo snimak događaja, pa današnji snimak, pa današnja fotografija, pa najnovija, tek onda foto-banka i stok. Detalji: /mnt/project-files/redakcija-alati/PRAVILA-VIZUAL.md odeljak 0.

# Prestonica uživo v2 (od 9.12.2026)

Daniel, 9.12.2026: stari rils je izgledao "previše AI, kao loša igrica". Novi izgled: prave fotografije i snimci preko celog ekrana, ozbiljne grafike sa podacima, jak uvod sa brendom "PRESTONICA. UŽIVO", nijedan tekst ne seče i ništa se ne preklapa.

## Raspored (540x960, x2 = 1080x1920, 30 fps)
- Pozadina: snimak ili fotografija preko celog ekrana (Ken Burns, udar zumom na početku vesti), gradacija, zrno.
- Traka gore y 116 (UŽIVO, PRESTONICA., sat), trake napretka y 154, potpis fotografije y 164.
- Sve je centrirano i simetrično oko x 270. iPhone odseca ~49 px levo i desno (telefon je uži od 9:16), a ikone Instagrama su desno od x ~435 ispod y ~560. Gornji deo x 56..484, donji deo (titl, naslov) x 105..435.
- Grafika y 182..480 (okvir 438x316, skaliran 0,94), titl u dva reda y 496..578 (prvi red ostaje dok se čita drugi, izgovorene reči bele, sledeće prigušene, aktivna žuta), naslov vesti y 594..750, centriran, text-wrap balance.
- PLANETA "Isečci" (Daniel 17.12.2026: "Ova prva verzija iseći mi je najbolja ... koristi nju za dalje. I sve drugo na istom formatu"), mapa.js:
  - Uvod (~4,8 s za 4 vesti, ~4,2 s za 2): planeta levo, vesti u isečcima oko nje (fotografija + broj, mesto, "kratko"), čiode na mestima vesti, zaron do mesta prve vesti, kartica 01 izlazi iz čiode i otvara vest preko celog ekrana.
  - Prelaz između vesti: vest se skupi u karticu i vrati u svoju čiodu, let po mapi do sledećeg mesta (crvena ruta ostaje), traka sa svim mestima i "SLEDEĆE · MESTO", kartica sledeće vesti izlazi iz čiode i otvara vest. Titl ostaje i preko mape.
  - Odjava: kamera se povuče na planetu sa celom rutom dana, PRESTONICA., "Sve vesti, uživo", prestonica.rs, "Link je u biografiji".
  - Karta: svet.json (world-atlas 50m, Srbija sa Kosovom jednim obrisom). Mesta: mesta.json (~200 gradova Srbije, regiona i sveta).
- Muzika: muzika_planeta.py pravi partituru po istim vremenima (bit od prvog kadra, udar na svaki isečak, uspon u zaron, udari na dolasku i otvaranju vesti, bram u odjavi); podloga (zvuk.podloga) ulazi sa prvom vešću ispod glasa. Folder zvuk.dir više nije potreban.

## Koraci
1. Vesti, naracija i glas kao u ../README.md (koraci 1 do 4). Naracija 60 s: priča ~28 do 32 reči. Uvod: "Prestonica uživo. Četiri priče, jedan minut." Odjava: "Sve vesti, uživo, na prestonica tačka rs."
2. words.json: [{"w","s","e"}] po segmentu, reči napiši kako treba da stoje na ekranu (EPS, 15., 20, 2028.), broj reči isti kao u govoru. Uvod (glas_00) nema titl.
3. Mediji (folder media/ u radnom folderu), po vesti 2 do 3 kadra, prvo stvarno mesto ili institucija:
   - Snimci: vidIQ vidiq_find_broll daje direktne Pexels mp4 linkove (curl -L). Pixabay je blokiran. Ootto stock_fetch fajlovi se ne mogu preuzeti.
   - Fotografije stvarnih mesta: Wikimedia Commons. API iz kontejnera daje 429: metapodatke uzmi preko Apify apify--web-fetch, sliku preuzmi kao thumb URL (upload.wikimedia.org/wikipedia/commons/thumb/../1280px-Ime.jpg). Licenca u potpis.
   - Nikad: AI lik stvarne osobe, TV snimci, policija/vojska iz druge države prikazana kao naša. Stock snimak dobija "· ilustracija" u potpisu.
4. spec.json po primeru primer-spec.json. Svaka vest ima i "mesto" (ime kao u mesta.json, npr. "Valjevo", "Barič", "Brisel"; za nepoznato mesto dodaj "ll": [lon, lat], inače napravi.py staje sa MESTO NEPOZNATO) i "kratko" (2 do 5 reči za isečak i karticu, npr. "Požar u fabrici Krušik"). Mesto je gde se vest dešava, ne gde je izjava data. Opciono "uvod_min" (s). Kadar: {src, od (s od početka vesti), ss (početak snimka) ili pan (l, r, in, out za fotografiju), potpis}. Grafike (grafike.js): imena, struja, mapa, linija, osobe (prave fotografije 1 do 2 osobe iz vesti, uz jednu osobu do dva broja), brojke (do tri reda broj + opis), naselja (oznake mesta koje se pale dok se izgovaraju); vremena t_* uskladi sa rečima naracije. Za nov tip vesti dodaj novu funkciju GR.ime u grafike.js, sa klasom gz na svakom delu.
5. PREGLED=1.6,8,20 python3 tools/reels/v2/napravi.py <folder> pa pogledaj pregled_XX.jpg.
6. PROVERA=1 python3 tools/reels/v2/napravi.py <folder>: mora da ispiše "PROVERA: sve u redu" (sigurna zona, sečenje teksta, izlazak iz grafike, preklapanja, na svakih 0,1 s).
7. python3 tools/reels/v2/napravi.py <folder> pravi rils.mp4 (~6 do 10 min). Zvuk: podloga A-puls ispod glasa, stinger logo na početku i kraju, zvuk prelaza, udari iz spec "udari"; glas -16 LUFS, ukupno -14 LUFS.
8. Objava i upis u data/rilsovi.json kao u ../README.md (koraci 7 i 8).

## Zamke
- Svi mediji su u #mw (z-index 1); ne davati sloju preko z-index koji bi prešao gornju traku.
- Bez backdrop-filter na panelima (Chromium pravi mrlje na snimku ekrana).
- Ulaz delova grafike samo skaliranjem iz centra (inn), ne pomeranjem van okvira.

## Vizual (Daniel, 9.12.2026, obavezno)
- Osoba iz vesti: pravi snimak ili prava fotografija baš te osobe (zvanični nalog, sajt institucije, Commons sa slobodnom licencom), pa prava slika institucije (tužilaštvo, sud, MUP, Skupština) iz foto-banke /mnt/project-files/foto-banka/katalog.json.
- Sport: pravi snimak sa te utakmice i igrača sa zvaničnih naloga lige i klubova (EuroLeague, KK Crvena zvezda, KK Partizan, Olympiacos BC, ABA liga, FSS, UEFA, FIBA), preuzet preko Composio sandboxa i yt-dlp, kredit "Video: <nalog>". Grafike terena i prazni tereni su zabranjeni. TV prenos sa logom TV kuće i dalje ne.
- Ceo spisak: /mnt/project-files/redakcija-alati/PRAVILA-VIZUAL.md.

## Kadar po licu (Daniel, 16.12.2026: "svuda uvijek cijelu sliku, ne samo delić ... ali optimalizovano, ne da je iseckano")
- Svaka fotografija sa licem se pre rendera kadrira preko ../kadar.py (OpenCV YuNet, model u ../modeli/yunet.onnx): lice celo, oko 30 % visine ekrana, preko celog ekrana; tesan portret se blago umanji i ivice popuni zamućena ista fotografija. Snimci se seku oko lica umesto oko sredine.
- U kadar uvek ide ORIGINALNA fotografija u najvećoj veličini, nikad unapred isečena ili složena na zamućenu pozadinu.
- Ručno: "fokus": [x, y] (0..1 u originalnoj fotografiji) kad je vest o jednoj od više osoba, "fokus_y" za visinu lica, "fx" (0..1) za snimak, "bez_kadra": true za stari način.
- Isti modul koriste v4 (Instagram redakcija, stori), tools/redakcija/v4video.py i karusel; pravilo je u /mnt/project-files/redakcija-alati/PRAVILA-VIZUAL.md tačka 4.
