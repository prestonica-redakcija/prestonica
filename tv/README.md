# Prestonica TV

Kanal na YouTube-u koji radi 24/7: prenos uživo velikih događaja (podrazumevano sednice Narodne skupštine),
u pauzi vesti dana i rezime dosadašnjeg toka sa isečcima, najava pre i pregled posle prenosa, a kad nema
prenosa, najnovije vesti sa prestonica.rs.

## Delovi

| Fajl | Šta radi |
|---|---|
| `rezija.py` | Gleda zvanične kanale, snima prenos, šalje zvuk na prepis, traži od Claude-a rezime i ime govornika, bira stanje programa, piše `stanje.json` i služi program na `127.0.0.1:8090`. |
| `program/index.html` | Grafika kanala u 1920x1080 (šest stanja: najava, uživo, vesti, rezime, posle, petlja). Čita `stanje.json` svake 2 s. |
| `emiter.sh` | Virtuelni ekran + Chromium sa programom + ffmpeg koji sliku i zvuk šalje na YouTube. Sve se samo podiže ako padne. |
| `Dockerfile`, `docker-compose.yml` | Ceo kanal u jednom kontejneru. |
| `postavi.sh` | Jednokratna priprema novog servera. |

## Pravila programa

- **Uživo**: zvanični kanal emituje i u sali se govori. Natpis sa imenom govornika ide samo kad je ime izgovoreno u prenosu (predsedavajući daje reč); inače stoji naziv sednice.
- **Pauza**: prenos stao (ili 4 minuta tišine dok strim traje) i rezime kaže "pauza". Krug: 20 min vesti dana, 8 min rezime sa isečcima. Odbrojavanje do nastavka kad je vreme nastavka izgovoreno.
- **Posle**: 45 min posle kraja: odlučeno, ključni trenuci, šta sledi, isečci.
- **Najava**: prenos zakazan na zvaničnom kanalu u narednih 60 min: odbrojavanje i dnevni red iz opisa.
- **Petlja 24/7**: sve ostalo vreme.
- **Ručni prenos** za događaj koji nije na zvaničnom kanalu: `podaci/rucno.json` sa `{"url": "...", "naslov": "...", "izvor": "..."}`; prenos traje dok fajl postoji; direktan `.m3u8` koji 3 minuta ne odgovara sam se završi (fajl se preimenuje, ne briše).

Rezime pravi Claude isključivo iz prepisa, bez ocena i bez brojeva koji nisu izgovoreni.

## Pokretanje na serveru

Najlakše: GitHub tajne `TV_SERVER`, `TV_SSH_KEY`, `YOUTUBE_STREAM_KEY` (ElevenLabs ključ se uzima iz postojeće tajne `ELEVENLABS_API_KEY`), pa Actions > Prestonica TV > Run workflow (posle toga se server sam ažurira sa svakom izmenom u `tv/`). Ručno:

1. Server: Debian 12 ili Ubuntu 24.04, najmanje 8 vCPU i 16 GB RAM (Chromium bez grafičke karte + kodiranje 1080p30), 160 GB disk.
2. Kao root: `curl -fsSL https://raw.githubusercontent.com/prestonica-redakcija/prestonica/main/tv/postavi.sh | bash`
3. Upisati ključeve u `/opt/prestonica/tv/.env` (vidi `.env.primer`):
   - `YOUTUBE_STREAM_KEY`: YouTube Studio > Kreiraj > Prenos uživo > Strim > Ključ za strim (izabrati trajni ključ).
   - `YOUTUBE_API_KEY`, `ANTHROPIC_API_KEY`, `ELEVENLABS_KEY`: isti ključevi koje portal već koristi.
4. `cd /opt/prestonica/tv && docker compose up -d --build`
5. Ažuriranje: `cd /opt/prestonica && git pull && cd tv && docker compose up -d --build`

Lokalna proba bez strima: `PROBA=1 PODACI=/tmp/tv python3 rezija.py`, pa stanje upisati u `/tmp/tv/proba.json` i otvoriti `http://127.0.0.1:8090/`.

## Napomene

- YouTube arhivira samo prvih 12 sati neprekidnog strima; kanal i dalje radi, samo snimak preko 12 h nema arhivu.
- Prenos tuđeg snimka nosi rizik od automatske prijave autorskog prava; zato se uzima samo zvanični izvor i uvek je potpisan na ekranu.
- Snimci i isečci stariji od 3 dana se brišu sami.

## Izvori, titlovi i naš glas (15.12.2026.)

