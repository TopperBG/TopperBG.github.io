"""Lossless transport for protected areas. The canonical GeoJSON stays available."""
import gzip
import json
from pathlib import Path


def pack(data):
    payload = bytearray()

    def delta(value):
        n = 2 * value if value >= 0 else -2 * value - 1
        while n >= 128:
            payload.append((n & 127) | 128)
            n >>= 7
        payload.append(n)

    records = []
    for f in data['features']:
        geom = f['geometry']
        kind = geom['type']
        if kind not in ('Polygon', 'MultiPolygon'):
            raise ValueError(kind)
        parts = geom['coordinates'] if kind == 'MultiPolygon' else [geom['coordinates']]
        lengths = []
        for rings in parts:
            lengths.append([len(ring) for ring in rings])
            for ring in rings:
                x = y = 0
                for lon, lat in ring:
                    a, b = round(lon * 1000000), round(lat * 1000000)
                    if a / 1000000 != lon or b / 1000000 != lat:
                        raise ValueError('Refusing to round source coordinates')
                    delta(a - x)
                    delta(b - y)
                    x, y = a, b
        records.append([f['id'], f['properties'], kind, lengths])
    if len(records) != data['metadata']['featureCount']:
        raise ValueError('Incomplete protected areas snapshot')
    header = json.dumps([1, data['metadata'], records], ensure_ascii=False, separators=(',', ':')).encode()
    return gzip.compress(len(header).to_bytes(4, 'little') + header + payload, mtime=0)


if __name__ == '__main__':
    source = Path(__file__).resolve().parents[1] / 'map/data/protected-areas-bg-v1.geojson'
    source.with_suffix('.bin').write_bytes(pack(json.loads(source.read_text())))
