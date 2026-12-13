'use strict';
function saveAs(name,content,type='application/json'){
 const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([content],{type}));a.download=name;a.click();
 setTimeout(()=>URL.revokeObjectURL(a.href),3000)
}
function mapping(){
 return {schema:'oa-map-1',source:source.columns,claims:answers.columns,...rules()}
}
function setMapping(m){
 if(m.schema!=='oa-map-1'||JSON.stringify(m.source)!==JSON.stringify(source.columns)||JSON.stringify(m.claims)!==JSON.stringify(answers.columns))throw Error('规则与两份表格的列名或顺序不一致。');
 const pairs=[...m.keys,m.value,...(m.unit?[m.unit]:[])];
 const valid=(i,n)=>Number.isInteger(i)&&i>=0&&i<n;
 if(!m.keys.length||pairs.some(p=>!Array.isArray(p)||p.length!==2||!valid(p[0],source.columns.length)||!valid(p[1],answers.columns.length))||
    new Set(pairs.map(p=>p[0])).size!==pairs.length||new Set(pairs.map(p=>p[1])).size!==pairs.length||
    (m.citation!==null&&(!valid(m.citation,answers.columns.length)||pairs.some(p=>p[1]===m.citation))))throw Error('规则模板的列映射无效。');
 source.columns.forEach((_,i)=>{$('role'+i).value='ignore';$('col'+i).value=''});
 pairs.forEach(p=>{
   $('role'+p[0]).value=p===m.value?'value':p===m.unit?'unit':'key';$('col'+p[0]).value=p[1]
 });
 $('citation').value=m.citation??'';updateRules()
}
action('saveMap',()=>saveAs('omniagent-map.json',JSON.stringify(mapping(),null,2)));
action('readMap',()=>{$('mapFile').value='';$('mapFile').click()});
$('mapFile').onchange=async()=>{
 try{setMapping(JSON.parse(await $('mapFile').files[0].text()))}catch(e){problem(e)}
};
const pack=t=>({raw:t.raw,sha:t.sha,name:t.name});
action('save',()=>saveAs('omniagent-workspace.json',JSON.stringify({
 schema:'oa-workspace-1',source:pack(source),answers:pack(answers),mapping:mapping(),overrides,
 filter:$('filter').value,query:$('search').value
})));
action('resume',()=>{$('project').value='';$('project').click()});
async function unpack(data){
 if(typeof data.raw!=='string'||typeof data.name!=='string')throw Error('缺少表格原始数据。');
 const f=new File([Uint8Array.from(atob(data.raw),ch=>ch.charCodeAt(0))],data.name);
 const t=await upload(f);
 if(t.sha!==data.sha)throw Error('文件摘要不符，已停止恢复。');
 return t
}
$('project').onchange=async()=>{
 try{
  const f=$('project').files[0];if(!f)return;
  if(f.size>6*1048576)throw Error('工作区文件过大。');
  const w=JSON.parse(await f.text());
  await reopen(w)
 }catch(e){problem(e)}
};
async function reopen(w){
  if(w.schema!=='oa-workspace-1')throw Error('请选择批量核验工作区。单条核验记录请先打开对应原表再回读。');
  const tables=await Promise.all([unpack(w.source),unpack(w.answers)]);
  [source,answers]=tables;configure();setMapping(w.mapping);
  $('filter').value=w.filter;if(!$('filter').value)$('filter').value='all';
  $('search').value=String(w.query||'');
  await run(w.overrides,'已读取工作区副本并重新核验。摘要用于检测变化，请自行确认来源和规则。')
}
const recentKey='omniagent-batch-06';
function saveRecent(){
 try{
  localStorage.setItem(recentKey,JSON.stringify({schema:'oa-workspace-1',source:pack(source),answers:pack(answers),mapping:mapping(),overrides,filter:$('filter').value,query:$('search').value}));
  $('last').hidden=false;$('batchSaved').textContent='已保存上次双表核验 · '+new Date().toLocaleString()
 }catch{$('batchSaved').textContent='本地容量不足，请手动保存工作区。'}
}
$('last').hidden=!localStorage.getItem(recentKey);
action('last',()=>reopen(JSON.parse(localStorage.getItem(recentKey))));
action('forget',()=>{localStorage.removeItem(recentKey);$('last').hidden=true;$('batchSaved').textContent='已清除。下次核验将保存新的副本。'});
function ruleText(){
 const task=outcome.task;
 const desc=pair=>source.columns[pair[0]]+' ↔ '+answers.columns[pair[1]];
 return ['必要条件 '+task.keys.map(desc).join('、'),'答案 '+desc(task.value),'单位 '+(task.unit?desc(task.unit):'未检查'),
 '引用 '+(task.citation===null?'按条件自动查找':answers.columns[task.citation]),$('omissions').textContent].join('　')
}
function csvCell(s){
 const x=String(s);return '"'+(/^\s*[=+\-@]/.test(x)?"'":"")+x.replaceAll('"','""')+'"'
}
function md(s){return esc(s).replace(/[\\|*_~\u0060\[\]]/g,'\\$&').replace(/\r?\n/g,'<br>')}
action('export',()=>{
 const format=$('format').value;
 const prefix='omniagent-report.';
 const full=$('scope').value==='all';
 const selection=full?outcome.rows:visible;
 const scope=(full?'完整报告':$('filter').selectedOptions[0].textContent+' / '+$('search').value)+'　'+selection.length+' / '+outcome.rows.length+' 条';
 const meta=['原表 '+source.name+'　SHA-256 '+source.sha,'答案 '+answers.name+'　SHA-256 '+answers.sha,
 ruleText(),$('indicator').textContent,'全表 '+$('counts').textContent,'导出范围 '+scope,'按表内已选字段比对，未核实来源真实性。补查 0 次。'];
 const header=['答案行','内容','原始引用',autoMode()?'支持行':'实际引用','判定','原因','依据','建议'];
 const data=selection.map(r=>[r.index+1,describe(r),autoMode()?'未核验':r.original_citation,rowName(r.source),labelFor(r),r.reason,evidence(r),
 r.suggestion===null?'':rowName(r.suggestion)]);
 if(format==='json'){
   const ids=new Set(selection.flatMap(r=>r.evidence_rows.map(String)));
   const evidence=Object.fromEntries(Object.entries(outcome.evidence).filter(([id])=>ids.has(id)));
   const overrides=Object.fromEntries(selection.filter(r=>r.override).map(r=>[r.index,r.source]));
   return saveAs(prefix+format,JSON.stringify({...outcome,task:{...outcome.task,overrides},rows:selection,evidence,meta},null,2))
 }
 if(format==='csv'){
  const extra=['原表摘要','答案表摘要','规则','核验模式','全表统计','导出范围'];
  const values=[source.sha,answers.sha,meta[2],meta[3],meta[4],scope];
  // Preserve a zero-record CSV with its audit scope, without inventing a result row.
  const titles=data.length?extra:extra.map((name,i)=>name+' · '+values[i]);
  const records=[[...header,...titles],...data.map(row=>[...row,...values])];
  return saveAs(prefix+format,'\ufeff'+records.map(row=>row.map(csvCell).join(',')).join('\r\n'),'text/csv;charset=utf-8')
 }
 if(format==='md'){
  const line=row=>'| '+row.map(md).join(' | ')+' |';
  return saveAs(prefix+format,['# OmniAgent 核验报告','',...meta.map(x=>'- '+md(x)),'',line(header),line(header.map(()=> '---')),...data.map(line)].join('\n'),'text/markdown;charset=utf-8')
 }
 const tr=(row,tag)=>'<tr>'+row.map(x=>'<'+tag+'>'+esc(x)+'</'+tag+'>').join('')+'</tr>';
 saveAs(prefix+'html','<!doctype html><html lang="zh-CN"><meta charset="utf-8"><title>核验报告</title><style>body{font:15px/1.65 system-ui;margin:4%;color:#162942;overflow-wrap:anywhere}table{border-collapse:collapse;width:100%;table-layout:fixed}th,td{padding:8px;border:1px solid #dfe4ef;vertical-align:top;white-space:pre-wrap}th{background:#ecefff}</style><h1>OmniAgent 核验报告</h1>'+meta.map(x=>'<p>'+esc(x)+'</p>').join('')+'<table>'+tr(header,'th')+data.map(r=>tr(r,'td')).join('')+'</table></html>','text/html;charset=utf-8')
});
