# Changelog (版本演进记录)

All notable changes to **ArcPy-GeoSpatial-Core** are documented in this file.

## [v1.0.0] - 2026-12-18 — Initial Universal Open-Source Release

### Highlights
- **26 Production-Ready Spatial Operators**: Released Modules `01` (Spatial Stats & Panel Extraction, 8 scripts), `02` (Raster & Meteorological Remote Sensing Preprocessing, 11 scripts), and `03` (Spatial Distance, Causal Buffers & Network Spillovers, 7 scripts).
- **100% Parameterized Configuration**: Decoupled all dataset-specific filenames, variable names, classification codes, and coordinate systems into standardized `【用户参数配置区】` blocks at the top of every script.
- **Dual-Engine & Pure-Python Fallbacks**: Added pure open-source execution paths (`xarray`, `rasterio`, `geopandas`, `netCDF4`, `gdal`) for core NetCDF processing and global raster-to-fishnet extraction when ArcGIS Pro is unavailable.

### Parameter Generalization & Robustness Fixes (v0.9 Legacy -> v1.0.0)
- **`01/landscan_fishnet_panel_extractor.py`**: Generalized `FILE_GLOB_PATTERN`, `VAR_SHORT_PREFIX`, `MIN_VALID_VALUE`, and `SUM_ROUND_DIGITS` so the dual-engine extractor works seamlessly across population (LandScan/WorldPop), gridded GDP, nighttime lights (VIIRS/DMSP), and carbon emission rasters.
- **`01/raster_threshold_area_ratio_stats.py`**: Added configurable `COMPARE_OP` (`>=`, `>`, `<=`, `<`), `THRESHOLD`, and `FILE_PREFIX`, with automatic coordinate detection (planar metric cell area vs. latitude-cosine spherical area correction).
- **`01/zonal_stats_with_resampling.py`**: Replaced fixed character index slicing with regex date/year extraction (`TIME_REGEX`) plus optional `TIME_SLICE` override.
- **`01/grid_polygon_dummy_and_area_matrix.py`**: Encapsulated Dummy (`0/1`) and Equal-Area Intersection (`km²`) workflows behind a single `RUN_MODE` switch (`"DUMMY"` / `"AREA"` / `"BOTH"`).
- **`02/nc_monthly_to_annual_xarray.py` & `nc_monthly_to_annual_arcpy.py`**: Parameterized `VAR_NAME`, `AGG_METHOD` (`sum`, `mean`, `max`, `min`, `std`), `SCALE_FACTOR`, and `ADD_OFFSET` (supporting Kelvin-to-Celsius conversion) with automatic North-South latitude orientation correction.
- **`02/nc_subset_clean_nodata_gdal.py`**: Promoted `START_YEAR` and `END_YEAR` time-slicing bounds to top-level constants and unified `_FillValue` / `MaskedArray` handling.
- **`02/batch_mosaic_rasters_hierarchy.py`**: Upgraded single-level and two-level directory mosaicking to dynamically detect `pixelType`, `bandCount`, `cellsize`, and `spatialReference` from reference tiles, preventing floating-point truncation.
- **`02/ndvi_gimms_clean_and_composite.py`**: Modularized into three independent stages (`RUN_STAGE`) and generalized Stage 2 into an arbitrary monthly-to-annual/growing-season/CV composite engine.
- **`02/raster_nodata_conditional_mask_clean.py`**: Fixed `SCALE_DIVISOR` scaling and unified trim-and-scale, conditional binarization, and pixel-aligned reference masking under `CLEAN_MODE`.
- **`02/point_fields_batch_idw_interpolation.py`**: Added `TARGET_FIELDS` whitelist and `EXCLUDE_FIELDS` protection set to prevent accidental interpolation of coordinate (`X`/`Y`/`Lon`/`Lat`) or ID/year columns.
- **`03/point_to_target_raster_tiered_distance.py`**: Parameterized `RASTER_NAME_TEMPLATE` and multi-class `TARGET_PIXEL_VALUES` (e.g., `[1]` for cropland, `[2, 3]` for forest/shrub, `[5]` for water).
- **`03/adjacent_units_and_buffer_points_lookup.py`**: Removed dependency on an active ArcGIS Pro GUI project (`ArcGISProject("CURRENT")`), enabling standalone command-line execution via temporary FileGDB management.
- **`03/spatial_lag_idw_neighbor_panel.py`**: Generalized `FILE_PREFIX`, `PERIOD_REGEX` (supporting both annual `YYYY` and monthly `YYYYMM` panels), `TARGET_COLUMNS` auto-discovery, `DISTANCE_POWER`, and strict self-loop exclusion ($w_{ii} = 0$).
- **`03/county_road_network_length_density.py`**: Upgraded year parsing to `YEAR_REGEX`, parameterized `ZONE_ID_FIELD`, and added simultaneous computation of zone area (`AreaKm2`) and network density (`DensKm2`, $\text{km}/\text{km}^2$).
