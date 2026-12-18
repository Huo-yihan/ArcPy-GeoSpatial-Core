# Module 02 · 栅格与气象遥感预处理 (`02_raster_remote_sensing`)

> 🌐 **Language**: **简体中文** | [**English (`README_EN.md`)**](./README_EN.md)

刚从气象局、NASA、GEE 或课题组网盘下载下来的原始数据往往是 `.nc`（NetCDF）、`.hdf`、多波段大包、或者几百张零散的分幅瓦片，且常带有 `-32768` / `65535` 等无效背景值。本模块提供 **11 个自动化清洗与转换工具**，把原始数据整理成干净、对齐的逐年/逐月标准 `.tif` 图像。

## 脚本速查与典型场景

| 脚本文件 | 一句话解决的问题 | 典型科研案例 | 是否需要 ArcGIS |
| :--- | :--- | :--- | :---: |
| `nc_monthly_to_annual_xarray.py` | 纯开源 Python 将逐月 `.nc` 气象数据按年求和/求均值、换算单位并导出 `.tif` | 将 12 个月的降水 `.nc`（单位 0.1mm）累加并乘以 `0.1` 转为年度毫米降水量 `.tif` | **否**（纯开源） |
| `nc_monthly_to_annual_arcpy.py` | 使用 ArcGIS 原生多维引擎将 `.nc` 聚合缩放为年度 `.tif` 并打印极值核验日志 | 在 ArcGIS Pro 环境下批量转换含非标准坐标元数据的辐射或气温 `.nc` 文件 | 是 |
| `nc_subset_clean_nodata_gdal.py` | 从几十 GB 的超长时序单文件 `.nc` 中截取需要的年份区间，清掉无效值导出逐月 `.tif` | 从 CMFD 1951–2024 单文件中仅截取 2014–2022 年数据并导出 108 张逐月 `.tif` | **否**（纯开源） |
| `hdf_subdataset_to_tif_batch.py` | 批量将 MODIS `.hdf` 卫星数据提取为 `.tif`（解决内部波段名带空格报错，支持断点续传） | 将 10,000+ 景 MODIS `MOD13Q1.hdf` 批量提取出第 0 层 NDVI/EVI 波段 | 是 |
| `multiband_split_by_name_or_year.py` | 把一个装有几十年数据的多波段 `.tif` 拆成每年一张独立的单波段 `.tif` | 将 1 张 23 波段土地利用堆栈图拆分为 `LandCover_2000.tif` ~ `LandCover_2022.tif` | 是 |
| `multiband_tiles_merge_by_bandname.py` | GEE 导出大区域时自动切成了多块（Tile 1, Tile 2...），按同名波段自动配对无缝拼合 | 将 GEE 分两块导出的 `TerraClimate_1.tif` 与 `TerraClimate_2.tif` 逐月拼成完整全国图 | 是 |
| `batch_mosaic_rasters_hierarchy.py` | 把按文件夹存放的几十张分幅遥感瓦片批量无缝拼接成一张大图（自动保持浮点精度） | 将按年份文件夹存放的全国各省分幅 Landsat NDWI 影像一键拼接为逐年全国一张图 | 是 |
| `ndvi_gimms_clean_and_composite.py` | 半月/旬植被指数去噪转月度最大值（MVC），以及**任意月度栅格合成年均/生长季均值/变异系数 CV** | 将逐月 NDVI 批量合成为每年 4–10 月生长季均值（`GS_Mean`）与年内波动变异系数（`CV`） | 是 |
| `gdd_active_accumulated_temp_calculator.py` | 从逐日气温 `.nc` 流式计算 $\ge 10^\circ\text{C}$ 活动积温（GDD）、初日、终日与持续天数（防爆 C 盘） | 农业经济学研究气候变暖对作物生长期（DOY 初终日）及有效积温热量的影响 | 是 |
| `raster_nodata_conditional_mask_clean.py` | 栅格清洗三件套：剔除异常值裁黑边、按阈值二值化（`0/1`）、按基准底图像素级严格对齐 | 将多源遥感栅格统一按研究区基准掩膜对齐到完全一致的分辨率、坐标系与行列号 | 是 |
| `point_fields_batch_idw_interpolation.py` | 把全国气象站/监测站表格点上的多个年份/指标列，批量插值成连续覆盖全国的栅格图 | 将 800 个气象站 2010–2022 各年日照时数字段一键执行反距离权重（IDW）插值成图 | 是 |

> 完整的零基础运行步骤、目录摆法与参数修改示例请参见仓库根目录 [`README.md`](../README.md)。
