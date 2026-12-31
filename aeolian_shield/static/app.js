/* Aeolian Shield — Evacuation Intelligence console (vanilla SPA, hash-routed) */
'use strict';
const $=(s,r=document)=>r.querySelector(s), $$=(s,r=document)=>[...r.querySelectorAll(s)];
const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const fmt=n=>n==null||isNaN(n)?'—':Number(n).toLocaleString('en-GB');
const fmt1=n=>n==null||isNaN(n)?'—':Number(n).toFixed(1);
const pct=(v,d=0)=>v==null||isNaN(v)?'—':(Number(v)<=1.0001?Number(v)*100:Number(v)).toFixed(d)+'%';
const titleCase=s=>String(s||'').replace(/_/g,' ').replace(/\b\w/g,c=>c.toUpperCase());
const initials=n=>String(n||'?').trim().split(/\s+/).slice(0,2).map(w=>w[0]).join('').toUpperCase()||'?';
const reducedMotion=matchMedia('(prefers-reduced-motion: reduce)').matches;

const P={
 grid:'<rect x="3" y="3" width="7.5" height="7.5" rx="2"/><rect x="13.5" y="3" width="7.5" height="7.5" rx="2"/><rect x="3" y="13.5" width="7.5" height="7.5" rx="2"/><rect x="13.5" y="13.5" width="7.5" height="7.5" rx="2"/>',
 map:'<path d="M9 4 3 6v14l6-2 6 2 6-2V4l-6 2-6-2Z"/><path d="M9 4v14M15 6v14"/>',
 layers:'<path d="m12 3 9 5-9 5-9-5 9-5Z"/><path d="m3 13 9 5 9-5"/>',
 play:'<path d="M7 4.5v15l13-7.5-13-7.5Z" fill="currentColor" stroke="none"/>',
 pause:'<path d="M7 4h3.6v16H7zM13.4 4H17v16h-3.6z" fill="currentColor" stroke="none"/>',
 columns:'<path d="M5 20V10M12 20V4M19 20v-7"/>',
 code:'<path d="m8 7-5 5 5 5M16 7l5 5-5 5"/>',
 bell:'<path d="M18 9a6 6 0 1 0-12 0c0 6-2.5 7-2.5 7h17S18 15 18 9Z"/><path d="M10 20a2.2 2.2 0 0 0 4 0"/>',
 users:'<circle cx="9" cy="8" r="3.6"/><path d="M2.8 20c.7-3.4 3.1-5 6.2-5s5.5 1.6 6.2 5"/><path d="M16 4.7a3.6 3.6 0 0 1 0 6.6M17.8 15.3c2 .7 3.2 2.2 3.6 4.7"/>',
 gear:'<circle cx="12" cy="12" r="3.2"/><path d="M12 2.8v3M12 18.2v3M2.8 12h3M18.2 12h3M5.5 5.5l2.1 2.1M16.4 16.4l2.1 2.1M18.5 5.5l-2.1 2.1M7.6 16.4l-2.1 2.1"/>',
 logout:'<path d="M9 21H6a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h3M16 17l5-5-5-5M21 12H9"/>',
 plus:'<path d="M12 5v14M5 12h14"/>',
 refresh:'<path d="M20 12a8 8 0 1 1-2.3-5.6M20 3v4.5h-4.5"/>',
 download:'<path d="M12 3v12M6.5 10.5 12 16l5.5-5.5M4 20h16"/>',
 trash:'<path d="M4 7h16M9.5 7V4h5v3M6.5 7l1 13h9l1-13M10 11v6M14 11v6"/>',
 edit:'<path d="M16.8 3.8a2.3 2.3 0 0 1 3.4 3.4L8 19.4 3.5 20.5 4.6 16 16.8 3.8Z"/>',
 copy:'<rect x="9" y="9" width="11.5" height="11.5" rx="2.5"/><path d="M5.5 15H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h8a2 2 0 0 1 2 2v.5"/>',
 check:'<path d="m4.5 12.5 5 5L19.5 7"/>',
 x:'<path d="M6 6l12 12M18 6 6 18"/>',
 eye:'<path d="M2.5 12S6 5 12 5s9.5 7 9.5 7-3.5 7-9.5 7-9.5-7-9.5-7Z"/><circle cx="12" cy="12" r="3"/>',
 eyeOff:'<path d="M4 4l16 16M9.9 5.2A9.6 9.6 0 0 1 12 5c6 0 9.5 7 9.5 7a17 17 0 0 1-3 3.9M6 8A16.6 16.6 0 0 0 2.5 12S6 19 12 19c1.2 0 2.3-.3 3.3-.7"/>',
 wind:'<path d="M3 8h9.5a2.5 2.5 0 1 0-2.4-3.2M2 12.5h14.5a2.5 2.5 0 1 1-2.4 3.2M3 17h6"/>',
 alert:'<path d="M12 3.5 22 20H2L12 3.5Z"/><path d="M12 10v4.5M12 17.4v.1"/>',
 home:'<path d="m3.5 11 8.5-7.5L20.5 11M5.5 9.5V20h13V9.5"/>',
 anchor:'<circle cx="12" cy="5" r="2.4"/><path d="M12 7.4V21M5 13H2.5a9.5 9.5 0 0 0 19 0H19M5 13l-1.6-2.6M5 13l2.8-1M19 13l1.6-2.6M19 13l-2.8-1"/>',
 route:'<circle cx="6" cy="19" r="2.6"/><circle cx="18" cy="5" r="2.6"/><path d="M6 16.4V10a3 3 0 0 1 3-3h4.4" stroke-dasharray="3.4 3"/>',
 shield:'<path d="M12 3l7.5 2.7V11c0 5-3.2 8.4-7.5 10-4.3-1.6-7.5-5-7.5-10V5.7L12 3Z"/><path d="m8.8 11.8 2.2 2.2 4.2-4.4"/>',
 lock:'<rect x="5" y="10.5" width="14" height="10" rx="2.5"/><path d="M8.5 10.5V7.5a3.5 3.5 0 0 1 7 0v3"/>',
 flame:'<path d="M12 3c.6 3.6-3.8 5.4-3.8 9.4a3.9 3.9 0 0 0 7.7.4c.2-1.6-.6-2.8-1.4-4.1 2.3 1.2 3.9 3.5 3.9 6.3A6.4 6.4 0 0 1 12 21a6.4 6.4 0 0 1-6.4-6.4C5.6 8.6 11 7.4 12 3Z"/>',
 cloud:'<path d="M7 18.5h9.5a4.3 4.3 0 0 0 .8-8.5A6 6 0 0 0 5.6 12 3.8 3.8 0 0 0 7 18.5Z"/>',
 wave:'<path d="M2.5 8c2.4-2.6 4.8-2.6 7.2 0s4.8 2.6 7.1 0 4-2.3 4.7-1M2.5 14c2.4-2.6 4.8-2.6 7.2 0s4.8 2.6 7.1 0 4-2.3 4.7-1"/>',
 swap:'<path d="M7 4 3.5 7.5 7 11M3.5 7.5H17M17 13l3.5 3.5L17 20M20.5 16.5H7"/>',
 save:'<path d="M5 3.5h11L20.5 8v12.5h-15.5z"/><path d="M8 3.5V9h8V3.5M8 20.5v-7h8v7"/>',
 calendar:'<rect x="3.5" y="5" width="17" height="16" rx="2.5"/><path d="M3.5 10h17M8 3v4M16 3v4"/>',
 history:'<path d="M3.5 12a8.5 8.5 0 1 1 2.5 6M3.5 12H8M3.5 12l-.6-4.5M12 7.5V12l3 2"/>',
 zap:'<path d="M13 2.5 4.5 13.5H11L9.8 21.5 18.5 10H12L13 2.5Z"/>',
 search:'<circle cx="11" cy="11" r="7"/><path d="m20 20-3.8-3.8"/>',
 thermo:'<path d="M10 4a2 2 0 0 1 4 0v9.3a4.5 4.5 0 1 1-4 0V4Z"/><circle cx="12" cy="17.5" r="1.8" fill="currentColor" stroke="none"/>',
 compass:'<circle cx="12" cy="12" r="9"/><path d="m15.5 8.5-2 5-5 2 2-5 5-2Z"/>',
 flag:'<path d="M5 21.5v-17M5 4.5c4-2.2 7 2 12 0v8c-5 2-8-2.2-12 0"/>',
};
const icon=(n,s=19)=>`<svg viewBox="0 0 24 24" width="${s}" height="${s}" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${P[n]||P.grid}</svg>`;
const HAZARDS={ash_fall:{label:'Ash fall',icon:'cloud'},lava_flow:{label:'Lava flow',icon:'flame'},gas_plume:{label:'Gas plume',icon:'wind'},tsunami:{label:'Tsunami',icon:'wave'}};
const hazardOf=s=>(s&&s.hazard&&s.hazard.kind)||(s&&s.hazard_kind)||'ash_fall';
const stateBadge=st=>{const m={draft:'badge-blue',validated:'badge-violet',ready:'badge-violet',running:'badge-ember',completed:'badge-teal',complete:'badge-teal',failed:'badge-red',archived:''};return `<span class="badge ${m[st]||''}"><span class="dot"></span>${esc(titleCase(st||'draft'))}</span>`};
const levelBadge=l=>{const m={info:'badge-blue',watch:'badge-ember',warning:'badge-ember',emergency:'badge-red'};return `<span class="badge ${m[l]||''}"><span class="dot"></span>${esc(titleCase(l||'info'))}</span>`};
const roleBadge=r=>{const m={admin:'badge-red',planner:'badge-ember',operator:'badge-blue',shelter_manager:'badge-teal',citizen:'badge-violet'};return `<span class="badge ${m[r]||''}">${esc(titleCase(r||''))}</span>`};

/* ---------- session / permissions ---------- */
const store={get token(){return sessionStorage.getItem('aeolian-token')},get account(){try{return JSON.parse(sessionStorage.getItem('aeolian-account')||'null')}catch{return null}},
 set(t,a){sessionStorage.setItem('aeolian-token',t);sessionStorage.setItem('aeolian-account',JSON.stringify(a))},
 clear(){sessionStorage.removeItem('aeolian-token');sessionStorage.removeItem('aeolian-account')}};
const PERM_ALIASES={validate:['validate','validate_scenario'],run:['run','run_simulation','run_scenario'],compare:['compare','compare_scenarios'],
 issue_alert:['issue_alert','create_alert','alert'],export:['export','export_result','export_results'],view:['view','view_scenarios','read'],
 create_scenario:['create_scenario'],update_scenario:['update_scenario','edit_scenario'],delete_scenario:['delete_scenario'],
 create_policy:['create_policy'],update_policy:['update_policy','edit_policy'],delete_policy:['delete_policy'],
 view_weather:['view_weather','weather'],manage_users:['manage_users','admin_users','create_user','update_user','delete_user']};
function can(perm){const a=store.account;if(!a)return false;if(a.role==='admin')return true;const ps=a.permissions||[];
 if(ps.includes('*')||ps.includes('all'))return true;return (PERM_ALIASES[perm]||[perm]).some(p=>ps.includes(p));}
const gate=(perm,label)=>can(perm)?'':`disabled title="Requires the ${esc(label||titleCase(perm))} permission — your role (${esc(titleCase(store.account?.role||''))}) does not include it. Ask an administrator." aria-disabled="true"`;

/* ---------- API ---------- */
let redirecting=false;
async function api(path,opts={}){
 const headers={...(opts.headers||{})};
 if(store.token)headers['Authorization']='Bearer '+store.token;
 let body=opts.body;
 if(body&&typeof body==='object'){headers['Content-Type']='application/json';body=JSON.stringify(body);}
 let res;
 try{res=await fetch(path,{method:opts.method||'GET',headers,body});}
 catch(e){throw new Error('Network error — is the Aeolian Shield API running?');}
 if(res.status===401&&!path.includes('/auth/login')){
   if(!redirecting){redirecting=true;store.clear();toast('Session expired','Please sign in again to continue.','warn');location.hash='#/login';setTimeout(()=>redirecting=false,800);}
   throw new Error('Session expired. Please sign in again.');
 }
 if(opts.blob){if(!res.ok){let m='Download failed ('+res.status+')';try{m=(await res.json()).error||m}catch{}throw new Error(m);}return res;}
 const text=await res.text();let data=null;
 if(text){try{data=JSON.parse(text)}catch{data=text}}
 if(!res.ok)throw new Error((data&&data.error)||('Request failed ('+res.status+')'));
 return data;
}
async function downloadExport(scenarioId,format){
 const res=await api(`/api/scenarios/${encodeURIComponent(scenarioId)}/export?format=${format}`,{blob:true});
 const cd=res.headers.get('Content-Disposition')||'';const m=cd.match(/filename="?([^";]+)"?/);
 const blob=await res.blob();const url=URL.createObjectURL(blob);
 const a=document.createElement('a');a.href=url;a.download=m?m[1]:`aeolian-scenario-${scenarioId}.${format==='ics'?'ics':format}`;
 document.body.appendChild(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),4000);
}
const cache={island:null,scenarios:null,policies:null,weather:null,dashboard:null};
async function getIsland(force){if(!cache.island||force)cache.island=await api('/api/island');return cache.island;}
async function getScenarios(force){if(!cache.scenarios||force)cache.scenarios=await api('/api/scenarios');return cache.scenarios||[];}
async function getPolicies(force){if(!cache.policies||force)cache.policies=await api('/api/policies');return cache.policies||[];}
async function getWeather(force){if(!cache.weather||force)cache.weather=await api('/api/weather');return cache.weather;}

/* ---------- toast / modal ---------- */
function toast(title,msg='',kind='success'){
 const ico=kind==='error'?'alert':kind==='warn'?'bell':'check';
 const el=document.createElement('div');el.className='toast '+kind;el.setAttribute('role','status');
 el.innerHTML=`<span class="toast-ico">${icon(ico,17)}</span><div style="flex:1;min-width:0"><strong>${esc(title)}</strong>${msg?`<p>${esc(msg)}</p>`:''}</div><button class="icon-btn" aria-label="Dismiss notification">${icon('x',15)}</button>`;
 $('#toast-root').appendChild(el);
 const kill=()=>{el.classList.add('leaving');setTimeout(()=>el.remove(),240)};
 el.querySelector('button').onclick=kill;setTimeout(kill,5200);
}
let modalCleanup=null;
function openModal({title,sub='',body='',foot='',wide=false}){
 closeModal();
 const root=$('#modal-root');
 root.innerHTML=`<div class="modal-backdrop"><div class="modal ${wide?'wide':''}" role="dialog" aria-modal="true" aria-label="${esc(title)}">
  <div class="modal-head"><div><h2>${esc(title)}</h2>${sub?`<p>${esc(sub)}</p>`:''}</div>
  <button class="icon-btn" data-close aria-label="Close dialog">${icon('x',17)}</button></div>
  <div class="modal-body">${body}</div>${foot?`<div class="modal-foot">${foot}</div>`:''}</div></div>`;
 const backdrop=root.firstElementChild,modal=backdrop.firstElementChild;
 const prevFocus=document.activeElement;
 const onKey=e=>{if(e.key==='Escape')closeModal();
   if(e.key==='Tab'){const f=$$('button,input,select,textarea,a[href]',modal).filter(el=>!el.disabled&&el.offsetParent!==null);
     if(!f.length)return;const first=f[0],last=f[f.length-1];
     if(e.shiftKey&&document.activeElement===first){e.preventDefault();last.focus();}
     else if(!e.shiftKey&&document.activeElement===last){e.preventDefault();first.focus();}}};
 document.addEventListener('keydown',onKey);
 backdrop.addEventListener('mousedown',e=>{if(e.target===backdrop)closeModal();});
 $$('[data-close]',modal).forEach(b=>b.onclick=closeModal);
 modalCleanup=()=>{document.removeEventListener('keydown',onKey);if(prevFocus&&prevFocus.focus)prevFocus.focus();};
 const first=$('input,select,textarea',modal);setTimeout(()=>{if(first)first.focus();},60);
 return modal;
}
function closeModal(){const r=$('#modal-root');if(r)r.innerHTML='';if(modalCleanup){modalCleanup();modalCleanup=null;}}
function confirmModal({title,message,confirmLabel='Confirm',danger=false}){
 return new Promise(resolve=>{
  const m=openModal({title,body:`<p class="muted">${esc(message)}</p>`,
   foot:`<button class="btn btn-ghost" data-no>Cancel</button><button class="btn ${danger?'btn-danger':'btn-primary'}" data-yes>${esc(confirmLabel)}</button>`});
  $('[data-yes]',m).onclick=()=>{closeModal();resolve(true);};
  $('[data-no]',m).onclick=()=>{closeModal();resolve(false);};
 });
}
async function withBusy(btn,fn){if(!btn)return fn();const old=btn.innerHTML;btn.disabled=true;btn.innerHTML='<span class="spinner"></span> Working…';
 try{return await fn();}finally{if(document.body.contains(btn)){btn.disabled=false;btn.innerHTML=old;}}}
