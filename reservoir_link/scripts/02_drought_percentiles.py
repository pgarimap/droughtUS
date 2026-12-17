"""Storage percentiles and drought categories for each reservoir.

Method (after Escriva-Bou et al., 2025, "Defining a Suite of User-Oriented Drought Indices for
Heavily Managed Water Systems: an Application to California", ESS Open Archive,
doi:10.22541/essoar.175069345.55198437/v1):

    percentile = rank of the month's storage among the same calendar month in 1991-2020
                 / number of reference values * 100
    category   = not in drought (> 50), below normal (30-50], moderate drought (20-30],
                 severe drought (10-20], extreme drought (<= 10)

Differences from the paper: each reservoir is ranked on its own (the paper sums reservoirs and
snowpack by hydrologic region); a value exactly on a threshold goes to the drier class.
A reservoir is categorised only if every calendar month has at least MIN_YEARS reference years.

Inputs : data/processed/monthly_storage_mcm.csv, data/processed/reservoirs.csv
Outputs: data/processed/storage_percentile.csv, drought_category.csv, latest_drought_status.csv

Run from the Reservoir_link folder:  python scripts/02_drought_percentiles.py
"""
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "processed"

REF_START, REF_END = 1991, 2020
MIN_YEARS = 20
CATEGORIES = ["Not in drought", "Below normal", "Moderate drought", "Severe drought", "Extreme drought"]


def percentiles(storage):
    ref = storage[(storage.index.year >= REF_START) & (storage.index.year <= REF_END)]
    out = pd.DataFrame(np.nan, index=storage.index, columns=storage.columns)
    keep = []
    for dam in storage.columns:
        complete = True
        for month in range(1, 13):
            ref_values = np.sort(ref.loc[ref.index.month == month, dam].dropna().values)
            if len(ref_values) < MIN_YEARS:
                complete = False
                break
            x = storage.loc[storage.index.month == month, dam].dropna()
            out.loc[x.index, dam] = np.searchsorted(ref_values, x.values, side="right") / len(ref_values) * 100
        if complete:
            keep.append(dam)
    return out[keep]


def category(p):
    """0 not in drought ... 4 extreme drought; NaN where no percentile."""
    return pd.DataFrame(np.select([p > 50, p > 30, p > 20, p > 10, p.notna()], [0, 1, 2, 3, 4], np.nan),
                        index=p.index, columns=p.columns)


def latest_status(p, cat, reservoirs):
    last = cat.apply(lambda s: s.last_valid_index())
    rows = [{"DAM_ID": int(dam[4:]), "last_month": str(month), "percentile": round(p.at[month, dam], 1),
             "category": CATEGORIES[int(cat.at[month, dam])]} for dam, month in last.items()]
    cols = ["DAM_ID", "resops_dam_name", "RES_NAME", "STATE", "CAP_MCM", "n_systems_AB", "pop_linked_AB"]
    return pd.DataFrame(rows).merge(reservoirs[cols], on="DAM_ID")


def save(df, name):
    df = df.copy()
    df.index = df.index.astype(str)
    df.index.name = "month"
    df.to_csv(DATA / name)


def main():
    storage = pd.read_csv(DATA / "monthly_storage_mcm.csv", index_col="month")
    storage.index = pd.PeriodIndex(storage.index, freq="M")
    reservoirs = pd.read_csv(DATA / "reservoirs.csv")

    p = percentiles(storage)
    cat = category(p)
    save(p.round(1), "storage_percentile.csv")
    save(cat, "drought_category.csv")
    status = latest_status(p, cat, reservoirs)
    status.to_csv(DATA / "latest_drought_status.csv", index=False)

    print(f"reservoirs categorised: {p.shape[1]} of {storage.shape[1]} (>= {MIN_YEARS} reference years every month)")
    print(status.category.value_counts().reindex(CATEGORIES).to_string())


if __name__ == "__main__":
    main()
