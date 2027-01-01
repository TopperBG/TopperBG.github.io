const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

const html = fs.readFileSync('map/index.html', 'utf8');
const overlapCode = html.slice(html.indexOf('const overlapGeoJSON='), html.indexOf('// ---------- Wind ----------'));
const timers = new Map();
let nextTimer = 0;
const context = vm.createContext({
  console, navigator: {userAgent: ''}, TextEncoder, TextDecoder, URL, URLSearchParams,
  setTimeout(callback) { timers.set(++nextTimer, callback); return nextTimer; },
  clearTimeout(id) { timers.delete(id); }
});
vm.runInContext(fs.readFileSync(process.argv[2], 'utf8'), context);
vm.runInContext(fs.readFileSync('map/data/vendor/polygon-clipping-0.15.7.umd.min.js', 'utf8'), context);
vm.runInContext(`
  const window={polygonClipping};
  const GeoJSON=ol.format.GeoJSON;
  const getGeodesicArea=ol.sphere.getArea;
  const solarSource=new ol.source.Vector(),windSource=new ol.source.Vector(),naturaSource=new ol.source.Vector();
  const industryFootprintSource=new ol.source.Vector(),industrialAuxSource=new ol.source.Vector();
  const naturaRenewablesOverlapSource=new ol.source.Vector(),naturaIndustryOverlapSource=new ol.source.Vector();
  const naturaRenewablesOverlapLayer=new ol.layer.Vector(),naturaIndustryOverlapLayer=new ol.layer.Vector();
  const layerVisibility={natura:true,solar:true,wind:true,industry:false};
  const naturaOverlapIndicator={innerHTML:'',classList:{toggle(){}}};
  let naturaLoadState='ready',passes=0;
  function updateDebugLayerCounts(){passes++;}
  function dbgWarn(key,{error}){throw Error(key+': '+error);}
  function cloneGeoFeature(raw){
    return new GeoJSON().readFeature(raw,{featureProjection:'EPSG:3857'});
  }
  function polygon(lon,lat){
    const east=lon+.01,north=lat+.01;
    return cloneGeoFeature({type:'Feature',properties:{SiteCode:'BG1'},geometry:{type:'Polygon',coordinates:[
      [[lon,lat],[east,lat],[east,north],[lon,north],[lon,lat]]
    ]}});
  }
  naturaSource.addFeature(polygon(25,42));
  solarSource.addFeature(polygon(25,42));
  windSource.addFeature(new ol.Feature(new ol.geom.Point(ol.proj.fromLonLat([25.005,42.005]))));
  ${overlapCode}
  watchIndustryOverlapSource(industrialAuxSource);
`, context);

const run = code => vm.runInContext(code, context);
function flush() {
  const queued = [...timers.values()];
  timers.clear();
  queued.forEach(callback => callback());
}
const summary = () => run('naturaOverlapIndicator.innerHTML');
run('refreshNaturaOverlapSolarAssets()');
flush();
assert.match(summary(), /1 полигонни обекта · 1 зони · 1 ВяЕИ точки/);
assert.match(summary(), /Пресичането е сигнал/);
assert.equal(run('passes'), 1);

for(let batch=0;batch<31;batch++){
  run('solarSource.clear(); solarSource.addFeatures([polygon(25,42),polygon(25.002,42.002)])');
  flush();
  assert.equal(run('passes'),1);
}
run('solarSource.clear(); solarSource.addFeatures([polygon(25,42),polygon(25.002,42.002)]); windSource.getFeatures()[0].set("selected",true); industrialAuxSource.addFeature(polygon(25,42))');
assert.equal(timers.size, 0, 'cadastral redraws, selection and hidden industry must not queue work');
assert.match(summary(), /1 полигонни обекта/);

run('refreshNaturaOverlapSolarAssets(); refreshNaturaOverlapSolarAssets()');
assert.equal(timers.size, 1);
flush();
assert.match(summary(), /2 полигонни обекта/);
assert.equal(run('passes'), 2);
assert.equal(timers.size, 0, 'calculation must settle');

run('layerVisibility.industry=true; scheduleNaturaOverlapUpdate(); industryFootprintSource.addFeature(polygon(25,42))');
flush();
assert.match(summary(), /Натура ∩ ТЕЦ\/мини/);
assert.equal(run('naturaIndustryOverlapSource.getFeatures().length'), 2);

run('layerVisibility.natura=false; scheduleNaturaOverlapUpdate()');
flush();
assert.equal(run('naturaOverlapIndicator.textContent'), '');
assert.equal(run('naturaRenewablesOverlapSource.getFeatures().length'), 0);
assert.equal(run('naturaIndustryOverlapSource.getFeatures().length'), 0);
assert.equal(timers.size, 0);
run('layerVisibility.natura=true; scheduleNaturaOverlapUpdate()');
flush();
assert.equal(run('naturaRenewablesOverlapSource.getFeatures().length'),2);
run('layerVisibility.solar=false; scheduleNaturaOverlapUpdate()');
flush();
assert.equal(run('naturaRenewablesOverlapSource.getFeatures().length'),0);
run('const root={querySelector(){return null}},solarLayer=new ol.layer.Vector();');
run(html.slice(html.indexOf('function setSearchLayerVisible('),html.indexOf('async function focusKkkrSearch(')));
run("setSearchLayerVisible('solar')");
flush();
assert.equal(run('naturaRenewablesOverlapSource.getFeatures().length'),2);
run("setSearchLayerVisible('solar')");
assert.equal(timers.size,0);
console.log('PASS Natura overlap: cached and final results, stable through intermediate redraws, no self-rescheduling, layer activation and cleanup');

// A cancelled worker cannot restore hidden results. A failed worker must use
// exactly the same main-thread fallback as a browser without Worker support.
run(`
  const GIS_CACHE_POLICY={monthKey:'2027-01'};
  const debugState={network:{}};
  const workers=[];
  class Worker {
    constructor(){workers.push(this);}
    postMessage(data){this.job=data;}
    terminate(){this.stopped=true;}
  }
  recomputeNaturaOverlaps();
  layerVisibility.natura=false;
  scheduleNaturaOverlapUpdate();
`);
flush();
assert.equal(run('workers[0].stopped'),true);
run('workers[0].onmessage({data:{rows:[]}})');
assert.equal(run('naturaRenewablesOverlapSource.getFeatures().length'),0);
run('layerVisibility.natura=true; recomputeNaturaOverlaps(); workers[1].onerror()');
assert.equal(run('naturaRenewablesOverlapSource.getFeatures().length'),2);
const worker=vm.createContext({self:{},importScripts(){},polygonClipping:run('polygonClipping')});
vm.runInContext(fs.readFileSync('map/assets/natura-worker.js','utf8'),worker);
const job=run('workers[1].job');
const rows=worker.calculate(job.zones,job.assets);
assert.equal(rows.length,4);
assert(rows.every(row=>row.labels.includes('BG1')&&row.coordinates.length));
const distant=[[[100,50],[101,50],[101,51],[100,51],[100,50]]];
const outer=[[0,0],[4,0],[4,4],[0,4],[0,0]],hole=[[1,1],[1,3],[3,3],[3,1],[1,1]];
const poly=[[outer,hole],distant];
const insideHole=[[[[1.1,1.1],[2,1.1],[2,2],[1.1,2],[1.1,1.1]]]];
assert.equal(worker.calculate([{polygon:poly,label:'hole'}],[{polygon:insideHole,candidates:[0]}])[0],null);
console.log('PASS worker cancellation, fallback, clipping and polygon holes');
