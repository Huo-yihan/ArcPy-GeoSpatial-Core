<div align="center">

# 🌍 ArcPy-GeoSpatial-Core

** 🌐 Language / 语言切换**: [**简体中文 (`README.md`)**](./README.md) | **English**

**Turn complex GIS spatial workflows into "edit 3 config lines & hit Enter" econometric and environmental panel pipelines.**

[![Python](https://img.shields.io/badge/Python-3.9%2B-1e3a5f?logo=python&logoColor=white)](https://www.python.org/)
[![ArcGIS Pro](https://img.shields.io/badge/ArcGIS_Pro-2.8%20%7C%203.x-0f766e?logo=arcgis&logoColor=white)](https://pro.arcgis.com/)
[![Open Source Engines](https://img.shields.io/badge/Pure_Python_Fallback-xarray_%7C_rasterio_%7C_GDAL-0284c7)]()
[![Stata & R Ready](https://img.shields.io/badge/Output-CSV_%7C_Stata_.dta_%7C_DBF_%7C_GeoTIFF-d97706)]()
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](./LICENSE)

[Why This Toolkit?](#-why-this-toolkit) •
[5-Minute Quick Start (Zero GIS UI Needed)](#-5-minute-quick-start-no-arcgis-gui-needed) •
[Task-to-Script Finder](#-task-to-script-finder) •
[26 Operators Guide (Examples & Usage)](#-all-26-operators-real-world-examples--usage) •
[Beginner FAQ](#-beginner-faq--troubleshooting)

</div>

---

## 💡 Why This Toolkit?

In empirical spatial econometrics, environmental economics, regional science, and ecological remote sensing, raw data almost always arrives as:
- **Rasters** (`.tif` / `.nc` / `.hdf`): annual precipitation, daily temperature, nighttime lights, NDVI vegetation indices, 30m land cover, or gridded population/GDP;
- **Vectors** (`.shp`): national/county administrative boundaries, firm or village coordinates, highway/river networks, or policy pilot polygons.

Yet your statistical software (**Stata / R / Python**) needs **one clean panel table** (`unit_id + year + variable`). Clicking manually through desktop GIS toolboxes is slow, unrepeatable across hundreds of layers, and prone to severe empirical errors—such as computing polygon areas directly in degrees (inflating high-latitude areas), measuring point-to-polygon distance without converting polygons to border lines (producing `0` for every interior point), or crashing your `C:` drive with tens of gigabytes of hidden scratch rasters.

**`ArcPy-GeoSpatial-Core` packages 26 battle-tested spatial operators into zero-friction templates**:
- **Friendly to Zero-ArcGIS Beginners**: You never need to open the ArcGIS map interface. Just edit 3–5 paths in the top configuration block of a script and run one terminal command.
- **Econometrics-Ready Outputs**: Directly exports UTF-8 BOM `.csv` tables, `.dbf` tables, and native **Stata 14+ `.dta`** long/wide panel files.
- **Built-in Open-Source Fallbacks**: Key NetCDF climate converters and global raster-to-fishnet extractors include pure-Python engines (`xarray`, `rasterio`, `geopandas`, `GDAL`)—**running even on machines or Linux servers without ArcGIS installed**.
- **Spherical Accuracy & C-Drive Protection**: Automatically switches to Equal-Area projections (Albers / local UTM) or WGS84 ellipsoid `GEODESIC` math, while redirecting heavy intermediate files to your designated scratch disk.

---

## 🚀 5-Minute Quick Start (No ArcGIS GUI Needed)

Even if you have never opened ArcGIS or written Python before, you can run any script in **3 simple steps**:

### Step 1: Open Your Python Terminal (Pick Option A or B)

- **Option A — ArcGIS Pro Installed (Recommended; runs all 26 scripts)**:
  ArcGIS Pro already ships with a pre-configured Python environment. **Do NOT reinstall Python.** Press the Windows key, open the **ArcGIS** start-menu folder, and click **`Python Command Prompt`** *(or point VS Code / PyCharm to `C:\Program Files\ArcGIS\Pro\bin\Python\envs\arcgispro-py3\python.exe`)*.
- **Option B — No ArcGIS Installed (Pure Open-Source Mode)**:
  For NetCDF climate conversion (`02-1`, `02-3`) or large-scale raster-to-fishnet Stata extraction (`01-5`), create a lightweight Conda environment:
  ```bash
  conda create -n geo_core python=3.10 xarray rasterio geopandas netcdf4 gdal pandas numpy pyproj -c conda-forge -y
  conda activate geo_core
  ```

### Step 2: Drop Your Data into `data/input/`

Unzip this repository and create a `data/input` folder inside it (our `.gitignore` automatically blocks `data/`, so you will never accidentally push gigabytes of `.tif` or `.shp` files to GitHub):

```text
ArcPy-GeoSpatial-Core/
├── data/
│   ├── input/               👈 Put your raw rasters (.tif / .nc) and vectors (.shp) here
│   ├── output/              👈 Automatically created; your clean .csv / .dta / .tif results appear here
│   └── scratch/             👈 Temporary workspace (point to D:/ or E:/ for huge jobs; auto-cleaned!)
├── 01_general_spatial_stats/
├── 02_raster_remote_sensing/
└── 03_distance_buffer_network/
```

> ⚠️ **Crucial Shapefile Tip for Beginners**: A `.shp` file is never a single file! It relies on companion files with the same name (at minimum `.shp`, `.shx`, `.dbf`, and `.prj`). Always copy all companion files together into the same folder.

### Step 3: Edit Only the Top Configuration Block & Run!

Open your chosen `.py` script in any text editor (VS Code, Notepad++, or Notepad). **Only edit the top configuration block**—leave everything below untouched:

```python
# ==================== [USER CONFIGURATION BLOCK] ====================
IN_TIF_FOLDER    = r"./data/input/annual_rain"              # 1. Folder containing your .tif rasters
OUT_DBF_FOLDER   = r"./data/output/county_rain_panel"       # 2. Where to save output panel tables

ZONE_TASKS = [
    # (Path to boundary/point .shp, unique ID field name, output filename)
    (r"./data/input/county_2022.shp", "PAC", "county_rain_2000_2023.dbf"),
]
STATS_TYPE       = "MEAN"   # Use "MEAN" for temperature/NDVI/rain; "SUM" for population/nightlights
# ====================================================================
```

Run it in your terminal:
```bash
cd D:\path\to\ArcPy-GeoSpatial-Core
python 01_general_spatial_stats/zonal_stats_batch_long_panel.py
```

---

## 🧭 Task-to-Script Finder

| What Data Do I Have & What Do I Need? | Script to Run | Module |
| :--- | :--- | :---: |
| Annual/monthly `.tif` rasters + county/grid/point `.shp` &rarr; **Long panel table of means or sums** | `zonal_stats_batch_long_panel.py` | `01` |
| Decades of bands packed inside **one single multiband `.tif`** &rarr; **Long panel table without splitting** | `multiband_zonal_stats_long_panel.py` | `01` |
| Coarse climate grid (e.g., 25km) + tiny polygons/5km fishnet &rarr; **Dynamic bilinear resampling + zonal stats** | `zonal_stats_with_resampling.py` | `01` |
| Categorical land-cover `.tif` (cropland=1, forest=2...) &rarr; **Exact $\text{km}^2$ area per class per unit-year** | `tabulate_class_area_long_panel.py` | `01` |
| Global population / GDP / nightlight `.tif`s &rarr; **Dual-engine fast extraction directly to Stata `.dta`** | `landscan_fishnet_panel_extractor.py` | `01` |
| Study boundary `.shp` &rarr; **Standard $5\text{km} \times 5\text{km}$ (auto-UTM) or $0.1^\circ$ (WGS84) fishnet grid** | `auto_create_fishnet_utm_wgs84.py` | `01` |
| Fishnet grid + province/basin polygons &rarr; **`0/1` dummy matrix & equal-area intersection $\text{km}^2$ matrix** | `grid_polygon_dummy_and_area_matrix.py` | `01` |
| Continuous `.tif` series &rarr; **Annual area ($\text{km}^2$) & share (%) exceeding/below a threshold (e.g., $\ge 400\text{mm}$)** | `raster_threshold_area_ratio_stats.py` | `01` |
| Monthly meteorological `.nc` files &rarr; **Pure-Python (no ArcGIS) annual sum/mean + unit scaling to `.tif`** | `nc_monthly_to_annual_xarray.py` | `02` |
| Multi-decade single `.nc` file (e.g., 1951–2024) &rarr; **Pure-Python year slicing & `_FillValue` cleaning to monthly `.tif`** | `nc_subset_clean_nodata_gdal.py` | `02` |
| Thousands of NASA MODIS `.hdf` files &rarr; **Space-safe subdataset extraction to `.tif` with resume support** | `hdf_subdataset_to_tif_batch.py` | `02` |
| GEE large-region exports split into multiple multiband tiles &rarr; **Seamless band-matched merging** | `multiband_tiles_merge_by_bandname.py` | `02` |
| Subfolders of regional `.tif` tiles &rarr; **Dynamic bit-depth auto-detecting batch mosaic** | `batch_mosaic_rasters_hierarchy.py` | `02` |
| Sub-monthly or monthly NDVI/climate `.tif`s &rarr; **Monthly MVC + Annual Mean / Max / Growing-Season / CV** | `ndvi_gimms_clean_and_composite.py` | `02` |
| Daily temperature `.nc` files &rarr; **5-day rolling Active Accumulated Temp ($\text{GDD} \ge 10^\circ\text{C}$) & onset/end DOY** | `gdd_active_accumulated_temp_calculator.py` | `02` |
| Weather/air-quality station `.shp` with many value columns &rarr; **Batch IDW interpolation (auto-skips ID/Lon/Lat)** | `point_fields_batch_idw_interpolation.py` | `02` |
| 100k sample points + annual land-cover `.tif`s &rarr; **0km pre-check + tiered-radius fast distance to target land class** | `point_to_target_raster_tiered_distance.py` | `03` |
| Sample points + province/policy polygon &rarr; **Geodesic distance to border lines (Spatial RDD; avoids interior 0s)** | `point_to_polygon_border_geodesic_dist.py` | `03` |
| Grids/firms + benchmark facilities &rarr; **Distances & IDs to 1st, 2nd, ..., $K$-th nearest neighbor** | `kth_nearest_neighbor_dist_table.py` | `03` |
| Treatment polygons/points &rarr; **Spatial DID 3-mode buffers (`NoDissolve`, `StandaloneOnly`, `NoOverlap` net rings)** | `buffer_overlap_modes_generator.py` | `03` |
| County centroids/polygons &rarr; **50km/100km geodesic neighbor matrix Excel or points-in-buffer lookup CSV** | `adjacent_units_and_buffer_points_lookup.py` | `03` |
| Neighbor table + annual/monthly point `.shp`s &rarr; **Inverse-distance ($1/d^p$) spatial lag panel $W X_{it}$ ($w_{ii}=0$)** | `spatial_lag_idw_neighbor_panel.py` | `03` |
| Multi-year road/rail/river line `.shp`s + county polygons &rarr; **Custom Albers total length ($\text{km}$) & density ($\text{km}/\text{km}^2$)** | `county_road_network_length_density.py` | `03` |

---

## 📖 All 26 Operators: Real-World Examples & Usage

### 📦 Module 01: General Spatial Stats & Panel Extraction (`01_general_spatial_stats/`)

1. **`zonal_stats_batch_long_panel.py`** — *Master Single-Band Batch Zonal Stats & Point Extraction*
   - **Scenario**: Extract 2000–2023 annual precipitation `.tif`s across 2,800 counties (`county.shp`) and 800 weather stations (`stations.shp`) in one run.
   - **How to Use**: Set `IN_TIF_FOLDER`, add polygon/point tuples in `ZONE_TASKS`, choose `STATS_TYPE = "MEAN"` (or `"SUM"`), and keep `OVERSAMPLE_RATIO = 10.0` to prevent missing values in tiny polygons. Outputs `.dbf` and UTF-8 `.csv` (`FILE_ID, ZoneID, MEAN`).

2. **`multiband_zonal_stats_long_panel.py`** — *In-Memory Multiband Stack Zonal Panel Extractor*
   - **Scenario**: Extract a 43-band ERA5 extreme heat GeoTIFF (`1980–2022`) across provinces without splitting it into 43 files.
   - **How to Use**: Set `IN_MULTIBAND_TIF`, `VARIABLE_NAME`, `START_YEAR = 1980`, `YEAR_STEP = 1` (or `USE_REAL_BAND_NAME = True`). Outputs `.dbf` + `.csv`.

3. **`zonal_stats_with_resampling.py`** — *Dynamic Fine-Grid Resampling Before Zonal Statistics*
   - **Scenario**: Match $0.25^\circ$ (~25km) reanalysis wind/radiation grids to $5\text{km}$ cells or townships without missing small zones.
   - **How to Use**: Set `TARGET_CELL_SIZE = 0.01` and `RESAMPLE_METHOD = "BILINEAR"` (`"NEAREST"` for categorical rasters). Temporary resampled rasters are deleted immediately after each step.

4. **`tabulate_class_area_long_panel.py`** — *Equal-Area Auto-Projection & Categorical Land-Cover Area Panel*
   - **Scenario**: Compute exact $\text{km}^2$ of cropland, forest, and impervious surface per county from 1990–2022 30m CLCD rasters (auto-projects geographic coordinates to Albers Equal-Area `WKID:102025`).
   - **How to Use**: Set `IN_TIF_FOLDER`, polygon `IN_ZONE_DATA`, and `ZONE_FIELD`. Outputs non-zero long panel `.dbf` + `.csv` (`FILE_ID, ZoneID, CLASS_VAL, AREA_M2, AREA_KM2`).

5. **`landscan_fishnet_panel_extractor.py`** — *Dual-Engine (ArcPy / Rasterio) Global Raster-to-Stata `.dta` Extractor*
   - **Scenario**: Extract 25 years of global 1km LandScan population, gridded GDP, or VIIRS nighttime lights to a $0.1^\circ$ fishnet with WGS84 geodesic density ($\text{per km}^2$), directly producing a labeled Stata `.dta` panel.
   - **How to Use**: Set `FILE_GLOB_PATTERN` (e.g., `"landscan-global-*.tif"` or `"GDP_*.tif"`) and `VAR_SHORT_PREFIX` (`"pop"`, `"gdp"`, `"ntl"`). Runs automatically via ArcPy (10x pre-rasterized speedup) or `geopandas + rasterio` if ArcGIS is absent.

6. **`grid_polygon_dummy_and_area_matrix.py`** — *Grid-Polygon `0/1` Dummy & Equal-Area Intersection Matrix*
   - **Scenario**: Create province fixed-effect dummies (`0/1`) or exact watershed intersection area weights ($\text{km}^2$) for every cell in a fishnet grid (unmatched boundary cells are padded with `0`).
   - **How to Use**: Set `GRID_SHP`, `POLYGON_SHP`, and `RUN_MODE` (`"DUMMY"`, `"AREA"`, or `"BOTH"`).

7. **`auto_create_fishnet_utm_wgs84.py`** — *Auto-UTM / WGS84 Standard Fishnet Generator*
   - **Scenario**: Generate an exact $5\text{km} \times 5\text{km}$ metric grid (auto-detects the optimal local UTM zone from study-area centroid) or a $0.1^\circ$ geographic grid.
   - **How to Use**: Set `TEMPLATE_SHP`, `GRID_SIZE = 5000`, `GRID_UNIT = "m"` (or `"degree"`), and `CLIP_TO_BOUNDARY = True/False`.

8. **`raster_threshold_area_ratio_stats.py`** — *Spherical-Corrected Threshold Area & Share Calculator*
   - **Scenario**: Track the annual area ($\text{km}^2$) and percentage of an arid basin receiving $\ge 400\text{mm}$ rainfall or experiencing $> 35^\circ\text{C}$ heatwaves.
   - **How to Use**: Set `TIF_FOLDER`, optional `MASK_SHP_PATH`, `THRESHOLD`, and `COMPARE_OP` (`">="`, `">"`, `"<="`, `"<"`). Auto-applies planar metric area or latitude-cosine spherical area correction.

---

### 🛰️ Module 02: Raster & Meteorological Remote Sensing (`02_raster_remote_sensing/`)

9. **`nc_monthly_to_annual_xarray.py`** — *Pure-Python (`xarray + rasterio`) NetCDF Temporal Aggregator to GeoTIFF*
   - **Scenario**: Aggregate 12-month precipitation `.nc` files (stored in `0.1 mm`) into annual `mm` GeoTIFFs without ArcGIS, or average monthly Kelvin temperature `.nc`s into Celsius (`ADD_OFFSET = -273.15`).
   - **How to Use**: Set `VAR_NAME`, `AGG_METHOD` (`"sum"`, `"mean"`, `"max"`, `"min"`, `"std"`), `SCALE_FACTOR`, and `ADD_OFFSET`. Auto-flips south-to-north latitude arrays.

10. **`nc_monthly_to_annual_arcpy.py`** — *ArcPy Multidimensional NetCDF Aggregator with QA Logging*
    - **Scenario**: Aggregate `.nc` time slices inside ArcGIS Pro using `MakeNetCDFRasterLayer` and `CellStatistics`, printing min/max/mean QA diagnostics for every exported `.tif`.
    - **How to Use**: Set `NC_VARIABLE`, `AGG_METHOD`, `SCALE_FACTOR`, and `ADD_OFFSET`.

11. **`nc_subset_clean_nodata_gdal.py`** — *Pure-Python (`netCDF4 + GDAL`) Multi-Decade Single-NC Year Slicer*
    - **Scenario**: Slice only `2014–2022` out of a 20GB `1951–2024` CMFD/ERA5 `.nc` file, mask `_FillValue` to `NoData`, and export clean monthly `YYYYMM.tif` rasters.
    - **How to Use**: Set `NC_FILE`, `VAR_NAME`, `START_YEAR`, and `END_YEAR`.

12. **`hdf_subdataset_to_tif_batch.py`** — *Space-Safe MODIS/VIIRS `.hdf` Subdataset Batch Extractor*
    - **Scenario**: Extract NDVI/EVI bands from 10,000+ MODIS `.hdf` archives without crashing on subdataset names containing spaces (`250m 16 days EVI`), with checkpoint resume (`SKIP_EXISTING = True`).
    - **How to Use**: Set `INPUT_FOLDER`, `OUTPUT_FOLDER`, and `SUBDATASET_INDEX = 0` (or `SUBDATASET_KEYWORD = "EVI"`).

13. **`multiband_split_by_name_or_year.py`** — *Multiband GeoTIFF Splitter (By Year Step or Internal Band Name)*
    - **Scenario**: Unpack a 23-band land-cover stack into `LUCC_2000.tif` ... `LUCC_2022.tif` (`SPLIT_MODE = "BY_YEAR"`), or recursively split multi-crop stacks into subfolders named after internal band names (`"BY_BANDNAME"`).
    - **How to Use**: Toggle `SPLIT_MODE` and set `START_YEAR` / `YEAR_STEP`.

14. **`multiband_tiles_merge_by_bandname.py`** — *GEE Tiled Multiband Stack Seamless Band Merger*
    - **Scenario**: When Google Earth Engine splits a large national export into `Tile_1.tif`, `Tile_2.tif`, etc., automatically pair identical band names across all tiles and merge them ignoring `NaN` borders.
    - **How to Use**: Place GEE multiband tiles in `INPUT_TILES_DIR` and run.

15. **`batch_mosaic_rasters_hierarchy.py`** — *Dynamic Bit-Depth Single/Two-Level Directory Tile Mosaicker*
    - **Scenario**: Mosaic regional Landsat/Sentinel tiles organized in `Year/` subfolders (`SINGLE_LEVEL`) or `Year/Indicator/` subfolders (`TWO_LEVEL`), dynamically preserving `32_BIT_FLOAT` or integer bit depths without truncation.
    - **How to Use**: Set `DIRECTORY_MODE`, `MOSAIC_METHOD`, and optional `SET_NODATA_VALUE`.

16. **`ndvi_gimms_clean_and_composite.py`** — *Sub-Monthly MVC Cleaner & Universal Monthly-to-Annual/GS/CV Compositor*
    - **Scenario**: Clean bi-monthly GIMMS `.nc4`/`.tif` files via Maximum Value Compositing (`STAGE_1A_NC` / `STAGE_1B_MVC`), or feed **any monthly `.tif` series** into `STAGE_2_COMPOSITE` to generate Annual Mean, Annual Max, Growing-Season Mean (e.g., Apr–Oct), Std, and Coefficient of Variation (`CV`).
    - **How to Use**: Select `RUN_STAGE` and configure `GROWING_SEASON_MONTHS = [4, 5, 6, 7, 8, 9, 10]`.

17. **`gdd_active_accumulated_temp_calculator.py`** — *Daily NetCDF Active Accumulated Temperature (GDD) & Phenology Engine*
    - **Scenario**: Stream daily temperature `.nc` files through a 5-day ring buffer (single disk pass, C-drive safe) to output 6 annual agro-climatic GeoTIFFs: `gdd_sum` ($\ge 10^\circ\text{C}$), `first_doy`, `last_doy`, `span_days`, `max_consec`, and `start_max`.
    - **How to Use**: Point `SCRATCH_FOLDER` to a spacious non-C drive, set `THRESH_TEMP = 10.0`, `SMOOTH_WINDOW = 5`, and `START_YEAR`/`END_YEAR`.

18. **`raster_nodata_conditional_mask_clean.py`** — *3-in-1 Raster Cleaner (Trim & Scale / Binary Reclass / Pixel-Exact Alignment)*
    - **Scenario**: (A) Remove `-32768` background, divide by scale factor, and trim empty NoData margins; (B) Binarize rasters (`> 0` &rarr; `1`); (C) Force multi-source rasters to match a reference mask's exact projection, snap grid, cell size, and extent.
    - **How to Use**: Set `CLEAN_MODE` to `"A_TRIM_AND_SCALE"`, `"B_BINARY_RECLASS"`, or `"C_STRICT_ALIGN"`.

19. **`point_fields_batch_idw_interpolation.py`** — *Protected Multi-Column Station Batch IDW Interpolator*
    - **Scenario**: Interpolate 15 annual pollution or sunshine columns from a station `.shp` into masked continuous rasters while automatically blocking `Lon`, `Lat`, `X`, `Y`, `Year`, and `PAC` ID columns from accidental interpolation.
    - **How to Use**: Set `POINT_SHP`, `BOUNDARY_SHP`, `CELL_SIZE`, and optional `TARGET_FIELDS`.

---

### 📏 Module 03: Spatial Distance, Causal Buffers & Networks (`03_distance_buffer_network/`)

20. **`point_to_target_raster_tiered_distance.py`** — *0km Pre-Check & Tiered-Radius Hybrid Distance to Target Land Class*
    - **Scenario**: Measure annual shortest distance ($\text{km}$) from 100,000 firm/village points to the nearest cropland (`[1]`), water (`[5]`), or forest/shrub (`[2, 3]`) pixel in 30m projected land-cover rasters—dozens of times faster than full-extent Euclidean distance.
    - **How to Use**: Set `RASTER_NAME_TEMPLATE = "CLCD_v01_{year}_albert.tif"`, `TARGET_PIXEL_VALUES = [1]`, and `SEARCH_RADII_M`.

21. **`point_to_polygon_border_geodesic_dist.py`** — *Spatial RDD Geodesic Distance to Administrative/Policy Borders*
    - **Scenario**: Compute exact ellipsoid geodesic distance ($\text{km}$) from sample points to provincial or policy boundary lines (converts polygons to outline polylines in memory first so interior points never evaluate to `0`).
    - **How to Use**: Set `POINT_SHP`, `POLYGON_SHP`, `OUTPUT_POINT_SHP`, and `DIST_FIELD_NAME`.

22. **`kth_nearest_neighbor_dist_table.py`** — *1st, 2nd, ..., $K$-th Nearest Facility Distance & ID Mapper*
    - **Scenario**: Find distances ($\text{km}$) and facility IDs to the closest, 2nd-closest (up to $K$-th closest) high-speed rail station, industrial park, or power plant using `GEODESIC` or `PLANAR` mode.
    - **How to Use**: Set `TARGET_IN_SHP`, `BASE_IN_SHP`, `BASE_ID_FIELD`, and `K_NEIGHBORS = 2`.

23. **`buffer_overlap_modes_generator.py`** — *Spatial DID 3-Mode Spillover Buffer Generator*
    - **Scenario**: Construct 10km/30km spillover rings around treatment sites in three clean econometric topologies: `NoDissolve` (all rings), `StandaloneOnly` (**pure isolated units with zero buffer overlap**), and `NoOverlap` (pairwise overlap intersections erased).
    - **How to Use**: Set `IN_CORE_SHP`, `BUFFER_DISTANCES_M = [10000, 30000]`, and `ERASE_CORE_FEATURES = True/False`.

24. **`adjacent_units_and_buffer_points_lookup.py`** — *Standalone Geodesic Neighbor Matrix & Buffer Point Lookup*
    - **Scenario**: Export a 50km/100km county-to-neighbor-county pairing Excel matrix (`A_NEIGHBOR_MATRIX`) without opening any ArcGIS project, or list all target points falling inside each unit's buffer (`B_SPLIT_BUFFERS` + `C_POINTS_IN_BUFFER`).
    - **How to Use**: Toggle `LOOKUP_MODE` and set `BUFFER_RADIUS_STR = "50 Kilometers"`.

25. **`spatial_lag_idw_neighbor_panel.py`** — *Inverse-Distance Weighted Spatial Lag ($W X_{it}$) Panel Builder*
    - **Scenario**: Combine a neighbor pairing table with annual (`YYYY`) or monthly (`YYYYMM`) point shapefiles to calculate $1/d^p$ weighted neighbor averages across multiple variables, strictly excluding self-loops ($w_{ii} = 0$).
    - **How to Use**: Set `NEAR_TABLE_PATH`, `POINTS_FOLDER`, `TARGET_COLUMNS` (`[]` = auto-detect all numeric columns), and `DISTANCE_POWER = 1.0`.

26. **`county_road_network_length_density.py`** — *Dynamic Dual-Parallel Albers Line Network Length & Density Panel*
    - **Scenario**: Intersect multi-year highway, railway, power-grid, or river shapefiles against county boundaries under a custom Equal-Area Albers projection to output annual total length (`LengthKm`) and density (`DensKm2`, $\text{km}/\text{km}^2$).
    - **How to Use**: Set `LINE_FOLDER`, `ZONE_POLYGON_FC`, and `ZONE_ID_FIELD`. Filenames only need to contain a 4-digit year.

---

## ❓ Beginner FAQ & Troubleshooting

- **How do I load the output tables into Stata?**
  Every panel script exports a UTF-8 BOM `.csv` alongside `.dbf`. In Stata, run:
  `import delimited "data/output/your_table.csv", clear encoding("utf-8")`
  Script `01-5` directly outputs a native Stata `.dta` file ready for `merge 1:1`.
- **What if ArcPy raises `Spatial Analyst license not available`?**
  Open ArcGIS Pro once &rarr; **Project** &rarr; **Licensing** &rarr; check **Spatial Analyst**, then close the GUI.
- **Where is the refactoring & version history?**
  See [`CHANGELOG.md`](./CHANGELOG.md) for all parameter generalizations and release notes.

---

## 📄 License

Released under the [MIT License](./LICENSE). Free for academic research, replication packages, and teaching. If this toolkit saves you days of GIS data wrangling, please consider giving it a **⭐ Star**!
