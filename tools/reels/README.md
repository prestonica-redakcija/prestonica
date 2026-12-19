# Prestonica uživo: dnevni rilsovi (60 s i 30 s)

Daniel, 8.12.2026: svaki dan bar jedan rils od 60 s i jedan od 30 s, sa glasom, napravljen od vesti koje su već objavljene na portalu, u istom izgledu kao portal (kontinuitet). Uz svaku vest pokretna scena; gde god može, priča u činovima (storyline) sa animiranim generičkim likovima i linijom vremena.

## Koraci za zadatak
1. Izaberi vesti sa portala (data/articles, poslednjih 12 h, najveći _score/importance, raznovrsne rubrike, bar jedna srpska/beogradska): 60 s = 4 vesti, 30 s = 2 vesti. Ne ponavljaj vesti iz prethodnog rilsa (vidi data/rilsovi.json).
2. Pročitaj ceo članak. Naracija samo iz teksta članka, prepričana, toplo i razgovorno. 60 s: uvod 1 rečenica, vest 35 do 45 reči, odjava. 30 s: vest 25 do 30 reči.
3. Izgovor: skraćenice fonetski po srpskim imenima slova (SNS = "Es-En-Es", EPS = "E-Pe-Es", OVK = "O-Ve-Ka", MUP = "Mup"), brojevi rečima kad su veliki, domen "prestonica tačka rs". Bez anglicizama gde postoji srpska reč.
4. Glas: ElevenLabs creative_generate_speech, voice_id SNefkZFJLHW1rJcS3FU1 ("Prestonica anker B", isti glas kao Prestonica TV), model eleven_v4, generations_count 1, jedan poziv po segmentu (uvod, svaka vest, odjava), na istom flow_id. Tekst bez oznake tona na početku (bez "[toplo, ...]"), isto kao na TV-u. Preuzmi mp3 iz creative_get_flow_run_status (media[].url) u radni folder kao glas_00.mp3 ... glas_NN.mp3; ako rezultat ima "words", sačuvaj ih kao glas_XX.words.json.
   JEDAN GLAS (Daniel, 19.12.2026): "od sutra svaka objava ... Instagram, X, Facebook, YouTube, sve mora da bude sa novim glasom. Stari glas ne želim da čujem više." Stari glas za Instagram tHu19AquETbqcD1EtlLX je samo arhiva u ElevenLabs nalogu (ne briše se), nikad se ne koristi.
5. Napiši spec.json (primer: primer-spec.json) i pokreni: python3 tools/reels/napravi.py <radni_folder>
6. Pogledaj 4 do 6 kadrova (ffmpeg -ss) pre objave: tekst čitljiv, ništa preko titla, scena odgovara vesti.
7. Objava: Ootto (account acc_d2ccb06b791f): request_user_media_upload, curl PUT, confirm_user_media, reel_post. Opis: udarna rečenica, vesti u jednoj rečenici svaka, izvori, "Sve vesti uživo: prestonica.rs (link u biografiji)", 5 do 7 heštagova (#prestonica #srbija #vesti #beograd ...). Ako je Ootto dostigao dnevni limit, objavi preko Composio Instagram (INSTAGRAM_POST_IG_USER_MEDIA + _PUBLISH) uz proveru kvote (50 na dan za ceo nalog).
8. Upiši u data/rilsovi.json: datum, vreme, trajanje, id vesti, link objave.

## Scene (scene.js, spec "scene": {"type", "params"})
- storyline: {acts:[{v, title, text, place}]}; v = office | hacker | investigate | ok | document | crowd | handshake. Priča u 3 do 4 čina, linija vremena dole. Prvi izbor kad vest ima tok događaja.
- map: {city, x, y, quote, quote_label, status}. Gradovi (x, y): Beograd 275,276 · Novi Sad 186,186 · Niš 480,574 · Kragujevac 340,437 · Subotica 162,15 · Zrenjanin 262,162 · Čačak 259,461 · Novi Pazar 283,610 · Priština 376,702 · Šabac 165,290 · Valjevo 195,385 · Leskovac 487,637 · Vranje 481,724 · Zaječar 536,459 · Sombor 83,82.
- flow: {from, to, units, unit_count, bars:[[oznaka, vrednost, jedinica]]}: kretanje od A do B + stubići.
- match: {home, away, goals:[[minut,"H"|"A",strelac]]}: digitalna simulacija utakmice po zapisniku, samo kad članak ima minute golova.
- numbers: {value, prefix, suffix, label, series}: veliki broj i grafikon (cene, kurs, procenti).
- parliament: {for, against, abstain, total, label}: glasanje u Skupštini.
- quote: {quote, quote_label}: izjava; quote samo od reči do reči iz članka.
- cyber: posebna scena za sajber napade.

## Tvrda pravila
- Nikad AI lik stvarne osobe, nikad TV snimci. Likovi u storyline su generičke figure; scena ima oznaku "Ilustracija".
- Brojevi i citati samo iz članka. Pretnja/navod uvek sa "prema navodima".
- Bez zvona i otkucaja sata u zvuku. Muzika tiha ispod glasa.
- SIGURNA ZONA INSTAGRAMA (Daniel, 8.12.2026: "da nikad ne sečemo"): sve bitno (tekst, scena, titl, sat) samo u okviru x 30..468, y 116..750 u 540x960 (x2 = 1080x1920). Gore je zaglavlje Reels i kamera, desno dugmad (lajk, komentar, deli), dole opis, ime i muzika. tpl.html to već poštuje; fit() smanjuje naslov ako bi kartica prešla y 750. Ne pomerati elemente van tog okvira.
- Brz pregled bez videa: PREGLED=10,22,40 python3 tools/reels/napravi.py <folder> (pravi pregled_XX.jpg i ispisuje dno kartica; mora biti do 750).

## v2 (od 9.12.2026, važi za svaki novi rils)
Daniel je 9.12.2026 odbacio stari izgled (scene.js figure, mali okvir). Svaki novi rils se pravi preko tools/reels/v2 (vidi v2/README.md): prave fotografije i snimci preko celog ekrana, grafike sa podacima, nov uvod i odjava, automatska PROVERA sečenja i preklapanja. Stari napravi.py ostaje samo kao rezerva.
