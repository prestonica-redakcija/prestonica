"""Privremeni test (samo grana): neizlistan probni prenos događaja na kanalu, 100 s test slike, pa brisanje."""
import json, os, subprocess, sys, time
from datetime import datetime, timedelta, timezone
os.environ["DOGADJAJI"] = "neizlistano"
sys.path.insert(0, "/data/dgtest"); sys.path.insert(1, "/tv")
import dogadjaji as D
from naslov import Naslov
n = Naslov(); dg = D.Dogadjaji(n)
print("spreman", n.spreman(), "aktivan", dg.aktivan())
src = {"id": "test-" + str(int(time.time())), "naslov": "Probni prenos Prestonice", "kratko": "Test", "izvor": "test",
       "pocetak": datetime.now(timezone.utc) + timedelta(minutes=3)}
dg.zakazi(src, ["Provera zakazivanja", "Provera sličice"])
x = dg.d["dog"][src["id"]]
st = lambda: dg._api("GET", "liveBroadcasts", params={"id": x["bid"], "part": "status,snippet,contentDetails"})["items"][0]
b = st(); print("privatnost", b["status"]["privacyStatus"], "stanje", b["status"]["lifeCycleStatus"], "naslov", b["snippet"]["title"],
              "slicice", list((b["snippet"].get("thumbnails") or {}).keys()))
url = dg._strim()
dg._api("POST", "liveBroadcasts/bind", params={"id": x["bid"], "part": "id", "streamId": dg.d["strim"]["id"]})
p = subprocess.Popen(["ffmpeg", "-nostdin", "-loglevel", "error", "-re", "-f", "lavfi", "-i", "testsrc=size=1280x720:rate=30",
                      "-f", "lavfi", "-i", "sine=frequency=440", "-t", "150", "-c:v", "libx264", "-preset", "veryfast",
                      "-pix_fmt", "yuv420p", "-b:v", "2500k", "-g", "60", "-c:a", "aac", "-b:a", "128k", "-ar", "48000",
                      "-f", "flv", url], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
for i in range(13):
    time.sleep(10)
    b = st(); print(i * 10 + 10, "s:", b["status"]["lifeCycleStatus"], b["status"].get("privacyStatus"))
p.terminate(); p.wait(10)
try:
    dg._api("POST", "liveBroadcasts/transition", params={"id": x["bid"], "broadcastStatus": "complete", "part": "status"})
except Exception as e:
    print("kraj:", e)
time.sleep(5); b = st(); print("posle kraja:", b["status"]["lifeCycleStatus"])
dg._api("DELETE", "liveBroadcasts", params={"id": x["bid"]}); print("obrisan", x["bid"])
del dg.d["dog"][src["id"]]; dg._sacuvaj(); print("strim sačuvan:", bool(dg.d.get("strim")))
