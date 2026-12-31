import runpy
import unittest
import json
from pathlib import Path
m=runpy.run_path(__file__.replace('test-bg-renewables.py','refresh-bg-renewables.py'))
class InventoryTests(unittest.TestCase):
 def test_embedded_inventory(self):
  rows,skipped=m['embedded']()
  self.assertGreater(len(rows),90)
  self.assertTrue(any(f['properties']['status']=='planned' for f in rows))
  self.assertTrue(all(f['properties']['mw']>1 for f in rows))
  self.assertTrue(any(f['geometry'] is None for f in rows))
  self.assertTrue(skipped)
 def test_december_permits_and_parcels(self):
  root=Path(__file__).resolve().parents[1]
  snapshot=json.loads((root/'map/data/agkk-renewable-parcels-v1.json').read_text())
  rows={f['id']:f for f in m['embedded']()[0]}
  for ident,site in snapshot['projects'].items():
   entry=rows[ident];p=entry['properties']
   self.assertIn(entry['geometry']['type'],('Polygon','MultiPolygon'))
   self.assertEqual(p['geometryRefs'],site['refs'])
   self.assertEqual(set(p['geometryRefs']+p.get('missingGeometryRefs',[])),set(p['parcels']))
   self.assertEqual(bool(p.get('geometryPartial')),bool(site['missing']))
   self.assertGreater(p['parcelAreaM2'],0)
  for old,new in [('RES-046','SOL-2026-LOZNITSA'),('RES-026','SOL-2026-DEBRENE-4')]:
   self.assertNotIn(old,rows)
   self.assertEqual(rows[new]['properties']['status'],'operating')
   self.assertEqual(rows[new]['properties']['formerProjectId'],old)
  for ident in ('RES-012','RES-041'):
   self.assertTrue(rows[ident]['properties']['commissioningPending'])
   self.assertNotEqual(rows[ident]['properties']['status'],'operating')
  self.assertEqual(rows['SOL-2023-KARNOBAT']['properties']['mw'],150)
  self.assertEqual(rows['SOL-2026-LOZNITSA']['properties']['mw'],99.99)
  self.assertEqual(rows['RES-001']['properties']['technology'],'wind')
  self.assertEqual(rows['RES-029']['properties']['mwMax'],48)
 def test_lozenets_official_parcels_survive_refresh(self):
  root=Path(__file__).resolve().parents[1]
  static=json.loads((root/'map/data/agkk-lozenets-parcels-v1.json').read_text())
  rows,_=m['embedded']()
  f=next(f for f in rows if f['id']=='RES-WIND-LOZENETS')
  p=f['properties']
  self.assertEqual((p['mw'],p['turbines'],p['status'],p['sourceStatus']),(640,80,'planned','approved'))
  self.assertEqual(len(f['geometry']['coordinates']),80)
  self.assertEqual(set(p['geometryRefs']),set(static['features']))
  self.assertEqual(len(set(p['parcels'])),80)
  self.assertEqual(p['areaDesignationM2'],116311)
  self.assertEqual(p['parcelAreaM2'],2253551)
  self.assertEqual(p['geometryQuality'],'cadastral-parcels')
 def test_biovet_operating_official_parcel_and_bess_survive_refresh(self):
  root=Path(__file__).resolve().parents[1]
  static=json.loads((root/'map/data/agkk-built-vei-cache.json').read_text())
  parcel=static['features']['61710.447.47']['feature']
  rows,_=m['embedded']()
  f=next(f for f in rows if f['id']=='SOL-2023-BIOVET-RAZGRAD')
  p=f['properties']
  self.assertEqual((p['status'],p['technology'],p['mw'],p['capacityBasis']),('operating','solar',49.19184,'DC'))
  self.assertEqual((p['npvuMw'],p['bessMw'],p['bessMwh']),(44.585,13.416,26.832))
  self.assertEqual(p['geometryRefs'],['61710.447.47'])
  self.assertEqual(p['parcelAreaM2'],403928)
  self.assertEqual(f['geometry'],parcel['geometry'])
  self.assertEqual(p['geometryQuality'],'cadastral-parcels')
  payload=json.loads((root/'map/data/bg-renewables-cache-v1.geojson').read_text())
  built=[x for x in payload['features'] if x['id']==f['id']]
  self.assertEqual(len(built),1)
  self.assertEqual(built[0]['geometry'],f['geometry'])
 def test_merge_first_record_and_null_geometry(self):
  a=m['feature']({'id':'A','source':'https://example.org/a','name':'A','mw':2})
  b=m['feature']({'id':'B','source':'https://example.org/a','name':'A','mw':2},{'type':'Point','coordinates':[25,42]})
  merged=m['merge']([a,b]);self.assertEqual(len(merged),1);self.assertIsNotNone(merged[0]['geometry'])
 def test_confirmed_hydro_identity(self):
  a=m['feature']({'id':'VEIREG-pavets-belmeken','source':'https://www.veiregistar.bg/object/pavets-belmeken','name':'ПАВЕЦ Белмекен','mw':375,'sourceMode':'veiregistar'})
  b=m['feature']({'id':'OSM-BG-W288644875','source':'https://www.openstreetmap.org/way/288644875','name':'ПАВЕЦ Белмекен','mw':375,'sourceMode':'osm','geometryQuality':'location-only'},{'type':'Point','coordinates':[23.8580822,42.199602]})
  merged=m['merge']([b,a]);self.assertEqual(len(merged),1);p=merged[0]['properties'];self.assertEqual(p['id'],'VEIREG-pavets-belmeken');self.assertEqual(len(p['sources']),2);self.assertEqual(p['sourceModes'],['osm','veiregistar']);self.assertIsNotNone(merged[0]['geometry']);self.assertNotIn('possibleDuplicateIds',p)
  again=m['merge'](merged+[b,a]);self.assertEqual(again,merged)
 def test_shared_document_is_not_shared_identity(self):
  a=m['feature']({'id':'one','name':'One','mw':2,'source':'https://example.org/register.pdf'})
  b=m['feature']({'id':'two','name':'Two','mw':2,'source':'https://example.org/register.pdf'})
  self.assertEqual(len(m['merge']([a,b])),2)
 def test_parcel_point_respects_holes(self):
  locator=runpy.run_path(__file__.replace('test-bg-renewables.py','enrich-bg-renewable-locations.py'))
  outer=[[0,0],[10,0],[10,10],[0,10],[0,0]];hole=[[4,4],[6,4],[6,6],[4,6],[4,4]]
  x,y=locator['interior_point']([outer,hole]);self.assertTrue(0<x<10 and 0<y<10);self.assertFalse(4<x<6 and 4<y<6)
 def test_degenerate_parcel_has_no_fabricated_point(self):
  locator=runpy.run_path(__file__.replace('test-bg-renewables.py','enrich-bg-renewable-locations.py'))
  with self.assertRaises(ValueError):locator['interior_point']([[[1,1],[2,1],[1,1]]])
 def test_registry_pagination_and_threshold(self):
  old=m['registry_category'].__globals__['get'];seen=[]
  def fake(url):
   seen.append(url)
   return '<a href="https://www.veiregistar.bg/objects&type=test&page=2">2</a><a href="https://www.veiregistar.bg/object/'+('a' if 'page=2' not in url else 'b')+'"><h3>Тест</h3>В експоатация от 2012 с мощност <strong>'+('1' if 'page=2' not in url else '2.5')+' МВт</strong></a>'
  m['registry_category'].__globals__['get']=fake
  try:
   rows=m['registry_category'](('test','hydro'));self.assertEqual(len(seen),2);self.assertEqual(len(rows),1);self.assertEqual(rows[0]['properties']['mw'],2.5);self.assertIsNone(rows[0]['geometry'])
  finally:m['registry_category'].__globals__['get']=old
 def test_kazanlak_official_parcels_survive_refresh(self):
  source=json.loads(m['KAZANLAK_PARCELS'].read_text())
  cache=json.loads((Path(__file__).resolve().parents[1]/'map/data/bg-renewables-cache-v1.geojson').read_text())
  feature=next(f for f in cache['features'] if f['id']=='OSM-BG-R16941504')
  self.assertEqual(feature['geometry']['type'],'MultiPolygon')
  self.assertEqual(len(feature['geometry']['coordinates']),15)
  self.assertEqual(feature['properties']['geometryQuality'],'cadastral-parcels')
  self.assertEqual(feature['properties']['geometryRefs'],sorted(f['properties']['nationalcadastralref'] for f in source['features']))
  point=dict(feature,geometry={'type':'Point','coordinates':[25.2350311,42.6759614]},properties=dict(feature['properties'],geometryQuality='location-only'))
  refreshed=m['apply_kazanlak_official_parcels']([point])[0]
  self.assertEqual(refreshed['geometry'],feature['geometry'])
if __name__=='__main__':unittest.main()
