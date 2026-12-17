
const el=id=>document.getElementById(id);
function busy(value){for(const id of ['run','isolated','review','case','diagnose','analyze','importreview'])el(id).disabled=value;}
function reset(){el('rows').replaceChildren();for(const id of ['total','verified','contradicted','other'])el(id).textContent='—';for(const id of ['html','json'])el(id).hidden=true;el('status').textContent='';}
el('case').onchange=()=>{el('importresult').replaceChildren();el('importtext').value='';el('analysisresults').replaceChildren();reset();el('approval').textContent='';el('projection').textContent='';for(const id of ['diagstatus','diagcoverage','topology','diagraw','logfindings'])el(id).textContent='';};
async function request(path,options){const r=await fetch(path,options);if(!r.ok)throw Error('Request failed: '+r.status);return r.json();}
request('/api/status').then(s=>{el('budget').textContent='Reserved: USD '+(s.reserved_microdollars===null?'unavailable':(s.reserved_microdollars/1000000).toFixed(2))+' / USD '+(s.operating_cap_microdollars/1000000).toFixed(2)+' · External models disabled';}).catch(()=>{el('budget').textContent='Budget unavailable';});
el('review').onclick=async()=>{busy(true);try{const s=await request('/api/cases/'+el('case').value+'/review');el('approval').textContent=(s.approved?'Approved':'Not approved')+' · '+s.approval_method+' · SHA256 '+s.sha256;el('projection').textContent=JSON.stringify(s.payload,null,2);}catch(e){el('approval').textContent=e.message;el('projection').textContent='';}finally{busy(false);}};
async function runVerification(isolated){reset();busy(true);const i=el('case').value;el('status').textContent=isolated?'Verifying in restricted Docker container…':'Verifying local telemetry…';try{
const out=await request('/api/cases/'+i+(isolated?'/isolated-run':'/run'),{method:'POST'});let v=0,c=0;
for(const x of out.results){const tr=document.createElement('tr');const claim=document.createElement('td');claim.textContent=x.claim.namespace+'/'+x.claim.name+' · '+x.claim.predicate+' = '+x.claim.expected;const verdict=document.createElement('td');verdict.textContent=x.result.verdict;verdict.className=x.result.verdict;if(x.result.verdict==='VERIFIED')v++;if(x.result.verdict==='CONTRADICTED')c++;const evidence=document.createElement('td');const details=document.createElement('details');const summary=document.createElement('summary');summary.textContent='Inspect evidence';const pre=document.createElement('pre');pre.textContent=JSON.stringify(x.result,null,2);details.append(summary,pre);evidence.append(details);tr.append(claim,verdict,evidence);el('rows').append(tr);}
el('total').textContent=out.results.length;el('verified').textContent=v;el('contradicted').textContent=c;el('other').textContent=out.results.length-v-c;for(const fmt of ['html','json']){el(fmt).href='/api/cases/'+i+'/report/'+fmt;el(fmt).hidden=false;}el('status').textContent=isolated?'Isolated generated controls complete.':'Local generated controls complete.';
}catch(e){el('status').textContent=e.message;}finally{busy(false);}};
el('run').onclick=()=>runVerification(false);
el('isolated').onclick=()=>runVerification(true);
el('diagnose').onclick=async()=>{busy(true);el('diagstatus').textContent='Analyzing local captures…';try{const d=await request('/api/cases/'+el('case').value+'/diagnostics');el('diagcoverage').textContent=JSON.stringify({coverage:d.coverage,signals:d.signals,log_keyword_line_counts:d.log_keyword_line_counts},null,2);const kinds=new Map(d.nodes.map(n=>[n.id,n.kind]));el('topology').replaceChildren();for(const link of d.links){const row=document.createElement('div');row.style.cssText='display:flex;align-items:center;gap:10px;margin:6px 0';for(const value of [kinds.get(link.from)+' '+link.from,'→',kinds.get(link.to)+' '+link.to]){const cell=document.createElement('span');cell.style.cssText='padding:6px 10px;background:#eef2f7;border-radius:6px';cell.textContent=value;row.append(cell);}el('topology').append(row);}const logs=await request('/api/cases/'+el('case').value+'/log-findings');el('logfindings').replaceChildren();for(const f of logs.findings){const item=document.createElement('details');const title=document.createElement('summary');title.textContent=f.stream+' · '+Object.entries(f.counts).map(([k,v])=>k+': '+v).join(' | ');const pre=document.createElement('pre');pre.textContent=JSON.stringify(f.evidence,null,2);item.append(title,pre);el('logfindings').append(item);}if(!logs.findings.length)el('logfindings').textContent='No matching keywords in available streams.';el('diagraw').textContent=JSON.stringify(d,null,2);el('diagstatus').textContent=d.nodes.length+' entities · '+d.links.length+' relationships · local only';}catch(e){el('diagstatus').textContent=e.message;for(const id of ['diagcoverage','topology','diagraw','logfindings'])el(id).textContent='';}finally{busy(false);}};
el('analyze').onclick=async()=>{busy(true);const box=el('analysisresults');box.textContent='Analyzing…';try{const a=await request('/api/cases/'+el('case').value+'/analysis');box.replaceChildren();function add(tag,value){const n=document.createElement(tag);n.textContent=value;box.append(n);}add('h3','Root cause: not established');for(const f of a.findings){add('h4',f.finding);add('p',Object.entries(f.counts).map(([k,v])=>k+': '+v).join(' | '));add('p',f.recommendation);add('pre',JSON.stringify(f.evidence,null,2));}add('h3','Metric screening: '+a.metrics.status);if(a.metrics.method)add('p',a.metrics.method);for(const f of a.metrics.flags)add('p',f.series+' · raw value '+f.value+' · median '+f.median+' · row '+f.evidence.row);for(const l of a.limitations)add('p',l);}catch(e){box.textContent=e.message;}finally{busy(false);}};

