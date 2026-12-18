#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
================================================================================
Script Name   : batch_mosaic_rasters_hierarchy.py
Category      : 02_raster_remote_sensing (栅格与气象遥感预处理)
Universality  : ★★★ 100% 通用级 (已完成动态位深探测升级，彻底避免浮点影像被截断)
Summary       : 分幅遥感栅格批量镶嵌（MosaicToNewRaster）通用工具，支持两种目录层级结构：
                - 模式 "SINGLE_LEVEL" : `根目录/子文件夹/*.tif` -> 每个子文件夹镶嵌为 1 幅同名 TIF
                - 模式 "TWO_LEVEL"    : `根目录/年份/指标类型/*.tif` -> 自动归类至 `输出目录/指标类型/年份_指标.tif`
                【泛化改进】两种模式均已升级为从首幅参考分幅动态探测像素位深 (`desc.pixelType`)、
                波段数 (`desc.bandCount`)、像元分辨率与坐标系，彻底消除固定 `8_BIT_UNSIGNED` 截断浮点数据的隐患。
Dependencies  : ArcGIS Pro Python 3.x (arcpy)
Input         : 单层子目录或“年份/类型”双层目录存放的分幅 GeoTIFF 文件夹
Output        : 镶嵌拼接完整的区域/全球单幅 GeoTIFF (支持可选背景值设为 NoData)
================================================================================
"""

import os
import arcpy

# ==================== 【用户参数配置区】（修改此处即可直接复用） ====================
DIRECTORY_MODE    = "SINGLE_LEVEL"                  # 可选: "SINGLE_LEVEL" (单层子目录) 或 "TWO_LEVEL" (年份/类型双层目录)

INPUT_ROOT        = r"./data/input/tiled_rasters"   # 分幅影像根目录
OUTPUT_ROOT       = r"./data/output/mosaicked_tifs" # 镶嵌输出根目录

MOSAIC_METHOD     = "LAST"                          # 重叠区镶嵌策略: "LAST", "FIRST", "MEAN", "MAXIMUM", "MINIMUM"
PIXEL_TYPE_OVERRIDE = None                          # None: 自动探测原图真实位深 (推荐)；亦可显式指定如 "32_BIT_FLOAT"
SET_NODATA_VALUE  = None                            # 若需在镶嵌后将特定背景值(如 0)设为 NoData 则填 0；无需额外设置填 None
# ====================================================================================

# ArcPy Describe.pixelType 简写码到 MosaicToNewRaster 标准参数名的映射表
ARC_PIXEL_TYPE_MAP = {
    "U1": "1_BIT",
    "U2": "2_BIT",
    "U4": "4_BIT",
    "U8": "8_BIT_UNSIGNED",
    "S8": "8_BIT_SIGNED",
    "U16": "16_BIT_UNSIGNED",
    "S16": "16_BIT_SIGNED",
    "U32": "32_BIT_UNSIGNED",
    "S32": "32_BIT_SIGNED",
    "F32": "32_BIT_FLOAT",
    "F64": "64_BIT",
}


def mosaic_tile_group(tif_paths: list, out_folder: str, out_filename: str, mosaic_method: str, pixel_override=None, nodata_val=None):
    """对一组分幅 TIF 动态探测元数据并执行无损镶嵌。"""
    os.makedirs(out_folder, exist_ok=True)
    ref_desc = arcpy.Describe(tif_paths[0])
    detected_pt = ARC_PIXEL_TYPE_MAP.get(getattr(ref_desc, "pixelType", ""), "32_BIT_FLOAT")
    pixel_type = pixel_override if pixel_override else detected_pt
    band_count = getattr(ref_desc, "bandCount", 1) or 1

    print(f"  正在镶嵌 -> {out_filename} (分幅数: {len(tif_paths)}, 位深: {pixel_type}, 波段: {band_count})")
    arcpy.management.MosaicToNewRaster(
        input_rasters=tif_paths,
        output_location=out_folder,
        raster_dataset_name_with_extension=out_filename,
        coordinate_system_for_the_raster=ref_desc.spatialReference,
        pixel_type=pixel_type,
        cellsize=ref_desc.meanCellWidth,
        number_of_bands=band_count,
        mosaic_method=mosaic_method,
        mosaic_colormap_mode="FIRST",
    )

    if nodata_val is not None:
        full_out = os.path.join(out_folder, out_filename)
        nodata_pairs = ";".join(f"{b} {nodata_val}" for b in range(1, band_count + 1))
        arcpy.management.SetRasterProperties(in_raster=full_out, nodata=nodata_pairs)
        print(f"    -> 已将背景值 {nodata_val} 标记为 NoData")


def run_single_level(input_root: str, output_folder: str):
    """模式 A：遍历单层子文件夹，每个子文件夹内分幅镶嵌为 1 幅同名 TIF。"""
    subfolders = sorted([f.path for f in os.scandir(input_root) if f.is_dir()])
    for folder in subfolders:
        tif_files = sorted([os.path.join(folder, f) for f in os.listdir(folder) if f.lower().endswith(".tif")])
        if not tif_files:
            continue
        folder_name = os.path.basename(folder)
        mosaic_tile_group(
            tif_files, output_folder, f"{folder_name}.tif",
            MOSAIC_METHOD, PIXEL_TYPE_OVERRIDE, SET_NODATA_VALUE,
        )


def run_two_level(input_root: str, output_base_folder: str):
    """模式 B：遍历 `年份/类型` 二级目录，按类型归类输出 `年份_类型.tif`。"""
    for level1_dir in sorted(os.listdir(input_root)):
        level1_path = os.path.join(input_root, level1_dir)
        if not os.path.isdir(level1_path):
            continue
        for level2_dir in sorted(os.listdir(level1_path)):
            level2_path = os.path.join(level1_path, level2_dir)
            if not os.path.isdir(level2_path):
                continue
            tif_files = sorted([os.path.join(level2_path, f) for f in os.listdir(level2_path) if f.lower().endswith(".tif")])
            if not tif_files:
                continue
            target_out_dir = os.path.join(output_base_folder, level2_dir)
            out_name = f"{level1_dir}_{level2_dir}.tif"
            try:
                mosaic_tile_group(
                    tif_files, target_out_dir, out_name,
                    MOSAIC_METHOD, PIXEL_TYPE_OVERRIDE, SET_NODATA_VALUE,
                )
            except Exception as e:
                print(f"  [失败] {out_name}: {e}")


if __name__ == "__main__":
    arcpy.env.overwriteOutput = True
    arcpy.env.addOutputsToMap = False

    mode = DIRECTORY_MODE.strip().upper()
    if mode == "SINGLE_LEVEL":
        run_single_level(INPUT_ROOT, OUTPUT_ROOT)
    elif mode == "TWO_LEVEL":
        run_two_level(INPUT_ROOT, OUTPUT_ROOT)
    else:
        raise ValueError(f"未知的 DIRECTORY_MODE: {DIRECTORY_MODE}，仅支持 'SINGLE_LEVEL' 或 'TWO_LEVEL'")
    print("\n批量镶嵌任务全部完成！")
