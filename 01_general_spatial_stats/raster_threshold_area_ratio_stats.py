#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
================================================================================
Script Name   : raster_threshold_area_ratio_stats.py
Category      : 01_general_spatial_stats (通用空间统计与面板提取)
Universality  : ★★★ 100% 通用级 (已完成文件匹配、比较运算符与投影/球面面积自适应泛化)
Summary       : 掩膜区内连续栅格阈值达标面积与占比极速统计工具（如 >=400mm 半湿润区面积、
                >35°C 高温暴露面积、<=0.2 干旱区占比等）。
                - 自动识别坐标系：投影坐标系直接按精确米制分辨率算 km²；地理坐标系自动按
                  研究区中心纬度余弦执行球面像元面积校正；
                - 【泛化改进】已将原硬编码的 `pre_*.tif`、`>= 400` 与 `Area_GE_400` 全部升级为
                  顶部可配置参数（FILE_PREFIX / COMPARE_OP / THRESHOLD），支持 `>=`, `>`, `<=`, `<` 四种比较。
Dependencies  : ArcGIS Pro Python 3.x (arcpy, Spatial Analyst, numpy)
Input         : 时序连续栅格 TIF 文件夹 + 研究区掩膜 Shapefile + 阈值与比较符号
Output        : 逐期达标面积、未达标面积、总面积与达标百分比统计表 (.csv)
================================================================================
"""

import os
import re
import csv
import operator
import numpy as np
import arcpy
from arcpy.sa import ExtractByMask

# ==================== 【用户参数配置区】（修改此处即可直接复用） ====================
TIF_FOLDER     = r"./data/input/climate_rasters"              # 待统计的连续栅格文件夹
MASK_SHP_PATH  = r"./data/input/study_area_mask.shp"          # 研究区掩膜矢量 (若设为 None 则统计整幅栅格有效区)
OUTPUT_CSV     = r"./data/output/threshold_area_stats.csv"    # 输出统计 CSV 路径

FILE_PREFIX    = ""                                           # 文件名前缀过滤 (如 "pre_"；设为空字符串 "" 则匹配全部 .tif)
FILE_EXT       = ".tif"                                       # 栅格扩展名
TIME_REGEX     = r"((?:19|20)\d{2}(?:\d{2,4})?)"              # 从文件名提取年份/期次的正则表达式

THRESHOLD      = 400.0                                        # 判定阈值 (如 400.0 mm, 0.5 NDVI, 35.0 °C)
COMPARE_OP     = ">="                                         # 比较运算符: 支持 ">=", ">", "<=", "<"
NODATA_SENTINEL = -999999.0                                   # NumPy 转换时的临时 NoData 占位值 (避开正常数据范围即可)
# ====================================================================================

OP_MAP = {
    ">=": (operator.ge, "GE"),
    ">":  (operator.gt, "GT"),
    "<=": (operator.le, "LE"),
    "<":  (operator.lt, "LT"),
}


def extract_time_tag(filename: str, prefix: str) -> str:
    """优先使用正则提取年份/期次标签，回退为剥离前缀与扩展名后的文件名。"""
    m = re.search(TIME_REGEX, filename)
    if m:
        return m.group(1)
    stem = os.path.splitext(filename)[0]
    return stem[len(prefix):] if (prefix and stem.startswith(prefix)) else stem


def compute_pixel_area_km2(raster_desc) -> float:
    """自适应计算单个像元面积 (km²)：投影坐标系用线性单位换算，地理坐标系用中心纬度余弦球面校正。"""
    sr = raster_desc.spatialReference
    cell_w = float(raster_desc.meanCellWidth)
    cell_h = float(raster_desc.meanCellHeight)

    if sr is not None and sr.type == "Projected":
        meters_per_unit = float(getattr(sr, "metersPerUnit", 1.0) or 1.0)
        return (cell_w * meters_per_unit) * (cell_h * meters_per_unit) / 1e6

    extent = raster_desc.extent
    center_lat = (extent.YMin + extent.YMax) / 2.0
    km_per_deg_lat = 111.32
    km_per_deg_lon = 111.32 * np.cos(np.radians(center_lat))
    return (cell_w * km_per_deg_lon) * (cell_h * km_per_deg_lat)


def main():
    if COMPARE_OP not in OP_MAP:
        raise ValueError(f"不支持的比较运算符: {COMPARE_OP}，请选择 '>=' , '>' , '<=' 或 '<'")
    op_func, op_label = OP_MAP[COMPARE_OP]
    thresh_tag = str(int(THRESHOLD)) if float(THRESHOLD).is_integer() else str(THRESHOLD).replace(".", "p")

    col_pass_area = f"Area_{op_label}_{thresh_tag}_km2"
    col_fail_area = f"Area_Complement_km2"
    col_total_area = "Total_Valid_Area_km2"
    col_pct = f"Ratio_{op_label}_{thresh_tag}_Pct"

    os.makedirs(os.path.dirname(os.path.abspath(OUTPUT_CSV)), exist_ok=True)
    arcpy.env.overwriteOutput = True

    if arcpy.CheckExtension("Spatial") == "Available":
        arcpy.CheckOutExtension("Spatial")
    else:
        raise RuntimeError("Spatial Analyst 扩展模块未授权或不可用。")

    try:
        tif_files = sorted([
            f for f in os.listdir(TIF_FOLDER)
            if f.lower().endswith(FILE_EXT.lower()) and (not FILE_PREFIX or f.startswith(FILE_PREFIX))
        ])
        print(f"共找到 {len(tif_files)} 幅匹配栅格 | 判定条件: 像元值 {COMPARE_OP} {THRESHOLD}")

        results = []
        for tif_file in tif_files:
            period_tag = extract_time_tag(tif_file, FILE_PREFIX)
            tif_path = os.path.join(TIF_FOLDER, tif_file)

            try:
                target_ras = ExtractByMask(tif_path, MASK_SHP_PATH) if (MASK_SHP_PATH and arcpy.Exists(MASK_SHP_PATH)) else arcpy.Raster(tif_path)
                arr = arcpy.RasterToNumPyArray(target_ras, nodata_to_value=NODATA_SENTINEL)

                valid_mask = np.isfinite(arr) & (arr != NODATA_SENTINEL)
                pass_mask  = op_func(arr, THRESHOLD) & valid_mask

                pass_count  = int(np.sum(pass_mask))
                total_count = int(np.sum(valid_mask))
                fail_count  = total_count - pass_count

                cell_area_km2 = compute_pixel_area_km2(arcpy.Describe(target_ras))
                pass_area  = pass_count * cell_area_km2
                fail_area  = fail_count * cell_area_km2
                total_area = total_count * cell_area_km2
                pct = (pass_area / total_area * 100.0) if total_area > 0 else 0.0

                results.append({
                    "Period": period_tag,
                    col_pass_area: round(pass_area, 4),
                    col_fail_area: round(fail_area, 4),
                    col_total_area: round(total_area, 4),
                    col_pct: round(pct, 4),
                    "Valid_Cell_Count": total_count,
                })
                print(f"  [{period_tag}] 达标面积: {pass_area:,.2f} km² | 占比: {pct:.2f}%")
                del target_ras, arr

            except Exception as e:
                print(f"  [失败] {tif_file}: {e}")

        if results:
            with open(OUTPUT_CSV, "w", newline="", encoding="utf-8-sig") as f:
                writer = csv.DictWriter(f, fieldnames=list(results[0].keys()))
                writer.writeheader()
                writer.writerows(results)
            print(f"\n统计完成！结果已保存至: {OUTPUT_CSV}")

    finally:
        arcpy.CheckInExtension("Spatial")


if __name__ == "__main__":
    main()
