#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
================================================================================
Script Name   : point_to_polygon_border_geodesic_dist.py
Category      : 03_distance_buffer_network (空间距离、缓冲区与网络计算)
Universality  : ★★★ 100% 通用级 (空间断点回归 Spatial RDD 边界距离标准工具)
Summary       : 点要素（或格网质心）到行政区/政策区外边界线的最短测地线距离计算工具。
                核心设计：先在内存中调用 `PolygonToLine` 将多边形面转换为边界线要素，
                彻底规避直接对多边形求 `Near` 时落在面内部的点距离恒为 0 的陷阱；
                随后采用 `GEODESIC` 椭球测地线算法精确求解最短距离（支持 km 或 m），
                支持写出至新副本或原位更新，并自动清理 `NEAR_FID` / `NEAR_DIST` 临时字段。
Dependencies  : ArcGIS Pro Python 3.x (arcpy)
Input         : 目标点要素 Shapefile + 省/县/政策区边界多边形 Shapefile
Output        : 挂载最短边界距离字段后的点要素 Shapefile
================================================================================
"""

import os
import arcpy

# ==================== 【用户参数配置区】（修改此处即可直接复用） ====================
POINT_SHP        = r"./data/input/sample_points.shp"         # 待测距的目标点图层
POLYGON_SHP      = r"./data/input/province_boundary.shp"     # 行政区或政策区多边形面图层
OUTPUT_POINT_SHP = r"./data/output/points_with_border_dist.shp" # 输出点图层路径 (若设为 None 则直接在原 POINT_SHP 上原位新增字段)

DIST_FIELD_NAME  = "border_km"                               # 输出距离字段名称 (Shapefile 字段名建议 <=10 字符)
DISTANCE_UNIT    = "Kilometers"                              # 距离单位: "Kilometers" 或 "Meters"
# ====================================================================================


def calc_point_to_border_geodesic_dist(
    point_shp: str,
    polygon_shp: str,
    output_shp: str = None,
    dist_field: str = "border_km",
    dist_unit: str = "Kilometers",
):
    """计算点要素到多边形边界线的最短测地线距离。"""
    if not arcpy.Exists(point_shp) or not arcpy.Exists(polygon_shp):
        raise FileNotFoundError("输入点图层或多边形图层路径不存在，请检查配置。")

    arcpy.env.overwriteOutput = True
    arcpy.env.addOutputsToMap = False

    target_pts = point_shp
    if output_shp and os.path.abspath(output_shp) != os.path.abspath(point_shp):
        os.makedirs(os.path.dirname(os.path.abspath(output_shp)), exist_ok=True)
        arcpy.management.CopyFeatures(point_shp, output_shp)
        target_pts = output_shp

    temp_border_line = r"memory\tmp_polygon_border_line"
    try:
        print("1/3 正在将多边形面要素转换为边界线要素 (防止面内部点距离恒为 0)...")
        arcpy.management.PolygonToLine(in_features=polygon_shp, out_feature_class=temp_border_line)

        print(f"2/3 正在采用 GEODESIC 测地线算法计算最短边界距离 (单位: {dist_unit})...")
        arcpy.analysis.Near(
            in_features=target_pts,
            near_features=temp_border_line,
            method="GEODESIC",
            distance_unit=dist_unit,
        )

        print(f"3/3 正在写入 '{dist_field}' 字段并清理辅助列...")
        existing_fields = {f.name.upper() for f in arcpy.ListFields(target_pts)}
        if dist_field.upper() not in existing_fields:
            arcpy.management.AddField(target_pts, dist_field, "DOUBLE")

        arcpy.management.CalculateField(
            in_table=target_pts,
            field=dist_field,
            expression="!NEAR_DIST!",
            expression_type="PYTHON3",
        )

        drop_cols = [c for c in ("NEAR_FID", "NEAR_DIST") if c in {f.name.upper() for f in arcpy.ListFields(target_pts)}]
        if drop_cols:
            arcpy.management.DeleteField(target_pts, drop_cols)

        print(f"计算完成！结果已写入: {target_pts} (字段: {dist_field}, 单位: {dist_unit})")

    finally:
        if arcpy.Exists(temp_border_line):
            arcpy.management.Delete(temp_border_line)


if __name__ == "__main__":
    calc_point_to_border_geodesic_dist(
        point_shp=POINT_SHP,
        polygon_shp=POLYGON_SHP,
        output_shp=OUTPUT_POINT_SHP,
        dist_field=DIST_FIELD_NAME,
        dist_unit=DISTANCE_UNIT,
    )
