// Populate only absent exact parcel geometries. Preserve all earlier snapshots.
const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const {promisify}=require('node:util'),exec=promisify(require('node:child_process').execFile);
const dir=path.join(__dirname,'../map/data'),html=fs.readFileSync(path.join(dir,'../index.html'),'utf8');
const read=name=>JSON.parse(fs.readFileSync(path.join(dir,name),'utf8'));
const source='https://inspire.cadastre.bg/arcgis/rest/services/Cadastral_Parcel/MapServer/0/query';
const file='agkk-exact-supplement-v1.json';
const dest=path.join(dir,file);
const previous=fs.existsSync(dest)?read(file).features:{};
const known=new Set(['agkk-built-vei-cache.json','agkk-lozenets-parcels-v1.json','agkk-renewable-parcels-v1.json'].flatMap(x=>Object.keys(read(x).features)));
const refresh=process.argv.includes('--refresh');
const ids=new Set();
for(const name of ['operatingSolarProjects','cadastralProjects']){
  const text=html.match(new RegExp('const\\s+'+name+'\\s*=\\s*(\\[[\\s\\S]*?\\n\\s*\\]);'))[1];
  for(const p of vm.runInNewContext(text,{}, {timeout:1000}))for(const ref of p.parcels||[]){
    if(!/^\d+\.\d+\.\d+$/.test(ref))throw Error('Invalid cadastral ID '+ref);
    if(!known.has(ref)&&(refresh||!previous[ref]))ids.add(ref);
  }
}
const refs=[...ids];
const results=new Map();
let cursor=0;
function valid(r){
  return r.length>=4&&r[0][0]===r.at(-1)[0]&&r[0][1]===r.at(-1)[1]&&r.every(([x,y])=>Number.isFinite(x)&&Number.isFinite(y)&&x>=22&&x<=29&&y>=41&&y<=44.5);
}
async function worker(){
  while(cursor<refs.length){
    const batch=refs.slice(cursor,cursor+22);cursor+=22;
    try{
      const {stdout}=await exec('curl',['-fsSL','--max-time','35','-G',source,'--data-urlencode',"where=nationalcadastralref IN ('"+batch.join("','")+"')",'--data-urlencode','outFields=nationalcadastralref,areavalue,areavalue_uom,admunit,id_namespace','--data','returnGeometry=true&outSR=4326&f=json'],{maxBuffer:20000000});
      const data=JSON.parse(stdout);
      if(data.spatialReference?.wkid!==4326||data.geometryType!=='esriGeometryPolygon'||data.exceededTransferLimit)throw Error('Invalid or incomplete batch');
      for(const row of data.features){
        const ref=row.attributes.nationalcadastralref,rings=row.geometry?.rings;
        if(!batch.includes(ref)||!rings?.length||!rings.every(valid))continue;
        // Esri's first ring is clockwise. Do not mistake a second exterior for a hole.
        const area=ring=>ring.slice(1).reduce((sum,[x,y],i)=>sum+ring[i][0]*y-ring[i][1]*x,0);
        if(area(rings[0])>=0||rings.slice(1).some(ring=>area(ring)<=0))continue;
        if(results.has(ref)){results.set(ref,null);continue;}
        results.set(ref,{type:'Feature',properties:{...row.attributes,__bgwfGeometryQuality:'exact'},geometry:{type:'Polygon',coordinates:rings}});
      }
      console.log(batch[0],data.features.length,'/',batch.length);
    }catch(e){console.warn(batch[0],e.message.slice(0,100));}
  }
}
(async()=>{
  await Promise.all([worker(),worker(),worker()]);
  const features={...previous};
  for(const ref of refs)if(results.get(ref))features[ref]=results.get(ref);
  const featureCount=Object.keys(features).length;
  console.log({requested:ids.size,featureCount,retained:Object.keys(previous).length,missing:refs.filter(ref=>!features[ref]).length});
  if(![...results.values()].some(Boolean))return;
  fs.writeFileSync(dest+'.tmp',JSON.stringify({schema:'bgwf-agkk-exact-v1',source,generatedAt:new Date().toISOString(),featureCount,features})+'\n');
  fs.renameSync(dest+'.tmp',dest);
})();
