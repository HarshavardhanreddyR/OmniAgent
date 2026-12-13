'use strict';
const $=id=>document.getElementById(id);
const esc=x=>String(x??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const num=id=>$(id).value===''?null:Number($(id).value);
const opt=(v,label)=>`<option value="${v}">${esc(label)}</option>`;
let catalog=[],table,example,historyLog=[],mode='same',offset=0,timer,revision=0,request=0;
const statuses={COMPLETE:'证据一致',INCOMPLETE:'证据不足',CONFLICT:'同组冲突',OUTPUT_MISMATCH:'提交值不匹配'};
function alertUser(e){
 $('toast').textContent=e.message;$('toast').hidden=false;
 clearTimeout(timer);timer=setTimeout(()=>$('toast').hidden=true,4800)
}
async function api(path,data={},file){
 const r=await fetch('/api/table/'+path,{method:'POST',headers:{'X-Workspace':'local','X-Pdf-Name':file?encodeURIComponent(file.name):''},body:file||JSON.stringify(data)});
 const result=await r.json();
 if(!r.ok)throw Error(result.error);
 return result
}
function download(name,blob){
 const a=document.createElement('a');a.download=name;a.href=URL.createObjectURL(blob);
 a.click();setTimeout(()=>URL.revokeObjectURL(a.href),3000)
}
function historyTab(active){
 $('show').classList.toggle('active',!active);$('history').classList.toggle('active',active);
 $('log').hidden=!active;$('form').hidden=active;
 if(!active)return;
 $('log').innerHTML=historyLog.map((r,i)=>`<details ${i===0?'open':''}><summary>${historyLog.length-i} · ${esc(r.summary||statuses[r.status])}　${r.status}</summary><p>${esc(r.explanation)}</p>
 <p>目标 R${r.selection.target+1} · 取值 R${r.source+1} · 补查 ${r.calls} 次 · 费用 ${r.cost}</p>
 <ol>${r.events.map(x=>`<li>${esc(x)}</li>`).join('')}</ol>
 <small>引证 · 表格 R 从 1 开始，原始事件与 JSON 行列从 0 开始。</small>
 ${r.citations.map(c=>`<p>R${c.row+1}　${esc(c.column)}　<b>${esc(c.raw)}</b> ${c.pdf?' · '+esc(c.pdf.name)+' 第 '+c.pdf.page+' 页':''}</p>`).join('')}
 </details>`).join('')||'尚无核验记录。'
}
function clearResult(){
 revision++;$('report').replaceChildren();
 const recovered=$('#compare .recovered');
 if(recovered){recovered.textContent='待补查';recovered.classList.remove('recovered')}
}
function grid(){
 const query=$('lookup').value.toLowerCase().trim();
 const filtered=table.rows.map((r,i)=>[r,i]).filter(([r])=>!query||r.some(v=>v.toLowerCase().includes(query)));
 if(offset>=filtered.length)offset=0;
 const t=num('target'),s=num('evidence'),v=num('value');
 $('grid').innerHTML=`<table><thead><tr><th>记录</th>${table.columns.map(c=>`<th>${esc(c)}</th>`).join('')}</tr></thead><tbody>${filtered.slice(offset,offset+30).map(([r,i])=>{

   return `<tr class="${t===i?'target':s===i?'evidence':''}"><td><button data-row="${i}" title="设为目标">R${i+1} ${t===i?'目标':s===i?'取值':''}</button></td>${r.map((c,k)=>`<td class="${v===k?'measure':''}" title="${esc(table.refs?table.refs[i][k].name+' · 第 '+table.refs[i][k].page+' 页':c)}">${esc(c||'—')}</td>`).join('')}</tr>`
 }).join('')}</tbody></table>`;
 $('prev').disabled=!offset;$('next').disabled=offset+30>=filtered.length;
 $('stats').textContent=`${filtered.length?offset+1:0}–${Math.min(offset+30,filtered.length)} / ${filtered.length} 行　·　SHA-256 ${table.sha.slice(0,10)}`
}
function compare(keep=false){
 clearResult();
 const t=num('target'),s=num('evidence'),v=num('value'),u=num('unit'),h=mode==='gap'?num('hiddenCol'):null;
 const a=table.rows[t],b=table.rows[s];
 $('gap').hidden=mode!=='gap';
 document.querySelectorAll('[data-mode]').forEach(btn=>btn.classList.toggle('active',btn.dataset.mode===mode));
 if(keep!==true)$('claim').value=a[v];$('suffix').textContent=u===null?'':a[u];
 $('compare').innerHTML=`<div class="pair"><span>字段</span><span>目标 R${t+1}</span><span>证据 R${s+1}</span></div>`+
 table.columns.map((c,k)=>`<div class="pair ${k===h||a[k]!==b[k]?'different':k===v?'metric':''}"><b>${esc(c)}</b><span>${k===h?'待补查':esc(a[k]||'—')}</span><span>${k===h&&t===s?'已隐藏':esc(b[k]||'—')}</span></div>`).join('');
 grid()
}
function selectMode(next){
 mode=next;
 const t=num('target');
 $('evidence').value=mode==='mixed'?(t+1)%table.rows.length:t;
 compare()
}
function columns(){
 const v=num('value'),u=num('unit');
 const ids=table.columns.map((_,i)=>i).filter(i=>i!==v&&i!==u);
 $('hiddenCol').innerHTML=ids.map(i=>opt(i,table.columns[i])).join('');
 $('hiddenCol').value=ids.at(-1);
 $('keys').textContent='须同时匹配　'+ids.map(i=>table.columns[i]).join(' · ');
 compare()
}
function mapUnits(pick){
 const v=num('value');
 $('unit').innerHTML=opt('','无单位列')+table.columns.map((c,i)=>i===v||table.columns.length<3?'':opt(i,c)).join('');
 if(pick>=0&&pick!==v&&table.columns.length>2)$('unit').value=pick;
 columns()
}
async function verify(){
 clearResult();const seq=revision, id=table.id;
 const config={target:num('target'),value_col:num('value'),unit_col:num('unit'),hidden_col:mode==='gap'?num('hiddenCol'):null,budget:mode==='gap'?num('budget'):0};
 const candidate={source:num('evidence'),claim:$('claim').value};
 const task=await api('lock?table='+id,config);
 const r=await api('verify?table='+id,{...task,...candidate});
 if(seq!==revision)return;
 const reread=r.citations.find(c=>c.kind==='reread');
 if(reread){
   const cell=$('compare').children[reread.col+1].children[1];
   cell.classList.add('recovered');cell.textContent='已补查 · '+(reread.raw||'空值')
 }
 const a=table.rows[config.target],b=table.rows[candidate.source];
 const diff=r.task.identity_columns.filter(i=>a[i]!==b[i]);
 let explain=r.reason, heading=statuses[r.status], fix=false;
 if(r.status==='INCOMPLETE'&&diff.length&&config.hidden_col===null){
   const missing=r.task.identity_columns.some(i=>[a[i],b[i]].some(x=>/^(|n\/a|na|unknown|null|none|未知|缺失|—|-)$/i.test(x.trim())));
   heading=missing?'条件缺失':'引用条件不符';
   explain=diff.map(i=>`${table.columns[i]}需要“${a[i]||'缺失'}”，引用行是“${b[i]||'缺失'}”`).join('。')+'。';
   if(!missing&&a[config.value_col]===b[config.value_col])explain+='数值相同也不能替代条件。';
   fix=!missing
 }else if(config.hidden_col!==null&&r.calls===0&&r.status==='INCOMPLETE'){
   heading='还缺一项证据';explain='尚未读到'+table.columns[config.hidden_col]+'，请将补查次数调为 1 后重新运行。'
 }
 r.summary=heading;r.explanation=explain;
 historyLog.unshift(r);historyLog.length=Math.min(historyLog.length,30);
 $('count').textContent=historyLog.length;$('export').disabled=false;
 $('report').innerHTML=`<div class="verdict ${r.status==='COMPLETE'?'':r.status==='INCOMPLETE'?'warn':'error'}"><div class="between"><h3>${esc(heading)}</h3><details><summary>技术详情</summary>${r.status}</details></div><p>${esc(explain)}　补查 ${r.calls} 次</p></div>`;
 if(fix){
   const btn=document.createElement('button');btn.id='repair';btn.textContent=`改用目标行 R${config.target+1} 重新核验`;
   btn.onclick=()=>{mode='same';$('evidence').value=config.target;compare(true);verify().catch(alertUser)};
   $('report').append(btn)
 }
}
async function openTable(key,file,tid){
 const token=++request;
 const data=await api(file?'upload':tid?'info?table='+encodeURIComponent(tid):'case?case='+key,{},file);
 if(token!==request)return;
 if(data.columns.length<2)throw Error('至少需要一列身份条件和一列答案。');
 table=data;example=catalog.find(c=>c.key===key);
 historyLog=[];offset=0;$('lookup').value='';mode='same';$('budget').value=0;$('count').textContent='0';$('export').disabled=true;
 $('toast').hidden=true;historyTab(false);
 $('cases').innerHTML=(example?'':opt('',table.name))+['公开摘录','构造示例'].map(type=>`<optgroup label="${type}">${catalog.filter(c=>c.topic===type).map(c=>opt(c.key,c.name)).join('')}</optgroup>`).join('');
 $('cases').value=key||'';
 $('kind').textContent=example?.topic||(table.refs?'人工摘录':'本地表格');
 $('question').textContent=example?.question||table.name;
 const ref=example?.ref;
 $('source').innerHTML=ref?`<a href="${esc(ref.url)}" target="_blank" rel="noreferrer">${esc(ref.credit)} ↗</a>　·　${esc(ref.license)}　·　节选并整理字段`:example?'原创演示数据，仅用于复现误拼与缺项。':table.refs?'逐格回读 PDF 原文。由操作者指定归属，单位应包含在指标里。':'请核对值与单位列。其余列全部作为必需条件。';
 $('presets').innerHTML=['ml','ci','co2-ppm','insurance','account','health'].map(k=>`<button class="${k===key?'picked':''}" data-case="${k}">${catalog.find(c=>c.key===k).name}</button>`).join('')+`<button id="more">全部 ${catalog.length} 项 ▾</button>`;
 $('more').onclick=()=>{try{$('cases').showPicker()}catch{$('cases').focus()}};
 const rows=table.rows.map((r,i)=>opt(i,'R'+(i+1)+' · '+r.slice(0,3).map(x=>x.slice(0,32)).join(' / '))).join('');
 $('target').innerHTML=$('evidence').innerHTML=rows;
 $('value').innerHTML=table.columns.map((c,i)=>opt(i,c)).join('');
 const u=table.columns.findIndex(c=>/^(单位|units?)$/i.test(c.trim()));
 const v=table.columns.findIndex(c=>/^(值|数值|value|结果|result|原文值)$/i.test(c.trim()));
 $('value').value=v>=0?v:table.columns.length-(u===table.columns.length-1?2:1);
 mapUnits(u);$('run').disabled=false;
 document.querySelector('[data-mode=mixed]').disabled=table.rows.length<2;
 if(key==='ml'&&new URLSearchParams(location.search).get('demo')==='version')selectMode('mixed');
 if(example)await verify()
}
function choose(k){
 openTable(k).catch(alertUser)
}
$('cases').onchange=e=>{if(e.target.value)choose(e.target.value)};
$('presets').onclick=e=>{if(e.target.dataset.case)choose(e.target.dataset.case)};
$('upload').onclick=()=>{$('file').value='';$('file').click()};
$('file').onchange=()=>{const file=$('file').files[0];if(file)openTable(null,file).catch(alertUser)};
$('template').onclick=()=>download('omniagent-sample.csv',new Blob(['\uFEFF设备,版本,时延,单位\nA,v1,72,ms\nA,v2,51,ms\nB,v1,72,ms\n'],{type:'text/csv'}));
$('export').onclick=()=>download('omniagent-table.json',new Blob([JSON.stringify({schema:'oa-table-1',name:table.name,sha:table.sha,example,columns:table.columns,runs:historyLog},null,2)],{type:'application/json'}));
$('show').onclick=()=>historyTab(false);$('history').onclick=()=>historyTab(true);
$('value').onchange=()=>mapUnits(num('unit')??-1);$('unit').onchange=columns;
$('claim').oninput=clearResult;$('budget').onchange=clearResult;
$('hiddenCol').onchange=compare;
$('target').onchange=()=>{offset=Math.floor(num('target')/30)*30;selectMode(mode)};
$('evidence').onchange=()=>{mode=num('target')===num('evidence')?'same':'mixed';compare()};
$('grid').onclick=e=>{if(e.target.dataset.row!==undefined){$('target').value=e.target.dataset.row;selectMode(mode);historyTab(false)}};
$('prev').onclick=()=>{offset-=30;grid()};$('next').onclick=()=>{offset+=30;grid()};
document.querySelectorAll('[data-mode]').forEach(b=>b.onclick=()=>selectMode(b.dataset.mode));
$('findGap').onclick=()=>{selectMode('gap');$('budget').value=1;verify().catch(alertUser)};
$('run').onclick=()=>verify().catch(alertUser);
$('lookup').oninput=()=>{offset=0;grid()};
$('restore').onclick=()=>{$('record').value='';$('record').click()};
$('record').onchange=async()=>{
 try{
  const f=$('record').files[0];if(!f)return;
  const saved=JSON.parse(await f.text());
  if(saved.schema!=='oa-table-1'||!table||saved.sha!==table.sha||JSON.stringify(saved.columns)!==JSON.stringify(table.columns))throw Error('请先打开与记录摘要一致的原表，再回读 JSON。');
  const prev=saved.runs[0],cfg=prev.selection,valid=(x,n)=>Number.isInteger(x)&&x>=0&&x<n;
  if(![cfg.target,prev.source].every(i=>valid(i,table.rows.length))||!valid(cfg.value_col,table.columns.length)||
     ![cfg.unit_col,cfg.hidden_col].every(i=>i===null||valid(i,table.columns.length))||
     new Set([cfg.value_col,cfg.unit_col,cfg.hidden_col].filter(i=>i!==null)).size!==[cfg.value_col,cfg.unit_col,cfg.hidden_col].filter(i=>i!==null).length||
     ![0,1].includes(cfg.budget)||typeof prev.claim!=='string'||/[\n\r]/.test(prev.claim)||
     table.columns.length<2+Number(cfg.unit_col!==null))throw Error('记录字段无效。');
  $('target').value=cfg.target;$('evidence').value=prev.source;
  $('value').value=cfg.value_col;mode=cfg.hidden_col!==null?'gap':prev.source===cfg.target?'same':'mixed';
  mapUnits(cfg.unit_col??-1);if(cfg.hidden_col!==null)$('hiddenCol').value=cfg.hidden_col;
  $('budget').value=cfg.budget;compare();$('claim').value=prev.claim;historyTab(false);await verify();
  alertUser(Error('已恢复最近一次选择并重新核验，未采信导入的判定。'))
 }catch(e){alertUser(e)}
};
fetch('/api/catalog').then(r=>r.json()).then(c=>{
 catalog=c;const tid=new URLSearchParams(location.search).get('table');
 return tid?openTable(null,null,tid):openTable('ml')
}).catch(alertUser)
