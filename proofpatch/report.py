"""Render portable HTML from Patch Slip's recorded runs. No network or build step."""

import re
from base64 import b64encode
from collections import Counter
from html import escape
from pathlib import Path
from statistics import median
from urllib.parse import urlsplit


def _e(value):
    return escape(str(value if value is not None else ''), quote=True)


def _number(value, digits=2):
    return f'{value:.{digits}f}' if isinstance(value, (int, float)) else '—'


def _url(value):
    try:
        parsed = urlsplit(str(value))
        if parsed.scheme in {'https', 'http'} and parsed.hostname:
            return _e(value)
    except ValueError:
        pass
    return ''


_STATUS = {
    'verified': ('Verified', 'green'), 'failed': ('Failed', 'red'),
    'needs_review': ('Needs review', 'amber'), 'blocked': ('Blocked', 'amber'), 'abstained': ('Abstained', 'amber'),
}


def _badge(status):
    label, color = _STATUS.get(status, (status or 'Unknown', 'muted'))
    return f'<span class="badge {color}"><i></i>{_e(label)}</span>'


def _mode(run):
    proposal = {'history': 'History search', 'model': 'Model proposal', 'live': 'Model proposal', 'replay': 'Saved proposal'}.get(run.get('mode'), run.get('mode') or 'Unrecorded proposal mode')
    retrieval = {'sie': 'SIE retrieval', 'lexical': 'Lexical retrieval'}.get(run.get('retrieval_mode'), run.get('retrieval_mode') or 'Unrecorded retrieval mode')
    return f'{_e(proposal)} · {_e(retrieval)}'


def _checks(run, stage):
    checks = [check for check in run.get('checks', []) if check.get('stage') == stage]
    output = []
    for check in checks:
        rc = check.get('returncode')
        cmd = check.get('command', '')
        if isinstance(cmd, list):
            cmd = ' '.join(str(arg) for arg in cmd)
        color = 'green' if rc == 0 else 'red' if isinstance(rc, int) else 'muted'
        detail = _e(check.get('output', '')).strip() or 'No output recorded.'
        lines = str(check.get('output') or '').splitlines()
        headline = next((line.strip() for line in reversed(lines) if line.strip()), '')
        error = next((line.strip() for line in reversed(lines) if line.startswith(('AssertionError:', 'TypeError:', 'ValueError:'))), '')
        observed = f'<div class="observed">{_e(error)}</div>' if rc and error else ''
        label = f'Trial {_e(check["attempt"])} · ' if 'attempt' in check else ''
        count = f'{_e(check["tests"])} tests · ' if 'tests' in check else ''
        output.append(f'''<details class="check"><summary>
        <span class="check-row"><span class="exit {color}">Exit {_e(rc if rc is not None else '—')}</span>
        <span class="time">{label}{count}{_number(check.get('seconds'))} s</span></span>
        <code class="command">{_e(cmd)}</code><code class="result-line">{_e(headline)}</code>{observed}<span class="expand">Test output</span></summary>
        <pre class="terminal" tabindex="0">{detail}</pre></details>''')
    if stage == 'after' and len(output) > 1:
        earlier = ''.join(output[:-1])
        return output[-1] + f'<details class="earlier"><summary>{len(output) - 1} earlier trials</summary>{earlier}</details>'
    return ''.join(output) or '<p class="empty">No check recorded.</p>'


def _diff(diff):
    lines = diff.splitlines()
    counts = Counter()
    markup = []
    for line in lines:
        if line.startswith(('+++ ', '--- ', 'diff ', 'index ')):
            role = 'file'
        elif line.startswith('@@'):
            role = 'hunk'
        elif line.startswith('+'):
            role = 'add'
        elif line.startswith('-'):
            role = 'remove'
        else:
            role = 'context'
        counts[role] += 1
        markup.append(f'<span class="diff-line {role}">{_e(line) or " "}</span>')
    content = ''.join(markup)
    volume = f'<span class="diff-count"><b>+{counts["add"]}</b> <b>−{counts["remove"]}</b></span>'
    if not lines:
        return '<p class="empty">No patch recorded.</p>', ''
    return f'<pre class="diff" aria-label="Unified diff" tabindex="0">{content}</pre>', volume


