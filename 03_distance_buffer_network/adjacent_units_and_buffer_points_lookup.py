#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
================================================================================
Script Name   : adjacent_units_and_buffer_points_lookup.py
Category      : 03_distance_buffer_network (空间距离、缓冲区与网络计算)
Universality  : ★★★ 100% 通用级 (已解耦 CURRENT 工程依赖，全面支持独立命令行与外部临时 GDB)
Summary       : 空间邻近单元矩阵导出与缓冲区点检索三合一工具，通过顶部 `LOOKUP_MODE` 切换：
                - 模式 "A_NEIGHBOR_MATRIX" : 基于指定测地线缓冲半径（如 50km/150km），一键检索所有
                                             邻近县/点对并导出邻接关系表 (.xlsx / .csv)，可直接对接空间滞后计算；
                - 模式 "B_SPLIT_BUFFERS"   : 按行政区唯一编码（如 PAC）逐单元导出独立缓冲区 Shapefile；
                - 模式 "C_POINTS_IN_BUFFER": 批量检索落入各独立缓冲区内的目标点要素并汇总为单一 CSV 明细总表。
                【泛化改进】已移除工具 A 对当前打开的 ArcGIS Pro 工程 (`ArcGISProject("CURRENT")`) 的强制依赖，
                支持外部自动创建临时 FileGDB 独立运行。