const skeletonGrid=(n=4,h=128)=>`<div class="grid grid-kpi">${Array.from({length:n},()=>`<div class="skeleton" style="min-height:${h}px"></div>`).join('')}</div>`;
const emptyState=(ico,title,msg,actionHtml='')=>`<div class="empty fade-up"><div class="empty-ico">${icon(ico,29)}</div><h3>${esc(title)}</h3><p>${esc(msg)}</p>${actionHtml}</div>`;
const errorCard=(msg,retryId)=>`<div class="banner red" role="alert">${icon('alert',20)}<div style="flex:1"><strong>Something went wrong.</strong><div class="muted small">${esc(msg)}</div></div>${retryId?`<button class="btn btn-secondary btn-sm" id="${retryId}">${icon('refresh',15)} Retry</button>`:''}</div>`;

/* ---------- shell & router ---------- */
const NAV=[
 {section:'Operations'},
 {route:'dashboard',label:'Dashboard',icon:'grid'},
 {route:'map',label:'Live Map',icon:'map'},
 {route:'scenarios',label:'Scenarios',icon:'layers'},
 {route:'simulation',label:'Simulation',icon:'play'},
 {route:'compare',label:'Compare',icon:'columns'},
 {section:'Governance'},
 {route:'policies',label:'Policy Studio',icon:'code'},
 {route:'alerts',label:'Alerts',icon:'bell'},
 {route:'admin',label:'Admin / Users',icon:'users',adminOnly:true},
 {route:'settings',label:'Settings & About',icon:'gear'},
];
const TITLES={login:['Sign in',''],dashboard:['Dashboard','Island status at a glance'],map:['Live Map','Zones, routes, shelters and hazard overlay'],
 scenarios:['Scenarios','Design and manage evacuation scenarios'],simulation:['Simulation','Run, replay and export evacuation results'],
 compare:['Compare','Side-by-side outcomes and what-if analysis'],policies:['Policy Studio','Author evacuation policies in the Shield DSL'],
 alerts:['Alerts','Issued warnings and simulation alerts'],admin:['Admin / Users','Accounts, roles and access control'],
 settings:['Settings & About','Your account, permissions and system health']};
