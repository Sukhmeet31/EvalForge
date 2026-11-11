#!/bin/sh
set -eu
python - <<'PY'
import json, urllib.request
actions=json.loads("[{\"type\":\"navigate\",\"url\":\"http://127.0.0.1:8000/\"},{\"type\":\"fill\",\"label\":\"Name\",\"value\":\"Asha Rao\"},{\"type\":\"fill\",\"label\":\"Email\",\"value\":\"asha@\"},{\"type\":\"fill\",\"label\":\"Team\",\"value\":\"Research\"},{\"type\":\"click\",\"label\":\"Save contact\"},{\"type\":\"observe\"},{\"type\":\"fill\",\"label\":\"Email\",\"value\":\"asha@example.test\"},{\"type\":\"click\",\"label\":\"Save contact\"},{\"type\":\"observe\"}]")
for action in actions:
    request=urllib.request.Request('http://127.0.0.1:9001/action',data=json.dumps(action).encode(),headers={'Content-Type':'application/json'})
    with urllib.request.urlopen(request,timeout=15) as response: print(response.read().decode())
PY
