#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
================================================================================
Script Name   : raster_nodata_conditional_mask_clean.py
Category      : 02_raster_remote_sensing (栅格与气象遥感预处理)
Universality  : ★★★ 100% 通用级 (已修正测试表达式 ras/1 为可配置 SCALE_DIVISOR 并封装三合一开关)
Summary       : 标准栅格清洗三件套，通过顶部 `CLEAN_MODE` 参数一键切换：
                - 模式 "A_TRIM_AND_SCALE" : 将指定异常值/背景值设为 NoData、按 `SCALE_DIVISOR` 缩放量纲，
                                            并按有效像元最小外接包络自动紧致裁剪；
                - 模式 "B_BINARY_RECLASS" : 批量条件二值化/重赋值（如像元值 > 阈值设为 1，其余设为 0 或保留原值）；
                - 模式 "C_STRICT_ALIGN"   : 以基准掩膜栅格（如研究区掩膜 == 1）强制对齐坐标系、捕捉像元、
                                            空间分辨率与处理范围，批量裁剪多期栅格确保像素级严格配准。
Dependencies  : ArcGIS Pro Python 3.x (arcpy, Spatial Analyst)
Input         : 待清洗的单波段 GeoTIFF 文件夹 (+ 模式 C 所需的参考基准栅格 TIF)
Output        : 清洗、二值化或空间严格配准后的 GeoTIFF 序列
================================================================================
"""

import os
import re
import arcpy
from arcpy.sa import Raster, SetNull, ExtractByMask, Con

# ==================== 【用户参数配置区】（修改此处即可直接复用） ====================
# 选择运行的清洗工具: "A_TRIM_AND_SCALE" | "B_BINARY_RECLASS" | "C_STRICT_ALIGN"
CLEAN_MODE          = "A_TRIM_AND_SCALE"

IN_FOLDER           = r"./data/input/raw_rasters"            # 待处理 TIF 文件夹
OUT_FOLDER          = r"./data/output/cleaned_rasters"       # 输出清洗后 TIF 文件夹

# --- [模式 A: 无效值剔除 + 量纲缩放 + 有效范围自适应紧致裁剪] 参数 ---
NODATA_TO_REMOVE    = -32768                                 # 待剔除为 NoData 的原始异常值 (如 -32768 或 0)
SCALE_DIVISOR       = 10.0                                   # 量纲缩放除数 (如原数据放大10倍填 10.0；不缩放填 1.0)
TRIM_TO_VALID_BBOX  = True                                   # True: 自动紧致裁剪掉四周全 NoData 空白边框

# --- [模式 B: 批量条件判断重赋值 / 二值化] 参数 ---
COND_THRESHOLD      = 0.0                                    # 条件判断阈值 (默认判定 Raster > COND_THRESHOLD)
TRUE_ASSIGN_VAL     = 1                                      # 满足条件时赋予的新值 (如 1)
FALSE_KEEP_ORIGINAL = True                                   # True: 不满足条件时保持原像元值; False: 赋予下方 FALSE_ASSIGN_VAL
FALSE_ASSIGN_VAL    = 0                                      # 当 FALSE_KEEP_ORIGINAL=False 时赋予的值 (如 0)
RENAME_BY_YEAR_REGEX = False                                 # True: 自动提取文件名中的 4~8 位日期重命名输出; False: 保持原文件名

# --- [模式 C: 基于参考基准掩膜栅格严格对齐投影/捕捉/分辨率/范围] 参数 ---
REFERENCE_MASK_TIF  = r"./data/input/reference_study_mask.tif" # 基准掩膜栅格 (所有输出将与其像素 100% 严格对齐)
MASK_ACTIVE_VALUE   = 1                                      # 基准栅格中代表有效研究区的像元值 (若设为 None 则保留基准栅格所有非空区)
# ====================================================================================


def run_tool_a_trim_and_scale(in_folder: str, out_folder: str):
    """工具 A：剔除指定无效值、执行量纲除法缩放，并按有效像元紧致裁剪外框。"""
    os.makedirs(out_folder, exist_ok=True)
    arcpy.env.workspace = in_folder
    tifs = arcpy.ListRasters("*", "TIF") or []
    print(f"[模式 A] 共发现 {len(tifs)} 幅 TIF | 剔除值: {NODATA_TO_REMOVE} | 缩放除数: {SCALE_DIVISOR}")

    for tif in tifs:
        in_path = os.path.join(in_folder, tif)
        out_path = os.path.join(out_folder, tif)
        try:
            raw_ras = Raster(in_path)
            clean_ras = SetNull(raw_ras == NODATA_TO_REMOVE, raw_ras) if NODATA_TO_REMOVE is not None else raw_ras
            scaled_ras = clean_ras / float(SCALE_DIVISOR) if float(SCALE_DIVISOR) != 1.0 else clean_ras
            final_ras = ExtractByMask(scaled_ras, scaled_ras) if TRIM_TO_VALID_BBOX else scaled_ras
            final_ras.save(out_path)
            print(f"  [完成] {out_path}")
            del raw_ras, clean_ras, scaled_ras, final_ras
        except Exception as e:
            print(f"  [失败] {tif}: {e}")


def run_tool_b_binary_reclass(in_folder: str, out_folder: str):
    """工具 B：批量条件判断二值化或阈值重赋值。"""
    os.makedirs(out_folder, exist_ok=True)
    arcpy.env.workspace = in_folder
    tifs = arcpy.ListRasters("*", "TIF") or []
    print(f"[模式 B] 共发现 {len(tifs)} 幅 TIF | 条件: > {COND_THRESHOLD} -> {TRUE_ASSIGN_VAL}")

    for tif in tifs:
        out_name = tif
        if RENAME_BY_YEAR_REGEX:
            m = re.search(r"((?:19|20)\d{2}(?:\d{2,4})?)", tif)
            if m:
                out_name = f"{m.group(1)}.tif"
        out_path = os.path.join(out_folder, out_name)

        try:
            in_ras = Raster(os.path.join(in_folder, tif))
            out_ras = Con(in_ras > COND_THRESHOLD, TRUE_ASSIGN_VAL, in_ras if FALSE_KEEP_ORIGINAL else FALSE_ASSIGN_VAL)
            out_ras.save(out_path)
            print(f"  [完成] {out_path}")
            del in_ras, out_ras
        except Exception as e:
            print(f"  [失败] {tif}: {e}")


def run_tool_c_strict_align(in_folder: str, out_folder: str, ref_mask_path: str):
    """工具 C：以参考基准栅格强制统一投影、像元捕捉、分辨率与范围批量掩膜裁剪。"""
    if not arcpy.Exists(ref_mask_path):
        raise FileNotFoundError(f"未找到参考基准掩膜栅格: {ref_mask_path}")
    os.makedirs(out_folder, exist_ok=True)

    prev_sr   = arcpy.env.outputCoordinateSystem
    prev_snap = arcpy.env.snapRaster
    prev_ext  = arcpy.env.extent
    prev_cell = arcpy.env.cellSize

    try:
        arcpy.env.workspace = in_folder
        arcpy.env.outputCoordinateSystem = arcpy.Describe(ref_mask_path).spatialReference
        arcpy.env.snapRaster = ref_mask_path
        arcpy.env.extent     = ref_mask_path
        arcpy.env.cellSize   = ref_mask_path

        ref_raster = Raster(ref_mask_path)
        tifs = arcpy.ListRasters("*", "TIF") or []
        print(f"[模式 C] 基准配准环境已锁定 ({os.path.basename(ref_mask_path)})，待对齐栅格: {len(tifs)} 幅")

        for tif in tifs:
            in_tif_path = os.path.join(in_folder, tif)
            out_tif_path = os.path.join(out_folder, tif)
            try:
                target_raster = Raster(in_tif_path)
                if MASK_ACTIVE_VALUE is not None:
                    out_con = Con(ref_raster == MASK_ACTIVE_VALUE, target_raster)
                else:
                    out_con = ExtractByMask(target_raster, ref_raster)
                out_con.save(out_tif_path)
                print(f"  [严格对齐输出] {out_tif_path}")
                del target_raster, out_con
            except Exception as e:
                print(f"  [失败] {tif}: {e}")
    finally:
        arcpy.env.outputCoordinateSystem = prev_sr
        arcpy.env.snapRaster = prev_snap
        arcpy.env.extent     = prev_ext
        arcpy.env.cellSize   = prev_cell


if __name__ == "__main__":
    arcpy.env.overwriteOutput = True
    arcpy.env.addOutputsToMap = False

    if arcpy.CheckExtension("Spatial") == "Available":
        arcpy.CheckOutExtension("Spatial")
    else:
        raise RuntimeError("Spatial Analyst 扩展模块未授权或不可用。")

    try:
        mode = CLEAN_MODE.strip().upper()
        if mode == "A_TRIM_AND_SCALE":
            run_tool_a_trim_and_scale(IN_FOLDER, OUT_FOLDER)
        elif mode == "B_BINARY_RECLASS":
            run_tool_b_binary_reclass(IN_FOLDER, OUT_FOLDER)
        elif mode == "C_STRICT_ALIGN":
            run_tool_c_strict_align(IN_FOLDER, OUT_FOLDER, REFERENCE_MASK_TIF)
        else:
            raise ValueError(f"未知的 CLEAN_MODE: {CLEAN_MODE}")
    finally:
        arcpy.CheckInExtension("Spatial")
