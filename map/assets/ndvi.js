// Sentinel-2 L2A, Earth Search STAC + public COGs. Loaded only on explicit request.
const base='https://earth-search.aws.element84.com/v1/search';
let reader;
const getReader=()=>reader??=new Promise((resolve,reject)=>{
  const s=document.createElement('script');s.src='./assets/geotiff-2.1.3.js';
  s.onload=()=>resolve(window.GeoTIFF);s.onerror=()=>{reader=null;reject(Error('GeoTIFF недостъпен'))};document.head.append(s);
});
async function samples(asset,points,proj,api,signal){
  if(!asset?.href?.startsWith('https://sentinel-cogs.s3.us-west-2.amazonaws.com/'))throw Error('Непознат източник');
  const tiff=await api.fromUrl(asset.href,{allowFullFile:false},signal),image=await tiff.getImage();
  const [west,south,east,north]=image.getBoundingBox();
  const xres=(east-west)/image.getWidth(),yres=(north-south)/image.getHeight();
  const positions=points.map(p=>ol.proj.transform(p,'EPSG:4326',proj)).map(([x,y])=>[Math.floor((x-west)/xres),Math.floor((north-y)/yres)]);
  const good=positions.filter(([x,y])=>x>=0&&y>=0&&x<image.getWidth()&&y<image.getHeight());
  if(!good.length)return positions.map(()=>null);
  const x0=Math.min(...good.map(p=>p[0])),y0=Math.min(...good.map(p=>p[1])),x1=Math.max(...good.map(p=>p[0]))+1,y1=Math.max(...good.map(p=>p[1]))+1;
  if((x1-x0)*(y1-y0)>250000)throw Error('Избраната площ е твърде обширна');
  const a=await image.readRasters({window:[x0,y0,x1,y1],interleave:true,signal});
  return positions.map(([x,y])=>x<x0||x>=x1||y<y0||y>=y1?null:a[(y-y0)*(x1-x0)+x-x0]);
}
function reflectance(dn,asset){
  const b=asset['raster:bands']?.[0];
  return dn===null||dn===0||!Number.isFinite(b?.scale)?null:dn*b.scale+(b.offset??0);
}
async function month(year,m,points,api,signal){
  const start=new Date(Date.UTC(year,m-1,1)),end=new Date(Date.UTC(year,m,1)-1000);
  const center=points[0],bbox=[Math.min(...points.map(p=>p[0]))-.00001,Math.min(...points.map(p=>p[1]))-.00001,Math.max(...points.map(p=>p[0]))+.00001,Math.max(...points.map(p=>p[1]))+.00001];
  const query=new URLSearchParams({collections:'sentinel-2-l2a',bbox:bbox.join(','),datetime:start.toISOString()+'/'+end.toISOString(),limit:'60'});
  const response=await fetch(base+'?'+query,{signal});
  if(!response.ok)throw Error('STAC '+response.status);
  const scenes=(await response.json()).features.filter(f=>f.properties?.['proj:epsg']&&f.assets?.red&&f.assets?.nir&&f.assets?.scl).sort((a,b)=>(a.properties['eo:cloud_cover']??100)-(b.properties['eo:cloud_cover']??100));
  let errors=0;
  for(const scene of scenes.slice(0,5)){
    try{
      const p='EPSG:'+scene.properties['proj:epsg'],a=scene.assets;
      const scl=await samples(a.scl,points,p,api,signal);
      const valid=scl.map(v=>[4,5,6].includes(v));
      if(valid.filter(Boolean).length<Math.ceil(points.length*.6))continue;
      const [red,nir]=await Promise.all([samples(a.red,points,p,api,signal),samples(a.nir,points,p,api,signal)]);
      const vals=red.map((r,i)=>{
        const x=reflectance(r,a.red),y=reflectance(nir[i],a.nir);
        return valid[i]&&x!==null&&y!==null&&x>=0&&y>=0&&x+y>0?(y-x)/(y+x):null;
      }).filter(v=>v!==null);
      if(vals.length>=Math.ceil(points.length*.6))return {month:m,date:scene.properties.datetime.slice(0,10),ndvi:vals.reduce((s,v)=>s+v,0)/vals.length,valid:vals.length,total:points.length};
    }catch(e){if(signal.aborted)throw e;errors++;}
  }
  return {month:m,status:errors?'Недостатъчни данни или грешка при четене':'Няма достатъчно чисти пиксели'};
}
export async function annualNDVI(year,points,progress,signal){
  const key='dfz-ndvi-1:'+year+':'+JSON.stringify(points.map(p=>p.map(x=>+x.toFixed(5))));
  try{const saved=localStorage.getItem(key);if(saved)return JSON.parse(saved)}catch{}
  const api=await getReader(),rows=[];
  for(const m of [4,5,6,7,8,9]){
    if(signal.aborted)throw Error('Прекъснато');
    progress(m);
    try{rows.push(await month(year,m,points,api,signal));}
    catch(e){if(signal.aborted)throw e;rows.push({month:m,status:String(e.message).slice(0,100)})}
  }
  if(rows.every(r=>Number.isFinite(r.ndvi)))try{localStorage.setItem(key,JSON.stringify(rows))}catch{}
  return rows;
}
