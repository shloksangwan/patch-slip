"""Open a real pull request for an approved patch, inside the operator's own fork.

Safety rules:
- Only PROOFPATCH_PR_REPO, which must be a fork of the case's upstream. Never the upstream itself.
- Only after a human approved the exact patch hash (the caller enforces this).
- One PR per patch hash; the caller also caps PRs per day.
"""
from __future__ import annotations

import base64
import json
import os
import re
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlsplit
from urllib.request import Request, urlopen

API = "https://api.github.com"
REPO = re.compile(r"^[A-Za-z0-9-]{1,39}/[A-Za-z0-9._-]{1,100}$")


class PRError(RuntimeError):
    pass


def pr_repo() -> str:
    repo = os.getenv("PROOFPATCH_PR_REPO", "")
    return repo if REPO.match(repo) and os.getenv("GITHUB_TOKEN") else ""


def _call(method: str, path: str, body: dict | None = None, ok404: bool = False):
    request = Request(API + path, method=method, data=json.dumps(body).encode() if body is not None else None, headers={
        "Authorization": f'Bearer {os.environ["GITHUB_TOKEN"]}', "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28", "Content-Type": "application/json", "User-Agent": "patch-slip"})
    try:
        with urlopen(request, timeout=20) as response:
            return json.loads(response.read() or b"null")
    except HTTPError as err:
        if ok404 and err.code == 404:
            return None
        raise PRError(f"GitHub returned HTTP {err.code} for {method} {path.split('?')[0]}.") from None
    except (URLError, OSError):
        raise PRError("GitHub is unreachable.") from None


def _upstream(meta: dict) -> str:
    parts = urlsplit(meta.get("upstream", ""))
    name = parts.path.strip("/").removesuffix(".git")
    if parts.netloc != "github.com" or not REPO.match(name):
        raise PRError("The case has no GitHub upstream.")
    return name


def _branch_sha(repo: str, branch: str):
    ref = _call("GET", f"/repos/{repo}/git/ref/heads/{quote(branch, safe='/')}", ok404=True)
    return ref["object"]["sha"] if ref else None


def _ensure_branch(repo: str, branch: str, sha: str) -> str:
    current = _branch_sha(repo, branch)
    if current:
        return current
    _call("POST", f"/repos/{repo}/git/refs", {"ref": f"refs/heads/{branch}", "sha": sha})
    return sha


def _put_file(repo: str, branch: str, path: str, content: bytes, message: str) -> None:
    existing = _call("GET", f"/repos/{repo}/contents/{quote(path)}?ref={quote(branch, safe='')}", ok404=True)
    if existing and base64.b64decode(existing.get("content", "")) == content:
        return
    body = {"message": message, "content": base64.b64encode(content).decode(), "branch": branch}
    if existing:
        body["sha"] = existing["sha"]
    _call("PUT", f"/repos/{repo}/contents/{quote(path)}", body)


def upstream_path(meta: dict, rel: str) -> str:
    if not rel.startswith("src/click/"):
        raise PRError("Only Click source files can be proposed.")
    return meta.get("upstream_package_path", "src/click/") + rel[len("src/click/"):]


