from calculate import sample
from osgeo import ogr
union=ogr.Geometry(ogr.wkbMultiPolygon)
from osgeo import ogr,osr
import json
s=ogr.Open('solar.gpkg')
d=ogr.Open('ds_prc_2025_public_shp/ds_prc_2025_public.shp')
l=d.GetLayer()
out=osr.SpatialReference();out.ImportFromEPSG(4326);out.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
tr=osr.CoordinateTransformation(l.GetSpatialRef(),out)
fields={};cuts=[]
def add(g,p):
    g=g.Clone();g.Transform(tr)
    return dict(type='Feature',properties=p,geometry=json.loads(g.ExportToJson(['COORDINATE_PRECISION=7'])))
for f in s.GetLayer():
    g=f.geometry()
    l.SetSpatialFilter(g)
    for r in l:
        a=r.geometry().MakeValid()
        b=g.Intersection(a)
        if b is None:raise Exception()
        if b.GetDimension()!=2 or b.GetArea()<1:continue
        ref=r['FID']
        if ref not in fields:
            fields[ref]=add(a,dict(ref=ref,crop=r["CROP_NAME"]))
            fields[ref]["properties"]["areas"]=sample(ogr.CreateGeometryFromJson(json.dumps(fields[ref]["geometry"])),None)
        union=union.Union(b)
        cuts.append(add(b,dict(ref=ref,cut=True,area=round(b.GetArea(),1))))
print(union.GetArea())
print(len(fields),len(cuts),sum(c['properties']['area'] for c in cuts))
json.dump(dict(type='FeatureCollection',features=list(fields.values())+cuts),open('fields.json','w'),ensure_ascii=False,separators=(',',':'))
