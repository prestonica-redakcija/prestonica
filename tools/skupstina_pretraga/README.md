# Nova sednica u pretrazi „Ko je šta rekao u Skupštini“

Daniel, 28.12.2026: **nova sednica ulazi u pretragu tek kad on potvrdi ko govori.** Bez polja `potvrdjeno` portal je ne prikazuje.
Sve je besplatno: naš prepis radi lokalno (faster-whisper), a drugi prepis TV server već ima.

## Pravila za imena
1. Ime samo ako ga predsedavajući najavi, govornik se sam predstavi, neko mu se obrati imenom ili piše na ekranu. Lice ili glas nisu dokaz.
2. Inače `nep: true` i „Ime nije potvrđeno“ (ključ `vise-govornika` za žamor i dobacivanje).
3. Uloga i pisanje imena se proveravaju na parlament.gov.rs ili sajtu ministarstva. Saičić, Barič, Baletić.
4. Granica između dva govornika je početak prve reči novog govornika. Kad nije jasna, taj deo ide pod „Ime nije potvrđeno“.

## Koraci
Radni folder: `/mnt/project-files/pretraga-skupstine/sednice/<datum>-<tema>/`. Primer `sednica.yaml` je u svakom postojećem folderu.
Zahteva: `pip install faster-whisper spylls pyyaml pillow numpy`, `ffmpeg`, `gh`.

1. `tools/tv_isecak.sh spisak`: snimljene sednice. Uzima se jedna po jedna, i samo završena.
2. `IZLAZ=<folder> tools/tv_isecak.sh reci <id>` i zatim `IZLAZ=<folder> tools/tv_isecak.sh zvuk <id>` (m4a, od početka snimka).
3. `python3 tools/skupstina_pretraga/pretraga.py prepis <folder> [od] [do]`: oko 3 do 4 puta brže od trajanja; dugačka sednica po delovima od sat vremena.
4. `sednica.yaml`: `id, datum, naziv, kratko, srv, yt, izvor, pomeraj, do, red, ispravke`, po potrebi `napomena, imena, novi_govornici`.
   - `red`: `[[sekunda, ključ govornika], …]`, `null` = deo koji se izostavlja (pauza). Ključevi su u `data/skupstina-pretraga/govornici.json`.
   - `novi_govornici`: `{ključ: {ime, uloga, foto?, nep?}}`.
   - `ispravke`: `"pogrešno > tačno"`, samo kad je sigurno iz oba prepisa ili iz snimka; `?` na početku ostavlja upozorenje uz izjavu.
5. `pretraga.py razlike <folder>`: ceo tekst sa razlikama. Čita se ceo; posebno negacije („nisu“, „nije“, „ne“).
6. Snimak koji se pušta (`yt`) je uvek u našem dizajnu i javan (Daniel, 28.12.2026: „Uvijek moraš da ga urađeš u našem dizajnu,
   da je pod našim brandom i onda uvijek neke live idu“). Sirov snimak se ne otprema na kanal, ni neizlistano. Redom:
   - naš prenos te sednice koji je već na kanalu („SNIMAK – …“);
   - završna verzija Videoteke: workflow `tv-videoteka.yml`, radnja `obradi`, id zvaničnog YouTube snimka, `javno=da`;
   - ako nema ni jednog, sednica čeka.
   `izvor: nas`. `pomeraj` = YouTube vreme minus vreme našeg snimka: zvuk YouTube verzije (`tv_isecak.sh zvuk <YouTube id>`) se uporedi sa
   `zvuk.m4a` na bar 10 mesta od početka do kraja (`pretraga.py pomeraj <folder> <zvuk YouTube verzije>`). Videoteka seče pauze, pa
   `pomeraj` tada ima po red za svaki deo: `[[od sekunde, pomeraj], …]`.
   Kad YouTube traži potvrdu da server nije bot, zvuk našeg javnog snimka daje vidIQ (`extract_audio`, 1 kredit).
   Zvuk sa servera ume da ima rupe, pa vreme prepisa zavisi od toga kako je isečen (22.12. razlika 6 s u drugom delu). Zato na kraju
   prepiši 8-10 kratkih delova NOVOG snimka i uporedi vreme reči sa podacima: dozvoljeno je do 0,3 s.
   `kraj` (neobavezno): sekunda našeg snimka do koje ide završna verzija; izjave posle toga ne ulaze.
7. `pretraga.py slicice <folder>` (samo ako ima mp4 delova sa imenom `…-<od>-<do>.mp4`) i `pretraga.py pregled <folder>`: slika za potvrdu.
8. Danielu ide slika i kartica: ko govori, od kog minuta, šta nije sigurno. Opcije: „Potvrđujem sve“, „Ima greška“, „Ne objavljuj ovu sednicu“.
9. Posle potvrde: `pretraga.py izvezi <folder> <datum potvrde>`, `python3 tests/test_pretraga_skupstine.py`, pa na `main`.
   Pre potvrde se u repo ne dodaje ništa.
