'use strict';
const el=id=>document.getElementById(id);
const h=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const now=()=>new Date().toISOString();
const json=x=>JSON.stringify(x,null,2);
const copy=x=>structuredClone(x);
const hash=async s=>Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(s))),v=>v.toString(16).padStart(2,'0')).join('');
const option=(v,t,sel)=>`<option value="${h(v)}" ${sel?'selected':''}>${h(t)}</option>`;
const btn=(key,t,cl='')=>`<button class="${cl}" data-do="${key}">${h(t)}</button>`;
const label=f=>f.name+(f.sheet?' · '+f.sheet:'')+' · '+f.sha.slice(0,8);
const status=r=>({SEMANTIC_REVIEW:'语义待确认',SUPPORTED:'找到支持记录',MATCH:'核验通过',CITATION_INVALID:'引用缺失或无效',CITATION_KEY_MISMATCH:'引用条件错误',GROUP_CONFLICT:'同组冲突',VALUE_MISMATCH:'数值错误',UNIT_MISMATCH:'单位错误',KEY_NOT_FOUND:'没有匹配记录',CLAIM_KEY_MISSING:'条件缺失',CLAIM_UNIT_MISSING:'单位缺失',CLAIM_VALUE_MISSING:'数值缺失'})[r.code]||'需要复核';
const unresolved=r=>r.status!=='COMPLETE';
const tone=r=>!unresolved(r)?'ok':/MISSING|SUPPORTED|NOT_FOUND|INVALID/.test(r.code)?'warn':'fail';
const tsv=(rows,sep=',')=>rows.map(row=>row.map(v=>'"'+String(v).replaceAll('"','""')+'"').join(sep)).join('\r\n');
function download(name,content,type='text/plain;charset=utf-8'){
 const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([content],{type}));a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(a.href),5000)
}
const db=new Promise((resolve,reject)=>{
 const r=indexedDB.open('omniagent-local',1);r.onupgradeneeded=()=>r.result.createObjectStore('projects',{keyPath:'id'});
 r.onsuccess=()=>resolve(r.result);r.onerror=()=>reject(r.error)
});
async function store(op,x){
 const tx=(await db).transaction('projects',op==='getAll'?'readonly':'readwrite');
 const req=op==='getAll'?tx.objectStore('projects').getAll():tx.objectStore('projects')[op](x);
 return new Promise((resolve,reject)=>{tx.oncomplete=()=>resolve(req.result);tx.onabort=()=>reject(tx.error)})
}
function fresh(name='未命名项目'){
 return {id:crypto.randomUUID(),name,modified:now(),files:[],active:'',text:'',reportFile:'',items:[],history:[],skips:[],templates:[],changes:[],decisions:[]}
}
function issue(e){el('problem').hidden=false;el('problem').textContent=e.message||String(e)}
async function persist(){
 p.modified=now();localStorage.oaProject=p.id;el('save').textContent='正在保存';
 try{await store('put',copy(p));el('save').textContent='已保存在此浏览器 · '+new Date().toLocaleTimeString()}
 catch(e){el('save').textContent='未保存';issue(Error('本地存储不足或不可用，请导出项目。'+e.message))}
}
async function api(path,data,name=''){
 const r=await fetch('/api/'+path,{method:'POST',headers:{'X-Workspace':'local','X-Pdf-Name':encodeURIComponent(name)},body:name?data:JSON.stringify(data)});
 const out=await r.json();if(!r.ok)throw Error(out.error);return out
}
function table(cols,rows,highlight=[]){
 return `<div class="scroll"><table><thead><tr>${cols.map(c=>'<th>'+h(c)+'</th>').join('')}</tr></thead><tbody>${rows.map(row=>'<tr>'+row.map((v,i)=>'<td class="'+(highlight.includes(i)?'changed':'')+'">'+h(v)+'</td>').join('')+'</tr>').join('')}</tbody></table></div>`
}
function snapshot(){
 const tally={},sources={};
 const entries=p.items.map((c,i)=>{
  const f=file(c.source),r=p.decisions[i];tally[status(r)]=(tally[status(r)]||0)+1;
  sources[f.id]={name:f.name,sheet:f.sheet,sha:f.sha,columns:f.columns,rule:f.rule};
  return {claim:c,result:r,proof:r.evidence_rows.map(k=>({file:f.name,sheet:f.sheet,sha:f.sha,ref:'R'+(k+1),line:f.lines[k],cells:f.rows[k]}))}
 });
 return {project:p.name,time:now(),report:p.text,reportFile:p.reportFile,reportSha:p.reportSha,sources,entries,tally,
 unresolved:entries.filter(x=>unresolved(x.result)).length,unparsed:copy(p.skips),manual:copy(p.changes),version:'0.6.0'}
}
function summary(a){return `${a.entries.length} 条声明 · ${a.unresolved} 条待复核 · ${a.unparsed.length} 个未核验片段`}
function deliver(a){
 const detail=a.entries.map(({claim:c,result:r,proof},i)=>{
  const f=a.sources[c.source];
  return `<article><h3>${i+1}. ${status(r)} · 报告第 ${c.line} 行</h3><p>${h(c.text)}</p>
  <p>${h(f.columns.map((k,j)=>k+' = '+c.cells[j]).join(' / '))} · ${h(c.ref||'无原始引用')}</p>
  <p>${h(r.reason)}</p>${proof.map(x=>`<p>${h(x.file)} ${h(x.sheet)} 第 ${x.line} 行 · ${x.ref}<br>${h(x.cells.join(' / '))}</p>`).join('')||'没有可定位证据'}${c.links?.length?'<h4>人工关联材料（不参与判定）</h4><pre>'+h(json(c.links))+'</pre>':''}</article>`
 }).join('');
 return `<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>${h(a.project)} · 核验报告</title><style>body{font:16px/1.65 system-ui;color:#18243b;max-width:900px;margin:5% auto;padding:18px;overflow-wrap:anywhere}h1,h2{color:#3730a3}article{border-top:1px solid #bbc7d9;break-inside:avoid}pre{white-space:pre-wrap;font:14px/1.65 monospace}</style>
 <h1>${h(a.project)} · 核验报告</h1>OmniAgent ${a.version} · ${a.time}<h2>${summary(a)}</h2>${h(Object.entries(a.tally).map(([k,v])=>k+' '+v).join(' / '))}
 <p>仅核对列明的候选与选定条件。找到支持记录不代表核实了原始引用。未识别的陈述及原始材料的真实性需另行确认。</p>
 <h2>原报告与核验范围</h2>${h(a.reportFile)} <br>文本 SHA-256　${h(a.reportSha)}<pre>${h(a.report)}</pre>
 <h2>来源与规则</h2>${Object.values(a.sources).map(f=>`<p>${h(f.name)} ${h(f.sheet)}<br>SHA-256　${h(f.sha)}<br>条件　${h(f.rule.keys.map(i=>f.columns[i]).join('、'))}　值　${h(f.columns[f.rule.value])}　单位　${h(f.columns[f.rule.unit]||'未选')}</p>`).join('')}
 <h2>逐条证据与待处理风险</h2>${detail}<h2>人工修正与确认</h2><pre>${h(json(a.manual))}</pre><h2>无法自动核验的片段</h2><pre>${h(json(a.unparsed))}</pre></html>`
}
function diff(a,b){
 const changes=[];
 for(let i=0;i<Math.max(a.entries.length,b.entries.length);i++){
  const repr=x=>x?[x.claim.text,x.claim.cells.join(' / '),x.claim.ref,status(x.result),x.proof.map(k=>k.sha.slice(0,8)).join(',')].join(' · '):'无';
  const x=repr(a.entries[i]),y=repr(b.entries[i]);if(x!==y)changes.push('#'+(i+1)+'　'+x+' → '+y)
 }
 if(a.report!==b.report)changes.unshift('报告原文已改变');
 return changes.join('\n')||'逐项条件、引用和结果相同'
}