def _retrieval(run):
    ranked = run.get('ranking', [])
    rank = run.get('source_rank')
    metric = f'<span class="metric-chip">Reference {_e(run.get("rank_unit") or "source")} rank <b>#{_e(rank)}</b></span>' if rank is not None else ''
    if rank is None and ranked:
        metric = f'<span class="metric-chip">Reference outside top {len(ranked)}</span>'
    def row(index, item):
        return f'<tr><td>{index}</td><td><code>{_e(item.get("id"))}</code></td><td>{_number(item.get("score"), 4)}</td></tr>'
    layout = '<thead><tr><th>Rank</th><th>Source candidate</th><th>Score</th></tr></thead>'
    rows = [row(index, item) for index, item in enumerate(ranked, 1)]
    table = f'<div class="table-wrap"><table>{layout}<tbody>{"".join(rows[:6])}</tbody></table></div>' if rows else '<p class="empty">No candidates recorded.</p>'
    if len(rows) > 6:
        table += f'<details class="more"><summary>Show remaining {len(rows)-6} candidates</summary><div class="table-wrap"><table>{layout}<tbody>{"".join(rows[6:])}</tbody></table></div></details>'
    meta = []
    if ranked:
        text = f'{len(ranked)} returned'
        if run.get('candidate_count'):
            text += f' of {_e(run["candidate_count"])} indexed'
        meta.append(text)
    if run.get('model'):
        meta.append(_e(run['model']))
    if 'retrieval_seconds' in run:
        meta.append(f'{_number(run["retrieval_seconds"])} s retrieval')
    foot = f'<div class="revisions">{" · ".join(meta)}</div>' if meta else ''
    return f'<section class="panel"><div class="panel-head"><h3>Source retrieval</h3>{metric}</div>{table}{foot}</section>'



def _events(run):
    sequence = run.get('events', [])
    rows = ''.join(f'<li><strong>{_e(entry.get("step"))}</strong><span>{_e(entry.get("detail"))}</span></li>' for entry in sequence)
    audit = f'<ol class="timeline">{rows}</ol>' if rows else '<p class="empty">No events recorded.</p>'
    block = run.get('blocked_action') or {}
    guard = ''
    if block:
        blocked = block.get('blocked') is True
        guard = f'''<div class="guard {'guard-ok' if blocked else 'guard-no'}"><strong>{'Action blocked' if blocked else 'Action allowed'}</strong>
        <code>{_e(block.get('action'))}</code><p>{_e(block.get('reason'))}</p></div>'''
    return f'<section class="panel"><div class="panel-head"><h3>Policy &amp; audit</h3></div>{guard}{audit}</section>'


def _compatibility(run):
    recorded = {check.get('stage') for check in run.get('checks', [])}
    suite = run.get('upstream_suite') or {}
    if not (recorded & {'compat_before', 'compat_after'} or suite):
        return ''
    focused = ''
    if recorded & {'compat_before', 'compat_after'}:
        focused = f'''<h4 class="section-label">Frozen upstream check</h4><div class="stages">
        <div><h4>Before patch</h4>{_checks(run, 'compat_before')}</div>
        <div><h4>After patch</h4>{_checks(run, 'compat_after')}</div></div>'''
    rows = []
    for key in ('before', 'after'):
        value = suite.get(key)
        if value:
            rows.append(f'<tr><th scope="row">{key.capitalize()} patch</th><td>{_e(value)}</td></tr>')
    broader = '<h4 class="section-label">Independent upstream suite · recorded for this patch</h4><div class="table-wrap"><table><tbody>' + ''.join(rows) + '</tbody></table></div>' if rows else ''
    conflict = suite.get('conflict')
    if conflict is True:
        conflict = 'The candidate patch causes a failure in the upstream test suite.'
    if conflict:
        broader += f'<p class="guard guard-no">{_e(conflict)}</p>'
    return f'<section class="panel"><div class="panel-head"><h3>Compatibility</h3></div>{focused}{broader}</section>'


