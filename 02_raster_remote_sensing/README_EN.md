# Module 02 · Raster & Meteorological Remote Sensing (`02_raster_remote_sensing`)

> 🌐 **Language**: [**简体中文 (`README.md`)**](./README.md) | **English**

11 automated preprocessing pipelines that transform raw `.nc` (NetCDF), `.hdf`, GEE split stacks, and multi-folder remote sensing tiles into clean, pixel-aligned `.tif` series.

| Script | Core Problem Solved | Example Use Case | Needs ArcGIS? |
| :--- | :--- | :--- | :---: |
| `nc_monthly_to_annual_xarray.py` | Pure-Python (`xarray + rasterio`) temporal aggregation & linear scaling of `.nc` to `.tif` | Summing 12 monthly rainfall `.nc` bands (`* 0.1`) or averaging Kelvin temps (`- 273.15`) | **No** |
| `nc_monthly_to_annual_arcpy.py` | ArcPy multidimensional NetCDF temporal aggregator with min/max/mean QA logging | Aggregating complex meteorological `.nc` files inside ArcGIS Pro | Yes |
| `nc_subset_clean_nodata_gdal.py` | Pure-Python (`netCDF4 + GDAL`) year-range slicer & `_FillValue` cleaner for huge single `.nc`s | Extracting `2014–2022` monthly `.tif`s from a 1951–2024 CMFD single file | **No** |
| `hdf_subdataset_to_tif_batch.py` | Space-safe MODIS/VIIRS `.hdf` subdataset batch converter with resume support | Extracting EVI/NDVI band 0 from 10,000+ MODIS `.hdf` granules | Yes |
| `multiband_split_by_name_or_year.py` | Split multiband `.tif` stacks by `start_year + step` or internal band names | Unpacking a 23-band stack into `LUCC_2000.tif` ... `LUCC_2022.tif` | Yes |
| `multiband_tiles_merge_by_bandname.py` | Seamless band-matched merging of GEE tiled multiband exports ignoring `NaN` | Merging `TerraClimate_tile1.tif` and `tile2.tif` band-by-band | Yes |
| `batch_mosaic_rasters_hierarchy.py` | Dynamic bit-depth auto-detecting batch mosaic for 1-level or 2-level tile directories | Mosaicking provincial float32 Landsat tiles into annual national rasters | Yes |
| `ndvi_gimms_clean_and_composite.py` | Sub-monthly MVC cleaning + universal monthly-to-annual/growing-season/CV compositor | Computing Apr–Oct growing-season mean and inter-month CV from monthly NDVI | Yes |
| `gdd_active_accumulated_temp_calculator.py` | C-drive-safe 5-day rolling Active Accumulated Temp (GDD) & onset/end DOY calculator | Computing $\ge 10^\circ\text{C}$ GDD sum and growing span from daily `.nc` temperature | Yes |
| `raster_nodata_conditional_mask_clean.py` | 3-in-1 cleaner: NoData trim & scale, conditional `0/1` binarization, and strict pixel alignment | Aligning multi-source rasters to exact reference mask cell size, snap, and CRS | Yes |
| `point_fields_batch_idw_interpolation.py` | Multi-column station IDW interpolator with coordinate/ID column blacklist protection | Batch interpolating 15 annual weather station attributes across a study boundary | Yes |

See the root [`README_EN.md`](../README_EN.md) for step-by-step setup and configuration instructions.
