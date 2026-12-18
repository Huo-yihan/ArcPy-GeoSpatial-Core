#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
================================================================================
Script Name   : nc_monthly_to_annual_xarray.py
Category      : 02_raster_remote_sensing (栅格与气象遥感预处理)
Universality  : ★★★ 100% 通用级 (已完成变量名、聚合方式与缩放偏移参数化泛化)
Summary       : 纯开源 Python (xarray + rasterio，无需 ArcGIS 许可) 将逐月/逐日 NetCDF (.nc)
                按时间维度聚合（累加 SUM / 平均 MEAN / 最大 MAX / 最小 MIN）并执行线性量纲换算
                （result * SCALE_FACTOR + ADD_OFFSET），自动矫正南北纬排列方向后批量导出标准 GeoTIFF。
                【泛化改进】已抽离 VAR_NAME、AGG_METHOD 与 SCALE_FACTOR，通用于降水、气温、辐射、蒸散发等任意 NC 数据。
Dependencies  : Python 3.x (xarray, rasterio, numpy, netCDF4)
Input         : 包含多时间步长的 NetCDF (.nc / .nc4) 文件夹
Output        : 年度/周期聚合单波段 GeoTIFF (.tif)
================================================================================
"""

import os
import numpy as np
import xarray as xr
import rasterio
from rasterio.transform import from_origin

# ==================== 【用户参数配置区】（修改此处即可适配任意气象 NC） ====================
INPUT_FOLDER  = r"./data/input/nc_monthly"          # 输入 .nc/.nc4 文件夹路径
OUTPUT_FOLDER = r"./data/output/annual_tif"         # 输出年度 .tif 文件夹路径

VAR_NAME      = "pre"                               # NC 内部目标变量名 (如 "pre", "tmp", "t2m", "ssrd"；设为 None 则自动取首个三维变量)
TIME_DIM      = "time"                              # 时间维度名称
LON_DIM       = "lon"                               # 经度维度名称 (脚本亦自动兼容 "longitude" / "x")
LAT_DIM       = "lat"                               # 纬度维度名称 (脚本亦自动兼容 "latitude" / "y")

AGG_METHOD    = "sum"                               # 时间聚合方式: "sum" (降水/辐射累加), "mean" (气温均值), "max", "min", "std"
SCALE_FACTOR  = 0.1                                 # 乘法缩放系数 (如原数据单位 0.1mm 需除以10则填 0.1；无需缩放填 1.0)
ADD_OFFSET    = 0.0                                 # 加法偏移量 (如开尔文转摄氏度填 -273.15；无需偏移填 0.0)
OUTPUT_CRS    = "EPSG:4326"                         # 输出坐标系
NODATA_VALUE  = -9999.0                             # 输出 GeoTIFF 的 NoData 标记值
# ==========================================================================================


def resolve_coord_name(ds, preferred: str, fallbacks: tuple) -> str:
    """自动匹配 NetCDF 经纬度或时间维度名称。"""
    if preferred in ds.coords or preferred in ds.dims:
        return preferred
    for cand in fallbacks:
        if cand in ds.coords or cand in ds.dims:
            return cand
    raise KeyError(f"在 NC 文件中未找到维度 '{preferred}' 或备选名 {fallbacks}，实际维度: {list(ds.dims)}")


def aggregate_dataarray(da, time_dim: str, method: str):
    """按指定统计方式沿时间维聚合，全 NaN 像元保持为 NaN。"""
    m = method.strip().lower()
    if m == "sum":
        return da.sum(dim=time_dim, skipna=True, min_count=1)
    elif m == "mean":
        return da.mean(dim=time_dim, skipna=True)
    elif m == "max":
        return da.max(dim=time_dim, skipna=True)
    elif m == "min":
        return da.min(dim=time_dim, skipna=True)
    elif m == "std":
        return da.std(dim=time_dim, skipna=True)
    else:
        raise ValueError(f"不支持的 AGG_METHOD: {method}，可选 sum/mean/max/min/std")


def main():
    os.makedirs(OUTPUT_FOLDER, exist_ok=True)
    nc_files = sorted([f for f in os.listdir(INPUT_FOLDER) if f.lower().endswith((".nc", ".nc4"))])
    if not nc_files:
        print(f"未在 {INPUT_FOLDER} 中找到任何 .nc / .nc4 文件。")
        return

    print(f"共发现 {len(nc_files)} 个 NC 文件 | 变量: {VAR_NAME} | 聚合: {AGG_METHOD} | 换算: * {SCALE_FACTOR} + ({ADD_OFFSET})")

    for filename in nc_files:
        nc_path = os.path.join(INPUT_FOLDER, filename)
        out_name = os.path.splitext(filename)[0] + ".tif"
        tif_path = os.path.join(OUTPUT_FOLDER, out_name)

        with xr.open_dataset(nc_path, mask_and_scale=True) as ds:
            t_dim = resolve_coord_name(ds, TIME_DIM, ("time", "valid_time", "t"))
            x_dim = resolve_coord_name(ds, LON_DIM,  ("lon", "longitude", "x"))
            y_dim = resolve_coord_name(ds, LAT_DIM,  ("lat", "latitude", "y"))

            target_var = VAR_NAME
            if not target_var:
                target_var = next((v for v in ds.data_vars if len(ds[v].dims) >= 3), list(ds.data_vars)[0])
            if target_var not in ds:
                raise KeyError(f"文件 {filename} 中不存在变量 '{target_var}'，可用变量: {list(ds.data_vars)}")

            da = ds[target_var]
            agg_da = aggregate_dataarray(da, t_dim, AGG_METHOD)
            agg_da = agg_da.transpose(y_dim, x_dim)

            lon = ds[x_dim].values.astype(np.float64)
            lat = ds[y_dim].values.astype(np.float64)
            arr = agg_da.values.astype(np.float64) * float(SCALE_FACTOR) + float(ADD_OFFSET)

            # GeoTIFF 标准要求第 0 行对应北侧最大纬度；若 NC 纬度由南向北递增则自动翻转
            if lat[0] < lat[-1]:
                arr = np.flipud(arr)
                lat = lat[::-1]
            if lon[0] > lon[-1]:
                arr = np.fliplr(arr)
                lon = lon[::-1]

            res_x = abs(float(lon[-1] - lon[0])) / max(len(lon) - 1, 1)
            res_y = abs(float(lat[0] - lat[-1])) / max(len(lat) - 1, 1)
            west  = float(lon[0]) - res_x / 2.0
            north = float(lat[0]) + res_y / 2.0
            transform = from_origin(west, north, res_x, res_y)

            arr_out = np.where(np.isfinite(arr), arr, NODATA_VALUE).astype(np.float32)

            with rasterio.open(
                tif_path,
                "w",
                driver="GTiff",
                height=arr_out.shape[0],
                width=arr_out.shape[1],
                count=1,
                dtype="float32",
                crs=OUTPUT_CRS,
                transform=transform,
                nodata=NODATA_VALUE,
                compress="lzw",
            ) as dst:
                dst.write(arr_out, 1)

        print(f"  [完成] {filename} -> {out_name}")


if __name__ == "__main__":
    main()
