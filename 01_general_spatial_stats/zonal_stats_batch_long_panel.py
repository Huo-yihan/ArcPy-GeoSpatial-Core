#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
================================================================================
Script Name   : zonal_stats_batch_long_panel.py
Category      : 01_general_spatial_stats (通用空间统计与面板提取)
Universality  : ★★★ 100% 通用级 (开箱即用)
Summary       : 单波段时序栅格批量分区统计(面)/多值提取(点)通用模板。支持内存极速模式与
                防爆C盘实体缓存模式一键切换、细碎多边形 1/N 超采样精度补偿、正则/切片
                双模式提取时间标签，直接输出可直接对接 Stata/R 的单一长面板 DBF/CSV。
Dependencies  : ArcGIS Pro Python 3.x (arcpy, Spatial Analyst)
Input         : 单波段时序 GeoTIFF 文件夹 + 一个或多个区划面(Polygon)/采样点(Point) Shapefile
Output        : 长面板汇总表 (.dbf 及可选 .csv)，字段为 [FILE_ID, ZoneID, StatValue]
================================================================================
"""

import os
import re
import csv
import arcpy
from arcpy.sa import ZonalStatisticsAsTable, ExtractMultiValuesToPoints

# ==================== 【用户参数配置区】（修改此处即可直接复用） ====================
IN_TIF_FOLDER    = r"./data/input/annual_rasters"          # 待统计的单波段 TIF 文件夹
OUT_DBF_FOLDER   = r"./data/output/zonal_tables"           # 汇总长表输出文件夹
TEMP_WORKSPACE   = r"./data/scratch/temp_zonal"            # 磁盘临时目录 (USE_IN_MEMORY=False 时启用，防爆C盘)
FILE_PATTERN_EXT = ".tif"                                  # 目标栅格后缀名 (不区分大小写)

# 支持一次性批量统计多套空间尺度矢量 (面 Polygon 或 点 Point 均由脚本自动识别)
ZONE_TASKS = [
    # (矢量路径, 唯一ID字段名, 输出汇总DBF文件名)
    (r"./data/input/boundaries/province.shp",  "number", "province_zonal_long.dbf"),
    (r"./data/input/boundaries/fishnet05.shp", "number", "fishnet05_zonal_long.dbf"),
]

STATS_TYPE       = "MEAN"   # 统计指标 (面要素生效): "MEAN", "SUM", "MAXIMUM", "MINIMUM", "STD", "MEDIAN"
USE_IN_MEMORY    = True     # True: 内存极速处理(常规年度/月度数据); False: 实体磁盘落地并自动清理(海量日数据防内存溢出)
OVERSAMPLE_RATIO = 10.0     # 像元超采样倍率: 10.0 表示按 1/10 像元大小统计以防细碎多边形漏值；1.0 保持原分辨率
EXPORT_CSV_COPY  = True     # 是否同步导出一份 UTF-8-SIG 编码的同名 .csv 长面板文件

# 文件名时间标签提取规则（默认正则匹配 4~8 位年份/日期；若设为元组如 (-12, -8) 则优先按固定位置切片）
TIME_REGEX       = r"((?:19|20)\d{2}(?:\d{2,4})?)"
TIME_SLICE       = None     # 示例: (-12, -8) 强制切片；None 则启用上方正则表达式
NULL_FILL_VALUE  = None     # None: 自动跳过无有效像元的空记录；设为数值(如 -9999.0)则保留空记录并填充该值
# ====================================================================================


def extract_time_tag(filename: str) -> str:
    """从栅格文件名中提取年份、年月或日期标签。"""
    if TIME_SLICE is not None:
        return filename[TIME_SLICE[0]:TIME_SLICE[1]]
    m = re.search(TIME_REGEX, filename)
    return m.group(1) if m else os.path.splitext(filename)[0][:20]


def get_arcpy_field_type(fc_path: str, field_name: str) -> tuple:
    """动态探测输入矢量 ID 字段类型，确保支持整型与字符串型区划代码。"""
    fields = [f for f in arcpy.ListFields(fc_path) if f.name.lower() == field_name.lower()]
    if not fields:
        raise ValueError(f"在矢量 {fc_path} 中未找到指定唯一标识字段: {field_name}")
    f_obj = fields[0]
    type_map = {
        "String": ("TEXT", max(f_obj.length, 30)),
        "Integer": ("LONG", None),
        "SmallInteger": ("SHORT", None),
        "Double": ("DOUBLE", None),
        "Single": ("FLOAT", None),
        "OID": ("LONG", None),
    }
    return type_map.get(f_obj.type, ("TEXT", 50)), f_obj.name


def run_batch_zonal_stats(
    in_tif_folder: str,
    out_dbf_folder: str,
    zone_shp: str,
    zone_field: str,
    out_dbf_name: str,
    stats_type: str = "MEAN",
    use_in_memory: bool = True,
    temp_folder: str = "./data/scratch/temp_zonal",
    oversample_ratio: float = 10.0,
    null_fill=None,
    export_csv: bool = True,
):
    """通用单波段时序栅格批量分区统计(面)/多值提取(点) -> 输出单一长面板 DBF/CSV。"""
    os.makedirs(out_dbf_folder, exist_ok=True)
    if not use_in_memory:
        os.makedirs(temp_folder, exist_ok=True)

    prev_cell = arcpy.env.cellSize
    prev_snap = arcpy.env.snapRaster
    arcpy.env.overwriteOutput = True
    arcpy.env.addOutputsToMap = False

    if arcpy.CheckExtension("Spatial") == "Available":
        arcpy.CheckOutExtension("Spatial")
    else:
        raise RuntimeError("Spatial Analyst 扩展模块未授权或不可用。")

    try:
        shape_type = arcpy.Describe(zone_shp).shapeType
        (id_arc_type, id_len), actual_zone_field = get_arcpy_field_type(zone_shp, zone_field)

        final_dbf_path = os.path.join(out_dbf_folder, out_dbf_name)
        field_map = {"MEAN": "MEAN", "SUM": "SUM", "MAXIMUM": "MAX", "MINIMUM": "MIN", "STD": "STD", "MEDIAN": "MEDIAN"}
        val_field = field_map.get(stats_type.upper(), stats_type[:4].upper())

        raster_files = sorted([
            f for f in os.listdir(in_tif_folder)
            if f.lower().endswith(FILE_PATTERN_EXT.lower())
        ])
        if not raster_files:
            raise FileNotFoundError(f"未在目录中找到 {FILE_PATTERN_EXT} 栅格文件: {in_tif_folder}")

        task_list = [(os.path.join(in_tif_folder, f), extract_time_tag(f)) for f in raster_files]
        print(f"[{out_dbf_name}] 要素类型: {shape_type} | 待处理栅格: {len(task_list)} 幅 | 示例标签: {task_list[0][1]}")

        # 环境像元对齐与细碎多边形超采样设置
        first_raster = task_list[0][0]
        raw_cell = float(arcpy.management.GetRasterProperties(first_raster, "CELLSIZEX").getOutput(0))
        arcpy.env.cellSize = raw_cell / oversample_ratio if (oversample_ratio and oversample_ratio > 0) else raw_cell
        arcpy.env.snapRaster = first_raster

        # 初始化输出长面板 DBF 表
        if arcpy.Exists(final_dbf_path):
            arcpy.management.Delete(final_dbf_path)
        arcpy.management.CreateTable(out_dbf_folder, out_dbf_name)
        arcpy.management.AddField(final_dbf_path, "FILE_ID", "TEXT", field_length=30)
        if id_arc_type == "TEXT":
            arcpy.management.AddField(final_dbf_path, actual_zone_field, "TEXT", field_length=id_len)
        else:
            arcpy.management.AddField(final_dbf_path, actual_zone_field, id_arc_type)
        arcpy.management.AddField(final_dbf_path, val_field, "DOUBLE", field_is_nullable="NULLABLE")

        csv_records = []
        with arcpy.da.InsertCursor(final_dbf_path, ["FILE_ID", actual_zone_field, val_field]) as ins_cursor:
            for raster_path, time_label in task_list:
                temp_target = None
                try:
                    if shape_type == "Point":
                        temp_target = r"memory\temp_pts" if use_in_memory else os.path.join(temp_folder, "temp_pts.shp")
                        arcpy.management.CopyFeatures(zone_shp, temp_target)
                        ExtractMultiValuesToPoints(temp_target, [[raster_path, "VAL_FLD"]], "NONE")
                        search_fields = [actual_zone_field, "VAL_FLD"]
                    else:
                        temp_target = r"memory\temp_tbl" if use_in_memory else os.path.join(temp_folder, "temp_tbl.dbf")
                        ZonalStatisticsAsTable(zone_shp, actual_zone_field, raster_path, temp_target, "DATA", stats_type)
                        tbl_fields = [f.name for f in arcpy.ListFields(temp_target)]
                        actual_val = next(
                            (f for f in tbl_fields if f.upper() in [stats_type.upper(), val_field, "MEAN", "SUM", "MAX", "MIN", "STD", "MEDIAN"]),
                            val_field,
                        )
                        search_fields = [actual_zone_field, actual_val]

                    with arcpy.da.SearchCursor(temp_target, search_fields) as s_cursor:
                        for z_id, s_val in s_cursor:
                            if z_id is None:
                                continue
                            clean_id = str(z_id) if id_arc_type == "TEXT" else int(z_id)
                            if s_val is None:
                                if null_fill is not None:
                                    rec = (time_label, clean_id, float(null_fill))
                                    ins_cursor.insertRow(rec)
                                    if export_csv:
                                        csv_records.append(rec)
                            else:
                                rec = (time_label, clean_id, float(s_val))
                                ins_cursor.insertRow(rec)
                                if export_csv:
                                    csv_records.append(rec)

                except Exception as e:
                    print(f"  [跳过] {os.path.basename(raster_path)}: {e}")
                finally:
                    if temp_target and arcpy.Exists(temp_target):
                        arcpy.management.Delete(temp_target)

        if export_csv and csv_records:
            csv_path = os.path.splitext(final_dbf_path)[0] + ".csv"
            with open(csv_path, "w", newline="", encoding="utf-8-sig") as f:
                writer = csv.writer(f)
                writer.writerow(["FILE_ID", actual_zone_field, val_field])
                writer.writerows(csv_records)
            print(f"[完成] 同步导出 CSV 长表: {csv_path}")

        print(f"[完成] 汇总 DBF 长表已保存至: {final_dbf_path}\n" + "-" * 55)

    finally:
        arcpy.env.cellSize = prev_cell
        arcpy.env.snapRaster = prev_snap
        arcpy.CheckInExtension("Spatial")


if __name__ == "__main__":
    for shp_path, id_fld, out_name in ZONE_TASKS:
        run_batch_zonal_stats(
            in_tif_folder=IN_TIF_FOLDER,
            out_dbf_folder=OUT_DBF_FOLDER,
            zone_shp=shp_path,
            zone_field=id_fld,
            out_dbf_name=out_name,
            stats_type=STATS_TYPE,
            use_in_memory=USE_IN_MEMORY,
            temp_folder=TEMP_WORKSPACE,
            oversample_ratio=OVERSAMPLE_RATIO,
            null_fill=NULL_FILL_VALUE,
            export_csv=EXPORT_CSV_COPY,
        )
