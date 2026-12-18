#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
================================================================================
Script Name   : kth_nearest_neighbor_dist_table.py
Category      : 03_distance_buffer_network (空间距离、缓冲区与网络计算)
Universality  : ★★★ 100% 通用级 (支持任意 K 近邻扩展与 GEODESIC / PLANAR 双模式一键切换)
Summary       : 求解目标要素（渔网/村庄/企业点）到基准要素（开发区/电站斑块/城市中心）的
                前 K 个最近邻（第 1 近邻、第 2 近邻... 第 K 近邻）距离（km）及对应基准要素 ID 映射。
                支持两种计算模式：
                - "GEODESIC" : 椭球测地线精确测距，无需重投影，全球/全国跨带高精度首选；
                - "PLANAR"   : 自动检测并转换至等积平面投影（默认 Albers）后使用欧氏平面极速算法。
Dependencies  : ArcGIS Pro Python 3.x (arcpy)
Input         : 目标渔网/点面 Shapefile + 含唯一标识字段的基准要素 Shapefile
Output        : 挂载 Dist_1_km, NearID_1, ..., Dist_K_km, NearID_K 字段的新矢量 Shapefile
================================================================================
"""

import os
import arcpy

# ==================== 【用户参数配置区】（修改此处即可直接复用） ====================
TARGET_IN_SHP   = r"./data/input/fishnet10.shp"              # 待测距的目标要素 (渔网面或样本点)
BASE_IN_SHP     = r"./data/input/benchmark_patches.shp"      # 基准斑块或设施图层
TARGET_OUT_SHP  = r"./data/output/fishnet10_knn_dist.shp"    # 输出结果 Shapefile 路径

BASE_ID_FIELD   = "Cluster_ID"                               # 基准图层中的唯一标识字段名
K_NEIGHBORS     = 2                                          # 求解前 K 个近邻 (如 K=2 同时输出最近与次近距离及对应 ID)
DIST_METHOD     = "GEODESIC"                                 # 测距模式: "GEODESIC" (测地线高精度) 或 "PLANAR" (平面投影极速)

PLANAR_WKID     = 102025                                     # 当 DIST_METHOD="PLANAR" 且输入为经纬度时自动采用的投影 WKID
SCRATCH_DIR     = r"./data/scratch/temp_knn"                 # PLANAR 模式临时投影存放目录
# ====================================================================================


def compute_kth_nearest_neighbors(
    target_in: str,
    base_in: str,
    target_out: str,
    base_id_field: str,
    k_count: int = 2,
    method: str = "GEODESIC",
    planar_wkid: int = 102025,
    scratch_dir: str = "./data/scratch/temp_knn",
):
    """计算目标要素到基准要素的前 K 个最近邻距离 (km) 与 ID 映射。"""
    if not arcpy.Exists(target_in) or not arcpy.Exists(base_in):
        raise FileNotFoundError("输入目标要素或基准要素不存在，请检查路径。")

    os.makedirs(os.path.dirname(os.path.abspath(target_out)), exist_ok=True)
    arcpy.env.overwriteOutput = True
    arcpy.env.addOutputsToMap = False

    method_upper = method.strip().upper()
    temp_base_proj = None
    near_table = r"memory\knn_near_table"

    try:
        # 1. 准备坐标系与输出要素副本
        if method_upper == "PLANAR":
            os.makedirs(scratch_dir, exist_ok=True)
            target_sr = arcpy.SpatialReference(planar_wkid)
            base_sr = arcpy.Describe(base_in).spatialReference
            if base_sr.type == "Geographic":
                temp_base_proj = os.path.join(scratch_dir, "_tmp_base_planar.shp")
                arcpy.management.Project(base_in, temp_base_proj, target_sr)
                base_calc = temp_base_proj
            else:
                base_calc = base_in
                target_sr = base_sr

            in_sr = arcpy.Describe(target_in).spatialReference
            if in_sr.name != target_sr.name:
                arcpy.management.Project(target_in, target_out, target_sr)
            else:
                arcpy.management.CopyFeatures(target_in, target_out)
        elif method_upper == "GEODESIC":
            arcpy.management.CopyFeatures(target_in, target_out)
            base_calc = base_in
        else:
            raise ValueError(f"不支持的 DIST_METHOD: {method}，仅支持 'GEODESIC' 或 'PLANAR'")

        # 2. 动态添加前 K 近邻的距离与 ID 字段 (Shapefile 字段名严格控制在 10 字符内)
        existing_upper = {f.name.upper() for f in arcpy.ListFields(target_out)}
        dist_cols, id_cols = [], []
        for rank in range(1, k_count + 1):
            d_col = f"Dist_{rank}_km"
            c_col = f"NearID_{rank}"
            dist_cols.append(d_col)
            id_cols.append(c_col)
            if d_col.upper() not in existing_upper:
                arcpy.management.AddField(target_out, d_col, "DOUBLE")
            if c_col.upper() not in existing_upper:
                arcpy.management.AddField(target_out, c_col, "TEXT", field_length=40)

        # 3. 生成 K 近邻关系表
        print(f"正在求解前 {k_count} 近邻距离 (算法: {method_upper})...")
        arcpy.analysis.GenerateNearTable(
            in_features=target_out,
            near_features=base_calc,
            out_table=near_table,
            closest="FALSE",
            closest_count=k_count,
            location="NO_LOCATION",
            angle="NO_ANGLE",
            method=method_upper,
        )

        # 4. 建立基准要素 OID -> 业务唯一 ID 映射字典
        base_oid_field = arcpy.Describe(base_calc).OIDFieldName
        id_map = {}
        with arcpy.da.SearchCursor(base_calc, [base_oid_field, base_id_field]) as cursor:
            for oid_val, cid_val in cursor:
                id_map[oid_val] = str(cid_val) if cid_val is not None else ""

        near_results = {}
        with arcpy.da.SearchCursor(near_table, ["IN_FID", "NEAR_FID", "NEAR_DIST", "NEAR_RANK"]) as cursor:
            for in_fid, near_fid, near_dist, near_rank in cursor:
                near_results.setdefault(in_fid, {})[int(near_rank)] = (
                    round(float(near_dist) / 1000.0, 4),
                    id_map.get(near_fid, ""),
                )

        # 5. 回写前 K 近邻结果至输出矢量属性表
        out_oid_field = arcpy.Describe(target_out).OIDFieldName
        interleaved_cols = []
        for d_c, i_c in zip(dist_cols, id_cols):
            interleaved_cols.extend([d_c, i_c])

        with arcpy.da.UpdateCursor(target_out, [out_oid_field] + interleaved_cols) as ucur:
            for row in ucur:
                res = near_results.get(row[0])
                if res:
                    for rank in range(1, k_count + 1):
                        if rank in res:
                            row[1 + (rank - 1) * 2]     = res[rank][0]
                            row[1 + (rank - 1) * 2 + 1] = res[rank][1]
                    ucur.updateRow(row)

        print(f"前 {k_count} 近邻测距完成！结果已保存至: {target_out}")

    finally:
        if arcpy.Exists(near_table):
            arcpy.management.Delete(near_table)
        if temp_base_proj and arcpy.Exists(temp_base_proj):
            arcpy.management.Delete(temp_base_proj)


if __name__ == "__main__":
    compute_kth_nearest_neighbors(
        target_in=TARGET_IN_SHP,
        base_in=BASE_IN_SHP,
        target_out=TARGET_OUT_SHP,
        base_id_field=BASE_ID_FIELD,
        k_count=K_NEIGHBORS,
        method=DIST_METHOD,
        planar_wkid=PLANAR_WKID,
        scratch_dir=SCRATCH_DIR,
    )