let timers=[];const every=(ms,fn)=>{const id=setInterval(fn,ms);timers.push(id);return id;};
const clearTimers=()=>{timers.forEach(clearInterval);timers=[];};
let leafletMap=null;
function renderShell(active){
 const a=store.account;
 $('#main-nav').innerHTML=NAV.filter(n=>!n.adminOnly||(a&&a.role==='admin')).map(n=>n.section
  ?`<div class="nav-section">${esc(n.section)}</div>`
  :`<a class="nav-item ${n.route===active?'active':''}" href="#/${n.route}" ${n.route===active?'aria-current="page"':''}>${icon(n.icon,20)}<span>${esc(n.label)}</span></a>`).join('');
 $('#user-chip').innerHTML=a?`<span class="avatar" aria-hidden="true">${esc(initials(a.display_name||a.username))}</span>
  <span class="user-chip-meta"><strong>${esc(a.display_name||a.username)}</strong><small>${esc(titleCase(a.role))}</small></span>
  <button class="icon-btn" id="logout-btn" title="Sign out" aria-label="Sign out">${icon('logout',17)}</button>`:'';
 const lb=$('#logout-btn');if(lb)lb.onclick=logout;
 $('#role-badge').innerHTML=a?roleBadge(a.role):'';
 const [t,s]=TITLES[active]||['Aeolian Shield',''];
 $('#page-title').textContent=t;$('#page-subtitle').textContent=s;document.title=t+' · Aeolian Shield';
}
function logout(){store.clear();Object.keys(cache).forEach(k=>cache[k]=null);toast('Signed out','Your session has been cleared.');location.hash='#/login';}
async function refreshWeatherChip(){
 const chip=$('#weather-chip');if(!chip||!store.token)return;
 try{const w=await getWeather();cache.weather=w;
  chip.innerHTML=`${icon('wind',14)} ${fmt1(w.wind_speed_kmh)} km/h ${esc(w.plume_drift?.compass||'')} · ${fmt1(w.temperature_c)}°C`;
  chip.title=`Wind ${fmt1(w.wind_speed_kmh)} km/h, plume drifting ${w.plume_drift?.compass||''} — source: ${w.source||'synthetic'}`;
 }catch{chip.textContent='';}
}
function parseHash(){
 const raw=(location.hash||'#/dashboard').replace(/^#\/?/,'');
 const [pathPart,queryPart]=raw.split('?');
 const parts=pathPart.split('/').filter(Boolean).map(decodeURIComponent);
 return {route:parts[0]||'dashboard',param:parts[1]||null,query:new URLSearchParams(queryPart||'')};
}
async function router(){
 clearTimers();closeModal();
 if(leafletMap){try{leafletMap.remove()}catch{}leafletMap=null;}
 let {route,param,query}=parseHash();
 if(!TITLES[route])route='dashboard';
 if(route!=='login'&&!store.token){location.hash='#/login';return;}
 if(route==='login'&&store.token){location.hash='#/dashboard';return;}
 document.body.classList.toggle('on-login',route==='login');
 renderShell(route);
 const view=$('#view');view.innerHTML='';
 window.scrollTo(0,0);
 const pages={login:pageLogin,dashboard:pageDashboard,map:pageMap,scenarios:pageScenarios,
  simulation:()=>pageSimulation(param),compare:pageCompare,policies:()=>pagePolicies(query),
  alerts:pageAlerts,admin:pageAdmin,settings:pageSettings};
 try{await pages[route](view);}catch(e){view.innerHTML=errorCard(e.message,'retry-route');
   const r=$('#retry-route');if(r)r.onclick=router;}
 if(route!=='login')refreshWeatherChip();
}
window.addEventListener('hashchange',router);
document.addEventListener('keydown',e=>{
 if(e.key==='/'&&store.token&&!/input|textarea|select/i.test(document.activeElement?.tagName||'')){
   e.preventDefault();const s=$('#global-search');if(s)s.focus();}
});
document.addEventListener('DOMContentLoaded',()=>{
 const gs=$('#global-search');
 if(gs)gs.addEventListener('keydown',e=>{if(e.key==='Enter'){sessionStorage.setItem('aeolian-scenario-search',gs.value.trim());location.hash='#/scenarios';if(parseHash().route==='scenarios')router();}});
 router();
});

/* ---------- charts & svg map ---------- */
function sparkline(values,color='#f59e0b',w=92,h=30){
 if(!values||values.length<2)return '';
 const max=Math.max(...values,1),min=Math.min(...values,0);
 const pts=values.map((v,i)=>`${(i/(values.length-1)*w).toFixed(1)},${(h-3-((v-min)/(max-min||1))*(h-7)).toFixed(1)}`).join(' ');
 return `<svg class="spark" width="${w}" height="${h}" aria-hidden="true"><polyline points="${pts}" fill="none" stroke="${color}" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/><circle cx="${w}" cy="${pts.split(' ').pop().split(',')[1]}" r="3" fill="${color}"/></svg>`;
}
function areaChart(timeline,total,playheadTick){
 const w=860,h=240,padL=8,padR=8,padT=16,padB=26;
 if(!timeline.length)return '<p class="muted small">No timeline data.</p>';
 const maxTick=Math.max(...timeline.map(t=>t.tick),1),maxY=Math.max(total||0,...timeline.map(t=>t.evacuated||0),1);
 const X=t=>padL+(t/maxTick)*(w-padL-padR),Y=v=>h-padB-(v/maxY)*(h-padT-padB);
 const line=timeline.map(t=>`${X(t.tick).toFixed(1)},${Y(t.evacuated||0).toFixed(1)}`).join(' ');
 const sheltered=timeline.map(t=>`${X(t.tick).toFixed(1)},${Y(t.sheltered||0).toFixed(1)}`).join(' ');
 const ferried=timeline.map(t=>`${X(t.tick).toFixed(1)},${Y(t.ferried||0).toFixed(1)}`).join(' ');
 const grid=[0,.25,.5,.75,1].map(f=>`<line x1="${padL}" x2="${w-padR}" y1="${Y(maxY*f)}" y2="${Y(maxY*f)}" stroke="rgba(255,255,255,.07)"/><text x="${padL+2}" y="${Y(maxY*f)-4}" fill="#6b7a93" font-size="10.5" font-family="ui-monospace,monospace">${fmt(Math.round(maxY*f))}</text>`).join('');
 const ph=playheadTick!=null?`<line id="chart-playhead" x1="${X(playheadTick)}" x2="${X(playheadTick)}" y1="${padT-6}" y2="${h-padB}" stroke="#f59e0b" stroke-width="2" stroke-dasharray="4 3"/><circle id="chart-playdot" cx="${X(playheadTick)}" cy="${Y((timeline.find(t=>t.tick===playheadTick)||timeline[timeline.length-1]).evacuated||0)}" r="4.5" fill="#f59e0b" stroke="#0b1220" stroke-width="2"/>`:'';
 return `<svg viewBox="0 0 ${w} ${h}" role="img" aria-label="Evacuated population over time chart">
  <defs><linearGradient id="areaFill" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="rgba(245,158,11,.42)"/><stop offset="1" stop-color="rgba(245,158,11,.02)"/></linearGradient></defs>
  ${grid}
  <polygon points="${padL},${h-padB} ${line} ${X(maxTick)},${h-padB}" fill="url(#areaFill)"/>
  <polyline points="${sheltered}" fill="none" stroke="#2dd4bf" stroke-width="2" opacity=".85"/>
  <polyline points="${ferried}" fill="none" stroke="#60a5fa" stroke-width="2" opacity=".85"/>
  <polyline points="${line}" fill="none" stroke="#f59e0b" stroke-width="2.8" stroke-linecap="round" stroke-linejoin="round"/>
  ${ph}
  <text x="${padL}" y="${h-6}" fill="#6b7a93" font-size="10.5">tick 0</text>
  <text x="${w-padR}" y="${h-6}" fill="#6b7a93" font-size="10.5" text-anchor="end">tick ${maxTick}</text></svg>
  <div class="map-legend" style="border:0;padding:4px 2px 0">
   <span class="legend-item"><span class="legend-line" style="background:#f59e0b"></span>Evacuated</span>
   <span class="legend-item"><span class="legend-line" style="background:#2dd4bf"></span>Sheltered</span>
   <span class="legend-item"><span class="legend-line" style="background:#60a5fa"></span>Ferried off-island</span></div>`;
}
function projectPoints(items,w=760,h=460,pad=46){
 const xs=items.map(i=>Number(i.x)||0),ys=items.map(i=>Number(i.y)||0);
 const minX=Math.min(...xs,0),maxX=Math.max(...xs,1),minY=Math.min(...ys,0),maxY=Math.max(...ys,1);
 return i=>({x:pad+(((Number(i.x)||0)-minX)/((maxX-minX)||1))*(w-pad*2),
             y:h-pad-(((Number(i.y)||0)-minY)/((maxY-minY)||1))*(h-pad*2)});
}
function svgIslandMap(island,{hazardZoneIds=[],layers={zones:true,routes:true,shelters:true,ports:true,hazard:true},labels=true,compact=false}={}){
 const zones=island.zones||[],routes=island.routes||[],shelters=island.shelters||[],ports=island.ports||[];
 const all=[...zones,...shelters,...ports].filter(i=>i.x!=null&&i.y!=null);
 const proj=projectPoints(all.length?all:[{x:0,y:0},{x:1,y:1}]);
 const byId={};zones.forEach(z=>byId[z.id]={...z,...proj(z)});
 const zoneSvg=zones.map(z=>{const p=proj(z);const r=compact?9:13+Math.min(15,(z.population||0)/130);
   const hz=hazardZoneIds.includes(z.id);
   return `<g><circle cx="${p.x}" cy="${p.y}" r="${r}" fill="${hz?'rgba(248,113,113,.34)':'rgba(245,158,11,.2)'}" stroke="${hz?'#f87171':'#f59e0b'}" stroke-width="1.8"/>
   <circle cx="${p.x}" cy="${p.y}" r="3" fill="${hz?'#fca5a5':'#fcd34d'}"/>
   ${labels?`<text x="${p.x}" y="${p.y-r-6}" fill="#dbe6f7" font-size="11.5" font-weight="650" text-anchor="middle">${esc(z.name||z.id)}</text>
   <text x="${p.x}" y="${p.y+r+14}" fill="#8fa0ba" font-size="10" text-anchor="middle">${fmt(z.population)} people</text>`:''}</g>`;}).join('');
 const routeSvg=routes.map(r=>{const a=byId[r.source_id],b=byId[r.dest_id];if(!a||!b)return '';
   const col=r.closed?'#f87171':(r.mode==='ferry'?'#60a5fa':'#2dd4bf');
   return `<line x1="${a.x}" y1="${a.y}" x2="${b.x}" y2="${b.y}" stroke="${col}" stroke-width="${r.closed?2:2.6}" stroke-linecap="round" opacity="${r.closed?.75:.62}" ${r.closed||r.mode==='ferry'?'stroke-dasharray="6 5"':''}><title>${esc(r.id)} · ${esc(r.mode||'road')} · capacity ${fmt(r.capacity_per_tick)}/tick${r.closed?' · CLOSED':''}</title></line>`;}).join('');
 const shelterSvg=shelters.map(s=>{const base=byId[s.zone_id];const p=(s.x!=null)?proj(s):(base?{x:base.x+17,y:base.y+13}:null);if(!p)return '';
   return `<g><rect x="${p.x-7}" y="${p.y-7}" width="14" height="14" rx="4" fill="${s.open===false?'#475569':'#2dd4bf'}" stroke="#0b1220" stroke-width="1.6"><title>${esc(s.name||s.id)} · capacity ${fmt(s.capacity)}${s.open===false?' · closed':''}</title></rect>
   ${labels&&!compact?`<text x="${p.x+11}" y="${p.y+4}" fill="#99f6e4" font-size="10.5">${esc(s.name||s.id)}</text>`:''}</g>`;}).join('');
 const portSvg=ports.map(p0=>{const base=byId[p0.zone_id];const p=(p0.x!=null)?proj(p0):(base?{x:base.x-17,y:base.y+13}:null);if(!p)return '';
   return `<g><circle cx="${p.x}" cy="${p.y}" r="7.5" fill="#60a5fa" stroke="#0b1220" stroke-width="1.6"><title>${esc(p0.name||p0.id)} · ferry port</title></circle>
   ${labels&&!compact?`<text x="${p.x+11}" y="${p.y+4}" fill="#93c5fd" font-size="10.5">${esc(p0.name||p0.id)}</text>`:''}</g>`;}).join('');
 const hazardSvg=hazardZoneIds.map(id=>{const z=byId[id];if(!z)return '';
   return `<circle cx="${z.x}" cy="${z.y}" r="42" fill="rgba(239,68,68,.13)" stroke="rgba(248,113,113,.65)" stroke-width="1.6" stroke-dasharray="5 5"/>`;}).join('');
 const g=(name,inner)=>`<g data-layer="${name}" style="display:${layers[name]?'':'none'}">${inner}</g>`;
 return `<svg class="svg-map" viewBox="0 0 760 460" role="img" aria-label="Synthetic island map">
   <path d="M110 330 C90 190 210 70 380 62 C560 54 680 150 662 285 C646 405 500 442 360 428 C225 415 128 415 110 330Z" fill="rgba(45,212,191,.055)" stroke="rgba(45,212,191,.28)" stroke-width="1.6"/>
   <path d="M380 118 L338 205 L366 190 L392 214 L428 205Z" fill="rgba(255,122,69,.2)" stroke="rgba(255,122,69,.55)" stroke-width="1.4"/>
   ${g('hazard',hazardSvg)}${g('routes',routeSvg)}${g('zones',zoneSvg)}${g('shelters',shelterSvg)}${g('ports',portSvg)}
  </svg>`;
}
const legendHtml=`<div class="map-legend">
 <span class="legend-item"><span class="legend-dot" style="background:#f59e0b"></span>Population zone</span>
 <span class="legend-item"><span class="legend-line" style="background:#2dd4bf"></span>Open route</span>
 <span class="legend-item"><span class="legend-line" style="background:#60a5fa"></span>Ferry route / port</span>
 <span class="legend-item"><span class="legend-line" style="background:#f87171"></span>Closed / congested</span>
 <span class="legend-item"><span class="legend-dot" style="background:#2dd4bf;border-radius:4px"></span>Shelter</span>
 <span class="legend-item"><span class="legend-dot" style="background:rgba(239,68,68,.4);border-color:#f87171"></span>Hazard sector</span></div>`;

/* ---------- login ---------- */
const DEMO=['planner','admin','operator','shelter','citizen'];
function pageLogin(view){
 const contours=Array.from({length:9},(_,i)=>`<ellipse cx="72%" cy="38%" rx="${120+i*86}" ry="${78+i*56}" fill="none" stroke="rgba(245,158,11,${.16-i*.014})" stroke-width="1.4"/>`).join('');
 view.innerHTML=`<div class="login-wrap">
  <section class="login-brand" aria-label="About Aeolian Shield">
   <svg class="contours" viewBox="0 0 900 700" preserveAspectRatio="xMidYMid slice" aria-hidden="true">${contours}
    <path d="M648 268 L596 372 L630 348 L656 380 L706 372Z" fill="rgba(255,122,69,.22)" stroke="rgba(255,122,69,.6)" stroke-width="1.6"/></svg>
   <div style="display:flex;align-items:center;gap:13px">
     <span class="brand-mark"><svg viewBox="0 0 64 64" width="38" height="38"><defs><linearGradient id="lg2" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#f59e0b"/><stop offset="1" stop-color="#ff7a45"/></linearGradient></defs><path d="M32 5 L53 12.5 V30 C53 45 44 54.5 32 59 C20 54.5 11 45 11 30 V12.5 Z" fill="rgba(245,158,11,.12)" stroke="url(#lg2)" stroke-width="3.5" stroke-linejoin="round"/><path d="M19 43 L28.5 25.5 L31 30.5 L33.5 25.5 L45 43 Z" fill="url(#lg2)"/><circle cx="32" cy="18" r="2.7" fill="#2dd4bf"/></svg></span>
     <span class="brand-text"><strong style="font-size:19px">Aeolian Shield</strong><small>Evacuation Intelligence</small></span>
     <span class="badge badge-synthetic" style="margin-left:8px">Synthetic data</span>
   </div>
   <div>
     <h2>Evacuate the island <span class="grad">before the ash does.</span></h2>
     <p class="lede">A volcanic-island evacuation simulator for planners, operators and shelter teams — model hazards, rehearse policies and measure every tick of the response.</p>
     <ul class="feature-list" style="padding:0">
       <li><span class="feature-ico">${icon('play',21)}</span><div><strong>Tick-by-tick simulation</strong><span>Routing, shelter allocation and ferry capacity, replayed second by second.</span></div></li>
       <li><span class="feature-ico">${icon('code',21)}</span><div><strong>Policy Studio DSL</strong><span>Write WHEN / THEN response rules and watch them fire during a run.</span></div></li>
       <li><span class="feature-ico">${icon('map',21)}</span><div><strong>Live island map</strong><span>Congestion-aware routes, shelters and hazard sectors on one console.</span></div></li>
     </ul>
   </div>
   <p class="tiny">Training simulator with synthetic data only — never use for real emergency decisions. <span id="login-health"></span></p>
  </section>
  <section class="login-panel">
   <form class="login-card fade-up" id="login-form" novalidate>
     <span class="eyebrow">Operations console</span>
     <h2>Welcome back</h2>
     <p class="sub">Sign in to plan, simulate and compare evacuation responses.</p>
     <div id="login-error"></div>
     <div class="field"><label for="login-user">Username</label>
       <input class="input" id="login-user" name="username" autocomplete="username" placeholder="e.g. planner" required></div>
     <div class="field"><label for="login-pass">Password</label>
       <div class="input-wrap"><input class="input" id="login-pass" name="password" type="password" autocomplete="current-password" placeholder="Your password" required>
       <button type="button" class="icon-btn trail" id="toggle-pass" aria-label="Show password">${icon('eye',17)}</button></div></div>
     <button class="btn btn-primary btn-lg btn-block" id="login-submit" type="submit">Sign in ${icon('play',16)}</button>
     <div class="or-row">One-click demo accounts</div>
     <div class="demo-chips" role="group" aria-label="Demo accounts">
       ${DEMO.map(d=>`<button type="button" class="demo-chip" data-demo="${d}">${d==='shelter'?'Shelter manager':titleCase(d)}</button>`).join('')}
     </div>
     <p class="tiny" style="margin-top:14px">Demo passwords follow the pattern <span class="mono">&lt;name&gt;-demo-pass</span>. Chips fill the form — press Sign in.</p>
   </form>
  </section></div>`;
 api('/api/health').then(h=>{const el=$('#login-health');if(el)el.textContent=`API ${h.status||'online'} · ${h.service||'aeolian-shield'}.`;}).catch(()=>{});
 const form=$('#login-form'),user=$('#login-user'),pass=$('#login-pass'),err=$('#login-error');
 $('#toggle-pass').onclick=e=>{const show=pass.type==='password';pass.type=show?'text':'password';
   e.currentTarget.innerHTML=icon(show?'eyeOff':'eye',17);e.currentTarget.setAttribute('aria-label',show?'Hide password':'Show password');pass.focus();};
 $$('[data-demo]',view).forEach(chip=>chip.onclick=()=>{user.value=chip.dataset.demo;pass.value=chip.dataset.demo+'-demo-pass';err.innerHTML='';$('#login-submit').focus();});
 form.onsubmit=async e=>{e.preventDefault();err.innerHTML='';
   if(!user.value.trim()||!pass.value){err.innerHTML=`<div class="banner red" role="alert" style="margin-bottom:16px">${icon('alert',19)}<span>Enter both a username and a password.</span></div>`;return;}
   const btn=$('#login-submit');btn.disabled=true;btn.innerHTML='<span class="spinner"></span> Signing in…';
   try{const data=await api('/api/auth/login',{method:'POST',body:{username:user.value.trim(),password:pass.value}});
     store.set(data.token,data.account);Object.keys(cache).forEach(k=>cache[k]=null);
     toast(`Welcome, ${data.account.display_name||data.account.username}`,'Signed in as '+titleCase(data.account.role)+'.');
     location.hash='#/dashboard';
   }catch(ex){btn.disabled=false;btn.innerHTML='Sign in '+icon('play',16);
     err.innerHTML=`<div class="banner red" role="alert" style="margin-bottom:16px">${icon('alert',19)}<span>${esc(ex.message)}</span></div>`;
     const card=$('.login-card');card.classList.remove('shake');void card.offsetWidth;if(!reducedMotion)card.classList.add('shake');pass.select();}
 };
 setTimeout(()=>user.focus(),80);
}

/* ---------- dashboard ---------- */
async function runBaseline(btn){
 await withBusy(btn,async()=>{
  const sc=await api('/api/scenarios',{method:'POST',body:{name:'Baseline — Ash Fall Response',hazard_kind:'ash_fall',
    sector_zone_ids:['summit','north-coast','east-village'],routing_strategy:'balanced',allocation_strategy:'vulnerable_first',
    seed:42,max_ticks:60,start_tick:0,peak_tick:12,max_intensity:0.8}});
  cache.scenarios=null;
  try{await api(`/api/scenarios/${sc.id}/validate`,{method:'POST',body:{}});}catch{}
  await api(`/api/scenarios/${sc.id}/run`,{method:'POST',body:{}});
  toast('Baseline simulation complete','Opening the replay with full metrics.');
  location.hash='#/simulation/'+encodeURIComponent(sc.id);
 }).catch(e=>toast('Baseline run failed',e.message,'error'));
}
async function pageDashboard(view){
 const a=store.account;
 view.innerHTML=`<div class="hero fade-up"><div class="eyebrow">Island operations</div>
   <h2>${esc(greeting())}, ${esc((a.display_name||a.username).split(' ')[0])}.</h2>
   <p id="hero-status">Loading island status…</p>
   <div class="hero-actions">
     <button class="btn btn-primary btn-lg" id="qa-baseline" ${gate('run','run')||gate('create_scenario','create scenario')}>${icon('play',17)} Run baseline simulation</button>
     <a class="btn btn-secondary btn-lg" href="#/map">${icon('map',17)} View live map</a>
     <a class="btn btn-ghost btn-lg" href="#/policies">${icon('code',17)} Open Policy Studio</a>
   </div></div>
  <div class="section-gap" id="dash-body">${skeletonGrid(5)}<div class="skeleton section-gap" style="min-height:300px"></div></div>`;
 $('#qa-baseline').onclick=e=>runBaseline(e.currentTarget);
 let d,island;
 try{[d,island]=await Promise.all([api('/api/dashboard'),getIsland()]);}
 catch(e){$('#dash-body').innerHTML=errorCard(e.message,'dash-retry');$('#dash-retry').onclick=router;return;}
 cache.dashboard=d;if(d.weather)cache.weather=d.weather;
 const isl=d.island||{},last=d.last_result,m=last?.metrics||{};
 $('#hero-status').textContent=`${isl.name||'Aeolian Island'} is being monitored across ${fmt(isl.zone_count)} zones and ${fmt(isl.route_count)} routes. `+
   (last?`Last run “${last.scenario_name}” evacuated ${pct(m.evacuation_rate)} of the population in ${fmt(m.evacuation_time_ticks)} ticks.`:'No simulation has been run yet — start with the baseline.');
 $('#footer-version').textContent=d.system?.version?('v'+d.system.version):'';
 const shelterPct=isl.shelter_capacity_total?Math.round(100*(isl.shelter_open_capacity||0)/isl.shelter_capacity_total):0;
 const kpis=[
  {label:'Island population',icon:'users',value:fmt(isl.total_population??island.total_population),sub:`${fmt(isl.vulnerable_population??island.vulnerable_population)} vulnerable residents`,spark:[6100,6250,6380,6500,6620,6700]},
  {label:'Shelter capacity open',icon:'home',value:fmt(isl.shelter_open_capacity),sub:`of ${fmt(isl.shelter_capacity_total)} total · ${shelterPct}% open`,spark:[40,48,55,62,70,shelterPct],color:'#2dd4bf'},
  {label:'Ferry capacity / tick',icon:'anchor',value:fmt(isl.ferry_capacity_per_tick),sub:`across ${fmt((isl.ports||[]).length)} ports`,spark:[120,140,135,160,175,isl.ferry_capacity_per_tick||180],color:'#60a5fa'},
  {label:'Scenarios',icon:'layers',value:fmt(d.counts?.scenarios),sub:`${fmt(d.counts?.policies)} policies · ${fmt(d.counts?.alerts)} alerts`,spark:[1,2,2,3,4,d.counts?.scenarios||4],color:'#a78bfa'},
  {label:'Last evacuation',icon:'zap',value:last?fmt(m.evacuation_time_ticks)+'<small> ticks</small>':'—',sub:last?`${pct(m.evacuation_rate)} evacuated · ${fmt(m.unassigned)} unassigned`:'Run the baseline to see results',spark:[26,22,20,18,16,m.evacuation_time_ticks||14]},
 ];
 const w=d.weather;
 $('#dash-body').innerHTML=`
  <div class="grid grid-kpi">${kpis.map(k=>`<article class="card kpi card-hover fade-up">
    <div class="kpi-label">${icon(k.icon,16)} ${esc(k.label)}</div><div class="kpi-value">${k.value}</div>
    <div class="kpi-sub">${esc(k.sub)}</div>${sparkline(k.spark,k.color||'#f59e0b')}</article>`).join('')}</div>

  <div class="grid grid-2 section-gap">
   <section class="card fade-up" aria-label="Weather">
     <div class="card-head"><div><h3>Island weather &amp; plume drift</h3><p>Drives ash-plume direction when weather is enabled on a run.</p></div>
       <span class="badge ${w?.source==='open-meteo'?'badge-teal':'badge-ember'}">${esc(w?.source==='open-meteo'?'Live · Open-Meteo':'Synthetic fallback')}</span></div>
     <div id="weather-body">${weatherHtml(w)}</div>
     <div style="margin-top:16px"><button class="btn btn-secondary btn-sm" id="weather-refresh" ${gate('view_weather','view weather')}>${icon('refresh',15)} Refresh weather</button></div>
   </section>
   <section class="card fade-up" aria-label="Island map preview">
     <div class="card-head"><div><h3>Island at a glance</h3><p>Zones, shelters, ports and evacuation routes.</p></div>
       <a class="btn btn-ghost btn-sm" href="#/map">Open live map ${icon('map',15)}</a></div>
     <div class="mini-map" id="mini-map" role="link" tabindex="0" aria-label="Open the live map">${svgIslandMap(island,{compact:true,labels:true})}</div>
   </section>
  </div>

  <section class="section-gap fade-up" aria-label="Quick actions"><div class="quick-actions">
    <button class="quick-action" id="qa-new" ${gate('create_scenario','create scenario')}><span class="quick-ico">${icon('plus',21)}</span><strong>New scenario</strong><span>Design a hazard, sector and strategy mix.</span></button>
    <a class="quick-action" href="#/compare" style="text-decoration:none"><span class="quick-ico teal">${icon('columns',21)}</span><strong>Compare scenarios</strong><span>What-if: extra ferry, closed route, new shelter.</span></a>
    <a class="quick-action" href="#/policies" style="text-decoration:none"><span class="quick-ico violet">${icon('code',21)}</span><strong>Policy Studio</strong><span>Author WHEN / THEN response rules.</span></a>
    <a class="quick-action" href="#/alerts" style="text-decoration:none"><span class="quick-ico blue">${icon('bell',21)}</span><strong>Alerts</strong><span>${fmt(d.counts?.alerts)} issued — review or broadcast.</span></a>
  </div></section>

  <div class="grid grid-2 section-gap">
   <section class="card fade-up"><div class="card-head"><div><h3>Recent scenarios</h3><p>Latest designs and their state.</p></div>
     <a class="btn btn-ghost btn-sm" href="#/scenarios">All scenarios</a></div>
     <div class="list">${(d.scenarios||[]).slice(0,5).map(s=>scenarioListItem(s)).join('')||'<p class="muted small">No scenarios yet. Create the first one to begin planning.</p>'}</div></section>
   <div style="display:flex;flex-direction:column;gap:18px">
    <section class="card fade-up"><div class="card-head"><div><h3>Recent alerts</h3><p>Most recent broadcasts and simulation warnings.</p></div>
      <a class="btn btn-ghost btn-sm" href="#/alerts">All alerts</a></div>
      <div class="list">${(d.alerts||[]).slice(0,4).map(al=>`<div class="list-item"><span class="hazard-ico" style="width:36px;height:36px;flex-basis:36px">${icon('bell',17)}</span>
        <div class="grow"><div class="cell-title" style="font-size:14px">${esc(al.message)}</div><div class="cell-sub">Tick ${fmt(al.tick)}${al.zone_id?' · '+esc(al.zone_id):''}</div></div>${levelBadge(al.level)}</div>`).join('')||'<p class="muted small">No alerts issued. The island is quiet — for now.</p>'}</div></section>
    <section class="card fade-up"><div class="card-head"><div><h3>Policies</h3><p>Stored response rulebooks.</p></div>
      <a class="btn btn-ghost btn-sm" href="#/policies">Policy Studio</a></div>
      <div class="list">${(d.policies||[]).slice(0,4).map(p=>`<div class="list-item"><span class="hazard-ico" style="width:36px;height:36px;flex-basis:36px">${icon('code',17)}</span>
        <div class="grow"><div class="cell-title mono" style="font-size:14px">${esc(p.name)}</div><div class="cell-sub">Updated ${esc(fmtDate(p.updated_at))}</div></div>
        <span class="badge badge-violet">v${esc(p.version)}</span>
        <a class="icon-btn" href="#/policies?id=${encodeURIComponent(p.id)}" aria-label="Open policy ${esc(p.name)}">${icon('edit',15)}</a></div>`).join('')||'<p class="muted small">No policies stored yet.</p>'}</div></section>
   </div>
  </div>`;
 const mm=$('#mini-map');const goMap=()=>location.hash='#/map';mm.onclick=goMap;mm.onkeydown=e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();goMap();}};
 $('#qa-new').onclick=()=>{sessionStorage.setItem('aeolian-open-create','1');location.hash='#/scenarios';};
 $('#weather-refresh').onclick=async e=>{await withBusy(e.currentTarget,async()=>{cache.weather=null;const nw=await getWeather(true);
   $('#weather-body').innerHTML=weatherHtml(nw);refreshWeatherChip();toast('Weather refreshed','Source: '+(nw.source||'synthetic')+'.');}).catch(err=>toast('Weather refresh failed',err.message,'error'));};
 bindScenarioListActions(view);
}
const greeting=()=>{const h=new Date().getHours();return h<5?'Night shift':h<12?'Good morning':h<18?'Good afternoon':'Good evening';};
const fmtDate=v=>{if(!v)return '—';const d=new Date(v);return isNaN(d)?String(v):d.toLocaleDateString('en-GB',{day:'numeric',month:'short',year:'numeric'});};
function weatherHtml(w){
 if(!w)return '<p class="muted">Weather is unavailable right now. Simulations will use synthetic conditions.</p>';
 const drift=w.plume_drift||{};
 return `<div class="weather-big"><span class="wind-arrow" title="Plume drift direction"><svg viewBox="0 0 24 24" width="26" height="26" style="transform:rotate(${Number(drift.bearing_deg??w.wind_to_deg??0)}deg)" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"><path d="M12 20V5M6 10.5 12 4.5l6 6"/></svg></span>
  <div><div class="weather-temp">${fmt1(w.temperature_c)}°C</div><div class="muted small">Wind ${fmt1(w.wind_speed_kmh)} km/h from ${fmt(w.wind_direction_deg)}°</div></div>
  <div style="margin-left:auto;text-align:right"><span class="badge badge-teal">Plume → ${esc(drift.compass||'—')}</span>
  <div class="muted small" style="margin-top:7px;max-width:230px">${esc(drift.description||'')}</div></div></div>`;
}
function scenarioListItem(s){
 const hz=HAZARDS[hazardOf(s)]||HAZARDS.ash_fall;
 return `<div class="list-item"><span class="hazard-ico ${esc(hazardOf(s))}">${icon(hz.icon,19)}</span>
  <div class="grow"><div class="cell-title">${esc(s.name)}</div>
  <div class="cell-sub">${esc(hz.label)} · ${esc(titleCase(s.routing_strategy))} routing · ${esc(titleCase(s.allocation_strategy))} allocation</div></div>
  ${stateBadge(s.state)}
  <button class="btn btn-secondary btn-sm" data-run-scenario="${esc(s.id)}" ${gate('run','run')}>${icon('play',14)} Run</button>
  ${s.has_result?`<a class="btn btn-ghost btn-sm" href="#/simulation/${encodeURIComponent(s.id)}">Results</a>`:''}</div>`;
}
function bindScenarioListActions(root){
 $$('[data-run-scenario]',root).forEach(b=>b.onclick=()=>{sessionStorage.setItem('aeolian-autorun',b.dataset.runScenario);
   location.hash='#/simulation/'+encodeURIComponent(b.dataset.runScenario);});
}

