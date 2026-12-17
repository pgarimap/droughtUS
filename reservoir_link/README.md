# Reservoir_link

Large US reservoirs (ResOpsUS), the public water systems they supply, their storage history, and a
storage-percentile drought category for every month.

## Folder layout

```
Reservoir_link/
├── README.md
├── data/
│   ├── raw/          inputs, never edited
│   └── processed/    tables made by the scripts
├── map/
│   └── reservoir_map.html     interactive map (open in a browser, works offline)
└── scripts/
    ├── 01_build_reservoir_tables.py
    ├── 02_drought_percentiles.py
    ├── 03_build_map.py
    ├── map_template.html
    └── lib/deck.gl-8.9.35.min.js
```

## How to rebuild

From the `Reservoir_link` folder (Python 3 with pandas, numpy and pillow):

```
python scripts/01_build_reservoir_tables.py
python scripts/02_drought_percentiles.py
python scripts/03_build_map.py
```

## Inputs (`data/raw`)

> **Note:** `ResOpsUS.zip` (285 MB) is not in this repository because GitHub rejects files over 100 MB.
> Download it from Zenodo record 6612040 (https://zenodo.org/records/6612040) and put it in `data/raw/` before running script 01.

| File | What it is | Source |
|---|---|---|
| `ResOpsUS.zip` | daily storage, inflow, outflow and elevation for 678 reservoirs, 1900 to 2021 | ResOpsUS v2, Steyaert et al. 2022, *Scientific Data* 9:34; Zenodo record 6612040 |
| `GRanD_dams_v1_3.csv` | dam attributes: capacity, main use, reservoir name, year built | GRanD v1.3 (Lehner et al. 2011) |
| `reservoirs_linked.csv` | dams matched to drinking-water sources, with NID id, GRanD id and owner | `../data/processed/Reservoir_sources` (script 47) |
| `wsa_reservoir_links.csv` | water service area to dam links with confidence A, B or C | same |
| `wsa_source_summary.csv` | water service areas: location, population served, source type | same |
| `us_states.geojson` | state outlines | US Census cartographic boundaries |
| `viirs_noaa21_conus_sept2025.jpg` | satellite base map | NASA Worldview Snapshots, NOAA-21 VIIRS corrected reflectance (true colour), see below |

## Outputs (`data/processed`)

| File | One row per | Key columns |
|---|---|---|
| `reservoirs.csv` | ResOpsUS dam (678) | `DAM_ID` (= GRanD id), names, state, capacity `CAP_MCM`, `MAIN_USE`, storage record span, `n_systems_AB`, `pop_linked_AB`, `link_tier` |
| `links.csv` | dam and water service area pair (2,582) | `link_confidence`, `link_basis`, `supply_path` (own or purchased), `purchase_steps`, `sdwis_facility_name`, `origin_pws_name`, `dist_wsa_to_dam_km` |
| `monthly_storage_mcm.csv` | month, 1900-01 to 2021-03 | monthly mean storage in million m3, one column per dam (`dam_<DAM_ID>`) |
| `storage_percentile.csv` | month | storage percentile against the same calendar month in 1991 to 2020 |
| `drought_category.csv` | month | 0 not in drought, 1 below normal, 2 moderate, 3 severe, 4 extreme |
| `latest_drought_status.csv` | reservoir with a category (571) | last month with data, percentile, category, population of linked systems |

## How dams are linked to water systems

The IDs connect three datasets:

```
water system --(SDWIS intake name)--> NID dam id --(GRanD)--> GRanD id = ResOpsUS DAM_ID --> storage
```

Each water system's surface-water intakes are listed in SDWIS (EPA). Purchased water is traced to the
seller that owns the intake. The intake name is matched to dam and reservoir names in the National
Inventory of Dams. GRanD gives the NID id of each large dam, and ResOpsUS uses the GRanD id.

| Grade | Meaning |
|---|---|
| A | exact name match within 100 km, or name and dam owner both match |
| B | one weaker clue: exact name farther away, partial name, owner only, or a documented rule (e.g. Central Arizona Project canal to Lake Havasu) |
| C | intake on a river with the same name as the dam's river; upstream or downstream not checked |

## Drought category

Following Escriva-Bou et al. (2025), *Defining a Suite of User-Oriented Drought Indices for Heavily
Managed Water Systems: an Application to California*, ESS Open Archive, doi:10.22541/essoar.175069345.55198437/v1:

- percentile = rank of the month's storage among the same calendar month in 1991 to 2020, divided by
  the number of reference values, times 100
- not in drought above the 50th percentile; below normal 30th to 50th; moderate drought 20th to 30th;
  severe drought 10th to 20th; extreme drought 10th or below

Differences from the paper: each reservoir is ranked on its own (the paper sums reservoirs and snowpack
by hydrologic region), and a value exactly on a threshold goes to the drier class. A reservoir gets a
category only if every calendar month has at least 20 reference years (`MIN_YEARS` in script 02);
571 of 651 reservoirs qualify.

## Base map image

Eight daily NOAA-21 VIIRS true-colour snapshots of 22 to 52 N, 128 to 64 W (2 to 30 September 2025,
every four days) were combined by keeping, for each pixel, the second-darkest cloud-free value. This
removes most clouds and swath gaps. The copy here is 2,576 x 1,207 pixels (about 2.7 km per pixel).

## Limits

- Links come from intake names, not from water plans. Water delivered by river release, canal or contract
  (for example Central Valley Project contractors) is mostly missing; "not linked" means "not traced".
- Only water systems linked to a ResOpsUS reservoir are included (about 1,300 of 18,807 service areas).
- Storage ends in 2020 or early 2021 for most reservoirs, so the latest drought status is for that time.
- For 60 dams the observed record high exceeds GRanD capacity by more than 20%; capacities are not corrected.
