#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
================================================================================
Script Name   : point_to_target_raster_tiered_distance.py
Category      : 03_distance_buffer_network (空间距离、缓冲区与网络计算)
Universality  : ★★★ 100% 通用级 (已完成目标像元值列表、栅格命名模板与输出表名参数化泛化)
Summary       : 海量点位到特定地类栅格（如耕地、森林、水体、城市不透水面等任意目标像元值）
                逐年最短距离的高速求解算法。
                核心四级加速架构：
                1. 空间希尔伯特/Peano排序 (`arcpy.management.Sort`) 令相邻点同批处理，大幅缩小局部窗口；
                2. 0 km 像元预检 (`ExtractValuesToPoints`) 直接秒筛落在目标地类内部 (距离=0) 的点；
                3. 阶梯半径渐进搜索 (如 3km -> 5km -> 100km -> 500km -> 5000km)，命中即踢出后续循环；
                4. 近距粗分辨率栅格欧氏距离 (`EucDistance`) + 远距栅格转点矢量近邻 (`Near`) 混合引擎，
                   并将临时工作区全部重定向至 `SCRATCH_FOLDER` 防爆 C 盘。
                【泛化改进】已将原硬编码的 `CLCD_v01_{year}_albert.tif` 与 `== 1` 升级为可配置的
                `RASTER_NAME_TEMPLATE` 与 `TARGET_PIXEL_VALUES`（支持单值或多类编码并集，如 `[1, 2]`）。