/* ---------- live map ---------- */
async function pageMap(view){
 view.innerHTML=`<div class="card map-card fade-up">
  <div class="map-toolbar">
    <div class="field" style="margin:0;min-width:230px"><label class="sr-only" for="map-scenario">Scenario overlay</label>
      <select class="input" id="map-scenario"><option value="">Island baseline (no scenario)</option></select></div>
    <div role="group" aria-label="Map layers" style="display:flex;gap:8px;flex-wrap:wrap">
      ${['zones','routes','shelters','ports','hazard'].map(l=>`<button class="pill-toggle on" data-layer-toggle="${l}" aria-pressed="true">${titleCase(l)}</button>`).join('')}
    </div>
    <span style="flex:1"></span>
    <button class="btn btn-secondary btn-sm" id="map-weather" ${gate('view_weather','view weather')}>${icon('wind',15)} Refresh weather</button>
    <button class="btn btn-primary btn-sm" id="map-run" ${gate('run','run')} disabled title="Select a scenario first">${icon('play',15)} Run selected scenario</button>
  </div>
  <div id="map-host"><div class="skeleton" style="min-height:520px;border:0;border-radius:0"></div></div>
  <div id="map-note"></div>${legendHtml}</div>
  <div class="grid grid-3 section-gap" id="map-stats"></div>`;
 let island,scenarios;
 try{[island,scenarios]=await Promise.all([getIsland(),getScenarios()]);}
 catch(e){$('#map-host').innerHTML='<div style="padding:22px">'+errorCard(e.message,'map-retry')+'</div>';$('#map-retry').onclick=router;return;}
 const sel=$('#map-scenario');
 sel.innerHTML='<option value="">Island baseline (no scenario)</option>'+scenarios.map(s=>`<option value="${esc(s.id)}">${esc(s.name)} — ${esc(titleCase(s.state))}</option>`).join('');
 const layers={zones:true,routes:true,shelters:true,ports:true,hazard:true};
 let leafletGroups=null,currentScenario=null;
 const stats=()=>{const closed=(island.routes||[]).filter(r=>r.closed).length;
   $('#map-stats').innerHTML=[
    ['users','Population at risk',fmt(island.total_population),fmt(island.vulnerable_population)+' vulnerable residents'],
    ['home','Shelters',fmt((island.shelters||[]).filter(s=>s.open!==false).length)+' open',fmt((island.shelters||[]).reduce((a,s)=>a+(s.capacity||0),0))+' total capacity'],
    ['route','Routes',fmt((island.routes||[]).length),closed?closed+' currently closed':'All routes open'],
   ].map(([i,l,v,s])=>`<article class="card kpi card-hover"><div class="kpi-label">${icon(i,16)} ${l}</div><div class="kpi-value" style="font-size:28px">${v}</div><div class="kpi-sub">${esc(s)}</div></article>`).join('');};
 stats();
 async function renderSvgFallback(reason){
   if(leafletMap){try{leafletMap.remove()}catch{}leafletMap=null;}
   const hz=currentScenario?((scenarios.find(s=>s.id===currentScenario)||{}).hazard?.sector_zone_ids||[]):[];
   $('#map-host').innerHTML=svgIslandMap(island,{hazardZoneIds:hz,layers});
   $('#map-note').innerHTML=`<div class="banner" style="margin:0;border-radius:0;border-left:0;border-right:0">${icon('alert',18)}<span>${esc(reason)} Showing the built-in island schematic — layer toggles still work.</span></div>`;
 }
 async function render(){
   const sid=sel.value||null;currentScenario=sid;
   const runBtn=$('#map-run');
   if(can('run')){runBtn.disabled=!sid;runBtn.title=sid?'Run this scenario and recolour congestion':'Select a scenario first';}
   if(!window.L){await renderSvgFallback('Leaflet could not be loaded (offline?).');return;}
   let geo;
   try{geo=await api('/api/island/geojson'+(sid?('?scenario_id='+encodeURIComponent(sid)):''));}
   catch(e){await renderSvgFallback('GeoJSON overlay unavailable: '+e.message);return;}
   $('#map-note').innerHTML='';
   if(!$('#leaflet-map'))$('#map-host').innerHTML='<div id="leaflet-map" role="application" aria-label="Interactive island map"></div>';
   if(!leafletMap){
     leafletMap=L.map('leaflet-map',{scrollWheelZoom:true}).setView([38.789,15.213],12);
     L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png',{maxZoom:18,attribution:'© OpenStreetMap contributors · Synthetic island overlay'}).addTo(leafletMap);
   }
   if(leafletGroups)Object.values(leafletGroups).forEach(g=>leafletMap.removeLayer(g));
   leafletGroups={};
   const features=geo.features||[];
   for(const layer of Object.keys(layers)){
     const group=L.layerGroup();
     L.geoJSON({type:'FeatureCollection',features:features.filter(f=>(f.properties?.layer||'')===layer)},{
       style:f=>{const p=f.properties||{};
         if(layer==='hazard')return{color:'#f87171',weight:2,dashArray:'6 5',fillColor:'#ef4444',fillOpacity:.18};
         if(layer==='routes')return{color:p.colour||p.color||(p.closed?'#f87171':'#2dd4bf'),weight:2.5+Math.min(5,(p.congestion||0)*5),opacity:.92,dashArray:p.closed?'7 6':null};
         return{color:'#f59e0b',weight:2,fillColor:'#f59e0b',fillOpacity:.16};},
       pointToLayer:(f,latlng)=>{const p=f.properties||{};
         const col=layer==='shelters'?'#2dd4bf':layer==='ports'?'#60a5fa':layer==='hazard'?'#f87171':'#f59e0b';
         const r=layer==='zones'?9+Math.min(11,(p.population||0)/160):8;
         return L.circleMarker(latlng,{radius:r,color:'#0b1220',weight:1.6,fillColor:col,fillOpacity:.92});},
       onEachFeature:(f,lyr)=>{const p=f.properties||{};
         const rows=Object.entries(p).filter(([k,v])=>!['layer','colour','color'].includes(k)&&v!=null&&v!=='')
           .map(([k,v])=>`<div><span style="color:#9aa8bf">${esc(titleCase(k))}:</span> <strong>${esc(typeof v==='number'?fmt(v):v)}</strong></div>`).join('');
         lyr.bindPopup(`<strong>${esc(p.name||p.id||titleCase(layer))}</strong>${rows}`);}
     }).addTo(group);
     leafletGroups[layer]=group;
     if(layers[layer])group.addTo(leafletMap);
   }
   setTimeout(()=>leafletMap&&leafletMap.invalidateSize(),80);
 }
 $$('[data-layer-toggle]',view).forEach(btn=>btn.onclick=()=>{
   const l=btn.dataset.layerToggle;layers[l]=!layers[l];
   btn.classList.toggle('on',layers[l]);btn.setAttribute('aria-pressed',String(layers[l]));
   if(leafletGroups&&leafletGroups[l]){layers[l]?leafletGroups[l].addTo(leafletMap):leafletMap.removeLayer(leafletGroups[l]);}
   else{const g=$(`#map-host [data-layer="${l}"]`);if(g)g.style.display=layers[l]?'':'none';}
 });
 sel.onchange=render;
 $('#map-weather').onclick=async e=>{await withBusy(e.currentTarget,async()=>{cache.weather=null;const w=await getWeather(true);
   refreshWeatherChip();toast('Weather updated',`Wind ${fmt1(w.wind_speed_kmh)} km/h · plume drifting ${w.plume_drift?.compass||'—'} (${w.source||'synthetic'}).`);})
   .catch(err=>toast('Weather refresh failed',err.message,'error'));};
 $('#map-run').onclick=async e=>{if(!sel.value)return;
   await withBusy(e.currentTarget,async()=>{await api(`/api/scenarios/${encodeURIComponent(sel.value)}/run`,{method:'POST',body:{use_weather:true}});
     cache.scenarios=null;toast('Scenario run complete','Route congestion has been recoloured.');await render();})
     .catch(err=>toast('Run failed',err.message,'error'));};
 await render();
}

/* ---------- scenarios ---------- */
async function scenarioFormModal(existing=null){
 const [island,policies]=await Promise.all([getIsland(),getPolicies().catch(()=>[])]);
 const hz=existing?.hazard||{};
 const val=(k,d='')=>esc(existing?.[k]??hz[k]??d);
 const sectors=new Set(hz.sector_zone_ids||existing?.sector_zone_ids||[]);
 const m=openModal({title:existing?'Edit scenario':'New scenario',wide:true,
  sub:existing?'Draft scenarios can be edited freely. Changes bump the version.':'Design a hazard, choose the affected sector and pick response strategies.',
  body:`<form id="scenario-form" novalidate>
   <div class="field"><label for="sf-name">Scenario name *</label>
     <input class="input" id="sf-name" value="${val('name')}" placeholder="e.g. North flank ash fall — evening peak" maxlength="120">
     <span class="error-text">Give the scenario a name (at least 3 characters).</span></div>
   <div class="form-grid">
    <div class="field"><label for="sf-hazard">Hazard kind</label><select class="input" id="sf-hazard">
      ${Object.entries(HAZARDS).map(([k,v])=>`<option value="${k}" ${hazardOf(existing||{})===k?'selected':''}>${v.label}</option>`).join('')}</select></div>
    <div class="field"><label for="sf-policy">Attached policy (optional)</label><select class="input" id="sf-policy">
      <option value="">No policy</option>${policies.map(p=>`<option value="${esc(p.id)}" ${existing?.policy_id===p.id?'selected':''}>${esc(p.name)} (v${esc(p.version)})</option>`).join('')}</select></div>
    <div class="field full"><span>Affected sector zones *</span>
      <div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(190px,1fr));gap:9px" id="sf-sectors">
      ${(island.zones||[]).map(z=>`<label class="check"><input type="checkbox" value="${esc(z.id)}" ${sectors.has(z.id)?'checked':''}><span>${esc(z.name||z.id)} <span class="tiny">· ${fmt(z.population)}</span></span></label>`).join('')}
      </div><span class="error-text" id="sf-sector-error">Select at least one sector zone.</span></div>
    <div class="field"><label for="sf-routing">Routing strategy</label><select class="input" id="sf-routing">
      ${['fastest','safest','balanced'].map(s=>`<option value="${s}" ${(existing?.routing_strategy||'balanced')===s?'selected':''}>${titleCase(s)}</option>`).join('')}</select>
      <span class="hint">Fastest minimises time, safest avoids hazard, balanced trades both.</span></div>
    <div class="field"><label for="sf-alloc">Allocation strategy</label><select class="input" id="sf-alloc">
      ${['nearest','capacity_balanced','vulnerable_first'].map(s=>`<option value="${s}" ${(existing?.allocation_strategy||'vulnerable_first')===s?'selected':''}>${titleCase(s)}</option>`).join('')}</select>
      <span class="hint">How evacuees are assigned to shelters and ferries.</span></div>
    <div class="field"><label for="sf-intensity">Peak intensity <span class="mono" id="sf-intensity-val" style="color:var(--ember)"></span></label>
      <input type="range" class="range" id="sf-intensity" min="0.1" max="1" step="0.05" value="${val('max_intensity','0.8')}">
      <span class="hint">0.1 minor event → 1.0 catastrophic.</span></div>
    <div class="field"><label for="sf-peak">Peak tick</label><input class="input" id="sf-peak" type="number" min="0" max="200" value="${val('peak_tick','6')}"></div>
    <div class="field"><label for="sf-start">Start tick</label><input class="input" id="sf-start" type="number" min="0" max="200" value="${val('start_tick','0')}"></div>
    <div class="field"><label for="sf-max">Max ticks</label><input class="input" id="sf-max" type="number" min="5" max="500" value="${val('max_ticks','60')}"></div>
    <div class="field"><label for="sf-seed">Random seed</label><input class="input" id="sf-seed" type="number" value="${val('seed','42')}">
      <span class="hint">Same seed + same design = reproducible run.</span></div>
   </div></form>`,
  foot:`<button class="btn btn-ghost" data-close>Cancel</button>
        <button class="btn btn-primary" id="sf-submit">${icon(existing?'save':'plus',16)} ${existing?'Save changes':'Create scenario'}</button>`});
 const range=$('#sf-intensity',m);
 const syncRange=()=>{const p=((range.value-range.min)/(range.max-range.min))*100;range.style.setProperty('--fill',p+'%');
   $('#sf-intensity-val',m).textContent=Number(range.value).toFixed(2);};
 range.oninput=syncRange;syncRange();
 $('#sf-submit',m).onclick=async e=>{
   const name=$('#sf-name',m).value.trim();
   const sectorIds=$$('#sf-sectors input:checked',m).map(i=>i.value);
   let ok=true;
   $('#sf-name',m).closest('.field').classList.toggle('invalid',name.length<3);if(name.length<3)ok=false;
   $('#sf-sector-error',m).style.display=sectorIds.length?'none':'block';if(!sectorIds.length)ok=false;
   if(!ok)return;
   const payload={name,hazard_kind:$('#sf-hazard',m).value,sector_zone_ids:sectorIds,
     routing_strategy:$('#sf-routing',m).value,allocation_strategy:$('#sf-alloc',m).value,
     max_intensity:Number(range.value),peak_tick:Number($('#sf-peak',m).value||6),
     start_tick:Number($('#sf-start',m).value||0),max_ticks:Number($('#sf-max',m).value||60),
     seed:Number($('#sf-seed',m).value||42)};
   const policyId=$('#sf-policy',m).value;if(policyId)payload.policy_id=policyId;
   await withBusy(e.currentTarget,async()=>{
     if(existing){await api(`/api/scenarios/${encodeURIComponent(existing.id)}`,{method:'PATCH',body:payload});
       toast('Scenario updated',`“${name}” saved.`);}
     else{await api('/api/scenarios',{method:'POST',body:payload});toast('Scenario created',`“${name}” is ready to validate and run.`);}
     cache.scenarios=null;closeModal();router();
   }).catch(err=>toast(existing?'Update failed':'Create failed',err.message,'error'));
 };
}
async function pageScenarios(view){
 view.innerHTML=`<div class="toolbar fade-up">
   <label class="search-box">${icon('search',17)}<input id="sc-search" type="search" placeholder="Search scenarios…" aria-label="Search scenarios"></label>
   <div role="group" aria-label="Filter by state" id="sc-filters" style="display:flex;gap:8px;flex-wrap:wrap"></div>
   <span class="spacer"></span>
   <label class="sr-only" for="sc-sort">Sort scenarios</label>
   <select class="input" id="sc-sort" style="width:auto"><option value="name">Sort: Name</option>
     <option value="state">Sort: State</option><option value="hazard">Sort: Hazard</option><option value="version">Sort: Version</option></select>
   <button class="btn btn-primary" id="sc-new" ${gate('create_scenario','create scenario')}>${icon('plus',16)} New scenario</button></div>
  <div id="sc-body">${skeletonGrid(3,170)}</div>`;
 $('#sc-new').onclick=()=>scenarioFormModal().catch(e=>toast('Could not open form',e.message,'error'));
 let scenarios;
 try{scenarios=await getScenarios(true);}
 catch(e){$('#sc-body').innerHTML=errorCard(e.message,'sc-retry');$('#sc-retry').onclick=router;return;}
 const preset=sessionStorage.getItem('aeolian-scenario-search');sessionStorage.removeItem('aeolian-scenario-search');
 if(preset)$('#sc-search').value=preset;
 let stateFilter='all';
 const states=['all',...new Set(scenarios.map(s=>s.state||'draft'))];
 const renderFilters=()=>{$('#sc-filters').innerHTML=states.map(st=>`<button class="pill-toggle ${stateFilter===st?'on':''}" data-state="${esc(st)}" aria-pressed="${stateFilter===st}">${st==='all'?'All':esc(titleCase(st))}<span class="count">${st==='all'?scenarios.length:scenarios.filter(s=>s.state===st).length}</span></button>`).join('');
   $$('#sc-filters [data-state]').forEach(b=>b.onclick=()=>{stateFilter=b.dataset.state;renderFilters();render();});};
 function render(){
   const q=$('#sc-search').value.trim().toLowerCase(),sort=$('#sc-sort').value;
   let rows=scenarios.filter(s=>(stateFilter==='all'||s.state===stateFilter)&&(!q||s.name.toLowerCase().includes(q)||hazardOf(s).includes(q)));
   rows.sort((a,b)=>sort==='version'?(b.version||0)-(a.version||0):sort==='hazard'?hazardOf(a).localeCompare(hazardOf(b)):sort==='state'?String(a.state).localeCompare(b.state):a.name.localeCompare(b.name));
   if(!rows.length){$('#sc-body').innerHTML=emptyState('layers',scenarios.length?'No scenarios match':'No scenarios yet',
     scenarios.length?'Try a different search or state filter.':'Design your first evacuation scenario — pick a hazard, a sector and a strategy.',
     can('create_scenario')?`<button class="btn btn-primary" id="sc-empty-new">${icon('plus',16)} New scenario</button>`:'');
     const b=$('#sc-empty-new');if(b)b.onclick=()=>scenarioFormModal();return;}
   $('#sc-body').innerHTML=`<div class="table-wrap fade-up"><table class="data"><thead><tr>
     <th>Scenario</th><th>State</th><th>Strategies</th><th>Policy</th><th>Version</th><th style="text-align:right">Actions</th></tr></thead>
     <tbody>${rows.map(s=>{const hz=HAZARDS[hazardOf(s)]||HAZARDS.ash_fall;const draft=(s.state||'draft')==='draft';
      return `<tr><td><div style="display:flex;gap:12px;align-items:center"><span class="hazard-ico ${esc(hazardOf(s))}">${icon(hz.icon,19)}</span>
        <div><div class="cell-title">${esc(s.name)}</div><div class="cell-sub">${esc(hz.label)} · peak ${fmt1(s.hazard?.max_intensity)} · sectors ${(s.hazard?.sector_zone_ids||[]).length}</div></div></div></td>
       <td>${stateBadge(s.state)}</td>
       <td><div>${esc(titleCase(s.routing_strategy))} routing</div><div class="cell-sub">${esc(titleCase(s.allocation_strategy))} allocation</div></td>
       <td>${s.has_policy||s.policy_id?'<span class="badge badge-violet">Attached</span>':'<span class="muted small">None</span>'}</td>
       <td class="mono">v${esc(s.version??1)}</td>
       <td><div class="row-actions">
        <button class="btn btn-primary btn-sm" data-act="run" data-id="${esc(s.id)}" ${gate('run','run')}>${icon('play',14)} Run</button>
        ${s.has_result?`<a class="btn btn-secondary btn-sm" href="#/simulation/${encodeURIComponent(s.id)}">Results</a>`:''}
        ${draft?`<button class="btn btn-ghost btn-sm" data-act="validate" data-id="${esc(s.id)}" ${gate('validate','validate')}>Validate</button>`:''}
        <button class="icon-btn" data-act="edit" data-id="${esc(s.id)}" aria-label="Edit ${esc(s.name)}" ${draft?gate('update_scenario','update scenario'):`disabled title="Only draft scenarios can be edited — clone this scenario to change it."`}>${icon('edit',16)}</button>
        <button class="icon-btn" data-act="clone" data-id="${esc(s.id)}" aria-label="Clone ${esc(s.name)}" ${gate('create_scenario','create scenario')} title="Clone">${icon('copy',16)}</button>
        <button class="icon-btn" data-act="policy" data-id="${esc(s.id)}" aria-label="Attach policy to ${esc(s.name)}" ${gate('update_scenario','update scenario')} title="Attach policy">${icon('code',16)}</button>
        <button class="icon-btn danger" data-act="delete" data-id="${esc(s.id)}" aria-label="Delete ${esc(s.name)}" ${gate('delete_scenario','delete scenario')} title="Delete">${icon('trash',16)}</button>
       </div></td></tr>`;}).join('')}</tbody></table></div>`;
   $$('#sc-body [data-act]').forEach(btn=>btn.onclick=()=>scenarioAction(btn,scenarios));
 }
 renderFilters();render();
 $('#sc-search').oninput=render;$('#sc-sort').onchange=render;
 if(sessionStorage.getItem('aeolian-open-create')==='1'){sessionStorage.removeItem('aeolian-open-create');
   if(can('create_scenario'))scenarioFormModal().catch(()=>{});}
}
async function scenarioAction(btn,scenarios){
 const id=btn.dataset.id,act=btn.dataset.act,sc=scenarios.find(s=>s.id===id);
 try{
  if(act==='run'){sessionStorage.setItem('aeolian-autorun',id);location.hash='#/simulation/'+encodeURIComponent(id);}
  else if(act==='validate'){await withBusy(btn,async()=>{const r=await api(`/api/scenarios/${encodeURIComponent(id)}/validate`,{method:'POST',body:{}});
    cache.scenarios=null;toast('Scenario validated',r?.state?('State: '+titleCase(r.state)+'.'):'Ready to run.');router();});}
  else if(act==='edit'){const detail=await api(`/api/scenarios/${encodeURIComponent(id)}`).catch(()=>sc);
    await scenarioFormModal({...sc,...detail,...(detail?.scenario||{})});}
  else if(act==='clone'){const m=openModal({title:'Clone scenario',sub:'The copy starts as a fresh draft you can edit.',
    body:`<div class="field"><label for="clone-name">Name for the copy</label><input class="input" id="clone-name" value="${esc((sc?.name||'Scenario')+' (copy)')}"></div>`,
    foot:`<button class="btn btn-ghost" data-close>Cancel</button><button class="btn btn-primary" id="clone-go">${icon('copy',15)} Clone</button>`});
    $('#clone-go',m).onclick=async e=>{await withBusy(e.currentTarget,async()=>{
      await api(`/api/scenarios/${encodeURIComponent(id)}/clone`,{method:'POST',body:{name:$('#clone-name',m).value.trim()||undefined}});
      cache.scenarios=null;closeModal();toast('Scenario cloned','Edit the draft copy to explore a variant.');router();});};}
  else if(act==='policy'){const policies=await getPolicies(true);
    const m=openModal({title:'Attach policy',sub:`Choose a stored policy for “${sc?.name||id}”. It will fire during runs.`,
     body:policies.length?`<div class="field"><label for="attach-policy">Policy</label><select class="input" id="attach-policy">
       ${policies.map(p=>`<option value="${esc(p.id)}" ${sc?.policy_id===p.id?'selected':''}>${esc(p.name)} (v${esc(p.version)})</option>`).join('')}</select></div>`
       :'<p class="muted">No policies stored yet. Create one in the Policy Studio first.</p>',
     foot:`<button class="btn btn-ghost" data-close>Cancel</button>${policies.length?`<button class="btn btn-primary" id="attach-go">${icon('check',15)} Attach policy</button>`:`<a class="btn btn-primary" href="#/policies" data-close-link>Open Policy Studio</a>`}`});
    const link=$('[data-close-link]',m);if(link)link.onclick=closeModal;
    const go=$('#attach-go',m);if(go)go.onclick=async e=>{await withBusy(e.currentTarget,async()=>{
      await api(`/api/scenarios/${encodeURIComponent(id)}/policy`,{method:'POST',body:{policy_id:$('#attach-policy',m).value}});
      cache.scenarios=null;closeModal();toast('Policy attached','It will be evaluated on every tick of the next run.');router();});};}
  else if(act==='delete'){if(await confirmModal({title:'Delete scenario?',danger:true,confirmLabel:'Delete scenario',
      message:`“${sc?.name||id}” and its stored result will be permanently deleted. This cannot be undone.`})){
    await api(`/api/scenarios/${encodeURIComponent(id)}`,{method:'DELETE'});cache.scenarios=null;
    toast('Scenario deleted',`“${sc?.name||id}” has been removed.`);router();}}
 }catch(e){toast('Action failed',e.message,'error');}
}

