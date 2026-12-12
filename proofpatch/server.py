"""Serve the command center and its same-origin JSON and SSE interfaces."""
from __future__ import annotations
import argparse
import json
import mimetypes
import os
import re
import secrets
import threading
import time
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit, parse_qs

from pydantic import ValidationError
from .intake import sie_model
from .breakit import public_catalog
from .github_pr import pr_repo
from .schemas import RunRequest, Review, Incident, IntakeRequest, Control
from .decisions import adjudicate, patch_hash
from .engine import ROOT
from .jobs import CASE_IDS, Jobs, Problem, sie_configured, agent_configured
from .retrieval import HTTP_TIMEOUT, HTTP_TRACE


def case_list(jobs):
    output=[]
    for cid in CASE_IDS:
        meta=json.loads((ROOT/"cases"/cid/"case.json").read_text())
        record=jobs.archive.get(cid)
        output.append({**meta,"sample_log":record["checks"][0]["output"] if record else ""})
    return output


def metrics():
    file=ROOT/"eval/metrics.json"
    data=json.loads(file.read_text()) if file.is_file() else {"status":"unavailable"}
    duel=next((p for p in (ROOT/"evaluation/head-to-head/summary.json",ROOT/"evaluation/head-to-head-v1/summary.json") if p.is_file()),None)
    if duel:
        summary=json.loads(duel.read_text())
        keep=("verdict","wrote_test","intent_match","issue_url","model")
        data["head_to_head"]={"table":summary["table"],"cases":[
            {"id":cid,**{s:{k:row[s].get(k) for k in keep} for s in ("patchslip","baseline")}}
            for cid,row in sorted(summary["cases"].items())]}
    return data


class Service(ThreadingHTTPServer):
    daemon_threads=True
    def __init__(self, address, directory):
        self.jobs=Jobs(directory)
        self.intakes=threading.BoundedSemaphore(2)
        super().__init__(address,Handler)


