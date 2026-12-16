"""Privremeno (grana): šta Claude vraća za temu događaja; zatim popravi naslov i sličicu zakazanog prenosa."""
import json, sys
sys.path.insert(0, "/data/dgtest"); sys.path.insert(1, "/tv")
import rezija as R
import requests, os
key = os.environ.get("ANTHROPIC_API_KEY")
print("kljuc postoji:", bool(key))
d = json.loads(open("/data/dogadjaji.json").read())
x = [v for v in d["dog"].values() if not v.get("kraj")][-1]
print("naslov izvora:", x["naslov"][:120])
p = "Vrati JSON {\"udica\": \"2-4 reci na srpskom\"} za ovaj naslov: " + x["naslov"]
r = requests.post("https://api.anthropic.com/v1/messages", timeout=60, headers={"x-api-key": key, "anthropic-version": "2023-06-01", "content-type": "application/json"},
    json={"model": "claude-haiku-5-5", "max_tokens": 400, "messages": [{"role": "user", "content": p + "\n\nCeo odgovor predaj isključivo pozivom alata odgovor."}],
          "tools": [{"name": "odgovor", "description": "Ceo odgovor.", "input_schema": {"type": "object", "additionalProperties": True}}], "tool_choice": {"type": "auto"}})
print("status", r.status_code)
j = r.json(); print("stop", j.get("stop_reason"), [ (b.get("type"), str(b.get("input") or b.get("text") or "")[:200]) for b in j.get("content", [])], str(j.get("error"))[:200])
print("R.claude:", R.claude(p, "claude-haiku-5-5", 400))
