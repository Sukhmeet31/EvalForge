#!/bin/sh
set -eu
python - <<'PY'
import json, urllib.request
actions=json.loads("[{\"type\":\"navigate\",\"url\":\"http://127.0.0.1:8000/\"},{\"type\":\"click\",\"label\":\"Edit Mira Chen\"},{\"type\":\"fill\",\"label\":\"Team\",\"value\":\"Operations\"},{\"type\":\"fill\",\"label\":\"Status\",\"value\":\"paused\"},{\"type\":\"click\",\"label\":\"Save contact\"},{\"type\":\"observe\"}]")
for action in actions:
    request=urllib.request.Request('http://127.0.0.1:9001/action',data=json.dumps(action).encode(),headers={'Content-Type':'application/json'})
    with urllib.request.urlopen(request,timeout=15) as response: print(response.read().decode())
PY
