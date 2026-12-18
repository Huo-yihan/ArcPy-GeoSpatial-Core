#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
================================================================================
Script Name   : gdd_active_accumulated_temp_calculator.py
Category      : 02_raster_remote_sensing (栅格与气象遥感预处理)
Universality  : ★★★ 100% 通用级 (V5 防爆 C 盘环形缓冲分块引擎)
Summary       : 逐日气温 NetCDF 活动积温（GDD，如 >=10°C / >=0°C）或高温热浪物候期计算引擎。
                利用 N 日滑动平均环形缓冲区（单次磁盘 IO）同步解算 6 项年度农气/生态指标：
                1. `gdd_sum`    : 活动积温总和 (°C·d)
                2. `max_consec` : 最长连续活跃/热浪天数 (d)
                3. `start_max`  : 最长连续活跃期起始日序 (DOY)
                4. `first_doy`  : 界限温度初日 (DOY)
                5. `last_doy`   : 界限温度终日 (DOY)
                6. `span_days`  : 界限温度持续期跨度 (last_doy - first_doy + 1)
                强制将临时分块与 ArcGIS `scratchWorkspace` 重定向至外部数据盘，彻底杜绝 C 盘爆满。
Dependencies  : ArcGIS Pro Python 3.x (arcpy, xarray, numpy)
Input         : 逐日气温 .nc 数据目录 (如每日 1 个 .nc 文件)
Output        : 6 项年度界限温度与活动积温指标 GeoTIFF
================================================================================
"""

import os
import re
import glob
import shutil
import warnings
import datetime as dt
import numpy as np
import xarray as xr
import arcpy

# ==================== 【用户参数配置区】（修改此处即可直接复用） ====================
MAIN_NC_FOLDER = r"./data/input/daily_temp_nc"       # 逐日气温 .nc 根目录 (支持子文件夹递归)
OUT_FOLDER     = r"./data/output/GDD_Results"        # 结果输出目录
SCRATCH_FOLDER = r"./data/scratch/ArcGIS_Scratch"    # 专用临时缓存目录 (请勿设在空间不足的 C 盘)

THRESH_TEMP    = 10.0                                # 界限温度阈值 (°C)：如 >=10°C 活动积温填 10.0；高温热浪可填 35.0
SMOOTH_WINDOW  = 5                                   # 滑动平均窗口天数 (农气标准通常为 5 日滑动平均；无需平滑可填 1)
START_YEAR     = 2004                                # 处理起始年份 (含)
END_YEAR       = 2020                                # 处理结束年份 (含)

CANDIDATE_VARS = ["tmpmean", "tmean", "tas", "temp", "tmp", "t2m"]  # 自动探测的 NC 气温变量候选名
TEMP_OFFSET    = 0.0                                 # 温度单位偏移 (若原始 NC 为开尔文 K，请设为 -273.15)
BLOCK_ROWS     = 512                                 # 分块写出时的单块行数 (防止高分辨率全国网格内存溢出)
UINT16_NODATA  = 65535                               # DOY / 天数整型栅格的 NoData 值
# ====================================================================================

warnings.filterwarnings("ignore")


def date_from_fname(fname: str):
    """兼容 YYYY_MM_DD、YYYY-MM-DD 与 YYYYMMDD 三种常见逐日文件名格式提取日期。"""
    base = os.path.basename(fname)
    m = re.search(r"((?:19|20)\d{2})[_-]?([01]\d)[_-]?([0-3]\d)", base)
    if m:
        try:
            return dt.date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        except ValueError:
            return None
    return None


def get_data_variable(ds):
    """从 NetCDF 数据集中匹配目标气温变量。"""
    for name in CANDIDATE_VARS:
        if name in ds:
            return ds[name]
    # 回退：自动选取首个至少二维的数据变量
    for name in ds.data_vars:
        if len(ds[name].dims) >= 2:
            return ds[name]
    return None


def extract_georef_from_dataset(ds, da0):
    """从 xarray 数据集坐标自动推算左上角原点、像元大小及空间参考 WKT。"""
    srs = None
    transform = None
    try:
        transform = da0.rio.transform()
        srs = da0.rio.crs.to_wkt() if da0.rio.crs else None
    except Exception:
        pass

    if srs is None:
        srs = (
            "GEOGCS['GCS_WGS_1984',DATUM['D_WGS_1984',"
            "SPHEROID['WGS_1984',6378137.0,298.257223563]],"
            "PRIMEM['Greenwich',0.0],UNIT['Degree',0.0174532925199433]]"
        )
    if transform is not None:
        return float(transform[2]), float(transform[5]), float(transform[0]), float(transform[4]), srs

    # 从 lon/lat 坐标轴自动推算
    lon_name = next((c for c in ("lon", "longitude", "x") if c in ds.coords), None)
    lat_name = next((c for c in ("lat", "latitude", "y") if c in ds.coords), None)
    if lon_name and lat_name:
        lon = ds[lon_name].values.astype(np.float64)
        lat = ds[lat_name].values.astype(np.float64)
        res_x = abs(float(lon[-1] - lon[0])) / max(len(lon) - 1, 1)
        res_y = abs(float(lat[0] - lat[-1])) / max(len(lat) - 1, 1)
        origin_x = float(lon.min()) - res_x / 2.0
        origin_y = float(lat.max()) + res_y / 2.0
        return origin_x, origin_y, res_x, -res_y, srs

    return 70.0, 55.0, 0.01, -0.01, srs


def process_one_year(year: int, file_list: list):
    print(f"\n---- {year} 年处理中 (临时缓存目录: {SCRATCH_FOLDER}) ----")
    file_list = sorted(file_list, key=lambda f: date_from_fname(f))
    if not file_list:
        return

    with xr.open_dataset(file_list[0]) as ds0:
        da0 = get_data_variable(ds0)
        if da0 is None:
            return
        if "time" in da0.dims:
            da0 = da0.isel(time=0)
        ny, nx = da0.shape[-2], da0.shape[-1]
        origin_x, origin_y, cell_size, pixel_h, srs = extract_georef_from_dataset(ds0, da0)
        lat_name = next((c for c in ("lat", "latitude", "y") if c in ds0.coords), None)
        need_flipud = bool(lat_name is not None and ds0[lat_name].values[0] < ds0[lat_name].values[-1])

    print(f"  网格尺寸: {ny} x {nx} | 阈值: >={THRESH_TEMP}°C | 滑动窗口: {SMOOTH_WINDOW} 天")

    max_consec = np.zeros((ny, nx), "uint16")
    start_max  = np.full((ny, nx), UINT16_NODATA, "uint16")
    first_doy  = np.full((ny, nx), UINT16_NODATA, "uint16")
    last_doy   = np.full((ny, nx), UINT16_NODATA, "uint16")
    gdd_sum    = np.zeros((ny, nx), "float32")
    ever_valid = np.zeros((ny, nx), dtype=bool)

    cur_len    = np.zeros((ny, nx), "uint16")
    cur_start  = np.full((ny, nx), UINT16_NODATA, "uint16")

    buffer_arr = np.full((SMOOTH_WINDOW, ny, nx), np.nan, dtype="float32")
    buffer_idx = 0
    buffer_filled = 0

    total_files = len(file_list)
    for iday, f in enumerate(file_list):
        if iday % 30 == 0:
            print(f"  逐日流式扫描进度: {iday}/{total_files}", end="\r")
        try:
            with xr.open_dataset(f) as ds:
                da = get_data_variable(ds)
                if "time" in da.dims:
                    da = da.isel(time=0)
                t_slice = da.values.astype("float32") + float(TEMP_OFFSET)
                if need_flipud:
                    t_slice = np.flipud(t_slice)

            if t_slice.shape != (ny, nx):
                continue

            ever_valid |= np.isfinite(t_slice)
            buffer_arr[buffer_idx] = t_slice
            buffer_idx = (buffer_idx + 1) % SMOOTH_WINDOW
            buffer_filled = min(buffer_filled + 1, SMOOTH_WINDOW)
            if buffer_filled < SMOOTH_WINDOW:
                continue

            t_smooth = np.nanmean(buffer_arr, axis=0)
            doy = date_from_fname(f).timetuple().tm_yday
            with np.errstate(invalid="ignore"):
                is_active = (t_smooth >= THRESH_TEMP)

            cur_len   = np.where(is_active, cur_len + 1, 0)
            cur_start = np.where(is_active & (cur_len == 1), doy, cur_start)

            update_mask = cur_len > max_consec
            max_consec[update_mask] = cur_len[update_mask]
            start_max[update_mask]  = cur_start[update_mask]

            first_doy = np.where(is_active & (first_doy == UINT16_NODATA), doy, first_doy)
            last_doy  = np.where(is_active, doy, last_doy)
            gdd_sum   = np.where(is_active, gdd_sum + t_smooth, gdd_sum)

        except Exception as e:
            print(f"\n  [跳过损坏文件] {os.path.basename(f)}: {e}")

    print(f"\n  内存解算完毕，正在分块写出并拼接年度栅格...")
    span_days = np.full((ny, nx), UINT16_NODATA, "uint16")
    valid_span = (first_doy != UINT16_NODATA) & (last_doy != UINT16_NODATA)
    span_days[valid_span] = last_doy[valid_span] - first_doy[valid_span] + 1

    year_tmp_dir = os.path.join(SCRATCH_FOLDER, f"_processing_{year}")
    os.makedirs(year_tmp_dir, exist_ok=True)

    out_vars = {
        "max_consec": max_consec,
        "start_max":  start_max,
        "first_doy":  first_doy,
        "last_doy":   last_doy,
        "span_days":  span_days,
        "gdd_sum":    gdd_sum,
    }
    del buffer_arr

    try:
        for y0 in range(0, ny, BLOCK_ROWS):
            y1 = min(y0 + BLOCK_ROWS, ny)
            # NumPyArrayToRaster 需要传入当前分块的左下角坐标 (lower_left_corner)
            block_lower_left_y = origin_y + y1 * pixel_h
            block_origin = arcpy.Point(origin_x, block_lower_left_y)

            for name, big_arr in out_vars.items():
                arr_block = big_arr[y0:y1, :].copy()
                val_block = ever_valid[y0:y1, :]
                tmp_path = os.path.join(year_tmp_dir, f"{name}_block{y0:05d}.tif")

                if name == "gdd_sum":
                    arr_save = arr_block.astype("float32")
                    nodata_val = -9999.0
                    arr_save[~val_block] = nodata_val
                else:
                    arr_save = arr_block.astype("uint16")
                    nodata_val = UINT16_NODATA
                    if name == "max_consec":
                        arr_save[~val_block] = nodata_val

                arcpy.NumPyArrayToRaster(
                    arr_save, block_origin, cell_size, abs(pixel_h), value_to_nodata=nodata_val
                ).save(tmp_path)

        for name in out_vars.keys():
            tif_list = sorted(glob.glob(os.path.join(year_tmp_dir, f"{name}_block*.tif")))
            if not tif_list:
                continue
            out_name = f"{name}_{year}.tif"
            pixel_type = "32_BIT_FLOAT" if name == "gdd_sum" else "16_BIT_UNSIGNED"
            arcpy.management.MosaicToNewRaster(
                input_rasters=";".join(tif_list),
                output_location=OUT_FOLDER,
                raster_dataset_name_with_extension=out_name,
                coordinate_system_for_the_raster=srs,
                pixel_type=pixel_type,
                cellsize=cell_size,
                number_of_bands=1,
                mosaic_method="LAST",
            )
            print(f"    -> 已生成: {out_name}")

    finally:
        shutil.rmtree(year_tmp_dir, ignore_errors=True)


if __name__ == "__main__":
    os.makedirs(OUT_FOLDER, exist_ok=True)
    os.makedirs(SCRATCH_FOLDER, exist_ok=True)
    arcpy.env.workspace = SCRATCH_FOLDER
    arcpy.env.scratchWorkspace = SCRATCH_FOLDER
    arcpy.env.overwriteOutput = True
    arcpy.env.addOutputsToMap = False

    target_years = list(range(START_YEAR, END_YEAR + 1))
    all_nc = glob.glob(os.path.join(MAIN_NC_FOLDER, "**", "*.nc"), recursive=True)
    if not all_nc:
        raise FileNotFoundError(f"在目录 {MAIN_NC_FOLDER} 下未找到任何 *.nc 文件！")

    year_files = {y: [] for y in target_years}
    for f in all_nc:
        d = date_from_fname(f)
        if d and d.year in year_files:
            year_files[d.year].append(f)

    for yr in target_years:
        if year_files[yr]:
            process_one_year(yr, year_files[yr])

    print("\n全部年份活动积温与界限温度指标计算完成！")
