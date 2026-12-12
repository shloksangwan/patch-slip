"""A small durable job queue. Only the three shipped Python snapshots can run here."""
from __future__ import annotations
import hashlib
import json
import os
import secrets
import sqlite3
import subprocess
import tempfile
import threading
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from .intake import sie_model
from .decisions import adjudicate, patch_hash
from .engine import ROOT, copy_case, edit_target
from .retrieval import HTTP_TIMEOUT, HTTP_TRACE
from .runner import run
from .breakit import is_break, materialize, mutant_for
from .github_pr import PRError, open_pr, pr_repo

CASE_IDS = ("boolean-option", "path-diagnostic", "wrapped-help", "empty-default", "completion-name")


def now():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def agent_configured():
    return bool(os.getenv("LLM_API_KEY"))


def sie_configured():
    return bool(os.getenv("SIE_API_KEY") or os.getenv("SIE_BASE_URL"))


class Problem(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


class Jobs:
    def __init__(self, directory):
        directory.mkdir(parents=True,exist_ok=True)
        self.path = directory/"command-center.sqlite3"
        self.changed = threading.Condition(threading.RLock())
        self.stepping = {}
        self.archive = {r["id"]:r for r in json.loads((ROOT/"evidence/evidence.json").read_text()) if r["retrieval_mode"]=="sie"}
        with self.db() as db:
            db.executescript("""
            PRAGMA journal_mode=WAL;
            CREATE TABLE IF NOT EXISTS runs(id TEXT PRIMARY KEY,owner TEXT,case_id TEXT,mode TEXT,status TEXT,paused INTEGER,created TEXT);
            CREATE TABLE IF NOT EXISTS events(seq INTEGER PRIMARY KEY AUTOINCREMENT,run TEXT,case_id TEXT,stage TEXT,detail TEXT,data TEXT,at TEXT,mode TEXT);
            CREATE INDEX IF NOT EXISTS events_run ON events(run,seq);
            CREATE TABLE IF NOT EXISTS results(run TEXT,case_id TEXT,body TEXT,PRIMARY KEY(run,case_id));
            CREATE TABLE IF NOT EXISTS reviews(run TEXT,case_id TEXT,body TEXT,approved_source BLOB,PRIMARY KEY(run,case_id));
            CREATE TRIGGER IF NOT EXISTS protect_events_update BEFORE UPDATE ON events BEGIN SELECT RAISE(ABORT,'immutable audit'); END;
            CREATE TRIGGER IF NOT EXISTS protect_events_delete BEFORE DELETE ON events BEGIN SELECT RAISE(ABORT,'immutable audit'); END;
            """)
            for row in db.execute("SELECT * FROM runs WHERE status='running'").fetchall():
                self._log(db,row["id"],None,"finished","Worker interrupted by server restart.",{},row["mode"])
            db.execute("UPDATE runs SET status='interrupted',paused=0 WHERE status='running'")

    @contextmanager
    def db(self):
        db=sqlite3.connect(self.path, timeout=10)
        db.row_factory=sqlite3.Row
        try:
            with db:
                yield db
        finally:
            db.close()

    @staticmethod
    def _log(db,rid,cid,stage,detail,data,mode):
        db.execute("INSERT INTO events(run,case_id,stage,detail,data,at,mode) VALUES(?,?,?,?,?,?,?)",
                   (rid,cid,stage,detail,json.dumps(data),now(),mode))

    def emit(self,rid,cid,stage,detail,data,mode):
        with self.changed:
            with self.db() as db:
                self._log(db,rid,cid,stage,detail,data,mode)
            self.changed.notify_all()

    @staticmethod
    def _owner(db,rid,owner):
        row=db.execute("SELECT * FROM runs WHERE id=? AND owner=?",(rid,owner)).fetchone()
        if not row:
            raise Problem(404,"Run not found in this session.")
        return row

    @staticmethod
    def _summary(row):
        return {k:(bool(row[k]) if k=="paused" else row[k]) for k in ("id","case_id","mode","status","paused","created")}

    def summaries(self,owner):
        with self.db() as db:
            return [self._summary(r) for r in db.execute("SELECT * FROM runs WHERE owner=? ORDER BY created DESC LIMIT 20",(owner,))]

    def events(self,rid,after=0):
        with self.db() as db:
            return [{**dict(r),"data":json.loads(r["data"])} for r in db.execute(
                "SELECT seq,case_id,stage,detail,data,at,mode FROM events WHERE run=? AND seq>? ORDER BY seq",(rid,after))]

    def get(self,rid,owner):
        with self.db() as db:
            row=self._owner(db,rid,owner)
            def items(table):
                return [json.loads(r["body"]) for r in db.execute("SELECT body FROM "+table+" WHERE run=? ORDER BY rowid",(rid,))]
            return {**self._summary(row),"events":self.events(rid),"results":items("results"),"reviews":items("reviews")}

    def create(self,owner,cid,mode,paused):
        if is_break(cid):
            try:
                mutant_for(cid)
            except KeyError:
                raise Problem(400,"Choose a bug from the Break-it catalog.") from None
            if mode!="agent":
                raise Problem(400,"Planted bugs are repaired by the agent.")
        elif cid not in ("all",*CASE_IDS) or mode not in ("sie","lexical","replay","agent","issue") or type(paused) is not bool:
            raise Problem(400,"Choose a bundled case, execution mode and Boolean pause setting.")
        rid=secrets.token_hex(12)
        with self.changed:
            with self.db() as db:
                if db.execute("SELECT count(*) FROM runs WHERE status='running' AND owner=?",(owner,)).fetchone()[0]:
                    raise Problem(409,"Finish or resume your current run first.")
                if db.execute("SELECT count(*) FROM runs WHERE status='running'").fetchone()[0]>=3:
                    raise Problem(429,"All workers are in use. Try again when a run finishes.")
                db.execute("INSERT INTO runs VALUES(?,?,?,?,?,?,?)",(rid,owner,cid,mode,"running",int(paused),now()))
                self._log(db,rid,None,"queued","Judge run queued.",{"case_id":cid},mode)
            self.stepping[rid]=0
        threading.Thread(target=self.worker,args=(rid,cid,mode),daemon=True).start()
        return self.get(rid,owner)

    def checkpoint(self,rid):
        end=time.monotonic()+300
        with self.changed:
            while True:
                with self.db() as db:
                    paused=db.execute("SELECT paused FROM runs WHERE id=?",(rid,)).fetchone()[0]
                if not paused:
                    return
                if self.stepping[rid]>0:
                    self.stepping[rid]-=1
                    return
                if time.monotonic()>=end:
                    raise TimeoutError("Presentation paused for five minutes. Start a new run.")
                self.changed.wait(min(end-time.monotonic(),5))

    def control(self,rid,owner,action):
        if action not in ("pause","step","resume"):
            raise Problem(400,"Unknown presentation control.")
        with self.changed:
            with self.db() as db:
                row=self._owner(db,rid,owner)
                if row["status"]!="running":
                    raise Problem(409,"This run has finished.")
                db.execute("UPDATE runs SET paused=? WHERE id=?",(int(action!="resume"),rid))
                self.stepping[rid]=self.stepping.get(rid,0)+1 if action=="step" else 0
                self._log(db,rid,None,"control","Presenter selected "+action+".",{"action":action},row["mode"])
            self.changed.notify_all()
        return self.get(rid,owner)

    def worker(self,rid,cid,mode):
        HTTP_TIMEOUT.set(8.0)
        status="complete"
        try:
            for case in CASE_IDS if cid=="all" else [cid]:
                active=mode
                def observe(stage,detail,data):
                    self.checkpoint(rid)
                    self.emit(rid,case,stage,detail,data,active)
                if active=="issue" and is_break(case):
                    active="agent"  # a planted bug already fails Click's suite; nothing to reproduce
                if active in ("agent","issue") and not agent_configured():
                    active="replay"
                    observe("fallback","The repair agent is unconfigured. Opening the recorded run.",{"reason":"no_model_key"})
                if active in ("agent","issue"):
                    ranker="sie" if sie_configured() else "lexical"
                    if is_break(case):
                        with tempfile.TemporaryDirectory(prefix="patch-slip-break-") as tmp:
                            record=run(materialize(case,Path(tmp)),ranker,"agent",observer=observe)
                    else:
                        record=run(ROOT/"cases"/case,ranker,"agent",observer=observe,reproduce=active=="issue")
                elif active=="sie" and not sie_configured():
                    active="replay"
                    observe("fallback","SIE is unconfigured. Opening the recorded SIE run.",{"reason":"no_endpoint"})
                if active not in ("replay","agent","issue"):
                    record=run(ROOT/"cases"/case,active,observer=observe)
                    if record["status"]=="failed" and active=="sie" and not record["ranking"] and any(
                            e["step"]=="Source search" for e in record["events"]):
                        self.emit(rid,case,"fallback","Live scoring failed. Showing the recorded SIE run.",{"error":record["reason"]},"replay")
                        active="replay"
                if active=="replay" and case not in self.archive:
                    observe("fallback","No recorded run exists for this case. Configure the model or SIE key for a live run.",{"reason":"no_recording"})
                    continue
                if active=="replay":
                    record=json.loads(json.dumps(self.archive[case]))
                    observe("Recorded baseline","Original run output from the evidence bundle.",{"check":record["checks"][0]})
                    observe("Recorded ranking","Original SIE output and model.",{"ranking":record["ranking"],"model":record["model"],"seconds":record["retrieval_seconds"]})
                    observe("Recorded proposal","Inspect the captured candidate diff.",{"diff":record["diff"]})
                    for check in record["checks"][1:]:
                        observe("Recorded verification",check["stage"],{"check":check})
                    observe("Recorded policy check",record["blocked_action"]["reason"],record["blocked_action"])
                record.update(case_mode=active,decision=adjudicate(record),patch_sha256=patch_hash(record))
                observe("Decision",record["reason"],record["decision"])
                from .intake import guard_message
                guard_start=time.perf_counter()
                # This message is a candidate for release to the review channel.
                # Its contents leave the controller only on an explicit guard pass.
                draft=f'{record["title"]}: {record["decision"]["verdict"]}. {record["reason"]}'
                guards = {}
                hindi = {"Accept":"सुधार जाँच में सफल रहा। अनुमोदन आवश्यक है।",
                         "Hold":"सुधार रोक दिया गया है। परीक्षण और नियम देखें।",
                         "Ask":"निर्णय लेने के लिए अधिक जानकारी आवश्यक है।"}
                for language, message in (("en",draft),("hi",hindi[record["decision"]["verdict"]])):
                    if active=="replay":
                        guards[language]={"allow":False,"status":"unavailable","reason":"Historical run contains no outgoing message or guard call.","text":None}
                        continue
                    token=HTTP_TRACE.set(lambda payload: observe("SIE message moderation","Reviewer message moderation response.",payload))
                    try:
                        guards[language]=guard_message(message,language=language)
                        if not guards[language]["allow"] and sie_model("SIE_GUARD_MODEL") and "unrecognized verdict" in guards[language]["reason"]:
                            revised = {"en":"Review the attached test results before making a decision.",
                                       "hi":"निर्णय लेने से पहले परीक्षण के परिणाम देखें।"}[language]
                            corrected=guard_message(revised,language=language)
                            guards[language]={**corrected,"original_draft":message,"revised":True}
                    finally:
                        HTTP_TRACE.reset(token)
                guard={**guards["en"],"translations":guards,"model":sie_model("SIE_GUARD_MODEL")}
                record["guard"]=guard
                observe("Message guard",guard.get("reason") or guard.get("status",""),{"guard":guard,"seconds":round(time.perf_counter()-guard_start,4)})
                with self.changed:
                    with self.db() as db:
                        db.execute("INSERT INTO results VALUES(?,?,?)",(rid,case,json.dumps(record)))
                        self._log(db,rid,case,"case_complete",record["reason"],{"status":record["status"],"verdict":record["decision"]["verdict"]},active)
                    self.changed.notify_all()
                if record["status"]=="failed":
                    status="failed"
        except Exception as error:
            status="failed"
            self.emit(rid,None,"error",str(error)[:400],{},mode)
        finally:
            with self.changed:
                with self.db() as db:
                    db.execute("UPDATE runs SET status=?,paused=0 WHERE id=?",(status,rid))
                    self._log(db,rid,None,"finished","Run finished.",{"status":status},mode)
                self.stepping.pop(rid,None)
                self.changed.notify_all()

    PR_DAILY_CAP=int(os.getenv("PROOFPATCH_PR_DAILY_CAP","20"))

    def pull_request(self,db,meta,result,base_content,source,signature,note):
        """Open (or reuse) the pull request for an approved patch. Failures never block the approval."""
        for (body,) in db.execute("SELECT body FROM reviews"):
            earlier=json.loads(body).get("pull_request") or {}
            if json.loads(body).get("patch_sha256")==signature and earlier.get("url"):
                return {**earlier,"reused":True}
        today=now()[:10]
        opened=sum(1 for (body,) in db.execute("SELECT body FROM reviews")
                   if json.loads(body).get("at","").startswith(today) and (json.loads(body).get("pull_request") or {}).get("url"))
        if opened>=self.PR_DAILY_CAP:
            return {"error":"Daily pull request limit reached."}
        try:
            return open_pr(meta,result,base_content,source,signature,note)
        except PRError as err:
            return {"error":str(err)}

    def review(self,rid,owner,cid,decision,signature,note=""):
        if (cid not in CASE_IDS and not is_break(cid)) or decision not in ("approve","reject") or not isinstance(signature,str):
            raise Problem(400,"Supply a case, decision and patch hash.")
        with self.changed:
            with self.db() as db:
                self._owner(db,rid,owner)
                existing=db.execute("SELECT body FROM reviews WHERE run=? AND case_id=?",(rid,cid)).fetchone()
                if existing:
                    reviewed=json.loads(existing["body"])
                    if reviewed["decision"]==decision and reviewed["patch_sha256"]==signature:
                        return reviewed
                    raise Problem(409,"A decision has already been recorded for this patch.")
                row=db.execute("SELECT body FROM results WHERE run=? AND case_id=?",(rid,cid)).fetchone()
                if not row: raise Problem(409,"Wait for verification to finish.")
                result=json.loads(row["body"])
                if not result["diff"] or signature!=patch_hash(result): raise Problem(409,"Patch hash mismatch.")
                if decision=="approve" and not result["decision"]["approval_required"]:
                    raise Problem(409,"Resolve the compatibility hold before approving this candidate.")
                source=None
                pr=None
                action="Rejected"
                if decision=="approve":
                    if result["case_mode"]=="replay":
                        action="Rehearsal approval recorded"
                    else:
                        with tempfile.TemporaryDirectory() as tmp:
                            tree=Path(tmp)/"review"
                            origin=materialize(cid,Path(tmp)) if is_break(cid) else ROOT/"cases"/cid
                            meta=json.loads((origin/"case.json").read_text())
                            copy_case(origin,tree)
                            base_content=edit_target(tree,result["repaired_file"]).read_bytes()
                            subprocess.run(["git","apply","--no-index","--whitespace=nowarn","-"],input=result["diff"],text=True,
                                           cwd=tree,check=True,capture_output=True,timeout=8)
                            source=edit_target(tree,result["repaired_file"]).read_bytes()
                        action="Applied to isolated review copy"
                        if pr_repo():
                            pr=self.pull_request(db,meta,result,base_content,source,signature,note)
                record=dict(case_id=cid,decision=decision,patch_sha256=signature,action=action,at=now(),note=note,
                            source_sha256=hashlib.sha256(source).hexdigest() if source else None,pull_request=pr)
                db.execute("INSERT INTO reviews VALUES(?,?,?,?)",(rid,cid,json.dumps(record),source))
                self._log(db,rid,cid,"review",action,record,result["case_mode"])
            self.changed.notify_all()
        return record