def _run(run, index):
    title = _e(run.get('title') or run.get('id') or 'Untitled run')
    diff, counts = _diff(run.get('diff') or '')
    download = ''
    if run.get('status') in {'verified', 'needs_review'} and run.get('diff'):
        filename = re.sub(r'[^a-zA-Z0-9_-]+', '-', str(run.get('id') or 'review'))[:80]
        encoded = b64encode(run['diff'].encode('utf-8')).decode('ascii')
        label = 'Download for review' if run['status'] == 'needs_review' else 'Download patch'
        download = f'<a class="download" href="data:application/octet-stream;base64,{encoded}" download="{filename}.patch">{label}</a>'
    url = _url(run.get('issue_url'))
    issue = f'<a class="source" href="{url}" target="_blank" rel="noopener noreferrer">Upstream record ↗</a>' if url else ''
    revisions = ''
    for label, field in [('Prior', 'previous_sha'), ('Base', 'base_sha'), ('Upstream fix', 'fix_sha')]:
        sha = run.get(field)
        if sha:
            revisions += f'<span>{label} <code title="{_e(sha)}">{_e(str(sha)[:12])}</code></span>'
    reason_class = 'guard guard-no' if run.get('status') == 'needs_review' else 'reason'
    reason = f'<p class="{reason_class}">{_e(run["reason"])}</p>' if run.get('reason') else ''
    digest = run.get('test_sha256')
    fingerprint = f'<div class="revisions"><span>Test suite SHA-256 <code>{_e(digest)}</code></span></div>' if digest else ''
    return f'''<article class="run" id="run-{index}" data-retrieval="{_e(run.get('retrieval_mode'))}" aria-labelledby="title-{index}">
    <div class="run-head"><div class="case-id">{_e(run.get('id'))}</div><div class="title-row"><h2 id="title-{index}" tabindex="-1">{title}</h2>{_badge(run.get('status'))}</div>
    <p class="summary">{_e(run.get('summary'))}</p><div class="meta"><span>{_mode(run)}</span><span>{_e(run.get("backend") or "Local")} runner</span><span>{_number(run.get('elapsed_seconds'))} s elapsed</span>{issue}</div></div>
    <section class="panel"><div class="panel-head"><h3>Regression checks</h3></div>{reason}
    <div class="stages"><div><h4>Before patch</h4>{_checks(run, 'before')}</div><div><h4>After patch</h4>{_checks(run, 'after')}</div></div>{fingerprint}</section>
    {_compatibility(run)}<section class="panel"><div class="panel-head"><h3>Proposed patch</h3><div class="patch-actions">{counts}{download}</div></div>{diff}<div class="revisions">{revisions}</div></section>
    {_retrieval(run)}{_events(run)}</article>'''


def _comparison(runs):
    modes = {run.get('retrieval_mode') for run in runs}
    if not {'sie', 'lexical'} <= modes:
        return ''
    pairs = {}
    for run in runs:
        key = (run.get('id'), run.get('mode'), run.get('backend'))
        pairs.setdefault(key, {}).setdefault(run.get('retrieval_mode'), []).append(run)
    rows = []
    for (case, strategy, backend), pair in pairs.items():
        left = pair.get('lexical', [])
        right = pair.get('sie', [])
        for index in range(max(len(left), len(right))):
            cells = []
            for group in (left, right):
                if index >= len(group):
                    cells.append('<td>—</td>')
                    continue
                run = group[index]
                rank = run.get('source_rank')
                score = f'rank {rank}' if rank is not None else 'unranked'
                cells.append(f'<td>{_badge(run.get("status"))}<small class="paired-stat">{_e(score)} · {_e(run.get("attempts", 0))} trials</small></td>')
            rows.append(f'<tr><td>{_e(case)}<small class="paired-stat">{_e(strategy)} · {_e(backend or "unspecified backend")}</small></td>{"".join(cells)}</tr>')
    return '<details class="panel comparison"><summary>Compare lexical and SIE retrieval</summary><div class="table-wrap"><table><thead><tr><th>Case and repair strategy</th><th>Lexical retrieval</th><th>SIE retrieval</th></tr></thead><tbody>' + ''.join(rows) + '</tbody></table></div></details>'



