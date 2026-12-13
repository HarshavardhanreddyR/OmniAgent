(()=>{
const personal=localStorage.oaVisual==='personal',dev=localStorage.oaDev==='yes';
document.body.classList.toggle('personal',personal);document.body.classList.toggle('developer',dev);
const nav=document.createElement('div');nav.className='oaNav';
nav.innerHTML='<a href="/" class="oaBrand"><img width="28" height="28" alt="" src="/mark.svg">OmniAgent</a><button type="button" class="oaMenu" aria-expanded="false">菜单</button><nav><a href="/workspace#dashboard">工作台</a><a href="/workspace#check">核验</a><a href="/workspace#library">证据库</a><a href="/workspace#reports">报告</a><a href="/workspace#integrate">集成中心</a></nav><a class="oaSettings" href="/workspace#settings">'+(dev?'开发者':'普通模式')+' · 设置</a>';
document.body.prepend(nav);
nav.querySelector('button').onclick=e=>e.target.setAttribute('aria-expanded',nav.classList.toggle('show'));
nav.onclick=e=>{if(e.target.closest('a')){nav.classList.remove('show');nav.querySelector('button').setAttribute('aria-expanded','false')}};
function route(){for(const a of nav.querySelectorAll('nav a'))a.classList.toggle('current',location.href===a.href)}
route();addEventListener('hashchange',route);
fetch('/api/ready').then(r=>r.json()).then(d=>{if(d.version!=='0.6.0'){const alert=document.createElement('div');alert.className='oaMismatch';alert.textContent='当前服务为 '+d.version+'，页面需要 0.6.0。请用最新版启动工作台.cmd 重新进入。';nav.after(alert)}}).catch(()=>{});
})();