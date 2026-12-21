"""Pre upisa u repozitorijum: urednikova izmena ima prednost nad motorom.

Osvežavanje traje oko 8 minuta. Ako urednik za to vreme promeni vest, motor je na kraju pregazi svojom starom
verzijom (21.12.2026: naslov glavne vesti upisan u 21:23, pregažen u 21:31). Zato se članci koje je neko promenio
na main-u posle početka osvežavanja uzimaju u toj, novijoj verziji, a isto važi i za zakačene vesti (pins).

  python -m engine.uskladi       (posle git fetch origin main; pokreće ga osvezavanje.yml)
"""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _git(root: Path, *a: str) -> str:
    return subprocess.run(["git", "-c", "core.quotepath=off", *a], cwd=root, check=True, capture_output=True, text=True).stdout


def uskladi(root: Path = ROOT, grana: str = "FETCH_HEAD") -> list[str]:
    """Vraća spisak fajlova preuzetih sa main-a."""
    tudje = set(_git(root, "diff", "--no-renames", "--name-only", "--diff-filter=AM", "HEAD", grana, "--", "data/articles", "data/state.json").splitlines())
    nase = set(_git(root, "diff", "--no-renames", "--name-only", "HEAD", "--", "data/articles").splitlines())
    clanci = sorted(f for f in tudje & nase if f.startswith("data/articles/"))
    if clanci:
        _git(root, "checkout", grana, "--", *clanci)
    st = "data/state.json"
    if st in tudje:
        pre = json.loads(_git(root, "show", f"HEAD:{st}")).get("pins") or {}
        sad = json.loads(_git(root, "show", f"{grana}:{st}")).get("pins") or {}
        if sad != pre:
            f = root / st
            s = json.loads(f.read_text(encoding="utf-8"))
            s["pins"] = sad
            f.write_text(json.dumps(s, ensure_ascii=False, indent=1), encoding="utf-8")
            clanci.append(st + " (pins)")
    return clanci


if __name__ == "__main__":
    for x in uskladi():
        print("Zadržana urednikova verzija:", x)
