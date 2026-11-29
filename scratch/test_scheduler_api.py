import urllib.request
import json

url = "http://localhost:8000/system/scheduler"

# 1. Send POST request
data = {
    "enabled": True,
    "interval_seconds": 15
}
data_bytes = json.dumps(data).encode("utf-8")

req = urllib.request.Request(
    url,
    data=data_bytes,
    headers={"Content-Type": "application/json"},
    method="POST"
)

try:
    with urllib.request.urlopen(req) as response:
        post_res = json.loads(response.read().decode())
        print("POST Response:", post_res)
except Exception as e:
    print("POST Failed:", e)

# 2. Send GET request
try:
    with urllib.request.urlopen(url) as response:
        get_res = json.loads(response.read().decode())
        print("GET Response:", get_res)
except Exception as e:
    print("GET Failed:", e)