Dependencies  : ArcGIS Pro Python 3.x (arcpy)
Input         : 县级质心点/行政面 Shapefile + 缓冲距离参数 (+ 模式 C 的待检索点位 Shapefile)
Output        : 邻近关系 Excel/CSV 表 / 分单元独立缓冲区 SHP / 缓冲区内点位汇总 CSV
================================================================================
"""

import os
import csv
import datetime
import arcpy

# ==================== 【用户参数配置区】（修改此处即可直接复用） ====================
# 选择运行模式: "A_NEIGHBOR_MATRIX" | "B_SPLIT_BUFFERS" | "C_POINTS_IN_BUFFER"
LOOKUP_MODE       = "A_NEIGHBOR_MATRIX"
SCRATCH_GDB_PATH  = r"./data/scratch/temp_neighbor_lookup.gdb"  # 独立运行时的临时 GDB (自动创建与清理)

# --- [模式 A: 测地线缓冲邻近单元矩阵导出] 参数 ---
IN_UNITS_FC       = r"./data/input/county_centroids.shp"        # 单元质心点或行政面矢量
BUFFER_RADIUS_STR = "50 Kilometers"                             # 邻近判定缓冲半径 (如 "50 Kilometers", "100 Kilometers")
OUT_NEIGHBOR_XLSX = r"./data/output/Neighbor_50km_Matrix.xlsx"  # 输出邻近关系 Excel 路径

# --- [模式 B: 按单元唯一 ID 逐个导出独立缓冲区 SHP] 参数 ---
SPLIT_INPUT_FC    = r"./data/input/county_polygons.shp"         # 待分单元缓冲的要素图层
UNIT_ID_FIELD     = "PAC"                                       # 单元唯一编码字段名 (用于命名 <ID>.shp)
SPLIT_BUF_DIST    = "200 Kilometers"                            # 缓冲半径
SPLIT_OUT_FOLDER  = r"./data/output/individual_buffers"         # 独立缓冲区 SHP 输出目录

# --- [模式 C: 批量检索各独立缓冲区内部的目标点位并汇总至单一 CSV] 参数 ---
BUFFER_SHP_FOLDER = r"./data/output/individual_buffers"         # 模式 B 生成的独立缓冲区文件夹
TARGET_POINTS_FC  = r"./data/input/target_points.shp"           # 待检索的目标点位图层
OUT_LOOKUP_CSV    = r"./data/output/buffer_points_summary.csv"  # 唯一汇总输出 CSV 路径
SPATIAL_MATCH_OPT = "INTERSECT"                                 # 空间包含谓词: "INTERSECT" 或 "WITHIN"
# ====================================================================================


def get_working_gdb(fallback_gdb_path: str) -> tuple:
    """优先使用外部独立临时 FileGDB，确保命令行与 Notebook 均可零依赖运行。"""
    gdb_dir, gdb_name = os.path.split(os.path.abspath(fallback_gdb_path))
    os.makedirs(gdb_dir, exist_ok=True)
    created_new = False
    if not arcpy.Exists(fallback_gdb_path):
        arcpy.management.CreateFileGDB(gdb_dir, gdb_name)
        created_new = True
    return fallback_gdb_path, created_new


def run_mode_a_neighbor_matrix():
    """工具 A：生成测地线缓冲区并通过一对多空间连接导出邻近单元矩阵 Excel。"""
    os.makedirs(os.path.dirname(os.path.abspath(OUT_NEIGHBOR_XLSX)), exist_ok=True)
    gdb_path, created_new = get_working_gdb(SCRATCH_GDB_PATH)

    time_tag = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    buf_fc = os.path.join(gdb_path, f"Buf_{time_tag}")
    sj_fc  = os.path.join(gdb_path, f"Buf_SJ_{time_tag}")

    try:
        print(f"[模式 A] 正在生成 {BUFFER_RADIUS_STR} 测地线缓冲区...")
        arcpy.analysis.Buffer(IN_UNITS_FC, buf_fc, BUFFER_RADIUS_STR, method="GEODESIC", dissolve_option="NONE")

        print("[模式 A] 正在执行空间连接 (JOIN_ONE_TO_MANY, INTERSECT)...")
        arcpy.analysis.SpatialJoin(
            target_features=buf_fc,
            join_features=IN_UNITS_FC,
            out_feature_class=sj_fc,
            join_operation="JOIN_ONE_TO_MANY",
            match_option="INTERSECT",
        )

        print(f"[模式 A] 正在导出邻近关系矩阵至 Excel: {OUT_NEIGHBOR_XLSX}")
        arcpy.conversion.TableToExcel(sj_fc, OUT_NEIGHBOR_XLSX)
        print(f"[模式 A] 导出成功！文件路径: {OUT_NEIGHBOR_XLSX}")

    finally:
        for fc in (buf_fc, sj_fc):
            if arcpy.Exists(fc):
                arcpy.management.Delete(fc)
        if created_new and arcpy.Exists(gdb_path):
            try:
                arcpy.management.Delete(gdb_path)
            except Exception:
                pass


def run_mode_b_split_buffers():
    """工具 B：按每个行政单元逐条生成以唯一编码命名的独立缓冲区 Shapefile。"""
    os.makedirs(SPLIT_OUT_FOLDER, exist_ok=True)
    cnt = 0
    with arcpy.da.SearchCursor(SPLIT_INPUT_FC, ["SHAPE@", UNIT_ID_FIELD]) as cursor:
        for geom, unit_id in cursor:
            if geom is None or unit_id is None:
                continue
            safe_id = str(unit_id).strip()
            output_path = os.path.join(SPLIT_OUT_FOLDER, f"{safe_id}.shp")
            arcpy.analysis.PairwiseBuffer(geom, output_path, SPLIT_BUF_DIST, method="GEODESIC")
            cnt += 1
            if cnt % 50 == 0:
                print(f"  [模式 B] 已生成 {cnt} 个独立缓冲区 (最新: {safe_id}.shp)")
    print(f"[模式 B] 全部完成！共生成 {cnt} 个缓冲区至: {SPLIT_OUT_FOLDER}")


def run_mode_c_points_in_buffer():
    """工具 C：遍历各独立缓冲区，批量检索落入其中的点要素并合并为单一 CSV。"""
    os.makedirs(os.path.dirname(os.path.abspath(OUT_LOOKUP_CSV)), exist_ok=True)
    desc = arcpy.Describe(TARGET_POINTS_FC)
    field_names = [f.name for f in desc.fields if f.type not in ("Geometry", "OID")]

    arcpy.management.MakeFeatureLayer(TARGET_POINTS_FC, "tmp_pt_lookup_lyr")
    total_matched = 0
    try:
        with open(OUT_LOOKUP_CSV, "w", newline="", encoding="utf-8-sig") as f:
            writer = csv.writer(f)
            writer.writerow(["buffer_unit_id"] + field_names)

            buf_shps = sorted([s for s in os.listdir(BUFFER_SHP_FOLDER) if s.lower().endswith(".shp")])
            for shp in buf_shps:
                buffer_path = os.path.join(BUFFER_SHP_FOLDER, shp)
                buffer_name = os.path.splitext(shp)[0]
                arcpy.management.SelectLayerByLocation("tmp_pt_lookup_lyr", SPATIAL_MATCH_OPT, buffer_path)

                with arcpy.da.SearchCursor("tmp_pt_lookup_lyr", field_names) as cur:
                    for row in cur:
                        writer.writerow([buffer_name] + list(row))
                        total_matched += 1

        print(f"[模式 C] 检索合并完成！共写出 {total_matched:,} 条点-缓冲匹配记录 -> {OUT_LOOKUP_CSV}")
    finally:
        if arcpy.Exists("tmp_pt_lookup_lyr"):
            arcpy.management.Delete("tmp_pt_lookup_lyr")


if __name__ == "__main__":
    arcpy.env.overwriteOutput = True
    arcpy.env.addOutputsToMap = False

    mode = LOOKUP_MODE.strip().upper()
    if mode == "A_NEIGHBOR_MATRIX":
        run_mode_a_neighbor_matrix()
    elif mode == "B_SPLIT_BUFFERS":
        run_mode_b_split_buffers()
    elif mode == "C_POINTS_IN_BUFFER":
        run_mode_c_points_in_buffer()
    else:
        raise ValueError(f"未知的 LOOKUP_MODE: {LOOKUP_MODE}")
