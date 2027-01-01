#!/usr/bin/env bash
set -euo pipefail
export GDAL_NUM_THREADS=2
src="$(find "$1" -name ds_prc_2025_public.shp -print -quit)"
out="$2"
mkdir -p "$out"
# Convert each feature once; crop and parcel id are public DFZ fields.
ogr2ogr -f GPKG "$out/fields.gpkg" "$src" -nln fields -select FID,CROP_CODE,CROP_NAME,CLAIM_YEAR -t_srs EPSG:3857 -nlt PROMOTE_TO_MULTI -makevalid -gt 65536 -lco SPATIAL_INDEX=YES
ogrinfo -al -so "$out/fields.gpkg"
# Coverage overview, at approximately 80 m grid resolution, derived from all geometries.
gdal_rasterize -burn 1 -a_nodata 0 -at -tr 80 80 -ot Byte -l fields "$out/fields.gpkg" "$out/mask.tif"
printf '0 0 0 0 0\n1 78 191 92 185\nnv 0 0 0 0\n' > "$out/colors.txt"
gdaldem color-relief "$out/mask.tif" "$out/colors.txt" "$out/rgba.tif" -alpha
gdal2tiles.py --xyz --processes=2 -r near -z 5-10 -w none "$out/rgba.tif" "$out/overview"
# Detailed field contours. Max tile size generously bounded at detail zoom; no feature cap expected.
ogr2ogr -f MVT "$out/vector" "$out/fields.gpkg" -dsco MINZOOM=11 -dsco MAXZOOM=13 -dsco MAX_SIZE=5000000 -dsco SIMPLIFICATION=1 -dsco SIMPLIFICATION_MAX_ZOOM=0 -dsco EXTENT=8192 -dsco COMPRESS=NO -lco NAME=fields
/usr/bin/python3 - "$out" <<'PY'
import os,json,sys
from osgeo import ogr
p=sys.argv[1]
src=ogr.Open(p+'/fields.gpkg')
count=src.GetLayer().GetFeatureCount()
assert count==1122752, count
def index(folder,ext):
    return [os.path.relpath(f,p+'/'+folder).removesuffix(ext) for root,dirs,files in os.walk(p+'/'+folder) for name in files if name.endswith(ext) for f in [os.path.join(root,name)]]
data={'year':2025,'count':count,'source':'https://seu.dfz.bg/drupal/opendata','license':'CC BY 4.0','overview':index('overview','.png'),'vector':index('vector','.pbf'),'minVectorZoom':11,'maxVectorZoom':13}
assert len(data['overview'])>10 and len(data['vector'])>100
json.dump(data,open(p+'/manifest.json','w'),separators=(',',':'))
PY
rm "$out/fields.gpkg" "$out/mask.tif" "$out/rgba.tif" "$out/colors.txt"