/* ---------- simulation / results ---------- */
async function pageSimulation(scenarioId){
 const view=$('#view');
 view.innerHTML=`<div class="toolbar fade-up">
   <div class="field" style="margin:0;min-width:260px"><label class="sr-only" for="sim-picker">Choose scenario</label>
     <select class="input" id="sim-picker"><option value="">Choose a scenario…</option></select></div>
   <label class="switch"><input type="checkbox" id="sim-weather" checked><span class="track"></span>Use live weather</label>
   <div class="field" style="margin:0;min-width:210px"><label class="sr-only" for="sim-policy">Policy for run</label>
     <select class="input" id="sim-policy"><option value="">Attached / no policy</option></select></div>
   <span class="spacer"></span>
   <span id="sim-exports" style="display:flex;gap:8px"></span>
   <button class="btn btn-primary" id="sim-run" ${gate('run','run')} disabled>${icon('play',16)} Run simulation</button></div>
  <div id="sim-body">${skeletonGrid(4)}</div>`;
 let scenarios,policies,island;
 try{[scenarios,policies,island]=await Promise.all([getScenarios(true),getPolicies().catch(()=>[]),getIsland()]);}
 catch(e){$('#sim-body').innerHTML=errorCard(e.message,'sim-retry');$('#sim-retry').onclick=router;return;}
 const picker=$('#sim-picker');
 picker.innerHTML='<option value="">Choose a scenario…</option>'+scenarios.map(s=>`<option value="${esc(s.id)}" ${s.id===scenarioId?'selected':''}>${esc(s.name)} — ${esc(titleCase(s.state))}${s.has_result?' · has result':''}</option>`).join('');
 $('#sim-policy').innerHTML='<option value="">Attached / no policy</option>'+policies.map(p=>`<option value="${esc(p.id)}">${esc(p.name)} (v${esc(p.version)})</option>`).join('');
 picker.onchange=()=>{if(picker.value)location.hash='#/simulation/'+encodeURIComponent(picker.value);};
 const runBtn=$('#sim-run');
 if(scenarioId&&can('run'))runBtn.disabled=false;
 let result=null;
 async function doRun(){
   if(!scenarioId)return;
   $('#sim-body').innerHTML=skeletonGrid(4)+'<div class="skeleton section-gap" style="min-height:320px"></div>';
   try{const body={use_weather:$('#sim-weather').checked};
     const pid=$('#sim-policy').value;if(pid)body.policy_id=pid;
     result=await api(`/api/scenarios/${encodeURIComponent(scenarioId)}/run`,{method:'POST',body});
     cache.scenarios=null;toast('Simulation complete',`Evacuated ${pct(result.metrics?.evacuation_rate)} in ${fmt(result.metrics?.evacuation_time_ticks)} ticks.`);
     renderResult();
   }catch(e){$('#sim-body').innerHTML=errorCard(e.message,'sim-run-retry');
     const r=$('#sim-run-retry');if(r)r.onclick=doRun;}
 }
 runBtn.onclick=async e=>{const old=e.currentTarget.innerHTML;e.currentTarget.disabled=true;
   e.currentTarget.innerHTML='<span class="spinner"></span> Running…';await doRun();
   if(document.body.contains(runBtn)){runBtn.disabled=!can('run');runBtn.innerHTML=old;}};
 function renderExports(){
   $('#sim-exports').innerHTML=scenarioId&&result?['json','csv','ics'].map(f=>
     `<button class="btn btn-secondary btn-sm" data-export="${f}" ${gate('export','export')}>${icon(f==='ics'?'calendar':'download',14)} ${f==='ics'?'iCal':f.toUpperCase()}</button>`).join(''):'';
   $$('#sim-exports [data-export]').forEach(b=>b.onclick=async()=>{await withBusy(b,async()=>{
     await downloadExport(scenarioId,b.dataset.export);toast('Export downloaded',b.dataset.export.toUpperCase()+' file saved.');})
     .catch(e=>toast('Export failed',e.message,'error'));});
 }
 function renderResult(){
   renderExports();
   if(!result)return;
   const m=result.metrics||{},tl=result.timeline||[];
   const shelterCap={};(island.shelters||[]).forEach(s=>shelterCap[s.id]=s);
   const kpis=[
    ['zap','Evacuation time',fmt(m.evacuation_time_ticks)+'<small> ticks</small>',fmt(m.ticks_run)+' ticks simulated'],
    ['users','Evacuated',fmt(m.evacuated),pct(m.evacuation_rate)+' of '+fmt(m.total_population)+' people'],
    ['home','Sheltered / ferried',fmt(m.sheltered)+' <small>/ '+fmt(m.ferried)+'</small>','in shelters / off-island by ferry'],
    ['alert','Unassigned',fmt(m.unassigned),m.unassigned>0?'people without shelter or ferry':'everyone placed'],
    ['shield','Vulnerable coverage',pct(m.vulnerable_coverage),'of vulnerable residents reached safety'],
    ['code','Policy firings',fmt(m.policy_firing_count??(result.policy_firings||[]).length),m.policy_name?('policy: '+m.policy_name):'no policy attached'],
   ];
   $('#sim-body').innerHTML=`
    <div class="grid grid-kpi">${kpis.map(([i,l,v,s])=>`<article class="card kpi card-hover fade-up">
      <div class="kpi-label">${icon(i,16)} ${l}</div><div class="kpi-value" style="font-size:29px">${v}</div><div class="kpi-sub">${esc(s)}</div></article>`).join('')}</div>
    <section class="card section-gap fade-up" style="padding:0;overflow:hidden" aria-label="Replay">
      <div class="card-head" style="padding:20px 22px 0"><div><h3>Evacuation replay — ${esc(result.scenario_name||'')}</h3>
        <p>Scrub the timeline or press play to watch shelters fill and ferries depart.</p></div>
        ${result.weather?`<span class="badge ${result.weather.source==='open-meteo'?'badge-teal':'badge-ember'}">${icon('wind',13)} ${fmt1(result.weather.wind_speed_kmh)} km/h · ${esc(result.weather.source||'synthetic')}</span>`:''}</div>
      <div class="chart-wrap" style="padding:6px 18px 0">${areaChart(tl,m.total_population,tl[0]?.tick??0)}</div>
      <div class="replay-bar">
        <button class="play-btn" id="replay-play" aria-label="Play replay">${icon('play',24)}</button>
        <span class="tick-readout" id="replay-tick">tick 0 <small>/ ${fmt(tl[tl.length-1]?.tick??0)}</small></span>
        <input type="range" class="range" id="replay-scrub" min="0" max="${Math.max(tl.length-1,0)}" step="1" value="0" style="flex:1;min-width:160px" aria-label="Scrub timeline">
        <label class="sr-only" for="replay-speed">Replay speed</label>
        <select class="input" id="replay-speed" style="width:auto"><option value="900">0.5×</option><option value="450" selected>1×</option><option value="200">2×</option><option value="90">4×</option></select>
      </div>
      <div style="padding:0 22px 22px" id="replay-stats"></div>
    </section>
    <div class="grid grid-2 section-gap">
      <section class="card fade-up"><div class="card-head"><div><h3>Shelter loads</h3><p>Occupancy at the replay tick vs capacity.</p></div></div>
        <div id="shelter-bars"></div></section>
      <section class="card fade-up"><div class="card-head"><div><h3>Bottleneck routes</h3><p>Highest congestion seen during the run.</p></div></div>
        ${(m.bottleneck_routes||[]).length?`<div class="list">${m.bottleneck_routes.map(b=>`<div class="list-item">
          <span class="hazard-ico" style="width:38px;height:38px;flex-basis:38px">${icon('route',18)}</span>
          <div class="grow"><div class="cell-title mono" style="font-size:13.5px">${esc(b.route_id)}</div>
          <div class="progress red" style="margin-top:7px"><i style="width:${Math.min(100,(b.max_congestion||0)*100)}%"></i></div></div>
          <div style="text-align:right"><div class="mono" style="font-weight:700">${pct(b.max_congestion)}</div><div class="cell-sub">${fmt(b.total_flow)} people</div></div></div>`).join('')}</div>`
        :'<p class="muted small">No significant bottlenecks — traffic flowed freely.</p>'}</section>
      <section class="card fade-up"><div class="card-head"><div><h3>Alerts during run</h3><p>Warnings raised by the simulation.</p></div>
        <a class="btn btn-ghost btn-sm" href="#/alerts">All alerts</a></div>
        ${(result.alerts||[]).length?`<div class="log-list">${result.alerts.map(al=>`<div class="log-item"><span class="log-tick">tick ${fmt(al.tick)}</span>
          <div style="flex:1">${esc(al.message)}${al.zone_id?` <span class="tiny">· ${esc(al.zone_id)}</span>`:''}</div>${levelBadge(al.level)}</div>`).join('')}</div>`
        :'<p class="muted small">No alerts were raised during this run.</p>'}</section>
      <section class="card fade-up"><div class="card-head"><div><h3>Policy firings</h3><p>Rules that triggered, tick by tick.</p></div>
        <a class="btn btn-ghost btn-sm" href="#/policies">Policy Studio</a></div>
        ${(result.policy_firings||[]).length?`<div class="log-list">${result.policy_firings.map(f=>`<div class="log-item"><span class="log-tick">tick ${fmt(f.tick)}</span>
          <div style="flex:1"><span class="mono" style="font-size:12.5px">${esc(f.rule||f.condition||'rule')}</span>
          <div class="cell-sub">${esc(f.action||f.description||'')}</div></div></div>`).join('')}</div>`
        :'<p class="muted small">No policy rules fired. Attach a policy in the Policy Studio to automate responses.</p>'}</section>
    </div>`;
   /* replay controller */
   let idx=0,playing=false,timer=null;
   const scrub=$('#replay-scrub'),playBtn=$('#replay-play');
   function paint(){
     const t=tl[idx]||{tick:0,evacuated:0,sheltered:0,ferried:0,in_transit:0,waiting:0,shelter_loads:{}};
     $('#replay-tick').innerHTML=`tick ${fmt(t.tick)} <small>/ ${fmt(tl[tl.length-1]?.tick??0)}</small>`;
     scrub.value=idx;scrub.style.setProperty('--fill',(tl.length>1?idx/(tl.length-1)*100:100)+'%');
     const total=m.total_population||1;
     const rows=[['Evacuated',t.evacuated,''],['Sheltered',t.sheltered,'teal'],['Ferried off-island',t.ferried,'blue'],
       ['In transit',t.in_transit,''],['Still waiting',t.waiting,'red']];
     $('#replay-stats').innerHTML=rows.map(([l,v,c])=>`<div class="bar-row"><span>${l}</span>
       <span class="progress ${c}"><i style="width:${Math.min(100,(v||0)/total*100)}%"></i></span>
       <span class="bar-val">${fmt(v)}</span></div>`).join('')+
       (t.hazard_max_intensity!=null?`<p class="tiny" style="margin-top:8px">Hazard intensity at tick ${fmt(t.tick)}: <span class="mono">${fmt1(t.hazard_max_intensity*100)}%</span>${(t.policy_firings||[]).length?` · ${(t.policy_firings||[]).length} policy firing(s) this tick`:''}</p>`:'');
     const loads=t.shelter_loads||m.shelter_loads||{};
     $('#shelter-bars').innerHTML=Object.keys(loads).length?Object.entries(loads).map(([id,n])=>{
       const cap=shelterCap[id]?.capacity||0,ratio=cap?n/cap:0;
       return `<div class="bar-row"><span title="${esc(id)}">${esc(shelterCap[id]?.name||id)}</span>
        <span class="progress ${ratio>0.92?'red':ratio>0.7?'':'teal'}"><i style="width:${Math.min(100,ratio*100)}%"></i></span>
        <span class="bar-val">${fmt(n)}${cap?' / '+fmt(cap):''}</span></div>`;}).join('')
       :'<p class="muted small">No shelter occupancy recorded.</p>';
     const chart=$('.chart-wrap svg');
     if(chart&&tl.length){const w=860,padL=8,padR=8,padT=16,padB=26,h=240;
       const maxTick=Math.max(...tl.map(x=>x.tick),1),maxY=Math.max(m.total_population||0,...tl.map(x=>x.evacuated||0),1);
       const x=padL+(t.tick/maxTick)*(w-padL-padR),y=h-padB-((t.evacuated||0)/maxY)*(h-padT-padB);
       const ph=$('#chart-playhead'),pd=$('#chart-playdot');
       if(ph){ph.setAttribute('x1',x);ph.setAttribute('x2',x);}if(pd){pd.setAttribute('cx',x);pd.setAttribute('cy',y);}}
   }
   function stop(){playing=false;if(timer)clearInterval(timer);timer=null;
     playBtn.innerHTML=icon('play',24);playBtn.setAttribute('aria-label','Play replay');}
   function play(){if(idx>=tl.length-1)idx=0;playing=true;
     playBtn.innerHTML=icon('pause',24);playBtn.setAttribute('aria-label','Pause replay');
     timer=setInterval(()=>{idx++;if(idx>=tl.length-1){idx=tl.length-1;paint();stop();return;}paint();},
       Number($('#replay-speed').value));timers.push(timer);}
   playBtn.onclick=()=>playing?stop():play();
   scrub.oninput=()=>{stop();idx=Number(scrub.value);paint();};
   $('#replay-speed').onchange=()=>{if(playing){stop();play();}};
   paint();
   if(!reducedMotion&&tl.length>1)setTimeout(()=>{if(document.body.contains(playBtn)&&!playing)play();},650);
 }
 if(!scenarioId){
   $('#sim-body').innerHTML=emptyState('play','Pick a scenario to simulate',
     scenarios.length?'Choose a scenario above, then run it to see evacuation time, shelter loads, bottlenecks and policy firings — with a full animated replay.'
       :'There are no scenarios yet. Create one first, then come back to run it.',
     scenarios.length?'':`<a class="btn btn-primary" href="#/scenarios">${icon('plus',16)} Go to scenarios</a>`);
   return;
 }
 const autorun=sessionStorage.getItem('aeolian-autorun');sessionStorage.removeItem('aeolian-autorun');
 if(autorun===scenarioId&&can('run')){await doRun();return;}
 try{result=await api(`/api/scenarios/${encodeURIComponent(scenarioId)}/result`);renderResult();}
 catch(e){$('#sim-body').innerHTML=emptyState('play','No result yet for this scenario',
   'Run the simulation to generate evacuation metrics, a tick-by-tick replay, shelter loads and bottleneck analysis.',
   `<button class="btn btn-primary btn-lg" id="sim-empty-run" ${gate('run','run')}>${icon('play',17)} Run simulation now</button>`);
   const b=$('#sim-empty-run');if(b)b.onclick=()=>runBtn.click();}
}