class Handler(BaseHTTPRequestHandler):
    server_version="Patch Slip"
    def log_message(self,fmt,*args):
        pass  # Never log uploaded text, session cookies or query strings.

    def setup_session(self):
        cookie=SimpleCookie()
        try:
            cookie.load(self.headers.get("Cookie",""))
        except Exception:
            pass
        value=cookie["pp_session"].value if "pp_session" in cookie else ""
        self.new_session=not re.fullmatch("[0-9a-f]{48}",value)
        self.owner=secrets.token_hex(24) if self.new_session else value

    def headers_for(self,code,kind,size=None):
        self.send_response(code)
        self.send_header("Content-Type",kind)
        self.send_header("Cache-Control","no-store")
        self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("X-Frame-Options","DENY")
        self.send_header("Referrer-Policy","no-referrer")
        if self.new_session:
            self.send_header("Set-Cookie","pp_session="+self.owner+"; HttpOnly; SameSite=Strict; Path=/")
        if size is not None:
            self.send_header("Content-Length",str(size))
        self.end_headers()

    def send_json(self,value,code=200):
        payload=json.dumps(value,ensure_ascii=False,allow_nan=False).encode()
        self.headers_for(code,"application/json; charset=utf-8",len(payload))
        self.wfile.write(payload)

    def body(self):
        if self.headers.get_content_type()!="application/json":
            raise Problem(415,"Send application/json.")
        origin=self.headers.get("Origin")
        if origin and urlsplit(origin).netloc!=self.headers.get("Host"):
            raise Problem(403,"Cross-origin actions are disabled.")
        try:
            length=int(self.headers.get("Content-Length","0"))
        except ValueError:
            raise Problem(400,"Invalid request size.")
        if not 1<=length<=65536:
            raise Problem(413,"Request body must be between 1 and 65536 bytes.")
        try:
            obj=json.loads(self.rfile.read(length))
        except (ValueError,UnicodeError):
            raise Problem(400,"Request body must be valid JSON.")
        if not isinstance(obj,dict):
            raise Problem(400,"Expected a JSON object.")
        return obj

    def stream(self,rid):
        jobs=self.server.jobs
        state=jobs.get(rid,self.owner)
        try:
            cursor=int(self.headers.get("Last-Event-ID") or parse_qs(urlsplit(self.path).query).get("after",["0"])[0])
        except ValueError:
            raise Problem(400,"Invalid event cursor.")
        self.headers_for(200,"text/event-stream; charset=utf-8")
        self.wfile.write(b"retry: 1200\n\n")
        self.wfile.flush()
        while True:
            rows=jobs.events(rid,cursor)
            for row in rows:
                data=json.dumps(row,ensure_ascii=False)
                self.wfile.write(f'id: {row["seq"]}\ndata: {data}\n\n'.encode())
                cursor=row["seq"]
            if rows:
                self.wfile.flush()
            with jobs.changed:
                with jobs.db() as db:
                    status=db.execute("SELECT status FROM runs WHERE id=?",(rid,)).fetchone()[0]
                if status!="running" and not jobs.events(rid,cursor):
                    break
                if not jobs.events(rid,cursor):
                    jobs.changed.wait(6)
                    self.wfile.write(b": keepalive\n\n")
                    self.wfile.flush()

    def route(self,post):
        self.setup_session()
        path=urlsplit(self.path).path.rstrip("/") or "/"
        jobs=self.server.jobs
        if post:
            obj=self.body()
            if path=="/api/runs":
                req=RunRequest.model_validate(obj)
                return self.send_json(jobs.create(self.owner,req.case_id,req.mode,req.paused),201)
            if path=="/api/intake":
                from .intake import intake
                from .logsearch import search_log
                req=IntakeRequest.model_validate(obj)
                text,mode=req.text,req.mode
                if not isinstance(text,str) or not 1<=len(text.strip())<=18000 or mode not in ("local","sie"):
                    raise Problem(400,"Paste a CI log of 1–18,000 characters and select a valid intake mode.")
                if not self.server.intakes.acquire(blocking=False):
                    raise Problem(429,"Intake workers are busy.")
                traces=[]
                started=time.perf_counter()
                trace_token=HTTP_TRACE.set(traces.append)
                try:
                    HTTP_TIMEOUT.set(8)
                    record=Incident.model_validate(intake(text,mode=mode)).model_dump()
                    known_test=record["test"] and any(re.search(r"\b"+re.escape(record["test"])+r"\b",c["sample_log"]) for c in case_list(jobs))
                    search_input = "Repository: pallets/click\n"+text if known_test else text
                    record["search"]=search_log(search_input,mode="sie" if mode=="sie" else "lexical",
                                                min_confidence=float(os.getenv("PROOFPATCH_MIN_CONFIDENCE",".75")))
                finally:
                    HTTP_TRACE.reset(trace_token)
                    self.server.intakes.release()
                matches=[]
                for case in case_list(jobs):
                    names=set(re.findall(r'\btest_[a-zA-Z0-9_]+\b',case["sample_log"]))
                    names.discard("test_regression")
                    if record["test"] and names.intersection(re.findall(r'\btest_[a-zA-Z0-9_]+\b',record["test"])):
                        matches.append(case["id"])
                record.update(matched_case_id=matches[0] if len(matches)==1 and record["status"]=="ready" else None,mode=mode)
                record.update(threshold=float(os.getenv("PROOFPATCH_MIN_CONFIDENCE",".75")),model=sie_model("SIE_INTAKE_MODEL") if mode=="sie" else None)
                record.update(trace=traces,seconds=round(time.perf_counter()-started,4))
                return self.send_json(record)
            found=re.fullmatch(r"/api/runs/([a-f0-9]{24})/(control|reviews)",path)
            if found:
                rid,kind=found.groups()
                if kind=="control":
                    return self.send_json(jobs.control(rid,self.owner,Control.model_validate(obj).action))
                req=Review.model_validate(obj)
                return self.send_json(jobs.review(rid,self.owner,req.case_id,req.decision,req.patch_sha256,req.note))
        else:
            if path=="/api/bootstrap":
                records=[{**r,"case_mode":"replay","decision":adjudicate(r),"patch_sha256":patch_hash(r)} for r in jobs.archive.values()]
                return self.send_json(dict(cases=case_list(jobs),recordings=records,runs=jobs.summaries(self.owner),metrics=metrics(),sie_configured=sie_configured(),agent_configured=agent_configured(),
                                           mutants=public_catalog(),pr_repo=pr_repo()))
            if path=="/api/metrics":
                return self.send_json(metrics())
            if path=="/healthz":
                return self.send_json({"status":"ok"})
            found=re.fullmatch(r"/api/runs/([a-f0-9]{24})(?:/(events|patch)(?:/([a-z-]+))?)?",path)
            if found:
                rid,kind,cid=found.groups()
                if kind=="events":
                    return self.stream(rid)
                state=jobs.get(rid,self.owner)
                if kind=="patch":
                    patch=next((r["diff"] for r in state["results"] if r["id"]==cid and r["diff"]),None)
                    if not patch:
                        raise Problem(404,"Patch unavailable.")
                    data=patch.encode()
                    self.send_response(200)
                    self.send_header("Content-Type","text/x-diff; charset=utf-8")
                    self.send_header("Content-Disposition",f'attachment; filename="{cid}.patch"')
                    self.send_header("Content-Length",str(len(data)))
                    self.end_headers()
                    return self.wfile.write(data)
                return self.send_json(state)
            if path in ("/evidence/index.html","/evidence/evidence.json","/demo/walkthrough.mp4"):
                file=ROOT/path.lstrip("/")
            else:
                file=(ROOT/"web"/("index.html" if path=="/" else path.lstrip("/"))).resolve()
                if not file.is_relative_to((ROOT/"web").resolve()):
                    raise Problem(404,"Unknown resource.")
            if file.is_file():
                data=file.read_bytes()
                self.headers_for(200,mimetypes.guess_type(str(file))[0] or "application/octet-stream",len(data))
                return self.wfile.write(data)
        raise Problem(404,"Unknown resource.")

    def dispatch(self,post):
        try:
            self.route(post)
        except (ConnectionError, BrokenPipeError):
            pass
        except Problem as error:
            self.send_json({"error":str(error)},error.status)
        except ValidationError as error:
            fields=[{"field":".".join(map(str,e["loc"])),"reason":e["msg"]} for e in error.errors(include_input=False)]
            self.send_json({"error":"; ".join(f'{f["field"]}: {f["reason"]}' for f in fields),"fields":fields},422)
        except ValueError as error:
            self.send_json({"error":str(error)[:200]},400)
        except Exception:
            self.send_json({"error":"The operation failed. Refresh the run to inspect recorded evidence."},500)

    def do_GET(self):
        self.dispatch(False)

    def do_POST(self):
        self.dispatch(True)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host",default="127.0.0.1")
    parser.add_argument("--port",type=int,default=int(os.getenv("PORT","8080")))
    args=parser.parse_args()
    folder=Path(os.getenv("PROOFPATCH_STATE","runs/command-center"))
    from .engine import protect_controller
    protect_controller()
    with Service((args.host,args.port),folder) as service:
        print(f"Patch Slip listening on http://{args.host}:{service.server_port}",flush=True)
        service.serve_forever()


if __name__=="__main__":
    main()
