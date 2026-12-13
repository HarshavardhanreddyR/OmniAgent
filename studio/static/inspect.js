'use strict';
const q=s=>document.querySelector(s);
const esc=x=>String(x??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
let rows=[],filter='all',selected;
const accepted=r=>r.final.status==='RECORDED';
const tests={
 all:['全部',()=>true],delta:['判定变化',r=>r.prior&&r.prior.allowed!==accepted(r)],
 skip:['未调用工具',r=>!r.prior],review:['待复核',r=>!accepted(r)],ok:['已记录',accepted]
};
const names=['原始记录一致','调整报告顺序','等值小数','提交前修正引用','同值错版本','同值错对象','同值错条件','两条引用互换','数值错误','单位不符','小数精度变化','第二项数值改写','未填写引用','缺少必要条件','原表单位缺失','引用超出范围','同组数值冲突','同组单位冲突','第二项有冲突','同组另有反证','漏掉预期项','重复提交一项','核验后改了引用','记录后中断并重试'];
const family=r=>r.family==='api'?'API 延迟':'模型评测';
const name=r=>names[rows.indexOf(r)%24];
function grid(items){
 if(!items?.length)return '<small>没有调用工具</small>';
 const fields=Object.keys(items[0]);
 return `<div class="scroll"><table><thead><tr><th>记录</th>${fields.map(f=>'<th>'+esc(f)+'</th>').join('')}</tr></thead><tbody>${items.map((r,i)=>`<tr><td>R${i+1}</td>${fields.map(k=>'<td>'+esc(r[k]||'缺失')+'</td>').join('')}</tr>`).join('')}</tbody></table></div>`
}
function render(){
 const group=rows.filter(r=>!q('#family').value||r.family===q('#family').value);
 const list=group.filter(tests[filter][1]);
 if(!list.includes(selected))selected=list[0];
 q('#filters').innerHTML=Object.entries(tests).map(([k,[label,keep]])=>`<button data-id="${k}" class="${k===filter?'active':''}" aria-pressed="${k===filter}">${label} ${group.filter(keep).length}</button>`).join('');
 q('aside').innerHTML=list.map(r=>`<button class="${r===selected?'active':''}" data-row="${rows.indexOf(r)}"><b>${name(r)}</b><i class="${accepted(r)?'ok':''}">${accepted(r)?'已记录':'待复核'}</i><small>${family(r)} · ${esc(r.final.code)}</small></button>`).join('');
 const r=selected, pass=accepted(r);
 const explanation={
 MISSING_ITEM:'报告漏掉了宿主要求的记录。只核对已提交的行无法发现这一点。',
 DUPLICATE_ITEM:'同一预期项重复出现，整份报告转入人工复核。',
 CLAIM_KEY_MISSING:'有一项缺少构建版本或模型版本，无法确定归属。',
 MATCH:r.retry?'首次写入后模拟回执丢失。重试识别为同一任务，本地账本只保留一条。':r.prior&&!r.prior.allowed?'草稿引用有误，最终提交已更正。两项都匹配，整份报告通过。':'两项均有对应原始记录，所有预期条件都已覆盖。'
 };
 const why=explanation[r.final.code]||r.issues.map(e=>'第 '+(e.index+1)+' 项 · '+e.reason).join(' ')||r.final.code;
 const flow=[['工具检查',r.prior?r.prior.allowed?'通过':'未通过':'未调用',r.prior?.code||'—'],['宿主复核',pass?'通过':'未通过',r.final.code],['本地账本',pass?'已记录':'未写入',r.retry?'RECORDED → REPLAY':r.final.status]];
 const view=r.submitted.map((t,i)=>{
   const a=r.draft?.[i],ref=t.ref.replace(/^R/,''),s=r.source[Number(ref)-1];
   const wrong=r.issues.some(e=>e.index===i);
   return `<tr class="${wrong||r.final.code==='DUPLICATE_ITEM'&&i===2?'flag':''}"><td>${i+1}</td><td>${esc(r.keys.map(k=>t[k]||'缺失').join(' / '))}</td><td>${esc(a?.ref||'—')}</td><td>${esc(t.ref||'缺失')}</td><td>${s?esc(r.keys.map(k=>s[k]).join(' / ')):'未定位'}</td></tr>`
 }).join('');
 q('section').innerHTML=`<small>${family(r)} · ${esc(r.id)}</small><h2>${name(r)}</h2>
 <div class="flow">${flow.map(t=>`<div>${t[0]}<b>${t[1]}</b><code>${esc(t[2])}</code></div>`).join('')}</div>
 <pre id="phase" hidden></pre><div class="notice ${pass?'ok':''}">${esc(why)}</div>
 <h3>逐项对照 · 按提交顺序</h3><small>点击上方节点查看输入与输出。窄屏可左右滑动表格查看完整条件。</small><div class="scroll"><table><thead><tr><th>序号</th><th>提交条件</th><th>草稿引用</th><th>最终引用</th><th>引用行条件</th></tr></thead><tbody>${view}</tbody></table></div>
 <h3>原始证据</h3>${grid(r.source)}
 <details><summary>查看两次提交与完整判定</summary><pre>${esc(JSON.stringify(r,null,2))}</pre></details>`;
 for(const [i,node] of [...document.querySelectorAll('.flow>div')].entries()){
  node.tabIndex=0;node.setAttribute('role','button');
  node.onclick=()=>{q('#phase').hidden=false;q('#phase').textContent=JSON.stringify({input:[r.draft,r.submitted,r.final.output][i],output:[r.prior,r.final,r.retry||r.final.status][i],evidence:r.source,decision:flow[i][1]},null,2)};
  node.onkeydown=e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();node.click()}}
 }
 const active=q('aside .active');
 q('aside').scrollTop=active.offsetTop-q('aside').firstElementChild.offsetTop;
 q('#export').disabled=false
}
q('#filters').onclick=e=>{if(e.target.dataset.id){filter=e.target.dataset.id;render()}};
q('aside').onclick=e=>{const button=e.target.closest('button');if(button){selected=rows[+button.dataset.row];render()}};
q('#family').onchange=render;
q('#export').onclick=()=>{
 const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([JSON.stringify(selected,null,2)],{type:'application/json'}));
 a.download=selected.id+'.json';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),2000)
};
fetch('/traces.jsonl').then(r=>r.text()).then(t=>{
 rows=t.trim().split('\n').map(line=>JSON.parse(line));selected=rows.find(r=>r.id==='api-changed-after-check');
 q('#scope').textContent=`Deep Agents × LangGraph　/　${rows.length} 份构造报告 · 真实框架执行，模型按脚本返回。这里只回放本地判定。`;
 render()
}).catch(()=>{q('#scope').textContent='轨迹读取失败，请检查工作台文件是否齐全。'})

