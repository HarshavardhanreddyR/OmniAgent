'use strict';
const clipNames=['对象','条件','指标（含单位）','原文值'];
let clipWork,clips=[],draft=[];
on('capture',()=>switchTab('capture'));
function acceptClip(k,a,s){
 draft[k]={a,s};drawCapture();jump(a);
 if(matchMedia('(max-width:800px)').matches)panel.scrollIntoView({block:'start'})
}
function drawCapture(){
 if(clipWork!==work.id){clipWork=work.id;clips=[];draft=[]}
 panel.innerHTML=`<h2>通用 PDF 摘录</h2><div class="help">适用于任意领域的文字层 PDF。分别框住对象、条件、指标和原值。请人工确认四处来自同一条记录。选择完整值，保留单位和限定词。</div>
 ${clipNames.map((name,i)=>`<div class="between cliprow"><div><small>${name}</small><p>${esc(draft[i]?.s||'待选取')}</p></div>${draft[i]?`<button id="see${i}" class="quiet">${pageTag(draft[i].a)}</button>`:''}<button id="clip${i}">框选</button></div>`).join('')}
 <button id="append" class="full" ${clipNames.every((_,i)=>draft[i])?'':'disabled'}>确认归属并添加记录</button>
 <div id="clips">${clips.map((r,i)=>`<div class="between cliprow"><span>R${i+1}　${esc(r.map(x=>x.s).join(' · '))}</span><button data-remove="${i}">移除</button></div>`).join('')}</div>
 <button class="primary full" id="transfer" ${clips.length?'':'disabled'}>生成核验表 · ${clips.length} 条</button>
 <small>建议加入两条不同条件的记录。生成后在新页面核验，按表格的“导出记录”保存引证。此处摘录不写入产氢核验的导出文件。</small>`;
 clipNames.forEach((name,i)=>{
  on('clip'+i,()=>{
    stopMark();marking=''+i;$('instruction').textContent='拖框选择「'+name+'」，按 Esc 取消。';$('instruction').hidden=false;
    sheet.classList.add('marking');view.scrollIntoView({block:'center'})
  });
  on('see'+i,()=>jump(draft[i].a))
 });
 on('append',()=>{stopMark();clips.push(draft);draft=[];drawCapture()});
 on('clips',e=>{if(e.target.dataset.remove!==undefined){clips.splice(Number(e.target.dataset.remove),1);drawCapture()}});
 on('transfer',()=>job('正在回读原文…',async()=>{
   const t=await api('table/capture',clips.map(r=>r.map(c=>c.a)));
   $('transfer').outerHTML=`<a id="openTable" class="back" href="/studio?table=${t.id}" target="_blank">打开核验表 · ${t.rows.length} 条 ↗</a>`
 }))
}
