'use strict';
let p,templates,projects,current=0,filter='all',busy=false;
const file=id=>p.files.find(f=>f.id===id), active=()=>file(p.active);
const go=where=>{if(location.hash==='#'+where)render();else location.hash=where};
const drop=(id,text,multi='')=>`<label class="drop">${text}<input id="${id}" type="file" ${multi}></label>`;
const files=id=>p.files.filter(f=>f.rows.length).map(f=>option(f.id,label(f),f.id===id)).join('');
const panel=x=>'<div class="panel">'+x+'</div>';
const intro=()=>'<span class="assistant" role="img" aria-label="OmniAgent 助手"></span>';
const link=(k,t)=>`<a class="btn" href="#${k}">${t}</a>`;
const sampleList=()=>'<div class="cards">'+templates.map((t,i)=>panel(`<h2>${t.name}</h2><p>${t.goal}</p>${link('template-'+i,'查看操作与材料')}`)).join('')+'</div>';
function clear(){p.items=[];p.skips=[];p.decisions=[];p.changes=[];current=0;filter='all'}
function dashboard(){
 return `${intro()}<h1>工作台</h1><div class="bar">${link('check','核验一份报告')}<a class="btn" href="/batch">核对两张表</a>${link('templates','使用示例')}</div>
 <h2>最近项目</h2>${projects.map(x=>panel(`<div class="bar"><b>${h(x.name)}</b> <small>${h(new Date(x.modified).toLocaleString())}</small>${btn('open:'+x.id,'继续核验')}${btn('remove:'+x.id,'删除')}</div>${x.files.length} 份材料　${x.items.length} 条声明　${x.decisions.filter(unresolved).length} 条待复核　${x.history.length} 次核验`)).join('')||'选择示例或导入报告开始。'}
 <small>本地浏览器按地址自动保存。更换端口或清理浏览器前，请在设置中导出项目。</small>`
}
function template(i){
 const t=templates[i];return `${intro()}<h1>${t.name}</h1><p>${t.goal} · 构造数据与示例报告</p>${table(['引用',...t.columns],t.rows.map((r,i)=>['R'+(i+1),...r]))}
 ${panel(`<h2>待核验的报告</h2><pre>${h(t.report)}</pre><p>第一条引用了 R2。对照条件，改用 R1 后重新核验，再到核验报告导出带来源的结果。</p><div class="bar">${btn('use:'+i,'新建示例并核验','primary')}${btn('source:'+i,'下载原表')}${btn('text:'+i,'下载报告')}${btn('fixed:'+i,'下载修正版')}</div><details><summary>修正后应有两条通过</summary><pre>${h(t.corrected)}</pre></details>`)}
 <p>${t.limit}</p>${i===5?'<a href="/paper">打开论文与补充材料，逐页定位原文 ↗</a>':''}`
}
function library(){
 return `<h1>项目证据库</h1>${drop('sources','拖入多份数据、论文、图片、日志或 SQLite 文件','multiple')}<p>同名更新保留各自的指纹。选择新版重新提取，历史核验仍绑定旧版。</p>
 ${p.files.map(f=>panel(`<b>${h(label(f))}</b><p><small>${f.rows.length} 条记录 · ${p.items.filter(c=>c.source===f.id).length} 条当前关联 · ${h(f.created)}<br>SHA-256　${h(f.sha)}</small></p>
 <div class="bar">${f.rows.length?btn('select:'+f.id,'选为来源并核验'):btn('read:'+f.id,'用作报告')}${btn('delete:'+f.id,'移除')}</div>
 <details><summary>查看材料与定位</summary>${f.rows.length?table(['原行',...f.columns],f.rows.map((r,i)=>[f.lines[i],...r])):'<pre>'+h(f.text)+'</pre>'}</details>`)).join('')||'还没有材料。'}`
}
function controls(f){
 const r=f.rule;
 return `<label>当前证据表<select id="active">${files(f.id)}</select></label><details class="box"><summary>确认字段与规则 · 核验 ${h(f.columns[r.value])}</summary>
 <div class="fields">${f.columns.map((c,i)=>`<label>${h(c)}<select data-col="${i}">${['条件','值','单位','忽略'].map((s,j)=>option(j,s,(r.keys.includes(i)?0:i===r.value?1:i===r.unit?2:3)===j)).join('')}</select></label>`).join('')}</div>
 <p id="risks" class="warn"></p><div class="bar">${btn('rule','确认映射')}${btn('remember','保存为模板')}${p.templates.map((t,i)=>btn('apply:'+i,'套用 '+t.name)).join('')}</div>
 ${table(f.columns,f.rows.slice(0,4))}</details>`
}
function check(){
 const f=active();
 return `<h1>报告核验</h1><details class="box" ${!p.items.length?'open':''}><summary>来源与报告　${h(f?label(f):'选择原始材料')}</summary>
 <div class="cards"><div>${drop('sources','① 拖入 Excel 或原始数据','multiple')}
 <small>XLSX、XLS、CSV、TSV、JSON(L)、SQLite、Markdown、DOCX、PDF。每份 32 MiB 内，单表核验限 1 MiB、2,000 行、32 列。</small>
 ${f?controls(f):'<p>也可以先试试 <a href="#template-0">模型评测示例</a>。</p>'}</div>
 <div>${drop('report','② 拖入报告或粘贴下方文本')}<textarea id="text" rows="6" placeholder="Model A v1 在测试集的准确率为 91% [R2]。">${h(p.text)}</textarea>
 <small>接受文本、Markdown、DOCX、PDF、图片。OCR 与模型结果需人工核实。结构化答案可用 <a href="/batch">双表对照</a>。</small></div></div>
 <div class="bar">${btn('extract','提取声明并核验','primary')}${btn('manual','手动补录')}${link('library','查看证据库')}</div>
 <small>提取方式　${h(localStorage.oaEngine||'离线规则')}。仅核验所列字段。R1 表示第一条数据，不含表头。原文没有引用时只查找支持记录。</small></details>${results()}`
}
const allowed=(r,k)=>k==='all'||(k==='bad'&&unresolved(r))||(k==='ref'&&r.code.startsWith('CITATION'))||(k==='value'&&/VALUE|UNIT/.test(r.code))||(k==='conflict'&&r.status==='CONFLICT')||(k==='missing'&&/MISSING|INVALID|NOT_FOUND|SUPPORTED/.test(r.code));
const subset=()=>p.decisions.map((r,i)=>i).filter(i=>allowed(p.decisions[i],filter));
function results(){
 const ids=subset();if(!ids.includes(current))current=ids[0]??0;
 const count=p.decisions.filter(unresolved).length;
 return `<div class="stick"><div class="bar"><b>共 ${p.items.length}　通过 ${p.items.length-count}　待复核 ${count}</b>${btn('export','导出核验报告')}${btn('share','分享')}</div>
 <div class="warn" id="breakdown">${h(breakdown(p.items,p.decisions,file))}</div><div class="bar"><select id="filter" aria-label="筛选声明">${Object.entries({all:'全部',bad:'未解决',ref:'引用错误',value:'数值与单位',conflict:'同组冲突',missing:'缺失或待确认'}).map(([k,t])=>option(k,t+' '+p.decisions.filter(r=>allowed(r,k)).length,k===filter)).join('')}</select>${btn('prev','上一异常')}${btn('next','下一异常')}</div></div>
 ${p.skips.length?`<details class="box"><summary>${p.skips.length} 个未自动核验的片段</summary>${p.skips.map((x,i)=>`<p>第 ${x.line} 行　${h(x.text)} ${btn('add:'+i,'补录')}</p>`).join('')}</details>`:''}
 ${ids.length?`<div class="split"><div class="panel"><h2>报告原文</h2><div id="list">${ids.map(i=>`<button class="row ${i===current?'active':''}" data-do="item:${i}"><b class="${tone(p.decisions[i])}">${i+1}　${h(correction(p.items[i],p.decisions[i],i,p.changes)?.title??status(p.decisions[i]))}</b>原文第 ${p.items[i].line} 行　${h(p.items[i].text)}</button>`).join('')}</div></div>${proof()}</div>`:'<p>当前没有可显示的声明。可切换筛选或手动补录。</p>'}`
}
function proof(){
 const c=p.items[current],f=file(c.source),r=p.decisions[current],k=r.source??r.evidence_rows[0],row=f.rows[k];
 const corrected=correction(c,r,current,p.changes);
 const diff=f.columns.map((_,i)=>i).filter(i=>row&&row[i]!==c.cells[i]&&[...f.rule.keys,f.rule.value,f.rule.unit].includes(i));
 return `<div class="panel" id="proof">${intro()}<h2 class="${tone(r)}">${h(corrected?.title??status(r))}</h2><p>${h(r.reason)}</p>
 ${corrected?`<p>原报告未改写。这里核验的是人工修正后的声明。</p>${corrected.revised?`<label>建议修订句<textarea id="revision" readonly rows="2">${h(corrected.revised)}</textarea></label>${btn('copy','复制修订句')}<small id="copied" role="status"></small>`:''}`:''}
 <label>来源文件与工作表<select id="bind">${files(c.source)}</select></label>
 ${r.evidence_rows.map(j=>`<h3>R${j+1} · 原始第 ${f.lines[j]} 行</h3>${table(f.columns,[f.rows[j]],j===k?diff:[]) }`).join('')}
 <details><summary>查看原表与摘录</summary>${table(['引用','原行',...f.columns],f.rows.map((r,i)=>['R'+(i+1),f.lines[i],...r]))}
 ${p.files.filter(x=>x.text).map(x=>`<details><summary>${h(label(x))}</summary><pre>${h(x.text)}</pre></details>`).join('')}</details>
 <h3>核对并修正声明</h3><div class="fields">${f.columns.map((x,i)=>`<label class="${diff.includes(i)?'diff':''}">${h(x)}<input data-i="${i}" value="${h(c.cells[i])}"></label>`).join('')}
 <label>引用<input id="ref" placeholder="R1" value="${h(c.ref)}"></label></div>
 <div class="bar">${r.suggestion!=null&&unresolved(r)?btn('fix','改用 R'+(r.suggestion+1)+' 并复核','primary'):''}${btn('edit','确认字段并复核')}${btn('lookup','查找缺失证据')}</div>
 <div id="hits"></div><details class="box"><summary>关联其他材料 · ${c.links?.length||0}</summary>
 <p>补充材料仅作为人工注释。版本与数值仍按上方选定表格核验。</p>
 <select id="linked" aria-label="补充材料">${p.files.map(f=>option(f.id,label(f),false)).join('')}</select>
 <label>表格数据序号或文本行号（从 1 起）<input id="linkRow" type="number" min="1" value="1"></label>
 ${btn('link','关联原行')}<pre>${h(json(c.links||[]))}</pre></details><details class="box" ${localStorage.oaDev==='yes'?'open':''}><summary>技术详情</summary><pre>${h(json(r))}</pre></details></div>`
}
function reports(){
 return '<h1>核验报告与版本</h1><p>保留最近 20 次核验。报告可能包含原文和文件名，分享前请检查内容。</p>'+p.history.map((a,i)=>panel(`<h2>${h(a.project)} · ${h(new Date(a.time).toLocaleString())}</h2><p>${summary(a)}</p><div class="bar">${btn('html:'+i,'下载 HTML')}${btn('json:'+i,'JSON 证据')}${btn('share:'+i,'分享')}</div>
 ${p.history[i+1]?'<details><summary>与上个版本比较</summary><pre>'+h(diff(p.history[i+1],a))+'</pre></details>':''}<details><summary>核验与人工记录</summary><pre>${h(json(a))}</pre></details>`)).join('')+(p.history.length?'':'尚无核验记录。')
}
function settings(){
 return `<h1>设置</h1>${panel(`<div class="fields"><label>工作模式<select id="dev">${option('no','普通模式',localStorage.oaDev!=='yes')}${option('yes','开发者模式',localStorage.oaDev==='yes')}</select></label>
 <label>显示偏好<select id="style">${option('plain','标准专业',localStorage.oaVisual!=='personal')}${option('personal','个性化助手',localStorage.oaVisual==='personal')}</select></label></div>
 <h2>声明提取</h2><p>默认完全离线。选择本机模型后，提取时会向所选回环端口发送报告和列名，请先确认本地服务及其数据处理方式。核验仍使用固定规则。</p>
 <div class="fields"><label>方式<select id="engine">${['离线规则','ollama','vllm'].map(x=>option(x,x,localStorage.oaEngine===x)).join('')}</select></label><label>本地模型名<input id="model" value="${h(localStorage.oaModel)}"></label></div>${btn('prefs','应用设置','primary')}`)}
 ${panel(`<h2>数据与隐私</h2><p>项目和历史自动保存在此浏览器，包含解析出的内容。删除项目会移除该项目的本地记录。双表页面单独保留上次已核验副本，可在双表页面清除。单条和原文工作区使用各自的保存与恢复入口。</p>${btn('backup','导出本项目')}${drop('restore','导入项目副本，重新核验')}${btn('remove:'+p.id,'删除当前项目')}`)}`
}
function integrate(){
 const root='https://github.com/longevitywxz/OmniAgent/blob/main/';
 return `<h1>集成与开发者中心</h1><p>先把任务范围固定在宿主侧。工具帮助检查草稿，宿主还需要核验即将提交的最终报告。</p>
 ${panel(`<h2>本地快速接入</h2><pre>python -m pip install ".[mcp]"
python examples/report_gate.py
oa-mcp --config connectors/host-policy.json
oa-rest --config connectors/host-policy.json --port 8787</pre><p>后两项为不同的常驻进程，请分别运行。</p>
 <a href="/inspector">查看草稿通过、最终错引的实际轨迹</a>`)}
 ${panel(`<h2>接入方式与验证范围</h2>${[
 ['本地可运行','Python SDK、CLI、MCP stdio 六工具和 REST 六路由已用本地客户端实测。'],
 ['线上已验证','GitHub Actions 已复现 README 错引定位与修正建议。'],
 ['框架样例','Deep Agents、LangGraph 使用脚本响应跑通。OpenAI Agents、CrewAI、AutoGen、AG2、LlamaIndex、LangChain 实测离线工具调用。'],
 ['插件样例','Dify 插件已验证加载和工具调用，未部署托管平台。'],
 ['客户端配置','Codex、Claude、Cursor、VS Code 等提供配置。n8n 和其他低代码平台提供导入路径，尚未逐端连接。'],
 ['消息与办公','飞书、企业微信和钉钉仅生成消息内容。Excel 和 WPS 通过文件导入。']
 ].map(([k,v])=>`<p><b>${k}</b>　${v}</p>`).join('')}`)}
 <div class="cards">${[['Python SDK','docs/report-sdk.md'],['接入 Deep Agents 和 LangGraph','docs/host-integration.md'],['MCP、REST、CI、Dify 与其他框架','docs/connectors.md'],['CLI 与工作流示例','connectors/README.md'],['批量接口','docs/batch-api.md'],['数据与能力边界','docs/studio-guide.md']].map(([t,url])=>panel(`<a href="${root+url}" target="_blank" rel="noreferrer">${t} ↗</a>`)).join('')}</div>`
}
function render(){
 const k=location.hash.slice(1)||'dashboard';el('title').value=p.name;el('badge').textContent=p.decisions.filter(unresolved).length||'';
 for(const a of document.querySelectorAll('#rail a'))a.classList.toggle('active',a.hash==='#'+k);
 const screens={dashboard,check,library,reports,settings,integrate,issues:()=>'<h1>异常中心</h1>'+results(),templates:()=>'<h1>模板中心</h1>'+sampleList()+panel('<h2>当前项目的规则</h2>'+h(p.templates.map(t=>t.name).join('、')||'在报告核验中确认字段后保存。')),
 help:()=>intro()+'<h1>帮助中心</h1>'+panel('导入原始表和报告，核对字段后提取。点击片段对照原行，确认后复核。原文缺少引用时，只能说明找到支持记录。多个文件可在每条声明下切换。切换来源后请重新确认条件。')+link('templates','打开示例')};
 el('view').innerHTML=/^template-[0-5]$/.test(k)?template(+k.split('-')[1]):(screens[k]||dashboard)();
 risks();
}
function selectedRule(){
 const r={keys:[],unit:null,value:null},roles=[...document.querySelectorAll('[data-col]')];
 for(const [i,s] of roles.entries()){
  if(s.value==='0')r.keys.push(i);
  if(s.value==='1'||s.value==='2'){let k=s.value==='1'?'value':'unit';if(r[k]!==null)throw Error('核验值与单位各只能选一列。');r[k]=i}
 }
 if(!r.keys.length||r.value===null)throw Error('至少需要一列条件和一列核验值。');return r
}
function risks(){
 if(!el('risks'))return;
 const f=active(),roles=[...document.querySelectorAll('[data-col]')];
 el('risks').textContent=roles.flatMap((s,i)=>s.value==='3'?[f.columns[i]+(new Set(f.rows.map(x=>x[i])).size>1?' 有多个取值，忽略可能合并不同记录。':' 将不参与核验。')]:[]).join(' ')
}
async function evaluate(){
 const output=[];
 for(const id of new Set(p.items.map(c=>c.source))){
  const source=file(id);const group=p.items.map((c,i)=>[c,i]).filter(([c])=>c.source===id);
  const res=await api('review',{source,rule:source.rule,candidates:group.map(([c])=>c)});
  res.forEach((r,i)=>{r.index=group[i][1];output[r.index]=r})
 }
 p.decisions=output;p.reportSha=await hash(p.text);
 p.history.unshift(snapshot());p.history=p.history.slice(0,20)
}
async function extract(){
 const f=active();if(!f||!p.text.trim())throw Error('请选择包含条件和数值的原始表，并输入报告。');
 if(el('risks')&&el('active').value===f.id)f.rule=selectedRule();
 const result=await api('extract',{source:f,text:p.text,rule:f.rule,engine:localStorage.oaEngine,model:localStorage.oaModel});
 clear();p.items=result.candidates.map(c=>({...c,source:f.id}));p.skips=result.unparsed;
 await evaluate()
}
async function importData(input){
 const data=await api('intake',input,input.name);
 for(const f of data){
  f.id=crypto.randomUUID();f.created=now();
  if(f.rows.length&&f.columns.length>1)f.rule=await api('suggest',{source:f});
  else if(f.rows.length){f.text=tsv([f.columns,...f.rows]);f.rows=[]}
 }
 return data
}
async function importInputs(id,inputs){
 if(id==='restore'){
  const x=JSON.parse(await inputs[0].text());if(!Array.isArray(x.files)||!Array.isArray(x.items)||!Array.isArray(x.history))throw Error('请选择工作台导出的项目文件。');
  if(typeof x.name!=='string'||typeof x.text!=='string'||!Array.isArray(x.skips)||x.items.some(c=>!x.files.some(f=>f.id===c.source)))throw Error('项目不完整。');
  x.id=crypto.randomUUID();x.history=[];x.changes=[];x.templates=[];x.decisions=[];
  for(const f of x.files)if(!/^[0-9a-f-]{36}$/.test(f.id))throw Error('来源编号无效。');
  p=x;if(p.items.length)await evaluate();go('check');return
 }
 for(const input of inputs){
  const data=await importData(input);
  if(id==='report'){
   const texts=data.filter(x=>x.text);
   if(!texts.length)throw Error('该报告仅包含结构化表格，请在双表对照中导入。');
   p.text=texts.map(f=>f.text).join('\n');p.reportFile=input.name+' · '+texts[0].sha;clear()
  }else{
   p.files.push(...data);const f=data.find(x=>x.rows.length);
   if(f&&(!p.active||location.hash!=='#library')){p.active=f.id;clear()}
  }
 }
}
function manual(i){
 const f=active();if(!f)throw Error('请先选择证据表。');
 const part=p.skips[i]||{text:'手动补录',line:0};
 p.items.push({...part,cells:f.columns.map(()=>''),ref:'',source:f.id});current=p.items.length-1;filter='all';
 if(p.skips[i])p.skips.splice(i,1)
}
async function perform(k,arg){
 const n=Number(arg),t=templates[n],c=p.items[current],r=p.decisions[current],f=active();
 switch(k){
 case 'new':p=fresh();go('check');break;
 case 'open':p=copy(projects.find(x=>x.id===arg));filter='all';current=0;go('check');break;
 case 'remove':if(confirm('删除该项目及本地历史？')){await store('delete',arg);if(p.id===arg)p=fresh();go('dashboard')}break;
 case 'select':p.active=arg;if(p.text)await extract();else clear();go('check');break;
 case 'read':p.text=file(arg).text;p.reportFile=label(file(arg));clear();go('check');break;
 case 'delete':if(p.items.some(c=>c.source===arg))throw Error('当前声明仍使用这份材料，请先切换来源。');p.files=p.files.filter(x=>x.id!==arg);if(p.active===arg)p.active=p.files.find(x=>x.rows.length)?.id||'';break;
 case 'use':p=fresh(t.name);p.text=t.report;await importInputs('sources',[new File([tsv([t.columns,...t.rows])],t.name+'.csv')]);await extract();go('check');break;
 case 'source':return download(t.name+'.csv',tsv([t.columns,...t.rows]));
 case 'text':case 'fixed':return download(t.name+'.md',k==='text'?t.report:t.corrected);
 case 'extract':await extract();break;
 case 'rule':case 'remember':case 'apply':
  if(k==='apply'){const m=p.templates[n];if(json(m.cols)!==json(f.columns))throw Error('模板字段不一致。');f.rule=copy(m.rule)}
  else f.rule=selectedRule();
  if(k==='remember')p.templates.push({name:f.name+' #'+(p.templates.length+1),cols:f.columns,rule:copy(f.rule)});
  if(p.items.length)await evaluate();break;
 case 'manual':case 'add':manual(n);await evaluate();break;
 case 'item':current=n;break;
 case 'next':case 'prev':{
  const ids=p.decisions.map((_,i)=>i).filter(i=>unresolved(p.decisions[i]));if(!ids.length)throw Error('没有未解决的声明。');filter='bad';
  current=k==='next'?ids.find(i=>i>current)??ids[0]:ids.slice().reverse().find(i=>i<current)??ids.at(-1);break}
 case 'copy':{
  const x=el('revision');try{await navigator.clipboard.writeText(x.value);el('copied').textContent=' 已复制'}catch{el('view').inert=false;x.select();el('copied').textContent=' 已选中，请手动复制'}return false}
 case 'fix':case 'edit':case 'bind':{
  const old=copy(c);
  if(k==='fix'){c.ref='R'+(r.suggestion+1)}
  if(k==='edit'){c.cells=[...document.querySelectorAll('[data-i]')].map(x=>x.value);c.ref=el('ref').value}
  if(k==='bind'){
   const next=file(arg);c.cells=json(next.columns)===json(file(c.source).columns)?c.cells:next.columns.map(()=>'' );c.source=arg;
   if(!c.cells.some(Boolean)){const a=await api('extract',{source:next,text:c.text,rule:next.rule});if(a.candidates.length===1)c.cells=a.candidates[0].cells}
  }
  c.explicit=!!(c.explicit||c.ref);c.confirmed=k!=='bind';
  p.changes.push({time:now(),action:k,index:current,before:old,after:copy(c),previous:status(r)});filter='all';await evaluate();break}
 case 'link':{
  const doc=file(el('linked').value),idx=Number(el('linkRow').value)-1;
  const line=doc.rows.length?doc.rows[idx]:doc.text.split('\n')[idx];
  if(!Number.isInteger(idx)||idx<0||!line)throw Error('没有对应的材料行。');
  const extra={name:doc.name,sha:doc.sha,sheet:doc.sheet,line:doc.lines[idx]??idx+1,content:line};
  (c.links??=[]).push(extra);p.changes.push({time:now(),action:'人工关联',index:current,extra});await evaluate();break}
 case 'lookup':{
  const src=file(c.source),ids=src.rows.map((row,i)=>i).filter(i=>src.rule.keys.every(j=>!c.cells[j]||src.rows[i][j]===c.cells[j]));
  el('hits').innerHTML=ids.length?'<p>条件相符的候选，需人工确认</p>'+table(['引用',...src.columns],ids.map(i=>['R'+(i+1),...src.rows[i]])):'现有材料没有匹配项，请补充来源。';return false}
 case 'html':case 'export':case 'json':case 'share':{
  const a=k==='export'||arg===undefined?(p.decisions.length?snapshot():null):p.history[n];if(!a)throw Error('请先核验。');
  if(k==='json')return download('evidence.json',json(a));
  const html=deliver(a),blob=new File([html],'OmniAgent.html',{type:'text/html'});
  if(k==='share'&&navigator.canShare?.({files:[blob]}))await navigator.share({files:[blob]});else download(blob.name,html,'text/html');break}
 case 'prefs':localStorage.oaDev=el('dev').value;localStorage.oaVisual=el('style').value;localStorage.oaEngine=el('engine').value;localStorage.oaModel=el('model').value;location.reload();break;
 case 'backup':return download('OmniAgent.project.json',json(p))
 }
}
async function task(fn){
 if(busy)return;busy=true;el('busy').textContent='处理中…';el('problem').hidden=true;
 const previous=copy(p),index=current;el('view').inert=true;
 try{if(await fn()===false)return;await persist();projects=(await store('getAll')).sort((a,b)=>b.modified.localeCompare(a.modified));render();
 const chosen=document.querySelector('#list .active');if(chosen)chosen.parentElement.scrollTop=chosen.offsetTop-chosen.parentElement.offsetTop}
 catch(e){p=previous;current=index;render();issue(e)}
 finally{busy=false;el('view').inert=false;el('busy').textContent=''}
}
el('new').onclick=()=>task(()=>perform('new'));
el('title').oninput=e=>{p.name=e.target.value;persist()};
el('view').onclick=e=>{const a=e.target.closest('[data-do]');if(a)task(()=>perform(...a.dataset.do.split(':')))};
el('view').oninput=e=>{if(e.target.id==='text'){p.text=e.target.value;p.reportFile='粘贴或编辑的文本';clear();el('badge').textContent='0';const box=e.target.closest('details');while(box.nextElementSibling)box.nextElementSibling.remove();persist()}};
el('view').onchange=e=>{
 const x=e.target;
 if(x.files?.length)task(()=>importInputs(x.id,[...x.files]));
 if(x.id==='filter'){filter=x.value;render()}
 if(x.id==='active')task(()=>{p.active=x.value;clear()});
 if(x.id==='bind')task(()=>perform('bind',x.value));
 if(x.hasAttribute('data-col'))risks()
};
for(const event of ['dragover','dragleave','drop'])el('view').addEventListener(event,e=>{
 const zone=e.target.closest('.drop');if(!zone)return;e.preventDefault();zone.classList.toggle('over',event==='dragover');
 if(event==='drop')task(()=>importInputs(zone.querySelector('input').id,[...e.dataTransfer.files]))
});
addEventListener('hashchange',()=>{filter=location.hash==='#issues'?'bad':'all';if(!busy&&p)render()});
(async()=>{templates=await (await fetch('/templates.json')).json();projects=(await store('getAll')).sort((a,b)=>b.modified.localeCompare(a.modified));
 p=copy(projects.find(x=>x.id===localStorage.oaProject)||projects[0]||fresh());if(location.hash==='#issues')filter='bad';render()})().catch(issue);
