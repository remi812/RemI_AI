"""HTTPS classroom rehearsal using synthetic students, at most twelve at once."""
import json
import math
import os
import secrets
import statistics
import threading
import time
from collections import Counter,defaultdict
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4
import httpx

def main():
    if not os.environ["PGDATABASE"].endswith("_demo"):
        raise SystemExit("Dedicated demo required")
    root=os.environ["REMI_TEST_ORIGIN"]
    if not root.startswith("https://127.0.0.1:"):
        raise SystemExit("Use the loopback HTTPS proxy")
    tls=os.environ["REMI_TEST_CA"]
    durations=defaultdict(list)
    statuses=Counter()
    lock=threading.Lock()
    def call(c,name,method,path,**kwargs):
        start=time.perf_counter()
        r=c.request(method,path,**kwargs)
        elapsed=1000*(time.perf_counter()-start)
        with lock:
            durations[name].append(elapsed)
            statuses[r.status_code]+=1
        return r
    def quiz(c,skill=None):
        current=call(c,"start","POST","/api/learn/control/start",json={"skill":skill})
        current.raise_for_status()
        result=current.json()
        seen=[]
        while not result["done"]:
            q=result["question"];v=q["question_version_id"]
            assert v not in seen
            seen.append(v)
            value=q["options_snapshot"][0] if q["options_snapshot"] else "0"
            path=f"/api/learn/sessions/{result['session_id']}/answer"
            args={"version":v,"value":value}
            r=call(c,"answer","POST",path,json=args)
            r.raise_for_status()
            result=r.json()
            if len(seen)==1:
                replay=call(c,"replay","POST",path,json=args)
                assert replay.json()==result
        return set(seen)
    def journey(_):
        with httpx.Client(base_url=root,verify=tls,trust_env=False,timeout=20) as c:
            credentials={"email":uuid4().hex+"@example.invalid","password":secrets.token_urlsafe(24),"alias":"Учебная нагрузка"}
            for attempt in range(5):
                r=call(c,"register","POST","/api/account/register",json=credentials)
                if r.status_code!=429:break
                wait=int(r.headers["Retry-After"])
                if wait>10:raise AssertionError("Classroom IP blocked")
                time.sleep(wait)
            r.raise_for_status()
            cookie=r.headers["set-cookie"].lower()
            assert all(k in cookie for k in ("secure","httponly","samesite=strict"))
            bank=quiz(c)
            state=call(c,"progress","GET","/api/learn/control/progress").json()
            skill=state["next"] or next(int(k) for k,v in state["results"].items() if v["total"])
            pick=call(c,"materials","GET",f"/api/learn/control/skills/{skill}/materials").json()
            assert pick["mode"]=="semantic" and pick["items"]
            assert quiz(c,skill).isdisjoint(bank)
            assert len(call(c,"progress","GET","/api/learn/control/progress").json()["history"])==2
    with httpx.Client(base_url=root,verify=tls,trust_env=False) as m:
        m.post("/api/account/login",json=json.loads(os.environ["REMI_TEST_MOD"])).raise_for_status()
        summary={"max_rss":0,"max_connections":0,"max_active_sample":0}
        def observe(stop):
            while not stop.is_set():
                sample=m.get("/api/review/metrics")
                sample.raise_for_status()
                data=sample.json()
                for key,field in [("max_rss","resident_bytes"),("max_connections","database_connections"),("max_active_sample","active")]:
                    summary[key]=max(summary[key],data[field])
                stop.wait(.15)
        stop=threading.Event()
        with ThreadPoolExecutor(1) as monitor:
            observer=monitor.submit(observe,stop)
            try:
                for size in (3,6,12):
                    t=time.monotonic()
                    with ThreadPoolExecutor(size) as pool:list(pool.map(journey,range(size)))
                    print("students",size,"seconds",round(time.monotonic()-t,2),flush=True)
            finally:
                stop.set()
                observer.result()
    print("http",dict(statuses),"sampled",summary)
    for name,times in sorted(durations.items()):
        p95=sorted(times)[math.ceil(.95*len(times))-1]
        print(name,len(times),"median_ms",round(statistics.median(times)),"p95_ms",round(p95))
if __name__=="__main__":
    main()
