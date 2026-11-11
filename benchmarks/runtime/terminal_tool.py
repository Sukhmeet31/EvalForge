"""Runs only inside the disposable container. Never import this as a host tool."""
import base64
import json
import os
import signal
import subprocess
import sys
import threading

payload = json.loads(base64.b64decode(sys.argv[1]))
chunks = []
count = 0
lock = threading.Lock()


def drain(stream):
    global count
    while data := stream.read(4096):
        with lock:
            if count < 16000:
                chunks.append(data[:16000 - count])
            count += len(data)


process = subprocess.Popen(['bash', '-lc', payload['command']], cwd='/workspace', stdout=subprocess.PIPE,
                           stderr=subprocess.PIPE, start_new_session=True)
readers = [threading.Thread(target=drain, args=(stream,), daemon=True) for stream in (process.stdout, process.stderr)]
for reader in readers:
    reader.start()
try:
    code = process.wait(timeout=payload['timeout'])
except subprocess.TimeoutExpired:
    code = 124
finally:
    try:
        os.killpg(process.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    process.wait(timeout=2)
for reader in readers:
    reader.join(timeout=1)
print(json.dumps({'text': b''.join(chunks).decode('utf-8', errors='replace'), 'exit_code': code, 'truncated': count > 16000}))
