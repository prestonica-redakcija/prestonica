"""Isečak iz delova u kojima zvuk ide ispred slike (sajt Skupštine) mora da bude neprekidan i na pravom mestu."""
import importlib.util
import shutil
import subprocess
import sys
import types
from pathlib import Path

import pytest

KOREN = Path(__file__).resolve().parent.parent
pytestmark = pytest.mark.skipif(not (shutil.which("ffmpeg") and shutil.which("ffprobe")), reason="nema ffmpeg-a")
BLJESAK = 25                                         # u 25. s slika postaje bela i kreće ton, na 1 s


def ff(*a):
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", *map(str, a)], check=True)


@pytest.fixture(params=[(10, 6), (4, 0)], ids=["sajt-skupstine", "youtube"])
def isecak(request, tmp_path, monkeypatch):
    deo, ispred = request.param
    monkeypatch.setitem(sys.modules, "dnevnik", types.SimpleNamespace(PROXY="", ytdlp=lambda *a: list(a)))
    spec = importlib.util.spec_from_file_location("isecak_zvuk", KOREN / "tv" / "alati" / "isecak.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    m.SNIMAK, m.IZLAZ = tmp_path / "snimak", tmp_path
    d = m.SNIMAK / "proba"
    d.mkdir(parents=True)
    ts = ["-muxdelay", 0, "-muxpreload", 0]
    spisak = "#EXTM3U\n"
    for i in range(48 // deo):
        od = i * deo
        zod, zdo = max(0, od - ispred), od + deo - ispred
        ff("-f", "lavfi", "-i", f"color=black:s=64x36:r=25:d=48,drawbox=c=white:t=fill:enable='between(t,{BLJESAK},{BLJESAK + 1})'",
           "-ss", od, "-t", deo, "-output_ts_offset", od, *ts, d / "v.ts")
        ff("-f", "lavfi", "-i", f"sine=440:r=48000:d=48,volume=0.02:enable='not(between(t,{BLJESAK},{BLJESAK + 1}))'",
           "-ss", zod, "-t", zdo - zod, "-c:a", "aac", "-output_ts_offset", zod, *ts, d / "a.ts")
        ff("-copyts", "-i", d / "v.ts", "-i", d / "a.ts", "-map", "0:v", "-map", "1:a", "-c", "copy", *ts, d / f"d{i}.ts")
        spisak += f"#EXTINF:{deo}.0,\nd{i}.ts\n"
    (d / "izvor.m3u8").write_text(spisak)
    return m


def test_neprekidan_i_na_vreme(isecak, tmp_path):
    izlaz = tmp_path / "o.mp4"
    assert isecak.lokalno("proba", 20, 32, izlaz, False)
    pts = [float(x.strip(",")) for x in subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries", "packet=pts_time", "-of", "csv=p=0", str(izlaz)],
        capture_output=True, text=True, check=True).stdout.split()]
    assert max(b - a for a, b in zip(pts, pts[1:])) < 0.1        # bez rupa u zvuku
    assert pts[-1] > 11.5
    sirovo = subprocess.run(["ffmpeg", "-v", "error", "-i", str(izlaz), "-vf", "fps=25,scale=1:1", "-pix_fmt", "gray",
                             "-f", "rawvideo", "-"], capture_output=True, check=True).stdout
    belo = next(i for i, b in enumerate(sirovo) if b > 120) / 25
    pcm = memoryview(subprocess.run(["ffmpeg", "-v", "error", "-i", str(izlaz), "-ac", "1", "-ar", "8000", "-f", "s16le", "-"],
                                    capture_output=True, check=True).stdout).cast("h")
    ton = next(i for i, x in enumerate(pcm) if abs(x) > 1500) / 8000
    assert belo == pytest.approx(5, abs=0.15)
    assert ton == pytest.approx(5, abs=0.15)
