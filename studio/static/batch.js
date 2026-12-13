'use strict';
const $=id=>document.getElementById(id), esc=x=>String(x??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const opt=(v,s)=>`<option value="${v}">${esc(s)}</option>`;
let originalPass=0;
let source,answers,outcome,overrides={},changes=[],visible=[],start=0,epoch=0;
function problem(e){
 $('err').textContent=e.message;$('err').hidden=false;$('err').scrollIntoView({block:'nearest'})
}
function action(id,fn){$(id).onclick=()=>Promise.resolve().then(fn).catch(problem)}
async function request(path,body,name=''){
 const r=await fetch('/api/table/'+path,{method:'POST',body,headers:{'X-Workspace':'local','X-Pdf-Name':encodeURIComponent(name)}});
 const data=await r.json();if(!r.ok)throw Error(data.error);return data
}
async function upload(file){
 if(file&&!/\.(csv|tsv)$/i.test(file.name)){
  const response=await fetch('/api/intake',{method:'POST',headers:{'X-Workspace':'local','X-Pdf-Name':encodeURIComponent(file.name)},body:file});
  const parsed=await response.json();if(!response.ok)throw Error(parsed.error);
  const sheets=parsed.filter(f=>f.rows.length);
  if(!sheets.length)throw Error('未识别表格。纯文本请使用报告核验。');
  const selected=sheets.length===1?0:Number(prompt('选择表序号\n'+sheets.map((f,i)=>(i+1)+' '+f.sheet).join('\n'),'1'))-1;
  const t=sheets[selected];if(!t)throw Error('没有选择有效的表。');
  const csv=[t.columns,...t.rows].map(row=>row.map(x=>'"'+x.replaceAll('"','""')+'"').join(',')).join('\r\n');
  file=new File([csv],file.name+' · '+t.sheet+' · '+t.sha.slice(0,10)+'.csv');
 }
 if(!file||file.size>1048576)throw Error('请选择 1 MiB 以内的表格。');
 const data=await request('upload',file,file.name);
 if(data.columns.length<2)throw Error('至少需要一列条件和一列答案。');
 const bytes=new Uint8Array(await file.arrayBuffer());let binary='';
 for(let i=0;i<bytes.length;i+=8192)binary+=String.fromCharCode(...bytes.subarray(i,i+8192));
 return {...data,raw:btoa(binary)}
}
function invalidate(){
 epoch++;outcome=null;overrides={};changes=[];$('results').hidden=true;$('save').disabled=true;$('err').hidden=true
}
const synonyms=[['模型名称','模型','model','model_name'],['版本','版本号','release','version'],['数据集','评测集','dataset','split'],['准确率','accuracy','acc'],['unit','单位','units'],['金额','amount'],['环境','environment'],['地区','region'],['期间','period'],['货币','币种','currency'],['构建','build'],['延迟','latency']];
const norm=s=>{const v=s.trim().toLowerCase();return synonyms.find(row=>row.includes(v))?.[0]||v};
function likely(i,cols,cite){
 const found=cols.map((x,j)=>x===norm(source.columns[i])?j:-1).filter(j=>j>=0&&j!==cite);
 if(found.length)return found.length===1?found[0]:-1;
 const samples=new Set(source.rows.slice(0,100).map(r=>r[i]).filter(Boolean));
 const matches=cols.map((_,j)=>{const values=answers.rows.slice(0,100).map(r=>r[j]).filter(Boolean);return j!==cite&&new Set(values).size>=2&&values.every(x=>samples.has(x))?j:-1}).filter(j=>j>=0);
 return matches.length===1?matches[0]:-1
}
function configure(){
 invalidate();
 $('sname').textContent=source?source.name+' · '+source.rows.length+' 行':'选择原表或工作簿';
 $('cname').textContent=answers?answers.name+' · '+answers.rows.length+' 行':'选择原表或工作簿';
 $('schema').hidden=!source||!answers;if($('schema').hidden)return;
 $('rules').open=true;
 const cols=answers.columns.map(norm);
 const cite=cols.findIndex(c=>/^(引用|引用行|引用行号|原表行|证据行|citation|source_row|ref|reference|evidence|引用编号)$/.test(c));
 const choices=opt('','请选择')+cols.map((c,i)=>opt(i,answers.columns[i])).join('');
 $('citation').innerHTML=opt('','无引用列，自动按条件查找')+choices.slice(opt('','请选择').length);
 $('citation').value=cite<0?'':cite;
 $('mapping').innerHTML='<div class="maprow"><b>原表字段</b><b>用途</b><b>答案表字段</b></div>'+source.columns.map((c,i)=>`<div class="maprow"><span>${esc(c)}<small>　${esc(source.rows[0][i].slice(0,26))}</small></span><select id="role${i}" aria-label="${esc(c)}的用途"><option value="key">必要条件</option><option value="value">核验值</option><option value="unit">单位</option><option value="ignore">忽略</option></select><select id="col${i}" aria-label="${esc(c)}对应列">${choices}</select></div>`).join('');
 source.columns.forEach((c,i)=>{
  let n=norm(c),j=likely(i,cols,cite);
  $('col'+i).value=j<0||j===cite?'':j;
  $('role'+i).value=/^(unit|单位|units|货币)$/.test(n)?'unit':/^(值|数值|准确率|value|accuracy|score|结果|result|分数|金额|原文值|p95|p99|延迟)$/.test(n)?'value':/^(备注|remark|notes?|created_at|operator|file_path)$/.test(n)?'ignore':'key'
 });
 updateRules();$('filter').value='all';$('search').value=''
}
function updateRules(){
 invalidate();
 const used=new Set([$('citation').value]),ignore=[];
 source.columns.forEach((c,i)=>{
  const drop=$('role'+i).value==='ignore';$('col'+i).disabled=drop;
  if(drop)ignore.push(c+(new Set(source.rows.map(r=>r[i])).size>1?'（多个取值，忽略可能合并不同条件）':''));else used.add($('col'+i).value)
 });
 $('omissions').textContent='不参与核验的原表列　'+(ignore.join('、')||'无')+'　 /　答案表列　'+(answers.columns.filter((_,i)=>!used.has(String(i))).join('、')||'无')
}
function rules(){
 const cfg={keys:[],value:null,unit:null,citation:$('citation').value===''?null:Number($('citation').value)};
 const used=new Set([cfg.citation]);
 source.columns.forEach((c,i)=>{
  const role=$('role'+i).value;if(role==='ignore')return;
  const j=$('col'+i).value;if(j==='')throw Error('请为“'+c+'”选择答案表字段，或明确选择忽略。');
  if(used.has(Number(j)))throw Error('答案表的每列只能使用一次，请检查“'+c+'”。');
  used.add(Number(j));const pair=[i,Number(j)];
  if(role==='key')cfg.keys.push(pair);
  else if(cfg[role])throw Error('只能指定一个核验值和至多一个单位。');
  else cfg[role]=pair
 });
 if(!cfg.keys.length||!cfg.value)throw Error('请指定至少一个必要条件和一个核验值。');
 return cfg
}
$('mapping').onchange=$('citation').onchange=updateRules;
for(const id of ['src','ans'])$(id).onchange=async()=>{
 const f=$(id).files[0];if(!f)return;
 try{
  const t=await upload(f);
  if(id==='src')source=t;else answers=t;
  configure()
 }catch(e){problem(e)}finally{$(id).value=''}
};
action('sample',async()=>{
 const s='模型,版本,准确率,单位,备注\nModel A,v1,91,%,基准\nModel A,v2,91,%,新版\nModel B,v1,88,%,复测\nModel C,v1,75,%,初次\nModel C,v1,79,%,复测';
 const a='模型,版本,准确率,单位,引用\nModel A,v1,91,%,R2\nModel A,v2,91,%,R2\nModel B,v1,89,%,R3\nModel C,v1,75,%,R4\nModel A,,91,%,R1';
 [source,answers]=await Promise.all([upload(new File([s],'示例原表.csv')),upload(new File([a],'示例答案.csv'))]);configure()
});
action('usePaste',async()=>{
 let text=$('paste').value.trim();
 if(!text)throw Error('请先粘贴内容。');
 if(text.split('\n')[0].includes('=')&&!text.includes('\t')){
  const rows=text.split(/\r?\n/).map(line=>line.split(/[,，]/).map(s=>{
   const pair=s.match(/^([^=]+)=([^=]*)$/);if(!pair)throw Error('每项请使用 字段=内容，或粘贴带表头的 CSV。');
   return [pair[1].trim(),pair[2].trim()]
  }));
  const names=r=>r.map(x=>x[0]);
  if(rows.some(r=>JSON.stringify(names(r))!==JSON.stringify(names(rows[0]))))throw Error('每行的字段与顺序须一致。');
  text=[names(rows[0]),...rows.map(r=>r.map(x=>x[1]))].map(r=>r.map(v=>'"'+v.replaceAll('"','""')+'"').join(',')).join('\n')
 }
 answers=await upload(new File([text],text.includes('\t')?'粘贴答案.tsv':'粘贴答案.csv'));configure();$('pasteBox').open=false
});
const labels={blank:'缺少引用',pass:'通过',conflict:'同组冲突',wrong:'答案不符',missing:'信息不足',citation:'引用错误'};
function autoMode(){return outcome.task.citation===null}
function labelFor(r){
 if(r.status==='COMPLETE'&&autoMode())return '找到支持行';
 return labels[category(r)]
}
function category(r){
 if(r.code==='CITATION_INVALID'&&r.lookup)return 'blank';
 return r.status==='COMPLETE'?'pass':r.status==='CONFLICT'?'conflict':r.status==='OUTPUT_MISMATCH'?'wrong':r.code.startsWith('CITATION_')?'citation':'missing'
}
const rowName=i=>i===null?'未定位':'R'+(i+1);
function describe(r){return r.claim_citations.map(c=>answers.columns[c.col]+'='+c.raw).join(' · ')}
function evidence(r){
 return r.evidence_rows.map(i=>rowName(i)+' '+outcome.evidence[i].map(c=>source.columns[c.col]+'='+c.raw).join(' · ')).join('\n')
}
function show(){
 const f=$('filter').value,q=$('search').value.trim().toLowerCase();
 visible=outcome.rows.filter(r=>(f==='all'||f===category(r)||f==='bad'&&r.status!=='COMPLETE')&&norm(describe(r)+' '+r.reason).includes(q));
 if(start>=visible.length)start=0;
 $('shown').textContent='当前 '+visible.length+' 条';
 $('rows').innerHTML=visible.slice(start,start+30).map(r=>`<tr><td>答案 ${r.index+1}</td><td>${esc(describe(r))}</td><td>${r.override?esc(r.original_citation||rowName(r.original_source))+' → ':''}${rowName(r.source)}</td><td class="${category(r)}"><b>${labelFor(r)}</b>${esc(r.reason)}<details><summary>查看依据</summary>${esc(evidence(r)||'没有匹配的原表记录')}</details></td><td>${r.suggestion!==null&&r.status!=='COMPLETE'?`<button data-fix="${r.index}">改用 ${rowName(r.suggestion)} 复核</button>`:r.override?`<button data-undo="${r.index}">撤销更正</button>`:''}</td></tr>`).join('')||'<tr><td colspan="5">没有匹配的记录。</td></tr>';
 $('before').disabled=start===0;$('after').disabled=start+30>=visible.length;
 $('pages').hidden=visible.length<=30;$('page').textContent=(start/30+1)+' / '+Math.ceil(visible.length/30);
 $('changes').textContent=changes.join('　·　')
}
async function run(next=overrides,note=''){
 const cfg=rules(),token=++epoch;
 $('err').hidden=true;
 const execute=edits=>request('batch?table='+source.id,JSON.stringify({claims:answers.id,...cfg,overrides:edits}));
 const result=await execute(next);
 const countBefore=Object.keys(next).length?(outcome?originalPass:(await execute({})).rows.filter(r=>r.status==='COMPLETE').length):null;
 if(token!==epoch)return;
 outcome=result;overrides=next;if(note)changes.push(note);saveRecent();
 const n=result.rows.filter(r=>r.status==='COMPLETE').length;
 originalPass=countBefore??n;
 const auto=autoMode(),edited=Object.keys(next).length;
 $('filter').querySelector('[value="pass"]').textContent=auto?'找到支持行':'通过';
 $('sourceTitle').textContent=auto?'支持行':'引用';
 $('indicator').className=auto?'auto':'explicit';
 $('indicator').textContent=auto?'仅查找支持行，未检查原引用':'已检查原引用 · '+answers.columns[cfg.citation]+'　空白引用需人工确认';
 $('totals').textContent=`${result.rows.length} 条答案　${n} ${auto?'找到支持行':'通过'} · ${result.rows.length-n} 异常`;
 $('counts').textContent=`${auto?'初始有支持':'原始通过'} ${originalPass}　·　人工更正 ${edited}　·　未解决 ${result.rows.length-n}`;
 $('results').hidden=false;$('save').disabled=false;$('rules').open=false;
 show();$('results').scrollIntoView({block:'nearest'})
}
action('run',()=>run());
$('filter').onchange=$('search').oninput=()=>{start=0;show()};
action('before',()=>{start-=30;show()});action('after',()=>{start+=30;show()});
$('rows').onclick=e=>{
 const i=e.target.dataset.fix??e.target.dataset.undo;if(i===undefined)return;
 const next={...overrides},r=outcome.rows[i],undo=e.target.dataset.undo!==undefined;
 if(undo)delete next[i];else next[i]=r.suggestion;
 run(next,'答案 '+(r.index+1)+(undo?' 撤销更正':' 引用从 '+rowName(r.source)+' 改为 '+rowName(r.suggestion))).catch(problem)
};
