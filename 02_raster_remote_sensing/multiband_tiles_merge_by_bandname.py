#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
================================================================================
Script Name   : multiband_tiles_merge_by_bandname.py
Category      : 02_raster_remote_sensing (栅格与气象遥感预处理)
Universality  : ★★★ 100% 通用级 (开箱即用)
Summary       : Google Earth Engine (GEE) 大尺度研究区分块导出的多个多波段堆栈 GeoTIFF
                （如 Stack_tile1.tif, Stack_tile2.tif...）自动无缝拼接工具。
                自动扫描指定文件夹或文件列表中所有分块的内部真实波段名 (`catalogPath`)，
                将同名波段自动配对并通过 `CellStatistics(..., "MEAN", "DATA")` 忽略 NaN 边界，
                无缝合并为研究区完整的逐期单波段 GeoTIFF。
Dependencies  : ArcGIS Pro Python 3.x (arcpy, Spatial Analyst)
Input         : GEE 分块导出的多波段 GeoTIFF 所在目录（或显式路径列表）
Output        : 按波段名无缝拼接后的单波段 GeoTIFF 序列
================================================================================
"""

import os
import glob
import arcpy

# ==================== 【用户参数配置区】（修改此处即可直接复用） ====================
# 方式 1：按目录+通配符自动发现所有分块 TIF（推荐）
INPUT_TILES_DIR   = r"./data/input/gee_tiles"
TILE_GLOB_PATTERN = "*.tif"

# 方式 2：若仅需合并特定几幅文件，可在此填入路径列表；留空 [] 则启用上方方式 1
EXPLICIT_RASTER_PATHS = []

OUTPUT_FOLDER     = r"./data/output/merged_bands"
OUTPUT_PREFIX     = "Merged_"                   # 输出单波段文件名前缀
OVERLAP_STAT_TYPE = "MEAN"                      # 重叠区合并策略: "MEAN" (均值过渡), "MAXIMUM", "FIRST"
SKIP_EXISTING     = True                        # True: 已合成波段自动跳过 (支持断点续传)
# ====================================================================================


def main():
    os.makedirs(OUTPUT_FOLDER, exist_ok=True)
    prev_ext = arcpy.env.extent
    arcpy.env.overwriteOutput = True
    arcpy.env.addOutputsToMap = False
    arcpy.env.extent = "MAXOF"

    if arcpy.CheckExtension("Spatial") == "Available":
        arcpy.CheckOutExtension("Spatial")
    else:
        raise RuntimeError("Spatial Analyst 扩展模块未授权或不可用。")

    try:
        raster_paths = list(EXPLICIT_RASTER_PATHS) if EXPLICIT_RASTER_PATHS else sorted(
            glob.glob(os.path.join(INPUT_TILES_DIR, TILE_GLOB_PATTERN))
        )
        if not raster_paths:
            raise FileNotFoundError(f"未找到待拼接的多波段分块 TIF，请检查路径: {INPUT_TILES_DIR}")

        print(f"正在扫描 {len(raster_paths)} 个分块堆栈影像的内部波段编目...")
        all_bands_data = {}
        for p in raster_paths:
            desc = arcpy.Describe(p)
            for child in desc.children:
                all_bands_data.setdefault(child.name, []).append(child.catalogPath)

        sorted_band_names = sorted(all_bands_data.keys())
        total = len(sorted_band_names)
        print(f"共识别出 {total} 个唯一波段名，开始逐波段无缝镶嵌...")

        for i, b_name in enumerate(sorted_band_names, start=1):
            out_path = os.path.join(OUTPUT_FOLDER, f"{OUTPUT_PREFIX}{b_name}.tif")
            if SKIP_EXISTING and os.path.exists(out_path):
                continue

            print(f"  [{i}/{total}] 正在合成波段: {b_name} (分块数: {len(all_bands_data[b_name])})")
            try:
                raster_objs = [arcpy.Raster(path) for path in all_bands_data[b_name]]
                combined = arcpy.sa.CellStatistics(raster_objs, OVERLAP_STAT_TYPE, "DATA")
                combined.save(out_path)
                del combined, raster_objs
            except Exception as e:
                print(f"  [失败] 波段 {b_name}: {e}")

        print(f"\n全部波段分块合并完成！输出目录: {OUTPUT_FOLDER}")

    finally:
        arcpy.env.extent = prev_ext
        arcpy.CheckInExtension("Spatial")


if __name__ == "__main__":
    main()
