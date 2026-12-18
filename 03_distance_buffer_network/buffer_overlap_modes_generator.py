#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
================================================================================
Script Name   : buffer_overlap_modes_generator.py
Category      : 03_distance_buffer_network (空间距离、缓冲区与网络计算)
Universality  : ★★★ 100% 通用级 (空间双重差分 Spatial DID 溢出对照组标准构造工具)
Summary       : 多半径缓冲区三态拓扑生成器（专为因果识别与空间溢出效应剥离设计）。
                自动检测非米制坐标系并转换为当地最佳 UTM 投影、自动修复输入几何拓扑错误，
                对每个缓冲半径一次性生成 3 种对照组策略 Shapefile：
                1. `Buffer_{X}km_NoDissolve.shp`     : 保留全部独立缓冲圆（允许彼此重叠）；
                2. `Buffer_{X}km_StandaloneOnly.shp` : 彻底剔除任何与其他缓冲区发生交叉的样本（纯净孤立样本）；
                3. `Buffer_{X}km_NoOverlap.shp`      : 利用 `PairwiseErase` 挖除两两重叠交集区（净无重叠外环）。
                可选 `ERASE_CORE_FEATURES=True` 自动挖除中心处理组斑块自身面积，直接得到纯外部环形缓冲带。
Dependencies  : ArcGIS Pro Python 3.x (arcpy)
Input         : 核心处理组斑块/点位 Shapefile + 缓冲半径列表 (单位：米)
Output        : 三种重叠处理模式的缓冲区 Shapefile 序列
================================================================================
"""

import os
import math
import arcpy

# ==================== 【用户参数配置区】（修改此处即可直接复用） ====================
TEMP_GDB_PATH       = r"./data/scratch/buffer_work.gdb"      # 临时文件地理数据库路径 (不存在时自动创建)
IN_CORE_SHP         = r"./data/input/treatment_patches.shp"  # 核心处理组要素 (面/线/点均可)
OUTPUT_SHP_DIR      = r"./data/output/buffer_three_modes"    # 三态缓冲区 Shapefile 输出文件夹

BUFFER_DISTANCES_M  = [10000, 30000, 50000]                  # 待批量生成的缓冲半径列表 (单位: 米，如 10km/30km/50km)
ERASE_CORE_FEATURES = False                                  # True: 若输入为多边形面，自动挖除原斑块内部仅保留外部纯环形缓冲带
CLEAN_TEMP_GDB      = True                                   # 运行结束后是否自动删除临时 GDB
# ====================================================================================


def main():
    os.makedirs(OUTPUT_SHP_DIR, exist_ok=True)
    gdb_folder, gdb_name = os.path.split(os.path.abspath(TEMP_GDB_PATH))
    os.makedirs(gdb_folder, exist_ok=True)

    arcpy.env.overwriteOutput = True
    arcpy.env.qualifiedFieldNames = False
    arcpy.env.addOutputsToMap = False

    if not arcpy.Exists(TEMP_GDB_PATH):
        arcpy.management.CreateFileGDB(gdb_folder, gdb_name)
    arcpy.env.workspace = TEMP_GDB_PATH

    desc_shp = arcpy.Describe(IN_CORE_SHP)
    spatial_ref = desc_shp.spatialReference
    is_polygon_core = (desc_shp.shapeType == "Polygon")

    work_core = os.path.join(TEMP_GDB_PATH, "core_working_fc")
    try:
        # 1. 自动校验并转换至当地最佳米制 UTM 投影 (避免修改用户原始输入矢量)
        if spatial_ref.type != "Projected" or getattr(spatial_ref, "linearUnitName", "Meter") != "Meter":
            extent = desc_shp.extent
            center_lon = (extent.XMin + extent.XMax) / 2.0
            center_lat = (extent.YMin + extent.YMax) / 2.0
            utm_zone = int(math.floor((center_lon + 180.0) / 6.0) + 1)
            epsg_code = (32600 if center_lat >= 0 else 32700) + utm_zone
            out_sr = arcpy.SpatialReference(epsg_code)
            print(f"检测到非米制坐标系，自动投影副本至当地 UTM: {out_sr.name} (EPSG:{epsg_code})")
            arcpy.management.Project(IN_CORE_SHP, work_core, out_sr)
        else:
            arcpy.management.CopyFeatures(IN_CORE_SHP, work_core)

        print("正在对工作副本执行几何修复 (RepairGeometry)...")
        arcpy.management.RepairGeometry(work_core, "DELETE_NULL")

        # 2. 按半径列表循环构造三态缓冲区
        for distance in BUFFER_DISTANCES_M:
            dist_tag = f"{int(distance // 1000)}km" if distance % 1000 == 0 else f"{int(distance)}m"
            print(f"\n--- 正在构造 {dist_tag} 三态拓扑缓冲区 ---")

            raw_buf  = f"raw_buf_{dist_tag}"
            base_buf = f"base_buf_{dist_tag}"
            overlap_poly = f"overlap_poly_{dist_tag}"

            arcpy.analysis.PairwiseBuffer(work_core, raw_buf, f"{distance} Meters", dissolve_option="NONE")
            arcpy.management.RepairGeometry(raw_buf, "DELETE_NULL")

            if ERASE_CORE_FEATURES and is_polygon_core:
                arcpy.analysis.PairwiseErase(raw_buf, work_core, base_buf)
                arcpy.management.RepairGeometry(base_buf, "DELETE_NULL")
            else:
                base_buf = raw_buf

            # 计算两两自相交重叠区
            arcpy.analysis.PairwiseIntersect([base_buf], overlap_poly, "ONLY_FID")
            arcpy.management.RepairGeometry(overlap_poly, "DELETE_NULL")

            # 模式 1：保留全部独立缓冲区 (NoDissolve)
            out_nodissolve = os.path.join(OUTPUT_SHP_DIR, f"Buffer_{dist_tag}_NoDissolve.shp")
            arcpy.management.CopyFeatures(base_buf, out_nodissolve)
            print(f"  [1/3] 已导出保留重叠版: {os.path.basename(out_nodissolve)}")

            # 模式 2：彻底剔除发生重叠的样本 (StandaloneOnly)
            fid_fields = [f.name for f in arcpy.ListFields(overlap_poly) if f.name.upper().startswith("FID_")]
            overlap_fids = set()
            if fid_fields:
                with arcpy.da.SearchCursor(overlap_poly, fid_fields) as cursor:
                    for row in cursor:
                        for v in row:
                            if v is not None and v >= 0:
                                overlap_fids.add(v)

            temp_standalone = f"temp_standalone_{dist_tag}"
            arcpy.management.CopyFeatures(base_buf, temp_standalone)
            oid_field = arcpy.Describe(temp_standalone).OIDFieldName
            with arcpy.da.UpdateCursor(temp_standalone, [oid_field]) as u_cursor:
                for row in u_cursor:
                    if row[0] in overlap_fids:
                        u_cursor.deleteRow()

            out_standalone = os.path.join(OUTPUT_SHP_DIR, f"Buffer_{dist_tag}_StandaloneOnly.shp")
            arcpy.management.CopyFeatures(temp_standalone, out_standalone)
            print(f"  [2/3] 已导出纯净孤立样本版: {os.path.basename(out_standalone)}")

            # 模式 3：挖除两两交集重叠部分，保留净外环 (NoOverlap)
            buf_no_overlap = f"buf_no_overlap_{dist_tag}"
            arcpy.analysis.PairwiseErase(base_buf, overlap_poly, buf_no_overlap)
            out_nooverlap = os.path.join(OUTPUT_SHP_DIR, f"Buffer_{dist_tag}_NoOverlap.shp")
            arcpy.management.CopyFeatures(buf_no_overlap, out_nooverlap)
            print(f"  [3/3] 已导出挖除交集净外环版: {os.path.basename(out_nooverlap)}")

            for fc in (raw_buf, base_buf, overlap_poly, temp_standalone, buf_no_overlap):
                if arcpy.Exists(fc):
                    arcpy.management.Delete(fc)

        print(f"\n全部三态缓冲区构造完成！输出目录: {OUTPUT_SHP_DIR}")

    finally:
        if arcpy.Exists(work_core):
            arcpy.management.Delete(work_core)
        if CLEAN_TEMP_GDB and arcpy.Exists(TEMP_GDB_PATH):
            try:
                arcpy.management.Delete(TEMP_GDB_PATH)
            except Exception:
                pass


if __name__ == "__main__":
    main()
