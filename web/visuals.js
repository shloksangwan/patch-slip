/* View-only graphics. All observations come from the recorded case or its event stream. */
(() => {
  'use strict';
  function node(tag, cls, text) {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text !== null && text !== undefined) n.textContent = text;
    return n;
  }
  const number = n => Number.isFinite(n);
  const ms = seconds => number(seconds) ? Math.round(seconds * 1000) + ' ms' : '';
  const percent = n => (n * 100).toFixed(1).replace(/\.0$/, '') + '%';
  const fixed = n => n.toFixed(3).replace(/^-0\.000$/, '0.000');
  const stageOf = e => e?.stage || e?.step || '';
  function section(title, type) {
    const s = node('section', 'cv cv-' + type);
    s.setAttribute('aria-label', title);
    s.append(node('h3', 'cv-heading', title));
    return s;
  }
  function pipeline(record, events = [], review) {
    const s = section('Run stages', 'pipeline');
    const last = pattern => [...events].reverse().find(e => pattern.test(stageOf(e)));
    const checks = record?.checks || events.map(e => e.data?.check).filter(Boolean);
    const baseline = checks.find(c => c.stage === 'before');
    const after = checks.filter(c => c.stage === 'after' || c.stage === 'compat_after');
    const retrieval = last(/^(Ranked functions|Recorded ranking)$/i)?.data;
    const scoring = last(/^SIE score$/i)?.data;
    const scoreModel = record?.model || retrieval?.model || scoring?.model || '';
    const timed = after.filter(c => number(c.seconds));
    const verificationSecs = timed.length ? timed.reduce((total,c) => total+c.seconds,0) : null;
    const guardEvent = last(/^Message guard$/i);
    const guard = record?.guard || guardEvent?.data?.guard;
    const decided = record?.status || last(/^case_complete$/i)?.data?.status || last(/^Decision$/i)?.data?.verdict;
    const patchObserved = !!(record?.diff || last(/^(Proposed patch|Recorded proposal|Trial \d+)/i));
    const compatibility = after.findLast(c => c.stage==='compat_after');
    const verifyHeld = ['needs_review','Hold'].includes(decided) || !!last(/^Human decision required$/i) || compatibility?.passed===false;
    const verifyFailed = ['failed','blocked'].includes(decided);
    const asked = ['abstained','Ask'].includes(decided);
    const verified = ['verified','Accept'].includes(decided);
    const caseStarted = !!(record || last(/^(Ingest|Recorded baseline)$/i));
    const rankingSeen = !!(record?.ranking?.length || retrieval);
    const rankState = rankingSeen ? 'Ranked' : scoring ? 'Scored' : last(/^Source search$/i) ? 'Searching' : 'Waiting';
    const originalFailed = baseline && baseline.returncode===1 && baseline.tests>0 && /(?:FAIL|ERROR):|\bFAILED\b|\b\d+ failed\b/.test(baseline.output || '');
    const source = record?.base_sha || last(/^Ingest$/i)?.data?.revision;
    const list = node('ol','cv-steps');
    const stages = [
      ['Load',caseStarted?'Loaded':'Waiting',source?.slice(0,7)||'Git source'],
      ['Reproduce',baseline ? (originalFailed?'Failed as expected':baseline.passed?'Did not fail':'Inconclusive') : last(/^Existing suite$/i)?'Writing test':'Waiting',(record?.repro_test||last(/^Reproduced from issue$/i))?'Test from issue':ms(baseline?.seconds)||'unittest'],
      ['Rank',rankState,ms(record?.retrieval_seconds ?? retrieval?.seconds ?? scoring?.seconds)||'Source index'],
      ['Patch',patchObserved?'Proposed':'Waiting',({model:'Model edit',agent:'LLM agent'})[record?.mode]||'History search'],
      ['Verify',verifyFailed?'Failed':verifyHeld?'Held':verified?'Verified':asked?'Unverified':after.length?'Testing':'Waiting',ms(verificationSecs)||'unittest'],
      ['Guard',guard?.allow?'Passed':guard?(guard.status==='unavailable'?'Unavailable':'Withheld'):decided?'Unrecorded':'Waiting',guard?.status!=='unavailable'&&ms(guardEvent?.data?.seconds)||'Message check'],
      ['Review',review?.decision==='approve'?'Approved':review?.decision==='reject'?'Rejected':verifyHeld||verifyFailed?'Held':asked?'Asked':verified?'Awaiting review':'Waiting',review?.decision?'Receipt':'Maintainer']
    ];
    stages.forEach(([name,status,detail]) => {
      const state = ['Held','Withheld','Failed','Unverified','Rejected','Inconclusive','Did not fail'].includes(status)?'hold':(['Waiting','Unrecorded','Unavailable','Awaiting review','Testing','Searching','Writing test'].includes(status)?'pending':'done');
      const item = node('li','cv-step '+state);
      const mark = node('span','cv-point');
      mark.setAttribute('aria-hidden','true');
      const model = name==='Rank' ? scoreModel : name==='Guard' && guard?.status!=='unavailable' ? guard?.model : '';
      item.title = [name,status,detail,model].filter(Boolean).join(' · ');
      item.append(mark,node('strong','',name),node('span','cv-step-status',status),node('small','cv-step-value',detail));
      list.append(item);
    });
    s.append(list);
    const details = ['Times shown where measured.'];
    if (scoreModel) details.push('Ranker · '+scoreModel);
    if (guard?.model && guard.status!=='unavailable') details.push('Guard · '+guard.model);
    s.append(node('p','cv-note',details.join(' ')));
    return s;
  }

  function rankedRows(ranking) {
    const numeric = ranking.filter(r=>number(r.score));
    if (!numeric.length) return node('p','cv-note','No ranking scores returned.');
    const low = Math.min(...numeric.map(r=>r.score));
    const high = Math.max(...numeric.map(r=>r.score));
    const wrap = node('div','cv-ranked');
    const axis = node('div','cv-range');
    axis.append(node('span','',fixed(low)),node('span','','Score range'),node('span','',fixed(high)));
    wrap.append(axis);
    function row(hit, index) {
      const line=node('div','cv-candidate');
      const ref=String(hit.id || hit.symbol || '');
      const split=ref.lastIndexOf('::');
      const symbol=split>=0?ref.slice(split+2):ref;
      const path=split>=0?ref.slice(0,split):hit.file;
      const name=node('div','cv-name');
      name.append(node('span','cv-rank',String(hit.rank ?? index+1).padStart(2,'0')),node('code','',symbol));
      if (path && path!==symbol) name.append(node('small','cv-path',path));
      const bar=node('div','cv-scoretrack'),fill=node('i','cv-scorefill');
      bar.setAttribute('aria-hidden','true');
      const share=high===low?1:(hit.score-low)/(high-low);
      fill.style.width=(share*100)+'%';bar.append(fill);
      line.append(name,node('span','cv-score',fixed(hit.score)),bar);
      return line;
    }
    numeric.slice(0,3).forEach((hit,i)=>wrap.append(row(hit,i)));
    if(numeric.length>3){
      const more=node('details','cv-more');
      more.append(node('summary','', 'Other '+(numeric.length-3)+' candidates'));
      numeric.slice(3).forEach((hit,i)=>more.append(row(hit,i+3)));
      wrap.append(more);
    }
    wrap.append(node('p','cv-note','Higher scores rank first. Bars span this shortlist’s score range.'));
    return wrap;
  }
  function matches(record, events=[]) {
    const s=section('Source matches','matches');
    const live=[...events].reverse().find(e=>Array.isArray(e.data?.ranking))?.data;
    const ranking=record?.ranking || live?.ranking || [];
    const baseline=record?.checks?.find(c=>c.stage==='before') || events.find(e=>e.data?.check?.stage==='before')?.data?.check;
    const failure=baseline?.output?.split('\n').find(line=>/^\s*(?:E\s+)?[\w.]*(?:Error|Exception):/.test(line));
    if(failure){s.append(node('div','cv-label','Failure excerpt'),node('blockquote','cv-query',failure.trim()));}
    if(ranking.length){
      if(record?.candidate_count) s.append(node('p','cv-note',ranking.length+' shortlisted from '+record.candidate_count+' regions'));
      s.append(rankedRows(ranking));
      if(number(record?.source_rank)) s.append(node('p','cv-note','Upstream-edited '+(record.rank_unit==='file'?'file':'function')+' · rank '+record.source_rank+'.'));
    }else{s.append(node('p','cv-note','Source candidates appear after ranking.'));}
    return s;
  }

  function intake(incident) {
    const s=section('Evidence coverage','intake');
    const score=incident?.confidence, threshold=incident?.threshold;
    if(number(score)&&number(threshold)){
      const legend=node('div','cv-threshold-label');
      legend.append(node('strong','',percent(score)+' present'),node('span','','Required '+percent(threshold)));
      const track=node('div','cv-gauge'),fill=node('i','cv-gaugefill'),tick=node('i','cv-threshold');
      fill.style.width=percent(Math.min(1,Math.max(0,score)));
      tick.style.left=percent(Math.min(1,Math.max(0,threshold)));
      track.setAttribute('aria-hidden','true');track.append(fill,tick);s.append(legend,track);
      s.append(node('p','cv-note','Evidence uses the exception, test name, frame and message.'));
    }
    const search=incident?.search;
    if(search?.hits?.length){s.append(node('div','cv-label','Candidate functions'),rankedRows(search.hits));}
    return s;
  }

  function barFigure(title, unit, rows, max, caption){
    const figure=node('figure','cv-figure');
    const heading=node('figcaption','cv-chart-head');heading.append(node('strong','',title),node('span','',unit));figure.append(heading);
    const maxValue=max || 1;
    for(const {label,value,display,accent} of rows){
      if(!number(value))continue;
      const row=node('div','cv-chart-row');
      const track=node('div','cv-bartrack'),bar=node('div','cv-bar '+(accent?'cv-highlight':''));
      bar.style.width=(Math.min(1,value/maxValue)*100)+'%';track.setAttribute('aria-hidden','true');track.append(bar);
      row.append(node('span','cv-bar-label',label),track,node('span','cv-bar-value',display||String(value)));
      figure.append(row);
    }
    const range=node('div','cv-chart-row cv-axis');
    const ticks=node('div','cv-ticks');ticks.append(node('span','','0'),node('span','',String(max)));
    range.append(node('span'),ticks,node('span'));figure.append(range);
    if(caption)figure.append(node('p','cv-note',caption));
    return figure;
  }
  function metrics(data,recordings=[]){
    const s=node('section','cv cv-metrics');
    s.setAttribute('aria-label','Measured comparisons');
    const a=data?.splits?.test?.lexical,b=data?.splits?.test?.sie;
    if(a&&b&&a.n===b.n){
      const rows=[];
      for(const [name,key] of [['First','hit_at_1'],['Top three','hit_at_3']]){
        for(const [mode,m] of [['BM25',a],['SIE',b]]){
          if(number(m[key])) rows.push({label:name+' · '+mode,value:Math.round(m[key]*m.n),accent:mode==='SIE'});
        }
      }
      s.append(barFigure('Function retrieval','Held-out queries',rows,a.n,'Number of queries that retrieved the labelled function.'));
    }
    const ops=data?.operations;
    if(number(ops?.median_shortlist_ms)&&number(ops?.median_rerank_http_ms)){
      const rows=[{label:'Shortlist', value:ops.median_shortlist_ms},{label:'SIE round trip',value:ops.median_rerank_http_ms,accent:true}];
      rows.forEach(r=>{r.display=Math.round(r.value)+' ms';});
      const max=Math.ceil(Math.max(...rows.map(r=>r.value))/50)*50;
      s.append(barFigure('Retrieval latency','Median milliseconds',rows,max,'Timed across '+ops.rerank_requests+' rerank requests.'));
    }
    const unique=new Map();
    for(const r of recordings)if(r?.id)unique.set(r.id,r);
    if(unique.size){
      const rows=[['Ready for review','verified'],['Held','needs_review'],['Asked','abstained']].map(([label,status])=>({
        label,value:[...unique.values()].filter(r=>r.status===status).length,accent:status==='needs_review'
      }));
      s.append(barFigure('Repair decisions','Distinct cases',rows,unique.size,'Verified patches still require human approval.'));
    }
    return s;
  }
  window.CaseVisuals=Object.freeze({pipeline,matches,intake,metrics});
})();
