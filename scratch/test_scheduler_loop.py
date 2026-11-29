import urllib.request
import json
import time

url_settings = "http://localhost:8000/system/scheduler"
url_progress = "http://localhost:8000/system/progress"

# 1. Enable scheduler with 10s interval
data = {"enabled": True, "interval_seconds": 10}
data_bytes = json.dumps(data).encode("utf-8")
req = urllib.request.Request(
    url_settings,
    data=data_bytes,
    headers={"Content-Type": "application/json"},
    method="POST"
)

try:
    with urllib.request.urlopen(req) as r:
        print("POST Response:", json.loads(r.read().decode()))
except Exception as e:
    print("POST failed:", e)

# 2. Poll progress for 35 seconds to track multiple executions
print("Polling progress for 35 seconds...")
for i in range(18):
    try:
        with urllib.request.urlopen(url_progress) as r:
            prog = json.loads(r.read().decode())
            print(f"[{i*2}s] Status: {prog.get('status')}, Stage: {prog.get('current_stage')}, Pct: {prog.get('percentage')}, Last Run Status: {prog.get('last_run_status')}, Last Run Time: {prog.get('last_run_timestamp')}")
    except Exception as e:
        print("GET failed:", e)
    time.sleep(2)