Dependencies  : ArcGIS Pro Python 3.x (arcpy, Spatial Analyst)
Input         : 目标点要素 Shapefile + 逐年投影坐标系分类栅格文件夹
Output        : 点-年最短距离长面板表 (.dbf 及同步 .csv)，字段为 [ID_FIELD, year, dist_km]
================================================================================
"""

import os
import csv
import arcpy
from arcpy.sa import Raster, Con, InList, ExtractValuesToPoints, EucDistance

# ==================== 【用户参数配置区】（修改此处即可测距任意目标地类） ====================
POINTS_INPUT         = r"./data/input/sample_points.shp"      # 待测距的点要素 Shapefile
RASTER_FOLDER        = r"./data/input/annual_landcover"       # 逐年土地利用/分类栅格所在目录 (须为米制投影坐标系，如 Albers)
RASTER_NAME_TEMPLATE = "CLCD_v01_{year}_albert.tif"           # 栅格文件名模板 (`{year}` 会被自动替换为年份)

TARGET_PIXEL_VALUES  = [1]                                    # 目标地类像元值列表 (如 CLCD 耕地=[1]，水体=[5]，林+灌=[2, 3])
ID_FIELD             = "number"                               # 点要素唯一标识字段名
YEARS                = list(range(2014, 2023))                # 待计算的年份序列

OUTPUT_FOLDER        = r"./data/output/tiered_distance"       # 结果输出目录
OUT_DBF_NAME         = "Point_TargetClass_Dist_Panel.dbf"     # 输出长面板 DBF 表名
EXPORT_CSV_COPY      = True                                   # 是否同步导出 UTF-8-SIG .csv 长面板

SCRATCH_FOLDER       = r"./data/scratch/temp_tiered_dist"     # 临时缓存目录 (请设置在空间充裕的非 C 盘)
SEARCH_RADII_M       = [3000, 10000, 100000, 500000, 5000000] # 阶梯搜索半径序列 (单位: 米)
VECTOR_SWITCH_RADIUS = 100000                                 # >= 该半径(米)时切换为栅格转点矢量 Near 法；小于该值用粗栅格 EucDistance
COARSE_CELL_SIZE_M   = 150                                    # 近距离栅格 EucDistance 加速分辨率 (米)
BATCH_SIZE           = 1000                                   # 每批空间聚簇处理的点数量
# ============================================================================================


def find_first_existing_raster(folder: str, template: str, years: list) -> str:
    """从年份列表中找到第一幅实际存在的栅格作为空间参考基准。"""
    for y in years:
        cand = os.path.join(folder, template.format(year=y))
        if arcpy.Exists(cand):
            return cand
    raise FileNotFoundError(f"在 {folder} 中未找到任何符合模板 '{template}' 的栅格文件！")


def main():
    os.makedirs(OUTPUT_FOLDER, exist_ok=True)
    os.makedirs(SCRATCH_FOLDER, exist_ok=True)

    arcpy.env.overwriteOutput = True
    arcpy.env.addOutputsToMap = False
    arcpy.env.parallelProcessingFactor = "100%"
    arcpy.env.scratchWorkspace = SCRATCH_FOLDER
    os.environ["TEMP"] = SCRATCH_FOLDER
    os.environ["TMP"]  = SCRATCH_FOLDER

    if arcpy.CheckExtension("Spatial") == "Available":
        arcpy.CheckOutExtension("Spatial")
    else:
        raise RuntimeError("Spatial Analyst 扩展模块未授权或不可用。")

    target_set = set(TARGET_PIXEL_VALUES)
    ref_raster = find_first_existing_raster(RASTER_FOLDER, RASTER_NAME_TEMPLATE, YEARS)
    ref_desc   = arcpy.Describe(ref_raster)
    raster_sr  = ref_desc.spatialReference
    if raster_sr.type != "Projected":
        raise ValueError(f"阶梯测距要求输入分类栅格为米制投影坐标系 (如 Albers/UTM)，当前为: {raster_sr.name}")
    orig_cell_size = float(ref_desc.meanCellWidth)

    pts_aligned = os.path.join(SCRATCH_FOLDER, "pts_aligned.shp")
    pts_sorted  = os.path.join(SCRATCH_FOLDER, "pts_sorted.shp")

    try:
        print(f"正在将点图层投影对齐至栅格坐标系 ({raster_sr.name}) 并执行空间聚簇排序...")
        arcpy.management.Project(POINTS_INPUT, pts_aligned, raster_sr)
        arcpy.management.Sort(pts_aligned, pts_sorted, [["SHAPE", "ASCENDING"]])

        id_fobjs = [f for f in arcpy.ListFields(pts_sorted) if f.name.lower() == ID_FIELD.lower()]
        if not id_fobjs:
            raise ValueError(f"在点图层中未找到唯一标识字段: {ID_FIELD}")
        actual_id_field = id_fobjs[0].name
        is_str_id = (id_fobjs[0].type == "String")

        all_ids = [row[0] for row in arcpy.da.SearchCursor(pts_sorted, [actual_id_field])]
        print(f"全量有效点数: {len(all_ids):,} | 目标像元类别值: {TARGET_PIXEL_VALUES}")

        arcpy.management.MakeFeatureLayer(pts_sorted, "lyr_pts")
        final_data = []

        for idx_year, year in enumerate(YEARS, start=1):
            raster_path = os.path.join(RASTER_FOLDER, RASTER_NAME_TEMPLATE.format(year=year))
            if not arcpy.Exists(raster_path):
                print(f"\n[{idx_year}/{len(YEARS)}] 年份 {year} 栅格不存在 ({os.path.basename(raster_path)})，已跳过。")
                continue

            print(f"\n{'=' * 55}\n>>> 处理年份 {year} ({idx_year}/{len(YEARS)}) <<<")
            year_dict = {pid: -1.0 for pid in all_ids}

            # Step 1: 0 km 像元预检
            t_0km = os.path.join(SCRATCH_FOLDER, f"t0km_{year}.shp")
            ExtractValuesToPoints(pts_sorted, raster_path, t_0km)
            zero_found = 0
            with arcpy.da.SearchCursor(t_0km, [actual_id_field, "RASTERVALU"]) as cursor:
                for pid, r_val in cursor:
                    if r_val is not None and int(round(r_val)) in target_set:
                        year_dict[pid] = 0.0
                        zero_found += 1
            arcpy.management.Delete(t_0km)
            print(f"  [Step 1] 0 km 预检命中: {zero_found:,} 个点")

            # Step 2: 阶梯半径渐进搜索
            for radius in SEARCH_RADII_M:
                rem_ids = [pid for pid in all_ids if year_dict[pid] == -1.0]
                if not rem_ids:
                    print("  所有点位均已求得最短距离，提前结束本年阶梯搜索。")
                    break

                num_rem = len(rem_ids)
                total_batches = (num_rem + BATCH_SIZE - 1) // BATCH_SIZE
                radius_found = 0
                print(f"  [Step 2] 搜索半径: {radius/1000:.0f} km | 剩余待匹配: {num_rem:,} 点 (共 {total_batches} 批)")

                for b_idx, i in enumerate(range(0, num_rem, BATCH_SIZE), start=1):
                    batch_ids = rem_ids[i:i + BATCH_SIZE]
                    id_str = ",".join(f"'{x}'" if is_str_id else str(x) for x in batch_ids)
                    where = f"{arcpy.AddFieldDelimiters('lyr_pts', actual_id_field)} IN ({id_str})"
                    arcpy.management.SelectLayerByAttribute("lyr_pts", "NEW_SELECTION", where)

                    ext = arcpy.Describe("lyr_pts").extent
                    arcpy.env.extent = arcpy.Extent(
                        ext.XMin - radius, ext.YMin - radius,
                        ext.XMax + radius, ext.YMax + radius,
                    )

                    # 提取目标地类掩膜时严格保持原始分辨率，确保细小目标斑块不丢失
                    arcpy.env.cellSize = orig_cell_size
                    if len(TARGET_PIXEL_VALUES) == 1:
                        temp_target = Con(Raster(raster_path) == TARGET_PIXEL_VALUES[0], 1)
                    else:
                        temp_target = Con(InList(Raster(raster_path), TARGET_PIXEL_VALUES), 1)

                    batch_found = 0
                    try:
                        arcpy.management.CalculateStatistics(temp_target)
                        if radius >= VECTOR_SWITCH_RADIUS:
                            c_pts = os.path.join(SCRATCH_FOLDER, f"c_pts_{year}_{i}.shp")
                            arcpy.conversion.RasterToPoint(temp_target, c_pts)
                            arcpy.analysis.Near("lyr_pts", c_pts, search_radius=radius)
                            with arcpy.da.SearchCursor("lyr_pts", [actual_id_field, "NEAR_DIST"]) as cursor:
                                for pid, ndist in cursor:
                                    if ndist is not None and ndist >= 0:
                                        year_dict[pid] = round(float(ndist) / 1000.0, 4)
                                        batch_found += 1
                            if arcpy.Exists(c_pts):
                                arcpy.management.Delete(c_pts)
                        else:
                            arcpy.env.cellSize = COARSE_CELL_SIZE_M
                            temp_dist = EucDistance(temp_target, maximum_distance=radius)
                            t_ext = os.path.join(SCRATCH_FOLDER, f"t_ext_{year}_{i}.shp")
                            ExtractValuesToPoints("lyr_pts", temp_dist, t_ext)
                            with arcpy.da.SearchCursor(t_ext, [actual_id_field, "RASTERVALU"]) as cursor:
                                for pid, rdist in cursor:
                                    if rdist is not None and rdist >= 0:
                                        year_dict[pid] = round(float(rdist) / 1000.0, 4)
                                        batch_found += 1
                            for tmp_obj in (t_ext, temp_dist):
                                if arcpy.Exists(tmp_obj):
                                    arcpy.management.Delete(tmp_obj)
                    except Exception:
                        # 当前局部缓冲窗口内无任何目标地类像元时，直接进入下一更大半径
                        pass
                    finally:
                        arcpy.env.cellSize = orig_cell_size
                        if arcpy.Exists(temp_target):
                            arcpy.management.Delete(temp_target)

                    radius_found += batch_found
                    print(f"    -> 批次 {b_idx}/{total_batches}: 本批命中 {batch_found} 点 (当前半径累计 {radius_found})")

            for pid, dist in year_dict.items():
                final_data.append((pid, int(year), float(dist)))

        # 写出最终长面板 DBF 与 CSV
        out_dbf = os.path.join(OUTPUT_FOLDER, OUT_DBF_NAME)
        if arcpy.Exists(out_dbf):
            arcpy.management.Delete(out_dbf)

        arcpy.management.CreateTable(OUTPUT_FOLDER, OUT_DBF_NAME)
        if is_str_id:
            arcpy.management.AddField(out_dbf, actual_id_field, "TEXT", field_length=40)
        else:
            arcpy.management.AddField(out_dbf, actual_id_field, "LONG")
        arcpy.management.AddField(out_dbf, "year", "SHORT")
        arcpy.management.AddField(out_dbf, "dist_km", "DOUBLE")

        with arcpy.da.InsertCursor(out_dbf, [actual_id_field, "year", "dist_km"]) as ic:
            for row in final_data:
                ic.insertRow(row)

        if EXPORT_CSV_COPY and final_data:
            csv_path = os.path.splitext(out_dbf)[0] + ".csv"
            with open(csv_path, "w", newline="", encoding="utf-8-sig") as f:
                writer = csv.writer(f)
                writer.writerow([actual_id_field, "year", "dist_km"])
                writer.writerows(final_data)
            print(f"同步导出 CSV 长面板: {csv_path}")

        print(f"\n全部年份阶梯测距任务完成！输出文件: {out_dbf}")

    finally:
        arcpy.ClearEnvironment("cellSize")
        arcpy.ClearEnvironment("extent")
        if arcpy.Exists("lyr_pts"):
            arcpy.management.Delete("lyr_pts")
        for tmp_fc in (pts_aligned, pts_sorted):
            if arcpy.Exists(tmp_fc):
                arcpy.management.Delete(tmp_fc)
        arcpy.CheckInExtension("Spatial")


if __name__ == "__main__":
    main()
