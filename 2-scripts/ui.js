<style>
.tabs{display:flex;gap:6px;margin:8px 0}
.tabs button{flex:1}
.tabs button:not(.on){background:#e5e7eb;color:#111827}
.sp{width:24px;height:24px;border-radius:50%;border:2px solid #fff;font:14px/20px Arial;text-align:center;box-shadow:0 1px 4px #0008}
.warn{color:#b91c1c;font-weight:700;font-size:13px}
.trucks{margin-top:2px}
.duty-more{margin-top:8px}
.duty-more summary{font-size:13px}
.veh-details{margin-top:4px}
.veh-details summary{font-size:13px}
.veh{margin:4px 0 6px;font-size:13px}
</style>
<script>
(function(){
 var KINDS=[['police','Công an địa phương','👮','#2563eb'],['power','Điện lực','⚡','#ca8a04'],['water','Cấp nước','💧','#0369a1']];
 var side=$('side'),incidentBox=$('q').closest('.box');
 var tabs=document.createElement('div'),one=document.createElement('div'),two=document.createElement('div');
 tabs.className='tabs';
 tabs.innerHTML='<button id="tab1" class="on">🚒 Trạm gần nhất</button><button id="tab2">🤝 Lực lượng phối hợp</button>';
 Array.prototype.slice.call(side.children).forEach(function(el){if(el!==incidentBox)one.appendChild(el)});
 var dutyBox=one.querySelector('#dt').closest('.box'),list=one.querySelector('#teams').closest('.box');
 one.insertBefore(dutyBox,one.firstChild);one.insertBefore(list,dutyBox.nextSibling);
 side.appendChild(tabs);side.appendChild(one);side.appendChild(two);
 two.style.display='none';

 var active=1,token=0,near={},layer=L.layerGroup().addTo(map);
 function truckCount(v){return v==null||v===''?'—':String(v)}
 function truckLine(t){
  var x=t&&t.trucks||{};
  return '<div class="trucks muted" title="Xe chữa cháy · Xe cứu nạn cứu hộ · Xe tiếp nước">CC: '+esc(truckCount(x.fire))+' · CNCH: '+esc(truckCount(x.rescue))+' · Tiếp nước: '+esc(truckCount(x.water))+'</div>'}
 function vehicleList(t){
  var src=t&&t.vehicles&&typeof t.vehicles==='object'?t.vehicles:{},keys=['fire','rescue','water','other'],out={fire:[],rescue:[],water:[],other:[]};
  keys.forEach(function(k){out[k]=Array.isArray(src[k])?src[k].filter(function(v){return v&&typeof v==='object'}):[]});
  return out}
 function vehicleCount(t){var v=vehicleList(t);return v.fire.length+v.rescue.length+v.water.length+v.other.length}
 function vehicleText(v,empty){return v==null||v===''?empty:String(v)}
 function vehicleBlock(t){
  var groups=[['fire','Xe chữa cháy'],['rescue','Xe cứu nạn cứu hộ'],['water','Xe tiếp nước'],['other','Xe khác']],list=vehicleList(t),n=vehicleCount(t),h;
  if(!n)return '';
  h='<details class="veh-details"><summary>Chi tiết phương tiện ('+n+')</summary>';
  groups.forEach(function(g){
   if(!list[g[0]].length)return;
   h+='<div class="grp">'+esc(g[1])+'</div>'+list[g[0]].map(function(v){
    return '<div class="veh"><div><b>Biển số:</b> '+esc(vehicleText(v.plate,'Không BKS'))+'</div><div><b>Loại xe:</b> '+esc(vehicleText(v.type,'—'))+'</div><div><b>Hãng:</b> '+esc(vehicleText(v.brand,'—'))+'</div></div>'}).join('')});
  return h+'</details>'}
 function fleetBlock(t){return truckLine(t)+vehicleBlock(t)}
 function bindVehicleDetails(root){
  Array.prototype.forEach.call((root||document).querySelectorAll('details.veh-details'),function(el){
   el.onclick=function(ev){ev.stopPropagation()}})}
 var baseTeams=renderTeams;
 renderTeams=function(){
  baseTeams();
  Array.prototype.forEach.call(document.querySelectorAll('#teams .team'),function(el){
   var t=ranked[+el.dataset.i],box=el.querySelector('.t>div:last-child');
   if(!t||!box||box.querySelector('.trucks'))return;
   var addr=box.querySelector('.muted');
   if(addr)addr.insertAdjacentHTML('afterend',fleetBlock(t));
   else box.insertAdjacentHTML('afterbegin',fleetBlock(t))});
  bindVehicleDetails(document.getElementById('teams'))};
 var basePopup=popup;
 popup=function(t){
  var h=basePopup(t),mark='</b><br>'+esc(t.addr),block=fleetBlock(t);
  h=h.indexOf(mark)>=0?h.replace(mark,mark+'<br>'+block):h+'<br>'+block;
  setTimeout(function(){bindVehicleDetails(document)},0);
  return h};
 function dutyRoleKey(role){
  var r=norm(role);
  if(r==='lanh dao phong'||r.indexOf('lanh dao phong ')===0)return 'Lãnh đạo Phòng';
  if(r==='truc chi huy cap doi'||r.indexOf('truc chi huy cap doi ')===0)return 'Trực chỉ huy cấp Đội';
  if(r==='truc ban')return 'Trực ban';
  return null}
 var basePhong=renderPhong;
 renderPhong=function(){
  basePhong();
  var x=dayData($('dt').value);if(!x)return;
  var order=['Lãnh đạo Phòng','Trực chỉ huy cấp Đội','Trực ban'],groups={'Lãnh đạo Phòng':[],'Trực chỉ huy cấp Đội':[],'Trực ban':[]},extra=[],extraOrder=[];
  x.phong.forEach(function(e){
   var k=dutyRoleKey(e.ro);
   if(k){groups[k].push(e);return}
   var role=e.ro||'Khác';
   if(extraOrder.indexOf(role)<0)extraOrder.push(role);
   extra.push(e)});
  var h='';
  order.forEach(function(k){if(groups[k].length)h+='<div class="grp">'+esc(k)+'</div>'+groups[k].map(person).join('')});
  if(!h)h='<div class="muted">Không có lãnh đạo Phòng, trực chỉ huy cấp Đội hoặc trực ban trong ngày này.</div>';
  if(extra.length){
   h+='<details class="duty-more"><summary>Xem thêm đơn vị khác ('+extra.length+')</summary>';
   extraOrder.forEach(function(role){
    h+='<div class="grp">'+esc(role)+'</div>'+extra.filter(function(e){return (e.ro||'Khác')===role}).map(person).join('')});
   h+='</details>'}
  $('phong').innerHTML=h+'<div class="muted" style="margin-top:4px">Nguồn: '+esc(x.src)+'</div>'};
 renderPhong();
 function render(){
  two.innerHTML=KINDS.map(function(k){
   var p=near[k[0]],h='<div class="box"><h2>'+k[2]+' '+k[1]+' gần nhất</h2>';
   if(!inc)return h+'<div class="muted">Chọn điểm sự cố trên bản đồ.</div></div>';
   if(!p)return h+'<div class="muted">Chưa có dữ liệu.</div></div>';
   if(/\(MẪU\)/.test(p.name))h+='<div class="warn">Dữ liệu mẫu, không dùng để điều động.</div>';
   h+='<div class="lbl">'+esc(p.name)+'</div><div class="muted">'+esc(p.addr)+'</div><div>'+tel(p.ph)+'</div>';
   h+='<div>'+(p.rd!=null?'Lái xe: <span class="km">'+p.rd.toFixed(1)+' km</span> · <span class="eta">~'+fmtEta(p.eta)+'</span>'
      :'<span class="muted">'+(p.tried?'Chưa tính được đường đi; điểm này được ước tính theo vị trí.':'đang tính đường đi…')+'</span>')+'</div>';
   return h+'</div>'}).join('')}
 function draw(){
  layer.clearLayers();
  if(active!==2||!inc)return;
  KINDS.forEach(function(k){var p=near[k[0]];if(!p)return;
   if(k[0]==='police'&&p.geo){
    L.geoJSON(p.geo,{interactive:false,style:{color:'#eab308',weight:10,opacity:.95,lineCap:'round',lineJoin:'round'}}).addTo(layer);
    L.geoJSON(p.geo,{interactive:false,style:{color:k[3],weight:6,opacity:.95,lineCap:'round',lineJoin:'round'}}).addTo(layer)}
   L.marker([p.lat,p.lng],{zIndexOffset:900,icon:L.divIcon({className:'',html:'<div class="sp" style="background:'+k[3]+'">'+k[2]+'</div>',iconSize:[24,24],iconAnchor:[12,12]})})
    .bindPopup('<b>'+esc(p.name)+'</b><br>'+esc(p.addr)+'<br>'+tel(p.ph)+(p.rd!=null?'<br>Lái xe: '+p.rd.toFixed(1)+' km, ~'+fmtEta(p.eta):'')).addTo(layer)})}
 function get(u){
  var c=new AbortController();setTimeout(function(){c.abort()},10000);
  return fetch('https://router.project-osrm.org'+u,{signal:c.signal}).then(function(r){return r.json()}).then(function(j){if(j.code!=='Ok')throw 0;return j})}
 function find(){
  var my=++token;near={};
  KINDS.forEach(function(k){
   // hỏi đường đi cho 15 điểm quanh sự cố, rồi chọn điểm lái xe ngắn nhất
   var c=(D.support[k[0]]||[]).map(function(s){return Object.assign({},s,{d:hav(inc.lat,inc.lng,s.lat,s.lng)})})
     .sort(function(a,b){return a.d-b.d}).slice(0,15);
   if(!c.length)return;
   near[k[0]]=c[0];
   var xy=c.map(function(p){return p.lng+','+p.lat}).concat(inc.lng+','+inc.lat).join(';');
   get('/table/v1/driving/'+xy+'?destinations='+c.length+'&annotations=duration,distance').then(function(j){
    c.forEach(function(p,i){var s=j.durations[i][0],m=j.distances[i][0];if(s!=null&&m!=null){p.rd=m/1000;p.eta=Math.round(s)}});
    var p=c.filter(function(p){return p.rd!=null}).sort(function(a,b){return a.rd-b.rd})[0]||c[0];
    p.tried=true;if(my!==token)return;near[k[0]]=p;render();draw();
    if(k[0]!=='police')return;
    return get('/route/v1/driving/'+p.lng+','+p.lat+';'+inc.lng+','+inc.lat+'?overview=full&geometries=geojson').then(function(r){
     if(my!==token)return;p.geo=r.routes[0].geometry;draw()})
   }).catch(function(){c[0].tried=true;if(my===token){render();draw()}})});
  render();draw()}

 function show(n){
  active=n;one.style.display=n===1?'':'none';two.style.display=n===2?'':'none';
  $('tab1').className=n===1?'on':'';$('tab2').className=n===2?'on':'';
  if(n===2&&inc&&!Object.keys(near).length)find();
  drawRoute();draw()}
 var baseRoute=drawRoute,baseSet=setInc;
 drawRoute=function(){baseRoute();if(active===2&&window.route){map.removeLayer(window.route);window.route=null}};
 setInc=function(lat,lng,label){baseSet(lat,lng,label);near={};token++;if(active===2)find();else render()};
 $('tab1').onclick=function(){show(1)};$('tab2').onclick=function(){show(2)};
 render();
})();
</script>
