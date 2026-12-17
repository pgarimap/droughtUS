"""Build reservoir, link and monthly storage tables from ResOpsUS.

Inputs (data/raw):
    ResOpsUS.zip                 ResOpsUS v2, daily reservoir operations (Zenodo record 6612040)
    GRanD_dams_v1_3.csv          GRanD dam attributes (capacity, main use, reservoir name)
    reservoirs_linked.csv        dams matched to water sources (NID id, GRanD id, owner)
    wsa_reservoir_links.csv      water service area to dam links (confidence A, B, C)
    wsa_source_summary.csv       water service areas (location, population served)

Outputs (data/processed):
    reservoirs.csv               one row per ResOpsUS dam
    links.csv                    one row per dam and water service area pair
    monthly_storage_mcm.csv      monthly mean storage, million m3, one column per dam

Run from the Reservoir_link folder:  python scripts/01_build_reservoir_tables.py
"""
import re
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
OUT = ROOT / "data" / "processed"
OUT.mkdir(parents=True, exist_ok=True)


def read_storage(zip_path):
    """Monthly mean storage for every dam in the ResOpsUS archive."""
    z = zipfile.ZipFile(zip_path)
    files = [n for n in z.namelist() if re.match(r"ResOpsUS/time_series_all/ResOpsUS_\d+\.csv$", n)]
    monthly, n_days = {}, {}
    for name in files:
        dam_id = int(re.search(r"_(\d+)\.csv$", name).group(1))
        d = pd.read_csv(z.open(name), usecols=["date", "storage"])
        d["date"] = pd.to_datetime(d["date"], errors="coerce")
        s = pd.to_numeric(d.dropna(subset=["date"]).set_index("date")["storage"], errors="coerce").dropna()
        n_days[dam_id] = len(s)
        if len(s):
            monthly[dam_id] = s.groupby(s.index.to_period("M")).mean()
    storage = pd.DataFrame(monthly).sort_index()
    attributes = pd.read_csv(z.open("ResOpsUS/attributes/reservoir_attributes.csv"), encoding="latin1")
    inventory = pd.read_csv(z.open("ResOpsUS/attributes/time_series_inventory.csv"), encoding="utf-8-sig")
    return storage[sorted(storage.columns)], pd.Series(n_days), attributes, inventory


def build_reservoirs(attributes, inventory, storage, n_days):
    grand = pd.read_csv(RAW / "GRanD_dams_v1_3.csv", low_memory=False)
    grand_cols = ["GRAND_ID", "RES_NAME", "DAM_NAME", "RIVER", "MAIN_BASIN", "NEAR_CITY", "YEAR", "CAP_MCM",
                  "AREA_SKM", "USE_IRRI", "USE_ELEC", "USE_SUPP", "USE_FCON", "USE_RECR", "USE_NAVI", "MAIN_USE"]
    grand = grand[grand_cols].drop_duplicates("GRAND_ID").rename(columns={"GRAND_ID": "DAM_ID", "DAM_NAME": "grand_dam_name"})

    nid = pd.read_csv(RAW / "reservoirs_linked.csv", low_memory=False)
    nid = nid[nid.grand_id.notna()].assign(DAM_ID=lambda x: x.grand_id.astype(int))
    nid = nid[["DAM_ID", "nidid", "owner_names", "owner_type", "purposes"]].drop_duplicates("DAM_ID")

    res = (attributes.rename(columns={"DAM_NAME": "resops_dam_name"})
           .merge(grand, on="DAM_ID", how="left")
           .merge(inventory[["DAM_ID", "DATA_SOURCE"]].rename(columns={"DATA_SOURCE": "storage_source"}), on="DAM_ID", how="left")
           .merge(nid, on="DAM_ID", how="left")
           .drop_duplicates("DAM_ID")
           .reset_index(drop=True))
    res["MAIN_USE"] = res.MAIN_USE.fillna("").str.strip().replace("", "unknown")
    res["RES_NAME"] = res.RES_NAME.fillna("").str.strip()

    first = storage.apply(lambda s: str(s.first_valid_index()))
    last = storage.apply(lambda s: str(s.last_valid_index()))
    res["has_storage"] = res.DAM_ID.isin(storage.columns)
    res["n_days_storage"] = res.DAM_ID.map(n_days).fillna(0).astype(int)
    res["n_months_storage"] = res.DAM_ID.map(storage.notna().sum()).fillna(0).astype(int)
    res["storage_first_month"] = res.DAM_ID.map(first).fillna("")
    res["storage_last_month"] = res.DAM_ID.map(last).fillna("")
    res["storage_max_mcm"] = res.DAM_ID.map(storage.max()).round(2)
    res["storage_median_mcm"] = res.DAM_ID.map(storage.median()).round(2)
    return res, nid


