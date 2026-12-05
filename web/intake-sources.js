/* Input adapters for the existing text intake API. Uploaded and sample inputs stay in this tab. */
(() => {
  'use strict';
  const labels = {log:'CI log', markdown:'Markdown issue note', json:'PR check JSON'};
  const maxLength = 18000;
  const instructions = {
    log:'Paste one failing Python test and its traceback.',
    markdown:'Paste the issue body, including any fenced or quoted failure output.',
    json:'Paste a JSON object with a check log in check_run.output.text or check.log.'
  };

  function formatForFile(name) {
    const ext = name.split('.').pop().toLowerCase();
    if (ext==='txt' || ext==='log') return 'log';
    if (ext==='md' || ext==='markdown') return 'markdown';
    return ext==='json' ? 'json' : null;
  }
  function checked(text, name) {
    if (typeof text !== 'string' || !text.trim()) throw Error(name+' is empty.');
    if ([...text].length > maxLength) throw Error(name+' exceeds 18,000 characters. Shorten the input.');
    if (text.includes('\u0000')) throw Error('Choose a UTF-8 text file.');
    return text.replace(/^\uFEFF/,'').replace(/\r\n?/g,'\n');
  }
  function unquoteMarkdown(text) {
    let fence = '';
    return text.split('\n').map(line => {
      // Keep the number of lines stable so extraction citations can be checked against the note.
      const content = line.replace(/^\s{0,3}(?:> ?)+/, '');
      const marker = /^\s{0,3}(`{3,}|~{3,})(.*)$/.exec(content);
      if (marker && (!fence || (marker[1][0]===fence[0] && marker[1].length>=fence.length && !marker[2].trim()))) {
        fence = fence ? '' : marker[1];
        return '';
      }
      return content;
    }).join('\n');
  }
  function normalize(format, raw) {
    const source = checked(raw,'Input');
    if (format==='log') return source;
    if (format==='markdown') return checked(unquoteMarkdown(source),'Issue note');
    if (format!=='json') throw Error('Choose a supported input format.');
    let data;
    try {data = JSON.parse(source);} catch {throw Error('Invalid JSON. Check the quotes, commas and brackets.');}
    const log = [data?.check_run?.output?.text,data?.check?.log].find(v=>typeof v==='string' && v.trim());
    if (!log) throw Error('PR JSON needs a nonempty string in check_run.output.text or check.log.');
    return checked(unquoteMarkdown(log),'Check log');
  }
  function failureExcerpt(record) {
    const output = record?.sample_log || '';
    const one = output.match(/(?:^|\n)((?:FAIL|ERROR):[^\n]+\n[\s\S]*?)(?=\n={10,}|\n-{10,}\nRan |$)/);
    if (!one) throw Error('No recorded failure excerpt is available for this case.');
    return one[1].trim();
  }
  function sample(format, cases, current) {
    const preferred = {log:'boolean-option',markdown:'wrapped-help',json:'path-diagnostic'}[format];
    const record = (format==='log' && current?.sample_log ? current : cases.find(c=>c.id===preferred));
    if (!record) throw Error('The source case for this sample is unavailable.');
    const log = failureExcerpt(record);
    if (format==='log') return {raw:log,origin:'Recorded regression check · '+record.id};
    if (format==='markdown') {
      const first = log.split('\n')[0];
      const raw = '# '+record.title+'\n\n'+record.issue_url+'\n\n' +
        'Synthetic triage note (Hindi)\nयह टेस्ट फेल हुआ है। पूरा ट्रेसबैक अभी नहीं मिला।\n\n' + first;
      return {raw,origin:'Synthetic Hindi note with a recorded failure header · '+record.id};
    }
    if (format==='json') {
      const envelope = {pull_request:{title:record.title,html_url:record.issue_url,base:{sha:record.base_sha}},
        check_run:{name:'Local regression replay',output:{text:log}}};
      return {raw:JSON.stringify(envelope,null,2),origin:'Sample PR envelope with recorded regression output · '+record.id};
    }
    throw Error('Choose a supported input format.');
  }
  function renderSource(format, raw, normalized, info) {
    const d=el('details','ledger-details source-proof');
    d.append(el('summary','','Inspect source and submitted log'));
    if (info?.origin) d.append(el('p','ledger-meta',info.origin));
    for (const [label,value] of [[labels[format]+' · original',raw],['Text sent to intake',normalized]]) {
      const block=el('pre','terminal',value);
      block.tabIndex=0;
      add(d,el('p','ledger-kicker',label),block);
    }
    return d;
  }

  let demoVersion=0;
  async function runDemo(cases) {
    const version=++demoVersion;
    $('demo-intake-receipts')?.remove();
    const d=el('details','demo-intake');
    d.id='demo-intake-receipts';
    const progress=el('span','ledger-meta','Starting');
    progress.setAttribute('aria-live','polite');
    const summary=add(el('summary'),el('strong','','Demo intake'),progress);
    add(d,summary,el('p','ledger-meta','Live local parsing of three sample reports. The repair run below uses the historical cases.'));
    $('intake-slot').before(d);
    const outcomes={matched:0,asked:0,other:0,errors:0};
    const types=['log','markdown','json'];
    let received=0;
    for (const [index,format] of types.entries()) {
      const row=el('details','demo-receipt');
      const state=el('span','receipt-state','Reading');
      const label=format==='markdown' ? labels[format]+' · Hindi + English' : labels[format];
      const h=add(el('summary'),el('strong','',label),state);
      row.append(h);d.append(row);
      progress.textContent='Reading '+(index+1)+' / '+types.length;
      try {
        const info=sample(format,cases);
        const normalized=normalize(format,info.raw);
        const proof=renderSource(format,info.raw,normalized,info);
        row.append(el('p','ledger-meta',info.origin),proof);
        const rec=await api('/api/intake',{text:normalized,mode:'local'});
        if (version!==demoVersion) return;
        received++;
        const searchAsk=rec.status==='ready' && rec.search?.status==='ask';
        const disposition=rec.status==='ask'||searchAsk ? 'Ask' : rec.matched_case_id ? 'Matched' :
          rec.status==='ready' && rec.search?.status==='ready' ? 'Source ranked' : 'Abstained';
        outcomes[disposition==='Matched'?'matched':disposition==='Ask'?'asked':'other']++;
        state.textContent=disposition;
        state.className+=' '+(disposition==='Matched'?'receipt-good':'receipt-hold');
        const reason=rec.matched_case_id && disposition==='Matched' ? rec.matched_case_id :
          (rec.search?.status && rec.search.status!=='ready' && rec.status==='ready' ? rec.search.reason : rec.reason);
        const response=add(el('details','ledger-details'),el('summary','','Inspect API response'),jsonView(rec));
        row.insertBefore(el('p','receipt-reason',reason),proof);
        row.append(response);
      } catch (err) {
        if (version!==demoVersion) return;
        outcomes.errors++;
        state.textContent='Error';state.className+=' receipt-error';
        row.append(el('p','receipt-reason',err.message));
      }
    }
    const summaryParts=[received+' / '+types.length+' received'];
    for (const [key,label] of [['matched','matched'],['asked','asked'],['other','other'],['errors','errors']]) {
      if(outcomes[key])summaryParts.push(outcomes[key]+' '+label);
    }
    progress.textContent=summaryParts.join(' · ');
  }
  window.IntakeSources=Object.freeze({formatForFile,normalize,sample,renderSource,runDemo,instructions,labels});
})();