def open_pr(meta: dict, result: dict, base_content: bytes, fixed_content: bytes, signature: str, note: str = "") -> dict:
    repo = pr_repo()
    if not repo:
        raise PRError("Pull requests are not configured.")
    upstream = _upstream(meta)
    if repo.lower() == upstream.lower():
        raise PRError("Refusing to open a pull request on the upstream project.")
    info = _call("GET", f"/repos/{repo}")
    if not info.get("fork") or (info.get("parent") or {}).get("full_name", "").lower() != upstream.lower():
        raise PRError(f"{repo} must be a fork of {upstream}.")
    owner = repo.split("/")[0]
    path = upstream_path(meta, result["repaired_file"])
    case_id = result["id"]
    head = f"patch-slip/fix-{signature[:12]}"
    existing = _call("GET", f"/repos/{repo}/pulls?state=all&head={quote(owner)}:{quote(head, safe='')}")
    if existing:
        return {"url": existing[0]["html_url"], "number": existing[0]["number"], "reused": True}
    base = f"patch-slip/{case_id}"
    base_sha = _ensure_branch(repo, base, meta["base_sha"])
    if meta.get("planted"):
        # Record the judge's bug as its own commit so the pull request shows only the repair.
        planted = meta["planted"]
        _put_file(repo, base, path, base_content,
                  f'Plant bug for Patch Slip demo: {planted["description"]} in {planted["function"]}')
        base_sha = _branch_sha(repo, base)
    _ensure_branch(repo, head, base_sha)
    _put_file(repo, head, path, fixed_content, f'Patch Slip: {result["reason"][:120]}')
    if (result.get("repro_test") or {}).get("code"):
        _put_file(repo, head, f"tests/test_issue_{case_id.replace('-', '_')}.py", result["repro_test"]["code"].encode(),
                  "Patch Slip: regression test written from the issue")
    pr = _call("POST", f"/repos/{repo}/pulls", {
        "title": (f'Patch Slip: repair a planted bug in {meta["planted"]["function"]}' if meta.get("planted")
                  else f'Patch Slip: {result["title"]}')[:200], "head": head, "base": base,
        "body": pr_body(meta, result, signature, note), "maintainer_can_modify": False})
    return {"url": pr["html_url"], "number": pr["number"], "reused": False}


def _tail(text: str, lines: int = 25) -> str:
    return "\n".join((text or "").strip().splitlines()[-lines:]).replace("```", "'''")


def pr_body(meta: dict, result: dict, signature: str, note: str) -> str:
    checks = result.get("checks") or []
    before = checks[0] if checks else {}
    after = next((c for c in reversed(checks) if c.get("stage") == "after" and c.get("passed")), {})
    compat = next((c for c in reversed(checks) if c.get("stage") == "compat_after"), None)
    agent = result.get("agent") or {}
    lines = [f'**{result["title"]}**', "", result.get("summary", "")]
    if meta.get("issue_url"):
        lines += ["", f'Upstream report: {meta["issue_url"]}']
    if meta.get("planted"):
        p = meta["planted"]
        lines += ["", f'This repairs a bug a judge planted live: it {p["description"]} in `{p["function"]}` '
                      f'(`{p["file"]}` line {p["line"]}). The agent was not told where.']
    if result.get("repro_test"):
        t = result["repro_test"]
        lines += ["", "### Test written from the issue",
                  "The existing suite passed while the bug was present, so the agent first wrote this test. "
                  f'It failed before the fix and passes after. Expected behavior: {t.get("expected", "")}',
                  "```python", _tail(t["code"], 200), "```"]
    lines += ["", "### Before", f'{before.get("tests", "?")} tests ran; the suite failed.', "```", _tail(before.get("output", "")), "```",
              "", "### Patch", "```diff", result.get("diff", "").strip(), "```",
              "", "### After", f'{after.get("tests", "?")} tests passed with the original test files (checksum unchanged).']
    if compat:
        lines.append(f'Compatibility suite: {"passed" if compat.get("passed") else "failed"} ({compat.get("tests")} tests).')
    lines += ["", "### How it was produced",
              f'- Agent model: {agent.get("model", "n/a")}, {agent.get("turns", "?")} turns, '
              f'{agent.get("input_tokens", 0) + agent.get("output_tokens", 0)} tokens',
              f'- Code search: {result.get("retrieval_mode")} ({result.get("model", "")})',
              f'- Decision: {result["decision"]["verdict"]}. {result["reason"]}',
              "", "### Audit",
              f"- Patch SHA-256: `{signature}`",
              f'- Test files SHA-256: `{result.get("test_sha256", "")}`',
              "- Opened by Patch Slip after a human approved this exact patch hash."]
    if note:
        lines.append(f"- Reviewer note: {note[:500]}")
    return "\n".join(lines)
