# YouTube objave (Posts) na @prestonica

Servis `objave` u `docker-compose.yml` sam objavljuje na kartici Posts kanala, i noću:
termini `OBJAVE_SATI` (podrazumevano 08:00, 11:00, 14:00, 17:30, 20:30 po Beogradu; prvi je jutarnji pregled,
poslednji večernji pregled, ostali „tema”). Svaka objava: kartica 1080x1080 sa pravom fotografijom + 2-4 rečenice
iz teksta članka + link na prestonica.rs + link na naš Short iste priče kad postoji.

YouTube Data API nema poziv za objave, pa radi pravi Chromium (Playwright) sa trajnim profilom `/data/yt-profil`.

## Zaštita naloga i kanala
- Prijavljen je **poseban nalog** sa ulogom Editor/Manager na kanalu, ne vlasnik: ako ga Google ikad blokira, kanal i
  vlasnički nalog ostaju netaknuti, a pristup se ukida jednim klikom (Studio > Settings > Permissions).
- Najviše `OBJAVE_MAKS` (5) objava dnevno, najmanje `OBJAVE_RAZMAK_MIN` (90) minuta razmaka, termin se svaki dan
  nasumično pomeri 0-12 minuta, tekst se kuca znak po znak sa pauzama, uvek isti profil i ista adresa.
- Kad Google traži bilo kakvu proveru (prijava, captcha, „neobična aktivnost”) robot odmah staje i ne pokušava
  ponovo dok ne dobije novu prijavu. Najviše 2 pokušaja po terminu.
- `OBJAVE_PROXY`: poseban proxy samo za objave, da nalog ne deli adresu sa yt-dlp-om (koji YouTube povremeno sumnjiči).
- Workflow „YouTube objave provera” na svaka 3 sata čita stanje i pada (GitHub šalje e-poruku) kad prijava ne radi.

## Prijava (jednom)
1. U privatnom prozoru se prijavi posebnim nalogom koji je Editor/Manager na kanalu @prestonica i otvori youtube.com/@prestonica.
2. Proširenjem „Get cookies.txt LOCALLY” izvezi kolačiće (youtube.com i google.com), zatvori privatni prozor bez odjave.
3. Sadržaj fajla upiši u GitHub tajnu `YT_OBJAVE_COOKIES` i pokreni Actions > Prestonica TV.
Servis uveze kolačiće u profil i obriše fajl; dalje prijavu održava sam profil. Ako se prijava izgubi,
`/data/objave/stanje.json` ima `"prijava": false`, u logu piše `PRIJAVA`: ponoviti korake sa novim kolačićima.

## Ručno (na serveru)
    docker compose exec objave python3 -m objave.objave prijava      # da li je nalog prijavljen
    docker compose exec objave python3 -m objave.objave proba tema   # kartica + tekst u /data/objave, bez objave
    docker compose exec objave python3 -m objave.objave sada tema    # objavi odmah

Isključivanje: `OBJAVE=0` u `.env`.
