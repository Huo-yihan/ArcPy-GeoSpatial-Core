#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
================================================================================
Script Name   : point_fields_batch_idw_interpolation.py
Category      : 02_raster_remote_sensing (栅格与气象遥感预处理)
Universality  : ★★★ 100% 通用级 (已增加 EXCLUDE_FIELDS 字段白名单/黑名单保护与掩膜裁剪)
Summary       : 站点矢量多指标/多期数值字段批量反距离权重插值（IDW）工具。
                自动扫描点要素全部数值型字段，自动跳过 `EXCLUDE_FIELDS`（防止经纬度 X/Y、
                年份、站点代码或行政区编码被误插值），可选剔除 0 值缺测站点，按指定边界范围
                （及可选精确多边形掩膜裁剪）批量输出 IDW 插值 GeoTIFF。
Dependencies  : ArcGIS Pro Python 3.x (arcpy, Spatial Analyst)
Input         : 含多期或多指标数值字段的站点 Point Shapefile + 研究区边界模板 Shapefile
Output        : 以各指标字段名命名的 IDW 插值栅格序列 (<字段名>.tif)
================================================================================
"""

import os
import arcpy
from arcpy.sa import Idw, ExtractByMask

# ==================== 【用户参数配置区】（修改此处即可直接复用） ====================
POINT_SHP         = r"./data/input/station_observations.shp"  # 观测站点矢量 (Point)
BOUNDARY_SHP      = r"./data/input/study_area_boundary.shp"   # 插值范围模板矢量 (Polygon)
OUT_RASTER_FOLDER = r"./data/output/idw_rasters"              # 插值 TIF 输出目录

CELL_SIZE         = 0.01                                      # 输出栅格分辨率 (与点图层坐标系单位一致，如 0.01° 或 1000m)
IDW_POWER         = 2.0                                       # 反距离幂指数 (标准默认值为 2.0)
CLIP_BY_POLYGON   = True                                      # True: 按研究区多边形精确掩膜裁剪; False: 输出外包矩形范围
FILTER_OUT_ZERO   = True                                      # True: 插值前动态剔除等于 0 的无效/缺测记录

# 若显式指定列表如 ["PM25_2020", "PM25_2021"] 则仅插值这些字段；设为 [] 则自动扫描全部数值字段
TARGET_FIELDS     = []

# 自动扫描模式下强制排除的非指标字段名（不区分大小写，防止把经纬度/年份/ID 误当作观测值插值）
EXCLUDE_FIELDS    = {
    "id", "fid", "oid", "objectid", "number", "pac", "code", "station_id",
    "year", "month", "day", "lon", "lat", "longitude", "latitude", "x", "y",
}
# ====================================================================================


def main():
    os.makedirs(OUT_RASTER_FOLDER, exist_ok=True)

    prev_ws   = arcpy.env.workspace
    prev_cell = arcpy.env.cellSize
    prev_ext  = arcpy.env.extent
    arcpy.env.overwriteOutput = True
    arcpy.env.addOutputsToMap = False

    if arcpy.CheckExtension("Spatial") == "Available":
        arcpy.CheckOutExtension("Spatial")
    else:
        raise RuntimeError("Spatial Analyst 扩展模块未授权或不可用。")

    try:
        arcpy.env.workspace = OUT_RASTER_FOLDER
        arcpy.env.cellSize  = CELL_SIZE
        if BOUNDARY_SHP and arcpy.Exists(BOUNDARY_SHP):
            arcpy.env.extent = arcpy.Describe(BOUNDARY_SHP).extent

        all_num_fields = [
            f.name for f in arcpy.ListFields(POINT_SHP)
            if f.type in ("Double", "Integer", "Single", "SmallInteger")
        ]

        if TARGET_FIELDS:
            target_set = {t.lower() for t in TARGET_FIELDS}
            fields_to_run = [f for f in all_num_fields if f.lower() in target_set]
        else:
            excl_low = {e.lower() for e in EXCLUDE_FIELDS}
            fields_to_run = [f for f in all_num_fields if f.lower() not in excl_low]

        print(f"共识别到 {len(fields_to_run)} 个待插值指标字段: {fields_to_run}")

        for idx, fld in enumerate(fields_to_run, start=1):
            lyr_name = f"tmp_idw_lyr_{idx}"
            delim_fld = arcpy.AddFieldDelimiters(POINT_SHP, fld)
            where_clause = f"{delim_fld} IS NOT NULL AND {delim_fld} <> 0" if FILTER_OUT_ZERO else f"{delim_fld} IS NOT NULL"

            try:
                arcpy.management.MakeFeatureLayer(POINT_SHP, lyr_name, where_clause=where_clause)
                valid_cnt = int(arcpy.management.GetCount(lyr_name)[0])
                if valid_cnt < 3:
                    print(f"  [跳过] 字段 {fld}: 有效非空观测点不足 3 个 (当前 {valid_cnt} 个)")
                    continue

                idw_ras = Idw(lyr_name, fld, power=IDW_POWER)
                if CLIP_BY_POLYGON and BOUNDARY_SHP and arcpy.Exists(BOUNDARY_SHP):
                    final_ras = ExtractByMask(idw_ras, BOUNDARY_SHP)
                else:
                    final_ras = idw_ras

                out_raster = os.path.join(OUT_RASTER_FOLDER, f"{fld}.tif")
                final_ras.save(out_raster)
                print(f"  [{idx}/{len(fields_to_run)}] 已生成插值栅格: {out_raster} (有效站点数: {valid_cnt})")
                del idw_ras, final_ras

            except Exception as e:
                print(f"  [失败] 字段 {fld}: {e}")
            finally:
                if arcpy.Exists(lyr_name):
                    arcpy.management.Delete(lyr_name)

    finally:
        arcpy.env.workspace = prev_ws
        arcpy.env.cellSize  = prev_cell
        arcpy.env.extent    = prev_ext
        arcpy.CheckInExtension("Spatial")


if __name__ == "__main__":
    main()
