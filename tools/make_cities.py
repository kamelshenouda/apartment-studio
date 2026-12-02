"""The studio's list of places (tools/studio/cities.json), so a homeowner picks their city instead of typing a latitude,
a longitude and two clock offsets. Made once from GeoNames (CC BY 4.0, https://www.geonames.org), as packaged by
geonamescache; the clock offsets come from the IANA time zone of each place, for winter and summer.

  python3 -m pip download --no-deps geonamescache        (any version with data/cities15000.json)
  python3 tools/make_cities.py geonamescache-*.whl

Kept: every place of 40,000 people or more, and every capital. Each row: name, the country (an index into the list of countries), latitude,
longitude, winter and summer UTC offset in hours, and the population (for the order of the suggestions).
"""
import datetime, json, os, sys, zipfile, zoneinfo

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, 'studio', 'cities.json')


def offsets(tz):
    z = zoneinfo.ZoneInfo(tz)
    a, b = (datetime.datetime(2026, m, 15, 12, tzinfo=z).utcoffset().total_seconds() / 3600 for m in (1, 7))
    return min(a, b), max(a, b)          # winter (standard) and summer, wherever the summer falls


def main(whl):
    z = zipfile.ZipFile(whl)
    def load(n):
        return json.loads(z.read('geonamescache/data/' + n))
    cities, countries = load('cities15000.json'), load('countries.json')
    caps = {c['capital'] for c in countries.values() if c.get('capital')}
    rows, seen, clist, cix = [], set(), [], {}
    for c in sorted(cities.values(), key=lambda c: -c['population']):
        cc = countries.get(c['countrycode'], {})
        if c['population'] < 40000 and c['name'] not in caps:
            continue
        key = (c['name'], c['countrycode'], round(c['latitude'], 1), round(c['longitude'], 1))
        if key in seen:
            continue
        seen.add(key)
        try:
            w, s = offsets(c['timezone'])
        except Exception:
            continue
        cn = cc.get('name', c['countrycode'])
        if cn not in cix:
            cix[cn] = len(clist); clist.append(cn)
        rows.append([c['name'], cix[cn], round(c['latitude'], 3), round(c['longitude'], 3), w, s, int(c['population'])])
    json.dump({'source': 'GeoNames (CC BY 4.0), via geonamescache', 'cols': ['name', 'country (index into countries)', 'lat', 'lon', 'tz', 'tz_summer', 'pop'],
               'countries': clist, 'rows': rows}, open(OUT, 'w'), separators=(',', ':'), ensure_ascii=False)
    print(f'wrote {os.path.relpath(OUT, HERE)}: {len(rows)} places, {os.path.getsize(OUT) // 1024} KB')


if __name__ == '__main__':
    main(sys.argv[1])
