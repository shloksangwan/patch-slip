'use strict';
const $ = id => document.getElementById(id);
const el = (tag, cls, text) => {
  const node = document.createElement(tag);
  if (cls) node.className = cls;
  if (text !== undefined && text !== null) node.textContent = text;
  return node;
};
function add(parent, ...children) { for (const c of children.flat()) if (c) parent.append(c); return parent; }
function action(label, fn, cls = '', disabled = false) {
  const b = el('button', 'btn ' + cls, label); b.type = 'button'; b.disabled = disabled;
  b.addEventListener('click', fn); return b;
}
function pill(label, kind = '') { return add(el('span', 'pill ' + kind), el('i', 'dot'), el('span', '', label)); }
function link(label, href, cls = '') {
  const a = el('a', cls, label); a.href = href; return a;
}
function safeExternal(url) { try { return ['https:', 'http:'].includes(new URL(url).protocol); } catch { return false; } }
const S = {cases: [], recordings: [], job: null, runList: [], active: null, preview: true, tab: 'trace', stream: null, metrics: null, intake: null, sie: false, busy: false, pendingReview: null, reconnect: 0, openDetails: new Set(), lastTick: 0};
const modes = {agent:'Live agent', issue:'Agent · test first', sie:'Live SIE', lexical:'Live BM25', local:'Local extraction', replay:'Replay of recorded run'};
const statusLabels = {verified:'Verified', needs_review:'Held', failed:'Failed', abstained:'Abstained', blocked:'Blocked', approved:'Approved', rejected:'Rejected', new:'New', processing:'Processing', paused:'Paused', recorded:'Recorded',queued:'Queued',not_run:'Not run'};
function statusPill(status) {
  const kind = ['verified','approved'].includes(status) ? 'good' : ['needs_review','paused','abstained','processing'].includes(status) ? 'warn' : ['failed','blocked','rejected'].includes(status) ? 'bad' : '';
  return pill(statusLabels[status] || status || 'New', kind);
}
const activeCase = () => S.cases.find(c => c.id === S.active) || {};
const activeResult = () => S.preview ? S.recordings.find(r => r.id === S.active) : S.job?.results?.find(r => r.id === S.active);
const forCase = (id) => S.job?.events?.filter(e => e.case_id === id) || [];
const reviewFor = id => S.job?.reviews?.find(r => r.case_id === id);
const terminal = job => !job || ['finished','complete','completed','failed','error','cancelled'].includes(job.status) || job.events?.some(e=>e.stage==='finished');
function csrf() { return $('csrf-token')?.content || document.querySelector('meta[name="csrf-token"]')?.content || ''; }
async function api(path, body) {
  const opts = body === undefined ? {} : {method:'POST',headers:{'Content-Type':'application/json','X-CSRF-Token':csrf()},body:JSON.stringify(body)};
  const response = await fetch(path, {...opts, cache:'no-store'});
  let value; try { value = await response.json(); } catch { throw Error('The server returned an unreadable response.'); }
  if (!response.ok) throw Error(value.error || value.detail || value.message || 'Request failed.');
  return value;
}
function notice(message, bad = false) {
  const n=$('notice'); n.hidden=!message;n.className=bad?'error':'';n.textContent=message||'';
}
function taggedDetails(key, summary, content, cls = '') {
  const d=el('details', cls); d.open=S.openDetails.has(key);
  add(d,summary,content);d.addEventListener('toggle',()=>{if(!d.isConnected)return;if(d.open)S.openDetails.add(key);else S.openDetails.delete(key);});return d;
}
function jsonView(data) {
  const out=el('pre','json-code');out.tabIndex=0;
  const raw=JSON.stringify(data,null,2) ?? '';
  const re=/("(?:\\.|[^"\\])*"\s*:|"(?:\\.|[^"\\])*"|\b(?:true|false|null|-?\d+(?:\.\d+)?)\b)/g;
  let p=0;for(const m of raw.matchAll(re)){
    out.append(document.createTextNode(raw.slice(p,m.index)));
    const t=m[0];out.append(el('span', t.endsWith(':')?'JSONkey':t.startsWith('"')?'JSONstr':'JSONval',t));
    p=m.index+t.length;
  }out.append(document.createTextNode(raw.slice(p)));return out;
}
function download(filename, content,type='text/plain') {
  const url=URL.createObjectURL(new Blob([content],{type}));const a=link('',url);a.download=filename;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
}
function hashPage() {
  const name=location.hash.slice(1);const dest=['inbox','reviews','metrics'].includes(name)?name:'inbox';
  for(const id of ['inbox','reviews','metrics'])$(id).hidden=id!==dest;
  for(const n of document.querySelectorAll('.nav a')){if(n.dataset.page===dest)n.setAttribute('aria-current','page');else n.removeAttribute('aria-current');}
  document.title='Patch Slip · '+({inbox:'Regression inbox',reviews:'Approvals',metrics:'Retrieval metrics'})[dest];
  if(dest==='reviews')renderReviews();if(dest==='metrics')renderMetrics();
}
// Commit times for the pinned upstream revisions, as reported by git show --format=%cI.
const revisionTime = {
  ad52b19c84ab47cf6ec4df25b4e89ac939c3b253: '2021-05-18T21:18:28-07:00',
  '456fbb6b0053fb01bedf90b64999b0a3c645a3cd': '2022-03-31T13:35:40-07:00',
  '7b1429d0fe234b59617bd771ddff31e228f0ff58': '2020-02-23T12:12:03-08:00'
};
function dateTime(date) {
  if (!date) return '';
  const d = new Date(date);
  return new Intl.DateTimeFormat('en-GB',{day:'numeric',month:'short',year:'numeric',timeZone:'Asia/Kolkata'}).format(d) + ' · ' + formatTime(date);
}
const channelOf = c => c.issue_url?.includes('/pull/') ? 'pull' : 'issue';
const refOf = c => c.planted ? 'Planted bug' : (channelOf(c)==='pull'?'PR':'Issue') + ' #' + c.issue_url.split('/').at(-1);
// A planted bug shown as a case. Judges see where it is; the agent is not told.
const breakCase = m => ({id:m.case_id,title:'Planted: '+m.description+' in '+m.function,summary:m.file+' line '+m.line,issue_url:'',
  base_sha:'61f8101f4e0d02cb902ef17853fa35ad88185265',planted:m,sample_log:''});
