import sys, json, requests
sys.path.insert(0, "/tv")
from naslov import Naslov
n = Naslov(None)
H = {"Authorization": f"Bearer {n._token()}"}
A = "https://www.googleapis.com/youtube/v3"
def g(p, **q):
    r = requests.get(f"{A}/{p}", headers=H, params=q, timeout=30); return r.json()
def post(p, **q):
    r = requests.post(f"{A}/{p}", headers=H, params=q, timeout=30); return r.status_code, r.text[:400]
b = g("liveBroadcasts", part="snippet,status,contentDetails", mine="true", maxResults=25)
for i in b.get("items", []):
    print(i["id"], i["status"]["lifeCycleStatus"], i["status"]["privacyStatus"], i["contentDetails"].get("boundStreamId","-")[-6:], i["contentDetails"].get("enableAutoStart"), i["snippet"]["title"][:60])
s = g("liveStreams", part="snippet,status", mine="true", maxResults=10)
for i in s.get("items", []):
    print("STRIM", i["id"][-6:], i["status"]["streamStatus"], i["status"].get("healthStatus",{}).get("status"), i["snippet"]["title"])
import time
for bid, st in [a.split(":") for a in sys.argv[1:]]:
    if st == "unbind":
        print("UNBIND", bid, post("liveBroadcasts/bind", id=bid, part="id,contentDetails"))
    elif st == "wait":
        time.sleep(int(bid))
    else:
        print("TRANSITION", bid, st, post("liveBroadcasts/transition", id=bid, broadcastStatus=st, part="status"))
