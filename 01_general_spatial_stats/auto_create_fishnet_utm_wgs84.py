#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
================================================================================
Script Name   : auto_create_fishnet_utm_wgs84.py
Category      : 01_general_spatial_stats (通用空间统计与面板提取)
Universality  : ★★★ 100% 通用级 (纯函数封装，可直接命令行运行或作为底层模块 import)
Summary       : 自适应坐标系标准渔网生成工具。
                - 指定米制单位 ('m') 时：若输入研究区为经纬度，自动根据研究区中心经纬度推算
                  当地最佳 UTM 分带投影（北半球 EPSG:326xx / 南半球 EPSG:327xx）后再划分网格；
                - 指定角度单位 ('degree') 时：若输入为投影坐标系，自动重投影至 WGS84 (EPSG:4326)；
                - 可选 CLIP_TO_BOUNDARY 开关自动裁剪掉研究区外部空白网格，并自动生成唯一网格 ID。
Dependencies  : ArcGIS Pro Python 3.x (arcpy)
Input         : 研究区边界模板 Shapefile + 网格边长 + 单位 ('m' 或 'degree')
Output        : 带有精确空间参考与唯一网格编号的多边形渔网 Shapefile
================================================================================
"""

import os
import arcpy

# ==================== 【用户参数配置区】（修改此处即可直接复用） ====================
TEMPLATE_SHP       = r"./data/input/study_area_boundary.shp" # 研究区边界模板矢量
OUTPUT_FISHNET_SHP = r"./data/output/fishnet_5km.shp"        # 输出渔网 Shapefile 路径
GRID_SIZE          = 5000                                    # 网格边长 (米制如 5000 表示 5km；度制如 0.1 表示 0.1°)
GRID_UNIT          = "m"                                     # 单位: "m" (米) 或 "degree" (经纬度)
GRID_ID_FIELD      = "grid_id"                               # 自动生成的唯一网格 ID 字段名 (从 1 开始连续编号)
CLIP_TO_BOUNDARY   = False                                   # True: 仅保留与研究区多边形相交的有效网格; False: 保留完整矩形包络渔网
# ====================================================================================


def auto_create_fishnet(
    shp_path: str,
    grid_size: float,
    unit: str,
    output_path: str,
    id_field: str = "grid_id",
    clip_to_boundary: bool = False,
):
    """根据研究区范围与指定单位自适应选择 UTM 或 WGS84 坐标系生成标准多边形渔网。"""
    if not arcpy.Exists(shp_path):
        raise FileNotFoundError(f"未找到研究区模板矢量: {shp_path}")

    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
    prev_out_sr = arcpy.env.outputCoordinateSystem
    arcpy.env.overwriteOutput = True

    desc = arcpy.Describe(shp_path)
    sr = desc.spatialReference
    extent = desc.extent
    print(f"输入模板坐标系: {sr.name} (类型: {sr.type})")

    temp_proj = os.path.join(arcpy.env.scratchGDB, "tmp_fishnet_template_proj")
    temp_raw_net = os.path.join(arcpy.env.scratchGDB, "tmp_fishnet_raw")
    processed_shp = shp_path
    target_sr = sr
    unit_lower = unit.strip().lower()

    try:
        # 1. 自动坐标系判定与投影转换
        if unit_lower in ("m", "meter", "meters", "米"):
            if sr.type == "Geographic":
                center_lon = (extent.XMin + extent.XMax) / 2.0
                center_lat = (extent.YMin + extent.YMax) / 2.0
                utm_zone = int((center_lon + 180.0) / 6.0) + 1
                hemi = 32600 if center_lat >= 0 else 32700
                target_sr = arcpy.SpatialReference(hemi + utm_zone)
                print(f"检测到经纬度输入，自动转换为最佳 UTM 分带投影: {target_sr.name} (EPSG:{hemi + utm_zone})")
                arcpy.management.Project(shp_path, temp_proj, target_sr)
                processed_shp = temp_proj
        elif unit_lower in ("degree", "deg", "degrees", "度"):
            if sr.type != "Geographic":
                target_sr = arcpy.SpatialReference(4326)
                print("检测到投影坐标系输入，自动转换为 WGS84 经纬度坐标系 (EPSG:4326)")
                arcpy.management.Project(shp_path, temp_proj, target_sr)
                processed_shp = temp_proj
        else:
            raise ValueError("单位参数错误！仅支持 'm' (米) 或 'degree' (度)。")

        arcpy.env.outputCoordinateSystem = target_sr
        p_ext = arcpy.Describe(processed_shp).extent

        origin = f"{p_ext.XMin} {p_ext.YMin}"
        y_axis = f"{p_ext.XMin} {p_ext.YMin + 10.0}"
        corner = f"{p_ext.XMax} {p_ext.YMax}"

        # 2. 创建矩形包络渔网
        target_fc = temp_raw_net if clip_to_boundary else output_path
        print(f"正在生成渔网 (边长: {grid_size} {unit})...")
        arcpy.management.CreateFishnet(
            out_feature_class=target_fc,
            origin_coord=origin,
            y_axis_coord=y_axis,
            cell_width=grid_size,
            cell_height=grid_size,
            number_rows="",
            number_columns="",
            corner_coord=corner,
            labels="NO_LABELS",
            template=processed_shp,
            geometry_type="POLYGON",
        )

        # 3. 可选：按研究区实际边界筛选相交有效格网
        if clip_to_boundary:
            print("正在筛选与研究区相交的有效格网...")
            arcpy.management.MakeFeatureLayer(target_fc, "lyr_raw_fishnet")
            arcpy.management.SelectLayerByLocation("lyr_raw_fishnet", "INTERSECT", processed_shp)
            arcpy.management.CopyFeatures("lyr_raw_fishnet", output_path)
            arcpy.management.Delete("lyr_raw_fishnet")

        # 4. 写入连续唯一网格 ID 字段
        if id_field:
            existing = {f.name.upper() for f in arcpy.ListFields(output_path)}
            if id_field.upper() not in existing:
                arcpy.management.AddField(output_path, id_field, "LONG")
            with arcpy.da.UpdateCursor(output_path, [id_field]) as ucur:
                for idx, row in enumerate(ucur, start=1):
                    row[0] = idx
                    ucur.updateRow(row)

        total_cnt = int(arcpy.management.GetCount(output_path)[0])
        print(f"渔网生成成功！共 {total_cnt:,} 个网格 -> {output_path}")

        # 若在 ArcGIS Pro 交互窗口运行则尝试加载至当前活动地图；独立命令行运行时静默跳过
        try:
            aprx = arcpy.mp.ArcGISProject("CURRENT")
            if aprx.activeMap:
                aprx.activeMap.addDataFromPath(output_path)
        except Exception:
            pass

    finally:
        arcpy.env.outputCoordinateSystem = prev_out_sr
        for tmp_fc in (temp_proj, temp_raw_net):
            if arcpy.Exists(tmp_fc):
                arcpy.management.Delete(tmp_fc)


if __name__ == "__main__":
    auto_create_fishnet(
        shp_path=TEMPLATE_SHP,
        grid_size=GRID_SIZE,
        unit=GRID_UNIT,
        output_path=OUTPUT_FISHNET_SHP,
        id_field=GRID_ID_FIELD,
        clip_to_boundary=CLIP_TO_BOUNDARY,
    )