function ensureCase(id){if(S.cases.some(c=>c.id===id))return;const m=(S.mutants||[]).find(x=>x.case_id===id);if(m)S.cases.push(breakCase(m));}
function caseStatus(c) {
  const review = S.preview ? null : reviewFor(c.id);
  if (review) return review.decision==='approve'?'approved':'rejected';
  const result = (S.preview?S.recordings:S.job?.results)?.find(r=>r.id===c.id);
  if(result)return result.status;
  if(!S.job||S.preview)return 'new';
  if(terminal(S.job)||(S.job.case_id!=='all'&&S.job.case_id!==c.id))return 'not_run';
  const started=forCase(c.id).length>0;
  const current=S.job.events.findLast(e=>e.case_id)?.case_id || (S.job.case_id==='all'?S.cases[0]?.id:S.job.case_id);
  if(S.job.paused&&c.id===current)return 'paused';
  return started?'processing':'queued';
}
function visibleCases() {
  const state=$('filter-state').value, channel=$('filter-channel').value;
  return S.cases.filter(c=>(!state||caseStatus(c)===state)&&(!channel||channelOf(c)===channel))
    .sort((a,b)=>Number(caseStatus(b)==='needs_review')-Number(caseStatus(a)==='needs_review'));
}
function chooseCase(id, focus=false) {
  S.active=id;S.manualSelection=true;S.tab='trace';render();
  if(focus) $('case-view').querySelector('h2')?.focus({preventScroll:true});
}
function renderCases(){
  const target=$('cases'), visible=visibleCases(), count=visible.length;
  if(S.cases.length && !visible.some(c=>c.id===S.active))S.active=visible[0]?.id;
  const focused=target.contains(document.activeElement);
  target.replaceChildren();$('case-count').textContent=count;
  $('inbox-summary').textContent=S.cases.filter(c=>!c.planted).length+' historical Click regressions'+(S.cases.some(c=>c.planted)?' · '+S.cases.filter(c=>c.planted).length+' planted live':'')+' · Python test failures';
  for(const c of visible){
    const status=caseStatus(c), node=el('button','case');node.type='button';node.dataset.case=c.id;
    node.setAttribute('aria-pressed',String(S.active===c.id));
    const date=revisionTime[c.base_sha], source=el('small','case-source','pallets/click · EN');
    source.title='Source repository · English issue';
    if(date)node.title='Base commit · '+dateTime(date);
    add(node,add(el('span','case-top'),el('span','slug',refOf(c)),statusPill(status)),el('strong','',c.title),source);
    if(date)node.append(el('time','case-time','Commit '+dateTime(date)));
    node.onclick=()=>{chooseCase(c.id);$('queue-body').classList.remove('expanded');syncQueueToggle();};
    target.append(node);
  }
  if(!count)target.append(el('p','empty',S.cases.length?'No cases match these filters.':'No cases loaded.'));
  if(focused)target.querySelector('[aria-pressed=true]')?.focus({preventScroll:true});
}
function syncQueueToggle(){
  const expanded=$('queue-body').classList.contains('expanded');
  $('queue-toggle').setAttribute('aria-expanded',String(expanded));
  $('queue-toggle').textContent=expanded?'Hide cases':'Show cases';
}
function selectTab(tab){
  S.tab=tab;renderCase();
  $('case-view').querySelector('.tab[aria-pressed=true]')?.focus({preventScroll:true});
}
function tracePanel(r,events){
  const tabs=el('div','tabs');tabs.setAttribute('role','group');tabs.setAttribute('aria-label','Case evidence');
  for(const [key,text] of Object.entries({trace:'Trace',checks:'Checks',matches:'Matches',patch:'Patch',reply:'Reply',json:'JSON'})){
    const b=action(text,()=>selectTab(key),'tab');b.setAttribute('aria-pressed',String(S.tab===key));tabs.append(b);
  }
  const lastData = key => events.findLast(e=>e.data?.[key]!==undefined)?.data[key];
  const observed = r || {
    id:S.active, base_sha:activeCase().base_sha, checks:events.map(e=>e.data?.check).filter(Boolean),
    diff:lastData('diff'), guard:lastData('guard'),
    blocked_action:lastData('policy') || events.find(e=>e.stage==='Recorded policy check')?.data
  };
  let body;
  if(S.tab==='matches')body=CaseVisuals.matches(r,events);
  else if(S.tab==='reply')body=guardView(observed);
  else if(S.tab==='checks')body=checksView(observed);
  else if(S.tab==='patch')body=patchView(observed);
  else if(S.tab==='json')body=recordView(r,events);
  else {
    body=el('div','trace');
    for(let i=0;i<events.length;i++){
      const e=events[i], stage=e.stage||e.step||'Event';
      const when=e.at?formatTime(e.at):'';
      const text=typeof e.detail==='string'?e.detail:'';
      const title=stage.replaceAll('_',' ');
      const head=add(el('summary'),el('span','marker',String(i+1).padStart(2,'0')),add(el('span','fit'),el('strong','',title.charAt(0).toUpperCase()+title.slice(1)),el('small','',text),when?el('small','mono',when):null));
      const inner=typeof e.data?.code==='string'?add(el('div'),el('pre','terminal',e.data.code),jsonView(e)):jsonView(e);
      body.append(taggedDetails('trace:'+S.active+':'+i,head,inner,'event'+(i===events.length-1?' new':'')));
    }
    if(!events.length)body.append(el('p','empty',S.preview?'No recorded trace is available.':terminal(S.job)?'No events for this case.':'Waiting for the agent to begin this case…'));
  }
  const wrap=el('section','evidence');wrap.setAttribute('aria-label','Case evidence');return add(wrap,tabs,body);
}
function formatTime(t){const d=new Date(typeof t==='number'&&t<1e11?t*1000:t);return isNaN(d)?'':d.toLocaleTimeString('en-IN',{timeZone:'Asia/Kolkata',hour12:false,hour:'2-digit',minute:'2-digit'})+' IST';}
function checksView(r){
  const body=el('div');if(!r?.checks?.length)return el('p','empty','Test results appear when verification finishes.');
  for(const [i,c] of r.checks.entries()){
    const title=({existing:'Existing suite · before any change',heldout:'Maintainers\u2019 hidden test · after fix',before:'Regression · before',after:'Regression · trial '+(c.attempt||1),compat_before:'Compatibility · before',compat_after:'Compatibility · after'})[c.stage]||c.stage;
    const head=add(el('summary'),el('strong','',title+'  '),pill('Exit '+c.returncode,c.returncode===0?'good':'bad'),el('small','hint','  '+(c.tests??'—')+' tests · '+(c.seconds??'—')+' s'));
    body.append(taggedDetails('checks:'+r.id+':'+i,head,el('pre','terminal',c.command+'\n\n'+c.output),'checkrow'));
  }
  if(r.upstream_suite){
    const m=r.upstream_suite;const p=el('div','padded');add(p,el('h4','','Independent upstream suite'),el('p','hint','Recorded separately for this patch hash.'),el('p','mono','Before · '+m.before),el('p','mono','After · '+m.after));body.append(p);
  }
  return body;
}
function diffBlock(diff){const pre=el('pre','diff');pre.tabIndex=0;for(const l of diff.split('\n'))pre.append(el('span',l.startsWith('@@')?'hunk':l.startsWith('+')&&!l.startsWith('+++')?'plus':l.startsWith('-')&&!l.startsWith('---')?'minus':'',l||' '));return pre;}
function patchView(r){
  const body=el('div');
  if(r?.repro_test)add(body,add(el('div','padded'),el('h4','','Test written from the issue'),el('p','hint',(r.diff?'Frozen before the fix. Approval covers this test and the patch.':'Frozen and failing on today\'s code. No fix passed it, so nothing ships.')+(r.repro_test.expected?' Expected: '+r.repro_test.expected:''))),el('pre','terminal',r.repro_test.code));
  if(!r?.diff)return add(body,el('p','empty','No candidate diff is available.'));
  add(body,diffBlock(r.diff),add(el('div','padded'),action('Download diff',()=>download(r.id+'.patch',r.diff),'tiny'),el('p','hint trust','Base '+(r.base_sha||'unspecified')+' · human review required.')));return body;
}
function recordView(r,events){
  const data=r||{case_id:S.active,mode:S.job?.mode,events};
  const tools=el('div','json-actions padded');add(tools,action('Copy JSON',async()=>{try{await navigator.clipboard.writeText(JSON.stringify(data,null,2));notice('Case record copied.');}catch{notice('Clipboard unavailable. Use Download JSON.',true);}},'tiny'),action('Download JSON',()=>download(S.active+'.json',JSON.stringify(data,null,2),'application/json'),'tiny'));
  return add(el('div'),tools,jsonView(data));
}
function guardView(r){
  const body=el('div','padded');const probe=r?.blocked_action,g=r?.guard;
  if(probe)add(body,el('h4','','Tool policy probe'),el('div','callout '+(probe.blocked?'good':'warn'),(probe.blocked?'Blocked · ':'Allowed · ')+probe.action),el('p','hint trust',probe.reason));
  if(g){
    add(body,el('h4','trust','Outgoing review message'),pill(g.status||((g.allow??g.allowed)?'Passed':'Blocked'),(g.allow??g.allowed)?'good':'warn'),el('p','hint trust',g.reason));
    if(g.model)body.append(el('p','mono detail','Guard model · '+g.model));
    const translations=g.translations||{}, toggle=el('div','bar-actions trust'), output=el('div','trust');
    const pick=(lang)=>{
      const version=translations[lang]||(lang==='en'?g:null);
      output.replaceChildren();if(!version){output.append(el('p','detail','No guard result recorded for this language.'));return;}
      if(version.original_draft && version.revised)output.append(el('del','detail',version.original_draft));
      if(version.allow&&version.text){const text=el('p','',version.text);text.lang=lang;output.append(text);}
      else output.append(el('p','detail','Message withheld. '+(version.reason||'')));
    };
    for(const [lang,label] of [['en','English'],['hi','हिन्दी']]){
      const b=action(label,()=>{pick(lang);for(const x of toggle.children)x.setAttribute('aria-pressed',String(x===b));},'tiny',lang==='hi'&&!translations.hi);
      b.setAttribute('aria-pressed',String(lang==='en'));toggle.append(b);
    }
    pick('en');add(body,toggle,output);
    body.append(taggedDetails('guard:'+r.id,el('summary','hint trust','Guard record'),jsonView(g)));
  }
  if(!g && !probe)body.append(el('p','hint','No guard result has been recorded yet.'));
  return add(el('section','reply'),el('h3','','Release message and guard'),body);
}
function failingInput(c,r,events){
  const recorded=r?.checks?.find(check=>check.stage==='before');
  const observed=events.find(e=>e.data?.check?.stage==='before')?.data?.check;
  const raw=recorded?.output||observed?.output||c.sample_log||'';
  if(!raw)return el('p','empty','Waiting for the original failure log.');
  const lines=raw.trimEnd().split('\n');
  const ai=lines.findIndex(line=>/^(?:[\w.]*Error|[\w.]*Exception):/.test(line));
  const excerpt=ai>=0?[...new Set([ai-1,ai,lines.length-1])].filter(n=>n>=0):[...lines.keys()].slice(-3);
  const frame=el('section','log-frame');
  const chart=el('div','log-body');chart.setAttribute('aria-label','Excerpt from the baseline test output');
  for(const n of excerpt)add(chart,add(el('div','log-line'+(ai===n?' failure':'')),el('span','line-no',n+1),el('code','',lines[n].trimStart())));
  const label=recorded||observed?'Baseline output':'Bundled baseline';
  add(frame,add(el('div','log-cap'),el('strong','','Failure before repair'),el('span','',label+(c.planted?' · pytest':' · unittest'))),chart,
    taggedDetails('original:'+c.id,el('summary','','View full output'),el('pre','terminal',raw),'full-log'));
  return frame;
}
function facts(c,r){
  const out=el('dl','facts');
  const fields=[['Repository','pallets/click'],['Base commit',c.base_sha?.slice(0,10)],['Candidate file',r?.repaired_file],['Reference',refOf(c)]];
  if(c.planted)fields.push(['Planted at',c.planted.file+':'+c.planted.line],['Original line',c.planted.old.trim()],['Planted line',c.planted.new.trim()]);
  for(const [label,value] of fields)if(value)add(out,add(el('div'),el('dt','',label),el('dd','',value)));
  return out;
}
function decisionRail(r,events){
  const rail=el('aside','decision-rail'), decision=r?.decision||events.find(e=>e.stage==='Decision')?.data;
  const review=S.preview?null:reviewFor(S.active), verdict=decision?.verdict;
  const kind=review?.decision==='reject'?'bad':verdict==='Hold'||verdict==='Ask'?'warn':verdict==='Accept'?'good':'neutral';
  const heading=review?(review.decision==='approve'?'Approved':'Rejected'):({Hold:'Hold for review',Accept:'Ready for approval',Ask:'Evidence needed'})[verdict]||'Awaiting checks';
  add(rail,el('div','section-label','Decision'),add(el('div','verdict '+kind),el('i','verdict-dot'),el('h3','',heading)));
  const targeted = r?.checks?.filter(check=>check.stage==='after').at(-1);
  const tension = r?.id==='wrapped-help' && verdict==='Hold' && r.upstream_suite?.conflict && targeted?.passed;
  const why = review?.action || (tension ? 'All '+targeted.tests+' focused tests pass. An existing layout test still requires the blank row this patch removes.' : decision?.reason || r?.reason || 'The verdict appears after verification.');
  rail.append(el('p','verdict-why',why));
  if(review)rail.append(el('p','hint','Reviewer session · '+dateTime(review.at)));
  const proof=el('div','decision-proof');proof.id='decision-proof';
  if(r?.upstream_suite){
    const suite=el('div','suite');suite.append(el('h4','','Upstream tests'));
    for(const [label,key] of [['Before','before'],['After','after']]) {
      const full=r.upstream_suite[key]||'';
      const short=full.split(',').map(x=>x.trim()).filter(x=>/\d+ (?:failed|passed)/.test(x)).join(' · ');
      const row=add(el('div'),el('span','',label),el('strong','',short||full));row.title=full;suite.append(row);
    }
    proof.append(suite);
  }
  if(decision?.rules?.length){
    const rules=el('div','rule-list');rules.append(el('h4','','Verification rules'));
    for(const rule of [...decision.rules].sort((a,b)=>Number(a.passed!==false)-Number(b.passed!==false))){
      const state=rule.passed===null?'Unmeasured':rule.passed?'Pass':'Hold';
      const summary=add(el('summary'),el('strong','',rule.name),el('span','rule-state '+(rule.passed===null?'':rule.passed?'good':'warn'),state));
      rules.append(taggedDetails('rule:'+S.active+':'+rule.name,summary,el('p','hint',rule.reason),'rule'));
    }
    proof.append(rules);
  }
  if(proof.childElementCount) {
    const key='mobile-proof:'+S.active;
    const toggle=action('Checks and rules',()=>{
      proof.classList.toggle('expanded');
      const open=proof.classList.contains('expanded');
      toggle.setAttribute('aria-expanded',String(open));
      if(open)S.openDetails.add(key);else S.openDetails.delete(key);
    },'mobile-proof-toggle');
    proof.classList.toggle('expanded',S.openDetails.has(key));
    toggle.setAttribute('aria-expanded',String(S.openDetails.has(key)));
    toggle.setAttribute('aria-controls',proof.id);
    add(rail,toggle,proof);
  }
  if(!S.preview && r?.diff && !review){
    const actions=el('div','decision-actions');
    add(actions,action('Approve',()=>openDecision(r,'approve'),'tiny',!decision?.approval_required),action('Reject',()=>openDecision(r,'reject'),'tiny danger'));
    rail.append(actions);
  }
  if(S.preview)rail.append(el('p','rail-foot','Run this case to record a review decision.'));
  return rail;
}
function renderCase(){
  const target=$('case-view');target.replaceChildren();
  if(!S.active || !visibleCases().length){target.append(el('div','empty','Choose a different status or channel to see a case.'));return;}
  const c=activeCase(),r=activeResult(),events=S.preview?r?.events||[]:forCase(S.active);
  const main=el('article','case-document'),h=el('header','case-head');
  const src=c.issue_url||r?.issue_url, ref=el('div','case-ref');
  const upstream=link(refOf(c),src);upstream.target='_blank';upstream.rel='noreferrer noopener';
  add(ref,safeExternal(src)?upstream:el('span','',c.id),el('span','source-mode',currentMode()));
  const title=el('h2','',c.title||S.active);title.tabIndex=-1;
  add(h,ref,title,el('p','desc',c.summary));main.append(h);
  main.append(failingInput(c,r,events),facts(c,r));
  const review=S.preview?null:reviewFor(S.active);
  main.append(CaseVisuals.pipeline(r,events,review),tracePanel(r,events));
  const runActions=el('div','case-actions');
  add(runActions,action('Run case',()=>start(S.active,liveMode()),'tiny',!terminal(S.job)||S.busy),
    S.agent&&!S.active?.startsWith('break-')?action('Write test first',()=>start(S.active,'issue'),'tiny',!terminal(S.job)||S.busy):null,action('Replay',()=>start(S.active,'replay'),'tiny',!terminal(S.job)||S.busy));
  main.append(runActions);
  add(target,main,decisionRail(r,events));
}
function currentMode(){
  if(S.preview)return 'Replay of recorded run';
  const m=activeResult()?.case_mode || forCase(S.active).at(-1)?.mode;
  if(!m)return terminal(S.job)?'Not run':S.job?.mode==='replay'?'Queued for replay':({sie:'SIE requested',agent:'Agent requested',issue:'Test-first requested'})[S.job?.mode]||'BM25 requested';
  if(activeResult() && (m==='sie'||m==='lexical'||m==='agent'||m==='issue'))return {sie:'Completed · SIE',lexical:'Completed · BM25',agent:'Completed · Agent',issue:'Completed · Test first'}[m];
  return modes[m]||'Ready';
}
function runPicker(){
  const div=el('div','submeta padded');
  if(!S.runList.length)return div;
  const select=el('select');select.setAttribute('aria-label','Review a session run');
  for(const r of S.runList){
    const job=r.id===S.job?.id?S.job:r;
    const requested={issue:'Test-first requested',agent:'Agent requested',sie:'SIE requested',lexical:'BM25 requested',replay:'Replay'}[job.mode]||job.mode;
    const label=job.paused?'Paused':({complete:'Complete',failed:'Failed',interrupted:'Interrupted',running:'Running'})[job.status]||job.status;
    const opt=el('option','',label+' · '+requested+' · '+job.case_id+' · '+dateTime(job.created));opt.value=r.id;opt.selected=r.id===S.job?.id;select.append(opt);
  }
  select.disabled=!terminal(S.job);select.onchange=()=>loadJob(select.value);
  add(div,el('span','','Session run'),select);return div;
}
function renderReviews(){
  const target = $('reviews-view');
  target.replaceChildren();
  if (S.runList.length) target.append(runPicker());

  const results = S.job?.results || [];
  const pending = results.filter(r => r.diff && !reviewFor(r.id));
  const reviewed = results.filter(r => reviewFor(r.id));
  const list = el('div', 'review-ledger');
  const openPatch = r => {
    $('filter-state').value = '';
    $('filter-channel').value = '';
    S.preview = !S.job?.results?.includes(r);
    S.manualSelection = true;
    S.active = r.id;
    S.tab = 'patch';
    location.hash = 'inbox';
    render();
  };
  if (!pending.length) {
    const empty = el('section','review-empty');
    const title = reviewed.length ? 'All patch decisions recorded' : 'No patches awaiting review';
    const hint = !terminal(S.job) ? 'A patch appears here after its checks finish.' :
      reviewed.length ? 'The decision history is below.' : 'Run the judge demo to bring verified and held patches here.';
    add(empty, el('h2','',title), el('p','',hint));
    target.append(empty);
  }
  if (!results.length && !S.job && S.recordings.length) {
    list.append(el('h2','ledger-heading','Recorded patches'));
    for (const r of S.recordings.filter(r => r.diff)) {
      const row = el('div','review-preview');
      add(row, add(el('div'), el('strong','',r.title), el('code','ledger-file',r.repaired_file)),
        statusPill(r.status), action('Inspect diff', () => openPatch(r), 'tiny'));
      list.append(row);
    }
    target.append(list);
    return;
  }
  if (pending.length) list.append(el('h2','ledger-heading','Awaiting decision · '+pending.length));
  for (const r of pending) {
    const item = el('article','review-entry');
    const allowed = r.decision?.approval_required === true;
    const header = add(el('div','ledger-rowhead'), el('h3','',r.title),
      allowed ? pill('Ready for approval','good') : statusPill(r.status));
    const diffLines = r.diff.split('\n');
    const adds = diffLines.filter(l => l.startsWith('+') && !l.startsWith('+++')).length;
    const deletes = diffLines.filter(l => l.startsWith('-') && !l.startsWith('---')).length;
    const file = add(el('div','ledger-fileline'),el('code','',r.repaired_file || 'Patch'),
      el('span','','+'+adds+' / −'+deletes),el('span','',r.case_mode==='replay'?'Replay of recorded run':(modes[r.case_mode] || r.case_mode)));
    const body = el('div','ledger-inspect');
    add(body, el('p','ledger-hash','Patch SHA-256 · '+r.patch_sha256), diffBlock(r.diff),
      link('Download patch','/api/runs/'+S.job.id+'/patch/'+r.id,'btn tiny'));
    add(item,header,file,el('p','review-reason',r.reason),
      taggedDetails('review:'+S.job.id+':'+r.id,el('summary','','Inspect patch'),body,'ledger-details'));
    const foot = el('div','review-actions');
    const consequence = allowed ? (r.case_mode==='replay'?'Approval records a rehearsal.':'Approval applies the patch to an isolated review copy'+(S.prRepo?' and opens a pull request in '+S.prRepo+'.':'.')) :
      (r.status==='needs_review'?'Compatibility checks block approval.':'Verification blocks approval.');
    add(foot,el('p','',consequence),add(el('div','actions'),action('Approve',()=>openDecision(r,'approve'),'primary tiny',!allowed),
      action('Reject',()=>openDecision(r,'reject'),'tiny danger')));
    add(item,foot); list.append(item);
  }
  if (reviewed.length) list.append(el('h2','ledger-heading','Decision history · '+reviewed.length));
  for (const r of reviewed) {
    const receipt = reviewFor(r.id);
    const item = el('article','review-entry');
    const date = new Date(receipt.at);
    const time = !Number.isNaN(date.getTime()) ? new Intl.DateTimeFormat('en-GB',{
      day:'numeric',month:'short',year:'numeric',hour:'2-digit',minute:'2-digit',second:'2-digit',timeZone:'Asia/Kolkata',hourCycle:'h23'
    }).format(date)+' IST' : '';
    const body = el('div','ledger-inspect');
    add(body,el('p','ledger-hash','Patch SHA-256 · '+receipt.patch_sha256),
      receipt.source_sha256 ? el('p','ledger-hash','Reviewed source SHA-256 · '+receipt.source_sha256) : null,
      r.diff ? diffBlock(r.diff) : null);
    add(item,add(el('div','ledger-rowhead'),el('h3','',r.title),statusPill(receipt.decision==='approve'?'approved':'rejected')),
      el('p','review-reason',receipt.action), el('p','ledger-meta','Reviewer in this session · '+time),
      receipt.note ? el('blockquote','ledger-note',receipt.note) : null,
      receipt.pull_request?.url ? add(el('p','ledger-meta'),document.createTextNode('Pull request · '),Object.assign(link(receipt.pull_request.url.replace('https://github.com/',''),receipt.pull_request.url),{target:'_blank',rel:'noreferrer noopener'})) :
        receipt.pull_request?.error ? el('p','ledger-meta','Pull request not opened · '+receipt.pull_request.error) : null,
      taggedDetails('receipt:'+S.job.id+':'+r.id,el('summary','','Inspect receipt and diff'),body,'ledger-details'));
    list.append(item);
  }
  const other = results.filter(r => !r.diff && !reviewFor(r.id));
  if (other.length) list.append(el('h2','ledger-heading','Cases without a patch'));
  for (const r of other) {
    list.append(add(el('div','review-preview'),add(el('div'),el('strong','',r.title),el('p','ledger-meta',r.reason)),statusPill(r.status)));
  }
  target.append(list);
}
function openDecision(r,decision){
  S.pendingReview={case_id:r.id,patch_sha256:r.patch_sha256,decision,run_id:S.job.id};
  $('decision-title').textContent=decision==='approve'?'Approve this patch?':'Reject this patch?';
  $('decision-summary').textContent=r.title+' · '+(decision==='approve'?(r.case_mode==='replay'?'This records a replay rehearsal.':'This applies the patch to an isolated review copy'+(S.prRepo?' and opens a pull request in '+S.prRepo+'.':'.')):'The rejection is recorded in the audit log.');
  $('decision-note').value='';$('decision-error').textContent='';$('confirm-decision').disabled=false;$('decision-dialog').showModal();
}
function metricTable(headers,rows){
  const t=el('table');const head=el('thead'),hr=el('tr');headers.forEach(h=>hr.append(el('th','',h)));add(head,hr);const b=el('tbody');for(const data of rows){const tr=el('tr');data.forEach(v=>tr.append(el('td','',v)));b.append(tr);}add(t,head,b);return add(el('div','table-wrap'),t);
}
function renderDuel(d){
  const p=d.table.patchslip, b=d.table.baseline, sec=el('section','measurement-lead');
  add(sec,el('div','ledger-kicker','Real Click bugs · same model · scored on the maintainers\u2019 hidden tests'),
    add(el('h2'),el('strong','',String(p.wrong)),el('span','',' wrong fixes shipped by Patch Slip')),
    el('p','','The same model working as a self-graded agent shipped '+b.wrong+' wrong '+(b.wrong===1?'fix':'fixes')+' on the same '+p.cases+' issues. Both started from a green test suite and the issue text.'),
    metricTable(['Outcome','Patch Slip · test first','Self-graded agent'],[
      ['Correct fix',p.correct+' / '+p.cases,b.correct+' / '+b.cases],
      ['Wrong fix shipped',p.wrong+' / '+p.cases,b.wrong+' / '+b.cases],
      ['Held for a human',p.held+' / '+p.cases,b.held+' / '+b.cases],
      ['Agent test matches the maintainers\u2019 fix',p.intent_checked?p.intent_match+' / '+p.intent_checked:'—','Not checked']]));
  const rows=d.cases.map(c=>[c.id.replace('click-','#'),c.patchslip.verdict,c.baseline.verdict,c.patchslip.intent_match==null?'—':c.patchslip.intent_match?'Yes':'No']);
  sec.append(taggedDetails('duel-cases',el('summary','','Inspect '+rows.length+' issues'),metricTable(['Issue','Patch Slip','Self-graded agent','Test matches maintainers'],rows),'ledger-details metric-fold'));
  return sec;
}
function renderMetrics(){
  const target = $('metrics-view');
  target.replaceChildren();
  const m = S.metrics;
  if (m?.head_to_head) target.append(renderDuel(m.head_to_head));
  if (!m?.splits?.test?.sie || !m.splits.test.lexical) {
    target.append(add(el('section','review-empty'),el('h2','','Evaluation unavailable'),el('p','','No held-out results were returned.')));
    return;
  }
  const a = m.splits.test.lexical, b = m.splits.test.sie;
  const hits = stats => Math.round(stats.hit_at_1*stats.n);
  const lead = el('section','measurement-lead');
  add(lead, el('div','ledger-kicker','Ranked first · held-out queries'),
    add(el('h2'),el('strong','',String(hits(b))),el('span','',' / '+b.n)),
    el('p','','SIE placed the labelled function first for '+hits(b)+' queries. BM25 alone found it first for '+hits(a)+' of '+a.n+'.'));
  target.append(lead,CaseVisuals.metrics(m,S.recordings));
  const rows = (m.results || []).filter(row => row.split==='test');
  const metrics = [
    ['Hit at rank 1',hits(a)+' / '+a.n,hits(b)+' / '+b.n],
    ['Hit in top 3',Math.round(a.hit_at_3*a.n)+' / '+a.n,Math.round(b.hit_at_3*b.n)+' / '+b.n],
    ['Mean reciprocal rank at 12',a.mrr_at_12.toFixed(3),b.mrr_at_12.toFixed(3)],
    ['Median retrieval time',Math.round(a.median_ms)+' ms',Math.round(b.median_ms)+' ms']
  ];
  const dataset = m.dataset || {};
  const footer = el('div','method-details');
  add(footer,metricTable(['Held-out measure','BM25','BM25 + SIE'],metrics),
    el('p','ledger-meta',(dataset.split_counts?.dev ?? '—')+' development queries · '+b.n+' held out · '+(dataset.distinct_symbols ?? '—')+' source symbols'),
    el('p','ledger-meta','Reranker · '+(m.model || 'Model unavailable')),
    el('p','ledger-meta',m.operations?.inference_cost_usd == null ? 'Metered inference cost unavailable.' : 'Measured inference cost · US$'+m.operations.inference_cost_usd));
  for (const note of m.limitations || []) footer.append(el('p','ledger-meta',note));
  target.append(taggedDetails('eval-method',el('summary','','Benchmark details and limitations'),footer,'ledger-details metric-fold'));
  if (rows.length) {
    const qs = rows.map(r=>[r.id,r.query,r.lexical?.rank ?? 'Outside top 12',r.sie?.rank ?? 'Outside top 12']);
    target.append(taggedDetails('eval-examples',el('summary','','Inspect '+rows.length+' held-out queries'),
      metricTable(['Query','Diagnostic','BM25 rank','SIE rank'],qs),'ledger-details metric-fold'));
  }
}
function renderRunMonitor(){
  const job=S.job, monitor=$('run-monitor');
  monitor.hidden=!job||S.preview;
  if(monitor.hidden)return;
  const done=terminal(job), events=job.events||[], last=events.at(-1);
  const outcome=last?.stage==='finished'?last.data?.status:null;
  const interrupted=job.status==='interrupted'||(last?.stage==='finished'&&/interrupted/i.test(last.detail));
  const failed=job.status==='failed'||outcome==='failed';
  const cases=job.results||[];
  let state, caption;
  if(done && (interrupted||failed)){
    state=interrupted?'Run interrupted':'Run failed';
    caption=events.findLast(e=>e.stage==='error')?.detail || cases.find(r=>r.status==='failed')?.reason || last?.detail;
  }else if(done){
    state='Run complete';
    const counts=new Map();
    for(const result of cases){
      const label=(statusLabels[result.status]||result.status).toLowerCase();
      counts.set(label,(counts.get(label)||0)+1);
    }
    caption=[...counts].map(([label,n])=>n+' '+label).join(' · ')||'Results are loading.';
  }else{
    state=job.paused?'Run paused':'Run in progress';
    const step=events.findLast(e=>e.case_id);
    caption=job.paused?'Choose Step for one checkpoint or Resume to finish the run.':step?.detail||'Preparing the first case.';
  }
  if($('run-state').textContent!==state)$('run-state').textContent=state;
  $('run-caption').textContent=caption||'Inspect the run trace for details.';
  monitor.classList.toggle('error',done&&(interrupted||failed));
  for(const b of monitor.querySelectorAll('button')){
    b.hidden=done||(b.dataset.control==='pause'?job.paused:!job.paused);
    b.disabled=S.busy;
  }
}
function render(){
  const focused=document.activeElement;
  const region=focused?.closest('#case-view, #reviews-view, #metrics-view');
  const label=region ? focused.textContent.trim() : '';
  const tag=focused?.tagName;
  renderRunMonitor();renderCases();renderCase();
  if(!$('reviews').hidden)renderReviews();
  if(!$('metrics').hidden)renderMetrics();
  if(region && !focused.isConnected && label && ['BUTTON','SUMMARY','A'].includes(tag)){
    [...region.querySelectorAll(tag)].find(n=>n.textContent.trim()===label&&!n.disabled)?.focus({preventScroll:true});
  }
  $('queue-count').textContent=(S.job?.results||[]).filter(r=>r.diff&&!reviewFor(r.id)).length || '';
  $('run-demo').disabled=!terminal(S.job)||S.busy||!S.cases.length;
  $('try-log').disabled=!S.cases.length;
  $('break-open').disabled=!S.agent||!S.mutants?.length||!terminal(S.job)||S.busy;
  $('break-open').title=S.agent?'Plant a bug and watch the agent repair it':'Needs a model key on the server';
  $('start-paused').disabled=!terminal(S.job)||S.busy;
}
function scheduleRender(){if(S.lastTick)return;S.lastTick=requestAnimationFrame(()=>{S.lastTick=0;render();});}
let refreshVersion=0;
async function refreshJob(id){
  const version=++refreshVersion;
  const job=await api('/api/runs/'+id);
  if(S.job?.id!==id||version!==refreshVersion)return;
  const known=S.job.events||[];const seq=new Set(job.events.map(e=>e.seq));
  job.events.push(...known.filter(e=>!seq.has(e.seq)));job.events.sort((a,b)=>a.seq-b.seq);S.job=job;
  S.runList=S.runList.map(r=>r.id===id?{...r,status:job.status,paused:job.paused}:r);
  if(terminal(job)){S.stream?.close();S.stream=null;}
  scheduleRender();
}
function stream(id){
  S.stream?.close();if(terminal(S.job))return;
  const after=S.job.events?.at(-1)?.seq||0;const source=new EventSource('/api/runs/'+id+'/events?after='+after);S.stream=source;
  source.onmessage=({data})=>{
    if(S.job?.id!==id)return;
    let e;try{e=JSON.parse(data);}catch{return;}
    if(!S.job.events.some(existing=>existing.seq===e.seq))S.job.events.push(e);
    if(e.case_id&&!S.manualSelection&&S.job.case_id==='all')S.active=e.case_id;
    if(e.stage==='fallback')notice(e.detail);
    if(e.stage==='error')notice(e.detail,true);
    if(e.stage==='finished'||e.stage==='case_complete')refreshJob(id).catch(err=>notice(err.message,true));
    if(e.stage==='finished')source.close();
    if(e.stage==='finished')notice('');
    if(e.stage==='control')S.job.paused=e.data?.action!=='resume';
    scheduleRender();
  };
  source.onerror=()=>{if(terminal(S.job)){source.close();return;}refreshJob(id).catch(()=>notice('Reconnecting to the event stream…'));};
}
async function loadJob(id){
  try{S.stream?.close();const job=await api('/api/runs/'+id);ensureCase(job.case_id);S.job=job;S.preview=false;S.manualSelection=false;notice('');
    S.active=job.case_id==='all'?(job.events.filter(e=>e.case_id).at(-1)?.case_id||S.cases[0]?.id):job.case_id;
    S.tab='trace';render();stream(id);
  }catch(err){notice(err.message,true);}
}
// The agent repairs with an LLM; SIE ranks its code context when a key is set.
const liveMode=()=>S.agent?'agent':S.sie?'sie':'lexical';
async function start(caseId,mode,paused=false){
  ensureCase(caseId);
  if(S.busy||!terminal(S.job))return;S.busy=true;notice('');render();
  try{
    S.stream?.close();const job=await api('/api/runs',{case_id:caseId,mode,paused});
    $('filter-state').value='';$('filter-channel').value='';S.job=job;S.runList=[job,...S.runList.filter(x=>x.id!==job.id)];S.preview=false;S.manualSelection=false;S.tab='trace';
    S.active=caseId==='all'?S.cases[0]?.id:caseId;S.openDetails.clear();
    location.hash='inbox';
    stream(job.id);
  }catch(err){notice(err.message,true);}finally{S.busy=false;render();}
}
async function control(command){
  if(!S.job||S.busy)return;S.busy=true;const id=S.job.id;
  try{const result=await api('/api/runs/'+id+'/control',{action:command});if(S.job?.id===id){S.job.paused=result.paused;await refreshJob(id);}notice('');}catch(err){notice(err.message,true);}finally{S.busy=false;render();}
}
function renderIntake(rec){
  const slot = $('intake-slot');
  slot.replaceChildren();
  const result = el('section','intake-sheet');
  result.id = 'intake-result';
  const search = rec.search;
  const ready = rec.status==='ready';
  const searchBlocked = ready && search && search.status!=='ready';
  const needsDetails = rec.status==='ask' || (searchBlocked && search.status==='ask');
  const label = needsDetails ? 'More evidence needed' : ready && !searchBlocked ? 'Evidence extracted' : 'Investigation stopped';
  const msg = searchBlocked ? search.reason : rec.reason;
  add(result,add(el('div','ledger-rowhead'),el('h2','','CI log intake'),pill(label,ready&&!searchBlocked?'good':'warn')),
    el('p','review-reason',msg || label));
  const columns = el('div','intake-columns'), facts = el('div','intake-evidence');
  facts.append(el('h3','','Extracted fields'));
  const rows = el('dl','intake-facts');
  const frame = rec.frames?.at(-1);
  for (const [term,value] of [['Test',rec.test], ['Exception',rec.exception], ['Message',rec.message],
    ['Last frame',frame ? frame.file+':'+frame.line+' · '+frame.function : null], ['Executable case',rec.matched_case_id]]) {
    if (value) add(rows,el('dt','',term),el('dd','',value));
  }
  if (rows.children.length) facts.append(rows);
  else facts.append(el('p','ledger-meta','No failure fields were extracted.'));
  const citations = rec.citations || [];
  if (citations.length) {
    const lines = el('div','intake-citations');
    for (const c of citations) lines.append(add(el('div'),el('span','','L'+c.line),el('code','',c.quote)));
    facts.append(taggedDetails('intake-lines',el('summary','','View '+citations.length+' cited lines'),lines,'ledger-details'));
  }
  const meta = [rec.mode==='sie'?(rec.model || 'SIE extraction'):'Local parser'];
  if (Number.isFinite(rec.seconds)) meta.push(Math.round(rec.seconds*1000)+' ms total');
  if (Number.isFinite(search?.corpus_size)) meta.push(search.corpus_size+' indexed regions');
  facts.append(el('p','ledger-meta',meta.join(' · ')));
  add(columns,facts,CaseVisuals.intake(rec)); result.append(columns);
  const controls = el('div','actions');
  if (ready && rec.matched_case_id && S.cases.some(c=>c.id===rec.matched_case_id)) {
    controls.append(action('Run matching case',()=>start(rec.matched_case_id,liveMode()),'primary tiny',!terminal(S.job)));
  } else if (ready && !searchBlocked) {
    result.append(el('p','ledger-meta','This failure has no unique match among the executable cases.'));
  }
  add(controls,action('Edit log',()=>$('log-dialog').showModal(),'tiny'),
    action('Dismiss',()=>{slot.replaceChildren();S.intake=null;$('try-log').focus();},'tiny ghost'));
  const json = JSON.stringify(rec,null,2);
  const jsonTools = add(el('div','actions'),
    action('Copy JSON',async()=>{try{await navigator.clipboard.writeText(json);notice('Intake record copied.');}catch{notice('Use Download JSON to save the record.',true);}},'tiny'),
    action('Download JSON',()=>download('ci-intake.json',json,'application/json'),'tiny'));
  add(result,controls,taggedDetails('intake-json',el('summary','','Inspect intake JSON'),
    add(el('div','ledger-inspect'),jsonTools,jsonView(rec)),'ledger-details'));
  slot.append(result);
}
function setTheme(theme){document.documentElement.dataset.theme=theme;$('theme-label').textContent=theme==='light'?'Dark theme':'Light theme';$('theme').setAttribute('aria-label','Switch to '+(theme==='light'?'dark':'light')+' theme');try{localStorage.setItem('patchslip.theme',theme);}catch{}}
async function init(){
  let theme='light';try{theme=localStorage.getItem('patchslip.theme')||'light';}catch{}setTheme(theme);
  addEventListener('storage',event=>{if(event.key==='patchslip.theme')setTheme(event.newValue==='dark'?'dark':'light');});
  for(const b of $('run-monitor').querySelectorAll('button'))b.onclick=()=>control(b.dataset.control);
  $('theme').onclick=()=>setTheme(document.documentElement.dataset.theme==='light'?'dark':'light');
  addEventListener('hashchange',hashPage);hashPage();
  for(const [value,label] of Object.entries(statusLabels)){
    if(value==='recorded')continue;
    const option=el('option','',label);option.value=value;$('filter-state').append(option);
  }
  for(const id of ['filter-state','filter-channel'])$(id).onchange=()=>{S.manualSelection=true;render();};
  $('queue-toggle').onclick=()=>{$('queue-body').classList.toggle('expanded');syncQueueToggle();};
  document.addEventListener('keydown',event=>{
    if(event.repeat||event.altKey||event.ctrlKey||event.metaKey||event.shiftKey||$('inbox').hidden||document.querySelector('dialog[open]')||event.target.closest('input,textarea,select,[contenteditable=true]'))return;
    const key=event.key.toLowerCase(), visible=visibleCases(), i=visible.findIndex(c=>c.id===S.active);
    if(!visible.length)return;
    if(key==='j'||key==='k'){
      event.preventDefault();chooseCase(visible[Math.max(0,Math.min(visible.length-1,i+(key==='j'?1:-1)))].id);return;
    }
    if(key==='enter'&&!event.target.closest('button,a,summary')){event.preventDefault();chooseCase(S.active,true);return;}
    const r=activeResult();
    if((key==='a'||key==='r')&&!S.preview&&r?.diff&&!reviewFor(r.id)&&(key==='r'||r.decision?.approval_required)){
      event.preventDefault();openDecision(r,key==='a'?'approve':'reject');
    }
  });
  $('run-demo').onclick=()=>{
    if(S.busy || !terminal(S.job))return;
    start('all',liveMode(),$('start-paused').checked);
    IntakeSources.runDemo(S.cases).catch(err=>notice('Sample intake failed. '+err.message,true));
  };
  let sampleInfo=null, fileRead=0;
  const clearOrigin=()=>{
    sampleInfo=null;
    $('sample-origin').hidden=true;
    $('sample-origin').textContent='';
  };
  const updateFormat=()=>{
    const format=$('source-format').value;
    $('source-help').textContent=IntakeSources.instructions[format];
    $('use-log').textContent=format==='log'?'Use sample log':format==='markdown'?'Use sample note':'Use sample JSON';
    clearOrigin();
    $('log-error').textContent='';
  };
  $('try-log').onclick=()=>{$('log-error').textContent='';$('log-dialog').showModal();};
  $('close-log').onclick=()=>$('log-dialog').close();
  const breakPreview=()=>{const m=S.mutants.find(x=>x.case_id===$('break-select').value);const box=$('break-preview');box.replaceChildren();
    if(!m)return;add(box,el('p','ledger-meta',m.file+' line '+m.line+' · '+m.function+' · Click tests failing: '+m.failing_tests),
      diffBlock('- '+m.old.trim()+'\n+ '+m.new.trim()));};
  $('break-open').onclick=()=>{const sel=$('break-select');if(!sel.options.length){
      for(const m of [...S.mutants].sort((a,b)=>a.function.localeCompare(b.function))){const o=document.createElement('option');o.value=m.case_id;o.textContent=m.function+' · '+m.description;sel.append(o);}}
    $('break-error').textContent='';breakPreview();$('break-dialog').showModal();};
  $('break-select').onchange=breakPreview;
  $('break-random').onclick=()=>{const sel=$('break-select');sel.selectedIndex=Math.floor(Math.random()*sel.options.length);breakPreview();};
  $('close-break').onclick=()=>$('break-dialog').close();
  $('break-form').onsubmit=async event=>{event.preventDefault();const id=$('break-select').value;if(!id)return;
    $('break-submit').disabled=true;try{await start(id,'agent');$('break-dialog').close();location.hash='inbox';}
    catch(err){$('break-error').textContent=err.message;}finally{$('break-submit').disabled=false;}};
  $('source-format').onchange=()=>{fileRead++;updateFormat();};
  $('log-text').oninput=()=>{fileRead++;clearOrigin();$('log-error').textContent='';};
  $('use-log').onclick=()=>{
    fileRead++;
    try{
      sampleInfo=IntakeSources.sample($('source-format').value,S.cases,activeCase());
      $('log-text').value=sampleInfo.raw;
      $('sample-origin').textContent=sampleInfo.origin;
      $('sample-origin').hidden=false;
      $('log-error').textContent='';
    }catch(err){$('log-error').textContent=err.message;}
  };
  $('log-file').onchange=async event=>{
    const file=event.target.files[0];
    if(!file)return;
    const read=++fileRead;
    try{
      const format=IntakeSources.formatForFile(file.name);
      if(!format)throw Error('Choose a .txt, .log, .md or .json file.');
      if(file.size>72000)throw Error('Choose a UTF-8 text file under 18,000 characters.');
      const raw=new TextDecoder('utf-8',{fatal:true}).decode(await file.arrayBuffer());
      if(read!==fileRead)return;
      $('source-format').value=format;
      updateFormat();
      $('log-text').value=raw;
      IntakeSources.normalize(format,raw);
    }catch(err){if(read===fileRead)$('log-error').textContent=err instanceof TypeError?'Use a UTF-8 text file.':err.message;}
    finally{event.target.value='';}
  };
  $('log-form').onsubmit=async event=>{
    event.preventDefault();
    const format=$('source-format').value, raw=$('log-text').value, info=sampleInfo;
    $('submit-log').disabled=true;$('log-error').textContent='';
    try{
      const text=IntakeSources.normalize(format,raw);
      const rec=await api('/api/intake',{text,mode:$('intake-mode').value});
      S.intake=rec;renderIntake(rec);
      $('intake-result').append(IntakeSources.renderSource(format,raw,text,info));
      $('log-dialog').close();notice('CI log analysis finished.');
    }catch(err){$('log-error').textContent=err.message;}finally{$('submit-log').disabled=false;}
  };
  for(const id of ['close-decision','cancel-decision'])$(id).onclick=()=>$('decision-dialog').close();
  $('decision-form').onsubmit=async event=>{
    event.preventDefault();const p=S.pendingReview;if(!p)return;$('confirm-decision').disabled=true;
    try{const review=await api('/api/runs/'+p.run_id+'/reviews',{case_id:p.case_id,decision:p.decision,patch_sha256:p.patch_sha256,note:$('decision-note').value});await refreshJob(p.run_id);$('decision-dialog').close();notice((review.action||'Decision recorded.')+(review.pull_request?.url?' Pull request: '+review.pull_request.url:review.pull_request?.error?' Pull request not opened: '+review.pull_request.error:''));}
    catch(err){$('decision-error').textContent=err.message;}finally{$('confirm-decision').disabled=false;}
  };
  try{const boot=await api('/api/bootstrap');S.cases=boot.cases||[];S.recordings=boot.recordings||[];S.runList=boot.runs||[];S.metrics=boot.metrics;S.sie=!!boot.sie_configured;S.agent=!!boot.agent_configured;S.mutants=boot.mutants||[];S.prRepo=boot.pr_repo||'';for(const r of S.runList)if(r.case_id?.startsWith('break-'))ensureCase(r.case_id);S.active=S.cases.find(c=>c.id==='wrapped-help')?.id||S.cases[0]?.id;
    $('server').replaceChildren(el('i'),document.createTextNode(S.sie?'SIE configured':'SIE offline'));$('server').classList.toggle('offline',!S.sie);
    if(S.runList.length)await loadJob(S.runList[0].id);else render();
  }catch(err){$('server').textContent='Server unavailable';$('cases').replaceChildren(el('p','empty','The workspace could not load.'));$('try-log').disabled=true;$('run-demo').disabled=true;
    notice(err.message,true);add($('notice'),document.createTextNode(' '),action('Retry',()=>location.reload(),'tiny'),link('Open offline evidence','/evidence/index.html','btn tiny'));}
}
init().catch(err=>notice(err.message,true));
