import json
from urllib.request import urlopen

with urlopen("http://127.0.0.1:8080/api/v2/monitor/health", timeout=2) as response:
    health = json.load(response)

services = ("metadatabase", "scheduler", "dag_processor")
raise SystemExit(any(health[service]["status"] != "healthy" for service in services))
