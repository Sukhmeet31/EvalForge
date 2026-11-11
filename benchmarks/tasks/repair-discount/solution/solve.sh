#!/bin/sh
set -eu
python - <<'PY'
from pathlib import Path
Path('pricing.py').write_text('def apply_discount(price_cents, percent):\n    return price_cents * (100 - percent) // 100\n')
PY
