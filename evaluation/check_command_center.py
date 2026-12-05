"""Exercise the real judge-facing HTTP interface using a fresh reviewer session."""
import argparse
import http.cookiejar
import json
import time
from urllib.error import HTTPError
from urllib.request import Request, build_opener, HTTPCookieProcessor


def check(origin, mode):
    browser = build_opener(HTTPCookieProcessor(http.cookiejar.CookieJar()))
    def request(path, body=None, expected=200):
        req = Request(origin + path, data=None if body is None else json.dumps(body).encode(),
                      headers={"Content-Type":"application/json"})
        try:
            response = browser.open(req,timeout=45)
        except HTTPError as error:
            if error.code != expected:
                raise
            return json.load(error)
        with response:
            assert response.status == expected,(path,response.status,expected)
            return json.load(response)
    boot = request("/api/bootstrap")
    assert len(boot["cases"]) == 3
    intake = request("/api/intake",{"text":boot["cases"][0]["sample_log"],"mode":"local"})
    assert intake["status"] == "ready" and intake["matched_case_id"] == boot["cases"][0]["id"],intake
    assert intake["search"]["hits"],intake["search"]
    assert request("/api/intake",{"text":"Build started"})["status"] == "abstain"
    request("/api/intake",{"text":9},422)
    job = request("/api/runs",{"case_id":"all","mode":mode,"paused":True},201)
    prefix = "/api/runs/"+job["id"]
    request(prefix+"/control",{"action":"step"})
    for _ in range(40):
        if any(e["case_id"] for e in request(prefix)["events"]):
            break
        time.sleep(.05)
    stepped=request(prefix)
    assert stepped["paused"] and any(e["case_id"] for e in stepped["events"])
    request(prefix+"/control",{"action":"resume"})
    with browser.open(origin+prefix+"/events",timeout=90) as stream:
        assert stream.headers.get_content_type()=="text/event-stream"
        events=[json.loads(line.decode()[6:]) for line in stream if line.startswith(b"data: ")]
    job=request(prefix)
    assert events[-1]["stage"]=="finished" and job["status"]=="complete",job["events"][-3:]
    results={r["id"]:r for r in job["results"]}
    assert {key:r["status"] for key,r in results.items()}=={
        "boolean-option":"verified","path-diagnostic":"verified","wrapped-help":"needs_review"}
    assert all(r["case_mode"]==mode for r in results.values())
    if mode=="sie":
        assert sum(e["stage"]=="SIE score" for e in events)==3
    def decision(key,value,code=200,signature=None):
        return request(prefix+"/reviews",dict(case_id=key,decision=value,
                       patch_sha256=signature or results[key]["patch_sha256"],note="Acceptance run"),code)
    decision("boolean-option","approve",409,signature="0"*64)
    r=decision("boolean-option","approve")
    assert bool(r["source_sha256"]) == (mode!="replay")
    assert r==decision("boolean-option","approve")
    decision("boolean-option","reject",409)
    decision("wrapped-help","approve",409)
    decision("wrapped-help","reject")
    other=build_opener(HTTPCookieProcessor(http.cookiejar.CookieJar()))
    try:
        other.open(origin+prefix)
    except HTTPError as err:
        assert err.code==404
    else:
        raise AssertionError("Different session accessed a run")
    print(json.dumps({"mode":mode,"run":job["id"],"events":len(events),"cases":{k:v["status"] for k,v in results.items()},
                      "approval":r["action"],"held_patch_approval":"blocked",
                      "duplicate_approval":"idempotent","cross_session_read":"blocked"},indent=2))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin")
    parser.add_argument("--mode",choices=("lexical","sie","replay"),default="lexical")
    args=parser.parse_args()
    check(args.origin.rstrip("/"),args.mode)
