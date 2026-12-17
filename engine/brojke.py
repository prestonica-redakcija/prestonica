"""Tri brojke ispod imena na telefonu (Daniel 17.12.2026, varijanta 27).

- Video, sve mreže: pregledi YouTube kanala (ukupno) + pregledi na Instagramu (poslednjih 30 dana,
  Instagram ne daje ukupan zbir) + TikTok i ostale mreže kad budu upisane.
- Portal: pročitani tekstovi od 19.11.2026 (Cloudflare D1, tabela pregledi).
- YouTube: ukupni pregledi kanala.

YouTube se čita pri svakoj izgradnji (1 jedinica kvote). Portal i Instagram upisuje rutina
Glavni urednik u data/brojke.json (ima pristup D1 i Instagram statistici); izgradnja ih samo čita.
Kad izvor nije dostupan, ostaje poslednja poznata vrednost iz data/brojke.json.
"""
from __future__ import annotations

import json
import logging
import os
from pathlib import Path

import requests

log = logging.getLogger("prestonica")
UA = {"User-Agent": "PrestonicaBot/1.0 (+https://prestonica.rs/o-nama.html)"}


def _yt_pregledi(kanal: str) -> int | None:
    kljuc = os.environ.get("YOUTUBE_API_KEY", "")
    if not kljuc or not kanal:
        return None
    try:
        r = requests.get("https://www.googleapis.com/youtube/v3/channels",
                         params={"part": "statistics", "id": kanal, "key": kljuc}, headers=UA, timeout=15)
        r.raise_for_status()
        st = ((r.json().get("items") or [{}])[0]).get("statistics") or {}
        n = int(st.get("viewCount") or 0)
        return n or None
    except Exception as e:
        log.info("brojke: YouTube nije pročitan: %s", e)
        return None


def izracunaj(cfg) -> dict:
    """Vraća {"v", "p", "y", "t", ...} za šablon i brojke.json. Nikad ne diže grešku."""
    root = Path(cfg.root)
    try:
        d = json.loads((root / "data" / "brojke.json").read_text(encoding="utf-8"))
    except Exception:
        d = {}
    kanal = ((cfg.portal.get("nas_kanal") or {}).get("youtube")) or ""
    y = _yt_pregledi(kanal) or int(d.get("youtube") or 0)
    ig = int(d.get("instagram") or 0)
    ostalo = sum(int(d.get(k) or 0) for k in ("tiktok", "x_video", "facebook"))
    p = int(d.get("portal") or 0)
    return {"v": y + ig + ostalo, "p": p, "y": y, "ig": ig, "t": d.get("t", "")}


def upisi(out: Path, b: dict) -> None:
    (out / "brojke.json").write_text(json.dumps(b, separators=(",", ":")), encoding="utf-8")