- **Izvori** (po prednosti, `KANALI_PODRAZUMEVANO` u `rezija.py`): Narodna skupština, Grad Beograd (sednice Skupštine grada), Narodni pokret Srbije, Miloš Parandilović, Aleksandar Vučić, Evropski parlament. Samo kanali koji sami proizvode snimak; tuđe televizije (RTS, N1, Nova, Pink...) nikad, zbog autorskih prava i rizika da YouTube ugasi kanal. Drugačiji spisak: promenljiva `KANALI` (`id:potpis:kratko`, zarezom).
- **Sajt Skupštine** (`skupstina_prenosi.py`, od 21.12.2026): odbore, javna slušanja, predsednika, konferencije i ostalo Skupština ne pušta na YouTube, nego samo na parlament.gov.rs/преноси (videonet.co.rs → Jet-Stream `rrr.sz.xlcdn.com`, nalog `frametv`, fajlovi `nsOdbor1..9`, `nsSlus`, `nsPreds`, `nsKonf`, `nsOstalo..6`). Režija ih proverava svakih 60 s u pozadini; naslov sednice iz `videonet.co.rs/nsrsSvi.htm`. Prednost: plenarna na @ParlamentSrbija, pa sajt Skupštine, pa ostali kanali. `SKUPSTINA_SAJT=0` isključuje.
- **Nadzor konkurencije** (`KONKURENCIJA`, podrazumevano Glas Srbije i Politički Globus Srbije, na 5 min): kad su oni uživo a mi nemamo prenos, odmah ponovo proveri sajt Skupštine, pa zvanični YouTube prenos naveden u njihovom opisu (nikad njihov signal ni TV kuće). Šta nismo uhvatili ide u dnevnik („Konkurencija uživo, a mi nemamo izvor“) i u `podaci/konkurencija.json`.
- **Titlovi uživo**: svakih ~12 s snimka ide na ElevenLabs Scribe sa prepoznavanjem jezika; strani govor Claude (brzi model) prevodi na srpski. Program pušta salu `KASNJENJE` (30) sekundi iza uživo, pa titl stiže na vreme. Isti prepis koristi i rezime (nema dvostrukog troška). Isključivanje: `TITLOVI=0`.
- **Naš glas**: ElevenLabs glas „Prestonica anker 1” (`GLAS_VOICE`), model `GLAS_MODEL` (eleven_v4). Čita najavu, ulaz u prenos, vesti u pauzi, rezime i odjavu; isti tekst se pravi jednom (`/data/glas`). Dok govori, sala i muzika se stišaju.
- **Zvuk kanala**: `program/zvuk/` (napravljeno sa `alati/zvuk.py`, čista sinteza, bez tuđih prava).

## Dnevnik Prestonice

Dnevna informativna emisija bez lica: naš glas čita, a iza njega je veliki ekran sa snimkom ili fotografijom priče.
Pravi je `dnevnik.py` 25 minuta pre `DNEVNIK_VREME` (19:30), a prvi put odmah posle postavljanja na server.

- **Samo prave vesti**: tekst piše Claude isključivo iz vesti sa prestonica.rs iz poslednja 24 sata (ceo tekst članka),
  pa drugi prolaz proverava svaku rečenicu prema izvoru i izbacuje sve čega u izvoru nema. Izvor se čita i piše na ekranu.
- **Slika**: ako je neki zvanični kanal (Skupština, Grad, stranke, predsednik) objavio snimak baš o toj priči,
  iseče se 30 sekundi slike (bez zvuka, preko nje govori voditelj). Inače fotografija iz članka sa potpisom.
- **Izgovor**: polje `govor` ima brojeve slovima, a rečnik `IZGOVOR` u `dnevnik.py` određuje kako se čitaju skraćenice
  (EPS -> Eps, SNS -> Es-en-es, MUP -> Mup). Novu skraćenicu dodaješ u taj rečnik.
- **Program**: premijera u 19:30, reprize svakog neparnog sata u :30. Prenos uživo, najava, pauza i odjava imaju prednost.
- Cena: oko 4.000 ElevenLabs kredita po izdanju (oko 10 minuta glasa) i nekoliko centi za Claude.
- Logovi sa servera: Actions > Prestonica TV logovi > Run workflow.
- **Veliki ekran** smenjuje do 5 vizuala po priči: današnji zvanični snimci (Skupština, Grad, stranke, predsednik,
  EP, Vojska Srbije, EU u Srbiji; po dva isečka), fotografija iz vesti, pa arhivski snimci i fotografije sa
  Wikimedia Commons (slobodne licence, sa potpisom autora). Stock ilustracija samo ako nema ničeg drugog.
- **Titlovi voditelja**: glas se pravi preko `with-timestamps`, a `natpisi()` od vremena svakog slova pravi titlove
  (cela misao, do dva reda, nikad jedna reč sama). Pored `/glas/<id>.mp3` stoji `/glas/<id>.json`.
- **Glas**: od 15.12. "Prestonica anker B" (SNefkZFJLHW1rJcS3FU1); kad se glas promeni, novo izdanje se pravi odmah.

## Reprize sednica

Kad ništa nije uživo i nije vreme Dnevnika, program pušta snimke sednica (odbori, plenum, Skupština grada)
sa zvaničnih kanala iz poslednjih 48 sati, jedan po jedan, sa oznakom SNIMAK, titlovima i imenima govornika.
Spisak i šta je već pušteno: `/data/reprize.json`. Isključuje se sa `REPRIZE=0`.