/* ---------- compare ---------- */
async function pageCompare(view){
 view.innerHTML=`<div class="card fade-up">
   <div class="card-head"><div><h3>Compare evacuation outcomes</h3>
     <p>Run two scenarios head-to-head, or test a single what-if change against a baseline.</p></div>
     <div class="seg" role="group" aria-label="Comparison mode">
       <button id="cmp-mode-pair" class="on">Two scenarios</button><button id="cmp-mode-whatif">What-if</button></div></div>
   <div id="cmp-controls">${skeletonGrid(2,64)}</div>
   <div style="margin-top:18px;display:flex;gap:12px;flex-wrap:wrap">
     <button class="btn btn-primary btn-lg" id="cmp-run" ${gate('compare','compare')}>${icon('columns',17)} Run comparison</button>
     <span class="muted small" style="align-self:center">Both sides are simulated fresh, so results are always comparable.</span></div>
  </div>
  <div id="cmp-body" class="section-gap">${emptyState('columns','No comparison yet','Pick two scenarios — or a what-if variant — and run the comparison to see deltas for evacuation time, coverage and shelter pressure.')}</div>`;
 let scenarios,island;
 try{[scenarios,island]=await Promise.all([getScenarios(true),getIsland()]);}
 catch(e){$('#cmp-controls').innerHTML=errorCard(e.message,'cmp-retry');$('#cmp-retry').onclick=router;return;}
 if(scenarios.length<1){$('#cmp-controls').innerHTML='<p class="muted">Create at least one scenario before comparing. <a href="#/scenarios">Go to scenarios</a></p>';$('#cmp-run').disabled=true;return;}
 const opts=sel=>scenarios.map(s=>`<option value="${esc(s.id)}" ${s.id===sel?'selected':''}>${esc(s.name)}</option>`).join('');
 let mode='pair';
 function controls(){
   if(mode==='pair'){
     $('#cmp-controls').innerHTML=`<div style="display:grid;grid-template-columns:1fr auto 1fr;gap:16px;align-items:end">
       <div class="field" style="margin:0"><label for="cmp-a">Baseline scenario</label><select class="input" id="cmp-a">${opts(scenarios[0].id)}</select></div>
       <button class="icon-btn" id="cmp-swap" aria-label="Swap scenarios" title="Swap" style="width:44px;height:44px;border-radius:50%">${icon('swap',19)}</button>
       <div class="field" style="margin:0"><label for="cmp-b">Challenger scenario</label><select class="input" id="cmp-b">${opts(scenarios[1]?.id||scenarios[0].id)}</select></div></div>`;
     $('#cmp-swap').onclick=()=>{const a=$('#cmp-a'),b=$('#cmp-b');[a.value,b.value]=[b.value,a.value];};
   }else{
     $('#cmp-controls').innerHTML=`<div class="form-grid">
       <div class="field"><label for="cmp-base">Base scenario</label><select class="input" id="cmp-base">${opts(scenarios[0].id)}</select></div>
       <div class="field"><label for="cmp-variant">What-if change</label><select class="input" id="cmp-variant">
         <option value="add_ferry">Add ferry capacity</option><option value="close_route">Close a route</option>
         <option value="open_shelter">Open an extra shelter</option></select></div>
       <div class="field full" id="cmp-param-wrap"></div></div>`;
     const param=()=>{const v=$('#cmp-variant').value;
       $('#cmp-param-wrap').innerHTML=v==='add_ferry'
         ?`<label for="cmp-capacity">Extra ferry capacity per tick</label><input class="input" id="cmp-capacity" type="number" min="10" max="2000" step="10" value="150">`
         :v==='close_route'
         ?`<label for="cmp-route">Route to close</label><select class="input" id="cmp-route">${(island.routes||[]).map(r=>`<option value="${esc(r.id)}">${esc(r.id)} · ${esc(r.source_id)} → ${esc(r.dest_id)} (${esc(r.mode||'road')})</option>`).join('')}</select>`
         :`<label for="cmp-shelter">Shelter to open</label><select class="input" id="cmp-shelter">${(island.shelters||[]).map(s=>`<option value="${esc(s.id)}">${esc(s.name||s.id)} · capacity ${fmt(s.capacity)}${s.open===false?' · currently closed':''}</option>`).join('')}</select>`;};
     $('#cmp-variant').onchange=param;param();
   }
 }
 const setMode=m=>{mode=m;$('#cmp-mode-pair').classList.toggle('on',m==='pair');$('#cmp-mode-whatif').classList.toggle('on',m==='whatif');controls();};
 $('#cmp-mode-pair').onclick=()=>setMode('pair');
 $('#cmp-mode-whatif').onclick=()=>setMode('whatif');
 controls();
 $('#cmp-run').onclick=async e=>{
   let body;
   if(mode==='pair'){const a=$('#cmp-a').value,b=$('#cmp-b').value;
     if(a===b){toast('Pick two different scenarios','Comparing a scenario with itself tells us nothing.','warn');return;}
     body={scenario_ids:[a,b]};}
   else{const v=$('#cmp-variant').value;
     const params=v==='add_ferry'?{capacity:Number($('#cmp-capacity').value||150)}
       :v==='close_route'?{route_id:$('#cmp-route').value}:{shelter_id:$('#cmp-shelter').value};
     body={base_id:$('#cmp-base').value,variant:v,params};}
   $('#cmp-body').innerHTML=skeletonGrid(2,320);
   await withBusy(e.currentTarget,async()=>{
     const data=await api('/api/compare',{method:'POST',body});
     renderComparison(data,island);
   }).catch(err=>{$('#cmp-body').innerHTML=errorCard(err.message);toast('Comparison failed',err.message,'error');});
 };
}
function renderComparison(data,island){
 const rows=data.scenarios||[];
 if(rows.length<2){$('#cmp-body').innerHTML=emptyState('columns','Comparison returned one side','The API returned fewer than two results — try different scenarios.');return;}
 const [base,chall]=rows,bm=base.metrics||{},cm=chall.metrics||{};
 const shelterName=id=>(island.shelters||[]).find(s=>s.id===id)?.name||id;
 const defs=[
  ['Evacuation time (ticks)','evacuation_time_ticks',false,v=>fmt(v)],
  ['Evacuated people','evacuated',true,v=>fmt(v)],
  ['Evacuation rate','evacuation_rate',true,v=>pct(v,1)],
  ['Unassigned people','unassigned',false,v=>fmt(v)],
  ['Vulnerable coverage','vulnerable_coverage',true,v=>pct(v,1)],
  ['Sheltered','sheltered',true,v=>fmt(v)],
  ['Ferried off-island','ferried',true,v=>fmt(v)],
 ];
 const deltaChip=(key,higherBetter,format)=>{const b=bm[key],c=cm[key];
   if(b==null||c==null||b===c)return '<span class="delta flat">±0</span>';
   const diff=c-b,good=higherBetter?diff>0:diff<0;
   const shown=(key.includes('rate')||key.includes('coverage'))?((diff<=1&&diff>=-1)?(diff*100).toFixed(1)+' pts':diff.toFixed(1)):fmt(Math.round(diff));
   return `<span class="delta ${good?'good':'bad'}">${diff>0?'+':''}${shown}</span>`;};
 const barPair=(label,bv,cv,format)=>{const max=Math.max(bv||0,cv||0,1);
   return `<div style="margin-bottom:18px"><div class="cell-title" style="margin-bottom:9px">${esc(label)}</div>
    ${[[base.scenario_name,bv,''],[chall.scenario_name,cv,'teal']].map(([n,v,c])=>`<div class="bar-row" style="grid-template-columns:170px 1fr 70px">
      <span class="small" style="white-space:nowrap;overflow:hidden;text-overflow:ellipsis" title="${esc(n)}">${esc(n)}</span>
      <span class="progress ${c}"><i style="width:${(v||0)/max*100}%"></i></span><span class="bar-val">${format(v)}</span></div>`).join('')}</div>`;};
 const shelterIds=[...new Set([...Object.keys(base.shelter_loads||{}),...Object.keys(chall.shelter_loads||{})])];
 const verdict=(cm.evacuation_time_ticks<bm.evacuation_time_ticks&&cm.unassigned<=bm.unassigned)
   ?`“${chall.scenario_name}” evacuates faster without leaving more people unassigned.`
   :(cm.unassigned<bm.unassigned?`“${chall.scenario_name}” leaves fewer people unassigned.`
   :(bm.evacuation_time_ticks<=cm.evacuation_time_ticks?`The baseline “${base.scenario_name}” still performs best overall.`:'Results are mixed — check the deltas below.'));
 $('#cmp-body').innerHTML=`
  <div class="banner teal fade-up" style="margin-bottom:18px">${icon('check',20)}<div><strong>Verdict:</strong> ${esc(verdict)}</div></div>
  <div style="display:grid;grid-template-columns:1fr auto 1fr;gap:16px;align-items:stretch;margin-bottom:18px">
    ${[base,chall].map((r,i)=>`<article class="card card-hover fade-up" style="text-align:center">
      <span class="badge ${i?'badge-teal':'badge-ember'}">${i?'Challenger':'Baseline'}</span>
      <h3 style="margin:11px 0 4px">${esc(r.scenario_name)}</h3>
      <div class="kpi-value" style="font-size:38px">${fmt(r.metrics?.evacuation_time_ticks)}<small> ticks</small></div>
      <div class="kpi-sub">${pct(r.metrics?.evacuation_rate,1)} evacuated · ${fmt(r.metrics?.unassigned)} unassigned</div>
      <a class="btn btn-ghost btn-sm" style="margin-top:12px" href="#/simulation/${encodeURIComponent(r.scenario_id)}">Open simulation</a></article>`).join('<div class="vs-badge" style="align-self:center">VS</div>')}
  </div>
  <div class="grid grid-2">
   <section class="card fade-up"><div class="card-head"><div><h3>Metric deltas</h3><p>Challenger vs baseline — green is better.</p></div></div>
     <div class="table-wrap" style="box-shadow:none"><table class="data" style="min-width:0"><thead><tr><th>Metric</th><th>Baseline</th><th>Challenger</th><th>Delta</th></tr></thead>
     <tbody>${defs.map(([label,key,hb,format])=>`<tr><td>${esc(label)}</td><td class="mono">${format(bm[key])}</td>
       <td class="mono" style="font-weight:700">${format(cm[key])}</td><td>${deltaChip(key,hb,format)}</td></tr>`).join('')}</tbody></table></div></section>
   <section class="card fade-up"><div class="card-head"><div><h3>Head-to-head</h3><p>Evacuation time and people moved.</p></div></div>
     ${barPair('Evacuation time (ticks — lower is better)',bm.evacuation_time_ticks,cm.evacuation_time_ticks,v=>fmt(v))}
     ${barPair('Evacuated people (higher is better)',bm.evacuated,cm.evacuated,v=>fmt(v))}
     ${barPair('Unassigned people (lower is better)',bm.unassigned,cm.unassigned,v=>fmt(v))}
     <div class="card-head" style="margin-top:8px"><div><h3>Shelter loads</h3><p>Baseline vs challenger occupancy.</p></div></div>
     ${shelterIds.length?shelterIds.map(id=>barPair(shelterName(id),(base.shelter_loads||{})[id]||0,(chall.shelter_loads||{})[id]||0,v=>fmt(v))).join(''):'<p class="muted small">No shelter load data returned.</p>'}
   </section>
  </div>`;
}

