#!/usr/bin/env python3
import urllib.request, json, sys, os

TOKEN = os.environ.get("HA_TOKEN", "CHANGE_ME")
HA = "http://192.168.1.5:8123"

data = json.dumps({
    "entity_id": "assist_satellite.easycall"
}).encode()
req = urllib.request.Request(
    f"{HA}/api/services/assist_satellite/start_conversation",
    data=json.dumps({
        "entity_id": "assist_satellite.easycall",
        "start_message": "Hej, hvad kan jeg hjælpe med?"
    }).encode(),
    headers={"Authorization": f"Bearer {TOKEN}", "Content-Type": "application/json"}
)
try:
    with urllib.request.urlopen(req) as r:
        print("OK", r.status)
except Exception as e:
    print("FEJL:", e)
