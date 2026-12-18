# Module 01 · General Spatial Statistics & Panel Extraction (`01_general_spatial_stats`)

> 🌐 **Language**: [**简体中文 (`README.md`)**](./README.md) | **English**

This module converts time-series rasters (`.tif`) and administrative/grid polygons (`.shp`) directly into regression-ready panel datasets (`.csv`, `.dbf`, `.dta`) for Stata, R, and Python.

| Script | Core Problem Solved | Example Use Case | Output |
| :--- | :--- | :--- | :--- |
| `zonal_stats_batch_long_panel.py` | Batch zonal statistics (polygons) or multi-value extraction (points) across single-band `.tif` series | 2000–2023 county-level mean PM2.5 or annual rainfall long panel | `.csv` + `.dbf` |
| `multiband_zonal_stats_long_panel.py` | Direct in-memory zonal stats across all bands of a single multiband `.tif` without splitting | 43-band (1980–2022) ERA5 extreme temperature index stack | `.csv` + `.dbf` |
| `zonal_stats_with_resampling.py` | Dynamic fine-resolution resampling inside the loop before zonal extraction | Matching $0.25^\circ$ climate reanalysis grids to $5\text{km}$ cells or townships | `.csv` + `.dbf` |
| `tabulate_class_area_long_panel.py` | Auto equal-area projection + categorical land-cover area long panel | Annual $\text{km}^2$ of cropland, forest, and urban land per county from 30m CLCD | `.csv` + `.dbf` |
| `landscan_fishnet_panel_extractor.py` | Dual-engine (ArcPy / Rasterio) fast extraction of continuous rasters to Stata `.dta` | Global 1km LandScan population, GDP, or nightlights to $0.1^\circ$ fishnet | `.dta` + `.csv` + `.shp` |
| `grid_polygon_dummy_and_area_matrix.py` | Grid-polygon `0/1` dummy matrix & equal-area intersection $\text{km}^2$ matrix | Province fixed-effect dummies or watershed area weights for grid panels | `.csv` |
| `auto_create_fishnet_utm_wgs84.py` | Auto-UTM (meters) or WGS84 (degrees) standard polygon fishnet generator | Generating an exact $5\text{km} \times 5\text{km}$ metric fishnet over any study region | `.shp` |
| `raster_threshold_area_ratio_stats.py` | Spherical/metric area and share (%) of pixels meeting a threshold condition | Annual area & share of a basin with rainfall $\ge 400\text{mm}$ or NDVI $\ge 0.3$ | `.csv` |

See the root [`README_EN.md`](../README_EN.md) for step-by-step setup and configuration instructions.