q('#sampleTrace').onclick=()=>{
 const a=document.createElement('a');a.download='steps.json';
 a.href=URL.createObjectURL(new Blob([JSON.stringify({steps:[{name:'核验草稿',input:'v1 R2',output:'待修正',evidence:'R2 v2',decision:'REVIEW'},{name:'最终提交',input:'v1 R1',output:'写入',evidence:'R1 v1',decision:'MATCH'}]},null,2)]));a.click();setTimeout(()=>URL.revokeObjectURL(a.href),3000)
};
q('#own').onchange=async e=>{
 const file=e.target.files[0];if(!file)return;
 q('#nodes').replaceChildren();q('#node').textContent='';
 try{
  if(file.size>8*1024**2)throw Error();
  const t=await file.text(),obj=/jsonl$/i.test(file.name)?t.trim().split(/\r?\n/).map(x=>JSON.parse(x)):JSON.parse(t);
  const steps=(Array.isArray(obj)?obj:[obj]).flatMap(x=>x.steps||(
    x.submitted&&x.final?[{name:'工具检查',input:x.draft,output:x.prior,evidence:x.source,decision:x.prior?.code},{name:'宿主复核',input:x.submitted,output:x.final,evidence:x.source,decision:x.final.code}]:[x]));
  if(!steps.length||steps.length>2000||steps.some(x=>!x||typeof x!=='object'||(!x.name&&!x.input&&!x.output)))throw Error();
  for(const [i,x] of steps.entries()){
   const b=document.createElement('button');b.textContent=(i+1)+' · '+(x.name||'步骤');
   b.onclick=()=>q('#node').textContent='导入的自述轨迹\n'+JSON.stringify(x,null,2);q('#nodes').append(b)
  }
  q('#nodes button').click()
 }catch{q('#node').textContent='无法读取，请用示例格式。最多 8 MiB、2,000 步。'}
};
