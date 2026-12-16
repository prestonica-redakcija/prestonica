"""Kopira config/oznake.yaml i engine/oznake.py u deljeni folder rutina (Instagram, ogledalo).
Upotreba: python3 tools/oznake_izvoz.py [/mnt/project-files/redakcija-alati]"""
import json
import shutil
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
cilj = Path(sys.argv[1] if len(sys.argv) > 1 else "/mnt/project-files/redakcija-alati")
data = yaml.safe_load((ROOT / "config" / "oznake.yaml").read_text(encoding="utf-8"))
(cilj / "oznake.json").write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
shutil.copy(ROOT / "engine" / "oznake.py", cilj / "oznake.py")
print(f"{len(data['oznake'])} oznaka -> {cilj}")
