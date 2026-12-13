const by=id=>document.getElementById(id);
function demo(n){
 by('example').className=['','bad','ok'][n];by('version').textContent=n===2?'v1':'v2';
 by('loc').textContent='原始记录　/　'+(n===2?'R1':'R2');by('ref').textContent=n===2?'[R1]':'[R2]';
 by('response').textContent=['对照模型、版本和准确率，看看这条引用是否成立。','引用错误　两个版本都是 91%，但 R2 来自 v2。应核对 R1 的 v1。','核验通过　R1 的模型、版本与准确率均一致。'][n];
 by('test').hidden=n===2;by('reset').hidden=n===0;by('test').textContent=n?'修正引用并复核':'核验';
 by('test').onclick=()=>demo(n+1)
}
demo(0);by('reset').onclick=()=>demo(0);by('try').onclick=()=>{demo(1);by('example').scrollIntoView({block:'nearest'});by('test').focus({preventScroll:true})};
fetch('/templates.json').then(r=>r.json()).then(list=>list.forEach((t,i)=>{
 const a=document.createElement('a');a.href='/workspace#template-'+i;a.innerHTML='<b>'+t.name+'</b><small>'+t.goal+'</small>';by('templates').append(a)
}));