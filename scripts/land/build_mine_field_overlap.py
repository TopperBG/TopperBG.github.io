#!/usr/bin/env python3
"""Union DFZ 2025 z13 tile parts inside known physical mining polygons.
Requires python3-gdal; never substitutes legal concession boundaries for mining footprints."""
import argparse, concurrent.futures, datetime, hashlib, json, math, pathlib, urllib.request
from osgeo import ogr, osr, gdal
ogr.UseExceptions()
gdal.PushErrorHandler('CPLQuietErrorHandler')
BASE = 'https://raw.githubusercontent.com/TopperBG/TopperBG.github.io/dfz-tiles-2025/'
def read_json(path): return json.loads(path.read_text())
def get(path, url):
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        for attempt in range(3):
            try:
                with urllib.request.urlopen(url,timeout=45) as r: data=r.read()
                tmp=path.with_suffix(path.suffix+'.tmp'); tmp.write_bytes(data); tmp.replace(path); break
            except Exception:
                if attempt==2: raise
    return path
def srs(epsg):
    x=osr.SpatialReference();x.ImportFromEPSG(epsg);x.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER);return x
def trans(a,b): return osr.CoordinateTransformation(srs(a),srs(b))
def polygonal(g):
    if g is None or g.IsEmpty(): return None
    if not g.IsValid(): g=g.MakeValid()
    out=ogr.Geometry(ogr.wkbMultiPolygon)
    def add(x):
        if x.GetGeometryName()=='POLYGON':out.AddGeometry(x)
        elif x.GetGeometryName() in ('MULTIPOLYGON','GEOMETRYCOLLECTION'):
            for i in range(x.GetGeometryCount()):add(x.GetGeometryRef(i))
    add(g)
    return out if not out.IsEmpty() else None
def union(gs):
    out=ogr.Geometry(ogr.wkbMultiPolygon)
    for g in gs:
        if g:
            for i in range(g.GetGeometryCount()):out.AddGeometry(g.GetGeometryRef(i))
    return polygonal(out.UnionCascaded()) if not out.IsEmpty() else None
def tile_box(z,x,y):
    side=40075016.68557849/(2**z); w=-20037508.342789244+x*side; n=20037508.342789244-y*side
    e=w+side;s=n-side
    return ogr.CreateGeometryFromWkt(f'POLYGON (({w} {s},{e} {s},{e} {n},{w} {n},{w} {s}))')
def main():
    p=argparse.ArgumentParser();p.add_argument('--mines',type=pathlib.Path,required=True);p.add_argument('--cache',type=pathlib.Path,required=True);p.add_argument('--output',type=pathlib.Path,required=True);a=p.parse_args()
    m=read_json(get(a.cache/'manifest.json',BASE+'manifest.json'))
    assert m['year']==2025 and m['maxVectorZoom']==13
    src=read_json(a.mines); raw=src['features']; to_merc=trans(4326,3857); to_ll=trans(3857,4326); to_area=trans(3857,3035)
    mines=[]
    for f in raw:
        g=polygonal(ogr.CreateGeometryFromJson(json.dumps(f['geometry'])));g.Transform(to_merc);mines.append(g)
    footprint=union(mines)
    # Test bounding boxes first, then exact footprint. Intersect every tile
    # with its own unbuffered extent before merging by DFZ FID.
    keys=[]
    for k in m['vector']:
        z,x,y=map(int,k.split('/'))
        if z!=13:continue
        tile=tile_box(z,x,y)
        if footprint.Intersects(tile):keys.append(k)
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
        paths=list(ex.map(lambda k:get(a.cache/'vector'/(k+'.pbf'),BASE+'vector/'+k+'.pbf'),keys))
    parts={}
    for k,path in zip(keys,paths):
        tile=tile_box(*map(int,k.split('/')));mask=polygonal(footprint.Intersection(tile))
        if not mask:continue
        ds=ogr.Open(str(path)); assert ds is not None, path
        for feat in ds.GetLayer(0):
            geom=feat.GetGeometryRef()
            if not geom or not mask.Intersects(geom):continue
            g=polygonal(geom)
            cut=polygonal(g.Intersection(mask)) if g else None
            if cut:
                ref=str(feat.GetField('FID')); assert ref and ref!='None'
                parts.setdefault(ref,[]).append(cut)
    all_cuts=[];features=[]
    for ref,gs in sorted(parts.items()):
        g=union(gs)
        if not g:continue
        area=g.Clone();area.Transform(to_area);m2=area.GetArea()
        if m2<=0:continue
        all_cuts.append(g);gll=g.Clone();gll.Transform(to_ll)
        geometry=json.loads(gll.ExportToJson(options=['COORDINATE_PRECISION=6']))
        features.append({'type':'Feature','properties':{'ref':ref,'area':round(m2,2)},'geometry':geometry})
    total=union(all_cuts)
    if total:total.Transform(to_area)
    result={'type':'FeatureCollection','schema':'bgwf-mining-field-overlap-v1','year':m['year'],'tiles':len(keys),'sourceCount':len(raw),'sourceSha256':hashlib.sha256(a.mines.read_bytes()).hexdigest(),'sourceGeneratedAt':src.get('generatedAt'),'areaM2':round(total.GetArea(),2) if total else 0,'parcelCount':len(features),'method':'DFZ national vector cache z13, clipped to tile boundaries and unioned in EPSG:3035 for area; physical mining footprint only, no concessions','features':features}
    a.output.parent.mkdir(parents=True,exist_ok=True);a.output.write_text(json.dumps(result,ensure_ascii=False,separators=(',',':'))+'\n')
    print({k:v for k,v in result.items() if k!='features'})
if __name__=='__main__':main()
