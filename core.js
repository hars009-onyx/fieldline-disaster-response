/* Fieldline: pure, testable mission logic. */
const Fieldline = (() => {
  const R = 6371008.8, rad = Math.PI / 180;
  const finite = (v) => typeof v === 'number' && Number.isFinite(v);
  function coordinates(lat, lon) { return finite(lat) && finite(lon) && Math.abs(lat) <= 90 && Math.abs(lon) <= 180; }
  function distance(a,b) {
    if (!coordinates(a.lat,a.lon)||!coordinates(b.lat,b.lon)) throw Error('Invalid coordinates');
    const h = Math.sin((b.lat-a.lat)*rad/2)**2 + Math.cos(a.lat*rad)*Math.cos(b.lat*rad)*Math.sin((b.lon-a.lon)*rad/2)**2;
    return 2*R*Math.asin(Math.sqrt(Math.min(1,h)));
  }
  function project(m,x,y) {
    const keys=['lat','lon','height','fx','fy','cx','cy','yaw','pitch','roll'];
    if (!m || !keys.every(k=>finite(m[k])) || !coordinates(m.lat,m.lon) || Math.abs(m.lat)>89 || m.height<=0 || m.fx<=0 || m.fy<=0 || !finite(x)||!finite(y)) throw Error('Invalid camera metadata');
    // Nadir camera: x right, y down image, z downward. World ENU at zero yaw.
    let a=(x-m.cx)/m.fx, b=-(y-m.cy)/m.fy, c=-1;
    const r=m.roll*rad,p=m.pitch*rad,t=m.yaw*rad;
    [b,c]=[b*Math.cos(r)-c*Math.sin(r),b*Math.sin(r)+c*Math.cos(r)];
    [a,c]=[a*Math.cos(p)+c*Math.sin(p),-a*Math.sin(p)+c*Math.cos(p)];
    [a,b]=[a*Math.cos(t)+b*Math.sin(t),-a*Math.sin(t)+b*Math.cos(t)];
    if(c>=-0.05) throw Error('Ray does not intersect ground reliably');
    const k=-m.height/c; const lat=m.lat+b*k/R/rad, lon=m.lon+a*k/(R*Math.cos(m.lat*rad))/rad;
    if(!coordinates(lat,lon)) throw Error('Projection outside valid coordinates');
    return {lat,lon};
  }
  function validate(input) {
    if(!Array.isArray(input)||input.length>10000) throw Error('Expected an array of at most 10,000 detections');
    return input.map((d,i)=>{
      if(!d||typeof d!=='object'||!coordinates(d.lat,d.lon)||typeof d.class!=='string'||!d.class.trim()||d.class.length>60||!finite(d.confidence)||d.confidence<0||d.confidence>1||!Array.isArray(d.bbox)||d.bbox.length!==4||!d.bbox.every(v=>finite(v)&&v>=0)||d.bbox[2]<=d.bbox[0]||d.bbox[3]<=d.bbox[1]||typeof d.timestamp!=='string'||!Number.isFinite(Date.parse(d.timestamp))) throw Error('Invalid detection at row '+(i+1));
      return {id:String(i+1),class:d.class.trim(),lat:d.lat,lon:d.lon,confidence:d.confidence,bbox:d.bbox.slice(),timestamp:new Date(d.timestamp).toISOString(),zone:String(d.zone||'Unassigned').slice(0,80)};
    });
  }
  function plan(zones,resources) {
    const remaining={...resources};
    return zones.map(z=>({...z,score:Math.round(100*(.40*z.life+.25*z.damage+.20*z.exposure+.15*(1-z.access)))})).sort((a,b)=>b.score-a.score).map(z=>{
      const type=z.access<.5?'boats':'teams';const need=Math.max(1,Math.ceil(z.life*3)); const assigned=Math.min(remaining[type]||0,need);remaining[type]=(remaining[type]||0)-assigned;
      return {...z,type,assigned,need,reason:`Life risk ${Math.round(z.life*100)}%, damage ${Math.round(z.damage*100)}%, exposure ${Math.round(z.exposure*100)}%, access ${Math.round(z.access*100)}%. ${z.access<.5?'Water access suggested; verify navigability.':'Ground team suggested; verify roads.'} ${assigned<need?'Capacity shortfall.':''}`};
    });
  }
  function route(nodes,edges,start,end) {
    const dist=Object.fromEntries(nodes.map(n=>[n,Infinity])),prev={},todo=new Set(nodes);if(!todo.has(start)||!todo.has(end))return null;dist[start]=0;
    while(todo.size){let u=[...todo].reduce((a,b)=>dist[a]<=dist[b]?a:b);if(!Number.isFinite(dist[u]))break;todo.delete(u);if(u===end)break;for(const e of edges){if(e.blocked||!finite(e.cost)||e.cost<0)continue;const v=e.a===u?e.b:e.b===u?e.a:null;if(v&&todo.has(v)&&dist[u]+e.cost<dist[v]){dist[v]=dist[u]+e.cost;prev[v]=u;}}}
    if(!Number.isFinite(dist[end]))return null;let path=[end];while(path[0]!==start)path.unshift(prev[path[0]]);return {path,cost:dist[end]};
  }
  function geojson(records){return {type:'FeatureCollection',features:records.map(({lat,lon,...properties})=>({type:'Feature',geometry:{type:'Point',coordinates:[lon,lat]},properties}))};}
  function csv(records){const keys=['id','class','lat','lon','confidence','bbox','timestamp','zone'];const cell=v=>{let s=Array.isArray(v)?v.join(' '):String(v??'');if(/^[\s]*[=+@\-]/.test(s)&&typeof v!=='number')s="'"+s;return '"'+s.replace(/"/g,'""')+'"';};return [keys.join(','),...records.map(r=>keys.map(k=>cell(r[k])).join(','))].join('\n');}
  return {distance,project,validate,plan,route,geojson,csv};
})();
if(typeof module!=='undefined') module.exports=Fieldline;
