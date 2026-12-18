#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
================================================================================
Script Name   : multiband_split_by_name_or_year.py
Category      : 02_raster_remote_sensing (栅格与气象遥感预处理)
Universality  : ★★★ 100% 通用级 (模式开关封装版)
Summary       : 多波段 GeoTIFF 拆分工具合集，通过顶部 `SPLIT_MODE` 一键切换：
                - 模式 "BY_YEAR"     : 针对无语义波段名（Band_1, Band_2...）的多波段栅格，
                                       按“起始年份 + 固定步长”顺序重命名拆分为单波段 TIF；
                - 模式 "BY_BANDNAME" : 递归扫描目录下所有多波段 TIF，读取内部真实波段名称
                                       自动建立分类子文件夹并导出单波段 TIF。
Dependencies  : ArcGIS Pro Python 3.x (arcpy)
Input         : 单幅多波段 GeoTIFF 文件 (BY_YEAR) 或 影像根目录 (BY_BANDNAME)
Output        : 拆分后的单波段 GeoTIFF 序列
================================================================================
"""

import os
from pathlib import Path
import arcpy

# ==================== 【用户参数配置区】（修改此处即可直接复用） ====================
SPLIT_MODE     = "BY_YEAR"                            # 可选: "BY_YEAR" (按起始年+步长) 或 "BY_BANDNAME" (按内部真实波段名归类)

# --- 模式 "BY_YEAR" 参数 ---
INPUT_RASTER   = r"./data/input/multiband_stack.tif"  # 待拆分的单幅多波段 TIF 路径
OUTPUT_FOLDER  = r"./data/output/split_by_year"       # 输出单波段文件夹
START_YEAR     = 2000                                 # 第 1 波段对应的起始年份/期次
YEAR_STEP      = 1                                    # 波段年份步长 (如逐年为 1，每 5 年一期为 5)
OUTPUT_PREFIX  = "Raster_"                            # 输出文件名前缀 (生成如 Raster_2000.tif)

# --- 模式 "BY_BANDNAME" 参数 ---
IN_ROOT_DIR    = r"./data/input/multiband_folder"     # 待递归扫描的多波段 TIF 根目录
OUT_ROOT_DIR   = r"./data/output/split_by_bandname"   # 按波段名自动建子目录的输出根目录
# ====================================================================================


def split_multiband_by_year(input_raster: str, output_folder: str, start_year: int, step: int, prefix: str):
    """模式 A：按起始年份与固定步长顺序拆分多波段 TIF 为单波段序列。"""
    if not arcpy.Exists(input_raster):
        raise FileNotFoundError(f"未找到输入多波段栅格: {input_raster}")
    os.makedirs(output_folder, exist_ok=True)

    desc = arcpy.Describe(input_raster)
    band_count = int(desc.bandCount)
    print(f"[BY_YEAR] 检测到波段总数: {band_count} | 起始年份: {start_year} | 步长: {step}")

    for i in range(1, band_count + 1):
        current_year = start_year + (i - 1) * step
        out_name = f"{prefix}{current_year}.tif"
        out_path = os.path.join(output_folder, out_name)
        temp_layer = f"tmp_band_lyr_{i}"
        try:
            arcpy.management.MakeRasterLayer(input_raster, temp_layer, band_index=i)
            arcpy.management.CopyRaster(temp_layer, out_path)
            print(f"  [{i}/{band_count}] 已导出: {out_name}")
        except Exception as e:
            print(f"  [失败] 波段 {i} (年份 {current_year}): {e}")
        finally:
            if arcpy.Exists(temp_layer):
                arcpy.management.Delete(temp_layer)

    print("[BY_YEAR] 所有波段拆分完成！")


def split_multiband_by_bandname(in_folder: str, out_root: str):
    """模式 B：递归扫描目录并按栅格内部真实波段名分类导出单波段 TIF。"""
    os.makedirs(out_root, exist_ok=True)
    walk_files = []
    for root, _, files in os.walk(in_folder):
        walk_files.extend(os.path.join(root, f) for f in files if f.lower().endswith(".tif"))

    print(f"[BY_BANDNAME] 共扫描到 {len(walk_files)} 个 TIF 文件，正在筛选多波段影像...")
    for tif in walk_files:
        try:
            band_cnt = int(arcpy.management.GetRasterProperties(tif, "BANDCOUNT").getOutput(0))
        except Exception:
            continue
        if band_cnt <= 1:
            continue

        desc = arcpy.Describe(tif)
        band_children = [b for b in desc.children if getattr(b, "datasetType", "") == "RasterBand"]
        for b_child in band_children:
            bp = b_child.catalogPath if hasattr(b_child, "catalogPath") else os.path.join(tif, b_child.name)
            safe_bname = arcpy.ValidateTableName(b_child.name, out_root)
            out_dir = Path(out_root) / safe_bname
            out_dir.mkdir(parents=True, exist_ok=True)

            out_file = f"{Path(tif).stem}_{safe_bname}.tif"
            out_path = str(out_dir / out_file)
            try:
                arcpy.management.CopyRaster(bp, out_path, format="TIFF")
                print(f"  [成功] {out_path}")
            except Exception as e:
                print(f"  [失败] {bp} -> {e}")

    print("[BY_BANDNAME] 全部递归拆分任务处理完毕！")


if __name__ == "__main__":
    arcpy.env.overwriteOutput = True
    arcpy.env.addOutputsToMap = False

    mode = SPLIT_MODE.strip().upper()
    if mode == "BY_YEAR":
        split_multiband_by_year(INPUT_RASTER, OUTPUT_FOLDER, START_YEAR, YEAR_STEP, OUTPUT_PREFIX)
    elif mode == "BY_BANDNAME":
        split_multiband_by_bandname(IN_ROOT_DIR, OUT_ROOT_DIR)
    else:
        raise ValueError(f"未知的 SPLIT_MODE: {SPLIT_MODE}，请选择 'BY_YEAR' 或 'BY_BANDNAME'")
