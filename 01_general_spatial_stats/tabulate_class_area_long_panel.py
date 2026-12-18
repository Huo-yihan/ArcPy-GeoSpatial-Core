#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
================================================================================
Script Name   : tabulate_class_area_long_panel.py
Category      : 01_general_spatial_stats (通用空间统计与面板提取)
Universality  : ★★★ 100% 通用级 (开箱即用)
Summary       : 分类栅格（如 CLCD/CNLUCC/GLC 土地利用、植被类型）批量面积制表工具。
                自动检测地理/投影坐标系并转换至等面积投影（默认 Asia North Albers 102025），
                调用 TabulateArea 计算各区划内各地类面积，自动将宽表转换为仅保留非零类别的
                长面板表（同时输出平方米 AREA_M2 与平方千米 AREA_KM2），结束后自动清理临时投影文件。
Dependencies  : ArcGIS Pro Python 3.x (arcpy, Spatial Analyst)
Input         : 多期分类栅格 TIF 文件夹 + 多边形区划/渔网 Shapefile
Output        : 分类面积长面板汇总表 (.dbf 及可选 .csv)，含 [FILE_ID, ZoneID, CLASS_VAL, AREA_M2, AREA_KM2]
================================================================================
"""

import os
import re
import csv
import shutil
import arcpy
from arcpy.sa import TabulateArea, Raster, Int

# ==================== 【用户参数配置区】（修改此处即可直接复用） ====================
IN_TIF_FOLDER        = r"./data/input/classified_rasters"     # 多期分类栅格文件夹
OUT_DBF_FOLDER       = r"./data/output/class_area_panel"      # 汇总表输出文件夹
IN_ZONE_DATA         = r"./data/input/fishnet.shp"            # 统计区划面要素 (必须为 Polygon)
ZONE_FIELD           = "number"                               # 区划唯一标识字段名
FINAL_SUMMARY_NAME   = "class_area_long_summary.dbf"          # 最终长面板汇总表名
KEEP_YEARLY_WIDE_DBF = False                                  # 是否保留每期中间生成的宽表 DBF
EXPORT_CSV_COPY      = True                                   # 是否同步导出 UTF-8-SIG .csv 长表

# 目标等面积投影 WKID (当矢量与栅格均为经纬度地理坐标系时强制启用；默认 102025 = Asia_North_Albers_Equal_Area_Conic)
DEFAULT_TARGET_WKID  = 102025
OVERSAMPLE_DIVISOR   = 5.0                                    # 面积制表像元细分倍率 (如 5.0 表示 1/5 像元，设为 1.0 则保持原像元)

# 时间标签提取规则（默认正则匹配 4~8 位数字年份/日期；若设 TIME_SLICE=(-12, -8) 则强制切片）
TIME_REGEX           = r"((?:19|20)\d{2}(?:\d{2,4})?)"
TIME_SLICE           = None
# ====================================================================================


def extract_time_tag(filename: str) -> str:
    """从分类栅格文件名中提取年份或期次标识。"""
    base_name = os.path.splitext(filename)[0]
    if TIME_SLICE is not None:
        return base_name[TIME_SLICE[0]:TIME_SLICE[1]]
    m = re.search(TIME_REGEX, base_name)
    return m.group(1) if m else base_name[:20]


def get_valid_target_sr(zone_path: str, sample_raster_path: str, fallback_wkid: int):
    """检查空间参考，确保面积制表在以米为单位的投影坐标系下执行。"""
    zone_sr = arcpy.Describe(zone_path).spatialReference
    ras_sr  = arcpy.Describe(sample_raster_path).spatialReference
    print(f"矢量当前坐标系: {zone_sr.name} ({zone_sr.type})")
    print(f"栅格当前坐标系: {ras_sr.name} ({ras_sr.type})")

    if ras_sr.type == "Projected":
        print(f"--> 采用栅格投影坐标系作为基准: {ras_sr.name}")
        return ras_sr
    elif zone_sr.type == "Projected":
        print(f"--> 栅格为地理坐标系，采用矢量投影坐标系作为基准: {zone_sr.name}")
        return zone_sr
    else:
        target_sr = arcpy.SpatialReference(fallback_wkid)
        print(f"--> 两者均为地理坐标系，自动转换至等面积投影: {target_sr.name} (WKID:{fallback_wkid})")
        return target_sr


def main():
    os.makedirs(OUT_DBF_FOLDER, exist_ok=True)
    temp_proj_folder = os.path.join(OUT_DBF_FOLDER, "_temp_proj_tabulate")
    os.makedirs(temp_proj_folder, exist_ok=True)

    prev_cell = arcpy.env.cellSize
    prev_snap = arcpy.env.snapRaster
    arcpy.env.overwriteOutput = True
    arcpy.env.addOutputsToMap = False

    if arcpy.CheckExtension("Spatial") == "Available":
        arcpy.CheckOutExtension("Spatial")
    else:
        raise RuntimeError("Spatial Analyst 扩展模块未授权或不可用。")

    try:
        raster_files = sorted([f for f in os.listdir(IN_TIF_FOLDER) if f.lower().endswith(".tif")])
        if not raster_files:
            raise FileNotFoundError(f"在目录 {IN_TIF_FOLDER} 中未找到任何 .tif 文件！")

        wide_dir = OUT_DBF_FOLDER if KEEP_YEARLY_WIDE_DBF else temp_proj_folder
        task_array = []
        for fname in raster_files:
            tif_path = os.path.join(IN_TIF_FOLDER, fname)
            base_name = os.path.splitext(fname)[0]
            dbf_path = os.path.join(wide_dir, f"wide_{base_name[:20]}.dbf")
            year_id = extract_time_tag(fname)
            task_array.append((tif_path, dbf_path, year_id))

        print(f"已加载 {len(task_array)} 个分类栅格任务 | 示例标识: {task_array[0][2]}")

        target_sr = get_valid_target_sr(IN_ZONE_DATA, task_array[0][0], DEFAULT_TARGET_WKID)
        zone_sr = arcpy.Describe(IN_ZONE_DATA).spatialReference
        if zone_sr.name != target_sr.name:
            work_zone_data = os.path.join(temp_proj_folder, "zone_projected.shp")
            print("正在重投影区划矢量面至目标等积坐标系...")
            arcpy.management.Project(IN_ZONE_DATA, work_zone_data, target_sr)
        else:
            work_zone_data = IN_ZONE_DATA

        if arcpy.Describe(work_zone_data).shapeType != "Polygon":
            raise ValueError("面积制表（TabulateArea）要求输入区划矢量必须为面要素（Polygon）！")

        z_fields = [f for f in arcpy.ListFields(work_zone_data) if f.name.lower() == ZONE_FIELD.lower()]
        if not z_fields:
            raise ValueError(f"在区划矢量中未找到唯一标识字段: {ZONE_FIELD}")
        zone_field_obj = z_fields[0]
        actual_zone_field = zone_field_obj.name

        summary_array = []
        for idx, (tif_path, out_dbf, year_id) in enumerate(task_array, start=1):
            fname = os.path.basename(tif_path)
            proj_tmp_raster = None
            try:
                curr_ras_sr = arcpy.Describe(tif_path).spatialReference
                if curr_ras_sr.name != target_sr.name:
                    proj_tmp_raster = os.path.join(temp_proj_folder, f"proj_{idx}_{fname}")
                    # 分类离散栅格必须采用 NEAREST 最邻近重采样以防篡改类别编码
                    arcpy.management.ProjectRaster(tif_path, proj_tmp_raster, target_sr, "NEAREST")
                    work_raster = proj_tmp_raster
                else:
                    work_raster = tif_path

                is_int = int(arcpy.management.GetRasterProperties(work_raster, "VALUETYPE").getOutput(0))
                if is_int >= 9:
                    print(f"  [提示] {fname} 为浮点型栅格，自动取整后执行 TabulateArea...")
                    ras_obj = Int(Raster(work_raster))
                else:
                    ras_obj = Raster(work_raster)

                cell_size_val = float(arcpy.management.GetRasterProperties(work_raster, "CELLSIZEX").getOutput(0))
                arcpy.env.cellSize = cell_size_val / OVERSAMPLE_DIVISOR if (OVERSAMPLE_DIVISOR and OVERSAMPLE_DIVISOR > 0) else cell_size_val
                arcpy.env.snapRaster = work_raster

                TabulateArea(work_zone_data, actual_zone_field, ras_obj, "VALUE", out_dbf, arcpy.env.cellSize)

                dbf_fields = [f.name for f in arcpy.ListFields(out_dbf)]
                value_fields = [f for f in dbf_fields if f.upper().startswith("VALUE_")]
                read_fields = [actual_zone_field] + value_fields

                with arcpy.da.SearchCursor(out_dbf, read_fields) as s_cursor:
                    for row in s_cursor:
                        zone_val = row[0]
                        for v_idx, v_field in enumerate(value_fields):
                            area_m2 = row[v_idx + 1]
                            if area_m2 and area_m2 > 0:
                                class_val = v_field.split("_", 1)[-1]
                                area_km2 = area_m2 / 1e6
                                summary_array.append((year_id, zone_val, class_val, float(area_m2), float(area_km2)))

                print(f"  [{idx}/{len(task_array)}] 已完成面积制表: {fname} (标识: {year_id})")
                del ras_obj

            finally:
                if proj_tmp_raster and arcpy.Exists(proj_tmp_raster):
                    arcpy.management.Delete(proj_tmp_raster)
                if (not KEEP_YEARLY_WIDE_DBF) and arcpy.Exists(out_dbf):
                    arcpy.management.Delete(out_dbf)

        # 批量写出最终长面板汇总 DBF
        final_dbf_path = os.path.join(OUT_DBF_FOLDER, FINAL_SUMMARY_NAME)
        if arcpy.Exists(final_dbf_path):
            arcpy.management.Delete(final_dbf_path)
        arcpy.management.CreateTable(OUT_DBF_FOLDER, FINAL_SUMMARY_NAME)

        zone_type_map = {"String": "TEXT", "Integer": "LONG", "SmallInteger": "SHORT", "Double": "DOUBLE", "Single": "FLOAT"}
        z_type = zone_type_map.get(zone_field_obj.type, "TEXT")

        arcpy.management.AddField(final_dbf_path, "FILE_ID", "TEXT", field_length=30)
        if z_type == "TEXT":
            arcpy.management.AddField(final_dbf_path, actual_zone_field, "TEXT", field_length=max(zone_field_obj.length, 30))
        else:
            arcpy.management.AddField(final_dbf_path, actual_zone_field, z_type)
        arcpy.management.AddField(final_dbf_path, "CLASS_VAL", "TEXT", field_length=20)
        arcpy.management.AddField(final_dbf_path, "AREA_M2", "DOUBLE")
        arcpy.management.AddField(final_dbf_path, "AREA_KM2", "DOUBLE")

        with arcpy.da.InsertCursor(final_dbf_path, ["FILE_ID", actual_zone_field, "CLASS_VAL", "AREA_M2", "AREA_KM2"]) as ins_cursor:
            for record in summary_array:
                ins_cursor.insertRow(record)

        if EXPORT_CSV_COPY and summary_array:
            csv_path = os.path.splitext(final_dbf_path)[0] + ".csv"
            with open(csv_path, "w", newline="", encoding="utf-8-sig") as f:
                writer = csv.writer(f)
                writer.writerow(["FILE_ID", actual_zone_field, "CLASS_VAL", "AREA_M2", "AREA_KM2"])
                writer.writerows(summary_array)
            print(f"同步导出 CSV 长面板: {csv_path}")

        print(f"\n全部统计完成！共汇总 {len(summary_array):,} 条非零面积记录 -> {final_dbf_path}")

    finally:
        arcpy.env.cellSize = prev_cell
        arcpy.env.snapRaster = prev_snap
        arcpy.CheckInExtension("Spatial")
        shutil.rmtree(temp_proj_folder, ignore_errors=True)


if __name__ == "__main__":
    main()
