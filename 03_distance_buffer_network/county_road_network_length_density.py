#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
================================================================================
Script Name   : county_road_network_length_density.py
Category      : 03_distance_buffer_network (空间距离、缓冲区与网络计算)
Universality  : ★★★ 100% 通用级 (已完成正则提取年份升级，并同步输出总里程与路网密度)
Summary       : 跨年份分区域线状基础设施（公路、铁路、电网、河网、管道等）总里程与密度统计工具。
                核心方法：
                1. 根据线要素与区划的空间范围动态定制最佳双标准纬线 Albers 等面积圆锥投影；
                2. 调用 `Identity` 将线状网络按行政区边界精确打断并挂载行政区编码；
                3. 在内存中汇总各行政区逐期总里程（`LengthKm`，单位 km）及路网面积密度
                   （`DensKm2` = 总里程 km / 行政区面积 km²），同时输出 DBF 与 CSV 长面板。
                【泛化改进】已将原固定索引切片 `shp[7:11]` 升级为正则表达式自动匹配 4 位年份，
                并将区划编码字段 `ZONE_ID_FIELD` 参数化，通用于任意线状网络与任意空间区划。
Dependencies  : ArcGIS Pro Python 3.x (arcpy)
Input         : 多期线状网络矢量文件夹 (*.shp) + 行政区划/格网多边形 Shapefile
Output        : 分区域逐年线网总里程与密度长面板表 (.dbf 与 .csv)
================================================================================
"""

import os
import re
import csv
import math
import arcpy

# ==================== 【用户参数配置区】（修改此处即可适配任意线状网络） ====================
LINE_FOLDER     = r"./data/input/road_networks"               # 存放各年份线状网络 (*.shp) 的文件夹
ZONE_POLYGON_FC = r"./data/input/county_boundaries.shp"       # 行政区或格网多边形 Shapefile
ZONE_ID_FIELD   = "PAC"                                       # 区划唯一标识字段名 (如 "PAC", "adcode", "grid_id")

OUT_FOLDER      = r"./data/output/network_density_panel"      # 输出文件夹
OUT_TABLE_NAME  = "Network_Length_Density_Panel.dbf"          # 输出长面板 DBF 文件名
EXPORT_CSV_COPY = True                                        # 是否同步导出 UTF-8-SIG .csv 长面板
YEAR_REGEX      = r"((?:19|20)\d{2})"                         # 从文件名自动提取 4 位年份的正则表达式
# ============================================================================================


def build_custom_albers_sr(extent) -> arcpy.SpatialReference:
    """根据研究区空间包络动态构造双标准纬线 Albers 等积投影（WGS84 椭球基准，全球通用）。"""
    cen_lon = (extent.XMin + extent.XMax) / 2.0
    cen_lat = (extent.YMin + extent.YMax) / 2.0
    lat_span = max(extent.YMax - extent.YMin, 4.0)
    std_p1 = max(-85.0, min(85.0, cen_lat - lat_span / 3.0))
    std_p2 = max(-85.0, min(85.0, cen_lat + lat_span / 3.0))
    wkt_str = (
        'PROJCS["Custom_Albers_Equal_Area",'
        'GEOGCS["GCS_WGS_1984",DATUM["D_WGS_1984",'
        'SPHEROID["WGS_1984",6378137.0,298.257223563]],'
        'PRIMEM["Greenwich",0.0],UNIT["Degree",0.0174532925199433]],'
        'PROJECTION["Albers"],'
        'PARAMETER["False_Easting",0.0],'
        'PARAMETER["False_Northing",0.0],'
        f'PARAMETER["Central_Meridian",{cen_lon:.6f}],'
        f'PARAMETER["Standard_Parallel_1",{std_p1:.6f}],'
        f'PARAMETER["Standard_Parallel_2",{std_p2:.6f}],'
        f'PARAMETER["Latitude_Of_Origin",{cen_lat:.6f}],'
        'UNIT["Meter",1.0]]'
    )
    sr = arcpy.SpatialReference()
    sr.loadFromString(wkt_str)
    return sr


def main():
    os.makedirs(OUT_FOLDER, exist_ok=True)
    arcpy.env.overwriteOutput = True
    arcpy.env.addOutputsToMap = False

    # 1. 识别区划字段类型并预投影区划多边形计算精确基准面积 (km²)
    z_fobjs = [f for f in arcpy.ListFields(ZONE_POLYGON_FC) if f.name.lower() == ZONE_ID_FIELD.lower()]
    if not z_fobjs:
        raise ValueError(f"在区划图层 {ZONE_POLYGON_FC} 中未找到字段: {ZONE_ID_FIELD}")
    actual_zone_fld = z_fobjs[0].name
    is_str_id = (z_fobjs[0].type == "String")

    zone_desc = arcpy.Describe(ZONE_POLYGON_FC)
    if zone_desc.spatialReference.type == "Geographic":
        target_sr = build_custom_albers_sr(zone_desc.extent)
        zone_proj = r"memory\zone_albers_proj"
        arcpy.management.Project(ZONE_POLYGON_FC, zone_proj, target_sr)
    else:
        target_sr = zone_desc.spatialReference
        zone_proj = r"memory\zone_albers_proj"
        arcpy.management.CopyFeatures(ZONE_POLYGON_FC, zone_proj)

    zone_area_km2 = {}
    with arcpy.da.SearchCursor(zone_proj, [actual_zone_fld, "SHAPE@AREA"]) as cur:
        for zid, area_m2 in cur:
            if zid is not None:
                zone_area_km2[zid] = zone_area_km2.get(zid, 0.0) + float(area_m2 or 0.0) / 1e6

    print(f"已加载 {len(zone_area_km2):,} 个空间区划单元 | 统一计算投影: {target_sr.name}")

    # 2. 扫描各年份线状网络图层
    line_tasks = []
    for fname in sorted(os.listdir(LINE_FOLDER)):
        if not fname.lower().endswith(".shp"):
            continue
        m = re.search(YEAR_REGEX, os.path.splitext(fname)[0])
        if not m:
            print(f"  [跳过] 未能从文件名识别出 4 位年份: {fname}")
            continue
        line_tasks.append((os.path.join(LINE_FOLDER, fname), m.group(1)))

    if not line_tasks:
        raise FileNotFoundError(f"未在 {LINE_FOLDER} 中找到文件名含 4 位年份的线要素 .shp 文件！")

    # 3. 初始化输出长面板 DBF
    out_dbf = os.path.join(OUT_FOLDER, OUT_TABLE_NAME)
    if arcpy.Exists(out_dbf):
        arcpy.management.Delete(out_dbf)
    arcpy.management.CreateTable(OUT_FOLDER, OUT_TABLE_NAME)

    if is_str_id:
        arcpy.management.AddField(out_dbf, actual_zone_fld, "TEXT", field_length=max(z_fobjs[0].length, 30))
    else:
        arcpy.management.AddField(out_dbf, actual_zone_fld, "LONG")
    arcpy.management.AddField(out_dbf, "Year", "TEXT", field_length=8)
    arcpy.management.AddField(out_dbf, "LengthKm", "DOUBLE")
    arcpy.management.AddField(out_dbf, "AreaKm2", "DOUBLE")
    arcpy.management.AddField(out_dbf, "DensKm2", "DOUBLE")

    csv_records = []
    try:
        with arcpy.da.InsertCursor(out_dbf, [actual_zone_fld, "Year", "LengthKm", "AreaKm2", "DensKm2"]) as ins_cur:
            for idx, (line_shp, year_str) in enumerate(line_tasks, start=1):
                line_proj = r"memory\line_proj_tmp"
                line_id   = r"memory\line_identity_tmp"
                try:
                    arcpy.management.Project(line_shp, line_proj, target_sr)
                    arcpy.analysis.Identity(line_proj, zone_proj, line_id, "ALL")

                    len_by_zone = {zid: 0.0 for zid in zone_area_km2.keys()}
                    with arcpy.da.SearchCursor(line_id, [actual_zone_fld, "SHAPE@LENGTH"]) as s_cur:
                        for zid, seg_m in s_cur:
                            if zid in len_by_zone and seg_m:
                                len_by_zone[zid] += float(seg_m) / 1000.0

                    for zid, area_val in zone_area_km2.items():
                        l_km = round(len_by_zone.get(zid, 0.0), 4)
                        a_km2 = round(area_val, 4)
                        dens = round(l_km / a_km2, 6) if a_km2 > 0 else 0.0
                        rec = (str(zid) if is_str_id else int(zid), year_str, l_km, a_km2, dens)
                        ins_cur.insertRow(rec)
                        if EXPORT_CSV_COPY:
                            csv_records.append(rec)

                    tot_km = sum(len_by_zone.values())
                    print(f"  [{idx}/{len(line_tasks)}] {year_str} 年完成 | 区域网络总里程: {tot_km:,.2f} km")

                finally:
                    for tmp_fc in (line_proj, line_id):
                        if arcpy.Exists(tmp_fc):
                            arcpy.management.Delete(tmp_fc)

        if EXPORT_CSV_COPY and csv_records:
            csv_path = os.path.splitext(out_dbf)[0] + ".csv"
            with open(csv_path, "w", newline="", encoding="utf-8-sig") as f:
                writer = csv.writer(f)
                writer.writerow([actual_zone_fld, "Year", "LengthKm", "AreaKm2", "DensKm2"])
                writer.writerows(csv_records)
            print(f"同步导出 CSV 长面板: {csv_path}")

        print(f"\n全部线网里程与密度面板核算完成！输出文件: {out_dbf}")

    finally:
        if arcpy.Exists(zone_proj):
            arcpy.management.Delete(zone_proj)


if __name__ == "__main__":
    main()
