#!/bin/sh
set -eu
python -I /tests/collect.py > /logs/verifier/outcome.json
python - <<'PY'
import json, sys
from pathlib import Path
sys.path.insert(0, '/tests')
from verify import check
checks = check(json.loads(Path('/logs/verifier/outcome.json').read_text()))
Path('/logs/verifier/reward.txt').write_text('1' if all(checks.values()) else '0')
PY
