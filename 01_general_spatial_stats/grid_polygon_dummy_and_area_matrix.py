#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
================================================================================
Script Name   : grid_polygon_dummy_and_area_matrix.py
Category      : 01_general_spatial_stats (通用空间统计与面板提取)
Universality  : ★★★ 100% 通用级 (已完成模式 A/B 函数化一键开关封装)
Summary       : 格网与行政区/生态多边形叠加关系矩阵生成器，支持一键切换或同时运行两种模式：
                - 模式 "DUMMY" : 生成格网与各多边形是否相交的 0/1 虚拟变量矩阵 (SpatialJoin + crosstab)
                - 模式 "AREA"  : 自动转换至等面积投影（默认 Albers 102025）精确计算每个格网内
                                 各多边形类型的交集面积矩阵 (Intersect + pivot，单位 km²)
                两种模式均自动保留未与任何多边形相交的格网并补 0，确保面板样本不丢失。
Dependencies  : ArcGIS Pro Python 3.x (arcpy, pandas)
Input         : 渔网格网 Shapefile + 行政区划/生态分区面 Shapefile
Output        : 0/1 虚拟变量交叉表 CSV 和/或 平方公里交集面积矩阵 CSV
================================================================================
"""

import os
import arcpy
import pandas as pd

# ==================== 【用户参数配置区】（修改此处即可直接复用） ====================
RUN_MODE             = "BOTH"                                # 可选: "DUMMY" (仅0/1矩阵), "AREA" (仅面积矩阵), "BOTH" (两者同时输出)

WORKSPACE_DIR        = r"./data/input/boundaries"            # 工作目录 (临时矢量存放于此，运行完自动清理)
GRID_SHP             = r"./data/input/boundaries/fishnet.shp"# 渔网格网 Shapefile
POLYGON_SHP          = r"./data/input/boundaries/region.shp" # 行政区划或生态分区面 Shapefile

GRID_ID_FIELD        = "number"                              # 渔网唯一 ID 字段名
POLYGON_CODE_FIELD   = "region_id"                           # 多边形类别/政区编码字段名 (将作为矩阵列名)

OUT_DUMMY_CSV        = r"./data/output/grid_dummy_matrix.csv"# 模式 DUMMY 输出 CSV 路径
OUT_AREA_CSV         = r"./data/output/grid_area_km2_matrix.csv" # 模式 AREA 输出 CSV 路径
EQUAL_AREA_WKID      = 102025                                # 等面积投影 WKID (默认 102025 = Asia North Albers Equal Area Conic)
# ====================================================================================


def build_dummy_matrix(
    grid_shp: str,
    polygon_shp: str,
    grid_id_field: str,
    polygon_code_field: str,
    output_csv: str,
    scratch_dir: str,
):
    """模式 A：生成格网与多边形相交 0/1 虚拟变量矩阵 (Dummy Matrix)。"""
    if not arcpy.Exists(grid_shp) or not arcpy.Exists(polygon_shp):
        raise FileNotFoundError("输入格网或多边形 Shapefile 路径不存在，请检查配置。")

    os.makedirs(scratch_dir, exist_ok=True)
    os.makedirs(os.path.dirname(os.path.abspath(output_csv)), exist_ok=True)

    grid_sr = arcpy.Describe(grid_shp).spatialReference
    poly_sr = arcpy.Describe(polygon_shp).spatialReference

    temp_proj = os.path.join(scratch_dir, "_tmp_poly_proj_dummy.shp")
    temp_sj   = os.path.join(scratch_dir, "_tmp_spatial_join_dummy.shp")

    try:
        active_poly_shp = polygon_shp
        if grid_sr.name != poly_sr.name:
            print(f"[DUMMY] 坐标系不一致，正在对齐多边形投影: {poly_sr.name} -> {grid_sr.name}")
            arcpy.management.Project(polygon_shp, temp_proj, grid_sr)
            active_poly_shp = temp_proj

        print("[DUMMY] 正在执行空间连接 (JOIN_ONE_TO_MANY, INTERSECT)...")
        arcpy.analysis.SpatialJoin(
            target_features=grid_shp,
            join_features=active_poly_shp,
            out_feature_class=temp_sj,
            join_operation="JOIN_ONE_TO_MANY",
            join_type="KEEP_ALL",
            match_option="INTERSECT",
        )

        # 自动匹配连接后的多边形类别字段名（防止同名字段被 ArcGIS 添加 _1 后缀）
        all_fields = [f.name for f in arcpy.ListFields(temp_sj)]
        target_poly_field = next(
            (f for f in all_fields if f.lower() == polygon_code_field.lower() or f.lower().endswith("_" + polygon_code_field.lower())),
            polygon_code_field,
        )

        data = [row for row in arcpy.da.SearchCursor(temp_sj, [grid_id_field, target_poly_field])]
        df = pd.DataFrame(data, columns=["GRID_ID", "POLY_CODE"])
        df_clean = df.dropna(subset=["POLY_CODE"])
        df_clean = df_clean[df_clean["POLY_CODE"].astype(str).str.strip() != ""]

        dummy_df = pd.crosstab(df_clean["GRID_ID"], df_clean["POLY_CODE"])
        dummy_df = (dummy_df > 0).astype(int)

        # 补全未与任何多边形相交的格网（赋全 0）
        all_grid_ids = [row[0] for row in arcpy.da.SearchCursor(grid_shp, [grid_id_field]) if row[0] is not None]
        dummy_df = dummy_df.reindex(all_grid_ids, fill_value=0)
        dummy_df.index.name = grid_id_field
        dummy_df.reset_index(inplace=True)

        dummy_df.to_csv(output_csv, index=False, encoding="utf-8-sig")
        print(f"[DUMMY] 0/1 虚拟变量矩阵已生成: {output_csv} (格网数: {len(all_grid_ids):,}, 类别列数: {len(dummy_df.columns)-1})")

    finally:
        for tmp_f in (temp_sj, temp_proj):
            if arcpy.Exists(tmp_f):
                arcpy.management.Delete(tmp_f)


def build_area_matrix(
    grid_shp: str,
    polygon_shp: str,
    grid_id_field: str,
    polygon_code_field: str,
    output_csv: str,
    scratch_dir: str,
    equal_area_wkid: int = 102025,
):
    """模式 B：等面积投影下计算格网内各多边形类别精确交集面积矩阵 (单位: km²)。"""
    if not arcpy.Exists(grid_shp) or not arcpy.Exists(polygon_shp):
        raise FileNotFoundError("输入格网或多边形 Shapefile 路径不存在，请检查配置。")

    os.makedirs(scratch_dir, exist_ok=True)
    os.makedirs(os.path.dirname(os.path.abspath(output_csv)), exist_ok=True)

    target_sr = arcpy.SpatialReference(equal_area_wkid)
    temp_grid = os.path.join(scratch_dir, "_tmp_grid_eqarea.shp")
    temp_poly = os.path.join(scratch_dir, "_tmp_poly_eqarea.shp")
    temp_int  = os.path.join(scratch_dir, "_tmp_intersect_eqarea.shp")

    try:
        print(f"[AREA] 正在统一投影至等面积坐标系: {target_sr.name} (WKID:{equal_area_wkid})...")
        arcpy.management.Project(grid_shp, temp_grid, target_sr)
        arcpy.management.Project(polygon_shp, temp_poly, target_sr)

        print("[AREA] 正在执行几何相交分割 (Intersect)...")
        arcpy.analysis.Intersect([temp_grid, temp_poly], temp_int, "ALL")

        int_fields = [f.name for f in arcpy.ListFields(temp_int)]
        actual_poly_fld = next(
            (f for f in int_fields if f.lower() == polygon_code_field.lower() or f.lower().endswith("_" + polygon_code_field.lower())),
            polygon_code_field,
        )

        data = []
        with arcpy.da.SearchCursor(temp_int, [grid_id_field, actual_poly_fld, "SHAPE@AREA"]) as cursor:
            for grid_id, poly_code, area_sqm in cursor:
                if grid_id is not None and poly_code is not None:
                    data.append([grid_id, poly_code, (area_sqm or 0.0) / 1e6])

        df = pd.DataFrame(data, columns=["GRID_ID", "POLY_CODE", "AREA_KM2"])
        if not df.empty:
            df_grouped = df.groupby(["GRID_ID", "POLY_CODE"], as_index=False)["AREA_KM2"].sum()
            area_matrix = df_grouped.pivot(index="GRID_ID", columns="POLY_CODE", values="AREA_KM2")
        else:
            area_matrix = pd.DataFrame()

        all_grid_ids = [row[0] for row in arcpy.da.SearchCursor(grid_shp, [grid_id_field]) if row[0] is not None]
        area_matrix = area_matrix.reindex(all_grid_ids, fill_value=0.0).fillna(0.0)
        area_matrix.index.name = grid_id_field
        area_matrix.reset_index(inplace=True)

        area_matrix.to_csv(output_csv, index=False, encoding="utf-8-sig")
        print(f"[AREA] 交集面积矩阵 (km²) 已生成: {output_csv} (格网数: {len(all_grid_ids):,}, 类别列数: {len(area_matrix.columns)-1})")

    finally:
        for tmp_f in (temp_grid, temp_poly, temp_int):
            if arcpy.Exists(tmp_f):
                arcpy.management.Delete(tmp_f)


if __name__ == "__main__":
    arcpy.env.overwriteOutput = True
    arcpy.env.addOutputsToMap = False

    mode = RUN_MODE.strip().upper()
    if mode in ("DUMMY", "BOTH"):
        build_dummy_matrix(GRID_SHP, POLYGON_SHP, GRID_ID_FIELD, POLYGON_CODE_FIELD, OUT_DUMMY_CSV, WORKSPACE_DIR)
    if mode in ("AREA", "BOTH"):
        build_area_matrix(GRID_SHP, POLYGON_SHP, GRID_ID_FIELD, POLYGON_CODE_FIELD, OUT_AREA_CSV, WORKSPACE_DIR, EQUAL_AREA_WKID)
    if mode not in ("DUMMY", "AREA", "BOTH"):
        raise ValueError(f"未知的 RUN_MODE: {RUN_MODE}，仅支持 'DUMMY', 'AREA', 'BOTH'")
