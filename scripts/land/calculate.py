from osgeo import ogr,gdal
import numpy as np,json,math
gdal.UseExceptions()
rasters=[gdal.Open(str(y)+'.vrt') for y in (2020,2021)]
assert all(r.GetGeoTransform()==rasters[0].GetGeoTransform() for r in rasters)
X,d,_,Y,_,dy=rasters[0].GetGeoTransform()
def area(ids):
    lat=np.radians(Y+(np.asarray(list(ids),dtype='int64')//200000+.5)*dy)
    return round(float((np.cos(lat)*(.99330562/(1-.00669438*np.sin(lat)**2)**2)).sum())*(6378137*math.radians(d))**2/1000,2)
tot=[set() for _ in range(5)]
def sample(g,year):
    a,b,c,e=g.GetEnvelope()
    x,y=int((a-X)/d),int((e-Y)/dy)
    w,h=int((b-a)/d)+2,int((e-c)/d)+2
    mask=gdal.GetDriverByName('MEM').Create('',w,h,1)
    mask.SetGeoTransform((X+d*x,d,0,Y+dy*y,0,dy))
    mask.SetProjection(rasters[0].GetProjection())
    v=ogr.GetDriverByName('Memory').CreateDataSource('')
    l=v.CreateLayer('a',g.GetSpatialReference())
    f=ogr.Feature(l.GetLayerDefn());f.SetGeometry(g);l.CreateFeature(f)
    gdal.RasterizeLayer(mask,[1],l,burn_values=[1])
    i,j=np.where(mask.ReadAsArray())
    ids=(y+i)*200000+x+j
    crops=[]
    for r in rasters:
        values=r.ReadAsArray(x,y,w,h)[i,j]
        assert np.all(values>0)
        crops.append(ids[values==40])
    both=np.intersect1d(*crops)
    sets=[ids,*crops,both,both if year and year>2021 else []]
    for total,group in zip(tot,sets):total.update(group)
    return list(map(area,sets))
if __name__=="__main__":
    ds=ogr.Open('solar.json')
    records=[]
    for f in ds.GetLayer():
        g=f.geometry()
        records.append(dict(id=f['id'],year=f['year'],xy=g.GetEnvelope(),areas=sample(g,f['year'])))
    summary=list(map(area,tot))
    print(len(records),summary)
    json.dump(dict(summary=summary,records=records),open('history.json','w'))