def render_report(runs: list[dict]) -> str:
    """Return a self-contained document. All run-controlled HTML is escaped."""
    case_ids = {r.get('id') for r in runs if r.get('id')}
    verified = sum(r.get('status') == 'verified' for r in runs)
    targeted = sum(any(c.get('stage') == 'after' and c.get('returncode') == 0
                       for c in r.get('checks', [])) for r in runs)
    held = sum(r.get('status') == 'needs_review' for r in runs)
    times = [r['elapsed_seconds'] for r in runs if isinstance(r.get('elapsed_seconds'), (float, int))]
    middle = _number(median(times)) if times else '—'
    blocked = sum((r.get('blocked_action') or {}).get('blocked') is True for r in runs)
    groups = {}
    for index, run in enumerate(runs, 1):
        groups.setdefault(run.get('id') or index, []).append((index, run))
    nav = []
    for entries in groups.values():
        title = _e(entries[0][1].get('title') or entries[0][1].get('id'))
        links = []
        for index, run in entries:
            label, color = _STATUS.get(run.get('status'), ('Unknown', 'muted'))
            method = _mode(run) if len(entries) == 1 else _e(run.get('retrieval_mode', '').upper())
            links.append(f'<a class="case-link" href="#run-{index}" aria-label="{title} · {_mode(run)}"><i class="dot {color}"></i>{method} <small>{_e(label)}</small></a>')
        nav.append(f'<div class="case-group"><span class="nav-title">{title}</span><div class="case-choices">{"".join(links)}</div></div>')
    content = ''.join(_run(r, i) for i, r in enumerate(runs, 1))
    if not content:
        content = '<p class="empty">No runs were included in this report.</p>'
    tokens = (Path(__file__).resolve().parents[1] / "web/tokens.css").read_text(encoding="utf-8")
    return f'''<!doctype html><html lang="en" data-theme="light"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
    <meta name="color-scheme" content="light dark"><title>Patch Slip · Repair evidence</title><meta name="description" content="Patch Slip test results, source ranking and verified changes."><link rel="icon" href="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 32 32'%3E%3Cpath fill='%23943428' d='M5 2h15l7 7v21H5z'/%3E%3Cpath fill='none' stroke='white' stroke-width='2' d='M10 14h12m-12 6h10'/%3E%3C/svg%3E"><script>{_THEME_INIT}</script><style>{tokens}{_STYLE}</style></head><body>
    <a class="skip" href="#main">Skip to evidence</a>
    <header class="top"><div class="frame brand-row"><div class="brand"><span class="logo" aria-hidden="true"></span>Patch Slip</div><div class="header-actions"><a id="workspace-link" href="../#inbox" hidden>Back to inbox</a><button id="report-theme" type="button" hidden>Dark theme</button></div></div></header>
    <main class="frame" id="main"><div class="intro"><h1>Repair evidence</h1><p>{len(case_ids)} historical {'case' if len(case_ids) == 1 else 'cases'} · {len(runs)} recorded {'run' if len(runs) == 1 else 'runs'} · {middle} s median</p></div>
    <div class="metrics"><div><span>Targeted checks passed</span><strong>{targeted}<em> / {len(runs)} runs</em></strong></div><div><span>Verified repairs</span><strong>{verified}<em> / {len(runs)} runs</em></strong></div><div><span>Held for review</span><strong>{held}<em> / {len(runs)} runs</em></strong></div><div><span>Policy checks blocked</span><strong>{blocked}<em> / {sum(bool(r.get('blocked_action')) for r in runs)} checks</em></strong></div></div>
    {_comparison(runs)}<div class="workspace"><nav aria-label="Recorded runs"><h2>Recorded runs</h2>{''.join(nav)}</nav><div class="articles">{content}</div></div></main>
    <script>{_SCRIPT}</script></body></html>'''