/* ---------- policy studio ---------- */
const POLICY_TEMPLATE=`# Aeolian Shield policy -- synthetic training simulator only.
POLICY my_response
WHEN hazard.ash_fall >= 0.70 THEN CLOSE route r-south-port
WHEN tick >= 3 THEN OPEN shelter west-hall
WHEN unassigned > 500 THEN ALERT warning "many unassigned"
WHEN congestion.r-central-hill >= 0.90 THEN ADD FERRY 100
PRIORITISE vulnerable FIRST
ALLOCATE BY capacity_balanced WHERE accessible = true
ROUTE BY safest WITH hazard_weight 2.0 congestion_weight 0.5
`;
const DSL_KEYWORDS='POLICY WHEN THEN AND OR NOT CLOSE OPEN ADD FERRY ALERT PRIORITISE PRIORITIZE ALLOCATE ROUTE BY WHERE WITH FIRST'.split(' ');
function highlightPolicy(src){
 const re=/(#[^\n]*)|("(?:[^"\\]|\\.)*")|\b(\d+(?:\.\d+)?)\b|\b([A-Z][A-Z_]{1,})\b|([a-z][a-z0-9_]*(?:\.[a-z0-9_-]+)?)/g;
 let out='',last=0,m;
 while((m=re.exec(src))){
   out+=esc(src.slice(last,m.index));
   if(m[1])out+=`<span class="tok-com">${esc(m[1])}</span>`;
   else if(m[2])out+=`<span class="tok-str">${esc(m[2])}</span>`;
   else if(m[3])out+=`<span class="tok-num">${esc(m[3])}</span>`;
   else if(m[4])out+=DSL_KEYWORDS.includes(m[4])?`<span class="tok-kw">${esc(m[4])}</span>`:esc(m[4]);
   else out+=`<span class="tok-id">${esc(m[5])}</span>`;
   last=m.index+m[0].length;
 }
 return out+esc(src.slice(last))+'\n';
}
async function pagePolicies(query){
 const view=$('#view');
 const canWrite=can('create_policy')||can('update_policy');
 view.innerHTML=`${canWrite?'':`<div class="banner" style="margin-bottom:18px">${icon('lock',19)}<div><strong>Read-only mode.</strong> Your role (${esc(titleCase(store.account.role))}) can read and validate policies, but saving changes needs a planner or administrator.</div></div>`}
  <div class="studio">
   <aside class="card fade-up" aria-label="Stored policies">
     <div class="card-head"><div><h3>Policies</h3><p>Stored response rulebooks.</p></div>
       <button class="btn btn-primary btn-sm" id="pol-new" ${gate('create_policy','create policy')}>${icon('plus',15)} New</button></div>
     <div id="pol-list">${skeletonGrid(1,220)}</div>
     <div id="pol-history"></div>
   </aside>
   <section class="card fade-up" aria-label="Policy editor">
     <div class="card-head"><div><h3 id="pol-title">Policy editor</h3>
       <p>Shield DSL — <span class="mono">POLICY</span> header, <span class="mono">WHEN … THEN …</span> rules, routing &amp; allocation directives.</p></div>
       <span id="pol-version"></span></div>
     <div class="editor-shell">
       <div class="editor-gutter" id="pol-gutter" aria-hidden="true"></div>
       <div class="editor-main">
         <pre id="pol-highlight" aria-hidden="true"></pre>
         <textarea id="pol-source" spellcheck="false" aria-label="Policy source code" ${canWrite?'':'disabled'}></textarea>
       </div>
     </div>
     <div id="pol-validation" style="margin-top:16px"></div>
     <div style="display:flex;gap:11px;flex-wrap:wrap;margin-top:18px">
       <button class="btn btn-secondary" id="pol-validate">${icon('check',16)} Validate</button>
       <button class="btn btn-primary" id="pol-save" ${gate(canWrite?'update_policy':'create_policy','write policy')}>${icon('save',16)} Save policy</button>
       <button class="btn btn-danger-ghost" id="pol-delete" ${gate('delete_policy','delete policy')} disabled>${icon('trash',16)} Delete</button>
       <span style="flex:1"></span>
       <span class="tiny" style="align-self:center">Tab inserts spaces · errors show line &amp; column</span>
     </div>
     <div class="grid grid-2" style="margin-top:22px">
       <div class="card" style="box-shadow:none"><div class="card-head"><div><h3>Attach to scenario</h3><p>Make this the scenario's standing policy.</p></div></div>
         <div class="field"><label for="pol-attach-scenario">Scenario</label><select class="input" id="pol-attach-scenario"></select></div>
         <button class="btn btn-secondary btn-block" id="pol-attach" ${gate('update_scenario','update scenario')}>${icon('flag',15)} Attach policy</button></div>
       <div class="card" style="box-shadow:none"><div class="card-head"><div><h3>Test-run this policy</h3><p>Run a scenario with the editor contents, unsaved included.</p></div></div>
         <div class="field"><label for="pol-run-scenario">Scenario</label><select class="input" id="pol-run-scenario"></select></div>
         <button class="btn btn-teal btn-block" id="pol-run" ${gate('run','run')}>${icon('play',15)} Run with this policy</button>
         <div id="pol-run-result" style="margin-top:14px"></div></div>
     </div>
   </section>
  </div>`;
 let policies=[],scenarios=[],current=null,errorLines=new Set();
 const ta=$('#pol-source'),pre=$('#pol-highlight'),gutter=$('#pol-gutter');
 function paintEditor(){
   pre.innerHTML=highlightPolicy(ta.value);
   const lines=ta.value.split('\n').length;
   gutter.innerHTML=Array.from({length:lines},(_,i)=>`<div class="${errorLines.has(i+1)?'has-error':''}">${i+1}</div>`).join('');
   pre.scrollTop=ta.scrollTop;pre.scrollLeft=ta.scrollLeft;gutter.scrollTop=ta.scrollTop;
 }
 ta.addEventListener('input',()=>{errorLines=new Set();paintEditor();});
 ta.addEventListener('scroll',paintEditor);
 ta.addEventListener('keydown',e=>{if(e.key==='Tab'){e.preventDefault();
   const s=ta.selectionStart;ta.setRangeText('  ',s,ta.selectionEnd,'end');paintEditor();}});
 function renderList(){
   $('#pol-list').innerHTML=policies.length?policies.map(p=>`<button class="policy-item ${current?.id===p.id?'active':''}" data-pol="${esc(p.id)}">
     <strong class="mono" style="font-size:13.5px">${esc(p.name)}</strong>
     <span style="display:flex;gap:8px;align-items:center;margin-top:7px"><span class="badge badge-violet">v${esc(p.version)}</span>
     <span class="tiny">Updated ${esc(fmtDate(p.updated_at))}</span></span></button>`).join('')
     :'<p class="muted small">No policies stored yet. Create the first rulebook.</p>';
   $$('#pol-list [data-pol]').forEach(b=>b.onclick=()=>selectPolicy(policies.find(p=>p.id===b.dataset.pol)));
 }
 function renderHistory(){
   const hist=current?.history||[];
   $('#pol-history').innerHTML=current?`<div class="card-head" style="margin-top:20px"><div><h3>Version history</h3><p>Restore any version into the editor.</p></div></div>
     ${hist.length?`<div class="list">${[...hist].reverse().map(h=>`<div class="list-item">
       <span class="badge badge-violet">v${esc(h.version)}</span>
       <div class="grow"><div class="cell-sub">${esc(fmtDate(h.updated_at))}</div></div>
       <button class="btn btn-ghost btn-sm" data-restore="${esc(h.version)}" ${canWrite?'':'disabled title="Read-only role"'}>${icon('history',14)} Restore</button></div>`).join('')}</div>`
       :'<p class="muted small">No earlier versions yet — saving an edit creates one.</p>'}`:'';
   $$('#pol-history [data-restore]').forEach(b=>b.onclick=()=>{
     const h=(current.history||[]).find(x=>String(x.version)===b.dataset.restore);
     if(h){ta.value=h.source||'';errorLines=new Set();paintEditor();
       toast('Version restored into editor',`v${h.version} loaded — validate and save to make it current.`);ta.focus();}});
 }
 function selectPolicy(p){
   current=p||null;errorLines=new Set();$('#pol-validation').innerHTML='';$('#pol-run-result').innerHTML='';
   ta.value=p?(p.source||''):POLICY_TEMPLATE;
   $('#pol-title').textContent=p?('Editing: '+p.name):'New policy';
   $('#pol-version').innerHTML=p?`<span class="badge badge-violet">version ${esc(p.version)}</span>`:'<span class="badge badge-ember">unsaved draft</span>';
   const del=$('#pol-delete');if(can('delete_policy'))del.disabled=!p;
   renderList();renderHistory();paintEditor();
 }
 try{[policies,scenarios]=await Promise.all([getPolicies(true),getScenarios().catch(()=>[])]);}
 catch(e){$('#pol-list').innerHTML=errorCard(e.message,'pol-retry');$('#pol-retry').onclick=router;ta.value=POLICY_TEMPLATE;paintEditor();return;}
 const scOpts=scenarios.length?scenarios.map(s=>`<option value="${esc(s.id)}">${esc(s.name)}</option>`).join(''):'<option value="">No scenarios yet</option>';
 $('#pol-attach-scenario').innerHTML=scOpts;$('#pol-run-scenario').innerHTML=scOpts;
 const wanted=query.get('id');
 selectPolicy(policies.find(p=>p.id===wanted)||policies[0]||null);
 $('#pol-new').onclick=()=>{selectPolicy(null);ta.focus();toast('New policy draft','Template loaded — rename the POLICY header, then validate.');};
 async function validate(showToast=true){
   const r=await api('/api/policies/validate',{method:'POST',body:{source:ta.value}});
   const errors=r.errors||[];
   errorLines=new Set(errors.map(e=>e.line).filter(Boolean));paintEditor();
   if(r.valid&&!errors.length){
     $('#pol-validation').innerHTML=`<div class="validation-ok">${icon('check',19)}<span>Valid policy${r.name?` “${esc(r.name)}”`:''}${r.rule_count!=null?` · ${fmt(r.rule_count)} rule(s)`:''} — ready to save and run.</span></div>`;
     if(showToast)toast('Policy is valid','No syntax or reference errors found.');
   }else{
     $('#pol-validation').innerHTML=`<div class="validation-errors" role="alert">${errors.map(e=>`<div class="log-item">
       <span class="log-tick" style="background:var(--red-dim);color:#fca5a5;border-color:rgba(248,113,113,.4)">line ${fmt(e.line)}${e.column?':'+fmt(e.column):''}</span>
       <div style="flex:1">${esc(e.message||'Invalid policy')}</div></div>`).join('')||'<div class="log-item">Policy is invalid.</div>'}</div>`;
     if(showToast)toast('Policy has errors',errors.length+' issue(s) — see the list under the editor.','error');
   }
   return r;
 }
 $('#pol-validate').onclick=async e=>{await withBusy(e.currentTarget,()=>validate()).catch(err=>toast('Validation failed',err.message,'error'));};
 $('#pol-save').onclick=async e=>{
   await withBusy(e.currentTarget,async()=>{
     const check=await validate(false).catch(()=>null);
     if(check&&!check.valid){toast('Fix validation errors first','The policy was not saved.','warn');return;}
     let saved;
     if(current){saved=await api(`/api/policies/${encodeURIComponent(current.id)}`,{method:'PUT',body:{source:ta.value}});
       toast('Policy saved',`“${saved.name||current.name}” is now version ${saved.version??''}.`);}
     else{saved=await api('/api/policies',{method:'POST',body:{source:ta.value}});
       toast('Policy created',`“${saved.name||'Policy'}” stored as version ${saved.version??1}.`);}
     cache.policies=null;policies=await getPolicies(true);
     selectPolicy(policies.find(p=>p.id===saved.id)||saved);
   }).catch(err=>toast('Save failed',err.message,'error'));};
 $('#pol-delete').onclick=async()=>{
   if(!current)return;
   if(await confirmModal({title:'Delete policy?',danger:true,confirmLabel:'Delete policy',
     message:`“${current.name}” (v${current.version}) and its version history will be permanently deleted.`})){
     try{await api(`/api/policies/${encodeURIComponent(current.id)}`,{method:'DELETE'});
       cache.policies=null;policies=await getPolicies(true);selectPolicy(policies[0]||null);
       toast('Policy deleted','The rulebook has been removed.');}
     catch(e){toast('Delete failed',e.message,'error');}}};
 $('#pol-attach').onclick=async e=>{
   if(!current){toast('Save the policy first','Attach works with stored policies — save this draft, then attach.','warn');return;}
   const sid=$('#pol-attach-scenario').value;if(!sid){toast('No scenario selected','Create a scenario first.','warn');return;}
   await withBusy(e.currentTarget,async()=>{
     await api(`/api/scenarios/${encodeURIComponent(sid)}/policy`,{method:'POST',body:{policy_id:current.id}});
     cache.scenarios=null;toast('Policy attached','It will fire during that scenario\u2019s runs.');})
     .catch(err=>toast('Attach failed',err.message,'error'));};
 $('#pol-run').onclick=async e=>{
   const sid=$('#pol-run-scenario').value;if(!sid){toast('No scenario selected','Create a scenario first.','warn');return;}
   $('#pol-run-result').innerHTML='<div class="skeleton" style="min-height:86px"></div>';
   await withBusy(e.currentTarget,async()=>{
     const r=await api(`/api/scenarios/${encodeURIComponent(sid)}/run`,{method:'POST',body:{policy_source:ta.value,use_weather:true}});
     cache.scenarios=null;const m=r.metrics||{};
     $('#pol-run-result').innerHTML=`<div class="banner teal">${icon('zap',19)}<div style="flex:1">
       <strong>${fmt(m.evacuation_time_ticks)} ticks</strong> · ${pct(m.evacuation_rate,1)} evacuated · ${fmt(m.policy_firing_count??(r.policy_firings||[]).length)} policy firing(s)
       <div class="small muted" style="margin-top:3px">${(r.policy_firings||[]).slice(0,3).map(f=>`tick ${fmt(f.tick)}: ${esc(f.action||f.rule||'')}`).join(' · ')||'No rules fired.'}</div></div>
       <a class="btn btn-secondary btn-sm" href="#/simulation/${encodeURIComponent(sid)}">Open replay</a></div>`;
     toast('Test run complete','See firings below the editor.');
   }).catch(err=>{$('#pol-run-result').innerHTML=errorCard(err.message);toast('Test run failed',err.message,'error');});};
}

/* ---------- alerts ---------- */
async function pageAlerts(view){
 const acked=new Set(JSON.parse(localStorage.getItem('aeolian-acked-alerts')||'[]'));
 view.innerHTML=`<div class="grid" style="grid-template-columns:1fr 360px;align-items:start" id="alerts-layout">
   <section>
     <div class="toolbar">
       <label class="search-box">${icon('search',17)}<input id="al-search" type="search" placeholder="Search alerts…" aria-label="Search alerts"></label>
       <div class="field" style="margin:0;min-width:200px"><label class="sr-only" for="al-scenario">Filter by scenario</label>
         <select class="input" id="al-scenario"><option value="">All scenarios</option></select></div>
     </div>
     <div role="group" aria-label="Filter by level" id="al-levels" style="display:flex;gap:8px;flex-wrap:wrap;margin-bottom:18px"></div>
     <div id="al-body" style="display:flex;flex-direction:column;gap:13px">${skeletonGrid(1,110)}</div>
   </section>
   <aside class="card fade-up" aria-label="Issue an alert">
     <div class="card-head"><div><h3>Issue an alert</h3><p>Broadcast a warning to the operations feed.</p></div>
       <span class="hazard-ico">${icon('bell',19)}</span></div>
     ${can('issue_alert')?`<form id="al-form" novalidate>
       <div class="field"><label for="al-level">Level</label><select class="input" id="al-level">
         <option value="info">Info</option><option value="watch">Watch</option>
         <option value="warning" selected>Warning</option><option value="emergency">Emergency</option></select></div>
       <div class="field"><label for="al-message">Message *</label>
         <textarea class="input" id="al-message" maxlength="280" placeholder="e.g. Ash fall intensifying over the north sector — begin phased evacuation."></textarea>
         <span class="error-text">Write a clear message (at least 8 characters).</span></div>
       <div class="form-grid">
         <div class="field"><label for="al-tick">Tick</label><input class="input" id="al-tick" type="number" min="0" value="0"></div>
         <div class="field"><label for="al-zone">Zone (optional)</label><select class="input" id="al-zone"><option value="">Island-wide</option></select></div>
       </div>
       <button class="btn btn-primary btn-block" type="submit">${icon('bell',16)} Broadcast alert</button></form>`
     :`<div class="banner">${icon('lock',18)}<span>Your role (${esc(titleCase(store.account.role))}) cannot issue alerts. Planners, operators and administrators can.</span></div>`}
     <p class="tiny" style="margin-top:16px">Acknowledgements are stored locally in this browser only — they do not change the shared alert feed.</p>
   </aside></div>
  <style>@media(max-width:1000px){#alerts-layout{grid-template-columns:1fr!important}}</style>`;
 let alerts=[],scenarios=[],island=null;
 try{[alerts,scenarios,island]=await Promise.all([api('/api/alerts'),getScenarios().catch(()=>[]),getIsland().catch(()=>null)]);}
 catch(e){$('#al-body').innerHTML=errorCard(e.message,'al-retry');$('#al-retry').onclick=router;return;}
 alerts=alerts||[];
 $('#al-scenario').innerHTML='<option value="">All scenarios</option>'+scenarios.map(s=>`<option value="${esc(s.id)}">${esc(s.name)}</option>`).join('');
 const zoneSel=$('#al-zone');
 if(zoneSel&&island)zoneSel.innerHTML='<option value="">Island-wide</option>'+(island.zones||[]).map(z=>`<option value="${esc(z.id)}">${esc(z.name||z.id)}</option>`).join('');
 let level='all';
 const levels=['all','info','watch','warning','emergency'];
 const renderLevels=()=>{$('#al-levels').innerHTML=levels.map(l=>`<button class="pill-toggle ${level===l?'on':''}" data-level="${l}" aria-pressed="${level===l}">${titleCase(l)}<span class="count">${l==='all'?alerts.length:alerts.filter(a=>a.level===l).length}</span></button>`).join('');
   $$('#al-levels [data-level]').forEach(b=>b.onclick=()=>{level=b.dataset.level;renderLevels();render();});};
 function render(){
   const q=$('#al-search').value.trim().toLowerCase(),sid=$('#al-scenario').value;
   const rows=alerts.filter(a=>(level==='all'||a.level===level)&&(!sid||a.scenario_id===sid)&&(!q||String(a.message).toLowerCase().includes(q)));
   $('#al-body').innerHTML=rows.length?rows.map(a=>`<article class="alert-card ${esc(a.level)} ${acked.has(String(a.id))?'acked':''} fade-up">
     <span class="alert-ico">${icon(a.level==='emergency'||a.level==='warning'?'alert':'bell',20)}</span>
     <div style="flex:1;min-width:0"><div style="display:flex;gap:10px;align-items:center;flex-wrap:wrap">${levelBadge(a.level)}
       <span class="tiny mono">tick ${fmt(a.tick)}</span>${a.zone_id?`<span class="tiny">zone ${esc(a.zone_id)}</span>`:''}
       ${a.scenario_id?`<a class="tiny" href="#/simulation/${encodeURIComponent(a.scenario_id)}">view simulation</a>`:''}</div>
       <p style="margin-top:7px;font-size:15px">${esc(a.message)}</p></div>
     <button class="btn ${acked.has(String(a.id))?'btn-ghost':'btn-secondary'} btn-sm" data-ack="${esc(a.id)}" aria-pressed="${acked.has(String(a.id))}">
       ${icon('check',14)} ${acked.has(String(a.id))?'Acknowledged':'Acknowledge'}</button></article>`).join('')
     :emptyState('bell','No alerts match','No alerts at this level yet. When simulations raise warnings or operators broadcast, they will appear here.');
   $$('#al-body [data-ack]').forEach(b=>b.onclick=()=>{const id=String(b.dataset.ack);
     acked.has(id)?acked.delete(id):acked.add(id);
     localStorage.setItem('aeolian-acked-alerts',JSON.stringify([...acked]));render();});
 }
 renderLevels();render();
 $('#al-search').oninput=render;$('#al-scenario').onchange=render;
 const form=$('#al-form');
 if(form)form.onsubmit=async e=>{e.preventDefault();
   const msg=$('#al-message').value.trim();
   $('#al-message').closest('.field').classList.toggle('invalid',msg.length<8);
   if(msg.length<8)return;
   const btn=form.querySelector('[type=submit]');
   await withBusy(btn,async()=>{
     const body={level:$('#al-level').value,message:msg,tick:Number($('#al-tick').value||0)};
     if($('#al-zone').value)body.zone_id=$('#al-zone').value;
     if($('#al-scenario').value)body.scenario_id=$('#al-scenario').value;
     const created=await api('/api/alerts',{method:'POST',body});
     alerts=[created,...alerts];$('#al-message').value='';
     renderLevels();render();toast('Alert broadcast','Operators will see it in the feed immediately.');})
     .catch(err=>toast('Could not issue alert',err.message,'error'));};
}

/* ---------- admin / users ---------- */
const ROLES=['admin','planner','operator','shelter_manager','citizen'];
async function pageAdmin(view){
 if(store.account.role!=='admin'){
   view.innerHTML=`<div class="empty fade-up" style="max-width:640px;margin:40px auto">
     <div class="empty-ico">${icon('lock',29)}</div><h3>Administrators only</h3>
     <p>User management is restricted to the admin role. You are signed in as <strong>${esc(store.account.display_name||store.account.username)}</strong>
     (${esc(titleCase(store.account.role))}). Ask an administrator if you need a role change — your current permissions are listed under Settings.</p>
     <a class="btn btn-primary" href="#/settings">${icon('gear',16)} View my permissions</a></div>`;
   return;
 }
 view.innerHTML=`<div class="grid" style="grid-template-columns:1fr 340px;align-items:start" id="admin-layout">
   <section><div class="toolbar"><h2 style="font-size:19px">Team accounts</h2><span class="spacer"></span>
     <label class="search-box">${icon('search',17)}<input id="us-search" type="search" placeholder="Search users…" aria-label="Search users"></label></div>
     <div id="us-body">${skeletonGrid(1,260)}</div></section>
   <aside class="card fade-up"><div class="card-head"><div><h3>Create user</h3><p>New accounts can sign in immediately.</p></div>
     <span class="hazard-ico">${icon('users',19)}</span></div>
     <form id="us-form" novalidate>
       <div class="field"><label for="us-username">Username *</label><input class="input" id="us-username" placeholder="e.g. maria.planner" autocomplete="off">
         <span class="error-text">3+ characters, letters, numbers, dots or dashes.</span></div>
       <div class="field"><label for="us-display">Display name *</label><input class="input" id="us-display" placeholder="e.g. Maria Rossi">
         <span class="error-text">Enter a display name.</span></div>
       <div class="field"><label for="us-role">Role</label><select class="input" id="us-role">
         ${ROLES.map(r=>`<option value="${r}" ${r==='planner'?'selected':''}>${titleCase(r)}</option>`).join('')}</select></div>
       <div class="field"><label for="us-pass">Temporary password *</label>
         <div class="input-wrap"><input class="input" id="us-pass" type="password" placeholder="At least 8 characters" autocomplete="new-password">
         <button type="button" class="icon-btn trail" id="us-toggle-pass" aria-label="Show password">${icon('eye',16)}</button></div>
         <span class="error-text">Use at least 8 characters.</span></div>
       <button class="btn btn-primary btn-block" type="submit">${icon('plus',16)} Create account</button>
     </form></aside></div>
  <style>@media(max-width:1050px){#admin-layout{grid-template-columns:1fr!important}}</style>`;
 let users=[];
 try{users=await api('/api/users');}
 catch(e){$('#us-body').innerHTML=errorCard(e.message,'us-retry');$('#us-retry').onclick=router;return;}
 const avatarClass=r=>({admin:'',planner:'',operator:'blue',shelter_manager:'teal',citizen:'violet'})[r]||'';
 function render(){
   const q=$('#us-search').value.trim().toLowerCase();
   const rows=users.filter(u=>!q||u.username.toLowerCase().includes(q)||(u.display_name||'').toLowerCase().includes(q)||u.role.includes(q));
   $('#us-body').innerHTML=rows.length?`<div class="table-wrap fade-up"><table class="data"><thead><tr>
     <th>User</th><th>Role</th><th>Active</th><th>Created</th><th style="text-align:right">Actions</th></tr></thead>
     <tbody>${rows.map(u=>{const self=u.id===store.account.id;return `<tr>
       <td><div style="display:flex;gap:12px;align-items:center"><span class="avatar ${avatarClass(u.role)}">${esc(initials(u.display_name||u.username))}</span>
         <div><div class="cell-title">${esc(u.display_name||u.username)}${self?' <span class="badge badge-ember">you</span>':''}</div>
         <div class="cell-sub mono">@${esc(u.username)}</div></div></div></td>
       <td><label class="sr-only" for="role-${esc(u.id)}">Role for ${esc(u.username)}</label>
         <select class="input" id="role-${esc(u.id)}" data-role-for="${esc(u.id)}" style="width:auto;padding:8px 36px 8px 12px" ${self?'disabled title="You cannot change your own role"':''}>
         ${ROLES.map(r=>`<option value="${r}" ${u.role===r?'selected':''}>${titleCase(r)}</option>`).join('')}</select></td>
       <td><label class="switch"><input type="checkbox" data-active-for="${esc(u.id)}" ${u.active!==false?'checked':''} ${self?'disabled title="You cannot deactivate yourself"':''}>
         <span class="track"></span>${u.active!==false?'Active':'Disabled'}</label></td>
       <td class="muted small">${esc(fmtDate(u.created_at))}</td>
       <td><div class="row-actions"><button class="icon-btn danger" data-delete-user="${esc(u.id)}" aria-label="Delete ${esc(u.username)}"
         ${self?'disabled title="You cannot delete your own account"':'title="Delete user"'}>${icon('trash',16)}</button></div></td></tr>`;}).join('')}</tbody></table></div>`
     :emptyState('users','No users match','Try a different search term.');
   $$('#us-body [data-role-for]').forEach(sel=>sel.onchange=async()=>{
     try{const updated=await api(`/api/users/${encodeURIComponent(sel.dataset.roleFor)}`,{method:'PATCH',body:{role:sel.value}});
       users=users.map(u=>u.id===updated.id?{...u,...updated}:u);render();
       toast('Role updated',`${updated.username} is now ${titleCase(updated.role)}.`);}
     catch(e){toast('Role change failed',e.message,'error');render();}});
   $$('#us-body [data-active-for]').forEach(t=>t.onchange=async()=>{
     try{const updated=await api(`/api/users/${encodeURIComponent(t.dataset.activeFor)}`,{method:'PATCH',body:{active:t.checked}});
       users=users.map(u=>u.id===updated.id?{...u,...updated}:u);render();
       toast(t.checked?'Account activated':'Account disabled',updated.username+'.');}
     catch(e){toast('Update failed',e.message,'error');render();}});
   $$('#us-body [data-delete-user]').forEach(b=>b.onclick=async()=>{
     const u=users.find(x=>x.id===b.dataset.deleteUser);
     if(await confirmModal({title:'Delete user?',danger:true,confirmLabel:'Delete user',
       message:`${u.display_name||u.username} (@${u.username}) will lose access immediately. This cannot be undone.`})){
       try{await api(`/api/users/${encodeURIComponent(u.id)}`,{method:'DELETE'});
         users=users.filter(x=>x.id!==u.id);render();toast('User deleted',`@${u.username} removed.`);}
       catch(e){toast('Delete failed',e.message,'error');}}});
 }
 render();$('#us-search').oninput=render;
 $('#us-toggle-pass').onclick=e=>{const p=$('#us-pass');const show=p.type==='password';
   p.type=show?'text':'password';e.currentTarget.innerHTML=icon(show?'eyeOff':'eye',16);};
 $('#us-form').onsubmit=async e=>{e.preventDefault();
   const username=$('#us-username').value.trim(),display=$('#us-display').value.trim(),pass=$('#us-pass').value;
   let ok=true;
   const mark=(id,bad)=>{$(id).closest('.field').classList.toggle('invalid',bad);if(bad)ok=false;};
   mark('#us-username',!/^[A-Za-z0-9._-]{3,}$/.test(username));
   mark('#us-display',display.length<2);mark('#us-pass',pass.length<8);
   if(!ok)return;
   const btn=e.target.querySelector('[type=submit]');
   await withBusy(btn,async()=>{
     const created=await api('/api/users',{method:'POST',body:{username,display_name:display,role:$('#us-role').value,password:pass}});
     users=[...users,created];render();e.target.reset();$('#us-role').value='planner';
     toast('Account created',`@${created.username} can sign in as ${titleCase(created.role)}.`);})
     .catch(err=>toast('Create failed',err.message,'error'));};
}

/* ---------- settings / about ---------- */
const PERMISSION_MATRIX=[
 ['View island, scenarios & results',{admin:1,planner:1,operator:1,shelter_manager:1,citizen:1}],
 ['View weather & plume drift',{admin:1,planner:1,operator:1,shelter_manager:1,citizen:1}],
 ['Create / edit scenarios',{admin:1,planner:1,operator:1}],
 ['Delete scenarios',{admin:1,planner:1}],
 ['Validate & run simulations',{admin:1,planner:1,operator:1}],
 ['Compare scenarios / what-if',{admin:1,planner:1,operator:1}],
 ['Issue alerts',{admin:1,planner:1,operator:1}],
 ['Export JSON / CSV / iCal',{admin:1,planner:1,operator:1,shelter_manager:1}],
 ['Create / edit / delete policies',{admin:1,planner:1}],
 ['Manage users & roles',{admin:1}],
];
async function pageSettings(view){
 const a=store.account;
 view.innerHTML=`<div class="grid grid-2">
   <section class="card fade-up"><div class="card-head"><div><h3>Your account</h3><p>Signed-in identity for this session.</p></div>${roleBadge(a.role)}</div>
     <div style="display:flex;gap:16px;align-items:center;margin-bottom:18px">
       <span class="avatar" style="width:58px;height:58px;flex-basis:58px;font-size:19px">${esc(initials(a.display_name||a.username))}</span>
       <div><div style="font-size:19px;font-weight:750">${esc(a.display_name||a.username)}</div>
       <div class="muted mono small">@${esc(a.username)}</div></div></div>
     <dl class="kv"><dt>Role</dt><dd>${esc(titleCase(a.role))}</dd>
       <dt>Permissions</dt><dd>${a.role==='admin'?'All permissions':fmt((a.permissions||[]).length)+' granted'}</dd>
       <dt>Session</dt><dd>Stored in this tab only</dd></dl>
     <div style="display:flex;gap:10px;flex-wrap:wrap;margin-top:20px">
       ${(a.permissions||[]).slice(0,14).map(p=>`<span class="badge">${esc(titleCase(p))}</span>`).join('')||'<span class="badge badge-red">Full administrator access</span>'}
     </div>
     <button class="btn btn-danger-ghost" id="settings-logout" style="margin-top:22px">${icon('logout',16)} Sign out</button></section>
   <section class="card fade-up"><div class="card-head"><div><h3>System health</h3><p>Live status from the Aeolian Shield API.</p></div>
     <span id="health-dot"><span class="status-dot"></span></span></div>
     <div id="health-body">${skeletonGrid(1,190)}</div></section>
  </div>
  <section class="card section-gap fade-up"><div class="card-head"><div><h3>Permissions matrix</h3>
    <p>What each role can do. Your role is highlighted.</p></div></div>
    <div class="table-wrap" style="box-shadow:none"><table class="data matrix"><thead><tr><th>Capability</th>
      ${ROLES.map(r=>`<th>${esc(titleCase(r))}</th>`).join('')}</tr></thead>
      <tbody>${PERMISSION_MATRIX.map(([label,roles])=>`<tr class="${roles[a.role]&&a.role?'':''}">
        <td>${esc(label)}</td>${ROLES.map(r=>`<td class="${r===a.role?'':''}" style="${r===a.role?'background:rgba(245,158,11,.09)':''}">
          ${roles[r]?'<span class="check-yes" aria-label="allowed">✓</span>':'<span class="check-no" aria-label="not allowed">—</span>'}</td>`).join('')}</tr>`).join('')}</tbody></table></div></section>
  <div class="grid grid-2 section-gap">
   <section class="card fade-up"><div class="card-head"><div><h3>Synthetic data disclaimer</h3><p>Please read before presenting results.</p></div>
     <span class="badge badge-synthetic">Synthetic data</span></div>
     <p class="muted" style="font-size:14px" id="disclaimer-text">Aeolian Shield is a university training simulator. The island, its 6,700 residents, routes, shelters and hazard behaviour are entirely synthetic.
     Weather may be fetched live for realism, but no output from this system should ever guide a real evacuation. In a real emergency, follow official civil-protection guidance.</p>
     <div class="banner" style="margin-top:16px">${icon('alert',18)}<span>Demo accounts (<span class="mono">planner</span>, <span class="mono">admin</span>, <span class="mono">operator</span>, <span class="mono">shelter</span>, <span class="mono">citizen</span>) use passwords like <span class="mono">planner-demo-pass</span> and exist for examination only.</span></div></section>
   <section class="card fade-up"><div class="card-head"><div><h3>Keyboard shortcuts</h3><p>Move faster around the console.</p></div></div>
     <dl class="kv">
       <dt><kbd>/</kbd></dt><dd>Focus scenario search</dd>
       <dt><kbd>Esc</kbd></dt><dd>Close dialog</dd>
       <dt><kbd>Tab</kbd></dt><dd>Move through controls</dd>
       <dt><kbd>Enter</kbd></dt><dd>Confirm focused action</dd>
       <dt>Browser back</dt><dd>Return to previous page (deep links work)</dd>
     </dl>
     <div class="card-head" style="margin-top:24px"><div><h3>About</h3><p>Aeolian Shield — solo Software Engineering exam project.</p></div></div>
     <p class="muted small">Volcanic-island evacuation &amp; shelter coordination simulator: hazard modelling, congestion-aware routing,
     shelter allocation strategies, a policy DSL, weather-aware plume drift and role-based access — built as a layered, tested codebase.</p></section>
  </div>`;
 $('#settings-logout').onclick=logout;
 try{const h=await api('/api/health/detail');
   $('#footer-version').textContent=h.version?('v'+h.version):'';
   if(h.disclaimer)$('#disclaimer-text').textContent=h.disclaimer;
   $('#health-body').innerHTML=`<dl class="kv">
     <dt>API status</dt><dd><span class="status-dot"></span> ${esc(titleCase(h.status||'ok'))}</dd>
     <dt>Service</dt><dd class="mono">${esc(h.service||'aeolian-shield')}</dd>
     <dt>Version</dt><dd class="mono">${esc(h.version||'—')}</dd>
     <dt>Encryption at rest</dt><dd>${h.encryption?.enabled?'<span class="badge badge-teal">Enabled</span>':'<span class="badge badge-ember">Disabled</span>'} <span class="tiny">${esc(h.encryption?.provider||'')}</span></dd>
     <dt>Weather source</dt><dd>${esc(h.weather?.source||'synthetic-fallback')}</dd>
     <dt>Uptime</dt><dd class="mono">${fmt(h.uptime_seconds)}s</dd>
     <dt>Records</dt><dd>${fmt(h.counts?.scenarios)} scenarios · ${fmt(h.counts?.policies)} policies · ${fmt(h.counts?.alerts)} alerts · ${fmt(h.counts?.users)} users</dd>
     <dt>Data</dt><dd>${h.synthetic?'<span class="badge badge-synthetic">Synthetic</span>':'—'}</dd></dl>`;
 }catch(e){$('#health-dot').innerHTML='<span class="status-dot down"></span>';
   $('#health-body').innerHTML=errorCard(e.message,'health-retry');
   const r=$('#health-retry');if(r)r.onclick=router;}
}
