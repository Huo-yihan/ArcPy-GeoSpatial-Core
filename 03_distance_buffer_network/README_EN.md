# Module 03 · Spatial Distance, Causal Buffers & Networks (`03_distance_buffer_network`)

> 🌐 **Language**: [**简体中文 (`README.md`)**](./README.md) | **English**

7 spatial econometrics operators designed for **Spatial DID**, **Spatial RDD**, **facility proximity**, **inverse-distance spatial lag panels ($W X_{it}$)**, and **infrastructure network density**.

| Script | Core Problem Solved | Econometric Application | Output |
| :--- | :--- | :--- | :--- |
| `point_to_target_raster_tiered_distance.py` | 0km pre-check + tiered-radius hybrid raster/vector distance to target pixel classes | Annual distance from 100k firms/villages to nearest cropland, water, or forest pixel | `.csv` + `.dbf` |
| `point_to_polygon_border_geodesic_dist.py` | Polygon-to-outline conversion + ellipsoid geodesic distance to borders (prevents interior `0`s) | Spatial Regression Discontinuity (Spatial RDD) distance to provincial/policy borders | `.shp` |
| `kth_nearest_neighbor_dist_table.py` | Geodesic or Planar distances & IDs to 1st, 2nd, ..., $K$-th nearest benchmark features | Distance and ID mapping to closest and 2nd-closest HSR stations or industrial zones | `.shp` |
| `buffer_overlap_modes_generator.py` | Auto-UTM 3-mode buffer builder (`NoDissolve`, `StandaloneOnly`, `NoOverlap` net rings) | Isolating uncontaminated treatment spillover rings & pure controls in Spatial DID | `.shp` (3 sets) |
| `adjacent_units_and_buffer_points_lookup.py` | Standalone FileGDB geodesic neighbor matrix export & points-in-buffer aggregator | Building 50km/100km county adjacency matrices or counting facilities within buffers | `.xlsx` / `.csv` |
| `spatial_lag_idw_neighbor_panel.py` | Inverse-distance ($1/d^p$, self-loop excluded) multi-variable spatial lag panel calculator | Constructing spatial spillover regressors $W X_{it}$ and $W Y_{it}$ for SAR/SDM/SLX | `.csv` + `.dbf` |
| `county_road_network_length_density.py` | Dynamic dual-parallel Albers Equal-Area line splitting (`Identity`) & density aggregation | County-year highway, railway, power-grid, or river length ($\text{km}$) & density ($\text{km}/\text{km}^2$) | `.csv` + `.dbf` |

See the root [`README_EN.md`](../README_EN.md) for step-by-step setup and configuration instructions.
