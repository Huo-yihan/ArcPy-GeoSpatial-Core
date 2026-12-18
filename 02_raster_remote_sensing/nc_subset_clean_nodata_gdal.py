#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
================================================================================
Script Name   : nc_subset_clean_nodata_gdal.py
Category      : 02_raster_remote_sensing (栅格与气象遥感预处理)
Universality  : ★★★ 100% 通用级 (已完成年份区间 START_YEAR / END_YEAR 与缩放参数上提)
Summary       : 长时序气象/地表温度多维 NetCDF（如 CMFD / ERA5-Land 单文件数十年序列）按指定
                起止年份切片、自动识别并屏蔽 `_FillValue` / `missing_value` 为 NaN、按月聚合
                并通过 GDAL 直接写出带标准空间参考的逐月 GeoTIFF 序列（无需 ArcPy 许可）。
Dependencies  : Python 3.x (netCDF4, osgeo.gdal, numpy)
Input         : 长时序多维单文件 NetCDF (.nc)
Output        : 屏蔽无效值后的逐月单波段 GeoTIFF 序列 (<VAR>_YYYYMM.tif)
================================================================================
"""

import os
import numpy as np
from netCDF4 import Dataset as ncDataset, num2date
from osgeo import gdal, osr

# ==================== 【用户参数配置区】（修改此处即可直接复用） ====================
NC_FILE       = r"./data/input/CMFD_monthly_195101_202412.nc"  # 输入长时序单文件 .nc 路径
OUT_DIR       = r"./data/output/monthly_clean_tifs"            # 逐月 GeoTIFF 输出文件夹

VAR_NAME      = "bcpr"                                         # 目标读取的 NC 变量名
TIME_VAR_NAME = "time"                                         # 时间变量名
LON_VAR_NAME  = "lon"                                          # 经度变量名
LAT_VAR_NAME  = "lat"                                          # 纬度变量名

START_YEAR    = 2014                                           # 切片起始年份 (含)；设为 None 则不限制起始年
END_YEAR      = 2022                                           # 切片结束年份 (含)；设为 None 则不限制结束年
SCALE_FACTOR  = 1.0                                            # 可选乘法缩放系数 (注: netCDF4 默认已自动应用自带 scale_factor)
ADD_OFFSET    = 0.0                                            # 可选加法偏移量 (如 K 转 °C 可设 -273.15)
OUT_NODATA    = -9999.0                                        # 输出 TIF 的统一 NoData 值
EPSG_CODE     = 4326                                           # 输出坐标系 EPSG 代码 (默认 WGS84 = 4326)
# ====================================================================================


def main():
    os.makedirs(OUT_DIR, exist_ok=True)

    with ncDataset(NC_FILE, "r") as ds:
        # netCDF4 默认启用 auto mask & scale，读取出的无效值会自动转为 MaskedArray
        ds.set_auto_maskandscale(True)

        lon = np.asarray(ds.variables[LON_VAR_NAME][:], dtype=np.float64)
        lat = np.asarray(ds.variables[LAT_VAR_NAME][:], dtype=np.float64)
        time_var = ds.variables[TIME_VAR_NAME]
        calendar = getattr(time_var, "calendar", "standard")
        dt_list = num2date(time_var[:], time_var.units, calendar=calendar)

        # 1. 按顶部配置的起止年份区间筛选时间索引
        idx = [
            i for i, d in enumerate(dt_list)
            if (START_YEAR is None or d.year >= START_YEAR)
            and (END_YEAR is None or d.year <= END_YEAR)
        ]
        if not idx:
            print(f"在年份区间 [{START_YEAR}, {END_YEAR}] 内未找到任何时间切片！")
            return

        print(f"共匹配到 {len(idx)} 个时间切片 ({dt_list[idx[0]].strftime('%Y-%m')} 至 {dt_list[idx[-1]].strftime('%Y-%m')})")

        # 2. 读取切片并将 Masked / _FillValue 统一屏蔽为 NaN
        var_obj = ds.variables[VAR_NAME]
        fv = getattr(var_obj, "_FillValue", getattr(var_obj, "missing_value", None))
        raw_slice = var_obj[idx, :, :]
        if np.ma.isMaskedArray(raw_slice):
            data = np.ma.filled(raw_slice.astype(np.float64), np.nan)
        else:
            data = np.asarray(raw_slice, dtype=np.float64)
        if fv is not None:
            data = np.where(data == float(fv), np.nan, data)

        data = data * float(SCALE_FACTOR) + float(ADD_OFFSET)
        dt_sub = [dt_list[i] for i in idx]

        # 3. 计算地理仿射变换参数并校验南北向顺序
        lat_ascending = (lat[0] < lat[-1])
        lon_min, lon_max = float(lon.min()), float(lon.max())
        lat_min, lat_max = float(lat.min()), float(lat.max())
        lon_res = (lon_max - lon_min) / max(lon.size - 1, 1)
        lat_res = (lat_max - lat_min) / max(lat.size - 1, 1)
        transform = [
            lon_min - lon_res / 2.0, lon_res, 0.0,
            lat_max + lat_res / 2.0, 0.0, -lat_res,
        ]

        srs = osr.SpatialReference()
        srs.ImportFromEPSG(int(EPSG_CODE))
        wkt_proj = srs.ExportToWkt()
        driver = gdal.GetDriverByName("GTiff")

        # 4. 按年月分组求均值并逐月写出标准 GeoTIFF
        ym_list = [f"{d.year:04d}{d.month:02d}" for d in dt_sub]
        for ym in sorted(set(ym_list)):
            mask = [i for i, x in enumerate(ym_list) if x == ym]
            with np.errstate(invalid="ignore"):
                month_mean = np.nanmean(data[mask], axis=0)

            if lat_ascending:
                month_mean = np.flipud(month_mean)

            out_arr = np.where(np.isnan(month_mean), OUT_NODATA, month_mean).astype(np.float32)
            out_tif = os.path.join(OUT_DIR, f"{VAR_NAME}_{ym}.tif")

            dst = driver.Create(out_tif, int(lon.size), int(lat.size), 1, gdal.GDT_Float32, options=["COMPRESS=LZW"])
            dst.SetGeoTransform(transform)
            dst.SetProjection(wkt_proj)
            band = dst.GetRasterBand(1)
            band.SetNoDataValue(float(OUT_NODATA))
            band.WriteArray(out_arr)
            dst.FlushCache()
            dst = None
            print(f"  [已导出] {os.path.basename(out_tif)}")


if __name__ == "__main__":
    main()
