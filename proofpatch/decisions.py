"""Derive release decisions from observed evidence, independent of a model."""
import hashlib


def adjudicate(record):
    checks = record.get("checks", [])
    def latest(stage):
        return next((c for c in reversed(checks) if c["stage"] == stage), None)
    before, after = latest("before"), latest("after")
    contract = latest("compat_after")
    upstream = record.get("upstream_suite")
    rules = []
    def rule(name, passed, reason):
        rules.append(dict(name=name, passed=passed, reason=reason))
    rule("Reproduced failure", bool(before and before["returncode"] == 1 and before["tests"]),
         "Original regression must fail before a repair can be considered.")
    rule("Frozen regression tests", bool(after and after["passed"] and before and after["tests"] == before["tests"]),
         "The same number of tests must pass after the candidate edit.")
    rule("Original compatibility", contract.get("passed") if contract else None,
         "The previously passing compatibility test must still pass.")
    rule("Independent upstream suite", not bool(upstream.get("conflict")) if upstream else None,
         "A matching audited patch must preserve the wider suite." if upstream else "No matching independent run.")
    status = record["status"]
    verdict = {"verified":"Accept","needs_review":"Hold","abstained":"Ask"}.get(status,"Hold")
    return {"verdict":verdict, "rules":rules,"reason":record.get("reason",""),
            "approval_required":verdict=="Accept" and bool(record.get("diff"))}


def patch_hash(record):
    patch = record.get("diff")
    return hashlib.sha256(patch.encode()).hexdigest() if patch else None