def build_links(res, nid):
    links = pd.read_csv(RAW / "wsa_reservoir_links.csv", dtype={"wsa_id": str})
    areas = pd.read_csv(RAW / "wsa_source_summary.csv", dtype={"wsa_id": str}, low_memory=False)
    areas = areas[["wsa_id", "state", "lon", "lat", "pop_served_usgs", "source_dependence"]].rename(
        columns={"state": "wsa_state", "lon": "wsa_lon", "lat": "wsa_lat"})
    dams = res[["DAM_ID", "resops_dam_name", "RES_NAME", "STATE", "LONG", "LAT"]].rename(
        columns={"STATE": "res_state", "LONG": "res_lon", "LAT": "res_lat"})

    out = (links.merge(nid[["nidid", "DAM_ID"]], on="nidid")
           .merge(dams, on="DAM_ID")
           .merge(areas, on="wsa_id", how="left"))
    out["link_basis"] = out.link_basis.str.split(" ").str[0]
    out["purchase_steps"] = out.supply_path.str.extract(r"depth (\d+)", expand=False).fillna(0).astype(int)
    out["supply_path"] = out.supply_path.str.split(" ").str[0]
    cols = ["DAM_ID", "resops_dam_name", "RES_NAME", "res_state", "res_lon", "res_lat", "nidid",
            "wsa_id", "wsa_name", "wsa_state", "wsa_lon", "wsa_lat", "pop_served_usgs", "source_dependence",
            "link_confidence", "link_basis", "supply_path", "purchase_steps", "origin_pws_name",
            "sdwis_facility_name", "emergency_or_interim", "dist_wsa_to_dam_km"]
    return (out[cols].sort_values(["DAM_ID", "link_confidence", "pop_served_usgs"], ascending=[True, True, False])
            .drop_duplicates(["DAM_ID", "wsa_id"]).reset_index(drop=True))


def add_link_counts(res, links):
    ab = links[links.link_confidence.isin(["A", "B"])]
    c = links[links.link_confidence == "C"]
    res["n_systems_AB"] = res.DAM_ID.map(ab.groupby("DAM_ID").wsa_id.nunique()).fillna(0).astype(int)
    res["n_systems_C"] = res.DAM_ID.map(c.groupby("DAM_ID").wsa_id.nunique()).fillna(0).astype(int)
    res["pop_linked_AB"] = res.DAM_ID.map(ab.groupby("DAM_ID").pop_served_usgs.sum()).fillna(0).round(0)
    res["link_tier"] = np.select([res.n_systems_AB > 0, res.n_systems_C > 0],
                                 ["linked (A/B)", "candidate only (C)"], "not linked")
    return res


def main():
    storage, n_days, attributes, inventory = read_storage(RAW / "ResOpsUS.zip")
    res, nid = build_reservoirs(attributes, inventory, storage, n_days)
    links = build_links(res, nid)
    res = add_link_counts(res, links)

    res.to_csv(OUT / "reservoirs.csv", index=False)
    links.to_csv(OUT / "links.csv", index=False)
    table = storage.round(3)
    table.index = table.index.astype(str)
    table.index.name = "month"
    table.columns = [f"dam_{c}" for c in table.columns]
    table.to_csv(OUT / "monthly_storage_mcm.csv")

    print(f"dams: {len(res)}, with storage: {int(res.has_storage.sum())}")
    print(res.link_tier.value_counts().to_string())
    print(f"links: {len(links)} ({links.link_confidence.value_counts().to_dict()})")


if __name__ == "__main__":
    main()
