#!/usr/bin/env python3
"""Gate independente do arquivo rainfall-rj.json (só biblioteca padrão).

Uso: python3 scripts/rainfall/validate_rain.py public/data/rainfall-rj.json
Saída 0 = PASS; 1 = BLOQUEADO (motivos listados).
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import rain_core as core  # noqa: E402


def _reject_constant(name):
    raise ValueError(f"constante não permitida no JSON: {name}")


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    text = Path(sys.argv[1]).read_text(encoding="utf-8")
    try:
        payload = json.loads(text, parse_constant=_reject_constant)
    except ValueError as err:
        print(f"BLOQUEADO {sys.argv[1]} — {err}")
        return 1
    errors = core.validate(payload)
    if errors:
        print(f"BLOQUEADO {sys.argv[1]} — {len(errors)} problema(s):")
        for e in errors[:60]:
            print(f"  - {e}")
        return 1
    sc = payload["scope"]
    print(f"PASS {sys.argv[1]} — {sc['stationsEligible']} estações elegíveis "
          f"(de {sc['dailyStationsEvaluated']} diárias, {sc['stationsEvaluated']} avaliadas), "
          f"{sc['seriesStart']}–{sc['seriesEnd']}, {len(text.encode('utf-8'))} bytes")
    return 0


if __name__ == "__main__":
    sys.exit(main())
