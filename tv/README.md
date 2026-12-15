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
- **Ručni prenos** za događaj koji nije na zvaničnom kanalu: `podaci/rucno.json` sa `{"url": "...", "naslov": "...", "izvor": "..."}`; prenos traje dok fajl postoji.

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
- **Titlovi uživo**: svakih ~12 s snimka ide na ElevenLabs Scribe sa prepoznavanjem jezika; strani govor Claude (brzi model) prevodi na srpski. Program pušta salu `KASNJENJE` (30) sekundi iza uživo, pa titl stiže na vreme. Isti prepis koristi i rezime (nema dvostrukog troška). Isključivanje: `TITLOVI=0`.
- **Naš glas**: ElevenLabs glas „Prestonica anker 1” (`GLAS_VOICE`), model `GLAS_MODEL` (eleven_v4). Čita najavu, ulaz u prenos, vesti u pauzi, rezime i odjavu; isti tekst se pravi jednom (`/data/glas`). Dok govori, sala i muzika se stišaju.
- **Zvuk kanala**: `program/zvuk/` (napravljeno sa `alati/zvuk.py`, čista sinteza, bez tuđih prava).
