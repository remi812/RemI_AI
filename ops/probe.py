"""One scheduled readiness check. Confirm a failure before notifying the operator."""
import json
import os
import sys
import time
from urllib.error import URLError
from urllib.request import Request, urlopen

def healthy(url):
    try:
        with urlopen(url,timeout=5) as response:
            state=json.load(response)
        return all(state.get(key) is True for key in ("database","schema","catalog"))
    except (ValueError,OSError,URLError,AttributeError):
        return False

def check(url,notify_url,interval=60):
    for attempt in range(2):
        if healthy(url):
            return True
        if attempt==0:
            time.sleep(interval)
    notify(notify_url,{"service":"remi","event":"readiness_failed","consecutive":2})
    return False

def notify(notify_url,event):
    payload=json.dumps(event).encode()
    request=Request(notify_url,data=payload,headers={"Content-Type":"application/json"},method="POST")
    with urlopen(request,timeout=5) as response:
        if not 200<=response.status<300:
            raise RuntimeError("Notification delivery failed")

if __name__=="__main__":
    if sys.argv[1:]==["--backup-failed"]:
        notify(os.environ["REMI_ALERT_URL"],{"service":"remi","event":"backup_failed"})
        sys.exit(0)
    sys.exit(0 if check(os.environ["REMI_READY_URL"],os.environ["REMI_ALERT_URL"]) else 1)
