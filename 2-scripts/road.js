 // ---- Xếp đội gần nhất theo đường đi ----
 window.fmtEta=function(sec){sec=Math.max(0,Math.round(sec||0));var m=Math.floor(sec/60),s=sec%60;return m+' phút '+(s<10?'0':'')+s+' giây'};
 var OSRM='https://router.project-osrm.org';
 function goi(u){var c=new AbortController();setTimeout(function(){c.abort()},10000);
  return fetch(OSRM+u,{signal:c.signal}).then(function(r){return r.json()}).then(function(j){if(j.code!=='Ok')throw 0;return j})}
 var tb=L.DomUtil.create('div','muted');tb.id='tb';$('teams').parentNode.insertBefore(tb,$('teams'));
 drawRoute=function(){var t=sel,p=inc,my=tok;
  if(route){map.removeLayer(route);route=null}
  if(t&&p&&t.geo)route=L.layerGroup([
   L.geoJSON(t.geo,{interactive:false,style:{color:'#eab308',weight:10,opacity:.95,lineCap:'round',lineJoin:'round'}}),
   L.geoJSON(t.geo,{interactive:false,style:{color:'#d50000',weight:6,opacity:.95,lineCap:'round',lineJoin:'round'}})
  ]).addTo(map);
  if(!t||!p||t.geo)return;
  goi('/route/v1/driving/'+t.lng+','+t.lat+';'+p.lng+','+p.lat+'?overview=full&geometries=geojson').then(function(j){
   if(my!==tok||sel!==t)return;t.geo=j.routes[0].geometry;drawRoute()}).catch(function(){if(my===tok&&sel===t)$('tb').textContent='Không tải được tuyến đường đến đội này.'})};
 rank=function(){if(!inc)return;var my=++tok,ds=D.teams;
  ds.forEach(function(t){t.d=hav(inc.lat,inc.lng,t.lat,t.lng);t.rd=null;t.eta=null;t.geo=null;t.tried=false});
  ranked=ds.slice().sort(function(a,b){return a.d-b.d});sel=null;renderTeams();drawRoute();
  $('tb').textContent='Đang tính đường đi…';
  var toaDo=ds.map(function(t){return t.lng+','+t.lat}).concat(inc.lng+','+inc.lat).join(';');
  goi('/table/v1/driving/'+toaDo+'?destinations='+ds.length+'&annotations=duration,distance').then(function(j){
   if(my!==tok)return;
   ds.forEach(function(t,i){var s=j.durations[i][0],m=j.distances[i][0];t.tried=true;if(s!=null&&m!=null){t.rd=m/1000;t.eta=Math.round(s)}});
   ranked=ds.slice().sort(function(a,b){return (a.rd==null?1e9:a.rd)-(b.rd==null?1e9:b.rd)||a.d-b.d});
   sel=ranked[0];renderTeams();drawRoute();$('tb').textContent='Xếp theo quãng đường lái xe (ngắn nhất trước).'
  }).catch(function(){if(my!==tok)return;ds.forEach(function(t){t.tried=true});renderTeams();
   $('tb').textContent='Không tính được đường đi (mất mạng hoặc máy chủ bận). Thứ tự dưới đây chỉ ước tính theo vị trí.'})};