_THEME_INIT = """try {
  document.documentElement.dataset.theme = localStorage.getItem('patchslip.theme') === 'dark' ? 'dark' : 'light';
} catch {}"""

_SCRIPT = """(() => {
  const root = document.documentElement;
  const toggle = document.getElementById('report-theme');
  function showTheme(theme) {
    root.dataset.theme = theme;
    const next = theme === 'dark' ? 'Light' : 'Dark';
    toggle.textContent = next + ' theme';
    toggle.setAttribute('aria-label', 'Switch to ' + next.toLowerCase() + ' theme');
  }
  showTheme(root.dataset.theme);
  toggle.hidden = false;
  toggle.addEventListener('click', () => {
    showTheme(root.dataset.theme === 'dark' ? 'light' : 'dark');
    try { localStorage.setItem('patchslip.theme', root.dataset.theme); } catch {}
  });
  addEventListener('storage', event => {
    if (event.key === 'patchslip.theme') showTheme(event.newValue === 'dark' ? 'dark' : 'light');
  });
  if (['http:', 'https:'].includes(location.protocol) && location.pathname === '/evidence/index.html') {
    document.getElementById('workspace-link').hidden = false;
  }
  let printTheme;
  addEventListener('beforeprint', () => { printTheme = root.dataset.theme; root.dataset.theme = 'light'; });
  addEventListener('afterprint', () => { if (printTheme) showTheme(printTheme); });

  const links = [...document.querySelectorAll('.case-link')];
  const runs = [...document.querySelectorAll('article.run')];
  function select() {
    const selected = runs.find(run => '#' + run.id === location.hash) || runs.find(run => run.dataset.retrieval === 'sie') || runs[0];
    for (const run of runs) run.hidden = run !== selected;
    for (const link of links) {
      if (selected && link.hash === '#' + selected.id) link.setAttribute('aria-current', 'true');
      else link.removeAttribute('aria-current');
    }
  }
  select();
  addEventListener('hashchange', select);
  for (const link of links) link.addEventListener('click', event => {
    if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    if (location.hash !== link.hash) history.pushState(null, '', link.hash);
    select();
    const selected = runs.find(run => '#' + run.id === link.hash);
    if (selected) {
      selected.querySelector('h2').focus({preventScroll: true});
      if (matchMedia('(max-width: 780px)').matches || selected.getBoundingClientRect().top < 0) selected.scrollIntoView();
    }
  });
  addEventListener('popstate', select);
})();"""

