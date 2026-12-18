#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
================================================================================
Script Name   : multiband_zonal_stats_long_panel.py
Category      : 01_general_spatial_stats (通用空间统计与面板提取)
Universality  : ★★★ 100% 通用级 (开箱即用)
Summary       : 多波段栅格（如 ERA5 极端气候指数、GEE 导出多波段堆栈 TIF）免物理拆分，
                直接在内存中逐波段执行分区统计并输出单一长面板 DBF/CSV。支持按“起始年+步长”
                自动推算年份标签，或直接使用栅格内部真实波段名。
Dependencies  : ArcGIS Pro Python 3.x (arcpy, Spatial Analyst)
Input         : 多波段 GeoTIFF 文件 + 一个或多个统计区划面 Shapefile
Output        : 长面板 DBF/CSV 表，字段为 [Band_Year, ZoneID, StatValue]
================================================================================
"""

import os
import csv
import arcpy
from arcpy.sa import ZonalStatisticsAsTable

# ==================== 【用户参数配置区】（修改此处即可直接复用） ====================
IN_MULTIBAND_TIF   = r"./data/input/multiband_climate_1980_2022.tif"  # 多波段栅格路径
OUT_DBF_FOLDER     = r"./data/output/multiband_zonal_tables"          # 输出文件夹
VARIABLE_NAME      = "Var"                                            # 变量名前缀 (如 TXx -> TXx_1980)
START_YEAR         = 1980                                             # 第 1 波段对应的起始年份
YEAR_STEP          = 1                                                # 相邻波段年份步长
USE_REAL_BAND_NAME = False                                            # True: 直接用栅格内部真实波段名; False: 用 VARIABLE_NAME_年份
STATS_TYPE         = "MEAN"                                           # 统计指标: MEAN, SUM, MAXIMUM, MINIMUM, STD
EXPORT_CSV_COPY    = True                                             # 是否同步导出 UTF-8-SIG .csv 副本

ZONE_TASKS = [
    # (区划矢量路径, 唯一ID字段名, 输出DBF文件名)
    (r"./data/input/boundaries/fishnet05.shp",  "number", "fishnet05_multiband_long.dbf"),
    (r"./data/input/boundaries/fishnet025.shp", "number", "fishnet025_multiband_long.dbf"),
    (r"./data/input/boundaries/province.shp",   "number", "province_multiband_long.dbf"),
]
# ====================================================================================


def get_arcpy_field_type(fc_path: str, field_name: str) -> tuple:
    """动态识别区划 ID 字段数据类型（兼容数值型与文本型编码）。"""
    fields = [f for f in arcpy.ListFields(fc_path) if f.name.lower() == field_name.lower()]
    if not fields:
        raise ValueError(f"在 {fc_path} 中未找到字段: {field_name}")
    f_obj = fields[0]
    if f_obj.type == "String":
        return "TEXT", max(f_obj.length, 30), f_obj.name
    elif f_obj.type in ("Double", "Single"):
        return "DOUBLE", None, f_obj.name
    return "LONG", None, f_obj.name


def extract_multiband_zonal_stats(
    multiband_tif: str,
    out_folder: str,
    zone_shp: str,
    zone_field: str,
    out_dbf_name: str,
    var_prefix: str = "VAR",
    start_year: int = 1980,
    step: int = 1,
    use_real_band_name: bool = False,
    stats_type: str = "MEAN",
    export_csv: bool = True,
):
    """遍历多波段 TIF 的每个子波段，在内存中执行分区统计并输出单一长面板表。"""
    os.makedirs(out_folder, exist_ok=True)
    arcpy.env.overwriteOutput = True
    arcpy.env.addOutputsToMap = False

    if arcpy.CheckExtension("Spatial") == "Available":
        arcpy.CheckOutExtension("Spatial")
    else:
        raise RuntimeError("Spatial Analyst 扩展模块未授权或不可用。")

    try:
        desc = arcpy.Describe(multiband_tif)
        band_children = [b for b in desc.children if getattr(b, "datasetType", "RasterBand") == "RasterBand"]
        if not band_children:
            band_children = desc.children
        print(f"[{out_dbf_name}] 检测到 {len(band_children)} 个波段 | 统计指标: {stats_type}")

        id_type, id_len, actual_zone_field = get_arcpy_field_type(zone_shp, zone_field)
        field_map = {"MEAN": "MEAN", "SUM": "SUM", "MAXIMUM": "MAX", "MINIMUM": "MIN", "STD": "STD", "MEDIAN": "MEDIAN"}
        val_field = field_map.get(stats_type.upper(), stats_type[:4].upper())

        final_dbf_path = os.path.join(out_folder, out_dbf_name)
        if arcpy.Exists(final_dbf_path):
            arcpy.management.Delete(final_dbf_path)

        arcpy.management.CreateTable(out_folder, out_dbf_name)
        arcpy.management.AddField(final_dbf_path, "Band_Year", "TEXT", field_length=50)
        if id_type == "TEXT":
            arcpy.management.AddField(final_dbf_path, actual_zone_field, "TEXT", field_length=id_len)
        else:
            arcpy.management.AddField(final_dbf_path, actual_zone_field, id_type)
        arcpy.management.AddField(final_dbf_path, val_field, "DOUBLE")

        csv_rows = []
        with arcpy.da.InsertCursor(final_dbf_path, ["Band_Year", actual_zone_field, val_field]) as ins_cursor:
            for i, b_child in enumerate(band_children):
                band_path = b_child.catalogPath if hasattr(b_child, "catalogPath") else os.path.join(multiband_tif, b_child.name)
                current_label = b_child.name if use_real_band_name else f"{var_prefix}_{start_year + i * step}"
                temp_stat = os.path.join("memory", "temp_band_stat")
                try:
                    ZonalStatisticsAsTable(zone_shp, actual_zone_field, band_path, temp_stat, "DATA", stats_type)
                    tbl_fields = [f.name for f in arcpy.ListFields(temp_stat)]
                    actual_val = next(
                        (f for f in tbl_fields if f.upper() in [stats_type.upper(), val_field, "MEAN", "SUM", "MAX", "MIN", "STD"]),
                        val_field,
                    )
                    with arcpy.da.SearchCursor(temp_stat, [actual_zone_field, actual_val]) as s_cursor:
                        for row in s_cursor:
                            if row[0] is not None and row[1] is not None:
                                rec = (current_label, row[0], float(row[1]))
                                ins_cursor.insertRow(rec)
                                if export_csv:
                                    csv_rows.append(rec)
                except Exception as e:
                    print(f"  [跳过波段] {b_child.name}: {e}")
                finally:
                    if arcpy.Exists(temp_stat):
                        arcpy.management.Delete(temp_stat)

        if export_csv and csv_rows:
            csv_path = os.path.splitext(final_dbf_path)[0] + ".csv"
            with open(csv_path, "w", newline="", encoding="utf-8-sig") as f:
                writer = csv.writer(f)
                writer.writerow(["Band_Year", actual_zone_field, val_field])
                writer.writerows(csv_rows)
            print(f"[完成] 同步导出 CSV 长表: {csv_path}")

        print(f"[完成] 多波段分区统计已保存至: {final_dbf_path}")

    finally:
        arcpy.CheckInExtension("Spatial")


if __name__ == "__main__":
    for z_shp, z_fld, out_name in ZONE_TASKS:
        extract_multiband_zonal_stats(
            multiband_tif=IN_MULTIBAND_TIF,
            out_folder=OUT_DBF_FOLDER,
            zone_shp=z_shp,
            zone_field=z_fld,
            out_dbf_name=out_name,
            var_prefix=VARIABLE_NAME,
            start_year=START_YEAR,
            step=YEAR_STEP,
            use_real_band_name=USE_REAL_BAND_NAME,
            stats_type=STATS_TYPE,
            export_csv=EXPORT_CSV_COPY,
        )
