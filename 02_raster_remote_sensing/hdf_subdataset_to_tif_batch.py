#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
================================================================================
Script Name   : hdf_subdataset_to_tif_batch.py
Category      : 02_raster_remote_sensing (栅格与气象遥感预处理)
Universality  : ★★★ 100% 通用级 (已增加 SUBDATASET_INDEX 与关键词筛选支持)
Summary       : MODIS / VIIRS / 遥感 HDF4/HDF5 子数据集批量提取转 GeoTIFF 工具。
                通过 `Describe.children[idx].catalogPath` + `MakeRasterLayer` 内存对象句柄，
                彻底绕开 HDF 子数据集内部名称含空格（如 `EVI 8 Days 250M`）导致的路径报错，
                支持按索引号或波段关键词定位子数据集，并支持海量文件断点续传。
Dependencies  : ArcGIS Pro Python 3.x (arcpy)
Input         : 包含 .hdf 遥感影像的文件夹 (支持递归子目录扫描)
Output        : 提取目标子数据集后的单波段 GeoTIFF 文件夹
================================================================================
"""

import os
import arcpy

# ==================== 【用户参数配置区】（修改此处即可直接复用） ====================
INPUT_FOLDER       = r"./data/input/modis_hdf"          # 原始 .hdf 文件夹路径
OUTPUT_FOLDER      = r"./data/output/extracted_tif"     # 输出 .tif 文件夹路径
RECURSIVE_SCAN     = False                              # True: 递归扫描所有子文件夹; False: 仅扫描当前层

SUBDATASET_INDEX   = 0                                  # 默认提取第几个子数据集 (0 表示第 1 层，如 NDVI/EVI 主波段)
SUBDATASET_KEYWORD = None                               # 可选按名称关键词优先匹配 (如 "EVI" 或 "NDVI"；设为 None 则按上方索引号提取)
SKIP_EXISTING      = True                               # True: 已存在同名输出 TIF 时自动跳过 (断点续传)
# ====================================================================================


def select_subdataset(children: list, idx: int = 0, keyword: str = None):
    """按关键词或索引号从 HDF 子数据集中定位目标图层。"""
    if keyword:
        kw_low = keyword.lower()
        for child in children:
            if kw_low in child.name.lower():
                return child
    if 0 <= idx < len(children):
        return children[idx]
    raise IndexError(f"子数据集索引 {idx} 超出范围 (当前 HDF 共包含 {len(children)} 个子数据集)。")


def collect_hdf_files(root_dir: str, recursive: bool = False) -> list:
    """收集待转换的 .hdf 文件完整路径列表。"""
    if not recursive:
        return sorted([
            os.path.join(root_dir, f) for f in os.listdir(root_dir)
            if f.lower().endswith(".hdf")
        ])
    matched = []
    for r, _, files in os.walk(root_dir):
        for f in files:
            if f.lower().endswith(".hdf"):
                matched.append(os.path.join(r, f))
    return sorted(matched)


def main():
    os.makedirs(OUTPUT_FOLDER, exist_ok=True)
    arcpy.env.overwriteOutput = True
    arcpy.env.addOutputsToMap = False

    hdf_paths = collect_hdf_files(INPUT_FOLDER, RECURSIVE_SCAN)
    print(f"共检测到 {len(hdf_paths)} 个 HDF 文件，开始批量转换...")

    temp_layer = "tmp_hdf_subdataset_lyr"
    success_cnt = 0

    for i, hdf_path in enumerate(hdf_paths, start=1):
        hdf_name = os.path.basename(hdf_path)
        stem = os.path.splitext(hdf_name)[0]
        out_tif = os.path.join(OUTPUT_FOLDER, f"{stem}.tif")

        if SKIP_EXISTING and os.path.exists(out_tif):
            continue

        try:
            desc = arcpy.Describe(hdf_path)
            children = getattr(desc, "children", [])
            if not children:
                print(f"  [跳过] {hdf_name}: 未发现内部子数据集")
                continue

            target_child = select_subdataset(children, SUBDATASET_INDEX, SUBDATASET_KEYWORD)
            sub_catalog_path = target_child.catalogPath

            # 关键避坑：先建立内存 RasterLayer 句柄，避免 CopyRaster 直接解析含空格路径失败
            arcpy.management.MakeRasterLayer(sub_catalog_path, temp_layer)
            arcpy.management.CopyRaster(temp_layer, out_tif)
            arcpy.management.Delete(temp_layer)

            success_cnt += 1
            if success_cnt % 20 == 0 or i == len(hdf_paths):
                print(f"  [{i}/{len(hdf_paths)}] 已成功转换 {success_cnt} 幅 (最新: {hdf_name} -> {target_child.name})")

        except Exception as e:
            print(f"  [失败] {hdf_name}: {e}")
            if arcpy.Exists(temp_layer):
                arcpy.management.Delete(temp_layer)

    print("-" * 50)
    print(f"HDF 批量提取完成！共新导出 {success_cnt} 幅 GeoTIFF 至: {OUTPUT_FOLDER}")


if __name__ == "__main__":
    main()
