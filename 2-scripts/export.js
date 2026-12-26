<style>
.top-tools{display:flex;gap:6px;align-items:stretch;margin:0 0 8px}
.top-tools .theme-toggle{flex:1 1 0;width:auto;margin:0}
#dutyChecklistBtn{flex:1 1 0;width:auto;margin:0;white-space:nowrap;background:#111827;color:#e5e7eb}
html.dark #dutyChecklistBtn{background:#e5e7eb;color:#111827}
#dutyChecklistBtn .ck-miss{color:#fca5a5;font-weight:700}
html:not(.dark) #dutyChecklistBtn .ck-miss{color:#fecaca}
#dutyChecklistPanel{margin:-2px 0 8px;border:1px solid #cbd5e1;border-radius:8px;background:#fff;color:#111827;max-height:48vh;overflow:auto}
html.dark #dutyChecklistPanel{background:#151b23;border-color:#334155;color:#e5e7eb}
#dutyChecklistPanel[hidden]{display:none}
.ck-head{position:sticky;top:0;padding:6px 8px;font-weight:700;font-size:12.5px;background:#f1f5f9;border-bottom:1px solid #e2e8f0}
html.dark .ck-head{background:#1f2937;border-bottom-color:#334155}
.ck-row{display:flex;align-items:center;gap:8px;padding:4px 8px;font-size:13px;border-bottom:1px solid #f1f5f9}
html.dark .ck-row{border-bottom-color:#1f2937}
.ck-row:last-child{border-bottom:0}
.ck-badge{flex:none;width:20px;height:20px;border-radius:50%;display:inline-flex;align-items:center;justify-content:center;font-weight:800;font-size:13px;color:#fff}
.ck-row.ck-yes .ck-badge{background:#16a34a}
.ck-row.ck-no .ck-badge{background:#dc2626}
.ck-row.ck-no .ck-name{color:#b91c1c;font-weight:700}
html.dark .ck-row.ck-no .ck-name{color:#fca5a5}
.ck-name{flex:1 1 auto;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.ck-who{flex:none;max-width:45%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;font-size:11.5px;opacity:.65}
.ck-state{flex:none;font-size:11.5px;font-weight:700;color:#b91c1c}
html.dark .ck-state{color:#fca5a5}
.ck-sep{padding:4px 8px 2px;font-size:11px;text-transform:uppercase;letter-spacing:.04em;opacity:.7}
</style>
<style>
.export-box button{width:100%}
.export-box button:disabled{opacity:.55;cursor:not-allowed}
#exportMsg{margin-top:6px}
</style>
<script>
/* Xuất JSON điều động (schema 1.0): ảnh chụp điểm sự cố, đội gần nhất, trực ban và lực lượng phối hợp.
   Chỉ đọc dữ liệu đã có sẵn trong trang; không gửi dữ liệu đi đâu ngoài yêu cầu tính đường OSRM. */
(function(){
 var OSRM='https://router.project-osrm.org';
 var incLabel=null, communes=null, provinces=null;
 var baseSet=setInc;
 setInc=function(lat,lng,label){incLabel=label||null;var r=baseSet.apply(this,arguments);syncButton();return r};

 var box=document.createElement('div');
 box.className='box export-box';
 box.innerHTML='<button type="button" id="exportDispatch" disabled>📤 Xuất JSON điều động</button><div class="muted" id="exportMsg">Chọn điểm sự cố trên bản đồ để xuất.</div>';
 var side=document.getElementById('side');
 side.appendChild(box);
 var btn=document.getElementById('exportDispatch'), msg=document.getElementById('exportMsg');
 function syncButton(){
  var ok=!!inc;
  btn.disabled=!ok;
  if(!ok)msg.textContent='Chọn điểm sự cố trên bản đồ để xuất.';
  else if(!msg.dataset.done)msg.textContent='Sẵn sàng xuất dữ liệu điều động.';
 }
 syncButton();

 function pad(n){return (n<10?'0':'')+n}
 function stamp(d){return d.getFullYear()+pad(d.getMonth()+1)+pad(d.getDate())+'_'+pad(d.getHours())+pad(d.getMinutes())+pad(d.getSeconds())}
 function isoLocal(d){var o=-d.getTimezoneOffset(),s=o>=0?'+':'-';o=Math.abs(o);
  return d.getFullYear()+'-'+pad(d.getMonth()+1)+'-'+pad(d.getDate())+'T'+pad(d.getHours())+':'+pad(d.getMinutes())+':'+pad(d.getSeconds())+s+pad(Math.floor(o/60))+':'+pad(o%60)}
 function num(v,digits){return v==null||isNaN(v)?null:+(+v).toFixed(digits)}
 function etaText(sec){return sec==null?null:window.fmtEta(sec)}

 /* ---- điểm trong đa giác (tia ngang), hỗ trợ Polygon / MultiPolygon và lỗ ---- */
 function inRing(x,y,ring){var inside=false;
  for(var i=0,j=ring.length-1;i<ring.length;j=i++){
   var xi=ring[i][0],yi=ring[i][1],xj=ring[j][0],yj=ring[j][1];
   if(((yi>y)!==(yj>y))&&(x<(xj-xi)*(y-yi)/(yj-yi)+xi))inside=!inside}
  return inside}
 function inPolygon(x,y,poly){if(!poly.length||!inRing(x,y,poly[0]))return false;
  for(var h=1;h<poly.length;h++)if(inRing(x,y,poly[h]))return false;
  return true}
 function locate(fc,lng,lat){if(!fc)return null;
  for(var i=0;i<fc.features.length;i++){var g=fc.features[i].geometry;if(!g)continue;
   var polys=g.type==='MultiPolygon'?g.coordinates:(g.type==='Polygon'?[g.coordinates]:[]);
   for(var k=0;k<polys.length;k++)if(inPolygon(lng,lat,polys[k]))return fc.features[i].properties}
  return null}
 function loadCommunes(){if(communes)return communes;var el=document.getElementById('lop4');
  try{communes=el?JSON.parse(el.textContent):null}catch(e){communes=null}return communes}

 function person(e){return {name:e.n||'',rank:e.r||'',position:e.p||'',phone:e.ph||'',role:e.ro||''}}
 function vehicles(t){var src=t&&t.vehicles&&typeof t.vehicles==='object'?t.vehicles:{},out={};
  ['fire','rescue','water','other'].forEach(function(k){out[k]=(Array.isArray(src[k])?src[k]:[]).map(function(v){return {plate:v.plate==null?null:v.plate,type:v.type||'',brand:v.brand==null?null:v.brand}})});
  return out}
 function station(t,rank){if(!t)return null;var x=t.trucks||{};
  return {rank:rank,key:t.key,name:t.name,short:t.short||'',addr:t.addr||'',lat:t.lat,lng:t.lng,
   straight_km:num(t.d,2),road_km:num(t.rd,2),eta_sec:t.eta==null?null:Math.round(t.eta),eta_text:etaText(t.eta),
   trucks:{fire:x.fire==null?null:x.fire,rescue:x.rescue==null?null:x.rescue,water:x.water==null?null:x.water},
   vehicles:vehicles(t)}}

 function get(u){var c=new AbortController();setTimeout(function(){c.abort()},10000);
  return fetch(OSRM+u,{signal:c.signal}).then(function(r){return r.json()}).then(function(j){if(j.code!=='Ok')throw 0;return j})}
 /* Lực lượng phối hợp gần nhất: tính lại khi xuất, không phụ thuộc tab 2. Cùng cách chọn như tab 2:
    15 điểm gần nhất theo đường chim bay, rồi chọn điểm có quãng đường lái xe ngắn nhất. */
 function nearestSupport(kind){
  var list=(D.support&&D.support[kind])||[];
  if(!list.length)return Promise.resolve(null);
  var c=list.map(function(s){return {name:s.name,addr:s.addr,lat:s.lat,lng:s.lng,ph:s.ph,d:hav(inc.lat,inc.lng,s.lat,s.lng)}})
   .sort(function(a,b){return a.d-b.d}).slice(0,15);
  var xy=c.map(function(p){return p.lng+','+p.lat}).concat(inc.lng+','+inc.lat).join(';');
  return get('/table/v1/driving/'+xy+'?destinations='+c.length+'&annotations=duration,distance').then(function(j){
   c.forEach(function(p,i){var s=j.durations[i][0],m=j.distances[i][0];if(s!=null&&m!=null){p.rd=m/1000;p.eta=Math.round(s)}});
   var p=c.filter(function(p){return p.rd!=null}).sort(function(a,b){return a.rd-b.rd})[0]||c[0];
   p.road_ok=p.rd!=null;return p;
  }).catch(function(){var p=c[0];p.road_ok=false;return p})}
 function supportOut(p){if(!p)return null;
  return {name:p.name,addr:p.addr||'',lat:p.lat,lng:p.lng,phone:p.ph||'',straight_km:num(p.d,2),
   road_km:num(p.rd,2),eta_sec:p.eta==null?null:Math.round(p.eta),eta_text:etaText(p.eta),
   road_routing:p.road_ok?'ok':'unavailable',sample:/\(MẪU\)/.test(p.name||'')}}

 function build(){
  var now=new Date(), date=$('dt').value, day=dayData(date);
  var order=(ranked&&ranked.length?ranked:D.teams).slice();
  var chosen=sel||order[0]||null;
  var all={}, stationDuty={};
  D.teams.forEach(function(t){all[t.key]=dutyOfTeam(t).concat(staticOfTeam(t)).map(person)});
  if(chosen)stationDuty[chosen.key]=all[chosen.key]||[];
  var commune=locate(loadCommunes(),inc.lng,inc.lat);
  var prov=locate(typeof GP!=='undefined'?GP:null,inc.lng,inc.lat);
  var pending=order.some(function(t){return !t.tried});
  return Promise.all(['police','power','water'].map(nearestSupport)).then(function(sup){
   return {
    schema_version:'1.0',
    exported_at:isoLocal(now),
    duty_date:date,
    incident:{lat:+inc.lat.toFixed(6),lng:+inc.lng.toFixed(6),label:incLabel,
     commune:commune?commune.name:null,province:prov?(prov.tinh_moi_2025||prov.ten_tinh_cu||null):null},
    routing:{status:pending?'pending':(order.some(function(t){return t.rd!=null})?'ok':'unavailable')},
    selected_station:station(chosen,chosen?order.indexOf(chosen)+1:null),
    ranked_stations:order.map(function(t,i){return station(t,i+1)}),
    duty_officers:{date:date,source:day?day.src:null,
     phong:day?(day.phong||[]).map(person):[],
     selected_station:chosen?(all[chosen.key]||[]):[],
     all_stations:all},
    support_forces:{police:supportOut(sup[0]),power:supportOut(sup[1]),water:supportOut(sup[2])}
   }})}

 function download(name,text){var a=document.createElement('a');
  a.href=URL.createObjectURL(new Blob([text],{type:'application/json'}));a.download=name;
  document.body.appendChild(a);a.click();setTimeout(function(){URL.revokeObjectURL(a.href);a.remove()},500)}

 btn.onclick=function(){
  if(!inc){syncButton();msg.textContent='Chưa có điểm sự cố. Bấm vào bản đồ trước.';return}
  btn.disabled=true;msg.dataset.done='';msg.textContent='Đang tính lực lượng phối hợp gần nhất…';
  build().then(function(data){
   var name='dispatch_incident_'+stamp(new Date())+'.json';
   download(name,JSON.stringify(data,null,2));
   window.__lastDispatchExport=data;
   msg.dataset.done='1';
   msg.textContent='Đã xuất '+name+(data.routing.status==='ok'?'':' (chưa có đủ quãng đường lái xe)')+'.';
  }).catch(function(e){msg.textContent='Không xuất được: '+(e&&e.message||e)}).then(function(){btn.disabled=!inc});
 };
 window.exportDispatchSnapshot=build;

 /* ---- Tự nạp lịch trực từ duty_schedule.json cạnh exe (GET /schedule.json) ---- */
 function autoLoadSchedule(){
  if(typeof fetch!=='function'||location.protocol==='file:')return;
  fetch('/schedule.json',{cache:'no-store'}).then(function(r){
   if(!r.ok)return null;
   return r.text();
  }).then(function(txt){
   if(txt==null)return;
   var j;
   try{j=JSON.parse(txt.replace(/^\uFEFF/,''))}catch(e){return}
   if(!j||typeof j!=='object')return;
   var recs=fromJSON(j);
   if(!Array.isArray(recs)||!recs.length)return;
   var res=ingest(recs);
   refresh();
   var note='Đã tự nạp lịch trực từ duty_schedule.json ('+res.n+' dòng, '+res.days+' ngày).';
   var src=$('src'); if(src)src.textContent=note+' '+src.textContent;
   var im=$('imsg'); if(im)im.textContent=note;
   var em=$('exportMsg'); if(em){em.dataset.done='1';em.textContent=note}
   window.__scheduleAutoLoaded={rows:res.n,days:res.days};
  }).catch(function(){/* không có file hoặc không chạy qua exe: giữ lịch mặc định */});
 }
 autoLoadSchedule();


 /* ---- File lịch trực là ảnh chụp cả ngày: đội không có trong file cho ngày đó = chưa nhập.
    Xoá dữ liệu cũ (kể cả lịch gốc nhúng sẵn) của các đội đó, để danh sách ✓/✗ đúng. ---- */
 var snapshotDays=null;
 if(typeof ingest==='function'){
  var baseIngestSnap=ingest;
  ingest=function(recs){
   if(!snapshotDays&&Array.isArray(recs)){try{var dd={};recs.forEach(function(x){var d=normDate(x.date);if(!d)return;var sc=norm(x.scope||(x.unit?'doi':'phong'));dd[d]=dd[d]||{};if(sc!=='phong'){var t=teamByUnit(x.unit);if(t)dd[d][t.key]=1}});snapshotDays=dd}catch(e){snapshotDays=null}}
   var res=baseIngestSnap.apply(this,arguments);
   try{
    if(snapshotDays&&typeof OV!=='undefined'){
     var changed=false;
     Object.keys(snapshotDays).forEach(function(d){
      var o=OV.days[d]=OV.days[d]||{phong:[],doi:{}};
      D.teams.forEach(function(t){if(!snapshotDays[d][t.key]){o.doi[t.key]=[];changed=true}});
     });
     if(changed)localStorage.setItem(KEY,JSON.stringify(OV));
    }
   }catch(e){}
   snapshotDays=null;
   return res;
  };
 }
 if(typeof fromJSON==='function'){
  var baseFromJSONSnap=fromJSON;
  fromJSON=function(j){
   var recs=baseFromJSONSnap.apply(this,arguments);
   try{
    var days={};
    recs.forEach(function(x){
     var d=normDate(x.date); if(!d)return;
     var sc=norm(x.scope||(x.unit?'doi':'phong'));
     days[d]=days[d]||{};
     if(sc!=='phong'){var t=teamByUnit(x.unit); if(t)days[d][t.key]=1}
    });
    snapshotDays=days;
   }catch(e){snapshotDays=null}
   return recs;
  };
 }
 /* ---- Nút "Lịch trực X/21": bấm để mở danh sách đội đã nhập (✓) / chưa nhập (✗), bấm lại để thu gọn ---- */
 (function(){
  var side=document.getElementById('side'), themeBtn=document.getElementById('themeToggle');
  if(!side||!themeBtn||typeof dayData!=='function'||typeof D==='undefined')return;
  var row=document.createElement('div'); row.className='top-tools';
  themeBtn.parentNode.insertBefore(row,themeBtn);
  row.appendChild(themeBtn);
  var b=document.createElement('button');
  b.id='dutyChecklistBtn'; b.type='button'; b.setAttribute('aria-expanded','false'); b.setAttribute('aria-controls','dutyChecklistPanel');
  row.appendChild(b);
  var panel=document.createElement('div'); panel.id='dutyChecklistPanel'; panel.hidden=true;
  row.parentNode.insertBefore(panel,row.nextSibling);
  var PLACEHOLDER={'':'1','-':'1','?':'1','??':'1','???':'1','nan':'1','none':'1','null':'1','<na>':'1','n/a':'1','0':'1',
   'chua tao':'1','chua nhap':'1','khong':'1','khong co':'1'};
  function normTxt(v){var s=String(v==null?'':v).normalize('NFD').replace(/[\u0300-\u036f]/g,'').replace(/đ/g,'d').replace(/Đ/g,'D');return s.split(/\s+/).filter(Boolean).join(' ').toLowerCase()}
  function realPeople(a){return (a||[]).filter(function(e){return e&&!PLACEHOLDER[normTxt(e.n)]})}
  function escHtml(v){return String(v==null?'':v).replace(/[&<>"']/g,function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]})}
  function teamsOrdered(){return D.teams.slice().sort(function(a,b){return a.id-b.id})}
  function compute(){
   var d=document.getElementById('dt').value, x=d?dayData(d):null;
   var teams=teamsOrdered().map(function(t){var p=x?realPeople(x.doi[t.key]):[];return {name:t.short||t.name,ok:p.length>0,who:p.map(function(e){return e.n}).join(', ')}});
   var phong=x?realPeople(x.phong):[];
   return {date:d,hasDay:!!x,teams:teams,phongOk:phong.length>0,phongN:phong.length,
           done:teams.filter(function(t){return t.ok}).length,total:teams.length};
  }
  function render(){
   var c=compute(), miss=c.total-c.done, open=!panel.hidden;
   b.innerHTML=(miss?'✗':'✓')+' Lịch trực '+c.done+'/'+c.total+(miss?' <span class="ck-miss">· thiếu '+miss+'</span>':'')+' '+(open?'▴':'▾');
   b.title='Bấm để '+(open?'thu gọn':'xem')+' đội nào đã nhập lịch trực'+(c.date?' ngày '+c.date.split('-').reverse().join('/'):'');
   if(!open)return;
   var h='<div class="ck-head">Ngày '+(c.date?c.date.split('-').reverse().join('/'):'—')+' · Đã nhập: '+c.done+' · Chưa nhập: '+miss+(c.hasDay?'':' · chưa có lịch ngày này')+'</div>';
   h+='<div class="ck-row '+(c.phongOk?'ck-yes':'ck-no')+'"><span class="ck-badge">'+(c.phongOk?'✓':'✗')+'</span><span class="ck-name">Phòng (trực chỉ huy, trực ban…)</span>'+(c.phongOk?'<span class="ck-who">'+c.phongN+' người</span>':'<span class="ck-state">Chưa nhập</span>')+'</div>';
   h+='<div class="ck-sep">'+c.total+' đội</div>';
   c.teams.forEach(function(t){
    h+='<div class="ck-row '+(t.ok?'ck-yes':'ck-no')+'"><span class="ck-badge">'+(t.ok?'✓':'✗')+'</span><span class="ck-name">'+escHtml(t.name)+'</span>'+(t.ok?'<span class="ck-who">'+escHtml(t.who)+'</span>':'<span class="ck-state">Chưa nhập</span>')+'</div>'});
   panel.innerHTML=h;
  }
  b.onclick=function(){panel.hidden=!panel.hidden;b.setAttribute('aria-expanded',String(!panel.hidden));render()};
  if(typeof refresh==='function'){var baseRefresh=refresh;refresh=function(){var r=baseRefresh.apply(this,arguments);try{render()}catch(e){}return r}}
  var dt=document.getElementById('dt'); if(dt)dt.addEventListener('change',function(){setTimeout(render,0)});
  window.__dutyChecklist=compute;
  render();
 })();
})();
</script>
