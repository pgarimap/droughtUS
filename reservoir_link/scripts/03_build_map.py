"""Interactive map of reservoirs, the water systems they supply, and storage drought through time.

Inputs : data/processed/{reservoirs,links,monthly_storage_mcm,storage_percentile}.csv
         data/raw/us_states.geojson, data/raw/viirs_noaa21_conus_sept2025.jpg
         scripts/map_template.html, scripts/lib/deck.gl-8.9.35.min.js
Output : map/reservoir_map.html  (one file; open it in a web browser, no internet needed)

Run from the Reservoir_link folder:  python scripts/03_build_map.py
"""
import base64
import io
import json
from pathlib import Path

import numpy as np
import pandas as pd
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
DATA = ROOT / "data" / "processed"
OUT = ROOT / "map"

MONTHS = pd.period_range("1900-01", "2021-03", freq="M")
START = MONTHS.get_loc(pd.Period("1930-01"))
# Extent of the satellite image (lon/lat, plate carree) as downloaded from NASA Worldview Snapshots
IMG_WEST, IMG_EAST, IMG_SOUTH, IMG_NORTH = -128.0, -64.0, 22.0, 52.0


def read_monthly(name):
    df = pd.read_csv(DATA / name, index_col="month")
    df.index = pd.PeriodIndex(df.index, freq="M")
    df.columns = [int(c[4:]) for c in df.columns]
    return df.reindex(MONTHS)


def number(v, digits=1):
    if pd.isna(v):
        return None
    v = round(float(v), digits)
    return int(v) if v.is_integer() else v


def basemap_data_uri():
    """Reproject the lon/lat satellite image to Web Mercator rows and return it as a JPEG data URI."""
    img = np.asarray(Image.open(RAW / "viirs_noaa21_conus_sept2025.jpg").convert("RGB"))
    h, w, _ = img.shape
    merc = lambda lat: np.log(np.tan(np.pi / 4 + np.radians(lat) / 2))
    y_north, y_south = merc(IMG_NORTH), merc(IMG_SOUTH)
    out_h = int(round(w * (y_north - y_south) / np.radians(IMG_EAST - IMG_WEST)))
    lat = np.degrees(2 * np.arctan(np.exp(np.linspace(y_north, y_south, out_h))) - np.pi / 2)
    rows = np.clip(((IMG_NORTH - lat) / (IMG_NORTH - IMG_SOUTH) * h).astype(int), 0, h - 1)
    buf = io.BytesIO()
    Image.fromarray(img[rows]).save(buf, "JPEG", quality=90)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


def reservoir_records(res, storage, pct):
    tier = {"linked (A/B)": 1, "candidate only (C)": 2, "not linked": 3}
    records = []
    for r in res.itertuples():
        start, values, pcts, peak = 0, [], [], 0.0
        if r.DAM_ID in storage.columns:
            s = storage[r.DAM_ID]
            a, b = s.first_valid_index(), s.last_valid_index()
            start = int(MONTHS.get_loc(a))
            values = [number(v, 0 if v >= 1000 else 1) for v in s.loc[a:b]]
            peak = float(s.max())
            if r.DAM_ID in pct.columns:
                pcts = [number(v) for v in pct[r.DAM_ID].loc[a:b]]
        records.append([int(r.DAM_ID), r.resops_dam_name, r.STATE, round(r.LONG, 4), round(r.LAT, 4),
                        number(r.CAP_MCM), r.MAIN_USE, tier[r.link_tier], start, round(peak, 1),
                        str(r.storage_source), None if pd.isna(r.YEAR) else int(r.YEAR), values,
                        r.RES_NAME if isinstance(r.RES_NAME, str) else "", pcts])
    return records


def link_records(links, res_index):
    links = links[links.wsa_lon.notna()]
    systems = links.drop_duplicates("wsa_id").reset_index(drop=True)
    sys_index = {w: i for i, w in enumerate(systems.wsa_id)}
    sys_records = [[round(s.wsa_lon, 4), round(s.wsa_lat, 4), str(s.wsa_name)[:60], str(s.wsa_state),
                    None if pd.isna(s.pop_served_usgs) else int(s.pop_served_usgs)] for s in systems.itertuples()]
    link_recs = [[res_index[l.DAM_ID], sys_index[l.wsa_id], "ABC".index(l.link_confidence), l.supply_path,
                  l.link_basis, "" if pd.isna(l.sdwis_facility_name) else l.sdwis_facility_name,
                  "" if pd.isna(l.origin_pws_name) else l.origin_pws_name, int(l.purchase_steps),
                  number(l.dist_wsa_to_dam_km), bool(l.emergency_or_interim)] for l in links.itertuples()]
    return sys_records, link_recs


def states_outline():
    gj = json.loads((RAW / "us_states.geojson").read_text())

    def rnd(c):
        return [rnd(x) for x in c] if isinstance(c[0], list) else [round(c[0], 3), round(c[1], 3)]

    for f in gj["features"]:
        f["geometry"]["coordinates"] = rnd(f["geometry"]["coordinates"])
        f["properties"] = {"name": f["properties"]["name"]}
    return gj


def main():
    res = pd.read_csv(DATA / "reservoirs.csv")
    links = pd.read_csv(DATA / "links.csv", dtype={"wsa_id": str})
    storage = read_monthly("monthly_storage_mcm.csv")
    pct = read_monthly("storage_percentile.csv")

    reservoirs = reservoir_records(res, storage, pct)
    res_index = {r[0]: i for i, r in enumerate(reservoirs)}
    systems, link_recs = link_records(links, res_index)
    data = {"res": reservoirs, "sys": systems, "lk": link_recs,
            "cnt": [int(v) for v in storage.notna().sum(axis=1)], "i0": int(START), "n": len(MONTHS),
            "bounds": [IMG_WEST, IMG_SOUTH, IMG_EAST, IMG_NORTH], "states": states_outline()}

    html = (ROOT / "scripts" / "map_template.html").read_text(encoding="utf-8")
    deck = (ROOT / "scripts" / "lib" / "deck.gl-8.9.35.min.js").read_text(encoding="utf-8")
    html = (html.replace("/*DECK*/", deck.replace("</script", "<\\/script"))
                .replace("/*DATA*/", json.dumps(data, separators=(",", ":")).replace("</", "<\\/"))
                .replace("/*BASEMAP*/", basemap_data_uri()))
    OUT.mkdir(exist_ok=True)
    (OUT / "reservoir_map.html").write_text(html, encoding="utf-8")
    print(f"map/reservoir_map.html: {len(reservoirs)} reservoirs, {len(systems)} water systems, {len(link_recs)} links")


if __name__ == "__main__":
    main()
