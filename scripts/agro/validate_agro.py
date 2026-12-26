#!/usr/bin/env python3
"""Gate independente do arquivo agro.json.

Uso: python3 scripts/agro/validate_agro.py public/data/agro.json
Saída 0 = PASS; 1 = BLOQUEADO (motivos listados).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import agro_core as core  # noqa: E402


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    payload = json.loads(Path(sys.argv[1]).read_text())
    errors = core.validate(payload)
    if errors:
        print(f"BLOQUEADO {sys.argv[1]} — {len(errors)} problema(s):")
        for e in errors[:60]:
            print(f"  - {e}")
        return 1
    for name in core.BLOCKS:
        print(f"PASS {sys.argv[1]} — {name}: {core.source_status(payload, name)}, consulta de {core.retrieved_at(payload, name)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
