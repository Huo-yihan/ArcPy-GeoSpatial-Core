#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
================================================================================
Script Name   : zonal_stats_with_resampling.py
Category      : 01_general_spatial_stats (通用空间统计与面板提取)
Universality  : ★★★ 100% 通用级 (已完成正则提取泛化升级)
Summary       : 粗分辨率栅格动态重采样后分区统计工具。当气象/再分析栅格像元远大于目标格网
                或县域时，在循环内先按双线性(BILINEAR)/最邻近(NEAREST)重采样至精细分辨率，
                再执行分区统计(面)或多值提取(点)，每期跑完立即销毁临时栅格释放磁盘。
                【泛化改进】已将原固定索引切片 [22:29] 升级为与主模板一致的正则表达式自动提取，
                同时保留 TIME_SLICE 兼容特殊命名文件。
Dependencies  : ArcGIS Pro Python 3.x (arcpy, Spatial Analyst)
Input         : 粗分辨率时序 GeoTIFF 文件夹 + 精细区划面/点 Shapefile
Output        : 长面板汇总 DBF 表 (及可选 CSV 副本)
================================================================================
"""

import os
import re
import csv
import arcpy
from arcpy.sa import ZonalStatisticsAsTable, ExtractMultiValuesToPoints, Resample

# ==================== 【用户参数配置区】（修改此处即可直接复用） ====================
IN_TIF_FOLDER      = r"./data/input/coarse_rasters"          # 输入粗分辨率 TIF 文件夹
OUT_DBF_FOLDER     = r"./data/output/resampled_zonal"        # 输出目录
TEMP_FOLDER        = r"./data/scratch/temp_resample"         # 临时重采样缓存目录 (建议放在非C盘)
IN_ZONE_DATA       = r"./data/input/fishnet05km.shp"         # 目标精细区划面或采样点 Shapefile
ZONE_FIELD         = "number"                                # 唯一标识字段名
STATS_TYPE         = "MEAN"                                  # 统计类型: MEAN, SUM, MAXIMUM, MINIMUM, STD
FINAL_SUMMARY_NAME = "zonal_resampled_long_panel.dbf"        # 输出汇总 DBF 文件名
EXPORT_CSV_COPY    = True                                    # 是否同步导出 UTF-8-SIG .csv 文件

# 重采样参数（单位须与输入栅格坐标系单位一致：地理坐标系为度，投影坐标系为米）
TARGET_CELL_SIZE   = 0.01                                    # 目标重采样分辨率 (如 0.01° 或 1000m)
RESAMPLE_METHOD    = "BILINEAR"                              # 连续变量推荐 "BILINEAR" 或 "CUBIC"；分类数据必选 "NEAREST"

# 时间标签提取规则（默认正则自动提取 4~8 位日期/年份；若设 TIME_SLICE=(22, 30) 则按固定位置切片）
TIME_REGEX         = r"((?:19|20)\d{2}(?:\d{2,4})?)"
TIME_SLICE         = None                                    # 示例: (22, 30)；设为 None 时使用正则自动匹配
# ====================================================================================


def extract_time_tag(filename: str) -> str:
    """从栅格文件名中提取年份或日期标识。"""
    if TIME_SLICE is not None:
        return filename[TIME_SLICE[0]:TIME_SLICE[1]]
    m = re.search(TIME_REGEX, filename)
    return m.group(1) if m else os.path.splitext(filename)[0][:20]


def main():
    os.makedirs(OUT_DBF_FOLDER, exist_ok=True)
    os.makedirs(TEMP_FOLDER, exist_ok=True)

    prev_cell = arcpy.env.cellSize
    prev_snap = arcpy.env.snapRaster
    arcpy.env.workspace = IN_TIF_FOLDER
    arcpy.env.overwriteOutput = True
    arcpy.env.addOutputsToMap = False

    if arcpy.CheckExtension("Spatial") == "Available":
        arcpy.CheckOutExtension("Spatial")
    else:
        raise RuntimeError("Spatial Analyst 扩展模块未授权或不可用。")

    try:
        desc = arcpy.Describe(IN_ZONE_DATA)
        shape_type = desc.shapeType
        final_dbf_path = os.path.join(OUT_DBF_FOLDER, FINAL_SUMMARY_NAME)

        # 动态探测 ID 字段类型
        z_fields = [f for f in arcpy.ListFields(IN_ZONE_DATA) if f.name.lower() == ZONE_FIELD.lower()]
        if not z_fields:
            raise ValueError(f"在 {IN_ZONE_DATA} 中未找到唯一标识字段: {ZONE_FIELD}")
        z_fobj = z_fields[0]
        actual_zone_field = z_fobj.name
        is_str_id = (z_fobj.type == "String")

        raster_files = sorted([f for f in os.listdir(IN_TIF_FOLDER) if f.lower().endswith(".tif")])
        if not raster_files:
            raise FileNotFoundError(f"在输入文件夹中未找到 .tif 影像：{IN_TIF_FOLDER}")

        task_list = [(os.path.join(IN_TIF_FOLDER, f), extract_time_tag(f)) for f in raster_files]
        print(f"任务初始化完成 | 待处理栅格: {len(task_list)} 幅 | 提取示例: {raster_files[0]} -> {task_list[0][1]}")

        # 预设重采样目标分辨率与捕捉对齐
        arcpy.env.cellSize = TARGET_CELL_SIZE
        arcpy.env.snapRaster = task_list[0][0]

        field_map = {"MEAN": "MEAN", "SUM": "SUM", "MAXIMUM": "MAX", "MINIMUM": "MIN", "STD": "STD", "MEDIAN": "MEDIAN"}
        val_field = field_map.get(STATS_TYPE.upper(), STATS_TYPE[:4].upper())

        if arcpy.Exists(final_dbf_path):
            arcpy.management.Delete(final_dbf_path)
        arcpy.management.CreateTable(OUT_DBF_FOLDER, FINAL_SUMMARY_NAME)
        arcpy.management.AddField(final_dbf_path, "FILE_ID", "TEXT", field_length=30)
        if is_str_id:
            arcpy.management.AddField(final_dbf_path, actual_zone_field, "TEXT", field_length=max(z_fobj.length, 30))
        else:
            arcpy.management.AddField(final_dbf_path, actual_zone_field, "LONG")
        arcpy.management.AddField(final_dbf_path, val_field, "DOUBLE")

        csv_records = []
        print("开始执行动态重采样与分区统计...")
        with arcpy.da.InsertCursor(final_dbf_path, ["FILE_ID", actual_zone_field, val_field]) as ins_cursor:
            for idx, (raster_path, time_label) in enumerate(task_list, start=1):
                temp_resampled_raster = os.path.join(TEMP_FOLDER, f"resamp_{idx}_{time_label}.tif")
                temp_mem = None
                try:
                    print(f"  [{idx}/{len(task_list)}] 重采样 {time_label} -> 分辨率 {TARGET_CELL_SIZE} ({RESAMPLE_METHOD})")
                    resampled_obj = Resample(raster_path, TARGET_CELL_SIZE, RESAMPLE_METHOD)
                    resampled_obj.save(temp_resampled_raster)
                    del resampled_obj

                    if shape_type == "Point":
                        temp_mem = os.path.join(TEMP_FOLDER, "temp_points.shp")
                        arcpy.management.CopyFeatures(IN_ZONE_DATA, temp_mem)
                        ExtractMultiValuesToPoints(temp_mem, [[temp_resampled_raster, "VAL_FLD"]], "NONE")
                        search_fields = [actual_zone_field, "VAL_FLD"]
                    else:
                        temp_mem = os.path.join(TEMP_FOLDER, "temp_table.dbf")
                        ZonalStatisticsAsTable(IN_ZONE_DATA, actual_zone_field, temp_resampled_raster, temp_mem, "DATA", STATS_TYPE)
                        fields = [f.name for f in arcpy.ListFields(temp_mem)]
                        actual_val_field = next(
                            (f for f in fields if f.upper() in [STATS_TYPE.upper(), val_field, "MIN", "MAX", "MEAN", "STD", "SUM"]),
                            val_field,
                        )
                        search_fields = [actual_zone_field, actual_val_field]

                    success_count = 0
                    with arcpy.da.SearchCursor(temp_mem, search_fields) as s_cursor:
                        for row in s_cursor:
                            if row[0] is not None and row[1] is not None:
                                try:
                                    clean_zone = str(row[0]) if is_str_id else int(row[0])
                                    clean_val = float(row[1])
                                    rec = (time_label, clean_zone, clean_val)
                                    ins_cursor.insertRow(rec)
                                    if EXPORT_CSV_COPY:
                                        csv_records.append(rec)
                                    success_count += 1
                                except (ValueError, TypeError):
                                    continue

                    print(f"    -> 成功写入: {time_label} (有效单元数: {success_count})")

                except Exception as e:
                    print(f"  [跳过] {os.path.basename(raster_path)}: {e}")
                finally:
                    for tmp_p in (temp_mem, temp_resampled_raster):
                        if tmp_p and arcpy.Exists(tmp_p):
                            try:
                                arcpy.management.Delete(tmp_p)
                            except Exception:
                                pass

        if EXPORT_CSV_COPY and csv_records:
            csv_path = os.path.splitext(final_dbf_path)[0] + ".csv"
            with open(csv_path, "w", newline="", encoding="utf-8-sig") as f:
                writer = csv.writer(f)
                writer.writerow(["FILE_ID", actual_zone_field, val_field])
                writer.writerows(csv_records)
            print(f"[完成] 同步导出 CSV 长表: {csv_path}")

        print("-" * 50)
        print(f"全流程完成！输出文件: {final_dbf_path}")

    finally:
        arcpy.env.cellSize = prev_cell
        arcpy.env.snapRaster = prev_snap
        arcpy.CheckInExtension("Spatial")


if __name__ == "__main__":
    main()
