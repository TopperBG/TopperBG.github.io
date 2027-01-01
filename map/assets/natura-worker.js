// Inputs include the exact coordinates, candidate order and zone labels.
// A changed snapshot therefore cannot reuse a stale intersection.
const snapshots={
  "c74e521e1fe4261dc70dbce5dc05205ef8b495feeaa9da6aa3b134f828440c4e": "../data/natura-all-v1.json",
  "582fef565fed681d3db8b66423f9ed38025d6dc26fd4c29fc8f16cc5bc0eb9e2": "../data/natura-solar-v1.json"
};
async function resultCache(input,month){
  if(!self.caches||!self.crypto?.subtle)return null;
  const bytes=new TextEncoder().encode(JSON.stringify(input));
  const digest=new Uint8Array(await crypto.subtle.digest('SHA-256',bytes));
  const id=Array.from(digest,x=>x.toString(16).padStart(2,'0')).join('');
  const key=new URL('./overlap-pc0157-v1-'+id,self.location.href).href;
  const cache=await caches.open('bgwf-gis-monthly-'+month);
  return {cache,key,id};
}
function bbox(rings){
  let x=Infinity,y=Infinity,u=-Infinity,v=-Infinity;
  for(const [a,b] of rings[0]){
    if(a<x)x=a;if(a>u)u=a;if(b<y)y=b;if(b>v)v=b;
  }
  return [x,y,u,v];
}
function touches([x,y,u,v],[a,b,c,d]){
  return x<=c&&u>=a&&y<=d&&v>=b;
}
function calculate(zones,assets){
  importScripts('../data/vendor/polygon-clipping-0.15.7.umd.min.js');
  const bounds=zones.map(zone=>zone.polygon.map(bbox));
  return assets.map(({polygon,candidates})=>{
    if(!candidates.length)return null;
    const extents=polygon.map(bbox);
    const pieces=[],labels=[];
    for(const index of candidates){
      const zone=zones[index];
      // Keep every ring of each candidate polygon, including holes.
      const nearby=zone.polygon.filter((_,i)=>extents.some(e=>touches(e,bounds[index][i])));
      if(!nearby.length)continue;
      const clipped=polygonClipping.intersection(polygon,nearby);
      if(clipped.length){pieces.push(clipped);labels.push(zone.label);}
    }
    if(!pieces.length)return null;
    return {coordinates:pieces.length===1?pieces[0]:polygonClipping.union(...pieces),labels};
  });
}
self.onmessage=async({data:{zones,assets,month}})=>{
  try{
    let entry;
    try{
      entry=await resultCache([zones,assets],month);
      const hit=entry&&await entry.cache.match(entry.key);
      if(hit){
        const rows=await hit.json();
        if(Array.isArray(rows)&&rows.length===assets.length){
          self.postMessage({rows,cached:true});return;
        }
      }
    }catch{/* Cache access is optional. */}
    let rows;
    if(entry&&snapshots[entry.id]){
      try{
        const response=await fetch(snapshots[entry.id],{cache:'force-cache'});
        if(!response.ok)throw Error('Missing snapshot');
        const seed=await response.json();
        if(seed.id===entry.id&&Array.isArray(seed.rows)&&seed.rows.length===assets.length)rows=seed.rows;
      }catch{/* Recompute using current inputs if the bundled result is unavailable. */}
    }
    const bundled=!!rows;
    if(!rows)rows=calculate(zones,assets);
    if(entry)try{await entry.cache.put(entry.key,new Response(JSON.stringify(rows)));}catch{}
    self.postMessage({rows,cached:bundled,bundled});
  }catch(error){self.postMessage({error:error.message});}
};
