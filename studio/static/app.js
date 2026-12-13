'use strict';
const $=id=>document.getElementById(id);
const paths={
 file:'M5 3h9l5 5v13H5z M14 3v6h5M9 13h6m-6 4h4',
 refresh:'M3 11a9 9 0 1 1 2 7 M3 4v7h7',
 upload:'M12 16V3m-5 5 5-5 5 5M4 15v5h16v-5',download:'M12 3v13m-5-5 5 5 5-5M4 15v5h16v-5',
 plus:'M5 12h14M12 5v14',minus:'M5 12h14',left:'m15 5-7 7 7 7',right:'m9 5 7 7-7 7',
 up:'m5 15 7-7 7 7',down:'m5 9 7 7 7-7',fit:'M8 4H4v5m12-5h4v5M4 15v5h4m8 0h4v-5M8 12h8',
 search:'M17 10a7 7 0 1 1-14 0 7 7 0 1 1 14 0M15 15l6 6',close:'m6 6 12 12M18 6 6 18',
 verify:'m12 2 8 3v6c0 5-4 9-8 11-4-2-8-6-8-11V5zM8 12l3 3 5-6',
 history:'M3 11a9 9 0 1 1 2 7 M3 5v6h6M12 7v5l3 2',folder:'M3 6h6l2 2h10v12H3zM12 17v-6m-3 2 3-3 3 3',
 good:'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0M7 12l3 3 6-6',
 warn:'M12 3 2 21h20zM12 10v4m0 3v.5',pin:'M12 22S4 15 4 10a8 8 0 1 1 16 0c0 5-8 12-8 12zM15 10a3 3 0 1 1-6 0 3 3 0 1 1 6 0',
 rate:'M3 13h5l3-9 3 16 3-9h4',light:'M17 12a5 5 0 1 1-10 0 5 5 0 1 1 10 0M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1 1m12 12 1 1M5 19l1-1M18 6l1-1',
 donor_added:'M8 3h8m-6 0v7l-6 9q-1 2 2 2h12q3 0 2-2l-6-9V3M8 14h8',
 edit:'m4 16 12-12 4 4-12 12-5 1zM13 7l4 4',
 arrow:'M3 12h17m-6-6 6 6-6 6',mark:'M4 9V4h5m6 0h5v5M4 15v5h5m6 0h5v-5M9 12h6m-3-3v6'
};
const icon=k=>`<svg viewBox="0 0 24 24" aria-hidden="true"><path d="${paths[k]}"/></svg>`;
document.querySelectorAll('[data-icon]').forEach(e=>e.insertAdjacentHTML('afterbegin',icon(e.dataset.icon)));
const esc=x=>String(x??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const label={rate:'产氢速率',light:'光源',donor_added:'外加牺牲剂'};
const units={'umol/g/h':'μmol·g⁻¹·h⁻¹','mmol/g/h':'mmol·g⁻¹·h⁻¹','mol/g/h':'mol·g⁻¹·h⁻¹','umol/h':'μmol·h⁻¹','mmol/h':'mmol·h⁻¹','mol/h':'mol·h⁻¹'};
const modes={same:'同组核验',mixed:'跨组误拼',gap:'缺项补查'};
let work, row, mode='same', other, target=false, result, budget=0, rateEdit=false, submitted, tab='check', runs=[], busy=false;
let doc=0,page=1,zoom=1,anchor,focusKey='rate',hits=[],hi=0,editing,marking,point,timer,loadId=0,addSI=false;
const panel=$('panel'),view=$('view'),sheet=$('sheet');
function toast(t){$('toast').textContent=t;$('toast').hidden=false;clearTimeout(timer);timer=setTimeout(()=>$('toast').hidden=true,3900)}
async function api(path,body={},file){
  const res=await fetch(`/api/${path}?id=${work?.id||''}`,{method:'POST',headers:{'X-Workspace':'local','X-Pdf-Name':file?encodeURIComponent(file.name):''},body:file||JSON.stringify(body)});
  const out=await res.json();
  if(!res.ok)throw Error(out.error);
  return out
}
async function job(message,fn){
 if(busy)return;
 busy=true;$('working').textContent=message;$('busy').hidden=false;
 try{await fn()}catch(e){toast(e.message);if(!work){$('nopaper').textContent='选择本机 PDF 开始核验';draw()}}
 finally{busy=false;$('busy').hidden=true}
}
function on(id,fn){if($(id))$(id).onclick=fn}
function pageTag(a){return a?`${a.doc?'SI '+a.doc+' · ':''}第 ${a.page} 页`:'未定位'}
function tag(r){return r.origin==='reviewed'?'示例已核':r.origin==='auto'?'自动候选':r.origin==='draft'?'回读待核':'人工已核'}
function exp(r){return r.experiment.replace(/^table4-entry(\d+)$/,'表 4 · 第 $1 行').replace(/^Table (\d+) \/ page (\d+) \/ row (\d+)/,'表 $1 · 第 $3 行').replace(/ \/ flow$/,' · 流动式').replace(/ \/ batch$/,' · 批式')}
function options(rows,id){return rows.map(r=>`<option value="${esc(r.id)}" ${r.id===id?'selected':''}>${esc(exp(r))}　${esc(r.rate??'—')}　· ${tag(r)}</option>`).join('')}
function resize(){
 if(!work)return;
 const [w,h]=work.docs[doc].sizes[page-1];
 const width=(view.clientWidth-36)*zoom;
 sheet.style.width=width+'px';sheet.style.height=width*h/w+'px';
 $('percent').textContent=Math.round(zoom*100)+'%';
}
new ResizeObserver(resize).observe(view);
function adjust(delta){
 const centerY=(view.scrollTop+view.clientHeight/2)/sheet.clientHeight;
 zoom=delta?Math.min(3,Math.max(.6,zoom+delta)):1;resize();
 if(anchor)center();else view.scrollTop=centerY*sheet.clientHeight-view.clientHeight/2
}
function center(){
 if(!anchor)return;
 const [x,y,r,b]=anchor.box,[w,h]=work.docs[doc].sizes[page-1];
 view.scrollTop=sheet.offsetTop+sheet.clientHeight*(y+b)/(2*h)-view.clientHeight*.5;
 view.scrollLeft=sheet.offsetLeft+sheet.clientWidth*(x+r)/(2*w)-view.clientWidth*.5
}
function rect(e,box,pad=0){
 const [x,y,r,b]=box,[w,h]=work.docs[doc].sizes[page-1];
 Object.assign(e.style,{left:(x-pad)/w*100+'%',top:(y-pad)/h*100+'%',width:(r-x+pad*2)/w*100+'%',height:(b-y+pad*2)/h*100+'%'})
}
function showPage(d,p,a=null,key=''){
 if(!work)return;
 doc=d;const source=work.docs[doc];page=Math.max(1,Math.min(source.count,p||1));anchor=a;focusKey=key;
 $('title').textContent=source.name;$('title').title=source.name;
 $('meta').textContent=`${doc?'补充材料':'论文正文'} · ${source.count} 页  /  ${source.words?'可检索文本':'无文本层 · 仅可浏览'}  /  ${source.sha.slice(0,8)}`;
 $('docs').value=doc;$('total').textContent='/ '+source.count;$('page').value=page;$('page').max=source.count;
 $('prev').disabled=page===1;$('next').disabled=page===source.count;
 $('provenance').textContent=source.words?'PDF 原页':'请先对扫描件做 OCR';
 $('position').textContent=anchor?`${label[key]||'搜索结果'} · ${pageTag(anchor)}${key&&row?' · '+exp(key==='rate'&&mode==='mixed'&&other?other:row):''}`:'第 '+page+' 页';
 $('nopaper').hidden=true;sheet.hidden=false;
 const src=`/api/page?id=${work.id}&doc=${doc}&p=${page}`,num=++loadId;
 $('paper').onerror=()=>{if(num===loadId)toast('此页渲染失败，请换页重试')};
 $('paper').src=src;resize();
 $('marks').replaceChildren();
 if(anchor){
  if(key==='rate'&&row&&/table/i.test(row.experiment)){
   const [x,y,r,b]=anchor.box,w=source.sizes[page-1][0];
   const line=document.createElement('div');line.className='highlight line';
   rect(line,[w*.065,y-1,w*.94,b+1]);$('marks').append(line)
  }
  const e=document.createElement('div');e.className='highlight focus';rect(e,anchor.box,2);$('marks').append(e);center()
 }else{view.scrollTop=0;view.scrollLeft=0}
 document.querySelectorAll('.fact').forEach(e=>e.classList.toggle('chosen',e.dataset.field===focusKey))
}
function jump(a,k){
 if(!a)return;
 showPage(a.doc,a.page,a,k);
 if(matchMedia('(max-width:800px)').matches)$('view').scrollIntoView({block:'center'})
}
function documentList(){
 $('docs').innerHTML=work.docs.map((d,i)=>`<option value="${i}">${i?'补充材料 '+i:'论文正文'}</option>`).join('');
 $('docs').value=doc;
 $('save').disabled=$('restore').disabled=false
}
function resetRow(value){
 row=value;mode='same';target=false;budget=0;rateEdit=false;submitted=null;result=null;
 other=work?.rows.find(r=>r.confirmed&&r.id!==row?.id);
 if(row?.anchors.rate)jump(row.anchors.rate,'rate');else if(work)showPage(doc,1);
 draw()
}
function clearSearch(){$('query').value='';hits=[];$('nHits').textContent='';$('search').hidden=true}
async function loadDoc(path,file){
 await job(path==='si'?'正在索引补充材料…':'正在提取文字与证据坐标…',async()=>{
  const next=await api(path,{},file);
  work=next;clearSearch();documentList();$('toast').hidden=true;
  if(path==='si'){
    showPage(work.docs.length-1,1);draw();toast('补充材料已载入，请人工核对关联。');return
  }
  runs=[];doc=0;zoom=1;tab='check';stopMark();editing=null;resetRow(work.rows[0]);
  if(work.demo)await check();
  else if(!work.docs[0].words)toast('没有可搜索文字，请对扫描件做 OCR 后重新导入。')
 })
}
function openDoc(si){addSI=si;$('file').value='';$('file').click()}
on('import',()=>openDoc(false));on('add',()=>openDoc(true));on('demo',()=>loadDoc('demo'));
$('file').onchange=()=>{const f=$('file').files[0];if(f)loadDoc(addSI?'si':'upload',f)};
on('save',()=>{if(work)location.href='/api/export?id='+work.id});
on('restore',()=>{$('json').value='';$('json').click()});
$('json').onchange=()=>job('正在核对文档摘要…',async()=>{
 const f=$('json').files[0];if(!f)return;
 const data=JSON.parse(await f.text());
 const restored=await api('restore',data);
 work=restored.workspace;editing=null;stopMark();
 if(restored.count)resetRow(work.rows.at(-restored.count));
 const archived=restored.history.reverse().map(r=>({...r,archived:true}));
 runs=[...archived,...runs.filter(r=>!r.archived)].slice(0,30);
 tab='history';draw();panel.scrollTop=0;
 toast(`文档摘要匹配，已回读 ${archived.length} 次历史核验和 ${restored.count} 条待核草稿。`)
});
$('docs').onchange=e=>showPage(Number(e.target.value),1);
$('page').onchange=e=>showPage(doc,Math.trunc(Number(e.target.value)));
$('page').onkeydown=e=>{if(e.key==='Enter')e.target.blur()};
on('prev',()=>showPage(doc,page-1));on('next',()=>showPage(doc,page+1));
on('minus',()=>adjust(-.2));on('plus',()=>adjust(.2));on('percent',()=>adjust(0));on('fit',()=>adjust(0));
on('find',()=>{$('search').hidden=false;$('query').focus()});on('closeSearch',clearSearch);
function moveHit(n){
 if(!hits.length)return;
 hi=(hi+n+hits.length)%hits.length;$('nHits').textContent=(hi+1)+' / '+hits.length;jump(hits[hi],'')
}
async function search(){
 if(!work||!$('query').value.trim())return;
 hits=await api('search',{query:$('query').value});hi=0;
 if(hits.length)moveHit(0);else{$('nHits').textContent='未找到';showPage(doc,page)}
}
$('query').onkeydown=e=>{if(e.key==='Enter')search().catch(e=>toast(e.message));if(e.key==='Escape')clearSearch()};
$('query').oninput=()=>{hits=[];$('nHits').textContent=''};
on('nextHit',()=>hits.length?moveHit(1):search().catch(e=>toast(e.message)));on('backHit',()=>moveHit(-1));
document.addEventListener('keydown',e=>{
 if((e.ctrlKey||e.metaKey)&&e.key==='f'){e.preventDefault();$('find').click()}
 if(e.key==='Escape'&&marking)stopMark()
});
function fact(k,r,html,placeholder=false){
 const a=r.anchors[k];
 return `<div class="fact ${focusKey===k?'chosen':''}" data-field="${k}"><div class="symbol">${icon(k)}</div>
 <div class="value"><small>${label[k]}</small><b>${html}</b></div>
 ${k==='rate'&&mode==='same'&&row.confirmed?`<button class="icon" id="pen" title="编辑提交值" aria-label="编辑提交值">${icon('edit')}</button>`:''}
 ${a&&!placeholder?`<button class="pin" id="pin-${k}">${icon('pin')}${pageTag(a)}</button>`:''}</div>`
}
const lightName=v=>v==='solar simulator, AM 1.5 filter'?'太阳光模拟器 · AM 1.5 滤光片':v;
function report(){
 if(!row.confirmed)return `<div class="verdict warn"><h3 class="row">${icon('warn')}待人工确认</h3><p>${!row.unit?'未确认速率单位，请核对原页表头。':''}确认实验归属与字段后，才能提交核验。</p></div>`;
 if(!result)return `<div class="verdict info"><h3>待核验</h3><p>${mode==='gap'?'暂时移除光源依据，比较不同补查预算下的结果。':mode==='mixed'?'使用另一实验的速率，检查其余条件能否支持该值。':'已选择实验记录。核对各项依据后提交。'}</p></div>`;
 const d=result.decision,status=d.status,ok=status==='COMPLETE';
 const verified=d.claims.find(c=>c.field==='rate');
 const details=ok?`${exp(row)} 的三项证据属于同一组。核验速率为 ${verified.normalized_value} ${units[verified.unit]||verified.unit}。`:
 status==='OUTPUT_MISMATCH'?`提交值与引用原值 ${row.rate} 不一致，无法通过回放。`:
 status==='REVIEW'?'同一实验中存在未解决的冲突，请复查原始资料。':
 mode==='mixed'?`速率来自${exp(other)}，其余条件来自${exp(row)}，不能组合成同一条结论。`:
 row.donor_added===null?'缺少明确的牺牲剂条件，未知不能当作未添加。':
 row.donor_added!==target?'实验中的牺牲剂条件与任务要求不一致。':
 mode==='gap'&&budget===0?'缺少光源依据，当前预算为 0 次。切换到 1 次后重新补查。':
 '缺少可核对的光源或有效记录，请补充标注。';
 const title=({COMPLETE:'核验通过',OUTPUT_MISMATCH:'提交值不匹配',REVIEW:'需要复核',INCOMPLETE:mode==='mixed'?'拦截跨组误拼':'证据不足'})[status]||'运行异常';
 return `<div class="verdict ${ok?'':mode==='mixed'||status==='OUTPUT_MISMATCH'?'error':'warn'}" role="status"><div class="between"><h3 class="row">${icon(ok?'good':'warn')}${title}</h3><span class="tag">${esc(status)}</span></div><p>${esc(details)}</p></div>`
}
async function check(){
 const params={rid:row.id,mode,budget:mode==='gap'?budget:0,other:other?.id||null,rate:rateEdit?submitted:null,donor:target};
 result=await api('check',params);
 runs=[{...result,caption:exp(row)},...runs].slice(0,30);
 if(result.opened.length)jump(result.opened[0],'light');
 draw()
}
function draw(){
 $('count').textContent=runs.length;
 $('showCheck').classList.toggle('active',tab==='check');$('showTrace').classList.toggle('active',tab==='history');
 $('capture').classList.toggle('active',tab==='capture');
 for(const id of ['add','save','restore','find','prev','next','docs','page','fit','minus','plus','percent']){
   if(!work)$(id).disabled=true;else if(id!=='prev'&&id!=='next')$(id).disabled=false
 }
 if(!work){panel.innerHTML='<div class="empty">打开示例论文，或导入带文字层的 PDF。</div>';return}
 if(tab==='capture'){drawCapture();return}
 if(tab==='history'){historyPanel();return}
 if(editing){editor();return}
 if(!row){
  panel.innerHTML=`<h2>未识别到可用实验表</h2><div class="help">${work.docs[0].words?'可搜索数字，框选原文建立一条实验记录。当前支持带编号的产氢实验表和部分双列对照表。':'未检测到文本层。请先完成 OCR，再导入带文字的 PDF。'}</div><button class="primary full" id="new" ${!work.docs.some(d=>d.words)?'disabled':''}>${icon('plus')}新建实验记录</button>`;
  on('new',()=>startEdit());return
 }
 const ready=work.rows.filter(r=>r.confirmed&&r.id!==row.id);
 const src=mode==='mixed'?other:row,missing=mode==='gap'&&!result?.opened.length;
 const value=rateEdit?`<input id="submitted" aria-label="候选提交值" value="${esc(submitted)}" style="max-width:100px" inputmode="decimal">`:`<span class="big">${esc(src.rate??'—')}</span>`;
 panel.innerHTML=`<div>
  <div class="between"><h2>实验记录</h2><div class="row"><button class="textbtn" id="new">${icon('plus')}新建</button>${row.origin!=='reviewed'?'<button class="textbtn" id="edit">编辑</button>':''}</div></div>
  <div class="selectrow"><select id="records" aria-label="实验记录">${options(work.rows,row.id)}</select></div>
  <small class="clip" title="${esc(row.sample)}" style="margin-top:6px">${esc(row.sample)} · ${tag(row)}</small>
 </div>
 ${row.confirmed?`<div class="segment">${Object.entries(modes).map(([m,t])=>`<button data-mode="${m}" class="${mode===m?'active':''}" ${m==='mixed'&&!other?'disabled title="需要两条已核记录"':''}>${t}</button>`).join('')}</div>`:''}
 <div class="between filter"><span>任务条件</span><select id="target" aria-label="任务条件"><option value="0">无外加牺牲剂</option><option value="1" ${target?'selected':''}>有外加牺牲剂</option></select></div>
 ${mode==='mixed'?`<div class="between filter">速率取自<select id="other" aria-label="速率来源">${options(ready,other?.id)}</select></div>`:''}
 ${mode==='gap'?`<div class="between filter">补查预算<div class="segment"><button id="zero" class="${budget===0?'active':''}">0 次</button><button id="one" class="${budget===1?'active':''}">1 次</button></div></div>`:''}
 <div class="panelbox">
 ${fact('rate',src,`${value}<span class="unit">${esc(units[src.unit]||src.unit||'单位待核')}</span>`)}
 ${fact('light',row,missing?'待补查':esc(lightName(row.light)||'未知'),missing)}
 ${fact('donor_added',row,row.donor_added===null?'未知':row.donor_added?(row.origin==='reviewed'?'已添加 · 乙醇':'已添加'):'未添加')}
 </div>
 <div id="report">${report()}</div>
 <div id="actions"><div class="actionsLine"><span>${result?`补查 ${result.calls} 次　·　${result.cost} 费用单位`:'本地处理 · 不调用模型'}</span>
 ${result?'<button id="jumpTrace" class="textbtn">查看轨迹 '+icon('right')+'</button>':''}</div>
 <button class="primary full" id="verify">${icon(row.confirmed?'verify':'edit')}${row.confirmed?(mode==='gap'?'执行补查':result?'重新核验':'开始核验'):'核对并标注'}</button></div>`;
 on('new',()=>startEdit());on('edit',()=>startEdit(row));on('jumpTrace',()=>switchTab('history'));
 $('records').onchange=e=>resetRow(work.rows.find(r=>r.id===e.target.value));
 $('target').onchange=e=>{target=e.target.value==='1';result=null;draw()};
 for(const b of panel.querySelectorAll('[data-mode]'))b.onclick=()=>{
  mode=b.dataset.mode;result=null;rateEdit=false;submitted=null;budget=0;
  jump((mode==='mixed'?other:row).anchors.rate,'rate');draw()
 };
 if($('other'))$('other').onchange=e=>{other=ready.find(r=>r.id===e.target.value);result=null;jump(other.anchors.rate,'rate');draw()};
 for(const [i,k] of ['zero','one'].entries())on(k,()=>{budget=i;result=null;draw()});
 for(const k of Object.keys(label))on('pin-'+k,()=>jump((k==='rate'?src:row).anchors[k],k));
 on('pen',()=>{rateEdit=!rateEdit;submitted=rateEdit?row.rate:null;result=null;draw();$('submitted')?.select()});
 if($('submitted'))$('submitted').oninput=e=>{submitted=e.target.value;result=null;$('report').innerHTML=report()};
 on('verify',()=>{if(!row.confirmed)startEdit(row);else job('正在回放证据…',check)})
}

function switchTab(name){
 tab=name;stopMark();draw();panel.scrollTop=0
}
on('showCheck',()=>switchTab('check'));on('showTrace',()=>switchTab('history'));
function historyPanel(){
 panel.innerHTML=`<div class="between"><h2>运行轨迹</h2><button class="textbtn" id="return">${icon('left')}回到核验</button></div><div class="note">最近 30 次本地核验，只统计补查已读取的证据。费用单位为模拟计数。</div>
 ${!runs.length?'<div class="empty">还没有轨迹。选择已确认记录并开始核验。</div>':''}`+
 runs.map((r,i)=>`<article class="run">
 ${r.archived?'<p class="help">历史记录 · 仅供回读，需重新核验</p>':''}
 <div class="between"><span class="title">${esc(modes[r.mode])} · ${esc(r.caption)}</span><span class="tag">${esc(r.decision.status)}</span></div>
 <p>调用 ${r.calls} / ${r.budget}　·　费用 ${r.cost}　·　${r.elapsed} ms</p>
 <ul>${r.events.map(e=>{switch(e.event){
 case 'initial':return '<li>读取 '+e.candidate.evidence.map(v=>label[v.field]).join('、')+'</li>';
 case 'observation':return `<li>检查证据　${esc(e.decision.status)}</li>`;
 case 'reserve':return `<li>预留 ${e.action.upper_cost} 单位，剩余 ${e.remaining_calls} 次</li>`;
 case 'tool_result':return '<li>读取光源记录　'+esc(e.status)+'</li>';
 default:return ''
 }}).join('')}</ul>
 <div class="row">${[...Object.values(r.initial),...r.opened].map((a,j)=>`<button class="pin" data-i="${i}" data-j="${j}">${esc(label[a.field])} · ${esc(pageTag(a))}</button>`).join('')}</div>
 <details><summary>查看判断依据与原始回执</summary><pre>${esc(JSON.stringify(r,null,2))}</pre></details></article>`).join('');
 on('return',()=>switchTab('check'));
 for(const b of panel.querySelectorAll('[data-i]'))b.onclick=()=>{
  const r=runs[b.dataset.i],a=[...Object.values(r.initial),...r.opened][b.dataset.j];jump(a,'')
 }
}
function startEdit(source){
 editing=source?structuredClone(source):{sample:'',experiment:'',rate:'',unit:null,light:'',donor_added:null,anchors:{}};
 editing.unit=editing.unit||'';editing.donor_added=editing.donor_added??null;
 draw();panel.scrollTop=0
}
function stopMark(){
 marking=null;point=null;sheet.classList.remove('marking');$('instruction').hidden=true;$('selection').hidden=true
}
function editor(){
 const r=editing;
 const mark=k=>`<button type="button" id="mark-${k}">${icon('mark')}${r.anchors[k]?'重选':'框选'}</button>`;
 const note=k=>r.anchors[k]?`<button type="button" class="textbtn" id="loc-${k}">${icon('pin')}${pageTag(r.anchors[k])} · 查看${label[k]}</button>`:'<small>请在原页框选</small>';
 panel.innerHTML=`<div class="between"><h2>${r.id?'核对实验归属':'新建实验记录'}</h2><button id="cancel" class="textbtn">取消</button></div>
 <div class="help">请对照原页确认条件与行列。${!r.unit?'单位必须从原始表头核实，注意区分 μmol 与 mmol。':''}不确定的条件请留空。选取补充材料时，请先确认论文版本和实验对应关系。</div>
 <form class="editor" id="editForm">
 <label class="formfield">样品<input id="sample" required maxlength="240" value="${esc(r.sample)}" placeholder="材料或样品名称"></label>
 <label class="formfield">实验标识<input id="experiment" required maxlength="240" value="${esc(r.experiment)}" placeholder="例如 表 2 · 第 3 行"></label>
 <div class="formfield">产氢速率与单位<div class="row"><input id="rate" required aria-label="速率" value="${esc(r.rate)}" placeholder="十进制数">
 <select id="unit" required aria-label="速率单位"><option value="">确认单位</option>${Object.entries(units).map(([k,t])=>`<option value="${k}" ${k===r.unit?'selected':''}>${t}</option>`).join('')}</select>${mark('rate')}</div><div>${note('rate')}</div></div>
 <div class="formfield">光源<div class="row"><input id="light" aria-label="光源" value="${esc(r.light)}" placeholder="未知时留空">${mark('light')}</div><div>${note('light')}</div></div>
 <div class="formfield">外加牺牲剂<div class="row"><select id="donor_added" style="max-width:100%" aria-label="外加牺牲剂">
 <option value="">未知</option><option value="0" ${r.donor_added===false?'selected':''}>明确未添加</option><option value="1" ${r.donor_added===true?'selected':''}>已添加</option></select>${mark('donor_added')}</div><div>${note('donor_added')}</div></div>
 <label class="row"><input type="checkbox" id="agree" required style="width:16px;height:16px">我已核实所填单位、来源与实验归属</label>
 <button class="primary full" type="submit">${icon('good')}确认并保存</button></form>`;
 on('cancel',()=>{editing=null;stopMark();draw()});
 for(const k of ['sample','experiment','rate','unit','light','donor_added'])$(k).oninput=e=>{
  const val=e.target.value;r[k]=k==='donor_added'?(val===''?null:val==='1'):val;
  $('agree').checked=false
 };
 for(const k in label){
  on('loc-'+k,()=>{stopMark();jump(r.anchors[k],k)});
  on('mark-'+k,()=>{
   stopMark();marking=k;$('instruction').textContent=`拖框标注「${label[k]}」，可翻页或切换材料。按 Esc 退出。`;$('instruction').hidden=false;
   sheet.classList.add('marking');if(matchMedia('(max-width:800px)').matches)view.scrollIntoView({block:'center'})
  })
 }
 $('editForm').onsubmit=e=>{
  e.preventDefault();job('正在核对原文位置…',async()=>{
   let data=await api('confirm',{...r,light:r.light?.trim()||null});
   const condition=target;
   work=data.workspace;editing=null;stopMark();resetRow(work.rows.find(t=>t.id===data.selected));
   target=condition;draw();
   toast('已保存人工确认记录。请选择任务条件并开始核验。')
  })
 }
}
function coord(e){
 const bounds=sheet.getBoundingClientRect(),[w,h]=work.docs[doc].sizes[page-1];
 return [Math.min(w,Math.max(0,e.clientX-bounds.left)*w/bounds.width),
         Math.min(h,Math.max(0,e.clientY-bounds.top)*h/bounds.height)]
}
function pickBox(e){
 const [x,y]=coord(e),[a,b]=point;
 return [Math.min(x,a),Math.min(y,b),Math.max(x,a),Math.max(y,b)]
}
sheet.onpointerdown=e=>{
 if(!marking)return;
 e.preventDefault();sheet.setPointerCapture(e.pointerId);point=coord(e);
};
sheet.onpointermove=e=>{
 if(!point)return;
 $('selection').hidden=false;rect($('selection'),pickBox(e))
};
sheet.onpointercancel=stopMark;
sheet.onpointerup=e=>{
 if(!point)return;
 const k=marking,box=pickBox(e),a={doc,page,box};
 stopMark();
 job('正在读取标注…',async()=>{
   const s=(await api('snippet',a)).text;
   if(tab==='capture'){acceptClip(k,a,s);return}
   if(!editing)return;
   editing.anchors[k]=a;
   if(k==='rate')editing.rate=s.replace(/,/g,'').match(/\d+(?:\.\d+)?/)?.[0]||'';
   if(k==='light')editing.light=s.slice(0,200);
   if(k==='donor_added')editing.donor_added=null;
   editor();jump(a,k);toast('已框选 · '+s.slice(0,66));
   if(matchMedia('(max-width:800px)').matches)panel.scrollIntoView({block:'start'})
 })
};
draw();
fetch('/api/ready').then(r=>r.json()).then(data=>{
 if(data.demo)loadDoc('demo');else $('nopaper').textContent='导入论文 PDF，或先运行 python -m studio.samples 下载示例。'
}).catch(()=>{$('nopaper').textContent='服务连接失败，请检查本地服务。'})
