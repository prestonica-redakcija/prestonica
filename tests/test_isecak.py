"""Isečak iz snimka koji server već ima: i za YouTube id i za id prenosa iz Skupštine."""
import importlib.util
import sys
import types
from pathlib import Path

import pytest

KOREN = Path(__file__).resolve().parent.parent


@pytest.fixture
def isecak(tmp_path, monkeypatch):
    monkeypatch.setitem(sys.modules, "dnevnik", types.SimpleNamespace(PROXY="", ytdlp=lambda *a: list(a)))
    spec = importlib.util.spec_from_file_location("isecak_test", KOREN / "tv" / "alati" / "isecak.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    m.PODACI, m.SNIMAK, m.IZLAZ = tmp_path, tmp_path / "snimak", tmp_path / "izlaz"
    m.IZLAZ.mkdir()
    for vid in ("skupstina-nsKonf-20261223-1508", "RapvJiXSufI"):
        d = m.SNIMAK / vid
        d.mkdir(parents=True)
        (d / "a.ts").write_bytes(b"x")
        (d / "izvor.m3u8").write_text("#EXTM3U\n#EXTINF:60.0,\na.ts\n")

    def lokalno(vid, od, do, izlaz, zvuk):
        izlaz.write_bytes(b"lokalno")
        return True

    def preuzmi(url, od, do, izlaz, zvuk):
        izlaz.write_bytes(b"mreza")
        return {"url": url}

    monkeypatch.setattr(m, "lokalno", lokalno)
    monkeypatch.setattr(m, "preuzmi", preuzmi)
    monkeypatch.setattr(m.subprocess, "run", lambda *a, **k: types.SimpleNamespace(stdout="20", returncode=0))
    return m


@pytest.mark.parametrize("vid", ["skupstina-nsKonf-20261223-1508", "RapvJiXSufI"])
def test_snimak_sa_servera_se_sece_lokalno(isecak, vid):
    assert isecak.iseci(vid, "10", "30", False)["nacin"].startswith("lokalni snimak")


@pytest.mark.parametrize("izvor", ["https://x.com/avucic/status/1", "nepoznat-id"])
def test_ostalo_ide_preko_mreze(isecak, izvor):
    assert isecak.iseci(izvor, "10", "30", False)["nacin"].startswith("preuzeto")