el('importreview').onclick=async()=>{busy(true);el('importreview').disabled=true;try{const out=await request('/api/cases/'+el('case').value+'/import-review',{method:'POST',headers:{'Content-Type':'application/json'},body:el('importtext').value});const box=el('importresult');box.replaceChildren();const counts={};for(const row of out.results){const v=row.result.verdict;counts[v]=(counts[v]||0)+1;}const heading=document.createElement('h3');heading.textContent=out.submitted_claims+' submitted claims · '+Object.entries(counts).map(([k,v])=>k+': '+v).join(' · ');box.append(heading);const note=document.createElement('p');note.textContent='Narrative: '+out.narrative_status+' · Report not certified · External calls: '+out.external_calls;box.append(note);for(const row of out.results){const details=document.createElement('details');const title=document.createElement('summary');title.textContent=(row.claim?row.claim.name+' · '+row.claim.predicate+' = '+row.claim.expected:'Invalid claim '+row.index)+' — '+row.result.verdict;title.className=row.result.verdict;const pre=document.createElement('pre');pre.textContent=JSON.stringify(row.result,null,2);details.append(title,pre);box.append(details);}const button=document.createElement('button');button.textContent='Download review JSON';button.onclick=()=>{const url=URL.createObjectURL(new Blob([JSON.stringify(out,null,2)],{type:'application/json'}));const a=document.createElement('a');a.href=url;a.download='readback-import-review.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);};box.append(button);}catch(e){el('importresult').textContent=e.message;}finally{busy(false);el('importreview').disabled=false;}};

el('llmfile').onchange=async()=>{const box=el('llmresult');box.replaceChildren();try{const f=el('llmfile').files[0];if(!f)return;if(f.size>4000000)throw Error('Result too large');const d=JSON.parse(await f.text());if(d.mode!=='local_llm_development'||!Array.isArray(d.review?.results))throw Error('Invalid local result');function add(tag,value,parent=box){const n=document.createElement(tag);n.textContent=value;parent.append(n);return n;}add('h3',d.model+' · '+d.usage.elapsed_seconds+' seconds');add('p','Tokens: '+d.usage.prompt_tokens+' input / '+d.usage.output_tokens+' output');add('p','Imported model summary (not certified): '+d.model_report.summary);for(const r of d.review.results){const detail=add('details','');add('summary',(r.claim?.name||'Invalid claim')+' · '+r.result.verdict,detail);add('pre',JSON.stringify(r.result,null,2),detail);}const n=d.review.narrative_review;if(n){add('h3','Narrative grammar coverage: '+n.recognized_clauses+'/'+n.total_clauses);for(const a of n.assertions){const detail=add('details','');add('summary',a.text+' — '+a.status,detail);add('pre',JSON.stringify(a.results,null,2),detail);}add('p',n.limitation);}add('p','Independent accuracy not established. Imported file is not authenticated.');}catch(e){box.textContent=e.message;}};

let groundedLoad=0;
el('groundedfile').onchange=async()=>{
 const generation=++groundedLoad, box=el('groundedresult');box.replaceChildren();
 try{
 const f=el('groundedfile').files[0];if(!f)return;
 if(f.size>4000000)throw Error('Result too large');
 const d=JSON.parse(await f.text());if(generation!==groundedLoad)return;
 const g=d.grounded_report;
 if(d.mode!=='local_diagnostic_development'||!g||!Array.isArray(g.findings)||!Array.isArray(g.model_selected_ids)||!Array.isArray(d.recommended_checks)||!Array.isArray(d.rejected_hypotheses)||!Array.isArray(d.hypotheses))throw Error('Expected V5 grounded diagnostic result');
 function add(tag,value,parent=box){const n=document.createElement(tag);n.textContent=String(value);parent.append(n);return n;}
 add('h3',f.name+' · Imported report (untrusted)');
 add('p','Reported model: '+d.model+' · '+d.usage?.elapsed_seconds+' s · '+d.usage?.prompt_tokens+' input / '+d.usage?.output_tokens+' output tokens');
 add('p','Reported coverage: '+g.verified_count+'/'+g.available_count+' projected signals · Metrics: '+g.metric_status);
 add('p','Root cause not certified by this viewer. Independent accuracy not established.');
 add('h3','Reported verified findings');
 for(const finding of g.findings){
 const o=finding.observation, detail=add('details','');
 add('summary',o.id+' · '+o.category+' · '+o.value+' · '+(g.model_selected_ids.includes(o.id)?'AI selected':'Automatically included'),detail);
 add('p',finding.text,detail);add('pre',JSON.stringify(finding.evidence,null,2),detail);
 }
 add('h3','Rejected AI hypotheses ('+d.rejected_hypotheses.length+')');
 for(const h of d.rejected_hypotheses)add('p','Proposal '+h.index+': '+h.reason);
 add('h3','Accepted proposals — unverified hypotheses');
 for(const h of d.hypotheses)add('p',h.text+' · '+JSON.stringify(h.evidence_ids));
 add('h3','Suggested investigation checks — not executed');
 for(const check of d.recommended_checks){add('p',check.recommended_check+' · '+(check.evidence_ids.join(', ')||'Coverage warning'));}
 add('p',g.scope);
 const button=add('button','Download imported JSON');button.onclick=()=>{const url=URL.createObjectURL(new Blob([JSON.stringify(d,null,2)],{type:'application/json'}));const a=document.createElement('a');a.href=url;a.download='readback-grounded-import.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);};
 }catch(e){if(generation===groundedLoad){box.replaceChildren();box.textContent=e.message;}}
};

async function freshGrounded(compare){
 const box=el('freshgrounded');box.textContent='Checking frozen capture…';busy(true);
 el('deterministic').disabled=true;el('reverify').disabled=true;
 try{
 let body='null';
 if(compare){const f=el('groundedfile').files[0];if(!f||f.size>262144)throw Error('Choose a report up to 256 KiB');body=await f.text();}
 const i=el('case').value;
 const out=await request('/api/cases/'+i+'/grounded',{method:'POST',headers:{'Content-Type':'application/json'},body});
 const d=compare?out.fresh_report:out;box.replaceChildren();
 function add(tag,value,parent=box){const n=document.createElement(tag);n.textContent=value;parent.append(n);return n;}
 add('h3','Case '+i+' · Fresh deterministic investigation');
 if(compare)add('p','Imported findings match: '+out.imported_findings_match+' · Checks match: '+out.imported_checks_match+' · Import origin not authenticated.');
 add('p',d.grounded_report.verified_count+'/'+d.grounded_report.available_count+' projected signals verified · Metrics: '+d.grounded_report.metric_status+' · No model calls');
 for(const f of d.grounded_report.findings){const detail=add('details','');add('summary',f.text,detail);add('pre',JSON.stringify(f.evidence,null,2),detail);}
 for(const c of d.recommended_checks)add('p',c.recommended_check);
 const dep=d.dependency_analysis;
 if(dep){
 const g=dep.graph, corr=dep.correlation;
 add('h3','Kubernetes dependency explorer');
 add('p',g.nodes.length+' resources · '+g.edges.length+' structural relationships · '+g.ownership_conflicts+' conflicting text ownership records');
 add('p',g.scope);
 const filter=add('select','');filter.setAttribute('aria-label','Filter relationships by resource');
 const all=document.createElement('option');all.value='';all.textContent='All resources';filter.append(all);
 const names=new Map(g.nodes.map(n=>[n.id,n.namespace+'/'+n.kind+'/'+n.name]));
 for(const n of g.nodes){const opt=document.createElement('option');opt.value=n.id;opt.textContent=names.get(n.id);filter.append(opt);}
 const controls=add('div','');controls.style.cssText='display:flex;gap:12px;align-items:center;flex-wrap:wrap;margin:12px 0';
 const search=add('input','',controls);search.placeholder='Search resource names';search.setAttribute('aria-label','Search topology');
 const zoom=add('input','',controls);zoom.type='range';zoom.min='50';zoom.max='180';zoom.value='100';zoom.setAttribute('aria-label','Topology zoom');
 search.style.cssText='padding:10px;border:1px solid #aab9ca;border-radius:7px;min-width:240px';
 const zoomLabel=add('span','100%',controls);const fit=add('button','Fit width',controls);const resetZoom=add('button','Reset view',controls);
 let selectedNode=null,fitWidth=true;
 const viewport=add('div','');viewport.style.cssText='overflow:auto;max-height:520px;border:1px solid #dbe3ed;border-radius:8px;margin:12px 0';
 const NS='http://www.w3.org/2000/svg';
 const svg=document.createElementNS(NS,'svg');viewport.append(svg);
 const selected=add('pre','Select a node or relationship to inspect evidence.');
 const edges=add('div','');
 function graphDraw(){
 svg.replaceChildren();
 const query=search.value.toLowerCase();
 const matched=new Set(g.nodes.filter(n=>names.get(n.id).toLowerCase().includes(query)&&(!filter.value||n.id===filter.value)).map(n=>n.id));
 const links=g.edges.filter(e=>matched.has(e.from)||matched.has(e.to));
 const visible=new Set(matched);for(const e of links){visible.add(e.from);visible.add(e.to);}
 const kinds=['Service','Deployment','ReplicaSet','Pod'].filter(k=>g.nodes.some(n=>visible.has(n.id)&&n.kind===k));
 const positions=new Map(), byId=new Map(g.nodes.map(n=>[n.id,n]));
 const parent=new Map();for(const e of links){if(e.type==='controlled_by'&&!parent.has(e.from))parent.set(e.from,e.to);}
 function root(id){const seen=new Set();while(parent.has(id)&&!seen.has(id)){seen.add(id);id=parent.get(id);}return id;}
 const groups=new Map();for(const n of g.nodes.filter(n=>visible.has(n.id))){const key=root(n.id);if(!groups.has(key))groups.set(key,[]);groups.get(key).push(n);}
 const ordered=[...groups.entries()].sort((a,b)=>names.get(a[0]).localeCompare(names.get(b[0])));
 let y=50;for(const [,items] of ordered){let rows=1;for(let col=0;col<kinds.length;col++){const members=items.filter(n=>n.kind===kinds[col]).sort((a,b)=>a.name.localeCompare(b.name));rows=Math.max(rows,members.length);members.forEach((n,j)=>positions.set(n.id,[col*280+15,y+j*76]));}y+=rows*76;}
 const height=Math.max(120,y+20),width=Math.max(280,kinds.length*280);
 if(fitWidth)zoom.value=String(Math.max(50,Math.min(180,Math.floor((viewport.clientWidth||width)*100/width))));
 zoomLabel.textContent=zoom.value+'%';
 svg.setAttribute('viewBox','0 0 '+width+' '+height);svg.setAttribute('width',width*Number(zoom.value)/100);svg.setAttribute('height',height*Number(zoom.value)/100);
 function shape(tag,attrs,parent=svg){const n=document.createElementNS(NS,tag);for(const [k,v] of Object.entries(attrs))n.setAttribute(k,v);parent.append(n);return n;}
 function label(parent,x,y,value,size=12){const t=shape('text',{x,y,'font-size':size,fill:'#17283b'},parent);t.textContent=value;return t;}
 kinds.forEach((k,i)=>label(svg,i*280+15,25,k,16));
 function activate(n,fn){n.setAttribute('tabindex','0');n.setAttribute('role','button');n.style.cursor='pointer';n.onclick=fn;n.onkeydown=e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();fn();}};}
 for(const e of links){const a=positions.get(e.from),b=positions.get(e.to);if(!a||!b)continue;const group=shape('g',{});const x1=a[0]+(a[0]<b[0]?250:0),x2=b[0]+(a[0]<b[0]?0:250),y1=a[1]+26,y2=b[1]+26;const d='M '+x1+' '+y1+' L '+x2+' '+y2;const active=selectedNode===e.from||selectedNode===e.to;const color=e.strength==='uid_backed'?'#087449':e.strength==='label_selector'?'#174d82':'#946200';shape('path',{d,stroke:color,'stroke-width':active?4:2,opacity:selectedNode&&!active?0.25:1,fill:'none','stroke-dasharray':e.strength==='name_backed'?'6 4':'none'},group);shape('path',{d,stroke:'transparent','stroke-width':14,fill:'none'},group);const title=shape('title',{},group);title.textContent=names.get(e.from)+' → '+names.get(e.to)+' · '+e.strength;group.setAttribute('aria-label',title.textContent);activate(group,()=>{selected.textContent=JSON.stringify(e,null,2);});}
 for(const n of g.nodes){const pos=positions.get(n.id);if(!pos)continue;const [x,y]=pos;const group=shape('g',{});shape('rect',{x,y,width:250,height:52,rx:7,fill:selectedNode===n.id?'#cfe4fa':'#eef2f7',stroke:selectedNode===n.id?'#174d82':'#aab9ca'},group);label(group,x+8,y+18,n.namespace+' / '+n.kind,11);label(group,x+8,y+36,n.name.length>34?n.name.slice(0,31)+'…':n.name,12);const title=shape('title',{},group);title.textContent=names.get(n.id);group.setAttribute('aria-label',title.textContent);activate(group,()=>{selectedNode=n.id;selected.textContent=JSON.stringify({resource:n,relationships:g.edges.filter(e=>e.from===n.id||e.to===n.id)},null,2);graphDraw();});}
 }
 add('p','Green solid: UID-backed · Blue solid: selector · Amber dashed: name-backed. Scroll to pan; select nodes or edges for evidence.');
 search.oninput=()=>{selectedNode=null;graphDraw();};zoom.oninput=()=>{fitWidth=false;graphDraw();};fit.onclick=()=>{fitWidth=true;graphDraw();};resetZoom.onclick=()=>{selectedNode=null;search.value='';filter.value='';fitWidth=true;selected.textContent='Select a node or relationship to inspect evidence.';draw();graphDraw();viewport.scrollTo(0,0);};
 function draw(){edges.replaceChildren();const visible=g.edges.filter(e=>!filter.value||e.from===filter.value||e.to===filter.value);
 for(const e of visible){const detail=add('details','',edges);const title=add('summary',names.get(e.from)+' → '+names.get(e.to),detail);title.style.cssText='padding:8px;background:#eef2f7;border-radius:6px;margin:4px 0;cursor:pointer';add('p',e.type+' · '+e.strength,detail);add('pre',JSON.stringify(e.evidence,null,2),detail);}
 if(!visible.length)add('p','No established relationships for this selection.',edges);}
 filter.onchange=()=>{selectedNode=null;draw();graphDraw();};draw();graphDraw();
 add('h3','Diagnostic signal groups');
 for(const s of corr.stream_groups)add('p',s.stream+' · '+s.signal_ids.join(', ')+' · resource identity not established');
 add('p','Runtime dependencies, temporal correlation and blast radius: not established.');
 const download=add('button','Download fresh investigation JSON');download.onclick=()=>{const url=URL.createObjectURL(new Blob([JSON.stringify(d,null,2)],{type:'application/json'}));const a=document.createElement('a');a.href=url;a.download='readback-case-'+i+'-investigation.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);};
 }
 add('p','Root cause not established. Independent accuracy not established.');
 }catch(e){box.textContent=e.message;}finally{busy(false);el('deterministic').disabled=false;el('reverify').disabled=false;}
}
el('deterministic').onclick=()=>freshGrounded(false);
el('reverify').onclick=()=>freshGrounded(true);
el('case').addEventListener('change',()=>el('freshgrounded').replaceChildren());

let benchmarkGeneration=0;
el('benchmarkfile').onchange=async()=>{
 const generation=++benchmarkGeneration,box=el('benchmarkresult');box.textContent='No measured report loaded.';
 try{
 const f=el('benchmarkfile').files[0];if(!f)return;
 if(f.size>2000000)throw Error('Report too large');
 const d=JSON.parse(await f.text());if(generation!==benchmarkGeneration)return;
 const labels=['VERIFIED','CONTRADICTED','UNSUPPORTED'];
 const metrics=['macro_f1','false_flag_rate','false_verified_rate','abstention_rate'];
 const valid=v=>v===null||(typeof v==='number'&&Number.isFinite(v)&&v>=0&&v<=1);
 const count=v=>Number.isSafeInteger(v)&&v>=0;
 if(d.decision!=='not_established'||!count(d.claims)||!count(d.incidents)||!d.coverage||!d.gates||!d.human_agreement)throw Error('Expected development benchmark report');
 for(const m of [d.verifier,d.judge]){
 if(!m||!metrics.every(k=>valid(m[k]))||!labels.every(k=>m.per_class?.[k]&&['precision','recall','f1'].every(x=>valid(m.per_class[k][x]))&&count(m.per_class[k].support))||!Array.isArray(m.confusion)||m.confusion.length>49||!m.confusion.every(r=>typeof r.oracle==='string'&&typeof r.prediction==='string'&&count(r.count)))throw Error('Invalid benchmark metrics');
 }
 box.replaceChildren();
 function add(tag,value,parent=box){const n=document.createElement(tag);n.textContent=String(value);parent.append(n);return n;}
 function pct(v){return valid(v)&&v!==null?(100*v).toFixed(1)+'%':'Not available';}
 function table(headers,rows){const t=add('table','');const head=add('tr','',add('thead','',t));headers.forEach(v=>add('th',v,head));const body=add('tbody','',t);for(const row of rows){const tr=add('tr','',body);row.forEach(v=>add('td',v,tr));}}
 add('h3','Imported development results — unverified provenance');
 add('p',d.claims+' claims · '+d.incidents+' incidents · '+d.model);
 add('p','Restricted Pod comparison, not full Readback verifier. Acceptance not established.');
 for(const [name,m] of [['Deterministic rules',d.verifier],['Local LLM judge',d.judge]]){
 add('h3',name+' — macro F1 '+pct(m.macro_f1));
 if(m.macro_f1!==null){const bar=add('progress','');bar.max=1;bar.value=m.macro_f1;bar.setAttribute('aria-label',name+' macro F1');}
 }
 table(['Metric','Rules','LLM'],metrics.map(k=>[k.replaceAll('_',' '),pct(d.verifier[k]),pct(d.judge[k])]));
 for(const [name,m] of [['Rules',d.verifier],['LLM',d.judge]]){
 add('h3',name+' per-class results');table(['Class','Precision','Recall','F1','Support'],labels.map(k=>[k,pct(m.per_class[k].precision),pct(m.per_class[k].recall),pct(m.per_class[k].f1),m.per_class[k].support]));
 add('h3',name+' confusion counts');table(['Oracle','Prediction','Count'],m.confusion.map(r=>[r.oracle,r.prediction,r.count]));
 }
 add('h3','Agreement and coverage');
 add('p','Cohen kappa: '+(typeof d.human_agreement.cohen_kappa==='number'?d.human_agreement.cohen_kappa.toFixed(3):'Not available'));
 table(['Coverage','Count'],['completed','outside_projection','inference_failed'].map(k=>[k,count(d.coverage[k])?d.coverage[k]:'Not available']));
 add('h3','Acceptance prerequisites');
 table(['Gate','Reported status'],Object.entries(d.gates).map(([k,v])=>[k,v===true?'Reported met':'Not established']));
 add('p','Latency and token totals are not included in this scoring report. No external calls are made by this viewer.');
 }catch(e){if(generation===benchmarkGeneration){box.replaceChildren();box.textContent=e.message;}}
};