_STYLE = '''
*{box-sizing:border-box}
body{margin:0;background:var(--paper);color:var(--ink);font:15px/1.55 var(--ui);-webkit-font-smoothing:antialiased}
.frame{width:min(1360px,100%);margin:auto;padding:0 clamp(18px,4.4vw,72px)}
a{color:var(--accent)}
a:focus-visible,button:focus-visible,summary:focus-visible,pre:focus-visible{outline:3px solid var(--focus);outline-offset:3px}
.skip{position:absolute;left:10px;top:-200px;background:var(--surface);padding:6px 12px;z-index:5}
.skip:focus{top:8px}
.top{background:var(--nav-bg);color:var(--nav-ink)}
.brand-row{display:flex;align-items:center;justify-content:space-between;min-height:59px}
.brand{display:flex;align-items:center;gap:10px;font-weight:730;font-size:21px;letter-spacing:-1px}
.logo{clip-path:polygon(0 0,65% 0,100% 26%,100% 100%,0 100%);height:25px;width:26px;border:2px solid var(--mark);background:var(--mark);color:var(--accent);display:grid;place-content:center;font:800 20px/1 var(--ui);border-radius:1px;position:relative}.logo:after{content:"";width:13px;height:5px;border-block:2px solid var(--nav-bg);position:absolute;top:9px;left:4px}
.header-actions{display:flex;align-items:center;gap:12px}.header-actions a{color:var(--nav-ink);text-underline-offset:3px;font-size:13px}.header-actions button{border:1px solid var(--nav-muted);border-radius:var(--radius);font:500 13px var(--ui);background:var(--nav-bg);color:var(--nav-ink);padding:6px 10px;cursor:pointer}.header-actions :focus-visible{outline-color:var(--mark)}
.intro{padding:28px 0 16px;display:flex;align-items:baseline;justify-content:space-between;gap:18px}
.intro h1{font-size:clamp(28px,3.4vw,44px);letter-spacing:-.045em;line-height:1;margin:0;font-weight:650}
.intro p{font:12px/1.6 var(--mono);margin:0;color:var(--muted)}
.metrics{display:grid;grid-template-columns:repeat(4,1fr);border:1px solid var(--line);border-radius:var(--radius);background:var(--surface);overflow:hidden;margin:9px 0 30px}
.metrics>div{display:flex;flex-direction:column;gap:5px;padding:15px 22px;border-right:1px solid var(--line)}
.metrics>div:last-child{border:0}
.metrics span{font-size:12px;color:var(--muted);font-weight:620}
.metrics strong{font:600 32px/1.2 var(--ui);letter-spacing:-1.3px;font-variant-numeric:tabular-nums}
.metrics em{font:normal 11px var(--mono);color:var(--muted);letter-spacing:0}
.workspace{display:grid;grid-template-columns:minmax(190px,24%) minmax(0,1fr);gap:clamp(15px,2.8vw,40px);align-items:start;padding-bottom:80px}
nav{position:sticky;top:16px}
nav h2{margin:0 0 10px;font-size:15px;font-weight:650}
.case-group{padding:12px 0;border-top:1px solid var(--line)}
.case-group:last-child{border-bottom:1px solid var(--line)}
.case-choices{display:flex;gap:5px;flex-wrap:wrap}
.case-link{display:block;text-decoration:none;color:var(--ink);padding:5px 7px;border:1px solid var(--line);border-radius:4px;overflow-wrap:anywhere;font-size:12px}
.case-link:hover{background:var(--inset)}
.case-link[aria-current]{background:var(--accent-bg);border-color:var(--accent)}
.case-link small{color:var(--muted);font-size:11px}
.nav-title{display:block;font-size:14px;font-weight:650;line-height:1.35;margin-bottom:6px}
.section-label{padding:10px 18px;background:var(--inset);margin:0}
.dot,.badge i{display:inline-block;width:6px;height:6px;background:currentColor;border-radius:50%}
.dot{vertical-align:middle;margin:0 4px 2px 0}
.green{color:var(--good)}
.red{color:var(--bad)}
.amber{color:var(--warn)}
.muted{color:var(--muted)}
.run{scroll-margin-top:15px;border-top:2px solid var(--accent);min-width:0}
.run+.run:not([hidden]){margin-top:32px}
article[hidden]+.run:not([hidden]){margin-top:0}
.run-head{padding:18px 0 19px}
.case-id{font:11px var(--mono);color:var(--muted);margin-bottom:5px;overflow-wrap:anywhere}
.title-row{display:flex;gap:14px;align-items:baseline;justify-content:space-between}
.title-row h2{font-size:clamp(23px,2.7vw,36px);font-weight:630;line-height:1.13;letter-spacing:-.042em;margin:0;overflow-wrap:anywhere}
.title-row h2:focus{outline:0}
.badge{display:inline-flex;align-items:center;gap:6px;padding:3px 9px;border-radius:20px;background:var(--inset);font:600 12px/1.5 var(--ui);white-space:nowrap}
.badge.green,.exit.green{background:var(--good-bg)}
.badge.red,.exit.red{background:var(--bad-bg)}
.badge.amber{background:var(--warn-bg)}
.summary,.reason{margin:8px 0;font-size:14px;color:var(--muted);overflow-wrap:anywhere}
.result-line{display:block;font:600 12px/1.45 var(--mono);overflow-wrap:anywhere}
.earlier>summary,.more>summary{cursor:pointer;color:var(--muted);font-size:12px;text-decoration:underline;text-underline-offset:3px}
.more>summary{padding:10px 16px}
.earlier{margin-top:9px}
.revisions{overflow-wrap:anywhere}
.summary:empty{display:none}
.meta,.revisions{display:flex;align-items:center;flex-wrap:wrap;gap:8px 18px;color:var(--muted);font:11px/1.5 var(--mono)}
.meta{margin-top:11px}
.source{text-underline-offset:3px}
.panel{background:var(--surface);border:1px solid var(--line);border-radius:var(--radius);margin:0 0 14px;overflow:hidden;min-width:0}
.panel-head{display:flex;align-items:center;justify-content:space-between;gap:10px;padding:14px 18px;border-bottom:1px solid var(--line)}
h3{margin:0;font-weight:650;font-size:16px;letter-spacing:-.027em}
.reason{padding:0 18px;margin:12px 0}
.stages{display:grid;grid-template-columns:repeat(2,minmax(0,1fr))}
.stages>div{padding:14px 18px;min-width:0}
.stages>div+div{border-left:1px solid var(--line)}
h4{margin:0 0 9px;font-size:12px;font-weight:640;color:var(--muted)}
.check{padding:9px 0}
.check+.check{border-top:1px dashed var(--line)}
.check summary{cursor:pointer;list-style:none}
.check summary::-webkit-details-marker{display:none}
.check-row{display:flex;align-items:center;gap:9px}
.exit{font:600 12px var(--mono);padding:4px 7px;border-radius:4px}
.time{font:11px var(--mono);color:var(--muted)}
.command{display:block;overflow-wrap:anywhere;font:12px/1.5 var(--mono);margin:8px 0}
.expand{font-size:11px;color:var(--muted);text-decoration:underline;text-underline-offset:2px}
.expand::before{content:'▸ ';text-decoration:none}
.check[open] .expand::before{content:'▾ '}
.terminal,.diff{font:12px/1.6 var(--mono);margin:0;overflow:auto;tab-size:4}
.terminal{background:var(--terminal);color:var(--term-ink);max-height:420px;margin-top:9px;border-radius:4px;padding:10px;white-space:pre-wrap;overflow-wrap:anywhere}
.empty{padding:12px 18px;color:var(--muted);font-size:13px;margin:0}
.stages .empty{padding:0}
.diff{padding:8px 0;max-height:480px;line-height:1.7}
.diff-line{display:block;padding:0 16px;min-width:max-content}
.diff-line.file{color:var(--muted)}
.diff-line.hunk{color:var(--ink);background:var(--inset)}
.diff-line.add{background:var(--good-bg);color:var(--good)}
.diff-line.remove{background:var(--bad-bg);color:var(--bad)}
.diff-count{font:12px var(--mono);white-space:nowrap}
.diff-count b:first-child{color:var(--good)}
.diff-count b:last-child{color:var(--bad)}
.revisions{padding:8px 16px;border-top:1px solid var(--line);background:var(--inset);font-size:10px}
.revisions:empty{display:none}
.revisions code{color:var(--ink)}
.table-wrap{overflow-x:auto}
table{border-collapse:collapse;width:100%;font:12px/1.5 var(--mono);font-variant-numeric:tabular-nums}
td,th{padding:9px 16px;text-align:left}
th{color:var(--muted);font:600 11px var(--ui);background:var(--inset)}
tr+tr td{border-top:1px solid var(--line)}
table code{font:inherit;overflow-wrap:anywhere}
.metric-chip{font-size:11px;color:var(--muted)}
.metric-chip b{font:600 12px var(--mono);color:var(--accent)}
.guard{margin:14px 18px;padding:10px 13px;border-left:3px solid var(--good);background:var(--good-bg);overflow-wrap:anywhere}
.guard-no{background:var(--warn-bg);border-color:var(--warn)}
.guard strong{display:block;font-size:13px}
.guard code{font:12px var(--mono)}
.guard p{color:var(--muted);font-size:12px;margin:4px 0 0}
.timeline{margin:13px 20px 16px;padding:0;list-style:none}
.timeline li{position:relative;display:grid;grid-template-columns:minmax(80px,25%) 1fr;gap:10px;padding:6px 0 7px 20px;border-left:1px solid var(--line);margin-left:3px;overflow-wrap:anywhere}
.timeline li::before{position:absolute;content:'';left:-3px;top:14px;width:5px;height:5px;background:var(--muted);border-radius:50%}
.timeline strong{font-size:12px}
.timeline span{font:12px/1.5 var(--mono);color:var(--muted)}
.comparison{margin-bottom:24px}
.comparison>summary{padding:12px 16px;cursor:pointer;font-weight:620}
.patch-actions{display:flex;gap:10px;align-items:center}
.download{font-size:12px;font-weight:650;text-decoration:none;padding:4px 8px;background:var(--accent);color:var(--on-accent);border-radius:4px}
.download:hover{text-decoration:underline}
.paired-stat{display:block;font-size:11px;color:var(--muted);margin-top:4px}
.observed{font:12px/1.45 var(--mono);color:var(--bad);overflow-wrap:anywhere;margin:6px 0 8px}

@media(max-width:780px){.frame{padding:0 16px}
.intro{display:block;padding:28px 0 13px}
.intro p{margin-top:8px;font-size:11px}
.metrics{margin-bottom:19px}
.metrics>div{padding:12px 10px}
.metrics strong{font-size:25px}
.metrics em{font-size:9px}
.metrics span{font-size:11px}
.workspace{display:block}
nav{position:static;margin-bottom:18px}
.case-group{padding:8px 0}.case-link{padding:4px 8px}
.run-head{padding:15px 0}

.title-row h2{font-size:25px}
.meta{gap:5px 11px}
.terminal,.diff{font-size:11px}
.stages>div{padding:10px 12px}
.timeline li{display:block}
.timeline span{display:block}
}

@media(max-width:500px){.metrics{grid-template-columns:1fr 1fr}
.metrics>div:nth-child(-n+2){border-bottom:1px solid var(--line)}
.metrics>div:nth-child(2){border-right:0}
.stages{grid-template-columns:1fr}
.stages>div+div{border-left:0;border-top:1px solid var(--line)}
.title-row{align-items:flex-start}
.badge{font-size:10px}
.metrics em{display:block}
.panel-head{padding:11px 12px}
.timeline{margin:10px 13px}
.metrics{border-radius:var(--radius)}
.guard{margin:12px}
.metric-chip{max-width:50%;text-align:right}
.brand-row{min-height:49px}
}

@media print{.frame{max-width:none;padding:0}
.top{background:var(--surface);color:var(--ink);border-bottom:1px solid var(--line)}
.header-actions{display:none}
.brand-row{min-height:40px}
.intro{padding:15px 0}
.intro h1{font-size:34px}
.workspace{display:block;padding:0}
nav,.skip,.expand{display:none}
.run[hidden]{display:block!important}
.run~.run{break-before:page}
.panel{break-inside:auto}
.panel-head,.run-head{break-after:avoid}
.terminal,.diff{max-height:none;white-space:pre-wrap;overflow:visible}
.diff-line{min-width:0;overflow-wrap:anywhere}
.metrics,.run,.panel{color-adjust:exact;print-color-adjust:exact}
body{background:var(--surface);font-size:11px}
}

'''
